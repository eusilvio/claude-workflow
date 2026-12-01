#!/usr/bin/env python3
"""SubagentStop: um estagio do pipeline nao termina sem a linha de veredito.

flow:qa precisa terminar em VERIFY:PASS / VERIFY:FAIL / VERIFY:BLOCKED <motivo>.
flow:implementer precisa terminar em PR: <url> / PIPELINE:SKIPPED <motivo> /
PIPELINE:FAILED <motivo>. flow:spec precisa terminar em ISSUE:<n> /
PIPELINE:SKIPPED <motivo> / PIPELINE:FAILED <motivo>. Sem a linha, o orquestrador descarta o round inteiro
como `no-verdict`. Este hook devolve o agente ao trabalho com a instrucao exata.

Identifica o estagio pelo agent_type do hook; sem esse campo, pela linha de
argumentos que o orquestrador escreve no primeiro prompt ("Arguments for the
verify skill" / "implement skill" / "issue skill" / "feature skill"). Citar
flow:qa no meio de um prompt qualquer nao transforma o agente em QA.
"""
import json
import os
import re
import sys

# ASK:/ANSWER: sao a ponte implementador <-> QA (o orquestrador repassa);
# CONTRACT:/SLICE:/QAPART: sao as linhas das partes de /flow:run.
# WAIT: <par> <o que> (modo vivo, --realtime): o agente mandou mensagem direta ao par e
# encerra o turno esperando a resposta dele.
BRIDGE = r"|(ASK|ANSWER|WAIT):\s*\S.*"
PATTERNS = {
    "flow:qa": re.compile(r"^(VERIFY:(PASS|FAIL|BLOCKED\b.*)|QAPART:(PASS|FAIL|BLOCKED)\s+\S+.*" + BRIDGE + r")\s*$"),
    "flow:implementer": re.compile(r"^(PR:\s*\S+|PIPELINE:(SKIPPED|FAILED)\b.*|(CONTRACT|SLICE):DONE\s+\S+.*" + BRIDGE + r")\s*$"),
    "flow:spec": re.compile(r"^(ISSUE:\d+|PIPELINE:(SKIPPED|FAILED)\b.*)\s*$"),
    "flow:spec-reviewer": re.compile(r"^SPECREVIEW:(OK|CHANGES\s+\d+)\s*$"),
}
HINTS = {
    "flow:qa": "VERIFY:PASS, VERIFY:FAIL, VERIFY:BLOCKED <motivo>, QAPART:<PASS|FAIL|BLOCKED> <parte>, ASK: <pergunta>, ANSWER: <resumo> ou WAIT: <par> <o que>",
    "flow:implementer": "PR: <url>, PIPELINE:SKIPPED <motivo>, PIPELINE:FAILED <motivo>, CONTRACT:DONE/SLICE:DONE <branch> <sha>, ASK: <pergunta>, ANSWER: <resumo> ou WAIT: <par> <o que>",
    "flow:spec": "ISSUE:<numero>, PIPELINE:SKIPPED <motivo> ou PIPELINE:FAILED <motivo>",
    "flow:spec-reviewer": "SPECREVIEW:OK ou SPECREVIEW:CHANGES <quantos>",
}

try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)

if data.get("stop_hook_active"):
    sys.exit(0)

# Codex: SubagentStop traz last_assistant_message e agent_transcript_path
codex_last = data.get("last_assistant_message")
transcript = data.get("transcript_path") or data.get("agent_transcript_path")
if not transcript and codex_last is None:
    sys.exit(0)

entries = []
try:
    with open(transcript or os.devnull, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except Exception:
                pass
except Exception:
    sys.exit(0)


def texts(entry):
    msg = entry.get("message") or {}
    content = msg.get("content")
    if isinstance(content, str):
        return [content]
    if isinstance(content, list):
        return [c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"]
    return []


stage = data.get("agent_type") or ""
# Claude Code entrega o agente de plugin com namespace (flow:qa); o espelho do
# Codex/agy entrega flow-qa (ou qa, versao antiga). Todos valem.
stage = {"qa": "flow:qa", "flow-qa": "flow:qa",
         "implementer": "flow:implementer", "flow-implementer": "flow:implementer",
         "spec": "flow:spec", "flow-spec": "flow:spec"}.get(stage, stage)
if stage not in PATTERNS:
    first_user = next((e for e in entries if e.get("type") == "user"), None)
    blob = "\n".join(texts(first_user)) if first_user else ""
    if re.search(r"Arguments for the verify skill", blob):
        stage = "flow:qa"
    elif re.search(r"Arguments for the implement skill", blob):
        stage = "flow:implementer"
    elif re.search(r"Arguments for the (issue|feature) skill", blob):
        stage = "flow:spec"
    else:
        sys.exit(0)

last_text = codex_last if isinstance(codex_last, str) else ""
for e in ([] if last_text else reversed(entries)):
    if e.get("type") == "assistant":
        t = "\n".join(x for x in texts(e) if x.strip())
        if t.strip():
            last_text = t
            break

lines = [l for l in last_text.strip().splitlines() if l.strip()]
last_line = lines[-1].strip() if lines else ""
if PATTERNS[stage].match(last_line):
    sys.exit(0)

sys.stderr.write(
    f"Estagio {stage}: sua resposta nao terminou com a linha de veredito. "
    f"Termine AGORA com uma unica linha final, sozinha, exatamente no formato: {HINTS[stage]}. "
    "Sem texto depois dela.\n"
)
sys.exit(2)
