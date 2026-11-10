#!/usr/bin/env python3
"""Espelha commands e skills do Claude Code no Antigravity CLI (agy).

Fonte da verdade continua em ~/.claude. Rode de novo depois de editar
commands, agents ou skills:

    python3 ~/.claude/scripts/sync-agy.py

- commands/*.md -> ~/.gemini/config/skills/<nome>/SKILL.md (gerado, com tabela de traducao)
- agents/*.md   -> ~/.gemini/config/skills/<nome>/SKILL.md (gerado, com instrucoes de subagente)
- skills/*      -> ~/.gemini/config/skills/<nome> (symlink)
- CLAUDE.md     -> ~/.gemini/GEMINI.md (symlink, so se o destino estiver vazio)
"""
import json
import os
import re
from pathlib import Path

HOME = Path.home()
CLAUDE = HOME / ".claude"
GEMINI = HOME / ".gemini"
AGY_SKILLS = GEMINI / "config" / "skills"
GEN_MARK = "<!-- gerado por ~/.claude/scripts/sync-agy.py -->"

TRADUCAO = """## Adaptação para o Antigravity

Gerado de `{src}` (fonte da verdade, não edite esta cópia). O texto abaixo foi
escrito para o Claude Code. Ao seguir, traduza assim:

- `$ARGUMENTS`: tudo que o usuário escreveu depois de `/{name}` na mensagem.
- `Agent(subagent_type: "X", run_in_background: true)`: use `invoke_subagent` com
  `TypeName: "self"`, `Role: "X"`, e como `Prompt` o conteúdo da skill
  `~/.gemini/config/skills/X/SKILL.md` mais o prompt indicado. Continue sem
  bloquear; aguarde a notificação automática do sistema.
- `SendMessage(to: "X", ...)`: use `send_message` com o `conversationId` do
  subagente `X` que já existe. Não crie um novo.
- `Skill` ou "use a skill X": ative a skill `X` (`~/.gemini/config/skills/X/SKILL.md`
  ou `.agents/skills/X/SKILL.md` no repo) e siga.
- `AskUserQuestion`: pergunte no chat e espere a resposta.
- `Bash`, `Read`, `Grep`, `Glob`, `Edit`, `Write`: use a ferramenta equivalente
  de terminal, leitura, busca e edição de arquivo.
- Referências a `~/.claude/commands/*.md` e `~/.claude/scripts/*` continuam
  válidas: leia/execute esses arquivos com esta mesma tradução.
- Os hooks de guarda do Claude Code **não** rodam aqui. Cumpra na mão: commit sem
  co-autoria de IA, nada de merge/push/force-push na branch default sem o usuário
  mandar, e termine com a linha de veredito quando o texto exigir.
"""

TRADUCAO_AGENT = """## Como invocar este subagente no Antigravity

Gerado de `{src}` (fonte da verdade, não edite esta cópia). Este arquivo
descreve um **subagente** do Claude Code (`subagent_type: "{name}"`).

No agy, quando uma skill precisar deste papel, use `invoke_subagent`:

```
TypeName: "self"
Role: "{name}"
Model: "{agy_model}"   # {claude_model} no Claude Code
Prompt: "<instrucoes desta skill> + <args da chamada>"
```

Para rounds seguintes (agente já existe), use `send_message` com o
`conversationId` retornado — nunca abra um novo subagente para o mesmo round.

---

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


def link(target: Path, dest: Path) -> str:
    if dest.is_symlink():
        if os.path.realpath(dest) == os.path.realpath(target):
            return "ok"
        dest.unlink()
    elif dest.exists():
        return "existe (mantido)"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.symlink_to(target)
    return "link"


def sync_commands() -> None:
    for src in sorted((CLAUDE / "commands").glob("*.md")):
        name = src.stem
        meta, body = split_frontmatter(src.read_text(encoding="utf-8"))
        desc = meta.get("description", name)
        hint = meta.get("argument-hint")
        if hint:
            desc = f"{desc} Uso: /{name} {hint}"
        dest_dir = AGY_SKILLS / name
        dest = dest_dir / "SKILL.md"
        if dest_dir.is_symlink() or (dest.exists() and GEN_MARK not in dest.read_text(encoding="utf-8")):
            print(f"  command {name}: {dest} existe e não é gerado, pulei")
            continue
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest.write_text(
            f"---\nname: {name}\ndescription: {json.dumps(desc, ensure_ascii=False)}\n---\n{GEN_MARK}\n\n"
            + TRADUCAO.format(src=src, name=name)
            + "\n---\n\n"
            + body.lstrip(),
            encoding="utf-8",
        )
        print(f"  command {name}: gerado")


def sync_agents() -> None:
    agents_dir = CLAUDE / "agents"
    if not agents_dir.is_dir():
        return
    # Map claude model names to agy model identifiers
    model_map = {"opus": "pro", "sonnet": "inherit", "haiku": "flash"}
    for src in sorted(agents_dir.glob("*.md")):
        name = src.stem
        meta, body = split_frontmatter(src.read_text(encoding="utf-8"))
        desc = meta.get("description", name)
        claude_model = meta.get("model", "sonnet")
        agy_model = model_map.get(claude_model, "inherit")
        dest_dir = AGY_SKILLS / name
        dest = dest_dir / "SKILL.md"
        if dest_dir.is_symlink() or (dest.exists() and GEN_MARK not in dest.read_text(encoding="utf-8")):
            print(f"  agent {name}: {dest} existe e não é gerado, pulei")
            continue
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest.write_text(
            f"---\nname: {name}\ndescription: {json.dumps(desc, ensure_ascii=False)}\n---\n{GEN_MARK}\n\n"
            + TRADUCAO_AGENT.format(src=src, name=name, claude_model=claude_model, agy_model=agy_model)
            + body.lstrip(),
            encoding="utf-8",
        )
        print(f"  agent {name}: gerado")


def sync_skills() -> None:
    for src in sorted((CLAUDE / "skills").iterdir()):
        if (src / "SKILL.md").is_file():
            print(f"  skill {src.name}: {link(src.resolve(), AGY_SKILLS / src.name)}")


def sync_rules() -> None:
    dest = GEMINI / "GEMINI.md"
    if dest.is_file() and not dest.is_symlink() and dest.stat().st_size == 0:
        dest.unlink()
    print(f"  GEMINI.md: {link(CLAUDE / 'CLAUDE.md', dest)}")


def main() -> None:
    print("commands -> skills"); sync_commands()
    print("agents -> skills"); sync_agents()
    print("skills"); sync_skills()
    print("rules"); sync_rules()


if __name__ == "__main__":
    main()
