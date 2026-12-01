"""flowctl - runtime. Parte de scripts/flowctl.py; o CLI continua sendo flowctl.py."""
import fcntl
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import flowopts  # noqa: E402

from .core import ACTIVE, DEFAULT_AGENTS, PLUGIN_ROOT, _Guard, _csv, all_runs, die, load, parse_kv, save, state_dir
from .events import emit_run, emit_stage


def _set_csv(n, field, op, who):
    """Adiciona/remove <who> de um campo csv da issue sob lock. Devolve a lista nova."""
    with _Guard():
        data = load(n)
        if data is None:
            die(f"issue {n} sem estado - rode init antes")
        cur = _csv(data.get(field))
        if op == "add" and who not in cur:
            cur.append(who)
        elif op == "rm":
            cur = [x for x in cur if x != who]
        data[field] = ",".join(cur)
        save(n, data)
    emit_stage(data)
    return cur


def cmd_busy(n, args):
    if not args or args[0] not in ("add", "rm", "ls"):
        die("busy <N> add|rm|ls [<papel>]")
    if args[0] == "ls":
        data = load(n) or {}
        print(data.get("busy", ""))
        return
    if len(args) < 2:
        die("busy <N> add|rm <papel>")
    print(",".join(_set_csv(n, "busy", args[0], args[1])))


def working_count():
    return sum(len(_csv(r.get("busy"))) for r in all_runs() if r.get("stage") in ACTIVE)


def cmd_capacity(args):
    mx = int(flowopts.get("max_agents") or DEFAULT_AGENTS)
    if args[:1] == ["--max"] and len(args) > 1:
        mx = int(args[1])
    used = working_count()
    print(f"CAPACITY {used}/{mx} free={max(0, mx - used)}")
    sys.exit(0 if used < mx else 1)


def heavy_slots():
    n = flowopts.get("heavy_slots")
    if n and n > 0:
        return n
    return max(1, (os.cpu_count() or 4) // 4)


def cmd_heavy(rest):
    timeout, who = 3600.0, os.environ.get("FLOW_AGENT", "")
    while rest and rest[0] in ("--timeout", "--as"):
        if len(rest) < 2:
            die(f"{rest[0]} precisa de valor")
        if rest[0] == "--timeout":
            timeout = float(rest[1])
        else:
            who = rest[1]
        rest = rest[2:]
    if rest[:1] == ["--"]:
        rest = rest[1:]
    if not rest:
        die("uso: flowctl.py heavy [--timeout S] [--as <papel>] -- <cmd ...>")
    slots, lockdir = heavy_slots(), os.path.join(state_dir(), "locks")
    issue = os.environ.get("FLOW_ISSUE", "")
    issue = issue if issue.isdigit() else ""
    start, announced, fh = time.time(), False, None
    try:
        while fh is None:
            for i in range(slots):
                f = open(os.path.join(lockdir, f"heavy.{i}.lock"), "w")
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fh = f
                    break
                except BlockingIOError:
                    f.close()
            if fh is not None:
                break
            if not announced:
                sys.stderr.write(f"flowctl: {slots} vaga(s) pesada(s) ocupada(s), aguardando...\n")
                if issue and who and load(issue):
                    _set_csv(issue, "waiting", "add", who)
                announced = True
            if time.time() - start > timeout:
                die("timeout esperando vaga pesada", 75)
            time.sleep(1.5)
    finally:
        if announced and issue and who and load(issue):
            _set_csv(issue, "waiting", "rm", who)
    try:
        rc = subprocess.call(rest)
    finally:
        fcntl.flock(fh, fcntl.LOCK_UN)
        fh.close()
    sys.exit(rc)


# ---------------------------------------------------------------- modelos por papel
ROLE_FILES = {"impl": "implementer", "qa": "qa", "spec": "spec", "explorer": "explorer", "log-reader": "log-reader"}


def _frontmatter_model(path):
    try:
        with open(path, encoding="utf-8") as fh:
            head = fh.read(2000)
    except OSError:
        return ""
    m = re.match(r"---\n(.*?)\n---", head, re.S)
    mm = re.search(r"^model:\s*(\S+)", m.group(1), re.M) if m else None
    return mm.group(1) if mm else ""


def meta_path():
    return os.path.join(state_dir(), "run-meta.json")


def load_meta():
    try:
        with open(meta_path(), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def role_models():
    """papel -> modelo, sempre lido das definicoes (muda la, muda aqui). 'orchestrator' = modelo real da sessao
    (meta model=) ou, sem ele, o da skill run."""
    root = PLUGIN_ROOT
    out = {}
    for role, f in ROLE_FILES.items():
        mod = _frontmatter_model(os.path.join(root, "agents", f + ".md"))
        if mod:
            out[role] = mod
    orch = load_meta().get("model") or _frontmatter_model(os.path.join(root, "skills", "run", "SKILL.md"))
    if orch:
        out["orchestrator"] = orch
    return out


def cmd_models():
    print(json.dumps(role_models(), ensure_ascii=False, indent=2))


def cmd_meta(args):
    if not args or args[0] not in ("set", "get"):
        die("meta set k=v ... | get [k]")
    meta = load_meta()
    if args[0] == "set":
        meta.update(parse_kv(args[1:]))
        with open(meta_path(), "w", encoding="utf-8") as fh:
            json.dump(meta, fh, ensure_ascii=False)
        emit_run({"type": "models", "models": role_models()})
    elif len(args) > 1:
        print(meta.get(args[1], ""))
        return
    print(json.dumps(meta, ensure_ascii=False))


def cmd_agent(n, args):
    if len(args) < 2 or args[0] not in ("start", "stop"):
        die("agent <N> start|stop <papel> [model=<m>]")
    op, role = args[0], args[1]
    if not re.fullmatch(r"[A-Za-z0-9_.:-]+", role):
        die(f"papel invalido: {role}")
    model = parse_kv(args[2:]).get("model") or role_models().get(role.split(":")[0], "")
    entry = f"{role}@{model}" if model else role
    if op == "stop":  # tira com ou sem o modelo
        _set_csv(n, "busy", "rm", entry)
        _set_csv(n, "busy", "rm", role)
    else:
        _set_csv(n, "busy", "add", entry)
    print(entry)


ASK_LIMIT = 2


def cmd_agents(n):
    data = load(n)
    if data is None:
        die(f"issue {n} sem estado", 1)
    out = []
    if data.get("impl_agent"):
        out.append(("impl", data["impl_agent"]))
    for sid, sl in (data.get("slices") or {}).items():
        if sl.get("agent"):
            out.append((f"impl:{sid}", sl["agent"]))
    if data.get("qa_agent"):
        out.append(("qa", data["qa_agent"]))
    for pid, qp in (data.get("qa_parts") or {}).items():
        if qp.get("agent"):
            out.append((f"qa:{pid}", qp["agent"]))
    if not out:
        die(f"#{n}: nenhum agente registrado", 1)
    for role, aid in out:
        print(f"{role} {aid}")


def cmd_talk(n, args):
    if len(args) < 4:
        die("talk <N> <de> <para> <ask|answer|reply|fail|fixed|pass> <texto>")
    frm, to, kind, text = args[0], args[1], args[2], " ".join(args[3:])
    if kind not in ("ask", "answer", "reply", "fail", "fixed", "pass"):
        die("talk: tipo deve ser ask, answer, reply, fail, fixed ou pass")
    with _Guard():
        data = load(n)
        if data is None:
            die(f"issue {n} sem estado - rode init antes")
        rnd = data.get("round", 0)
        log = data.setdefault("talk", [])
        asks = sum(1 for t in log if t.get("round") == rnd and t.get("from") == frm and t.get("kind") == "ask")
        if kind == "ask" and asks >= ASK_LIMIT:
            print(f"ASK-LIMIT {frm} ja perguntou {asks}x no round {rnd}: siga sem resposta e registre como suposicao")
            sys.exit(3)
        log.append({"round": rnd, "from": frm, "to": to, "kind": kind, "text": text[:2000],
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%S")})
        save(n, data)
    emit_run({"type": "talk", "issue": int(n), "from": frm, "to": to, "kind": kind, "text": text[:280]})
    if kind == "ask":
        print(f"ASKS {asks + 1}/{ASK_LIMIT} ({frm}, round {rnd})")
    else:
        print(f"ok ({kind} {frm} -> {to}, round {rnd})")


def cmd_locked(resource, rest):
    timeout = 1800.0
    if rest[:1] == ["--timeout"]:
        if len(rest) < 2:
            die("--timeout precisa de segundos")
        timeout = float(rest[1])
        rest = rest[2:]
    if rest[:1] == ["--"]:
        rest = rest[1:]
    if not rest:
        die("uso: flowctl.py locked <recurso> [--timeout S] -- <cmd ...>")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", resource):
        die(f"nome de recurso invalido: {resource}")
    lockdir = os.path.join(state_dir(), "locks")
    fh = open(os.path.join(lockdir, f"{resource}.lock"), "w")
    holder = os.path.join(lockdir, f"{resource}.holder")
    start = time.time()
    announced = False
    while True:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            if not announced:
                who = ""
                try:
                    with open(holder, encoding="utf-8") as h:
                        who = h.read().strip()
                except OSError:
                    pass
                sys.stderr.write(f"flowctl: '{resource}' ocupado ({who or 'outro processo'}), aguardando...\n")
                announced = True
            if time.time() - start > timeout:
                die(f"timeout esperando '{resource}'", 75)
            time.sleep(2)
    with open(holder, "w", encoding="utf-8") as h:
        h.write(f"{os.environ.get('FLOW_ISSUE', '?')} pid={os.getpid()} {time.strftime('%H:%M:%S')}\n")
    try:
        rc = subprocess.call(rest)
    finally:
        try:
            os.remove(holder)
        except OSError:
            pass
        fcntl.flock(fh, fcntl.LOCK_UN)
        fh.close()
    sys.exit(rc)
