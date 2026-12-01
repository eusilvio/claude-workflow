"""flowctl - merge. Parte de scripts/flowctl.py; o CLI continua sendo flowctl.py."""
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

from .core import _Guard, _gh_json, die, git, load, main_root, parse_kv, save, state_dir
from .qaenv import cmd_qaenv
from .specs import issue_close, issue_view, qa_reports
from .state import cmd_done


CI_BAD = {"FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE", "ERROR"}


CI_WAIT = {"PENDING", "QUEUED", "IN_PROGRESS", "EXPECTED", "WAITING", "REQUESTED"}


def _merge_out(line, code):
    print(line)
    sys.exit(code)


def _ci_state(rollup):
    bad, wait = [], []
    for c in rollup or []:
        name = c.get("name") or c.get("context") or "?"
        concl = (c.get("conclusion") or "").upper()
        st = (c.get("status") or c.get("state") or "").upper()
        if concl in CI_BAD or st in ("FAILURE", "ERROR"):
            bad.append(name)
        elif (not concl and st and st != "COMPLETED") or st in CI_WAIT:
            wait.append(name)
    return bad, wait


def _last_qa_report(n):
    data, err = issue_view(n)
    if not isinstance(data, dict):
        return None, None, err
    reps = qa_reports(data)
    return (reps[-1] if reps else ""), data.get("state"), ""


def _issue_worktrees(n):
    """Worktrees do pipeline desta issue: <base>/<repo>-wt/<N> e <N>-* (partes, QA, ambiente)."""
    root = main_root()
    base_dir = os.path.join(os.path.dirname(root), os.path.basename(root) + "-wt")
    out = []
    for line in git("worktree", "list", "--porcelain").stdout.splitlines():
        if line.startswith("worktree "):
            path = line[len("worktree "):]
            name = os.path.basename(path)
            if os.path.dirname(path) == base_dir and (name == str(n) or name.startswith(f"{n}-")):
                out.append(path)
    return out


def _update_base(base, head):
    root = main_root()
    cur = git("branch", "--show-current", cwd=root).stdout.strip()
    dirty = [l for l in git("status", "--porcelain", "--untracked-files=no", cwd=root).stdout.splitlines() if l.strip()]
    if cur == base:
        r = git("pull", "-q", "--ff-only", "origin", base, cwd=root)
        return f"checkout principal em {base}: " + ("atualizado" if r.returncode == 0 else "NAO atualizado (" + r.stderr.strip()[:120] + ")")
    if cur == head:
        if dirty:
            return f"checkout principal esta em {head} com mudancas: nao troquei de branch"
        r = git("checkout", "-q", base, cwd=root)
        r2 = git("pull", "-q", "--ff-only", "origin", base, cwd=root) if r.returncode == 0 else r
        return f"checkout principal voltou para {base}" + ("" if r2.returncode == 0 else " (pull falhou)")
    r = git("fetch", "-q", "origin", f"{base}:{base}", cwd=root)
    return f"checkout principal segue em {cur or '(detached)'}; {base} local " + ("atualizada" if r.returncode == 0 else "nao atualizada")


MERGE_AUTH_TTL = int(os.environ.get("FLOW_MERGE_AUTH_TTL") or flowopts.get("merge_auth_ttl_hours") * 3600)


def _merge_auth_path():
    return os.path.join(state_dir(), "merge-auth.json")


def merge_authorized(n):
    """Autorizacao que so o hook merge-auth.py grava quando a pessoa digita /flow:run --merge.

    Vale para um item quando: nao expirou; o item ainda nao foi mergeado com ela (consumo
    unico); e o item esta no escopo - os #N que a pessoa digitou no comando ou, sem #N
    (backlog, descricoes), so itens que entraram no flow depois da autorizacao. Item de
    um run antigo precisa ser nomeado de novo. Devolve (ok, motivo)."""
    try:
        with open(_merge_auth_path(), encoding="utf-8") as fh:
            auth = json.load(fh)
        at = int(auth.get("at") or 0)
    except (OSError, ValueError, AttributeError):
        return False, "merge-nao-autorizado (digite /flow:run --merge; o modelo nao consegue autorizar)"
    if time.time() - at > MERGE_AUTH_TTL:
        return False, "merge-autorizacao-expirada (digite /flow:run --merge de novo)"
    if str(n) in [str(c.get("issue")) for c in auth.get("consumed") or []]:
        return False, f"merge-autorizacao-ja-usada em #{n} (digite /flow:run #{n} --merge de novo)"
    items = auth.get("items")
    if items:
        if int(n) not in [int(i) for i in items]:
            return False, f"merge-fora-do-escopo: #{n} nao foi nomeado no /flow:run --merge"
        return True, ""
    data = load(n) or {}
    try:
        created = time.mktime(time.strptime(data.get("created", ""), "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        created = 0
    if created < at - 5:
        return False, f"merge-fora-do-escopo: #{n} e de um run anterior (digite /flow:run #{n} --merge)"
    return True, ""


def consume_merge_auth(n, sha):
    """Marca a autorizacao como usada por este item, com o sha mergeado."""
    p = _merge_auth_path()
    try:
        with open(p, encoding="utf-8") as fh:
            auth = json.load(fh)
    except (OSError, ValueError):
        return
    auth.setdefault("consumed", []).append({"issue": int(n), "sha": sha, "at": int(time.time())})
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(auth, fh)
    os.replace(tmp, p)


def cmd_merge(n, args):
    kv = parse_kv([a for a in args if "=" in a])
    dry = "--dry-run" in args
    if not dry:
        ok, why = merge_authorized(n)
        if not ok:
            _merge_out(f"MERGE:BLOCKED {why}", 1)
    data = load(n)
    if data is None:
        die(f"issue {n} sem estado", 1)
    pr = str(kv.get("pr") or data.get("pr") or "")
    m = re.search(r"(\d+)\s*$", pr.rstrip("/"))
    if not m:
        _merge_out("MERGE:BLOCKED sem-pr", 1)
    pr = m.group(1)
    info, err = _gh_json("pr", "view", pr, "--json",
                         "number,state,url,headRefName,baseRefName,headRefOid,mergeable,mergeStateStatus,statusCheckRollup,isCrossRepository")
    if info is None:
        _merge_out(f"MERGE:FAILED gh: {err[:160]}", 1)
    head, base = info["headRefName"], info["baseRefName"]
    if info["state"] == "CLOSED":
        _merge_out("MERGE:BLOCKED pr-fechado-sem-merge", 1)
    if info["state"] != "MERGED":
        bad, wait = _ci_state(info.get("statusCheckRollup"))
        if bad:
            _merge_out(f"MERGE:BLOCKED ci-vermelha {','.join(bad)[:160]}", 1)
        if wait:
            _merge_out(f"MERGE:WAIT ci-pending {','.join(wait)[:160]}", 3)
        report, _, err = _last_qa_report(n)
        if report is None:
            _merge_out(f"MERGE:FAILED gh: {err[:160]}", 1)
        if not report:
            _merge_out("MERGE:BLOCKED sem-qa-report", 1)
        vm = re.search(r"\*\*Verdict:\s*(PASS|FAIL|BLOCKED)", report)
        if not vm or vm.group(1) != "PASS":
            _merge_out(f"MERGE:BLOCKED qa-{(vm.group(1) if vm else 'sem-veredito').lower()}", 1)
        unv = [r for r in report.splitlines() if re.match(r"^\|.*\|\s*UNVERIFIED\s*\|", r)]
        if unv:
            ids = [re.sub(r"^\|\s*", "", u).split(" ")[0] for u in unv]
            _merge_out(f"MERGE:BLOCKED unverified {','.join(ids)[:160]}", 1)
        sm = re.search(r"^## QA report[^\n]*@\s*([0-9a-f]{7,40})", report, re.M)
        if not sm or not info["headRefOid"].startswith(sm.group(1)[:7]):
            _merge_out(f"MERGE:BLOCKED qa-desatualizado head {info['headRefOid'][:7]} != qa {sm.group(1)[:7] if sm else '?'}", 1)
        if info.get("mergeable") == "CONFLICTING":
            _merge_out("MERGE:CONFLICT", 1)
        if info.get("mergeStateStatus") == "BEHIND":
            _merge_out("MERGE:BEHIND", 1)
        if dry:
            _merge_out(f"MERGE:READY {info['url']}", 0)
        r = subprocess.run(["gh", "pr", "merge", pr, "--squash", "--delete-branch"], capture_output=True, text=True)
        if r.returncode != 0:
            again, _ = _gh_json("pr", "view", pr, "--json", "state")
            if not again or again.get("state") != "MERGED":
                _merge_out(f"MERGE:FAILED {(r.stderr or r.stdout).strip()[:200]}", 1)
    # limpeza: ambiente de QA, todos os worktrees da issue, branches locais
    if (data.get("qa_env") or {}).get("state") in ("up", "starting", "failed"):
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            cmd_qaenv(n, ["down"])
    removed = []
    for path in _issue_worktrees(n):
        r = git("worktree", "remove", "--force", path, cwd=main_root())
        if r.returncode == 0:
            removed.append(os.path.basename(path))
    git("worktree", "prune", cwd=main_root())
    if not info.get("isCrossRepository"):
        for b in [head] + [l.strip(" *+") for l in git("branch", "--list", f"{head}--*", cwd=main_root()).stdout.splitlines()]:
            if b:
                git("branch", "-D", b, cwd=main_root())
    note = _update_base(base, head)
    _, istate, _ = _last_qa_report(n)
    if istate == "OPEN":
        issue_close(n, f"Entregue em {base} via #{pr} (/flow:run --merge).")
    sha = ""
    after, _ = _gh_json("pr", "view", pr, "--json", "mergeCommit,url")
    if after and after.get("mergeCommit"):
        sha = (after["mergeCommit"].get("oid") or "")[:7]
    with _Guard():
        cur = load(n)
        cur["note"] = f"mergeado {sha}".strip()
        cur["merged"] = sha
        save(n, cur)
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        cmd_done(n, "done")
    print(f"worktrees removidos: {', '.join(removed) or '(nenhum)'}")
    print(note)
    consume_merge_auth(n, sha)
    _merge_out(f"MERGE:DONE {info['url']} {sha}".strip(), 0)
