---
name: scoped-checks
description: Rodar lint/typecheck/testes so no que a mudanca alcanca - conjunto de arquivos alterados, dependentes pelo grafo de modulos, e quando escalar para a suite inteira. Use em /fix-issue passo 5, em /verify-issue passo 2 e sempre que rodar a suite completa custar minutos que o diff nao justifica.
---

# Scoped checks

Rodar a suite inteira a cada round de QA e o maior custo fixo do pipeline.
Um diff de 3 arquivos nao precisa de 1500 testes para provar que nao quebrou
nada - precisa dos testes que **conseguem enxergar** aqueles 3 arquivos.

Esta skill define esse conjunto e diz quando ele nao basta.

## Passo 1 - o conjunto alterado

Sempre derive de git, nunca de memoria do que voce editou:

```bash
git diff --name-only origin/main...HEAD          # PR ja aberto / branch de feature
git diff --name-only HEAD                        # trabalho ainda nao commitado
git status --porcelain | awk '{print $2}'        # inclui arquivo novo nao rastreado
```

Una as tres saidas. Arquivo de teste novo tambem entra: ele e alvo, nao so
gatilho.

Agrupe por pacote/workspace - cada runner so entende caminhos do proprio
diretorio.

## Passo 2 - de arquivo alterado para teste que o alcanca

**Vitest: use `related`.** Ele resolve o grafo de imports e roda todo teste
que importa o arquivo, direta ou transitivamente. E exatamente o "e o que
depende dele" pedido.

```bash
# caminhos relativos a raiz do pacote
cd apps/api && pnpm exec vitest related --run src/modules/members/members.service.ts src/shared/cache.ts
```

Medido neste repo: `related` de um service = 3 arquivos / 57 testes / ~3.6s,
contra ~35s da suite da API. Se `related` nao casar nenhum teste, ele sai
verde com 0 arquivos - isso **nao** e prova de nada, e sinal de que o arquivo
nao tem cobertura. Reporte como `sem cobertura`, nao como verde.

**Biome: passe os arquivos.** `biome check` aceita caminhos.

```bash
cd apps/api && pnpm exec biome check --diagnostic-level=error src/a.ts src/b.ts
```

**tsc: nao existe escopo por arquivo.** `tsc --noEmit` e do projeto inteiro,
por design (checagem de tipos e global). Escopo aqui e por **pacote**: rode
typecheck so nos pacotes tocados pelo diff.

```bash
pnpm turbo run typecheck --filter='...[origin/main]'   # pacotes afetados + dependentes
pnpm --filter @semeia/api typecheck                    # um pacote so
```

O `...[origin/main]` do turbo ja e o equivalente de `related` em nivel de
pacote: pega os afetados **e** quem depende deles.

**pytest: nao ha grafo pronto.** Sem `pytest-testmon` instalado, monte o
conjunto por import:

```bash
cd services/semeia-ia
# arquivo alterado: src/semeia_ia/analyzers/churn.py -> modulo semeia_ia.analyzers.churn
grep -rl "semeia_ia.analyzers.churn\|from .churn\|import churn" tests/ | sort -u
.venv/bin/pytest $(grep -rl "semeia_ia.analyzers.churn" tests/ | tr '\n' ' ') -q
```

Sempre inclua o `tests/test_<nome>.py` homonimo mesmo que o grep nao ache.
Se o grep voltar vazio, caia para `-k "<nome-do-modulo>"` antes de desistir.

## Passo 3 - quando escalar para a suite inteira

Escopo e otimizacao, nao regra. Escale para **suite completa do pacote** (ou
do repo) quando qualquer um destes for verdade:

- O diff toca config, lockfile, tsconfig, vitest config, `package.json`,
  schema Drizzle, migration, ou `.env` de exemplo. Esses mudam o mundo de
  todo mundo e o grafo de imports nao ve isso.
- O diff toca um pacote compartilhado (`packages/types`, `packages/utils`,
  `packages/hooks`) - use o turbo com `...[origin/main]`, que sobe a cadeia.
- A mudanca usa carga dinamica, injecao por string, registro por nome de
  arquivo, geracao de codigo, ou fixture/snapshot compartilhado. O grafo
  estatico nao alcanca nada disso.
- `related` retornou 0 arquivos de teste.
- E o **ultimo round antes de abrir o PR** e o diff passou de ~15 arquivos.
  Aqui o escopo deixou de pagar.

## O que o escopo NAO prova - diga isso no relatorio

Um run escopado verde prova: nenhum teste que enxerga o diff quebrou. Nao
prova ausencia de regressao global. Ao reportar, seja literal:

```
Testes (escopados ao diff): 3 arquivos, 57 testes, verde.
Escopo: vitest related sobre members.service.ts, cache.ts.
Nao coberto: suite completa da API (1482 testes) nao rodou neste round.
```

Nunca escreva "todos os testes passaram" quando so o subconjunto rodou. Essa
frase e a diferenca entre um relatorio util e um falso verde.

## Ordem de execucao

Rode na ordem barato -> caro e pare no primeiro vermelho:

1. Biome nos arquivos alterados (milissegundos)
2. `vitest related` / pytest do conjunto (segundos)
3. typecheck dos pacotes afetados (dezenas de segundos)
4. build - so quando o diff toca `apps/web` (o build do Next e o unico que
   pega erro que o `tsc --noEmit` deixa passar; ver CLAUDE.md) ou quando algo
   acima ja passou e o PR vai abrir

Regra 0 de qualquer repo com divida pre-existente continua valendo: cruze o
arquivo que falhou contra o diff antes de chamar de regressao. No Semeia isso
esta em `rodar-checks`.
