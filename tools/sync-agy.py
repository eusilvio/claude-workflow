#!/usr/bin/env python3
"""Espelha o plugin flow (e as skills pessoais) no Antigravity CLI (agy).

Fonte da verdade e o proprio plugin (a pasta acima desta) e ~/.claude/skills.
Rode de novo depois de editar:

    python3 <plugin>/scripts/sync-agy.py

- skills de entrada do plugin -> ~/.gemini/config/skills/flow-<nome>/SKILL.md (gerado)
- agents/*.md do plugin       -> ~/.gemini/config/skills/flow-<nome>/SKILL.md (gerado)
- skills de apoio do plugin   -> ~/.gemini/config/skills/<nome> (symlink)
- ~/.claude/skills/*          -> ~/.gemini/config/skills/<nome> (symlink)
- ~/.claude/CLAUDE.md         -> ~/.gemini/GEMINI.md (symlink, so se o destino estiver vazio)

Gerados que nao existem mais no plugin sao removidos.
"""
import json
import os
import re
import shutil
from pathlib import Path

HOME = Path.home()
CLAUDE = HOME / ".claude"
ROOT = Path(__file__).resolve().parents[1] / "plugins" / "flow"
ENTRY = ["issue", "feature", "implement", "verify", "merge", "release", "learn", "run"]
GEMINI = HOME / ".gemini"
AGY_SKILLS = GEMINI / "config" / "skills"
GEN_MARK = "<!-- gerado por scripts/sync-agy.py do plugin flow -->"
OLD_MARK = "<!-- gerado por ~/.claude/scripts/sync-agy.py -->"

TRADUCAO = """## Adaptação para o Antigravity

Gerado de `{src}` (fonte da verdade, não edite esta cópia). O texto abaixo foi
escrito para o Claude Code. Ao seguir, traduza assim:

- `$ARGUMENTS`: tudo que o usuário escreveu depois de `/flow-{name}` na mensagem.
- `${{CLAUDE_PLUGIN_ROOT}}`: `{root}`.
- `/flow:X` (comando): a skill `flow-X`. `flow:X` como subagente: o papel `flow-X`.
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
- Referências a `{root}/skills/*` e `{root}/scripts/*` continuam válidas:
  leia/execute esses arquivos com esta mesma tradução.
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


def is_generated(path: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:
        return False
    return GEN_MARK in text or OLD_MARK in text


def resolve(text: str) -> str:
    return text.replace("${CLAUDE_PLUGIN_ROOT}", str(ROOT))


def cleanup() -> None:
    keep = {f"flow-{n}" for n in ENTRY} | {f"flow-{p.stem}" for p in (ROOT / "agents").glob("*.md")}
    for d in sorted(AGY_SKILLS.glob("*")) if AGY_SKILLS.is_dir() else []:
        f = d / "SKILL.md"
        if d.is_dir() and not d.is_symlink() and d.name not in keep and f.exists() and is_generated(f):
            shutil.rmtree(d)
            print(f"  removido {d.name} (gerado, nao existe mais)")
    for d in sorted(AGY_SKILLS.glob("*")) if AGY_SKILLS.is_dir() else []:
        if d.is_symlink() and not d.exists():
            d.unlink()
            print(f"  removido {d.name} (symlink quebrado)")


def sync_commands() -> None:
    for entry in ENTRY:
        src = ROOT / "skills" / entry / "SKILL.md"
        name = f"flow-{entry}"
        meta, body = split_frontmatter(src.read_text(encoding="utf-8"))
        body = resolve(body)
        desc = meta.get("description", name)
        hint = meta.get("argument-hint")
        if hint:
            desc = f"{desc} Uso: /{name} {hint}"
        dest_dir = AGY_SKILLS / name
        dest = dest_dir / "SKILL.md"
        if dest_dir.is_symlink() or (dest.exists() and not is_generated(dest)):
            print(f"  command {name}: {dest} existe e não é gerado, pulei")
            continue
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest.write_text(
            f"---\nname: {name}\ndescription: {json.dumps(desc, ensure_ascii=False)}\n---\n{GEN_MARK}\n\n"
            + TRADUCAO.format(src=src, name=entry, root=ROOT)
            + "\n---\n\n"
            + body.lstrip(),
            encoding="utf-8",
        )
        print(f"  command {name}: gerado")


def sync_agents() -> None:
    agents_dir = ROOT / "agents"
    if not agents_dir.is_dir():
        return
    # Map claude model names to agy model identifiers
    model_map = {"opus": "pro", "sonnet": "inherit", "haiku": "flash"}
    for src in sorted(agents_dir.glob("*.md")):
        name = f"flow-{src.stem}"
        meta, body = split_frontmatter(src.read_text(encoding="utf-8"))
        body = resolve(body)
        desc = meta.get("description", name)
        claude_model = meta.get("model", "sonnet")
        agy_model = model_map.get(claude_model, "inherit")
        dest_dir = AGY_SKILLS / name
        dest = dest_dir / "SKILL.md"
        if dest_dir.is_symlink() or (dest.exists() and not is_generated(dest)):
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
    plugin = [p for p in sorted((ROOT / "skills").iterdir()) if p.name not in ENTRY]
    personal = sorted((CLAUDE / "skills").iterdir()) if (CLAUDE / "skills").is_dir() else []
    for src in plugin + personal:
        if (src / "SKILL.md").is_file():
            print(f"  skill {src.name}: {link(src.resolve(), AGY_SKILLS / src.name)}")


def sync_rules() -> None:
    dest = GEMINI / "GEMINI.md"
    if dest.is_file() and not dest.is_symlink() and dest.stat().st_size == 0:
        dest.unlink()
    print(f"  GEMINI.md: {link(CLAUDE / 'CLAUDE.md', dest)}")


def run_lint() -> None:
    import subprocess, sys
    lint = ROOT / "scripts" / "skill-lint.py"
    if lint.is_file():
        r = subprocess.run([sys.executable, str(lint)])
        if r.returncode != 0:
            sys.exit(r.returncode)


def main() -> None:
    print("lint"); run_lint()
    print("limpeza"); cleanup()
    print("commands -> skills"); sync_commands()
    print("agents -> skills"); sync_agents()
    print("skills"); sync_skills()
    print("rules"); sync_rules()


if __name__ == "__main__":
    main()
