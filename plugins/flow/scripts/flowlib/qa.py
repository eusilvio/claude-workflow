"""flowctl - qa (inclui `risk`: risco do diff que aciona a revisão adversarial). Parte de scripts/flowctl.py; o CLI continua sendo flowctl.py."""
import fcntl
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time

from .core import PORT_BASE, PORT_STEP, _Guard, die, git, load, parse_kv, save, state_dir
from .events import emit_run
from .qaenv import QAENV_MAX_PARTS
from .specs import issue_comment


QA_PART_PORTS = 3  # pares API/WEB extras por issue: +4/+5, +6/+7, +8/+9 (int usa +1/+2)


def _qa_dir(data, n):
    tmp = data.get("tmp") or os.path.join(state_dir(), "tmp", str(n))
    return os.path.join(tmp, "qa", f"round{data.get('round') or 1}")


def _md_sections(text):
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^#{2,3}\s+(.+?)\s*$", line)
        if m:
            cur = m.group(1).strip().lower()
            out.setdefault(cur, [])
            continue
        if cur is not None:
            out[cur].append(line)
    return out


def _table_rows(lines):
    rows = []
    for l in lines:
        t = l.strip()
        if not t.startswith("|") or re.match(r"^\|[\s:|-]+\|$", t):
            continue
        cells = [c.strip() for c in t.strip("|").split("|")]
        if cells and cells[0].lower() in ("criterion", "critério", "criterio", "case", "caso"):
            continue
        rows.append(cells)
    return rows


def _crit_key(cells):
    m = re.match(r"^\D*?(\d+)", cells[0] if cells else "")
    return (0, int(m.group(1))) if m else (1, cells[0] if cells else "")


def _find(sec, *names):
    for k, v in sec.items():
        if any(k.startswith(n) for n in names):
            return v
    return []


def qa_merge(n, data, sha, post):
    parts = data.get("qa_parts") or {}
    qd = _qa_dir(data, n)
    crit, edge, defects, findings, nottested, context, traps, missing, blocked = [], [], [], [], [], [], [], [], []
    for pid, p in parts.items():
        f = os.path.join(qd, f"{pid}.md")
        if p.get("state") == "blocked":
            blocked.append(f"{pid}: {p.get('note', 'sem motivo')}")
        if not os.path.isfile(f):
            missing.append(pid)
            continue
        sec = _md_sections(open(f, encoding="utf-8").read())
        crit += [r + [pid] for r in _table_rows(_find(sec, "criteria", "critérios", "criterios"))]
        edge += [r + [pid] for r in _table_rows(_find(sec, "edge", "casos de borda"))]
        for name, acc in (("defect", defects), ("defeito", defects), ("finding", findings), ("achado", findings),
                          ("not tested", nottested), ("não testado", nottested), ("nao testado", nottested)):
            for l in _find(sec, name):
                t = re.sub(r"^\s*(?:\d+\.|[-*])\s+", "", l).strip()
                if t:
                    acc.append(f"[{pid}] {t}")
        ctx = " ".join(l.strip() for l in _find(sec, "context", "contexto") if l.strip())
        if ctx:
            context.append(f"**{pid}** ({', '.join(p.get('criteria', [])) or 'checks globais'}): {ctx}")
        for l in _find(sec, "traps", "armadilhas"):
            if l.strip():
                traps.append(l.strip())
    crit.sort(key=_crit_key)
    res = lambda rows, v: sum(1 for r in rows if len(r) > 1 and r[1].upper().startswith(v))
    cp, cf, cu = res(crit, "PASS"), res(crit, "FAIL"), res(crit, "UNVERIFIED")
    ep, ef, eu = res(edge, "PASS"), res(edge, "FAIL"), res(edge, "UNVERIFIED")
    rnd = data.get("round") or 1
    if cf or ef:
        verdict = "FAIL"
    elif blocked or missing:
        verdict = "BLOCKED"
    else:
        verdict = "PASS"
    out = [f"## QA report - round {rnd} @ {sha}", "",
           f"**Verdict: {verdict}** ({cp} de {len(crit)} PASS, {cf} FAIL, {cu} UNVERIFIED · casos de borda: "
           f"{ep} PASS, {ef} FAIL, {eu} UNVERIFIED)", "",
           f"QA em {len(parts)} partes paralelas, cada uma no seu worktree e nas suas portas; "
           f"este relatório junta as partes (coluna Parte).", ""]
    out += [f"- {c}" for c in context] + ([""] if context else [])
    out += ["| Criterion | Result | Evidence | Parte |", "|---|---|---|---|"]
    out += [f"| {r[0]} | {r[1] if len(r) > 1 else ''} | {' | '.join(r[2:-1]) if len(r) > 3 else ''} | {r[-1]} |" for r in crit]
    if edge:
        out += ["", "### Edge cases", "", "| Case | Result | Evidence | Parte |", "|---|---|---|---|"]
        out += [f"| {r[0]} | {r[1] if len(r) > 1 else ''} | {' | '.join(r[2:-1]) if len(r) > 3 else ''} | {r[-1]} |" for r in edge]
    if defects:
        out += ["", "### Defects"] + [f"{i}. {d}" for i, d in enumerate(defects, 1)]
    if findings:
        out += ["", "### Findings outside the criteria"] + [f"{i}. {d}" for i, d in enumerate(findings, 1)]
    nt = nottested + [f"parte {m}: sem relatório parcial" for m in missing] + [f"parte bloqueada - {b}" for b in blocked]
    out += ["", "### Not tested"] + ([f"- {x}" for x in nt] or ["- nada fora do que as partes listaram"])
    if traps:
        out += ["", "Traps: " + " · ".join(dict.fromkeys(traps))]
    report = "\n".join(out) + "\n"
    os.makedirs(qd, exist_ok=True)
    rp = os.path.join(qd, "report.md")
    with open(rp, "w", encoding="utf-8") as fh:
        fh.write(report)
    print(f"relatorio: {rp}")
    if post:
        print(f"REPORT: {issue_comment(n, report)}")
    if verdict == "FAIL" and rnd >= 3:
        print("VERIFY:BLOCKED qa-loop-exhausted")
    elif verdict == "BLOCKED":
        print("VERIFY:BLOCKED " + ("; ".join(blocked) or "parte(s) sem relatorio: " + ", ".join(missing)))
    else:
        print(f"VERIFY:{verdict}")


def cmd_qapart(n, args):
    if not args:
        die("qapart <N> set|state|show|ls|clear|merge")
    action, rest = args[0], args[1:]
    if action in ("set", "state", "clear"):
        with _Guard():
            data = load(n)
            if data is None:
                die(f"issue {n} sem estado - rode init antes")
            parts = data.setdefault("qa_parts", {})
            if action == "clear":
                data.pop("qa_parts", None)
            elif action == "set":
                if not rest:
                    die("qapart set <id> criteria=... [scope=part|int]")
                pid, kv = rest[0], parse_kv(rest[1:])
                if "criteria" in kv:
                    kv["criteria"] = [x.strip() for x in str(kv["criteria"]).split(",") if x.strip()]
                cur = parts.get(pid, {"id": pid, "state": "planned", "criteria": []})
                cur.update(kv)
                cur.setdefault("scope", "part")
                # modo vivo: QA de parte testa a branch da parte no proprio WT, sem porta reservada
                shared = (data.get("qa_env") or {}).get("state") == "up" or str(data.get("live", "")) == "1"
                if shared and pid not in parts and cur["scope"] != "int" and len([p for p in parts.values() if p.get("scope") != "int"]) >= QAENV_MAX_PARTS:
                    die(f"no maximo {QAENV_MAX_PARTS} partes de QA alem da int")
                if "port_index" not in cur and not shared:
                    if cur["scope"] == "int":
                        cur["port_index"] = 0
                    else:
                        used = {p.get("port_index") for p in parts.values()}
                        free = [k for k in range(1, QA_PART_PORTS + 1) if k not in used]
                        if not free:
                            die(f"no maximo {QA_PART_PORTS} partes de QA alem da int (portas por issue)")
                        cur["port_index"] = free[0]
                parts[pid] = cur
            else:
                if len(rest) < 2:
                    die("qapart state <id> <planned|running|done|blocked> [k=v ...]")
                pid, st = rest[0], rest[1]
                if pid not in parts:
                    die(f"parte de QA {pid} nao existe na issue {n}")
                if st not in ("planned", "running", "done", "blocked"):
                    die(f"estado invalido: {st}")
                parts[pid]["state"] = st
                parts[pid].update(parse_kv(rest[2:]))
            save(n, data)
        if action == "clear":
            print(f"#{n}: QA sem partes")
            return
        p = data["qa_parts"][rest[0]]
        emit_run({"type": "qapart", "issue": int(n), "part": p["id"], "state": p.get("state"),
                  "scope": p.get("scope", "part"), "brief": p.get("brief", ""),
                  "done": sum(1 for x in data["qa_parts"].values() if x.get("state") in ("done", "blocked")),
                  "total": len(data["qa_parts"])})
        print(json.dumps(p, ensure_ascii=False))
        return
    data = load(n)
    if data is None:
        die(f"issue {n} sem estado", 1)
    parts = data.get("qa_parts") or {}
    if action == "show":
        pid = rest[0] if rest else die("qapart show <id>")
        if pid not in parts:
            die(f"parte de QA {pid} nao existe na issue {n}", 1)
        p = dict(parts[pid])
        slot = data.get("slot")
        env = data.get("qa_env") or {}
        if env.get("state") == "up":
            # ambiente compartilhado: app ja no ar, worktree so de leitura para as partes
            p.update(env.get("ports", {}))
            p["shared_env"] = {"wt": env["wt"], "sha": env.get("sha"), **env.get("vars", {})}
        elif slot:
            k = p.get("port_index", 0)
            base = PORT_BASE + slot * PORT_STEP
            p["FLOW_PORT_API"], p["FLOW_PORT_WEB"] = (base + 1, base + 2) if k == 0 else (base + 2 + 2 * k, base + 3 + 2 * k)
        qd = _qa_dir(data, n)
        p["FLOW_TMP"] = os.path.join(qd, pid)
        p["report_path"] = os.path.join(qd, f"{pid}.md")
        p["round"] = data.get("round") or 1
        p["others"] = {k: v.get("criteria", []) for k, v in parts.items() if k != pid}
        os.makedirs(p["FLOW_TMP"], exist_ok=True)
        print(json.dumps(p, ensure_ascii=False, indent=2))
    elif action == "ls":
        if not parts:
            print(f"#{n}: QA sem partes (um agente)")
            return
        for p in parts.values():
            print(f"{p['id']:<6} {p.get('scope', 'part'):<5} {p.get('state', '?'):<8} {','.join(p.get('criteria', [])) or '(checks globais)'}")
    elif action == "merge":
        kv = parse_kv([a for a in rest if "=" in a])
        qa_merge(n, data, kv.get("sha", "?"), "--post" in rest)
    else:
        die(f"acao desconhecida: qapart {action}")



# Caminhos que, tocados, pedem uma leitura adversarial além dos critérios da issue.
RISK_PATTERNS = [
    ("auth", re.compile(r"(^|/)(auth|login|session|token|jwt|oauth|password|permission|rbac|acl|policy|polic(y|ies))", re.I)),
    ("dinheiro", re.compile(r"(payment|billing|invoice|price|pricing|checkout|stripe|wallet|ledger|finance|tax)", re.I)),
    ("dados", re.compile(r"(migration|migrations/|schema|\.sql$|seed|drizzle|prisma|alembic)", re.I)),
    ("exclusao", re.compile(r"(delete|purge|destroy|cleanup|retention|gdpr|lgpd)", re.I)),
    ("concorrencia", re.compile(r"(queue|worker|cron|lock|mutex|concurren|race|retry|webhook)", re.I)),
    ("seguranca", re.compile(r"(crypto|secret|encrypt|sanitiz|csrf|cors|helmet|rate.?limit|upload)", re.I)),
]
RISK_FILES = 15
RISK_LINES = 400


def cmd_risk(args):
    """flowctl risk <base> [head]: "RISK:HIGH <motivos>" ou "RISK:NORMAL". Le o diff com git."""
    if not args:
        die("uso: risk <base> [head]")
    base, head = args[0], (args[1] if len(args) > 1 else "HEAD")
    r = git("diff", "--numstat", f"{base}...{head}")
    if r.returncode != 0:
        die(f"git diff falhou: {r.stderr.strip()[:160]}")
    files, total = [], 0
    for line in r.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        add, rem, path = parts
        total += (int(add) if add.isdigit() else 0) + (int(rem) if rem.isdigit() else 0)
        files.append(path)
    reasons = []
    for name, rx in RISK_PATTERNS:
        hits = [f for f in files if rx.search(f)]
        if hits:
            reasons.append(f"{name}:{hits[0]}" + (f"+{len(hits) - 1}" if len(hits) > 1 else ""))
    if len(files) >= RISK_FILES:
        reasons.append(f"{len(files)}-arquivos")
    if total >= RISK_LINES:
        reasons.append(f"{total}-linhas")
    print(f"RISK:HIGH {' '.join(reasons)}" if reasons else "RISK:NORMAL")
