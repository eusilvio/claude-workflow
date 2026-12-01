"""flowctl - qaenv. Parte de scripts/flowctl.py; o CLI continua sendo flowctl.py."""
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

from .core import PORT_BASE, PORT_STEP, _Guard, _wt_sh, die, git, load, main_root, parse_kv, save
from .events import emit_run


QAENV_TIMEOUT = flowopts.get("qaenv_timeout")


QAENV_MAX_PARTS = 8  # com ambiente compartilhado as partes nao precisam de portas proprias


def qaenv_recipe():
    env = os.environ.get("FLOW_QAENV_RECIPE")
    if env:
        return env if os.path.isfile(env) else None
    p = os.path.join(main_root(), ".flow", "qa-env.sh")
    return p if os.path.isfile(p) else None


def _qaenv_kill(env):
    import signal
    pg = env.get("pgid")
    if pg:
        try:
            os.killpg(int(pg), signal.SIGTERM)
            time.sleep(1)
            os.killpg(int(pg), signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            pass


def _qaenv_run(n, data, action, env_state):
    """Roda a receita (<up|rebuild|down>) no worktree compartilhado. A receita sobe os servidores em
    segundo plano, escreve KEY=valor em $FLOW_QAENV_DIR/env e so sai 0 com o app respondendo."""
    recipe = qaenv_recipe()
    d = env_state["dir"]
    os.makedirs(d, exist_ok=True)
    log = os.path.join(d, f"{action}.log")
    slot = data["slot"]
    base = PORT_BASE + slot * PORT_STEP
    envv = dict(os.environ, FLOW_ISSUE=str(n), FLOW_WT=env_state["wt"], FLOW_QAENV_DIR=d,
                FLOW_PORT_API=str(base + 1), FLOW_PORT_WEB=str(base + 2), FLOW_TMP=data["tmp"])
    if action == "up":
        open(os.path.join(d, "env"), "w").close()
    with open(log, "w") as fh:
        # sessao propria: down mata o grupo inteiro (servidores em segundo plano incluidos);
        # saida em arquivo, nao em pipe, senao o filho em segundo plano segura o run
        try:
            pr = subprocess.Popen(["bash", recipe, action], cwd=env_state["wt"], env=envv,
                                  stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        except OSError as e:
            fh.write(str(e))
            return False, log
        if action != "down":
            env_state["pgid"] = pr.pid
        try:
            rc = pr.wait(timeout=QAENV_TIMEOUT)
        except subprocess.TimeoutExpired:
            fh.write(f"\nflowctl: receita passou de {QAENV_TIMEOUT}s\n")
            rc = 124
    env_state["ports"] = {"FLOW_PORT_API": base + 1, "FLOW_PORT_WEB": base + 2}
    vals = {}
    try:
        for line in open(os.path.join(d, "env"), encoding="utf-8"):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.rstrip("\n").split("=", 1)
                vals[k.strip()] = v.strip()
    except OSError:
        pass
    env_state["vars"] = vals
    return rc == 0, log


def _qaenv_print(n, env, ok, log):
    if not ok:
        tail = ""
        try:
            tail = "".join(open(log, encoding="utf-8", errors="replace").readlines()[-25:])
        except OSError:
            pass
        print(tail.rstrip())
        print(f"QAENV:FAILED {log}")
        return
    print("QAENV:UP")
    print(f"QAENV_WT={env['wt']}")
    print(f"QAENV_SHA={env.get('sha', '')}")
    for k, v in env.get("ports", {}).items():
        print(f"{k}={v}")
    for k, v in env.get("vars", {}).items():
        print(f"{k}={v}")


def cmd_qaenv(n, args):
    if n == "recipe":
        r = qaenv_recipe()
        if not r:
            die("o repo nao tem receita de ambiente de QA (.flow/qa-env.sh)", 1)
        print(r)
        return
    action, rest = (args[0] if args else "show"), args[1:]
    kv = parse_kv([a for a in rest if "=" in a])
    data = load(n)
    if data is None:
        die(f"issue {n} sem estado - rode init antes")
    env = data.get("qa_env") or {}
    if action == "show":
        if env.get("state") != "up":
            die(f"#{n}: ambiente de QA nao esta de pe ({env.get('state', 'nunca subiu')})", 1)
        _qaenv_print(n, env, True, "")
        return
    if action == "down":
        if env:
            if env.get("wt") and os.path.isdir(env["wt"]) and qaenv_recipe() and data.get("slot") is not None:
                _qaenv_run(n, data, "down", dict(env))
            _qaenv_kill(env)
            subprocess.run([_wt_sh(), "rm", f"{n}-qaenv", "--force"], capture_output=True, text=True)
        with _Guard():
            data = load(n)
            data["qa_env"] = {"state": "down"}
            save(n, data)
        emit_run({"type": "qaenv", "issue": int(n), "state": "down"})
        print(f"#{n}: ambiente de QA derrubado")
        return
    if action not in ("up", "rebuild"):
        die("qa-env <N> up|rebuild|show|down")
    if not qaenv_recipe():
        die("o repo nao tem receita de ambiente de QA (.flow/qa-env.sh): cada agente de QA sobe o proprio", 1)
    if data.get("slot") is None:
        die(f"issue {n} sem slot - rode init antes")
    branch = kv.get("branch") or env.get("branch") or data.get("branch")
    if not branch:
        die("qa-env up branch=<branch do PR>")
    if action == "up" and env.get("state") == "up":
        _qaenv_kill(env)
    if action == "rebuild" and env.get("state") != "up":
        action = "up"
    key = f"{n}-qaenv"
    p = subprocess.run([_wt_sh(), "path", key], capture_output=True, text=True)
    if p.returncode != 0:
        p = subprocess.run([_wt_sh(), "add", key, branch], capture_output=True, text=True)
        if p.returncode != 0:
            print(p.stdout + p.stderr)
            print("QAENV:FAILED worktree")
            sys.exit(1)
    wt = p.stdout.strip().splitlines()[-1]
    git("fetch", "-q", "origin", branch, cwd=wt)
    co = git("checkout", "-q", "--detach", f"origin/{branch}", cwd=wt)
    if co.returncode != 0:
        print(co.stderr)
        print("QAENV:FAILED checkout")
        sys.exit(1)
    sha = git("rev-parse", "--short", "HEAD", cwd=wt).stdout.strip()
    if kv.get("sha") and not sha.startswith(kv["sha"][:7]) and not kv["sha"].startswith(sha):
        print(f"aviso: origin/{branch} esta em {sha}, nao em {kv['sha']} (push ainda nao chegou?)")
    env = {**env, "state": "starting", "branch": branch, "wt": wt, "sha": sha,
           "dir": os.path.join(data["tmp"], "qa-env")}
    emit_run({"type": "qaenv", "issue": int(n), "state": "starting", "sha": sha})
    ok, log = _qaenv_run(n, data, action, env)
    env["state"] = "up" if ok else "failed"
    env["log"] = log
    if not ok:
        _qaenv_kill(env)
    with _Guard():
        cur = load(n)
        cur["qa_env"] = env
        save(n, cur)
    emit_run({"type": "qaenv", "issue": int(n), "state": env["state"], "sha": sha})
    _qaenv_print(n, env, ok, log)
    if not ok:
        sys.exit(1)
