#!/usr/bin/env python3
"""SessionStart(compact): devolve ao contexto o que nao pode se perder na compactacao.

Depois de compactar, o Claude Code reanexa so os primeiros 5.000 tokens de cada
skill invocada. Este hook reinjeta as regras do pipeline que nao dobram e o quadro
atual (`flowctl ls`), mas so quando ha itens do flow ativos neste repo: fora disso
fica calado.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FLOWCTL = os.path.join(os.path.dirname(HERE), "scripts", "flowctl.py")

RULES = """flow - regras que continuam valendo depois da compactacao:
- Quem escreve a spec nao implementa, quem implementa nao avalia, quem avalia nao edita codigo. O orquestrador nunca faz o trabalho de um estagio.
- Cada estagio termina com a linha de veredito sozinha (ISSUE:<n>, PR: <url>, VERIFY:PASS|FAIL|BLOCKED, PIPELINE:SKIPPED|FAILED). Prosa nao vale como veredito.
- Merge so por /flow:merge, ou por /flow:run --merge quando a pessoa digitou a flag (flowctl merge confere). Sem isso a cadeia para em `ready`.
- No maximo 3 rodadas de QA por item; o mesmo criterio falhando com a mesma evidencia depois de um fix e spec-suspect: pare o item.
- Estado de cada item mora no flowctl (`flowctl.py get <n>`); releia antes de agir em vez de confiar na memoria. Instrucoes detalhadas: releia a skill do comando em uso e as references/ que ela cita."""


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    if data.get("source") not in (None, "compact"):
        return
    cwd = data.get("cwd") or os.getcwd()
    try:
        r = subprocess.run([sys.executable, FLOWCTL, "ls"], cwd=cwd, capture_output=True, text=True, timeout=10)
    except Exception:
        return
    board = (r.stdout or "").strip()
    if r.returncode != 0 or not board or "nenhuma" in board.lower() or "(vazio)" in board.lower():
        return
    text = f"{RULES}\n\nQuadro atual (`flowctl ls`):\n{board}"
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
