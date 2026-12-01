# Evals do flow

Três casos que medem o plugin contra uma sessão sem ele (`--ablation with-without`).
Cada um monta um repo pequeno com `setup.sh` e roda um comando do flow.

| Caso | Comando | O que prova |
|---|---|---|
| `init-check` | `/flow:init --local --check` | detecta os comandos do repo, aponta o que falta no CLAUDE.md e não escreve nada |
| `issue-local` | `/flow:issue --local ...` | escreve uma spec local com mapa `path:linha` e critérios com `verify:` |
| `learn-rule` | `/flow:learn "..."` | grava a regra como nota no cérebro, ancorada no código |

Rodar (custa dinheiro: cada run é uma sessão `claude` completa):

```bash
claude plugin eval plugins/flow --scaffold --trust-plugin --no-publish \
  --allow-tools Write Edit Bash --runs 1 -j 3 --max-cost-usd 10
```

O `--scaffold` é necessário para o `setup.sh` montar o repo. No Linux o Bash roda
em sandbox e pede `bubblewrap` e `socat`; no Ubuntu 24.04+ o AppArmor bloqueia o
bubblewrap até você rodar `sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0`
(vale até o reboot) ou instalar o perfil descrito em
https://code.claude.com/docs/en/sandboxing. Os resultados ficam em `evals/results/`
(fora do git).

## Resultado (2026-12-01, v2.20.0)

Claude Code 2.1.333, Opus 5.5, 1 run por braço, juiz Haiku com 3 votos. Custo total: US$ 1,17.

| Caso | Com o flow | Sem plugin | Diferença |
|---|---|---|---|
| `init-check` | **1,00** | 0,33 | +0,67 |
| `issue-local` | **1,00** | 0,00 | +1,00 |
| `learn-rule` | **1,00** | 0,00 | +1,00 |

O que aconteceu sem o plugin: no `init-check`, o relatório não cobriu os comandos
nem o CLAUDE.md faltando; no `issue-local`, a sessão corrigiu o código direto em vez
de especificar o bug (e não houve spec com critérios verificáveis); no `learn-rule`,
a regra ficou só na resposta, sem nota no repositório.

Com o plugin, no `issue-local` o `/flow:issue` localizou a causa em
`src/desconto.js:4-5`, mediu o problema (474.538 resultados fracionados entre 0 e
5.000 centavos) e, em vez de chutar a regra de arredondamento, marcou a decisão como
`NEEDS USER` com as três opções. Os indicadores de plugin desse caso (arquivo em
`.flow/specs/` e linha `ISSUE:<n>`) falharam por limite do ambiente de eval: o
sandbox de Bash não deixa o `flowctl` gravar em `.flow/` (`Read-only file system`).
Eles não entram na nota.

Uma run por braço é amostra pequena: rode com `--runs 3` antes de comparar versões.

## Custo por modelo (2026-12-01)

Mesmos casos, só o braço com plugin, `--model sonnet`:

| Caso | Opus 5.5 | Sonnet | Nota com Sonnet |
|---|---|---|---|
| `init-check` | US$ 0,18 | US$ 0,09 | 1,00 (igual) |
| `issue-local` | US$ 0,32 | US$ 0,13 | 0,17 (spec ruim) |
| `learn-rule` | US$ 0,31 | US$ 0,11 | 1,00 (igual) |

Por isso `init` e `learn` têm `model: sonnet` no frontmatter, e `issue` fica no modelo da sessão.
