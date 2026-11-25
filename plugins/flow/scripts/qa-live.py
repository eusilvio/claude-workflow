#!/usr/bin/env python3
"""qa-live - pagina ao vivo do QA (/flow:verify --realtime).

Serve uma pagina animada (o mascote do flow andando entre as estacoes de teste)
que acompanha, em tempo real, os eventos que o agente de QA grava com
`flowctl.py event <N> ...` em <tmp>/qa-live.jsonl. So assiste: fechar a pagina
ou derrubar o servidor nao muda nada no QA.

Uso (de dentro do repo ou de um worktree dele):

  qa-live.py start <N> [--open]   sobe em background na FLOW_PORT_LIVE da issue; imprime a URL
  qa-live.py stop <N>             derruba o servidor e desliga a gravacao de eventos
  qa-live.py serve <N>            roda em primeiro plano (o que o start chama)

Rotas: /  (pagina)  ·  /events  (SSE; retoma pelo Last-Event-ID)  ·  /health
O servidor sai sozinho 30 min depois do ultimo evento.
"""
import json
import os
import re
import signal
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
FLOWCTL = os.path.join(HERE, "flowctl.py")
PAGE = os.path.join(HERE, "..", "skills", "verify", "live", "index.html")
IDLE_EXIT = 30 * 60


def die(msg, code=2):
    sys.stderr.write(f"qa-live: {msg}\n")
    sys.exit(code)


def env_of(n):
    r = subprocess.run([sys.executable, FLOWCTL, "env", str(n)], capture_output=True, text=True)
    if r.returncode != 0:
        die(r.stderr.strip() or f"issue {n} sem estado no flowctl (rode flowctl.py init {n})")
    return dict(line.split("=", 1) for line in r.stdout.strip().splitlines() if "=" in line)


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
        rest = re.sub(r"`", "", rest)
        items.append({"id": cid, "text": rest[:140]})
    return {"type": "plan", "issue": int(n), "title": data.get("title", ""), "items": items}


def serve(n):
    env = env_of(n)
    tmp, port = env["FLOW_TMP"], int(env["FLOW_PORT_LIVE"])
    os.makedirs(tmp, exist_ok=True)
    path = os.path.join(tmp, "qa-live.jsonl")
    open(os.path.join(tmp, "qa-live.on"), "w").close()
    if not os.path.exists(path) or '"type": "plan"' not in open(path, encoding="utf-8").read():
        plan = plan_from_issue(n)
        if plan:
            plan["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(plan, ensure_ascii=False) + "\n")
    page = open(PAGE, encoding="utf-8").read().replace("{{ISSUE}}", str(n))

    def read_lines():
        try:
            with open(path, encoding="utf-8") as fh:
                return [l for l in fh.read().splitlines() if l.strip()]
        except FileNotFoundError:
            return []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                body = page.encode()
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
                    sent = int(self.headers.get("Last-Event-ID") or 0)
                except ValueError:
                    sent = 0
                last_ping = time.time()
                try:
                    while True:
                        lines = read_lines()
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

    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    srv.daemon_threads = True
    srv.timeout = 5

    def stop(*_):
        try:
            os.remove(os.path.join(tmp, "qa-live.on"))
        except FileNotFoundError:
            pass
        sys.exit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    while True:
        srv.handle_request()
        try:
            idle = time.time() - os.path.getmtime(path)
        except FileNotFoundError:
            idle = 0
        if idle > IDLE_EXIT:
            stop()


def pidfile(n):
    return os.path.join(env_of(n)["FLOW_TMP"], "qa-live.pid")


def start(n, do_open):
    env = env_of(n)
    url = f"http://127.0.0.1:{env['FLOW_PORT_LIVE']}/"
    pf = pidfile(n)
    alive = False
    if os.path.exists(pf):
        try:
            os.kill(int(open(pf).read().strip()), 0)
            alive = True
        except (ValueError, ProcessLookupError, PermissionError):
            pass
    if not alive:
        log = open(os.path.join(env["FLOW_TMP"], "qa-live.log"), "a")
        p = subprocess.Popen([sys.executable, os.path.abspath(__file__), "serve", str(n)],
                             stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
        open(pf, "w").write(str(p.pid))
        for _ in range(50):
            try:
                import urllib.request
                urllib.request.urlopen(url + "health", timeout=0.5)
                break
            except Exception:
                time.sleep(0.2)
        else:
            die(f"servidor nao subiu - veja {env['FLOW_TMP']}/qa-live.log", 1)
    if do_open:
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.run([opener, url], capture_output=True)
    print(url)


def stop_cmd(n):
    pf = pidfile(n)
    if os.path.exists(pf):
        try:
            os.kill(int(open(pf).read().strip()), signal.SIGTERM)
        except (ValueError, ProcessLookupError):
            pass
        os.remove(pf)
    on = os.path.join(env_of(n)["FLOW_TMP"], "qa-live.on")
    if os.path.exists(on):
        os.remove(on)
    print("parado")


def main(argv):
    if len(argv) < 2 or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return
    cmd, n = argv[0], argv[1].lstrip("#")
    if cmd == "start":
        start(n, "--open" in argv)
    elif cmd == "stop":
        stop_cmd(n)
    elif cmd == "serve":
        serve(n)
    else:
        die(f"comando desconhecido: {cmd}")


if __name__ == "__main__":
    main(sys.argv[1:])
