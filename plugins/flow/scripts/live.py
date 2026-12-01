#!/usr/bin/env python3
"""live - escritorio ao vivo do /flow:run (--realtime).

Sala 3D em que cada issue e um agente que vai ao setor da etapa (spec, portaria,
implementacao, QA, oficina, pronto, bloqueado), com um boneco por agente das partes
e a sala de espera. Os eventos vem sozinhos do flowctl (init/set/done/overlap/gate/
slice/qapart/talk/qa-env); o servidor acrescenta titulo e progresso da worktree.
So assiste: fechar a pagina ou derrubar o servidor nao muda nada no pipeline.

  live.py start [--open] [--model <m>]
                           sobe em background na porta FLOW_PORT_BASE+3; imprime a URL
  live.py stop             derruba o servidor (o /flow:run chama no fim)
  live.py serve            primeiro plano (o que o start chama)

Rotas: /  (pagina)  ·  /events  (SSE)  ·  /health
Sem o stop, sai sozinho 60 min depois do ultimo evento quando nao ha issue ativa.
"""
import json
import os
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
FLOWCTL = os.path.join(HERE, "flowctl.py")
RUN_PAGE = os.path.join(HERE, "..", "skills", "run", "live", "index.html")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flowopts  # noqa: E402
PORT_BASE = flowopts.get("port_base")
PORT_STEP = 10
ACTIVE = {"queued", "spec", "implement", "qa", "fix"}
RUN_IDLE_EXIT = 60 * 60


def die(msg, code=2):
    sys.stderr.write(f"live: {msg}\n")
    sys.exit(code)


def flowctl(*args):
    return subprocess.run([sys.executable, FLOWCTL, *args], capture_output=True, text=True)


def state_dir():
    r = flowctl("dir")
    if r.returncode != 0:
        die(r.stderr.strip() or "flowctl dir falhou")
    return r.stdout.strip()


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


def serve_run():
    sd = state_dir()
    path = os.path.join(sd, "run-live.jsonl")
    marker = os.path.join(sd, "run-live.on")
    open(marker, "w").close()
    titles, progress = {}, {}
    lock = threading.Lock()

    def item(r):
        n = r.get("issue")
        return {"issue": n, "stage": r.get("stage"), "round": r.get("round", 0), "note": r.get("note", ""),
                "pr": r.get("pr", ""), "verdict": r.get("verdict", ""), "title": titles.get(n, ""),
                "busy": [x for x in str(r.get("busy", "")).split(",") if x],
                "waiting": [x for x in str(r.get("waiting", "")).split(",") if x],
                "live": str(r.get("live", "")) in ("1", "true", "yes"),
                "progress": progress.get(n),
                "parts": ({"done": sum(1 for x in r["slices"].values() if x.get("state") == "done"),
                           "total": len(r["slices"])} if r.get("slices") else None),
                "slices": [{"id": k, "role": v.get("role"), "state": v.get("state"), "brief": v.get("brief", ""), "pair": v.get("pair", "")}
                           for k, v in (r.get("slices") or {}).items()],
                "qaparts": [{"id": k, "scope": v.get("scope", "part"), "state": v.get("state"), "brief": v.get("brief", "")}
                            for k, v in (r.get("qa_parts") or {}).items()]}

    def models():
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "flowctl.py"), "models"],
                           capture_output=True, text=True)
        try:
            return json.loads(r.stdout)
        except ValueError:
            return {}

    def snapshot():
        with lock:
            return [{"type": "snapshot", "models": models(),
                     "items": [item(r) for r in runs(sd) if r.get("stage") != "done"]}]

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
            time.sleep(3)

    threading.Thread(target=poll, daemon=True).start()
    html = open(RUN_PAGE, encoding="utf-8").read()

    def should_exit():
        active = any(r.get("stage") in ACTIVE for r in runs(sd))
        return not active and idle_for(path) > RUN_IDLE_EXIT

    if not os.path.exists(path):
        open(path, "a").close()
    os.utime(path, None)  # a partida conta como atividade: sem isso, log velho + nenhuma issue ativa = sai na hora
    run_server(PORT_BASE + 3, make_handler(lambda: open(RUN_PAGE, encoding="utf-8").read(), path, snapshot, from_end=True), marker, should_exit)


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
        log = open(os.path.join(logdir, "live.log"), "a")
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
            die(f"servidor nao subiu - veja {logdir}/live.log", 1)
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
    if argv[0] == "run":  # forma antiga: live.py run start|stop|serve
        argv = argv[1:]
    action = argv[0] if argv else ""
    sd = state_dir()
    pf, marker = os.path.join(sd, "run-live.pid"), os.path.join(sd, "run-live.on")
    if action == "start":
        if "--model" in argv and argv.index("--model") + 1 < len(argv):
            subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "flowctl.py"),
                            "meta", "set", "model=" + argv[argv.index("--model") + 1]], capture_output=True)
        start(["serve"], f"http://127.0.0.1:{PORT_BASE + 3}/", pf, sd, "--open" in argv)
    elif action == "stop":
        stop(pf, marker)
    elif action == "serve":
        serve_run()
    else:
        die("uso: live.py start|stop|serve")


if __name__ == "__main__":
    main(sys.argv[1:])
