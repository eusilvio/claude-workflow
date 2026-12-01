#!/usr/bin/env python3
"""flowopts - opcoes do plugin (userConfig do plugin.json) para hooks e scripts.

Precedencia, da mais forte para a mais fraca:
  1. variavel de ambiente FLOW_<CHAVE> (ou o nome legado indicado em cada opcao);
  2. CLAUDE_PLUGIN_OPTION_<CHAVE>, que o Claude Code exporta para os hooks;
  3. o arquivo de opcoes que o hook options-sync grava no inicio de cada sessao
     (~/.config/flow/options.json, ou $XDG_CONFIG_HOME/flow/options.json), para os
     scripts que o modelo roda pelo Bash e que nao recebem as variaveis do item 2;
  4. o padrao abaixo, o mesmo do userConfig.

Uso em shell:  flowopts.py get <chave>     (imprime o valor efetivo)
               flowopts.py show            (todas, com a origem)
"""
import json
import os
import sys

# chave -> (padrao, env legado)
OPTIONS = {
    "block_ai_coauthor": (False, None),
    "biome_on_edit": (False, None),
    "announce_model": (False, None),
    "max_agents": (6, "FLOW_AGENTS"),
    "heavy_slots": (0, "FLOW_HEAVY_SLOTS"),
    "port_base": (3900, "FLOW_PORT_BASE"),
    "spec_base": (7001, "FLOW_SPEC_BASE"),
    "qaenv_timeout": (1200, "FLOW_QAENV_TIMEOUT"),
    "merge_auth_ttl_hours": (8, None),
    "pipeline_jobs": (3, "PIPELINE_JOBS"),
    "pipeline_budget_usd": (25, "PIPELINE_BUDGET_USD"),
}


def options_file():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "flow", "options.json")


def _file_values():
    try:
        with open(options_file(), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _coerce(raw, default):
    if isinstance(default, bool):
        return str(raw).strip().lower() in ("1", "true", "yes", "on", "sim")
    if isinstance(default, int):
        try:
            return int(float(str(raw).strip()))
        except ValueError:
            return default
    return raw


def get_with_source(key):
    default, legacy = OPTIONS[key]
    for name in (f"FLOW_{key.upper()}", legacy):
        if name and os.environ.get(name, "") != "":
            return _coerce(os.environ[name], default), name
    env = f"CLAUDE_PLUGIN_OPTION_{key.upper()}"
    if os.environ.get(env, "") != "":
        return _coerce(os.environ[env], default), env
    vals = _file_values()
    if key in vals and vals[key] not in (None, ""):
        return _coerce(vals[key], default), options_file()
    return default, "padrao"


def get(key):
    return get_with_source(key)[0]


def main(argv):
    if len(argv) >= 2 and argv[0] == "get" and argv[1] in OPTIONS:
        v = get(argv[1])
        print(str(v).lower() if isinstance(v, bool) else v)
        return 0
    if argv[:1] == ["show"]:
        for k in OPTIONS:
            v, src = get_with_source(k)
            print(f"{k}\t{v}\t{src}")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
