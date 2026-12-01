#!/usr/bin/env python3
"""SessionStart: grava as opcoes do plugin (userConfig) para os scripts.

O Claude Code exporta CLAUDE_PLUGIN_OPTION_<CHAVE> so para os processos de hook.
flowctl, wt.sh e pipeline.sh rodam pelo Bash do modelo e nao veem essas variaveis,
entao este hook copia os valores para o arquivo que scripts/flowopts.py le
(~/.config/flow/options.json). Sem nenhuma opcao configurada, nao escreve nada.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))


def main():
    try:
        json.load(sys.stdin)
    except Exception:
        pass
    import flowopts

    vals = {}
    for key in flowopts.OPTIONS:
        raw = os.environ.get(f"CLAUDE_PLUGIN_OPTION_{key.upper()}")
        if raw not in (None, ""):
            vals[key] = raw
    if not vals:
        return
    path = flowopts.options_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(vals, fh, indent=2, sort_keys=True)
    os.replace(tmp, path)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
