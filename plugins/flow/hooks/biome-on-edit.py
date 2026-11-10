#!/usr/bin/env python3
"""PostToolUse(Edit|Write|MultiEdit): roda `biome check` no arquivo tocado.

Feedback de lint no mesmo turno em que o arquivo foi editado, em vez de so no
passo de checks. Sem biome.json acima do arquivo, ou sem binario local -> silencio.
Exit 2 com o diagnostico em stderr devolve o erro ao modelo.
"""
import json
import re
import os
import subprocess
import sys

EXTS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json", ".jsonc"}
SKIP_DIRS = ("/node_modules/", "/.next/", "/dist/", "/build/", "/.turbo/")

try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)

def check(path):
    if not path or not os.path.isfile(path):
        return None
    if os.path.splitext(path)[1] not in EXTS or any(s in path for s in SKIP_DIRS):
        return None

    # raiz do biome: primeiro biome.json(c) subindo a partir do arquivo
    root = None
    d = os.path.dirname(os.path.abspath(path))
    while True:
        if any(os.path.isfile(os.path.join(d, n)) for n in ("biome.json", "biome.jsonc")):
            root = d
            break
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    if not root:
        return None

    # binario: node_modules/.bin/biome na raiz do biome ou em qualquer ancestral
    binary = None
    d = root
    while True:
        cand = os.path.join(d, "node_modules", ".bin", "biome")
        if os.access(cand, os.X_OK):
            binary = cand
            break
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    if not binary:
        return None

    try:
        proc = subprocess.run(
            [binary, "check", "--diagnostic-level=error", "--max-diagnostics=8", path],
            cwd=root, capture_output=True, text=True, timeout=20,
        )
    except Exception:
        return None

    if proc.returncode == 0:
        return None

    out = (proc.stdout + "\n" + proc.stderr).strip()
    if len(out) > 3000:
        out = out[:3000] + "\n... (truncado)"
    rel = os.path.relpath(path, root)
    return f"biome check falhou em {rel}. Corrija antes de seguir:\n{out}\n"


tool_input = data.get("tool_input") or {}
paths = [tool_input.get("file_path") or ""]
if data.get("tool_name") == "apply_patch":
    # Codex: o patch vem em tool_input.command; arquivos relativos ao cwd do hook
    patch = tool_input.get("command") or ""
    if isinstance(patch, list):
        patch = "\n".join(map(str, patch))
    cwd = data.get("cwd") or os.getcwd()
    paths = [
        os.path.join(cwd, m.strip())
        for m in re.findall(r"^\*\*\* (?:Add File|Update File|Move to): (.+)$", patch, re.M)
    ]

failures = []
for path in dict.fromkeys(paths):
    failure = check(path)
    if failure:
        failures.append(failure)
if failures:
    sys.stderr.write("\n".join(failures))
    sys.exit(2)
sys.exit(0)
