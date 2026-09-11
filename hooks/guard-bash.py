#!/usr/bin/env python3
"""PreToolUse(Bash): guardrails mecanicos do pipeline de issues.

1. Nunca commitar com trailer de co-autoria de IA (Co-Authored-By e variantes).
2. Dentro de um subagente, nunca fazer merge de PR nem push na branch default.
   Merge e o unico passo irreversivel do fluxo e pertence a sessao principal
   (/close-issue-dev pede confirmacao humana).
3. Em qualquer contexto, nunca force-push na branch default.

Le o JSON do hook em stdin. Sem campo esperado -> nao interfere.
"""
import json
import re
import sys


def deny(reason: str) -> None:
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }))
    sys.exit(0)


try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)

cmd = (data.get("tool_input") or {}).get("command") or ""
if not cmd:
    sys.exit(0)

in_subagent = bool(data.get("agent_type") or data.get("agent_id"))

if re.search(r"\bgit\s+commit\b", cmd) and re.search(r"co-?authored-?by", cmd, re.I):
    deny("Commit com trailer de co-autoria de IA e proibido neste ambiente. "
         "Remova o trailer Co-Authored-By e commite de novo.")

DEFAULT = r"(main|master)"
push_default = re.search(rf"\bgit\s+push\b[^|&;]*\b(?:\S+:)?{DEFAULT}\b(?!\S)", cmd)
force = re.search(r"\bgit\s+push\b[^|&;]*(--force\b|-f\b|--force-with-lease\b)", cmd)
merge = re.search(r"\bgh\s+pr\s+merge\b", cmd)

if push_default and force:
    deny("Force-push na branch default e proibido.")

if in_subagent and (merge or push_default):
    deny("Subagente nao faz merge nem push na branch default. Entregue ate o PR aberto "
         "e termine com a linha `PR: <url>`; o merge e feito pela sessao principal via /close-issue-dev.")

sys.exit(0)
