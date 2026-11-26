#!/usr/bin/env python3
"""ablation - testa o efeito de uma skill ou de partes dela.

Inspirado no artigo da Uber: replay o mesmo prompt com e sem a skill (ou com
partes removidas), e um judge cego compara os resultados.

Modos:
  ablation.py skill <skill_dir>           lista as seções removíveis da skill
  ablation.py plan <skill_dir> [--full]   gera um plano de ablation (JSON)
  ablation.py compare <a.md> <b.md>       pede a um judge que compare dois outputs

O teste em si roda no agent do usuário (Claude Code, agy, etc). Este script
organiza o que testar e compara os resultados.

Uso típico:
  1. ablation.py plan skills/verify > .flow/ablation/verify.json
  2. Para cada variante no plano, rodar o prompt no agent e salvar o output
  3. ablation.py compare output-with.md output-without.md
"""
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def sections_of(text: str) -> list[dict]:
    """Extrai seções ## do body."""
    m = re.match(r"^---\n.*?\n---\n?(.*)", text, re.S)
    body = m.group(1) if m else text
    parts = []
    for match in re.finditer(r"^(#{2,3})\s+(.+)$", body, re.M):
        level = len(match.group(1))
        name = match.group(2).strip()
        start = match.start()
        parts.append({"name": name, "level": level, "start": start})
    # compute sizes
    for i, p in enumerate(parts):
        end = parts[i + 1]["start"] if i + 1 < len(parts) else len(body)
        content = body[p["start"]:end]
        p["lines"] = content.count("\n")
        p["tokens_est"] = len(content.split())  # rough estimate
    return parts


def cmd_skill(skill_dir: str):
    path = Path(skill_dir)
    if path.is_dir():
        path = path / "SKILL.md"
    if not path.exists():
        print(f"Arquivo não encontrado: {path}", file=sys.stderr)
        sys.exit(1)

    text = path.read_text(encoding="utf-8")
    secs = sections_of(text)
    total_lines = text.count("\n")

    print(f"Skill: {path}")
    print(f"Total: {total_lines} linhas")
    print(f"\nSeções removíveis para ablation:")
    print(f"{'Seção':<40} {'Nível':>5} {'Linhas':>6} {'~Tokens':>7} {'% do body':>8}")
    print("-" * 70)
    for s in secs:
        pct = (s["lines"] / total_lines * 100) if total_lines else 0
        removable = "✓" if s["lines"] > 5 else "·"
        print(f"{removable} {s['name']:<38} {'##' if s['level']==2 else '###':>5} {s['lines']:>6} {s['tokens_est']:>7} {pct:>7.1f}%")


def cmd_plan(skill_dir: str, full: bool = False):
    path = Path(skill_dir)
    if path.is_dir():
        path = path / "SKILL.md"
    if not path.exists():
        print(f"Arquivo não encontrado: {path}", file=sys.stderr)
        sys.exit(1)

    text = path.read_text(encoding="utf-8")
    secs = sections_of(text)
    total_lines = text.count("\n")

    variants = [
        {"id": "baseline", "description": "Full skill, unchanged", "remove": []},
        {"id": "no-skill", "description": "No skill at all", "remove": ["*"]},
    ]

    # Remove each major section (## level) one at a time
    for s in secs:
        if s["level"] == 2 and s["lines"] > 5:
            variants.append({
                "id": f"no-{s['name'].lower().replace(' ', '-')[:30]}",
                "description": f"Remove section '{s['name']}' ({s['lines']} lines)",
                "remove": [s["name"]],
            })

    if full:
        # Also test removing pairs of sections
        major = [s for s in secs if s["level"] == 2 and s["lines"] > 5]
        for i, a in enumerate(major):
            for b in major[i + 1:]:
                variants.append({
                    "id": f"no-{a['name'][:15]}-{b['name'][:15]}".lower().replace(" ", "-"),
                    "description": f"Remove '{a['name']}' + '{b['name']}'",
                    "remove": [a["name"], b["name"]],
                })

    plan = {
        "skill": str(path),
        "total_lines": total_lines,
        "sections": len(secs),
        "variants": variants,
        "instructions": {
            "1": "For each variant, create a modified SKILL.md with the named sections removed",
            "2": "Run the same 3-5 real prompts with each variant",
            "3": "Save each output to a file: <variant-id>-<prompt-id>.md",
            "4": "Run: ablation.py compare baseline-1.md no-section-1.md",
            "5": "A variant that wins or ties means that section can be trimmed",
        },
    }
    print(json.dumps(plan, indent=2, ensure_ascii=False))


def cmd_compare(file_a: str, file_b: str):
    a = Path(file_a)
    b = Path(file_b)
    if not a.exists() or not b.exists():
        print("Ambos os arquivos devem existir", file=sys.stderr)
        sys.exit(1)

    text_a = a.read_text(encoding="utf-8")
    text_b = b.read_text(encoding="utf-8")

    # Basic metrics
    tokens_a = len(text_a.split())
    tokens_b = len(text_b.split())
    lines_a = text_a.count("\n")
    lines_b = text_b.count("\n")

    print(f"Comparação: {a.name} vs {b.name}")
    print(f"  {a.name}: {lines_a} linhas, ~{tokens_a} tokens")
    print(f"  {b.name}: {lines_b} linhas, ~{tokens_b} tokens")
    print(f"  Diferença de tokens: {tokens_b - tokens_a:+d} ({(tokens_b/tokens_a*100 - 100):+.1f}%)" if tokens_a else "")
    print()
    print("Para um julgamento justo, peça a um LLM que compare os dois outputs")
    print("sem saber qual usou a skill completa. Use este prompt:")
    print()
    print("---")
    print("Compare os dois outputs abaixo para a mesma tarefa.")
    print("Qual é melhor? Responda: A wins, B wins, ou Tie.")
    print("Critérios: correção, completude, clareza, uso adequado de ferramentas.")
    print()
    print(f"## Output A")
    print(f"<conteúdo de {a.name}>")
    print()
    print(f"## Output B")
    print(f"<conteúdo de {b.name}>")
    print("---")


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip())
        sys.exit(0)

    cmd = sys.argv[1]
    if cmd == "skill":
        cmd_skill(sys.argv[2] if len(sys.argv) > 2 else ".")
    elif cmd == "plan":
        cmd_plan(sys.argv[2] if len(sys.argv) > 2 else ".", "--full" in sys.argv)
    elif cmd == "compare":
        if len(sys.argv) < 4:
            print("Uso: ablation.py compare <a.md> <b.md>", file=sys.stderr)
            sys.exit(1)
        cmd_compare(sys.argv[2], sys.argv[3])
    else:
        print(f"Comando desconhecido: {cmd}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
