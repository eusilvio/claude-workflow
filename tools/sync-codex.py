#!/usr/bin/env python3
"""Espelha o plugin flow do Claude Code no Codex CLI.

Fonte da verdade e o proprio plugin (a pasta acima desta). Rode de novo depois
de editar skills, agents ou hooks:

    python3 <plugin>/scripts/sync-codex.py [repo ...]

- skills de entrada (issue, implement, ...) -> ~/.agents/skills/flow-<nome>/SKILL.md (gerado)
- skills de apoio (issue-spec, ...)         -> ~/.agents/skills/<nome> (symlink)
- agents/*.md                               -> ~/.codex/agents/flow-<nome>.toml (gerado)
- hooks                                     -> ~/.codex/hooks.json (merge, preserva hooks de terceiros)
- repo/.claude/skills/*                     -> repo/.agents/skills/* (symlink) para cada repo passado

Gerados que nao existem mais no plugin (ex.: create-issue da versao antiga) sao removidos.
"""
import json
import os
import re
import shutil
import sys
from pathlib import Path

HOME = Path.home()
CLAUDE = HOME / ".claude"
ROOT = Path(__file__).resolve().parents[1] / "plugins" / "flow"
ENTRY = ["issue", "feature", "implement", "verify", "merge", "release", "learn", "run"]
AGENTS_SKILLS = HOME / ".agents" / "skills"
CODEX = HOME / ".codex"
GEN_MARK = "<!-- gerado por scripts/sync-codex.py do plugin flow -->"
OLD_MARK = "<!-- gerado por ~/.claude/scripts/sync-codex.py -->"

WORKFLOW_SKILLS = [
    "agent-pipeline", "brain", "feature-spec", "issue-spec", "pr-delivery",
    "qa-criteria", "repo-conventions", "scoped-checks",
]
EXTRA_SKILLS = ["logo-designer"]  # skills pessoais em ~/.claude/skills

TRADUCAO = """## Adaptação para o Codex

Gerado de `{src}` (fonte da verdade, não edite esta cópia). O texto abaixo foi
escrito para o Claude Code. Ao seguir, traduza assim:

- `$ARGUMENTS`: tudo que o usuário escreveu depois de `$flow-{name}` na mensagem.
- `${{CLAUDE_PLUGIN_ROOT}}`: `{root}`.
- `/flow:X` (comando): a skill `flow-X`. `flow:X` como subagente: o perfil `flow-X`.
- `Agent(subagent_type: "X", run_in_background: true)`: crie um subagente com o
  perfil customizado `X` (definido em `~/.codex/agents/X.toml`), passe o prompt
  indicado e continue; aguarde o resultado dele quando o texto mandar esperar a
  notificação.
- `SendMessage(to: "X", ...)`: mande a mensagem de acompanhamento ao subagente `X`
  que já existe. Não crie um novo.
- `Skill` ou "use a skill X": abra `~/.agents/skills/X/SKILL.md` (ou
  `.agents/skills/X/SKILL.md` no repo) e siga.
- `AskUserQuestion`: pergunte no chat e espere a resposta.
- `Read`/`Grep`/`Glob`: shell (`sed -n`, `rg`). `Edit`/`Write`: `apply_patch`.
- Referências a `{root}/skills/*` e `{root}/scripts/*` continuam válidas:
  leia/execute esses arquivos com esta mesma tradução.
- Hooks equivalentes rodam no Codex: commit com co-autoria de IA, merge/push na
  default por subagente e force-push na default são bloqueados; biome roda após
  `apply_patch`; subagente de QA/implementação não termina sem a linha de veredito.
"""


def split_frontmatter(text: str) -> tuple[dict, str]:
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, m.group(2)


def yaml_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def link(target: Path, dest: Path) -> str:
    if dest.is_symlink():
        if os.path.realpath(dest) == os.path.realpath(target):
            return "ok"
        dest.unlink()
    elif dest.exists():
        return "existe (mantido)"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.symlink_to(os.path.relpath(target, dest.parent))
    return "link"


def is_generated(path: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:
        return False
    return GEN_MARK in text or OLD_MARK in text or text.startswith("# gerado por")


def resolve(text: str) -> str:
    return text.replace("${CLAUDE_PLUGIN_ROOT}", str(ROOT))


def cleanup() -> None:
    keep = {f"flow-{n}" for n in ENTRY}
    for d in sorted(AGENTS_SKILLS.glob("*")) if AGENTS_SKILLS.is_dir() else []:
        f = d / "SKILL.md"
        if d.is_dir() and not d.is_symlink() and d.name not in keep and f.exists() and is_generated(f):
            shutil.rmtree(d)
            print(f"  removido {d.name} (gerado, nao existe mais)")
    keep = {f"flow-{p.stem}.toml" for p in (ROOT / "agents").glob("*.md")}
    for f in sorted((CODEX / "agents").glob("*.toml")) if (CODEX / "agents").is_dir() else []:
        if f.name not in keep and is_generated(f):
            f.unlink()
            print(f"  removido {f.name} (gerado, nao existe mais)")


def sync_commands() -> None:
    for entry in ENTRY:
        src = ROOT / "skills" / entry / "SKILL.md"
        name = f"flow-{entry}"
        meta, body = split_frontmatter(src.read_text(encoding="utf-8"))
        body = resolve(body)
        desc = meta.get("description", name)
        hint = meta.get("argument-hint")
        if hint:
            desc = f"{desc} Uso: ${name} {hint}"
        dest_dir = AGENTS_SKILLS / name
        dest = dest_dir / "SKILL.md"
        if dest_dir.is_symlink() or (dest.exists() and not is_generated(dest)):
            print(f"  command {name}: {dest} existe e não é gerado, pulei")
            continue
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest.write_text(
            f"---\nname: {name}\ndescription: {yaml_str(desc)}\n---\n{GEN_MARK}\n\n"
            + TRADUCAO.format(src=src, name=entry, root=ROOT)
            + "\n---\n\n"
            + body.lstrip(),
            encoding="utf-8",
        )
        print(f"  command {name}: gerado")


def sync_skills() -> None:
    for name in WORKFLOW_SKILLS + EXTRA_SKILLS:
        src = (ROOT if name in WORKFLOW_SKILLS else CLAUDE) / "skills" / name
        if src.is_dir():
            print(f"  skill {name}: {link(src.resolve(), AGENTS_SKILLS / name)}")


def sync_agents() -> None:
    out_dir = CODEX / "agents"
    out_dir.mkdir(parents=True, exist_ok=True)
    for src in sorted((ROOT / "agents").glob("*.md")):
        meta, body = split_frontmatter(src.read_text(encoding="utf-8"))
        name = "flow-" + meta.get("name", src.stem)
        instructions = TRADUCAO.format(src=src, name=name, root=ROOT) + "\n---\n\n" + resolve(body).strip()
        lines = [
            "# gerado por scripts/sync-codex.py do plugin flow",
            f"name = {json.dumps(name)}",
            f"description = {json.dumps(meta.get('description', name), ensure_ascii=False)}",
        ]
        if meta.get("model") == "opus":
            lines.append('model_reasoning_effort = "high"')
        lines.append(f"developer_instructions = {json.dumps(instructions, ensure_ascii=False)}")
        (out_dir / f"{name}.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"  agent {name}: gerado")


HOOKS = [
    ("PreToolUse", "Bash", "guard-bash.py"),
    ("PostToolUse", "apply_patch", "biome-on-edit.py"),
    ("SubagentStop", None, "verdict-guard.py"),
]


def sync_hooks() -> None:
    path = CODEX / "hooks.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if path.exists():
        shutil.copy2(path, path.with_suffix(".json.bak"))
    hooks = data.setdefault("hooks", {})
    for event, groups in list(hooks.items()):
        hooks[event] = [
            g for g in groups
            if not any(("/.claude/hooks/" in h.get("command", "") or str(ROOT) in h.get("command", ""))
                       for h in g.get("hooks", []))
        ]
    for event, matcher, script in HOOKS:
        group = {"hooks": [{"type": "command", "command": f'python3 "{ROOT}/hooks/{script}"', "timeout": 30}]}
        if matcher:
            group = {"matcher": matcher, **group}
        hooks.setdefault(event, []).append(group)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  hooks: {path} (backup em hooks.json.bak)")


def sync_repo(repo: Path) -> None:
    src_dir = repo / ".claude" / "skills"
    if not src_dir.is_dir():
        print(f"  repo {repo}: sem .claude/skills")
        return
    for src in sorted(p for p in src_dir.iterdir() if p.is_dir()):
        print(f"  repo skill {src.name}: {link(src, repo / '.agents' / 'skills' / src.name)}")


def main() -> None:
    print("limpeza"); cleanup()
    print("commands -> skills"); sync_commands()
    print("skills"); sync_skills()
    print("agents"); sync_agents()
    print("hooks"); sync_hooks()
    for arg in sys.argv[1:]:
        print(f"repo {arg}"); sync_repo(Path(arg).resolve())


if __name__ == "__main__":
    main()
