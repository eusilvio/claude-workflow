# Changelog

Histórico de versões do plugin. O repositório foi consolidado num único commit na v2.23.0; a tag `v2.23.0` aponta para ele.

## 2.23.0 - 2026-12-01

Auditoria de produto, o resto:

- **Workflow é o runtime padrão do `/flow:run`**: um `flow-item` por issue (implementer, QA, correção), com resultado estruturado. Pergunta de produto volta para você como `NEEDS-USER` em vez de virar suposição. O runtime de agentes em background continua com `--classic` (e é o que `--live` e `--headless` usam).
- **`/flow:status`** (o que precisa de você, o que está pronto, o que parou, custo) e **`/flow:approve`** (mostra o que você aprova e faz o merge com os gates do `/flow:merge`).
- **Passada adversarial no QA, por risco**: `flowctl risk` marca diff que mexe em auth, dinheiro, dados, exclusão, concorrência ou segurança, e o QA procura contraexemplos, questiona a spec e testa se os testes novos falham na base.
- **Specs versionadas para equipes**: `flowctl spec init --tracked` guarda as specs em `docs/flow-specs/`, junto do PR.
- **`flowctl.py` dividido** em `flowlib/` (core, events, state, runtime, slices, specs, qa, qaenv, merge, telemetry), sem dependência circular; o CLI não mudou.
- **Posicionamento**: camada de confiabilidade para o código que agentes escrevem, com a tabela do que o flow garante e do que não garante.
- 73 testes.

## 2.22.0 - 2026-12-01

Correções da auditoria de produto (P0):

- Autorização do `/flow:run --merge` presa ao escopo: só as issues que você nomeou no comando, ou, sem nomes, só itens que entraram no flow depois dela. Uso único por item (registra o sha mergeado) e validade padrão de 8 horas (era 24).
- `--auto` não inventa requisito: decisão mecânica ou de implementação dentro do contrato pode ser automática; decisão de produto sem recomendação na issue para o item (`blocked`, `needs-user`), e `NEEDS USER` nunca é decidido sozinho.
- UNVERIFIED vira waiver explícito: o `/flow:merge` lista cada linha, pede seu aceite e registra `QA waiver:` na issue com quem aceitou, quais critérios e o sha. O `/flow:run --merge` nunca aceita UNVERIFIED.
- Matriz de suporte declarada: macOS, Linux e Windows pelo WSL2.
- 3 testes novos (69 no total).

## 2.21.0 - 2026-12-01

- `/flow:init` e `/flow:learn` rodam em Sonnet (`model: sonnet` no frontmatter). Nas evals, mesma nota do Opus com metade do custo ou menos: init US$ 0,18 → 0,09, learn US$ 0,31 → 0,11. O `/flow:issue` continua no modelo da sessão, porque com Sonnet a nota da spec caiu de 1,00 para 0,17.
- Primeira medição publicada em `plugins/flow/evals/README.md`.

## 2.20.0 - 2026-12-01

Revisão, fase 2:

- `run`, `verify` e `implement` divididos em núcleo (abaixo de 5k tokens, o que sobrevive à compactação) + `references/` lidas sob demanda.
- Hook `after-compact` (SessionStart `compact`): devolve as regras do pipeline e o `flowctl ls` ao contexto depois de compactar.
- QA testa UI no browser quando há um disponível (Claude in Chrome, browser embutido, Playwright), com screenshot como evidência.
- File Map manual deixa de ser obrigatório no self-review e sai do relatório do `/flow:init`; o codemap de símbolos continua.
- `userConfig`: coautoria, biome e anúncio de modelo viram preferências desligadas por padrão; os ajustes `FLOW_*`/`PIPELINE_*` viram opções (hook `options-sync` + `scripts/flowopts.py`).
- `flowctl idle <n>`: agente parado há mais de 5 min (cache frio) é trocado por um novo que começa do QA report.
- Ênfase em maiúsculas removida do texto das skills (97 ocorrências); o que não pode falhar continua em gate de script.
- Revisor de spec opcional (`--review-spec`, agente `flow:spec-reviewer`, só leitura) para `feat:`.
- Workflows chamados por nome (`flow:flow-item`, `flow:flow-specs`) e com saída estruturada por JSON schema; regra de spec-suspect igual à do `run` (mesmo critério e mesma evidência).
- Agentes pré-carregam a skill pelo campo `skills` em vez de ler o arquivo cru.
- Marcadores de protocolo em inglês (`## Reply to QA`, `Test traps`, `Trigger`/`Trap`/`How to test`/`Source`); playbooks antigos continuam lidos.
- `--live` (semântica) separado de `--office` (visualização); `--realtime` vira atalho dos dois. Features congeladas; modo vivo e `--workflow` marcados como experimentais.
- `plugin.json`: `engines`, `network.hosts`, `userConfig` e ícone.
- 3 casos de eval em `evals/` para `claude plugin eval` com ablação; 8 testes do orquestrador (`test_workflows.py`) e 4 de preferências e compactação; 66 testes no total.
- CI em Node 24 (actions v7); branch padrão agora é `main`.

## 2.19.0 - 2026-12-01

Correções da revisão (fase 1):

- Frontmatter: toda `description` e `argument-hint` entre aspas. `run` e `learn` não parseavam num parser estrito, e `implement`/`implementer` cortavam a descrição no `#N`.
- `/flow:run --merge` só mergeia com a autorização que o hook `merge-auth` grava quando você digita a flag; o `flowctl merge` recusa sem ela, e ninguém consegue tocar no marcador.
- `guard-bash`: normaliza `/usr/bin/gh`, `env`/`command`/`sudo` e `bash -c`; lê o arquivo do `git commit -F`; só o `flow:qa` posta QA report; `flow:explorer` e `flow:log-reader` ficam só leitura.
- Agentes: `flow:qa` sem `Edit`/`NotebookEdit`, `flow:spec` com ferramentas de leitura + Bash, `maxTurns` em todos; `/flow:verify` sem `Edit` no `allowed-tools`.
- `pipeline.sh`: `--permission-mode dontAsk`, allowlist estreita (sem `node`, `python3` e `curl` genéricos), teto de gasto `PIPELINE_BUDGET_USD` (padrão 25) e aviso no `PIPELINE_YOLO`.
- `wt.sh`: respeita `.worktreeinclude`, mostra a falha de instalação de dependências e não apaga worktree com mudança não commitada sem `--force`.
- `/flow:init` confere a branch protection da default; o README avisa que hook é defesa em profundidade, não fronteira.
- `papercut` fora do menu; limpeza de `BUILTIN_INHERIT` e do matcher `MultiEdit`.
- `sync-codex.py` e `sync-agy.py` saem do plugin para `tools/`.
- CI no GitHub Actions: testes, skill-lint e `claude plugin validate --strict`. 8 testes novos (54 no total).

## 2.18.0 - 2026-12-01

- feat(flow): /flow:init sets up flow in an existing repo (#1)
- chore(flow): prepare for the plugin directory (#2)
- docs: distribution through GitHub only (#3)

## 2.17.0 - 2026-11-27

- feat(flow): --workflow runs specs and each issue's implement/QA loop as Workflows

## 2.16.0 - 2026-11-26

- feat: modo vivo do /flow:run --realtime - pares impl<->QA falando direto, partes autossuficientes, flowctl heavy/busy/capacity/regions, modelo de cada agente no escritorio
- fix(live): partida do escritório zera o tempo ocioso
- docs(run): spec aparece no escritório com marcador provisório
- fix(flowctl): modo vivo libera mais de 3 partes de QA
- docs(implement,run): integrador só junta as partes e abre o PR
- fix: tira do ce72ef3 edições em andamento que não eram desta mudança
- feat(flow): add papercuts, telemetry metrics, skill linter, check-runner and ablation

## 2.15.0 - 2026-11-25

- feat: /flow:run --merge mergeia o que passou limpo e remove os worktrees; escritório cai no fim; sai a página de QA ao vivo

## 2.14.0 - 2026-11-25

- feat: orquestrador sobe o ambiente de QA uma vez e os agentes só testam

## 2.13.0 - 2026-11-25

- feat: sala de espera no escritório ao vivo com os agentes que ainda vão entrar

## 2.12.1 - 2026-11-25

- fix: escritório mostra o integrador trabalhando e o coordenador esperando as partes

## 2.12.0 - 2026-11-25

- feat: escritório mostra um boneco por agente com PC próprio e /flow:run --auto aceita as recomendações

## 2.11.0 - 2026-11-25

- feat: agentes vivem até o merge e cada implementer conversa com seu QA

## 2.10.0 - 2026-11-25

- feat: /flow:run divide o QA em partes paralelas e junta num QA report único

## 2.9.0 - 2026-11-25

- feat: /flow:run corta issue grande em partes e roda vários implementadores em paralelo

## 2.8.0 - 2026-11-25

- feat: /flow:run --realtime abre escritório 3D em que cada issue é um agente trabalhando no setor da etapa

## 2.7.0 - 2026-11-25

- feat: /flow:verify --realtime abre página ao vivo com o mascote testando cada critério

## 2.6.0 - 2026-11-23

- feat: /flow:merge roda /flow:learn sozinho quando há sinal, em vez de sugerir

## 2.5.1 - 2026-11-18

- feat: orquestrador /flow:run com flowctl, isolamento por issue e guardrails corrigidos

## 2.4.1 - 2026-11-10

- fix: /flow:implement roda em sonnet tambem no modo interativo

## 2.4.0 - 2026-11-10

- feat: hook model-announce mostra o modelo de cada agente e skill

## 2.3.0 - 2026-11-10

- feat: cerebro do repo e /flow:learn

## 2.2.0 - 2026-11-10

- feat: armadilhas de teste do QA e codemap

## 2.0.0 - 2026-11-10

- feat: empacota o workflow como plugin "flow"
- docs: README novo com banner, demo animada, exemplos reais de issue e QA report, FAQ
