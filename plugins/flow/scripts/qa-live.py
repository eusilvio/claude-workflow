#!/usr/bin/env python3
"""qa-live - paginas ao vivo do flow (--realtime).

Dois modos, ambos so assistem: fechar a pagina ou derrubar o servidor nao muda
nada no pipeline.

QA de uma issue (/flow:verify --realtime): o mascote anda entre as estacoes de
teste e carimba cada criterio, a partir dos eventos que o QA grava com
`flowctl.py event <N> ...` em <tmp>/qa-live.jsonl.

  qa-live.py start <N> [--open]   sobe em background na FLOW_PORT_LIVE da issue; imprime a URL
  qa-live.py stop <N>             derruba o servidor e desliga a gravacao de eventos
  qa-live.py serve <N>            primeiro plano (o que o start chama)

Escritorio do run (/flow:run --realtime): sala 3D em que cada issue e um agente
que vai ao setor da etapa (spec, portaria, implementacao, QA, oficina, pronto,
bloqueado). Os eventos vem sozinhos do flowctl (init/set/done/overlap/gate); o
servidor acrescenta o progresso lido da worktree e o placar do QA ao vivo.

  qa-live.py run start [--open]   sobe em background na porta FLOW_PORT_BASE+3; imprime a URL
  qa-live.py run stop
  qa-live.py run serve

Rotas: /  (pagina)  ·  /events  (SSE)  ·  /health
O QA sai sozinho 30 min depois do ultimo evento; o run, 60 min depois do ultimo
evento quando nao ha issue ativa.
"""
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
FLOWCTL = os.path.join(HERE, "flowctl.py")
QA_PAGE = os.path.join(HERE, "..", "skills", "verify", "live", "index.html")
RUN_PAGE = os.path.join(HERE, "..", "skills", "run", "live", "index.html")
PORT_BASE = int(os.environ.get("FLOW_PORT_BASE", "3900"))
PORT_STEP = 10
ACTIVE = {"queued", "spec", "implement", "qa", "fix"}
QA_IDLE_EXIT = 30 * 60
RUN_IDLE_EXIT = 60 * 60


def die(msg, code=2):
    sys.stderr.write(f"qa-live: {msg}\n")
    sys.exit(code)


def flowctl(*args):
    return subprocess.run([sys.executable, FLOWCTL, *args], capture_output=True, text=True)


def state_dir():
    r = flowctl("dir")
    if r.returncode != 0:
        die(r.stderr.strip() or "flowctl dir falhou")
    return r.stdout.strip()


def env_of(n):
    r = flowctl("env", str(n))
    if r.returncode != 0:
        die(r.stderr.strip() or f"issue {n} sem estado no flowctl (rode flowctl.py init {n})")
    return dict(line.split("=", 1) for line in r.stdout.strip().splitlines() if "=" in line)


def tmp_of(n):
    """Diretorio temporario da issue, mesmo depois que ela saiu do flow (slot liberado)."""
    r = flowctl("get", str(n), "tmp")
    if r.returncode == 0 and r.stdout.strip():
        return r.stdout.strip()
    return os.path.join(state_dir(), "tmp", str(n))


def append(path, ev):
    import fcntl
    ev = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **ev}
    with open(path, "a", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
        fcntl.flock(fh, fcntl.LOCK_UN)


def read_lines(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return [l for l in fh.read().splitlines() if l.strip()]
    except FileNotFoundError:
        return []


# ---------------------------------------------------------------- criterios

CRIT_RE = re.compile(r"^\s*- \[[ xX]\] (.+)$")
ID_RE = re.compile(r"^((?:AC-[\w-]+?-\d+)|(?:[A-Z]{1,4}\d+))\b[\s:.—-]*(.*)$")


def plan_from_issue(n):
    """Lista de criterios da issue: itens de checklist da secao de criterios."""
    r = subprocess.run(["gh", "issue", "view", str(n), "--json", "title,body"], capture_output=True, text=True)
    if r.returncode != 0:
        return None
    data = json.loads(r.stdout)
    body = data.get("body") or ""
    m = re.search(r"^##+ .*(success criteria|crit[eé]rios).*$", body, re.I | re.M)
    section = body[m.end():] if m else body
    nxt = re.search(r"^## ", section, re.M)
    if nxt:
        section = section[: nxt.start()]
    items, seen = [], set()
    for line in section.splitlines():
        cm = CRIT_RE.match(line)
        if not cm:
            continue
        text = cm.group(1).strip()
        im = ID_RE.match(text)
        cid, rest = (im.group(1), im.group(2)) if im else (f"#{len(items) + 1}", text)
        if cid in seen:
            continue
        seen.add(cid)
        items.append({"id": cid, "text": re.sub(r"`", "", rest)[:140]})
    return {"type": "plan", "issue": int(n), "title": data.get("title", ""), "items": items}


# ---------------------------------------------------------------- servidor

def make_handler(page, path, first_events=None, from_end=False):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                body = page().encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/health":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")
            elif self.path.startswith("/events"):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                try:
                    if from_end:
                        sent = len(read_lines(path))
                    else:
                        try:
                            sent = int(self.headers.get("Last-Event-ID") or 0)
                        except ValueError:
                            sent = 0
                    if first_events:
                        for ev in first_events():
                            self.wfile.write(f"data: {json.dumps(ev, ensure_ascii=False)}\n\n".encode())
                    last_ping = time.time()
                    while True:
                        lines = read_lines(path)
                        while sent < len(lines):
                            self.wfile.write(f"id: {sent + 1}\ndata: {lines[sent]}\n\n".encode())
                            sent += 1
                        if time.time() - last_ping > 15:
                            self.wfile.write(b": ping\n\n")
                            last_ping = time.time()
                        self.wfile.flush()
                        time.sleep(0.3)
                except (BrokenPipeError, ConnectionResetError):
                    return
            else:
                self.send_response(404)
                self.end_headers()
    return H


def run_server(port, handler, marker, should_exit):
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler)
    srv.daemon_threads = True
    srv.timeout = 5

    def stop(*_):
        try:
            os.remove(marker)
        except FileNotFoundError:
            pass
        sys.exit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    while True:
        srv.handle_request()
        if should_exit():
            stop()


def idle_for(path):
    try:
        return time.time() - os.path.getmtime(path)
    except FileNotFoundError:
        return 0


# ---------------------------------------------------------------- QA de uma issue

def serve_qa(n):
    env = env_of(n)
    tmp, port = env["FLOW_TMP"], int(env["FLOW_PORT_LIVE"])
    os.makedirs(tmp, exist_ok=True)
    path = os.path.join(tmp, "qa-live.jsonl")
    marker = os.path.join(tmp, "qa-live.on")
    open(marker, "w").close()
    if '"type": "plan"' not in "\n".join(read_lines(path)):
        plan = plan_from_issue(n)
        if plan:
            append(path, plan)
    html = open(QA_PAGE, encoding="utf-8").read().replace("{{ISSUE}}", str(n))
    run_server(port, make_handler(lambda: html, path), marker, lambda: idle_for(path) > QA_IDLE_EXIT)


# ---------------------------------------------------------------- escritorio do run

def git(wt, *args):
    return subprocess.run(["git", "-C", wt, *args], capture_output=True, text=True)


def default_branch(wt):
    r = git(wt, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else "origin/main"


def wt_progress(wt):
    if not wt or not os.path.isdir(wt):
        return None
    base = default_branch(wt)
    c = git(wt, "rev-list", "--count", f"{base}..HEAD")
    commits = int(c.stdout.strip()) if c.returncode == 0 and c.stdout.strip().isdigit() else 0
    files = set()
    d = git(wt, "diff", "--name-only", f"{base}...HEAD")
    if d.returncode == 0:
        files.update(l for l in d.stdout.splitlines() if l)
    s = git(wt, "status", "--porcelain")
    if s.returncode == 0:
        files.update(l[3:] for l in s.stdout.splitlines() if len(l) > 3)
    return {"commits": commits, "files": len(files)}


def qa_counts(tmp):
    """Placar do QA ao vivo da issue (ultimo status de cada criterio)."""
    lines = read_lines(os.path.join(tmp, "qa-live.jsonl"))
    if not lines:
        return None
    status, total, running, verdict = {}, 0, None, ""
    for l in lines:
        try:
            ev = json.loads(l)
        except ValueError:
            continue
        if ev.get("type") == "plan":
            total = len(ev.get("items") or [])
        elif ev.get("type") == "criterion":
            st = str(ev.get("status") or "running")
            if st == "running":
                running = ev.get("id")
            else:
                status[ev.get("id")] = st.upper()
                running = None
        elif ev.get("type") == "verdict":
            verdict = ev.get("line", "")
    vals = list(status.values())
    return {"pass": vals.count("PASS"), "fail": vals.count("FAIL"), "unverified": vals.count("UNVERIFIED"),
            "total": total, "running": running, "verdict": verdict}


def runs(sd):
    out = []
    d = os.path.join(sd, "runs")
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if f.endswith(".json"):
            try:
                with open(os.path.join(d, f), encoding="utf-8") as fh:
                    out.append(json.load(fh))
            except (OSError, ValueError):
                pass
    return out


def live_url(r):
    tmp, slot = r.get("tmp"), r.get("slot")
    if tmp and slot and os.path.exists(os.path.join(tmp, "qa-live.on")):
        return f"http://127.0.0.1:{PORT_BASE + slot * PORT_STEP + 3}/"
    return ""


def serve_run():
    sd = state_dir()
    path = os.path.join(sd, "run-live.jsonl")
    marker = os.path.join(sd, "run-live.on")
    open(marker, "w").close()
    titles, progress, qa = {}, {}, {}
    lock = threading.Lock()

    def item(r):
        n = r.get("issue")
        return {"issue": n, "stage": r.get("stage"), "round": r.get("round", 0), "note": r.get("note", ""),
                "pr": r.get("pr", ""), "verdict": r.get("verdict", ""), "title": titles.get(n, ""),
                "progress": progress.get(n), "qa": qa.get(n), "live": live_url(r),
                "parts": ({"done": sum(1 for x in r["slices"].values() if x.get("state") == "done"),
                           "total": len(r["slices"])} if r.get("slices") else None),
                "slices": [{"id": k, "role": v.get("role"), "state": v.get("state"), "brief": v.get("brief", "")}
                           for k, v in (r.get("slices") or {}).items()],
                "qaparts": [{"id": k, "scope": v.get("scope", "part"), "state": v.get("state"), "brief": v.get("brief", "")}
                            for k, v in (r.get("qa_parts") or {}).items()]}

    def snapshot():
        with lock:
            return [{"type": "snapshot", "items": [item(r) for r in runs(sd) if r.get("stage") != "done"]}]

    def poll():
        while True:
            for r in runs(sd):
                n = r.get("issue")
                if r.get("stage") == "done" or n is None:
                    continue
                if n not in titles:
                    t = subprocess.run(["gh", "issue", "view", str(n), "--json", "title", "-q", ".title"],
                                       capture_output=True, text=True)
                    with lock:
                        titles[n] = t.stdout.strip() if t.returncode == 0 else ""
                    if titles[n]:
                        append(path, {"type": "meta", "issue": n, "title": titles[n]})
                if r.get("stage") in ("implement", "fix"):
                    p = wt_progress(r.get("wt"))
                    if p and p != progress.get(n):
                        with lock:
                            progress[n] = p
                        append(path, {"type": "progress", "issue": n, **p})
                if r.get("tmp"):
                    q = qa_counts(r["tmp"])
                    if q:
                        q["live"] = live_url(r)
                    if q and q != qa.get(n):
                        with lock:
                            qa[n] = q
                        append(path, {"type": "qa", "issue": n, **q})
            time.sleep(3)

    threading.Thread(target=poll, daemon=True).start()
    html = open(RUN_PAGE, encoding="utf-8").read()

    def should_exit():
        active = any(r.get("stage") in ACTIVE for r in runs(sd))
        return not active and idle_for(path) > RUN_IDLE_EXIT

    if not os.path.exists(path):
        open(path, "a").close()
    run_server(PORT_BASE + 3, make_handler(lambda: html, path, snapshot, from_end=True), marker, should_exit)


# ---------------------------------------------------------------- start / stop

def is_alive(pf):
    try:
        os.kill(int(open(pf).read().strip()), 0)
        return True
    except (OSError, ValueError):
        return False


def start(args, url, pf, logdir, do_open):
    if not is_alive(pf):
        os.makedirs(logdir, exist_ok=True)
        log = open(os.path.join(logdir, "qa-live.log"), "a")
        p = subprocess.Popen([sys.executable, os.path.abspath(__file__), *args], stdout=log, stderr=log,
                             stdin=subprocess.DEVNULL, start_new_session=True)
        open(pf, "w").write(str(p.pid))
        import urllib.request
        for _ in range(50):
            try:
                urllib.request.urlopen(url + "health", timeout=0.5)
                break
            except Exception:
                time.sleep(0.2)
        else:
            die(f"servidor nao subiu - veja {logdir}/qa-live.log", 1)
    if do_open:
        subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", url], capture_output=True)
    print(url)


def stop(pf, marker):
    if os.path.exists(pf):
        try:
            os.kill(int(open(pf).read().strip()), signal.SIGTERM)
        except (OSError, ValueError):
            pass
        os.remove(pf)
    if os.path.exists(marker):
        os.remove(marker)
    print("parado")


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return
    if argv[0] == "run":
        action = argv[1] if len(argv) > 1 else ""
        sd = state_dir()
        pf, marker = os.path.join(sd, "run-live.pid"), os.path.join(sd, "run-live.on")
        if action == "start":
            start(["run", "serve"], f"http://127.0.0.1:{PORT_BASE + 3}/", pf, sd, "--open" in argv)
        elif action == "stop":
            stop(pf, marker)
        elif action == "serve":
            serve_run()
        else:
            die("uso: qa-live.py run start|stop|serve")
        return
    if len(argv) < 2:
        die("uso: qa-live.py start|stop|serve <N>")
    cmd, n = argv[0], argv[1].lstrip("#")
    if cmd == "start":
        env = env_of(n)
        start(["serve", n], f"http://127.0.0.1:{env['FLOW_PORT_LIVE']}/", os.path.join(env["FLOW_TMP"], "qa-live.pid"),
              env["FLOW_TMP"], "--open" in argv)
    elif cmd == "stop":
        tmp = tmp_of(n)
        stop(os.path.join(tmp, "qa-live.pid"), os.path.join(tmp, "qa-live.on"))
    elif cmd == "serve":
        serve_qa(n)
    else:
        die(f"comando desconhecido: {cmd}")


if __name__ == "__main__":
    main(sys.argv[1:])
