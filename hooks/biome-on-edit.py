#!/usr/bin/env python3
"""PostToolUse(Edit|Write|MultiEdit): roda `biome check` no arquivo tocado.

Feedback de lint no mesmo turno em que o arquivo foi editado, em vez de so no
passo de checks. Sem biome.json acima do arquivo, ou sem binario local -> silencio.
Exit 2 com o diagnostico em stderr devolve o erro ao modelo.
"""
import json
import os
import subprocess
import sys

EXTS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json", ".jsonc"}
SKIP_DIRS = ("/node_modules/", "/.next/", "/dist/", "/build/", "/.turbo/")

try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)

path = (data.get("tool_input") or {}).get("file_path") or ""
if not path or not os.path.isfile(path):
    sys.exit(0)
if os.path.splitext(path)[1] not in EXTS or any(s in path for s in SKIP_DIRS):
    sys.exit(0)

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
    sys.exit(0)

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
    sys.exit(0)

try:
    proc = subprocess.run(
        [binary, "check", "--diagnostic-level=error", "--max-diagnostics=8", path],
        cwd=root, capture_output=True, text=True, timeout=20,
    )
except Exception:
    sys.exit(0)

if proc.returncode == 0:
    sys.exit(0)

out = (proc.stdout + "\n" + proc.stderr).strip()
if len(out) > 3000:
    out = out[:3000] + "\n... (truncado)"
rel = os.path.relpath(path, root)
sys.stderr.write(f"biome check falhou em {rel}. Corrija antes de seguir:\n{out}\n")
sys.exit(2)
