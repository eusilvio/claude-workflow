"""flowctl - slices. Parte de scripts/flowctl.py; o CLI continua sendo flowctl.py."""
import fcntl
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time

from .core import ACTIVE, SHARED_HINT, _Guard, all_runs, die, git, load, norm, parse_kv, save, state_dir
from .events import emit_run


def _norm_path(p):
    p = p.strip().strip("`")
    p = re.sub(r"(/\*\*.*|/\*.*|\*.*)$", "", p)  # glob -> prefixo
    return p.rstrip("/")


def _covers(a, b):
    """True se o caminho a contem b (ou sao iguais)."""
    return a == b or b.startswith(a + "/") or a == ""


def cmd_slice(n, args):
    if not args:
        die("slice <N> set|state|show|ls|check|clear")
    action, rest = args[0], args[1:]
    if action in ("set", "state", "clear"):
        with _Guard():
            data = load(n)
            if data is None:
                die(f"issue {n} sem estado - rode init antes")
            slices = data.setdefault("slices", {})
            if action == "clear":
                data.pop("slices", None)
            elif action == "set":
                if not rest:
                    die("slice set <id> k=v ...")
                sid, kv = rest[0], parse_kv(rest[1:])
                cur = slices.get(sid, {"id": sid, "state": "planned"})
                for k in ("paths", "criteria"):
                    if k in kv:
                        kv[k] = [x.strip() for x in str(kv[k]).split(",") if x.strip()]
                cur.update(kv)
                cur.setdefault("role", "part")
                slices[sid] = cur
            else:
                if len(rest) < 2:
                    die("slice state <id> <planned|running|done|failed|blocked> [k=v ...]")
                sid, st = rest[0], rest[1]
                if sid not in slices:
                    die(f"parte {sid} nao existe na issue {n}")
                if st not in ("planned", "running", "done", "failed", "blocked"):
                    die(f"estado invalido: {st}")
                slices[sid]["state"] = st
                slices[sid].update(parse_kv(rest[2:]))
            save(n, data)
        if action != "clear":
            sid = rest[0]
            sl = data["slices"][sid]
            emit_run({"type": "slice", "issue": int(n), "slice": sid, "role": sl.get("role"), "state": sl.get("state"),
                      "brief": sl.get("brief", ""), "pair": sl.get("pair", ""),
                      "done": sum(1 for x in data["slices"].values() if x.get("state") == "done"),
                      "total": len(data["slices"])})
            print(json.dumps(sl, ensure_ascii=False))
        else:
            emit_run({"type": "slice", "issue": int(n), "slice": None, "state": "cleared", "done": 0, "total": 0})
            print(f"#{n}: corte apagado")
        return
    if action == "regions" and "--lint" in rest:
        slice_regions(n, {}, {}, rest)
    data = load(n)
    if data is None:
        die(f"issue {n} sem estado", 1)
    slices = data.get("slices") or {}
    if action == "show":
        sid = rest[0] if rest else die("slice show <id>")
        if sid not in slices:
            die(f"parte {sid} nao existe na issue {n}", 1)
        sl = dict(slices[sid])
        sl["issue"] = int(n)
        sl["issue_branch"] = data.get("branch", "")
        sl["others"] = {k: v.get("paths", []) for k, v in slices.items() if k != sid}
        sl["shared_requests"] = os.path.join(data.get("tmp") or os.path.join(state_dir(), "tmp", str(n)), "slices", f"{sid}.shared.md")
        print(json.dumps(sl, ensure_ascii=False, indent=2))
    elif action == "ls":
        if "--json" in rest:
            print(json.dumps(list(slices.values()), ensure_ascii=False, indent=2))
            return
        if not slices:
            print(f"#{n}: sem corte (um implementador)")
            return
        for sl in slices.values():
            print(f"{sl['id']:<6} {sl.get('role', 'part'):<8} {sl.get('state', '?'):<8} "
                  f"{','.join(sl.get('criteria', [])) or '-':<24} {', '.join(sl.get('paths', []))}")
    elif action == "regions":
        slice_regions(n, data, slices, rest)
    elif action == "check":
        parts = [(k, [_norm_path(p) for p in v.get("paths", [])]) for k, v in slices.items()]
        roles = {k: v.get("role", "part") for k, v in slices.items()}
        live = str(data.get("live", "")) in ("1", "true", "yes")
        bad = []
        for i, (a, pa) in enumerate(parts):
            for b, pb in parts[i + 1:]:
                for x in pa:
                    for y in pb:
                        if _covers(x, y) or _covers(y, x):
                            bad.append(f"{a} x {b}\t{x} <-> {y}")
            for x in pa if not live and roles.get(a) != "contract" else []:
                if any(h in x.split("/")[-1] for h in SHARED_HINT):
                    bad.append(f"{a}\t{x} e arquivo compartilhado: fica com o integrador")
        for l in bad:
            print(l)
        if not bad:
            print(f"SLICE:OK {len(parts)} parte(s)")
        sys.exit(1 if bad else 0)
    else:
        die(f"acao desconhecida: slice {action}")


# ---------------------------------------------------------------- modo vivo: regioes
REGION_RE = re.compile(r"@flow-part\s+(\S+)\s+(begin|end)\b")


REGION_GAP = 3


def _regions(text):
    """{parte: [(linha_begin, linha_end)]} (1-based) e erros de pareamento."""
    out, errs, open_ = {}, [], {}
    for i, line in enumerate(text.splitlines(), 1):
        m = REGION_RE.search(line)
        if not m:
            continue
        pid, kind = m.groups()
        if kind == "begin":
            if pid in open_:
                errs.append(f"linha {i}: regiao {pid} aberta de novo (begin sem end na linha {open_[pid]})")
            open_[pid] = i
        else:
            if pid not in open_:
                errs.append(f"linha {i}: end da regiao {pid} sem begin")
            else:
                out.setdefault(pid, []).append((open_.pop(pid), i))
    errs += [f"linha {ln}: regiao {pid} sem end" for pid, ln in open_.items()]
    return out, errs


def _gap_errors(regs):
    spans = sorted((b, e, pid) for pid, rs in regs.items() for b, e in rs)
    errs = []
    for (b1, e1, p1), (b2, e2, p2) in zip(spans, spans[1:]):
        if b2 - e1 - 1 < REGION_GAP:
            errs.append(f"regioes {p1} (fim {e1}) e {p2} (inicio {b2}) com menos de {REGION_GAP} linhas entre elas")
    return errs


def _hunks(repo, base, branch, path):
    r = git("diff", "-U0", f"{base}...{branch}", "--", path, cwd=repo)
    out = []
    for m in re.finditer(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", r.stdout, re.M):
        out.append((int(m.group(1)), int(m.group(2)) if m.group(2) is not None else 1))
    return out


def slice_regions(n, data, slices, rest):
    repo = os.getcwd()
    opt = {}
    flags, pos = {}, []
    i = 0
    while i < len(rest):
        if rest[i] in ("--base", "--branch", "--ref") and i + 1 < len(rest):
            flags[rest[i]] = rest[i + 1]
            i += 2
        else:
            pos.append(rest[i])
            i += 1
    if "--lint" in pos:
        ref = flags.get("--ref", "HEAD")
        g = git("grep", "-l", "@flow-part", ref, cwd=repo)
        bad = []
        for f in [l.split(":", 1)[-1] for l in g.stdout.splitlines() if l]:
            txt = git("show", f"{ref}:{f}", cwd=repo).stdout
            regs, errs = _regions(txt)
            bad += [f"{f}: {e}" for e in errs + _gap_errors(regs)]
        for l in bad:
            print(l)
        if not bad:
            print("REGIONS:OK")
        sys.exit(1 if bad else 0)
    if not pos:
        die("slice regions <id> [--base REF] [--branch REF]  |  slice regions --lint [--ref REF]")
    sid = pos[0]
    if sid not in slices:
        die(f"parte {sid} nao existe na issue {n}", 1)
    sl = slices[sid]
    issue_branch = data.get("branch", "")
    contract = slices.get("p0") or {}
    base = flags.get("--base") or sl.get("base") or contract.get("sha") or (f"origin/{issue_branch}" if issue_branch else "")
    branch = flags.get("--branch") or sl.get("branch") or (f"{issue_branch}--{sid}" if issue_branch else "HEAD")
    if not base:
        die("sem base: passe --base REF (a issue ainda nao tem branch nem contrato)")
    own = [_norm_path(p) for p in sl.get("paths", [])]
    d = git("diff", "--name-only", f"{base}...{branch}", cwd=repo)
    if d.returncode != 0:
        die(f"git diff {base}...{branch} falhou: {d.stderr.strip()}", 2)
    bad, checked = [], 0
    for f in [l for l in d.stdout.splitlines() if l]:
        checked += 1
        if any(_covers(p, f) for p in own):
            continue
        txt = git("show", f"{branch}:{f}", cwd=repo)
        if txt.returncode != 0:
            bad.append(f"{f}\tapagado fora dos caminhos de {sid}")
            continue
        regs, errs = _regions(txt.stdout)
        mine = regs.get(sid, [])
        if not mine:
            bad.append(f"{f}\tfora dos caminhos de {sid} e sem regiao '@flow-part {sid}' (peca ao dono do contrato: ASK:)")
            continue
        for e in errs:
            bad.append(f"{f}\t{e}")
        for start, cnt in _hunks(repo, base, branch, f):
            last = start + max(cnt, 1) - 1
            ok = any((b < start and last < e) if cnt else (b <= start < e) for b, e in mine)
            if not ok:
                bad.append(f"{f}:{start}\tmudanca fora da regiao de {sid}")
        base_txt = git("show", f"{base}:{f}", cwd=repo).stdout
        if _regions(base_txt)[0].get(sid) is None:
            bad.append(f"{f}\ta regiao de {sid} nao existe no contrato (base): quem a criou foi a parte")
        bad += [f"{f}\t{e}" for e in _gap_errors(regs)]
    for l in bad:
        print(l)
    if not bad:
        print(f"SLICE:REGIONS:OK {sid} ({checked} arquivo(s) no diff)")
    sys.exit(1 if bad else 0)


def cmd_files(n, paths):
    with _Guard():
        data = load(n)
        if data is None:
            die(f"issue {n} sem estado - rode init antes")
        files = set(data.get("files") or [])
        files.update(norm(p) for p in paths if p.strip())
        data["files"] = sorted(files)
        save(n, data)
    print(f"#{n}: {len(data['files'])} arquivo(s)")


def cmd_overlap(n):
    data = load(n)
    if data is None:
        die(f"issue {n} sem estado", 1)
    mine = set(data.get("files") or [])
    hits = []
    for r in all_runs():
        if str(r.get("issue")) == str(n) or r.get("stage") not in ACTIVE - {"queued"}:
            continue
        common = mine & set(r.get("files") or [])
        if common:
            hits.append((r["issue"], sorted(common)))
    for issue, common in hits:
        print(f"#{issue}\t{', '.join(common[:8])}{' ...' if len(common) > 8 else ''}")
    emit_run({"type": "wait", "issue": int(n), "on": [h[0] for h in hits],
              "files": sorted({f for h in hits for f in h[1]})[:5]})
    sys.exit(1 if hits else 0)
