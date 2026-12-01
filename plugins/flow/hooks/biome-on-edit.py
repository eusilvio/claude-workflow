#!/usr/bin/env python3
"""PostToolUse(Edit|Write|MultiEdit): roda `biome check` no arquivo tocado.

Feedback de lint no mesmo turno em que o arquivo foi editado, em vez de so no
passo de checks. Sem biome.json acima do arquivo, ou sem binario local -> silencio.
Exit 2 com o diagnostico em stderr devolve o erro ao modelo.

So reporta o que a edicao pode ter causado: diagnosticos em linhas que mudaram
desde o HEAD (git diff -U0). Divida antiga do arquivo, em linha que ninguem
tocou, nao volta como erro a cada Edit. Arquivo fora do git ou nao rastreado:
todas as linhas contam como mudadas.
"""
import json
import re
import os
import subprocess
import sys

EXTS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json", ".jsonc"}
SKIP_DIRS = ("/node_modules/", "/.next/", "/dist/", "/build/", "/.turbo/")

HERE_OPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE_OPTS), "scripts"))
import flowopts  # noqa: E402
if not flowopts.get("biome_on_edit"):
    sys.exit(0)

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
            [binary, "check", "--diagnostic-level=error", "--max-diagnostics=50", path],
            cwd=root, capture_output=True, text=True, timeout=20,
        )
    except Exception:
        return None

    if proc.returncode == 0:
        return None

    rel = os.path.relpath(path, root)
    out = (proc.stdout + "\n" + proc.stderr).strip()
    changed = changed_lines(path)
    if changed is not None:
        blocks = [b for b in diagnostic_blocks(out, rel) if touches(b, changed)]
        if not blocks:
            return None
        out = "\n\n".join(blocks)
    if len(out) > 3000:
        out = out[:3000] + "\n... (truncado)"
    return f"biome check falhou em {rel} (linhas que voce mudou). Corrija antes de seguir:\n{out}\n"


def changed_lines(path):
    """Linhas do arquivo atual que diferem do HEAD. None = considerar todas."""
    d = os.path.dirname(os.path.abspath(path))
    try:
        tracked = subprocess.run(["git", "ls-files", "--error-unmatch", path], cwd=d,
                                 capture_output=True, text=True, timeout=5)
        if tracked.returncode != 0:
            return None
        diff = subprocess.run(["git", "diff", "-U0", "HEAD", "--", path], cwd=d,
                              capture_output=True, text=True, timeout=5)
        if diff.returncode != 0:
            return None
    except Exception:
        return None
    lines = set()
    for m in re.finditer(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", diff.stdout, re.M):
        start, count = int(m.group(1)), int(m.group(2) if m.group(2) is not None else 1)
        lines.update(range(start, start + count))
        if count == 0:  # remocao pura: a linha vizinha conta
            lines.add(start)
    return lines


HEADER = re.compile(r"^(\S+?)(?::(\d+):\d+)?\s+\S.*━")


def diagnostic_blocks(out, rel):
    """Separa a saida do biome em blocos de diagnostico do arquivo `rel`."""
    blocks, cur = [], None
    for line in out.splitlines():
        m = HEADER.match(line)
        if m:
            cur = [line] if m.group(1) == rel else None
            if cur is not None:
                blocks.append(cur)
            continue
        if line.startswith(("Checked ", "Found ")):
            cur = None
            continue
        if cur is not None:
            cur.append(line)
    return ["\n".join(b).rstrip() for b in blocks]


def touches(block, changed):
    m = HEADER.match(block.splitlines()[0])
    if m and m.group(2):
        return int(m.group(2)) in changed
    # bloco sem linha no cabecalho (format): numeros a esquerda das linhas "-" sao do arquivo atual
    olds = [int(x) for x in re.findall(r"^\s+(\d+)\s+\d*\s*│ -", block, re.M)]
    return not olds or any(n in changed for n in olds)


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
