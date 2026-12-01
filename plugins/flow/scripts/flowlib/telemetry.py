"""flowctl - telemetry. Parte de scripts/flowctl.py; o CLI continua sendo flowctl.py."""
import fcntl
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time

from .core import _Guard, _append_jsonl, _read_jsonl, die, parse_kv
from .specs import _opt


def cmd_backlog(path, action, rest):
    if not os.path.isfile(path):
        die(f"backlog {path} nao existe", 1)
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    if action == "pending":
        for i, l in enumerate(lines, 1):
            m = re.match(r"^- \[ \] (fix|feat): (.+)$", l)
            if m:
                print(f"{i}\t{m.group(1)}\t{m.group(2).strip()}")
        return
    if action == "mark":
        if len(rest) < 3:
            die("uso: backlog <arquivo> mark <linha> <x|?|!> <nota>")
        ln, mark, note = int(rest[0]), rest[1], " ".join(rest[2:])
        if mark not in ("x", "?", "!"):
            die("marca deve ser x, ? ou !")
        if not (1 <= ln <= len(lines)) or not lines[ln - 1].startswith("- [ ] "):
            die(f"linha {ln} nao e um item pendente", 1)
        lines[ln - 1] = f"- [{mark}] " + lines[ln - 1][6:] + f" ({note})"
        with _Guard():
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines))
        print(lines[ln - 1])
        return
    die("acoes: pending | mark")


def cmd_papercut(n, pairs):
    kv = parse_kv(pairs)
    for req in ("skill", "what_tried", "expected", "actual"):
        if not kv.get(req):
            die(f"papercut: campo obrigatorio '{req}' ausente")
    rec = {
        "issue": int(n) if str(n).isdigit() else 0,
        "skill": kv["skill"],
        "what_tried": kv["what_tried"],
        "expected": kv["expected"],
        "actual": kv["actual"],
        "suggested_fix": kv.get("suggested_fix", ""),
        "workaround": kv.get("workaround", ""),
        "stage": kv.get("stage", ""),
        "severity": kv.get("severity", "friction"),
    }
    p = _append_jsonl("papercuts.jsonl", rec)
    print(f"PAPERCUT:OK {p}")


def cmd_papercuts(args):
    skill_f = _opt(args, "--skill")
    sev_f = _opt(args, "--severity")
    last_n = int(_opt(args, "--last", "0") or 0)
    rows = _read_jsonl("papercuts.jsonl")
    if skill_f:
        rows = [r for r in rows if skill_f in r.get("skill", "")]
    if sev_f:
        rows = [r for r in rows if r.get("severity") == sev_f]
    if last_n > 0:
        rows = rows[-last_n:]
    if not rows:
        print("(nenhum papercut)")
        return
    for r in rows:
        iss = f"#{r['issue']}" if r.get("issue") else "-"
        print(f"[{r.get('ts', '?')}] {r.get('severity', '?'):<8} {iss:<6} {r.get('skill', '?')}: {r.get('what_tried', '')[:60]} -> {r.get('actual', '')[:60]}")


def cmd_metric(n, stage, pairs):
    kv = parse_kv(pairs)
    rec = {"issue": int(n) if str(n).isdigit() else 0, "stage": stage}
    for k in ("tokens", "cost", "latency", "tool_calls", "tool_errors"):
        if k in kv:
            try:
                rec[k] = float(kv[k]) if k in ("cost", "latency") else int(kv[k])
            except ValueError:
                rec[k] = kv[k]
    p = _append_jsonl("metrics.jsonl", rec)
    print(f"METRIC:OK {stage} #{rec['issue']} -> {p}")


def cmd_report(args):
    skill_f = _opt(args, "--skill")
    last_n = int(_opt(args, "--last", "0") or 0)
    rows = _read_jsonl("metrics.jsonl")
    if skill_f:
        rows = [r for r in rows if r.get("stage") == skill_f]
    if last_n > 0:
        rows = rows[-last_n:]
    if not rows:
        print("(nenhuma metrica registrada)")
        return
    by_stage = {}
    for r in rows:
        st = r.get("stage", "?")
        agg = by_stage.setdefault(st, {"count": 0, "tokens": 0, "cost": 0.0, "latency": 0.0, "tool_calls": 0, "tool_errors": 0})
        agg["count"] += 1
        agg["tokens"] += int(r.get("tokens") or 0)
        agg["cost"] += float(r.get("cost") or 0.0)
        agg["latency"] += float(r.get("latency") or 0.0)
        agg["tool_calls"] += int(r.get("tool_calls") or 0)
        agg["tool_errors"] += int(r.get("tool_errors") or 0)
    print(f"{'stage':<14} {'runs':>5} {'tokens':>10} {'cost($)':>9} {'lat(s)':>8} {'calls':>7} {'errs':>6}")
    for st, a in sorted(by_stage.items()):
        print(f"{st:<14} {a['count']:>5} {a['tokens']:>10} {a['cost']:>9.4f} {a['latency']:>8.1f} {a['tool_calls']:>7} {a['tool_errors']:>6}")
