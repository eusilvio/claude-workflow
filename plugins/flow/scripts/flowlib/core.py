"""flowctl - core. Parte de scripts/flowctl.py; o CLI continua sendo flowctl.py."""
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

# scripts/ (onde ficam wt.sh e flowctl.py) e a raiz do plugin, a partir de flowlib/
SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN_ROOT = os.path.dirname(SCRIPTS_DIR)


ACTIVE = {"queued", "spec", "implement", "qa", "fix"}


TERMINAL = {"ready", "blocked", "skipped", "failed", "done"}


PORT_BASE = flowopts.get("port_base")


PORT_STEP = 10


MAX_SLOTS = 50


# arquivos que nenhuma parte pode ser dona num corte comum: ficam com o integrador
# (no modo vivo o contrato ja os reparte em regioes, ver `slice regions`)
SHARED_HINT = ("package.json", "pnpm-lock", "package-lock", "yarn.lock", "bun.lock", "bun.lockb",
               "pnpm-workspace", "tsconfig", "biome.json", ".eslintrc", "eslint.config")


DEFAULT_AGENTS = 6


def die(msg, code=2):
    sys.stderr.write(f"flowctl: {msg}\n")
    sys.exit(code)


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def state_dir():
    env = os.environ.get("FLOW_STATE_DIR")
    if env:
        d = env
    else:
        r = git("rev-parse", "--git-common-dir")
        if r.returncode != 0:
            die("nao estou dentro de um repositorio git")
        common = r.stdout.strip()
        if not os.path.isabs(common):
            common = os.path.abspath(common)
        d = os.path.join(common, "flow")
    for sub in ("runs", "locks", "playbook", "tmp"):
        os.makedirs(os.path.join(d, sub), exist_ok=True)
    return d


def run_path(n):
    if not re.fullmatch(r"\d+", str(n)):
        die(f"numero de issue invalido: {n}")
    return os.path.join(state_dir(), "runs", f"{n}.json")


class _Guard:
    """Lock exclusivo do diretorio de estado: leitura-modificacao-escrita atomica."""

    def __enter__(self):
        self.fh = open(os.path.join(state_dir(), ".state.lock"), "w")
        fcntl.flock(self.fh, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        fcntl.flock(self.fh, fcntl.LOCK_UN)
        self.fh.close()


def load(n):
    p = run_path(n)
    if not os.path.isfile(p):
        return None
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def save(n, data):
    p = run_path(n)
    data["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(p), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def all_runs():
    d = os.path.join(state_dir(), "runs")
    out = []
    for f in sorted(os.listdir(d), key=lambda x: int(x.split(".")[0]) if x.split(".")[0].isdigit() else 0):
        if f.endswith(".json"):
            with open(os.path.join(d, f), encoding="utf-8") as fh:
                try:
                    out.append(json.load(fh))
                except Exception:
                    pass
    return out


def parse_kv(pairs):
    out = {}
    for p in pairs:
        if "=" not in p:
            die(f"esperava chave=valor, recebi '{p}'")
        k, v = p.split("=", 1)
        out[k] = int(v) if re.fullmatch(r"-?\d+", v) and k in ("round", "slot") else v
    return out


# ---------------------------------------------------------------- modo vivo: busy, capacity, heavy
def _csv(v):
    return [x for x in str(v or "").split(",") if x]


def main_root():
    r = git("worktree", "list", "--porcelain")
    for line in r.stdout.splitlines():
        if line.startswith("worktree "):
            return line[len("worktree "):]
    die("nao estou dentro de um repositorio git")


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _wt_sh():
    return os.path.join(SCRIPTS_DIR, "wt.sh")


def _gh_json(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if r.returncode != 0:
        return None, r.stderr.strip()
    try:
        return json.loads(r.stdout or "null"), ""
    except ValueError:
        return None, "json invalido do gh"


def norm(p):
    p = p.strip().strip("`").split(":")[0]
    return p[2:] if p.startswith("./") else p


def _append_jsonl(filename, record):
    p = os.path.join(state_dir(), filename)
    record = {"ts": _now(), **record}
    with open(p, "a", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        fcntl.flock(fh, fcntl.LOCK_UN)
    return p


def _read_jsonl(filename):
    p = os.path.join(state_dir(), filename)
    if not os.path.isfile(p):
        return []
    out = []
    with open(p, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out
