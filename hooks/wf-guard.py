#!/usr/bin/env python3
"""Guardas deterministas do workflow wf (/spec -> /build -> /audit).

PreToolUse (Edit|Write|MultiEdit|NotebookEdit):
  - wf-implementer nao edita os testes travados pelo wf-test-writer
    (lista em <git-dir>/wf/locked-tests.txt). Teste errado vira
    `PIPELINE:BLOCKED test-dispute`, nao edicao.
  - wf-auditor nao edita nada, exceto o qa-playbook.

SubagentStop:
  - todo estagio wf-* termina com a sua linha de pipeline.
  - wf-implementer so termina em `PR: <url>` se existir
    <git-dir>/wf/checks-<sha>.log com RESULT: PASS para o HEAD limpo
    (gerado por ~/.claude/scripts/wf-checks.sh).

Estagio identificado por agent_type; sem ele, pela linha `Stage: wf-...` do
primeiro prompt do transcript. Fora do wf, nao interfere.
"""
import json
import os
import re
import subprocess
import sys

VERDICT = {
    "wf-test-writer": (re.compile(r"^(TESTS:(RED|NONE)\b.*|PIPELINE:(FAILED|BLOCKED)\b.*)\s*$"),
                       "TESTS:RED <n>, TESTS:NONE <motivo>, PIPELINE:FAILED <motivo> ou PIPELINE:BLOCKED <motivo>"),
    "wf-implementer": (re.compile(r"^(PR:\s*\S+|PIPELINE:(SKIPPED|FAILED|BLOCKED)\b.*)\s*$"),
                       "PR: <url>, PIPELINE:BLOCKED test-dispute <arquivo:linha> <motivo>, PIPELINE:SKIPPED <motivo> ou PIPELINE:FAILED <motivo>"),
    "wf-auditor": (re.compile(r"^VERIFY:(PASS|FAIL|BLOCKED\b.*)\s*$"),
                   "VERIFY:PASS, VERIFY:FAIL ou VERIFY:BLOCKED <motivo>"),
}


def read_transcript(path):
    entries = []
    try:
        with open(path or os.devnull, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        entries.append(json.loads(line))
                    except Exception:
                        pass
    except Exception:
        pass
    return entries


def texts(entry):
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return [content]
    if isinstance(content, list):
        return [c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"]
    return []


def first_prompt(entries):
    first = next((e for e in entries if e.get("type") == "user"), None)
    return "\n".join(texts(first)) if first else ""


def stage_of(data, entries):
    stage = data.get("agent_type") or ""
    if stage in VERDICT:
        return stage
    m = re.search(r"Stage:\s*(wf-[a-z-]+)", first_prompt(entries))
    return m.group(1) if m and m.group(1) in VERDICT else ""


def git(cwd, *args):
    try:
        return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:
        return ""


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}))
    sys.exit(0)


try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)

event = data.get("hook_event_name") or ""
entries = read_transcript(data.get("transcript_path") or data.get("agent_transcript_path"))
stage = stage_of(data, entries)
if not stage:
    sys.exit(0)

if event == "PreToolUse":
    tool_input = data.get("tool_input") or {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    if not path:
        sys.exit(0)
    path = os.path.realpath(path)
    if stage == "wf-auditor":
        if not path.endswith("docs/memory/qa-playbook.md"):
            deny("wf-auditor nunca edita codigo. Reporte `path:linha - problema - correcao` no QA report; quem corrige e o wf-implementer.")
        sys.exit(0)
    if stage == "wf-implementer":
        d = os.path.dirname(path)
        while d and not os.path.isdir(d):
            d = os.path.dirname(d)
        gitdir = git(d, "rev-parse", "--absolute-git-dir")
        top = git(d, "rev-parse", "--show-toplevel")
        lock = os.path.join(gitdir, "wf", "locked-tests.txt") if gitdir else ""
        if lock and os.path.isfile(lock):
            with open(lock, encoding="utf-8") as fh:
                locked = {os.path.realpath(os.path.join(top, l.strip())) for l in fh if l.strip()}
            if path in locked:
                deny("Este teste foi escrito pelo wf-test-writer e esta travado. Se ele estiver errado ou contradizer a issue, "
                     "termine com `PIPELINE:BLOCKED test-dispute <arquivo:linha> <por que>` e o orquestrador leva ao test-writer.")
    sys.exit(0)

if event != "SubagentStop" or data.get("stop_hook_active"):
    sys.exit(0)

pattern, hint = VERDICT[stage]
last_text = data.get("last_assistant_message") if isinstance(data.get("last_assistant_message"), str) else ""
for e in ([] if last_text else reversed(entries)):
    if e.get("type") == "assistant":
        t = "\n".join(x for x in texts(e) if x.strip())
        if t.strip():
            last_text = t
            break
lines = [l for l in last_text.strip().splitlines() if l.strip()]
last_line = lines[-1].strip() if lines else ""

if not pattern.match(last_line):
    sys.stderr.write(f"Estagio {stage}: termine AGORA com uma unica linha final, sozinha: {hint}.\n")
    sys.exit(2)

if stage == "wf-implementer" and last_line.startswith("PR:"):
    m = re.search(r"WT=(\S+)", first_prompt(entries))
    if not m:
        sys.exit(0)
    wt = m.group(1).rstrip(".,")
    gitdir = git(wt, "rev-parse", "--absolute-git-dir")
    sha = git(wt, "rev-parse", "--short", "HEAD")
    dirty = git(wt, "status", "--porcelain", "--untracked-files=no")
    log = os.path.join(gitdir, "wf", f"checks-{sha}.log") if gitdir and sha else ""
    result = ""
    if log and os.path.isfile(log):
        with open(log, encoding="utf-8") as fh:
            tail = [l.strip() for l in fh if l.strip()]
        result = tail[-1] if tail else ""
    if dirty or not result.startswith("RESULT: PASS"):
        why = "arvore com mudanca nao commitada" if dirty else (f"ultimo resultado: {result}" if result else f"sem log de checks para {sha}")
        sys.stderr.write(
            f"wf-implementer: PR so com os checks da issue verdes no HEAD ({why}). "
            f"Commite, rode `~/.claude/scripts/wf-checks.sh <N> {wt}`, corrija o que falhar, push, e so entao termine com `PR: <url>`. "
            "Se um check nao puder passar, termine com `PIPELINE:FAILED check <id>`.\n")
        sys.exit(2)

sys.exit(0)
