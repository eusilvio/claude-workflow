#!/usr/bin/env python3
"""UserPromptSubmit: grava a autorizacao de merge quando VOCE digita /flow:run --merge.

O `flowctl merge` so mergeia com esse marcador. Ele vem do texto que a pessoa
digitou (o prompt do usuario), nao de uma decisao do modelo: nenhuma skill,
agente ou script consegue cria-lo, e o guard-bash nega qualquer comando que
cite o arquivo. Um /flow:run sem --merge apaga o marcador anterior, para que
um run novo nao herde a autorizacao de um antigo.

Marcador: <git-common-dir>/flow/merge-auth.json
  {"at": <epoch>, "session": <id>, "items": [<#N digitados>] | null, "consumed": []}
O flowctl confere: validade (opcao merge_auth_ttl_hours, padrao 8), escopo (os #N
digitados, ou so itens criados depois da autorizacao) e consumo unico por item.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import time

RUN = re.compile(r"(^|\s)/flow:run\b")
MERGE = re.compile(r"(^|\s)--merge\b")
VALUE_FLAGS = {"--jobs", "--parts", "--agents", "--backlog"}


def named_items(prompt):
    """Issues que a pessoa digitou: `#231` ou `231` como argumento solto do /flow:run.
    Numeros dentro de descricoes entre aspas e valores de --jobs/--parts/--agents nao contam."""
    try:
        toks = shlex.split(prompt)
    except ValueError:
        toks = prompt.split()
    out, prev = set(), ""
    for t in toks:
        m = re.fullmatch(r"#?(\d+)", t)
        if m and prev not in VALUE_FLAGS:
            out.add(int(m.group(1)))
        prev = t
    return sorted(out)



def state_dir(cwd):
    try:
        r = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=cwd or None,
                           capture_output=True, text=True, timeout=2)
    except Exception:
        return None
    if r.returncode != 0:
        return None
    common = r.stdout.strip()
    if not os.path.isabs(common):
        common = os.path.join(cwd or os.getcwd(), common)
    return os.path.join(common, "flow")


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    prompt = data.get("prompt") or ""
    if not RUN.search(prompt):
        return
    d = state_dir(data.get("cwd"))
    if not d:
        return
    marker = os.path.join(d, "merge-auth.json")
    if MERGE.search(prompt):
        os.makedirs(d, exist_ok=True)
        # escopo: os #N que a pessoa digitou; sem #N (backlog, descricoes), o flowctl
        # aceita so itens que entrarem no flow depois deste instante
        items = named_items(prompt)
        with open(marker, "w", encoding="utf-8") as fh:
            json.dump({"at": int(time.time()), "session": data.get("session_id") or "",
                       "items": items or None, "consumed": []}, fh)
    elif os.path.exists(marker):
        os.remove(marker)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
