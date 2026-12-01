#!/usr/bin/env python3
"""Mostra ao usuario qual modelo vai rodar cada agente e skill.

Eventos:
- PreToolUse (Agent|Task|Skill): o modelo chamou um subagente ou uma skill.
- UserPromptSubmit: o usuario digitou /<skill> ou /<plugin>:<skill>.

Resolve o modelo com a mesma precedencia do Claude Code:
  agente: CLAUDE_CODE_SUBAGENT_MODEL com _FORCE > `model` da chamada >
          `model` da definicao (inherit = sessao) > CLAUDE_CODE_SUBAGENT_MODEL > sessao
  skill:  `model` do frontmatter > sessao
O modelo da sessao vem da ultima resposta no transcript.

Nunca bloqueia nada: so devolve {"systemMessage": ...}. Qualquer falha -> silencio.
"""
import glob
import json
import os
import re
import sys
HERE_OPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE_OPTS), "scripts"))
import flowopts  # noqa: E402


HOME = os.path.expanduser("~")
CLAUDE = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(HOME, ".claude")

def frontmatter(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read(4000)
    except OSError:
        return None
    m = re.match(r"^---\n(.*?)\n---", text, re.S)
    meta = {}
    if m:
        for line in m.group(1).splitlines():
            if ":" in line and not line.startswith(" "):
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip().strip("'\"")
    return meta


def plugin_roots(plugin):
    roots = []
    try:
        with open(os.path.join(CLAUDE, "plugins", "installed_plugins.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        for key, entries in data.get("plugins", {}).items():
            if key.split("@")[0] == plugin:
                roots += [e.get("installPath") for e in entries if e.get("installPath")]
    except Exception:
        pass
    sd = os.path.join(CLAUDE, "skills", plugin)
    if os.path.isfile(os.path.join(sd, ".claude-plugin", "plugin.json")):
        roots.insert(0, sd)
    return [r for r in roots if r and os.path.isdir(r)]


def find_agent(name, cwd):
    if ":" in name:
        plugin, short = name.split(":", 1)
        for root in plugin_roots(plugin):
            for f in glob.glob(os.path.join(root, "agents", "**", "*.md"), recursive=True):
                meta = frontmatter(f) or {}
                if meta.get("name") == short or os.path.splitext(os.path.basename(f))[0] == short:
                    return meta
        return None
    for d in (os.path.join(cwd, ".claude", "agents"), os.path.join(CLAUDE, "agents")):
        for f in glob.glob(os.path.join(d, "*.md")):
            meta = frontmatter(f) or {}
            if meta.get("name") == name or os.path.splitext(os.path.basename(f))[0] == name:
                return meta
    return None


def find_skill(name, cwd):
    if ":" in name:
        plugin, short = name.split(":", 1)
        for root in plugin_roots(plugin):
            for f in (os.path.join(root, "skills", short, "SKILL.md"), os.path.join(root, "commands", short + ".md")):
                if os.path.isfile(f):
                    return frontmatter(f)
        return None
    for f in (os.path.join(cwd, ".claude", "skills", name, "SKILL.md"), os.path.join(cwd, ".claude", "commands", name + ".md"),
              os.path.join(CLAUDE, "skills", name, "SKILL.md"), os.path.join(CLAUDE, "commands", name + ".md")):
        if os.path.isfile(f):
            return frontmatter(f)
    return None


def session_model(transcript):
    if not transcript:
        return None
    try:
        with open(transcript, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - 400_000))
            lines = fh.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    for line in reversed(lines):
        if '"assistant"' not in line:
            continue
        try:
            e = json.loads(line)
        except Exception:
            continue
        model = (e.get("message") or {}).get("model")
        if e.get("type") == "assistant" and model and not model.startswith("<"):
            return model
    return None


def settings_effort(model):
    effort = None
    for f in (os.path.join(CLAUDE, "settings.json"),):
        try:
            with open(f, encoding="utf-8") as fh:
                s = json.load(fh)
        except Exception:
            continue
        effort = s.get("effortLevel") or effort
        per = (s.get("modelSettings") or {}).get(model or "", {})
        effort = per.get("effortLevel") or effort
    return os.environ.get("CLAUDE_CODE_EFFORT_LEVEL") or effort


def pretty(model):
    if not model:
        return "?"
    m = re.match(r"claude-([a-z]+)-(\d+)-(\d+)", model)
    return f"{m.group(1).capitalize()} {m.group(2)}.{m.group(3)}" if m else model


def resolve_agent(name, call_model, cwd, sess):
    env = os.environ.get("CLAUDE_CODE_SUBAGENT_MODEL")
    meta = find_agent(name, cwd)
    effort = (meta or {}).get("effort")
    if env and os.environ.get("CLAUDE_CODE_SUBAGENT_MODEL_FORCE"):
        return env, "CLAUDE_CODE_SUBAGENT_MODEL (forçado)", effort
    if call_model:
        return call_model, "parâmetro da chamada", effort
    fm = (meta or {}).get("model")
    if fm and fm != "inherit":
        return fm, "definição do agente", effort
    if env:
        return env, "CLAUDE_CODE_SUBAGENT_MODEL", effort
    return pretty(sess), "herdado da sessão", effort or settings_effort(sess)


def resolve_skill(name, cwd, sess):
    meta = find_skill(name, cwd)
    if meta is None:
        return None
    fm = meta.get("model")
    if fm and fm != "inherit":
        return fm, "frontmatter da skill", meta.get("effort")
    return pretty(sess), "modelo da sessão", meta.get("effort") or settings_effort(sess)


def say(kind, name, resolved):
    model, source, effort = resolved
    eff = f" · effort {effort}" if effort else ""
    print(json.dumps({"systemMessage": f"🤖 {kind} {name} → {model}{eff}  ({source})"}, ensure_ascii=False))


def main():
    if not flowopts.get("announce_model"):
        return
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    cwd = data.get("cwd") or os.getcwd()
    sess = session_model(data.get("transcript_path"))
    event = data.get("hook_event_name")
    if event == "PreToolUse":
        tool, ti = data.get("tool_name"), data.get("tool_input") or {}
        if tool in ("Agent", "Task"):
            name = ti.get("subagent_type") or "general-purpose"
            say("agente", name, resolve_agent(name, ti.get("model"), cwd, sess))
        elif tool == "Skill" and ti.get("skill"):
            r = resolve_skill(ti["skill"], cwd, sess)
            if r:
                say("skill", ti["skill"], r)
    elif event == "UserPromptSubmit":
        m = re.match(r"^\s*/([A-Za-z0-9_.:-]+)", data.get("prompt") or "")
        if m:
            r = resolve_skill(m.group(1), cwd, sess)
            if r:
                say("comando", "/" + m.group(1), r)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
