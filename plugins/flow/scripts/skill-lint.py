#!/usr/bin/env python3
"""skill-lint - checks pass/fail para SKILL.md do plugin flow.

Regras destiladas do artigo da Uber + padrões do plugin. Roda no sync-agy.py
antes de gerar as cópias, ou sozinho como pre-commit.

Uso:
  skill-lint.py [--fix] [skill_dir ...]
    sem args: confere todas as skills em ../skills/ e ../agents/
    --fix: corrige o que é mecânico (body-under-500 não é fixável automaticamente)

Exit: 0 se tudo passar, 1 se algum check falhar.
"""
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

# skills que são estágios do pipeline e devem ter verdict line
STAGE_SKILLS = {"implement", "verify", "run", "merge", "release"}
AGENT_STAGES = {"implementer", "qa", "spec", "explorer", "log-reader"}

# ---------- checks

def check_frontmatter(path: Path, text: str) -> list[str]:
    """Frontmatter deve ter name e description."""
    errs = []
    m = re.match(r"^---\n(.*?)\n---", text, re.S)
    if not m:
        errs.append("FAIL frontmatter: sem bloco ---/--- no início")
        return errs
    fm = m.group(1)
    if not re.search(r"^name:", fm, re.M):
        errs.append("FAIL frontmatter: campo 'name' ausente")
    if not re.search(r"^description:", fm, re.M):
        errs.append("FAIL frontmatter: campo 'description' ausente")
    return errs


def check_numbered_steps(path: Path, body: str) -> list[str]:
    """Cada ## step deve ter um número e um objetivo claro."""
    headers = re.findall(r"^#{2}\s+(.+)$", body, re.M)
    if not headers:
        return []  # skill sem steps (agents, support skills) - ok
    numbered = sum(1 for h in headers if re.match(r"^\d+[\.\)]?\s", h.strip()))
    total = len(headers)
    if total >= 3 and numbered < total * 0.5:
        return [f"WARN numbered-steps: {numbered}/{total} headers com número - considere numerar todos"]
    return []


def check_error_recovery(path: Path, body: str) -> list[str]:
    """Skills de stage devem ter seção de error recovery ou tabela de erros."""
    name = path.parent.name
    if name not in STAGE_SKILLS:
        return []
    patterns = [
        r"error.recovery", r"recupera", r"se falhar", r"if.*fail",
        r"PIPELINE:FAILED", r"PIPELINE:SKIPPED", r"VERIFY:BLOCKED",
        r"error.handling", r"fallback"
    ]
    for p in patterns:
        if re.search(p, body, re.I):
            return []
    return [f"WARN error-recovery: skill de stage '{name}' sem seção de error recovery"]


def check_no_try_again(path: Path, body: str) -> list[str]:
    """'try again' / 'retry' sem condição de saída é proibido."""
    errs = []
    for m in re.finditer(r"(?:try again|retry|tente novamente|repita)", body, re.I):
        # ok se tem uma condição perto (until, if, when, at most, cap, limit, max)
        ctx = body[max(0, m.start()-100):m.end()+100]
        if not re.search(r"until|if|when|at most|cap|limit|max|\d+ (?:times|vezes|rounds)", ctx, re.I):
            line = body[:m.start()].count("\n") + 1
            errs.append(f"WARN no-try-again: linha ~{line} - '{m.group()}' sem condição de saída")
    return errs


def check_body_length(path: Path, body: str) -> list[str]:
    """O body (sem frontmatter e sem referências) deve ter <500 linhas."""
    lines = body.strip().split("\n")
    if len(lines) > 500:
        return [f"WARN body-under-500: {len(lines)} linhas no body (limite recomendado: 500)"]
    return []


def check_verdict_line(path: Path, body: str) -> list[str]:
    """Skills de stage/agent devem documentar suas verdict lines."""
    name = path.parent.name
    is_stage = name in STAGE_SKILLS
    is_agent = name in AGENT_STAGES or path.parent.parent.name == "agents"
    if not is_stage and not is_agent:
        return []
    patterns = [
        r"PIPELINE:", r"VERIFY:", r"QAPART:", r"CONTRACT:DONE",
        r"SLICE:DONE", r"ISSUE:\d", r"PR:", r"ASK:", r"ANSWER:",
        r"MERGE:", r"last line"
    ]
    for p in patterns:
        if re.search(p, body):
            return []
    return [f"WARN has-verdict-line: skill/agent '{name}' não documenta nenhuma verdict line"]


def check_script_over_llm(path: Path, body: str) -> list[str]:
    """Lógica determinística que poderia estar em script."""
    # Heurística: se o body tem >3 blocos de código com cálculos/loops determinísticos
    # e nenhuma referência a scripts do plugin, pode ser candidato a code mode
    has_scripts = bool(re.search(r"flowctl\.py|codemap\.py|brain\.py|wt\.sh", body))
    code_blocks = re.findall(r"```(?:bash|sh|python)?\n(.*?)```", body, re.S)
    deterministic = sum(1 for b in code_blocks
                       if re.search(r"for |while |if \[|awk |sed |grep ", b)
                       and len(b.strip().split("\n")) > 5)
    if deterministic >= 3 and not has_scripts:
        return ["INFO script-over-llm: >3 blocos de lógica determinística sem referência a scripts - candidato a code mode"]
    return []


# ---------- runner

CHECKS = [
    check_frontmatter,
    check_numbered_steps,
    check_error_recovery,
    check_no_try_again,
    check_body_length,
    check_verdict_line,
    check_script_over_llm,
]


def lint_file(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n.*?\n---\n?(.*)", text, re.S)
    body = m.group(1) if m else text
    issues = []
    for check in CHECKS:
        arg = text if check is check_frontmatter else body
        issues.extend(check(path, arg))
    return issues


def main():
    args = sys.argv[1:]
    fix_mode = "--fix" in args
    args = [a for a in args if a != "--fix"]

    if args:
        dirs = [Path(a) for a in args]
    else:
        dirs = []
        for d in sorted((ROOT / "skills").iterdir()):
            if (d / "SKILL.md").is_file():
                dirs.append(d / "SKILL.md")
        for f in sorted((ROOT / "agents").glob("*.md")):
            dirs.append(f)

    total_issues = 0
    fails = 0
    for p in dirs:
        path = p if p.is_file() else p / "SKILL.md"
        if not path.exists():
            continue
        issues = lint_file(path)
        if issues:
            rel = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
            for issue in issues:
                level = issue.split()[0]
                if level == "FAIL":
                    fails += 1
                total_issues += 1
                print(f"  {rel}: {issue}")

    if total_issues:
        print(f"\n{total_issues} issue(s), {fails} FAIL(s)")
    else:
        print("LINT:OK todas as skills passaram")

    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
