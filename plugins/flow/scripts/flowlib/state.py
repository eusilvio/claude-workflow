"""flowctl - state. Parte de scripts/flowctl.py; o CLI continua sendo flowctl.py."""
import fcntl
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time

from .core import MAX_SLOTS, PORT_BASE, PORT_STEP, TERMINAL, _Guard, all_runs, die, load, parse_kv, run_path, save, state_dir
from .events import emit_stage
from .qaenv import cmd_qaenv


def port_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def alloc_slot(n):
    used = {r.get("slot") for r in all_runs() if r.get("slot") is not None and str(r.get("issue")) != str(n)}
    for k in range(1, MAX_SLOTS + 1):
        if k in used:
            continue
        api, web = PORT_BASE + k * PORT_STEP + 1, PORT_BASE + k * PORT_STEP + 2
        if port_free(api) and port_free(web):
            return k
    die("sem slot de porta livre")


def cmd_init(n, pairs):
    with _Guard():
        data = load(n) or {"issue": int(n), "stage": "queued", "round": 0, "created": time.strftime("%Y-%m-%dT%H:%M:%S")}
        if data.get("slot") is None or data.get("stage") in TERMINAL:
            data["slot"] = alloc_slot(n)
            if data.get("stage") in TERMINAL:
                data["stage"] = "queued"
        tmp = os.path.join(state_dir(), "tmp", str(n))
        os.makedirs(tmp, exist_ok=True)
        data["tmp"] = tmp
        data.update(parse_kv(pairs))
        save(n, data)
    emit_stage(data)
    print(json.dumps(data, ensure_ascii=False))


def cmd_set(n, pairs):
    with _Guard():
        data = load(n)
        if data is None:
            die(f"issue {n} sem estado - rode init antes")
        data.update(parse_kv(pairs))
        save(n, data)
    emit_stage(data)
    print(json.dumps(data, ensure_ascii=False))


def cmd_get(n, field=None):
    data = load(n)
    if data is None:
        die(f"issue {n} sem estado", 1)
    if field:
        v = data.get(field)
        print("" if v is None else (json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v))
    else:
        print(json.dumps(data, ensure_ascii=False, indent=2))


def cmd_ls(show_all=False):
    runs = [r for r in all_runs() if show_all or r.get("stage") not in ("done",)]
    if not runs:
        print("(nenhuma issue no flow)")
        return
    print(f"{'issue':>6}  {'stage':<9} {'rnd':>3}  {'portas':<9}  pr / nota")
    for r in runs:
        slot = r.get("slot")
        ports = f"{PORT_BASE + slot * PORT_STEP + 1}/{PORT_BASE + slot * PORT_STEP + 2}" if slot else "-"
        tail = r.get("pr") or ""
        if r.get("verdict"):
            tail = f"{tail} {r['verdict']}".strip()
        if r.get("note"):
            tail = f"{tail} - {r['note']}".strip(" -")
        if r.get("slices") and r.get("stage") in ("implement", "spec"):
            sl = r["slices"].values()
            tail = f"{tail} [partes {sum(1 for x in sl if x.get('state') == 'done')}/{len(r['slices'])}]".strip()
        if r.get("busy"):
            tail = f"{tail} [trabalhando: {r['busy']}{' | esperando: ' + r['waiting'] if r.get('waiting') else ''}]".strip()
        print(f"{'#' + str(r.get('issue')):>6}  {r.get('stage', '?'):<9} {r.get('round', 0):>3}  {ports:<9}  {tail}")


def cmd_env(n):
    data = load(n)
    if data is None or data.get("slot") is None:
        die(f"issue {n} sem slot - rode init antes", 1)
    slot = data["slot"]
    print(f"FLOW_PORT_API={PORT_BASE + slot * PORT_STEP + 1}")
    print(f"FLOW_PORT_WEB={PORT_BASE + slot * PORT_STEP + 2}")
    print(f"FLOW_TMP={data['tmp']}")


def cmd_done(n, stage="done"):
    pre = load(n)
    if pre and (pre.get("qa_env") or {}).get("state") in ("up", "starting", "failed") and stage in TERMINAL:
        # as portas do ambiente sao do slot, que done libera: o ambiente cai junto
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            cmd_qaenv(n, ["down"])
    with _Guard():
        data = load(n)
        if data is None:
            die(f"issue {n} sem estado", 1)
        if stage not in TERMINAL:
            die(f"done aceita so estados terminais: {', '.join(sorted(TERMINAL))}")
        data["stage"] = stage
        data["slot"] = None  # portas so servem enquanto o QA roda; init realoca ao retomar
        save(n, data)
    emit_stage(data)
    # locks ficam em arquivos com flock: o SO solta quando o processo morre,
    # mas um holder registrado desta issue e limpo aqui
    for f in os.listdir(os.path.join(state_dir(), "locks")):
        p = os.path.join(state_dir(), "locks", f)
        if f.endswith(".holder"):
            try:
                with open(p, encoding="utf-8") as fh:
                    if fh.read().strip().split(" ")[0] == str(n):
                        os.remove(p)
            except OSError:
                pass
    print(f"#{n} -> {stage}")


def cmd_rm(n):
    p = run_path(n)
    if os.path.isfile(p):
        os.remove(p)
    print(f"#{n} removido do estado")


CACHE_WARM_S = 300  # o cache de prompt de um subagente dura 5 minutos por padrao


def cmd_idle(n):
    """Ha quanto tempo o estado da issue nao muda, e se retomar o agente ainda pega cache."""
    data = load(n)
    if data is None:
        die(f"issue {n} sem estado", 1)
    try:
        t = time.mktime(time.strptime(data.get("updated", ""), "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        print("IDLE ? COLD")
        return
    s = int(time.time() - t)
    print(f"IDLE {s}s {'WARM' if s < CACHE_WARM_S else 'COLD'}")
