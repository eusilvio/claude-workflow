#!/usr/bin/env python3
"""Gera as páginas do site (docs/) a partir do README, do CHANGELOG e dos READMEs do plugin.

O README continua sendo a fonte da verdade: este script corta as seções dele em
páginas do VitePress, troca as âncoras internas por links entre páginas e os
caminhos do repo por links do GitHub. Rode antes de `npm run docs:build`
(o workflow de Pages já roda). As páginas geradas não vão para o git.

Uso: python3 tools/build-docs.py
"""
import os
import re
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
REPO = "https://github.com/eusilvio/claude-workflow"

# (arquivo, título da página, cabeçalho que começa a seção) - na ordem do README
PAGES = [
    ("introducao", "Introdução", "## O problema"),
    ("instalacao", "Instalação", "## ⚡ Instalação"),
    ("como-funciona", "Como funciona", "## 🔁 Como funciona"),
    ("comandos", "Comandos", "## 🧰 Comandos"),
    ("criterios", "Critérios executáveis", "## ✅ Critérios executáveis"),
    ("qa-aprende", "O QA aprende com o projeto", "## 🧪 O QA aprende com o projeto"),
    ("codemap", "Codemap", "## 🗺️ Codemap: índice de código que não envelhece"),
    ("cerebro", "Cérebro do repo", "## 🧠 Cérebro do repo"),
    ("modelos", "Modelos e custo", "## ⚙️ Modelos e custo"),
    ("opcoes", "Opções", "## 🎚️ Opções"),
    ("guardrails", "Guardrails", "## 🛡️ Guardrails"),
    ("requisitos", "O que o seu repo precisa ter", "## 📦 O que o seu repo precisa ter"),
    ("referencia", "Referência", "## 📚 Referência"),
    ("faq", "FAQ", "## ❓ FAQ"),
]

ANCHORS = {
    "#-instalação": "/guide/instalacao",
    "#-como-funciona": "/guide/como-funciona",
    "#-comandos": "/guide/comandos",
    "#-critérios-executáveis": "/guide/criterios",
    "#qa-aprende": "/guide/qa-aprende",
    "#codemap": "/guide/codemap",
    "#brain": "/guide/cerebro",
    "#modelos": "/guide/modelos",
    "#opcoes": "/guide/opcoes",
    "#guardrails": "/guide/guardrails",
    "#-faq": "/guide/faq",
    "#diretorio": "/guide/faq#diretorio",
    "#backlog-headless": "/guide/referencia#backlog-headless",
}


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def write(rel, text):
    p = os.path.join(DOCS, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)


def fix_links(text):
    text = re.sub(r"\]\((#[^)]+)\)", lambda m: f"]({ANCHORS.get(m.group(1), m.group(1))})", text)
    text = text.replace("](plugins/flow/evals/README.md#resultado-2026-12-01-v2200)", "](/guide/medicao#resultado)")
    text = text.replace("](plugins/flow/evals/README.md)", "](/guide/medicao)")
    text = text.replace("](plugins/flow/README.md#what-the-plugin-runs)", "](/en/guide/overview#what-the-plugin-runs)")
    text = text.replace("](plugins/flow/README.md)", "](/en/guide/overview)")
    text = re.sub(r"\]\(((?:plugins|tools|\.github)/[^)#]+)\)", lambda m: f"]({REPO}/blob/main/{m.group(1)})", text)
    text = text.replace("](LICENSE)", f"]({REPO}/blob/main/LICENSE)")
    text = text.replace("](CHANGELOG.md)", "](/changelog)")
    text = text.replace('href="LICENSE"', f'href="{REPO}/blob/main/LICENSE"')
    text = text.replace('href="CHANGELOG.md"', 'href="/claude-workflow/changelog"')
    text = re.sub(r'(src|srcset)="assets/', r'\1="/claude-workflow/', text)
    return text


def page_body(section):
    lines = section.split("\n")
    first = re.sub(r"^##\s+(\S+\s+)?", "", lines[0]) if lines[0].startswith("## ") else lines[0]
    # tira o emoji do título
    first = re.sub(r"^[^\w`(]+\s*", "", first)
    body = "\n".join(lines[1:])
    body = re.sub(r"\n<br>\n", "\n", body)
    return first, body.strip() + "\n"


def main():
    readme = read("README.md")
    starts = [readme.index(h) for _, _, h in PAGES]
    end = readme.index('<div align="center">', starts[-1])
    for i, (slug, title, _) in enumerate(PAGES):
        a = starts[i]
        b = starts[i + 1] if i + 1 < len(PAGES) else end
        # âncora que precede a seção no README fica na página anterior: corta
        chunk = readme[a:b]
        chunk = re.sub(r'\n<a id="[^"]+"></a>\s*$', "\n", chunk.rstrip()) + "\n"
        heading, body = page_body(chunk)
        if slug == "introducao":
            body = "![Terminal com o /flow:issue indo da issue ao QA aprovado](/demo.svg)\n\n" + body
        write(f"guide/{slug}.md", f"# {heading if slug != 'introducao' else 'Introdução'}\n\n" + fix_links(body))

    # medição (pt) a partir do README das evals
    ev = read("plugins/flow/evals/README.md").replace("# Evals do flow", "# Medição", 1)
    ev = ev.replace("## Resultado (2026-12-01, v2.20.0)", "## Resultado (2026-12-01, v2.20.0) {#resultado}")
    write("guide/medicao.md", fix_links(ev))

    # changelog
    write("changelog.md", fix_links(read("CHANGELOG.md")))

    # inglês: o README do plugin inteiro vira a visão geral
    en = read("plugins/flow/README.md")
    en = en.replace("Full documentation (Portuguese): https://github.com/eusilvio/claude-workflow#readme",
                    "Full documentation, in Portuguese: [guide](/guide/introducao).")
    en = en.replace("## What the plugin runs", "## What the plugin runs {#what-the-plugin-runs}")
    en = en.replace("](LICENSE)", f"]({REPO}/blob/main/LICENSE)")
    en = en.replace("see `evals/README.md`", "see the [measurement page](/guide/medicao) (Portuguese)")
    write("en/guide/overview.md", en)

    # imagens
    pub = os.path.join(DOCS, "public")
    os.makedirs(pub, exist_ok=True)
    for f in ("banner-dark.svg", "banner-light.svg", "demo.svg"):
        shutil.copy(os.path.join(ROOT, "assets", f), os.path.join(pub, f))
    shutil.copy(os.path.join(ROOT, "plugins/flow/.claude-plugin/icon.png"), os.path.join(pub, "icon.png"))
    for f in ("logo.svg", "favicon.svg"):
        shutil.copy(os.path.join(DOCS, ".vitepress", "theme", f), os.path.join(pub, f))
    print("docs gerados em", DOCS)


if __name__ == "__main__":
    main()
