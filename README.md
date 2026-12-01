<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
  <img src="assets/banner-light.svg" alt="flow - issue, implement, verify, merge" width="100%">
</picture>

<br>

[![Claude Code plugin](https://img.shields.io/badge/Claude_Code-plugin-e8613a?style=flat-square&logo=anthropic&logoColor=white)](https://code.claude.com/docs/en/plugins)
[![versão](https://img.shields.io/badge/versão-2.23.0-1a1d24?style=flat-square)](plugins/flow/.claude-plugin/plugin.json)
[![modelos](https://img.shields.io/badge/opus_·_sonnet_·_haiku-roteados_por_estágio-1a1d24?style=flat-square)](#modelos)
[![merge](https://img.shields.io/badge/merge-sempre_humano-c2410c?style=flat-square)](#guardrails)
[![docs](https://img.shields.io/badge/docs-eusilvio.github.io-e8613a?style=flat-square)](https://eusilvio.github.io/claude-workflow/)

**Uma camada de confiabilidade para o código que agentes escrevem.**<br>
Uma frase vira issue com critérios verificáveis, PR implementado e QA com evidência,<br>
cada etapa numa cabeça diferente. Nada é aprovado sem prova, e o merge é seu.

[Instalar](#-instalação) · [Como funciona](#-como-funciona) · [Comandos](#-comandos) · [Critérios executáveis](#-critérios-executáveis) · [QA que aprende](#qa-aprende) · [Codemap](#codemap) · [Cérebro](#brain) · [FAQ](#-faq) · [English](plugins/flow/README.md) · **[Site](https://eusilvio.github.io/claude-workflow/)**

</div>

<br>

<p align="center">
  <img src="assets/demo.svg" alt="Terminal: /flow:issue com --agent investiga, abre a issue #231, cria o worktree, implementa, abre o PR #232, QA reprova o critério C4, o implementer corrige no mesmo PR, QA aprova 6/6 e devolve /flow:merge 232" width="860">
</p>

---

## O problema

Pedir para um agente "corrigir o bug" funciona até o dia em que não funciona. O padrão de falha é sempre o mesmo:

- **Ele avalia o próprio trabalho.** Quem escreveu o código lê o diff, acha que está certo e diz que terminou. O teste que ele escreveu passa, porque testa o que ele *acha* que o código faz.
- **A spec mora na sua cabeça.** "Corrige o desconto" não diz o que acontece com orçamentos antigos, nem qual erro aparece com a lista vazia. O agente escolhe sozinho e você descobre em produção.
- **Seu checkout vira refém.** Enquanto ele trabalha, você não pode trocar de branch nem mexer em nada.

## Os três comandos do dia a dia

```text
/flow:run "fix: orçamento não aplica desconto quando o cliente é filial"   # da frase ao PR com QA
/flow:status                                                              # o que precisa de você agora
/flow:approve 232                                                         # aprovar e fazer o merge
```

O resto (`/flow:issue`, `/flow:implement`, `/flow:verify`...) são as mesmas etapas chamadas uma a uma, para quem quer controlar cada passo.

## O que o flow garante, e o que não garante

| Garantia | Quem cobre |
|---|---|
| **A implementação cumpre o contrato** (spec compliance) | QA em contexto limpo, um critério por vez, com evidência capturada; sem evidência é FAIL |
| **O comportamento está certo em casos reais** (behavioral correctness) | o mesmo QA nos caminhos de falha e, em diff de risco (auth, dinheiro, dados, exclusão, concorrência), uma passada adversarial que procura contraexemplos e questiona a própria spec |
| **A engenharia é boa** (engineering quality) | só em parte: o self-review do implementer e a revisão do diff no merge. Gosto de arquitetura não reprova um PR que cumpre o contrato |

Se a spec estiver errada, implementer e QA podem cumprir o papel e ainda entregar a coisa errada. Por isso existem o gate de decisões em aberto, o revisor de spec opcional (`--review-spec`) e a passada adversarial: são os pontos em que alguém desconfia do contrato, não só do código.

## A ideia

O **flow** separa o trabalho em estágios que não confiam um no outro:

<table>
<tr>
<td width="25%" valign="top">

**1 · Spec**<br>
<sub>sua sessão</sub>

Investiga o código, pergunta o que só você sabe e abre uma issue com `path:linha`, contratos e critérios **executáveis**.

</td>
<td width="25%" valign="top">

**2 · Implement**<br>
<sub>`flow:implementer` · sonnet</sub>

Implementa num **worktree próprio**, roda os checks escopados ao diff e abre o PR. Não sabe o que você pensou, só o que está escrito.

</td>
<td width="25%" valign="top">

**3 · QA**<br>
<sub>`flow:qa` · opus</sub>

Contexto limpo, nunca viu o código. Roda os comandos da issue e exercita a API e os dados. **Default é FAIL.**

</td>
<td width="25%" valign="top">

**4 · Merge**<br>
<sub>você</sub>

Gates de CI, QA e review do diff. É o único passo irreversível, e por isso só acontece quando você digita o comando.

</td>
</tr>
</table>

Quem escreve a spec não implementa. Quem implementa não avalia. Quem avalia não edita código. **Quem mergeia é você.**

<br>

## ⚡ Instalação

```bash
claude plugin marketplace add eusilvio/claude-workflow
claude plugin install flow@claude-workflow
```

Ou num comando só: `claude plugin install flow --marketplace eusilvio/claude-workflow` (no terminal) ou `/plugin install flow --marketplace eusilvio/claude-workflow` (dentro da sessão).

Pronto. Na próxima sessão os comandos `/flow:*` aparecem no menu e os hooks já estão ativos.

> [!NOTE]
> O flow é distribuído **só por este repositório**, que é o próprio marketplace. Ele não está no diretório de plugins do claude.ai, porque o diretório só aceita scripts e hooks de organizações verificadas, e são eles que fazem o flow funcionar. Instalando por aqui você recebe tudo. [Mais no FAQ](#diretorio).

Num projeto que já existe, rode uma vez dentro do repo:

```text
/flow:init            # GitHub: confere gh, CLAUDE.md, cérebro, playbook de QA e labels
/flow:init --local    # sem GitHub: specs e cérebro locais, fora do git
# equipe sem issues no GitHub: flowctl.py spec init --tracked guarda as specs em docs/flow-specs/, versionadas, junto do PR
/flow:init --check    # só o relatório do que falta, sem escrever nada
```

Ele detecta os comandos de lint, typecheck e teste, completa o `CLAUDE.md`, cria o [cérebro](#brain) e o `qa-playbook.md` e termina com uma checklist. Pergunta antes de escrever e nunca commita: você revisa o diff e commita.

<details>
<summary><b>Pré-requisitos</b></summary>

<br>

- **Sistemas:** macOS e Linux, e Windows pelo WSL2. Windows nativo não é suportado: o `flowctl` usa `fcntl` e os worktrees são criados por um script Bash.
- Claude Code ≥ 2.1.333
- `gh` autenticado (`gh auth login`), `git`, `python3`
- `jq`, só para o [backlog headless](#backlog-headless)
- Com o [sandbox](https://code.claude.com/docs/en/sandboxing) do Claude Code ligado, libere escrita em `.flow/` e `.git/flow/` do repo: é onde o `flowctl` guarda estado e specs locais (nas evals, sem essa liberação, o `spec new` falha com `Read-only file system`)

O repositório é público, então não precisa de acesso especial. O `marketplace add` clona pelo git da sua máquina: sem chave SSH configurada no GitHub, exporte `CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1` antes.

Para atualizar, traga o catálogo novo e depois o plugin:

```bash
claude plugin marketplace update claude-workflow
claude plugin update flow@claude-workflow
```

Na sessão aberta, `/reload-plugins`. Cada versão sobe o `version` do `plugin.json`; sem isso o `update` diz que já está na última.

</details>

<details>
<summary><b>Desenvolvendo o próprio plugin</b></summary>

<br>

Instalar pelo marketplace copia o plugin para um cache versionado: edição no clone **não** chega à sua sessão até o próximo `claude plugin update`. Para editar e ver na hora, carregue o plugin direto do clone como *skills-dir plugin*:

```bash
git clone git@github.com:eusilvio/claude-workflow.git ~/src/claude-workflow
claude plugin uninstall flow@claude-workflow 2>/dev/null       # evita carregar duas cópias
ln -s ~/src/claude-workflow/plugins/flow ~/.claude/skills/flow
claude plugin list                                              # deve mostrar flow@skills-dir ✔ loaded

# antes de cada push
claude plugin validate --strict ~/src/claude-workflow/plugins/flow
python3 -m unittest discover -s ~/src/claude-workflow/plugins/flow/tests
```

Depois de editar, basta `/reload-plugins`. Os nomes continuam os mesmos (`/flow:*`, `flow:qa`...).

</details>

<br>

## 🔁 Como funciona

```mermaid
flowchart LR
    U(["você descreve"]) --> I["/flow:issue<br/>/flow:feature<br/>flow:spec"]
    I -->|"ISSUE:N"| O{"/flow:run<br/>gate + agenda"}
    O -->|"NEEDS USER"| U
    O --> W[["worktree, portas, tmp<br/>../repo-wt/N"]]
    W --> M["flow:implementer<br/>(sonnet)"]
    M -->|"PR: url"| Q["flow:qa<br/>(opus)"]
    Q -->|"VERIFY:FAIL<br/>mesmo PR, mesmo agente"| M
    Q -->|"VERIFY:PASS"| H(["/flow:merge<br/>você"])
    Q -.->|"3 FAILs"| X(["volta pra você:<br/>a spec tem um problema"])

    classDef you fill:#c2410c,stroke:#c2410c,color:#fff
    classDef stop fill:#fee2e2,stroke:#dc2626,color:#7f1d1d
    class U,H you
    class X stop
```

### O orquestrador: `/flow:run`

Um único orquestrador comanda os agentes. Ele não escreve spec, código nem relatório de QA: decide **o que roda agora, o que espera e por quê**, lê a linha final de cada estágio e decide o próximo passo.

```text
/flow:run 231 240 "fix: orçamento não aplica desconto quando o cliente é filial" "feat: exportar O.S. em CSV"
/flow:run --backlog backlog.md --jobs 3
```

- **Runtime:** por padrão, um Workflow por issue (`flow-item`), determinístico: o script roda implementer, QA e correção, lê resultados estruturados e para sozinho nas regras mecânicas; o orquestrador fica com agenda, usuário e julgamento. `--classic` troca por agentes em background conduzidos pelo orquestrador.
- **Spec:** cada descrição vira issue por um `flow:spec` próprio, em paralelo (um Workflow `flow-specs` no runtime padrão).
- **Gate:** antes de gastar uma implementação, `flowctl.py gate` confere se há critérios, se toda decisão em aberto tem resolução e se nada é `NEEDS USER`. No modo interativo ele te pergunta e grava a resposta na issue.
- **Agenda:** até `--jobs` issues em paralelo, nunca duas que citam o mesmo arquivo (dariam dois PRs em conflito).
- **Isolamento:** worktree, portas e diretório temporário próprios por issue; banco de teste compartilhado entra numa fila (`flowctl.py locked testdb`).
- **Loop:** FAIL vira uma rodada de correção com o QA report literal, e o QA re-verifica com a resposta do implementer. Para no 3º FAIL ou antes, quando o mesmo critério reprova duas vezes com a mesma evidência (sinal de spec, não de código). No `--classic`, o mesmo implementer e o mesmo QA continuam por `SendMessage`.
- **Perguntas:** dúvida técnica vira suposição registrada; fato que só você tem (comportamento de produto, regra de negócio) para o item com `NEEDS-USER` e volta para você, nunca é inventado.
- **Quadro:** `flowctl.py ls` a qualquer momento, de qualquer terminal. O estado fica em `.git/flow/` e sobrevive a reinício de sessão: o próximo `/flow:run` retoma.

Atalhos que caem no orquestrador:

```text
/flow:issue "..." --agent       # abre a issue e entrega para o /flow:run
/flow:feature "..." --agent
/flow:implement 231 --agent     # issue já existe
/flow:run 231 --classic         # mesma cadeia com agentes em background (ponte implementer-QA, corte de issue grande)
```

#### Modo local: sem issue no GitHub

Para quem não quer issue: com `--local` (ou no repo onde rodou `flowctl.py spec init` uma vez), o contrato de cada item vira um arquivo `.flow/specs/<N>.md` no checkout principal, **fora do versionamento** (o `spec init` grava a pasta em `.git/info/exclude`, que não é commitado). O resto do pipeline não muda: spec, gate, worktree, implementer, QA, loop de correção e merge.

```text
/flow:run --backlog backlog/lote-1.md --local
/flow:issue "..." --local --agent
```

- O número da spec começa em 7001 (`FLOW_SPEC_BASE`) e ocupa o lugar do número da issue: estado do `flowctl`, worktree, branch `feat/7001-...`, linha `ISSUE:7001`.
- Decisões do implementer e relatórios de QA viram comentários dentro do próprio `.md`; o gate lê o corpo dele.
- O PR continua existindo (review, CI e merge dependem dele) e leva `Flow-Spec: 7001` no lugar de `Closes #N`, mais o título e os critérios, porque o revisor só vê o PR. O merge encerra a spec.
- Worktree nasce do `origin` e não tem arquivos não rastreados: todo estágio lê a spec do checkout principal via `flowctl.py spec ...`, de qualquer worktree.
- Todos os estágios falam com o contrato só por `flowctl.py spec` (`body`, `view`, `qa`, `comment`, `edit`, `ref`, `close`), que atende issue do GitHub e spec local do mesmo jeito.

Os estágios conversam por `SendMessage`: no round 2, o implementer ainda tem o código na cabeça e o QA ainda tem a evidência do FAIL. Ninguém recomeça do zero, e por isso um round de correção custa uma fração do primeiro.

**Nenhum agente morre antes do merge.** Implementer e QA de cada item (partes incluídas) ficam vivos até o `/flow:merge`: rodadas seguintes, modo headless e o gate do merge voltam aos mesmos agentes. Se o gate do `/flow:merge` acha um problema, ele devolve ao implementer que escreveu o código e retesta com o QA que já conhece a evidência. Agente novo quando o antigo não existe mais (outra sessão) ou quando esfriou: o cache de um subagente dura uns 5 minutos, e retomar depois disso relê o histórico inteiro a preço cheio. Antes de retomar, `flowctl idle <n>` diz `WARM` (retoma o mesmo) ou `COLD` (agente novo começando do QA report, que sai mais barato).

**Cada implementer conversa com o seu QA.** O orquestrador repassa as mensagens literalmente, nos dois sentidos: um estágio que precisa de um fato que só o par sabe termina com `ASK: <pergunta>` e recebe a resposta (`ANSWER:`); toda correção termina com uma `## Reply to QA` (corrigido em `<sha>` / contestado com reprodução / não reproduz), que o QA recebe junto com o pedido de reteste. Até 2 perguntas por estágio por rodada; no escritório `--realtime` a conversa aparece como balão.

<br>

## 🧰 Comandos

| | Comando | Faz | Termina com |
|:-:|---|---|---|
| 📊 | `/flow:status [#n ...]` | O que precisa de você, o que está pronto para aprovar (com as evidências e cada critério UNVERIFIED), o que está rodando e o que parou e por quê, mais o custo registrado. Só leitura | quadro |
| ✅ | `/flow:approve <pr \| #issue>` | Mostra o que você está aprovando (CI, QA, cada UNVERIFIED que viraria waiver, sha avaliado) e faz o merge só depois do seu sim. Os mesmos gates do `/flow:merge`. Só roda quando você digita | relatório |
| 🧭 | `/flow:init [--local] [--check]` | Prepara um repo existente: confere git, `gh` e o remote, detecta lint/typecheck/teste (CLAUDE.md, `package.json`, Makefile, `pyproject`, CI), completa o `CLAUDE.md` com os comandos e a base do PR, cria o cérebro e o `qa-playbook.md` com o Setup preenchido, confere a branch protection e cria as labels que `/flow:issue` e `/flow:feature` usam. Idempotente; pergunta antes de escrever e nunca commita | `INIT:READY` · `INIT:PARTIAL <falta>` · `INIT:FAILED <motivo>` |
| 📝 | `/flow:issue <descrição>` | Investiga o código e abre issue de correção ou melhoria: mapa `path:linha`, contratos entre camadas, decisões em aberto, critérios com `verify:` | `ISSUE:<n>` |
| ✨ | `/flow:feature <descrição> [--review-spec]` | Para o que ainda não existe: onde vai morar, qual padrão espelhar, o que é MVP e o que fica de fora | `ISSUE:<n>` |
| 🔨 | `/flow:implement <n> [--here]` | Gate de decisões em aberto, implementação no worktree da issue (`--here`: no checkout atual), self-review, checks escopados ao diff e PR com `Closes #n` | `PR: <url>` |
| 🔍 | `/flow:verify <n>` | QA por comportamento: roda os `verify:`, testa os caminhos de falha, posta o `## QA report` na issue | `VERIFY:*` |
| 🚢 | `/flow:merge <pr>` | Gates de CI, QA e diff, squash merge, apaga branch e worktree, fecha as issues | relatório |
| 🏷️ | `/flow:release <pr>` | Merge commit da branch de integração na default, preservando as duas | relatório |
| 🎛️ | `/flow:run <#n \| "fix: ..." \| "feat: ..."> [--backlog f] [--jobs K] [--parts P] [--auto] [--merge] [--live] [--office] [--realtime] [--agents K] [--classic] [--review-spec]` | Orquestra várias issues. **Por padrão, cada issue roda como um Workflow** (`flow-item`: implementer, QA, rodada de correção, até 3 rodadas, cada etapa com resultado estruturado); pergunta de produto volta para você como `NEEDS-USER`. `--classic` usa agentes em background que o orquestrador conduz, com a ponte entre implementer e QA e o corte de issue grande; `--live` e `--headless` usam o clássico. O resto: spec, gate, agenda sem conflito de arquivo, implement + QA em paralelo, loop de correção, quadro. Issue grande (3+ áreas do repo) o próprio orquestrador lê e corta em partes: contrato primeiro, até `--parts` implementadores em paralelo e um integrador que abre um PR só. O QA também se divide: partes em paralelo, cada uma com seus critérios, e o `flowctl` junta tudo num `## QA report` único. Com a receita `.flow/qa-env.sh` no repo, o orquestrador sobe o ambiente de QA uma vez só (`flowctl qa-env`: worktree do PR, build, app no ar) e todos os agentes de QA testam nele, até 8 partes; sem receita, cada parte sobe o seu, até 3. `--live` liga o **modo vivo** (experimental): o pipeline deixa de andar em ondas e vira uma empresa. O contrato (p0) deixa cada parte autossuficiente (dependências instaladas, stubs por parte, barrels já ligados, arquivos indivisíveis como dicionários i18n repartidos em regiões `@flow-part pN begin/end`), cada implementador entrega a parte direto ao próprio QA assim que termina, os dois conversam por `SendMessage` (FAIL vai para quem escreveu o código, que corrige; até 3 rodadas por par), a parte avisa o orquestrador e descansa; só então vem integração, QA global e merge. Comandos pesados passam por `flowctl heavy` (semáforo, `FLOW_HEAVY_SLOTS`) e `--agents K` (padrão 6) limita agentes trabalhando ao mesmo tempo. O escritório mostra o modelo de cada agente (lido do frontmatter das definições). `--office` abre um escritório 3D local, só visualização (lê os eventos do `flowctl` e não muda nada no pipeline), em que cada issue é um agente indo ao setor da etapa (spec, portaria, implementação, QA, oficina, pronto, bloqueado); issue dividida mostra um boneco por agente, cada um no seu PC; quem ainda vai entrar ou está vivo esperando a vez fica na sala de espera e vai para o PC quando começa. `--auto` aceita as recomendações em vez de perguntar e lista o que decidiu no relatório final. `--merge` faz o squash merge de cada item com CI verde e QA PASS sem UNVERIFIED, remove todos os worktrees dele e derruba o escritório no fim. `--workflow` troca os agentes em background por Workflows: um `flow-specs` para as descrições e um `flow-item` por issue (implement, QA e correção até 3 rodadas, para sozinho em spec-suspect), acompanhados em `/workflows`; sem ponte ASK/ANSWER (o estágio registra a suposição), sem fatiar e sem modo vivo, ignorado no `--headless` `--realtime` é o atalho de antes para `--live --office`. `--review-spec` põe um `flow:spec-reviewer` (staff engineer, só leitura) para ler cada spec de `feat:` antes do gate | itens prontos para merge |
| 🧠 | `/flow:learn <fato \| --from N \| --check \| --playbook>` | Grava conhecimento durável no [cérebro do repo](#brain): regra dita na conversa, destilação de uma issue fechada, revisão de notas velhas ou promoção das armadilhas de QA pendentes | notas no working tree |

`/flow:approve`, `/flow:merge` e `/flow:release` têm `disable-model-invocation`: **só rodam quando você digita**, e nenhuma skill ou agente os chama. A outra porta é o `/flow:run --merge`: o hook `merge-auth` grava a autorização só quando **você** digita a flag no prompt, e o `flowctl merge` recusa sem ela. A autorização vale só para as issues que você nomeou no comando (ou, sem nomes, só para itens que entraram nesse run), uma vez por item, por 8 horas. UNVERIFIED nunca passa pelo `--merge`: só pelo `/flow:merge`, com o seu aceite registrado na issue. O orquestrador (nunca um estágio) mergeia só o que passou em todos os gates. Isso é defesa em profundidade; a garantia de verdade é a branch protection do GitHub (veja [Guardrails](#guardrails)).

<br>

## ✅ Critérios executáveis

O critério de sucesso não é texto bonito: ele vem com a prova embutida.

```markdown
## Success criteria
- [ ] C1 Desconto aplicado uma única vez no total do orçamento
  verify: `npx vitest run src/modules/quotes/__tests__/discount.test.ts -t "applies discount once"` -> 1 passed
- [ ] C2 Orçamento sem itens é rejeitado
  verify: `curl -s -o /dev/null -w '%{http_code}' -X POST $API/v1/quotes -d '{"itens":[]}'` -> 400
- [ ] C3 Badge "com desconto" aparece na lista
  verify: MANUAL - /orcamentos, perfil comercial, a linha do orçamento mostra o badge laranja
```

**Por que isso importa:**
- O QA roda cada comando **exatamente como está escrito** e só depois testa os vizinhos (campo ausente, tipo errado, id inexistente, sem autenticação). Ele não precisa deduzir como provar um critério, que é a parte cara e subjetiva.
- Todo critério precisa ser **discriminante**: ficar vermelho se o agente escolher a outra interpretação plausível. Um critério que passa nos dois casos não certifica nada.
- `MANUAL` é exceção (aparência de UI). No modo `--agent` não há humano olhando, então esses critérios saem como `UNVERIFIED`, **nunca** como PASS.

<details>
<summary><b>Ver uma issue completa gerada pelo <code>/flow:issue</code></b></summary>

<br>

```markdown
Investigated at: 51ff112a

## Problem
`buildQuoteTotals` (apps/api/src/modules/quotes/calc.ts:58) aplica `discountPct` sobre o
subtotal e `applyQuoteDiscount` (service.ts:142) aplica de novo antes de persistir.
Orçamentos com desconto saem com o desconto em dobro no total.

## Map
- apps/api/src/modules/quotes/service.ts:142 - applyQuoteDiscount - segunda aplicação
- apps/api/src/modules/quotes/calc.ts:58 - buildQuoteTotals - primeira aplicação
- Types: QuoteTotals (packages/shared/src/quotes.ts:21) consumido em calc.ts:58, pdf/quote.ts:33
- Claims: o PDF lê `totals.total` e não recalcula - verified by
  `grep -n "discount" apps/api/src/modules/pdf/quote.ts` (0 hits)

## Scope
- Desconto aplicado em um único lugar (calc.ts); o service passa a só persistir
- Out of scope: recalcular orçamentos já emitidos (decisão comercial, ver Open decisions)

## Open decisions
- Orçamentos já salvos com desconto duplicado
  Recommended resolution: não alterar; só orçamentos criados ou editados após o deploy

## Success criteria
- [ ] C1 Desconto de 10% sobre subtotal 1000 resulta em total 900
  verify: `npx vitest run src/modules/quotes/__tests__/calc.test.ts -t "discount once"` -> 1 passed
- [ ] C2 Regressão: o teste fica vermelho na base e verde na branch
  verify: gate de regressão do qa-criteria
- [ ] C3 `applyQuoteDiscount` não existe mais
  verify: `grep -rn "applyQuoteDiscount" apps/api/src` -> 0 hits
- [ ] C4 Orçamento sem itens é rejeitado
  verify: `curl -s -o /dev/null -w '%{http_code}' -X POST $API/v1/quotes -d '{"itens":[]}'` -> 400
```

</details>

<details>
<summary><b>Ver um QA report postado pelo <code>flow:qa</code></b></summary>

<br>

```markdown
## QA report - round 1 @ 7c1e9a0

**Verdict: FAIL** (3 de 4 PASS, 1 FAIL, 0 UNVERIFIED)

Exercitado por HTTP contra a API real (`http://127.0.0.1:3911/v1`, banco `app_test`),
com conferência das linhas no Postgres depois de cada escrita.

| Critério | Resultado | Evidência |
|---|---|---|
| C1 desconto aplicado uma vez | PASS | vitest calc.test.ts -t "discount once" -> 1 passed |
| C2 regressão | PASS | base: 1 failed (total 810) · branch: 1 passed (total 900) |
| C3 sem lógica duplicada | PASS | grep applyQuoteDiscount apps/api/src -> 0 hits |
| C4 orçamento sem itens rejeitado | FAIL | POST /v1/quotes {"itens":[]} -> 500 "Cannot read properties of undefined (reading 'reduce')" |

### Defects
1. `apps/api/src/modules/quotes/calc.ts:61` - `itens.reduce` sem guarda para lista vazia.
   Validar `itens.min(1)` no schema Zod (schemas.ts:14) para responder 400.

### Not tested
- Escopo dos checks: vitest related (3 arquivos, 41 testes) | não coberto: suíte completa da API
```

</details>

<br>

<a id="qa-aprende"></a>

## 🧪 O QA aprende com o projeto

Todo projeto tem um jeito próprio de enganar quem testa: o mock que ignora o `where`, o seed que não tem filial, o 201 sem linha gravada, a lista vazia que vira 500. O `flow:qa` guarda isso no `docs/brain/qa-playbook.md` do repo, numa seção de **armadilhas de teste**. Cada armadilha é uma sonda pronta, com o gatilho que diz quando aplicá-la:

```markdown
### T7 · Lista vazia em cálculo agregado
- **Trigger:** critério que soma, conta ou faz média de itens de um registro
- **Trap:** escape - o QA testou só com itens; `[]` gerava 500 no `reduce` (#231)
- **How to test:** POST com `"itens": []` -> esperar 400 com mensagem, nunca 500
- **Source:** #231 round 1, #248 round 1 · seen 2x · last 2026-11-10
```

**O ciclo:**

```mermaid
flowchart LR
    Q["flow:qa<br/>encontra"] -->|"registra Tn"| P[("qa-playbook.md<br/>armadilhas")]
    P -->|"vira verify: e edge case"| I["/flow:issue<br/>/flow:feature"]
    P -->|"roda a sonda antes do PR"| M["flow:implementer"]
    P -->|"sonda obrigatória"| Q
    P -.->|"seen 3x"| A(["sugere automatizar:<br/>teste, lint, regra"])
```

- **O que vira armadilha**, em ordem de valor:
  1. **escape**: bug que passou por um QA aprovado. O QA detecta sozinho pelo `Origin:` da issue de bug.
  2. **veredito errado do próprio QA**.
  3. **falso verde**: teste verde na base, `related` com 0 testes, mock que ignora o filtro.
  4. **sonda de classe de defeito**: uma que pegou um bug e vale para outras features.
  5. **armadilha de setup**: algo que custou tempo nesta rodada e vai custar na próxima.

  Bug pontual que não ensina nada sobre como testar não entra.
- **Quem usa:**
  - a issue já nasce com a sonda no `verify:` (citando `T7`);
  - o implementer roda as sondas que casam com o diff antes de abrir o PR;
  - para o QA, aplicar uma armadilha que casa é obrigatório, e pular uma deixa o round incompleto.
- **Higiene:**
  - entrada repetida não duplica, só soma `vista Nx`;
  - o limite é de 30 armadilhas;
  - quando uma armadilha é vista 3 vezes, o QA sugere transformá-la em algo automático (teste, lint, regra no `CLAUDE.md`), porque memória serve para o que ainda não dá para automatizar.

O QA **não** commita o playbook no PR: com várias issues em QA ao mesmo tempo, cada PR acrescentando linhas no mesmo arquivo daria conflito entre todos eles. A armadilha nova vai para `.git/flow/playbook/<N>.md`, que todo worktree e todo QA seguinte já enxergam na hora, e o `/flow:merge` promove as pendentes para o `qa-playbook.md` sozinho (roda `/flow:learn --playbook --auto`), e você também pode rodar `/flow:learn --playbook` quando quiser.

<br>

<a id="codemap"></a>

## 🗺️ Codemap: índice de código que não envelhece

Mapa de arquivos mantido à mão (uma linha por arquivo, caminho e função) é ótimo até envelhecer, e ele envelhece em silêncio. O `codemap` junta duas camadas na hora da consulta:

| Camada | De onde vem | Atualização |
|---|---|---|
| **Símbolos com linha**: funções, tipos, rotas HTTP, tabelas, páginas | extraídos do código | recalculados **a cada consulta**, só nos arquivos que mudaram |
| **Função do arquivo**: "o que esse arquivo faz" | os mapas que o repo já tem (`docs/**`, linhas `` | `caminho` | função | ``) | escritos por gente; o `check` acusa quando envelhecem |

```text
$ codemap.py find discount limit
packages/db/src/schema/discount-limits.ts:5        table  discount_limits     · limites de desconto por papel/usuário
apps/api/src/modules/commercial/routes.ts:62       route  POST /v1/discount-limits
apps/api/src/modules/commercial/service.ts:446     fn     resolveUserDiscountLimit
apps/api/src/modules/quotes/service.ts:512         fn     assertDiscountLimit

$ codemap.py check
MISSING  apps/web/src/api/billing.ts - add a row to docs/app-web/componentes.md
ORPHAN   docs/app-web/rotas.md: `routes/.../QuoteViewDrawer.tsx` (file not found)
codemap check (whole repo): 5 map docs, 760 rows, 4 orphan, 411 missing
```

- **Rápido:** cerca de 2 s para indexar 2 mil arquivos na primeira vez e menos de 0,1 s depois. O cache fica em `.git/` (um por worktree, nunca commitado).
- **Sem dependências:** Python stdlib. Entende TS/JS, Python, Go e Rust, rotas Fastify/Express/FastAPI, tabelas Drizzle e rotas do TanStack Router.
- **Quem usa:**
  - o `flow:explorer` (haiku) consulta o codemap antes de qualquer grep;
  - o `/flow:issue` cita `path:linha` direto dele;
  - o `/flow:implement` roda `check --changed` no self-review e corrige o mapa no mesmo PR;
  - o `/flow:merge` lista o que faltou.
- **Sem mapa no repo:** a camada de símbolos funciona igual.

<br>

<a id="brain"></a>

## 🧠 Cérebro do repo

Issue e PR são memória **episódica**: o que aconteceu numa mudança. O cérebro é memória **destilada**: o que continua verdade depois dela. A issue registra, a nota ensina.

```
docs/brain/
├── INDEX.md          ← uma linha por nota; o único arquivo lido sempre
├── domain/           regras de negócio e glossário
├── decisions/        por que X e não Y
├── lessons/          erro que já custou caro, e a regra que evita
└── qa-playbook.md    setup de QA + armadilhas de teste
```

Uma nota é uma ideia, com origem rastreável e **âncoras** no código que ela descreve:

```markdown
---
type: decision
source: "#231, PR #232"
anchors: [src/modules/quotes/calc.ts]
updated: 2026-11-10
---
O desconto do orçamento é aplicado só em `buildQuoteTotals`; o service só persiste.

**Por quê:** aplicar em dois lugares dobrou o desconto em produção (#231).
**Como aplicar:** todo cálculo novo de total passa por calc.ts. Ver [[quote-totals]].
```

**Por que esse desenho:**
- **Leitura barata.** O agente lê o `INDEX.md` e abre só as 2 ou 3 notas da tarefa, então o contexto continua enxuto.
- **Âncoras resolvem o envelhecimento.** O `brain.py check` acusa toda nota cujo código âncora mudou depois do `updated` (`STALE?`), sumiu (`ANCHOR`) ou tem link quebrado (`LINK`). Nota velha é pior que nota nenhuma, porque o agente confia nela.
- **Revisado como código.** A nota entra no diff do PR e nunca vai direto para uma branch compartilhada.
- **Obsidian de graça.** Abra `docs/` como vault e ganhe grafo e `[[links]]`. Os agentes leem os mesmos arquivos: uma fonte, duas interfaces.
- **Sem infra.** Nada de banco vetorial nem MCP: é Markdown no git, que qualquer dev e qualquer agente leem.

**Como o cérebro é alimentado sem depender de disciplina:**

| Momento | Quem escreve | O quê |
|---|---|---|
| `/flow:issue` · `/flow:feature` | lê | cita as notas usadas no cabeçalho (`Brain: [[slug]]`), e o implementer lê as mesmas |
| `/flow:implement` | implementer, no diff | decisão ou regra durável vira nota; `check --changed` obriga a revisar as notas ancoradas no que mudou |
| `/flow:verify` | `flow:qa` | armadilhas de teste no `qa-playbook.md` |
| `/flow:merge` | roda sozinho | `/flow:learn --from <issue> --auto` quando a issue teve FAIL, decisão em aberto, bug ou revert (critério rígido, máx. 2 notas, zero é o normal) e `--playbook --auto` quando há armadilha pendente |
| `/flow:learn "<fato>"` | você | regra ou correção dita na conversa vira nota, conferida contra o código |
| `/flow:learn --from 231` | você aprova | de 0 a 3 notas destiladas de issue, PR e QA reports |
| `/flow:learn --check` | você | revisa as notas `STALE?` |

Para começar: `brain.py init` cria a estrutura e imprime a linha para colocar no `CLAUDE.md`.

<br>

<a id="modelos"></a>

## ⚙️ Modelos e custo

Cada peça roda no modelo que o trabalho dela pede: edição e julgamento ficam no modelo forte, e leitura fácil de conferir vai para o barato. É a mesma lógica de [*Which Claude model should you build with?*](https://claude.dev/blog/which-claude-model-should-you-build-with/).

| Peça | Modelo | Por quê |
|---|---|---|
| Sua sessão (`/flow:issue`, `/flow:feature`) | **Opus 5.5 · medium** *(recomendado)* | investigação e decisões |
| `/flow:run` (orquestrador) | **Opus**, fixo no frontmatter | decide o que roda, quando parar o loop e o que volta para você; vale também quando chega por `--agent` de um comando em Sonnet |
| `flow:spec` | **Opus** | spec escrita sem ninguém para perguntar: lacuna vira `NEEDS USER`, não chute |
| `/flow:implement` e `flow:implementer` | **Sonnet** | a issue é uma spec fechada, e trabalho guiado por spec é a faixa do Sonnet; mesmo modelo no modo interativo e no `--agent` |
| `flow:qa` | **Opus** | julgamento cético; rebaixar o QA é como um FAIL vira PASS |
| `/flow:init` · `/flow:learn` | **Sonnet** | trabalho mecânico: detectar comandos, gravar uma nota. Medido nas evals: mesma nota do Opus pela metade do custo ou menos (init US$ 0,18 → 0,09; learn US$ 0,31 → 0,11). O `/flow:issue` fica no modelo da sessão: com Sonnet a spec caiu de 1,00 para 0,17 |
| `flow:explorer` | **Haiku** | varreduras de "onde está / quem consome", só leitura |
| `flow:log-reader` | **Haiku** | log vermelho de 2 mil linhas vira 5 linhas para o modelo caro |
| `/flow:merge` · `/flow:release` | **Sonnet** | passos mecânicos com gates |

> [!IMPORTANT]
> **O pipeline nunca escala sozinho.** Não troca de modelo, não sobe o esforço entre rounds e não usa Fable. Três FAILs seguidos voltam para você, porque uma issue que não converge tem problema na spec, e um modelo maior implementaria a spec errada com a mesma fidelidade.

<details>
<summary><b>Settings recomendados</b> (o plugin não mexe no seu <code>settings.json</code>)</summary>

<br>

```json
{
  "model": "opus",
  "effortLevel": "medium",
  "env": { "CLAUDE_CODE_SUBAGENT_MODEL": "sonnet" }
}
```

Opcional: para o `Explore` embutido rodar em Haiku em vez do modelo da sessão, crie `~/.claude/agents/Explore.md` com `name: Explore` e `model: haiku`. Agente de plugin não consegue substituir o Explore, então isso fica no seu usuário.

Fable fica para uso manual (`/model fable`, numa sessão nova, partindo de um plano curto), em migração grande ou decisão de arquitetura.

</details>

<br>

<a id="opcoes"></a>

## 🎚️ Opções

Configuradas na instalação ou depois, com `/plugin configure flow@claude-workflow` (ou `claude plugin install flow@claude-workflow --config chave=valor`). Os hooks recebem os valores do Claude Code; os scripts (`flowctl`, `pipeline.sh`) leem a cópia que o hook `options-sync` grava em `~/.config/flow/options.json`. Variável de ambiente `FLOW_<CHAVE>` tem prioridade sobre tudo (útil em CI). `scripts/flowopts.py show` mostra o valor efetivo de cada uma e de onde veio.

| Chave | Padrão | O que faz |
|---|---|---|
| `block_ai_coauthor` | `false` | nega commit com trailer `Co-Authored-By` de IA |
| `biome_on_edit` | `false` | roda o biome local no arquivo editado e devolve os erros das linhas mudadas |
| `announce_model` | `false` | mostra o modelo antes de cada agente, skill ou comando |
| `max_agents` | `6` | agentes trabalhando ao mesmo tempo no modo vivo |
| `heavy_slots` | `0` (auto) | comandos pesados em paralelo (suíte completa, build) |
| `port_base` | `3900` | portas por issue: base + 10·slot + 1 (API) e + 2 (web) |
| `spec_base` | `7001` | primeiro número de spec local (`--local`) |
| `qaenv_timeout` | `1200` | segundos para a receita `.flow/qa-env.sh` subir o app |
| `merge_auth_ttl_hours` | `8` | validade da autorização do `/flow:run --merge` (cada uma vale uma vez por item) |
| `pipeline_jobs` | `3` | itens em paralelo no `pipeline.sh` |
| `pipeline_budget_usd` | `25` | teto de gasto do `pipeline.sh` (`0` desliga) |

<br>

<a id="guardrails"></a>

## 🛡️ Guardrails

São regras determinísticas, aplicadas em hooks e não no prompt. Instalou o plugin, estão ativos. Os marcados *(opcional)* são preferências: vêm desligados e você liga nas [opções](#opcoes).

| | Hook | Bloqueia |
|:-:|---|---|
| 🚫 | `guard-bash` | *(opcional)* trailer de coautoria de IA no commit, inclusive no arquivo do `git commit -F` · **dentro de subagente**: merge de PR (`gh pr merge`, `gh api .../merge`, `mergePullRequest`), push na default (inclusive `git push` sem refspec estando na default) e fechar issue · QA report postado por quem não é o `flow:qa` · qualquer escrita vinda do `flow:explorer` e do `flow:log-reader`, que são só leitura · force-push na default em qualquer contexto (`-f`, `--force*`, `-uf`, refspec `+main`). Normaliza antes de decidir: `/usr/bin/gh`, `env gh`, `command gh` e `bash -c '...'` não passam |
| 🔑 | `merge-auth` | grava a autorização do `/flow:run --merge` só quando você digita a flag, presa às issues que você nomeou (ou só às que entraram nesse run), de uso único por item e válida por 8 horas; sem ela o `flowctl merge` recusa. Um `/flow:run` sem `--merge` apaga a anterior |
| 🧹 | `biome-on-edit` *(opcional)* | erro de lint **nas linhas que você mudou** no arquivo que acabou de ser editado, devolvido no mesmo turno (só em repo com `biome.json`; dívida antiga em linha intocada não volta a cada Edit) |
| 🧾 | `verdict-guard` | `flow:spec`, `flow:spec-reviewer`, `flow:implementer` ou `flow:qa` terminando sem a linha de veredito |
| 🧠 | `after-compact` | não bloqueia: depois de uma compactação, devolve ao contexto as regras do pipeline e o quadro do `flowctl ls` (só quando há item ativo) |
| ⚙️ | `options-sync` | não bloqueia: no início da sessão, copia as [opções](#opcoes) para `~/.config/flow/options.json`, onde os scripts as leem |
| 🤖 | `model-announce` *(opcional)* | não bloqueia: antes de cada agente, skill ou `/comando`, mostra o modelo que vai rodar e de onde veio a escolha |

```text
🤖 agente flow:qa → opus  (definição do agente)
🤖 agente Explore → haiku  (definição do agente)
🤖 skill flow:verify → Opus 5.5 · effort medium  (modelo da sessão)
🤖 comando /flow:merge → sonnet  (frontmatter da skill)
```

Os hooks têm testes: `python3 -m unittest discover -s plugins/flow/tests` (o do biome roda com `BIOME_BIN=<binário nativo>`).

O hook de modelo segue a mesma precedência do Claude Code (`CLAUDE_CODE_SUBAGENT_MODEL` forçado, `model` da chamada, definição do agente, `CLAUDE_CODE_SUBAGENT_MODEL`, sessão) e funciona para agentes e skills de qualquer plugin, não só do flow.

> [!IMPORTANT]
> **Hook não é fronteira de segurança.** Ele lê o comando antes de rodar e pega o caminho comum, não um agente decidido a contornar. A garantia real de que nada chega na default sem você é a **branch protection** do GitHub: exija PR e aprovação na branch default (Settings → Branches). O `/flow:init` confere e avisa quando falta.

**O que a automação nunca faz:**
- Merge, push na default, fechar issue. A cadeia para em `VERIFY:PASS`, a não ser que você tenha digitado `/flow:run --merge`.
- Rodar a suíte inteira por reflexo. Os checks são escopados ao diff, e o relatório diz o que rodou **e o que não rodou**: "todos os testes passaram" depois de um subconjunto é falso verde.
- Avaliar lendo o código. O QA só abre o diff depois de observar o comportamento, e só para apontar `path:linha` de um defeito que já constatou.
- Mexer no seu checkout. Tudo acontece em `../<repo>-wt/<N>` (o `/flow:merge` só atualiza a branch base, sem tirar você da branch em que está).

<br>

## 📦 O que o seu repo precisa ter

O `/flow:init` confere cada item abaixo, completa o que dá para completar sozinho e lista o resto.

| | Para quê |
|---|---|
| **`CLAUDE.md` com os comandos** de lint, typecheck e teste | os estágios rodam exatamente esses |
| **File Map** em `docs/` *(opcional)* | não precisa: o Claude lê o repo e o codemap extrai os símbolos sozinho. Se o repo já tem linhas `` | `caminho` | função | ``, o codemap junta com os símbolos e o self-review só corrige linhas que apontam para arquivo removido |
| **Regra de base do PR** *(se não for a default)* | ex.: "PRs vão para `development`" |
| `docs/brain/` *(opcional, recomendado)* | o [cérebro](#brain): `brain.py init` cria; o `qa-playbook.md` nasce no primeiro `/flow:learn --playbook` |
| Skill de checks própria em `.claude/skills/` *(opcional)* | vale mais que os comandos genéricos |

<br>

## 📚 Referência

<details>
<summary><b>Linhas de pipeline</b></summary>

<br>

Toda etapa termina com uma linha sozinha, que o orquestrador ou o script lê. Prosa não vale como veredito.

| Linha | Significado | Próximo passo |
|---|---|---|
| `ISSUE:<n>` | issue aberta | implementar |
| `PR: <url>` | PR aberto | QA |
| `VERIFY:PASS` | QA verde | `/flow:merge <pr>` |
| `VERIFY:FAIL` | QA vermelho | round de correção no mesmo PR |
| `VERIFY:BLOCKED <motivo>` | QA não conseguiu avaliar, ou 3 rounds sem convergir | você decide |
| `PIPELINE:SKIPPED open-decisions` | issue tem decisão sem `Recommended resolution` | responder e rodar `/flow:run N` |
| `PIPELINE:SKIPPED spec-mismatch` | issue não bate com o código | defeito da issue, não da implementação |
| `PIPELINE:FAILED <motivo>` | check vermelho ou base inexistente | você decide |

</details>

<details id="backlog-headless">
<summary><b>Backlog headless</b>: N itens em paralelo, sem sessão aberta</summary>

<br>

```bash
# dentro do repo alvo
PIPE=$(find ~/.claude/skills/flow/ ~/src/claude-workflow -path '*flow/scripts/pipeline.sh' 2>/dev/null | head -1)

$PIPE backlog.md
$PIPE "fix: botão X não salva" "feat: exportar CSV"

PIPELINE_JOBS=3    # issues em implementação/QA ao mesmo tempo (default 3)
PIPELINE_YOLO=1    # --dangerously-skip-permissions em vez da allowlist
```

`backlog.md`, uma linha por item:

```
- [ ] fix: <descrição>     -> spec com a skill issue
- [ ] feat: <descrição>    -> spec com a skill feature
```

O script abre **uma** sessão `claude -p "/flow:run --headless --backlog ..."`. Sem ninguém olhando, o orquestrador roda os estágios em ondas, em primeiro plano, então a sessão só termina quando tudo terminou. Cada linha recebe `[x]` (QA PASS, com o link do PR), `[?]` (precisa de decisão sua, com as perguntas no relatório) ou `[!]` (falhou). Quadro ao vivo de outro terminal: `flowctl.py ls`. Logs em `.git/flow/logs/`.

</details>

<details>
<summary><b>Worktrees</b> (<code>wt.sh</code>)</summary>

<br>

```bash
wt.sh add N [base]   # ../<repo>-wt/N a partir de origin/<base>, copia .env*, instala deps pelo lockfile
wt.sh path N         # caminho, se existir
wt.sh python N       # .venv nos services/* com pyproject (só se o diff toca Python)
wt.sh rm N|branch    # remove (o /flow:merge chama depois do merge)
wt.sh ls
```

Detecta pnpm, npm, yarn ou bun pelo lockfile.

</details>

<details>
<summary><b>Estrutura do plugin</b></summary>

<br>

```
.claude-plugin/marketplace.json        marketplace "claude-workflow"
LICENSE · CHANGELOG.md                 MIT · histórico de versões
.github/workflows/ci.yml               testes, skill-lint e validate --strict a cada push e PR
plugins/flow/
├── .claude-plugin/plugin.json · icon.png   manifesto (opções, engines, hosts de rede) e ícone
├── README.md · LICENSE                resumo em inglês: comandos e tudo que o plugin executa
├── skills/
│   ├── run · status · approve                                     → os três do dia a dia
│   ├── init · issue · feature · implement · verify · merge · release · learn   → /flow:*
│   │   (run, verify e implement têm references/ lidas sob demanda: núcleo abaixo de 5k tokens;
│   │    run/references/classic.md é o runtime clássico, verify/references/adversarial.md a passada de risco)
│   ├── issue-spec · feature-spec · agent-pipeline · qa-criteria · brain
│   │   scoped-checks · pr-delivery · repo-conventions              → apoio (fora do menu)
│   └── papercut                                                    → relato de atrito, qualquer agente
├── agents/   spec · spec-reviewer · implementer · qa · explorer · log-reader · check-runner
├── hooks/    hooks.json · guard-bash · merge-auth · verdict-guard · after-compact · options-sync
│             biome-on-edit · model-announce                           (opcionais)
├── scripts/  flowctl.py (CLI) + flowlib/ (core, state, runtime, slices, specs, qa, qaenv, merge, telemetry)
│             flowopts.py · codemap.py · brain.py · live.py · wt.sh · pipeline.sh
│             skill-lint.py · ablation.py                            (ferramentas de manutenção)
├── workflows/ flow-specs.js · flow-item.js                         → runtime padrão do /flow:run
├── evals/    init-check · issue-local · learn-rule                    → claude plugin eval
└── tests/    test_hooks.py (hooks + flowctl) · test_workflows.py (workflows com agentes simulados)
tools/   sync-codex.py · sync-agy.py   espelham as skills no Codex e no Antigravity (fora do plugin, não são instalados)
```

</details>

<details>
<summary><b>Codex e Antigravity</b></summary>

<br>

O mesmo workflow pode ser espelhado em outros CLIs. O plugin continua sendo a fonte da verdade: os scripts geram cópias traduzidas (`flow-*`) e removem as que ficaram obsoletas.

```bash
python3 tools/sync-codex.py [repo ...]   # ~/.agents/skills, ~/.codex/agents, ~/.codex/hooks.json
python3 tools/sync-agy.py                # ~/.gemini/config/skills
```

</details>

<details>
<summary><b>Migrando da v1</b> (comandos soltos em <code>~/.claude</code>)</summary>

<br>

| v1 | v2 |
|---|---|
| `/create-issue` | `/flow:issue` |
| `/create-feature` | `/flow:feature` |
| `/fix-issue` | `/flow:implement` |
| `/verify-issue` | `/flow:verify` |
| `/close-issue-dev` | `/flow:merge` |
| `/close-issue` | `/flow:release` |
| `issue-implementer` · `issue-qa` | `flow:implementer` · `flow:qa` |
| `~/.claude/scripts/issue-pipeline.sh` | `plugins/flow/scripts/pipeline.sh` |

Issues e QA reports da v1 continuam válidos: o formato só ganhou a linha `verify:`. Depois de instalar o plugin, remova os arquivos antigos de `~/.claude/{commands,agents,skills,hooks,scripts}` e tire do `settings.json` os hooks que apontavam para eles. Sem isso, os comandos aparecem duplicados e os hooks rodam duas vezes.

O experimento `wf` (`/spec`, `/build`, `/audit`) foi descontinuado. A ideia dele que vingou, os critérios executáveis, entrou no flow. O código continua no histórico (`f7736e1`).

</details>

<br>

## ❓ FAQ

<details>
<summary><b>Por que não deixar um agente só fazer tudo?</b></summary>

<br>

Porque quem escreveu o código é a pior pessoa para julgá-lo. Na prática, o agente encontra o bug e em seguida se convence de que é "menor", "fora do escopo" ou "um follow-up". O `flow:qa` nunca viu a implementação, começa no FAIL e tem uma lista explícita de raciocínios proibidos ("a intenção está clara", "funciona na maior parte").

</details>

<details>
<summary><b>E se a issue estiver errada?</b></summary>

<br>

O implementer confere cada `path:linha` citado antes de começar. Se o código não bate, ele para com `PIPELINE:SKIPPED spec-mismatch` em vez de "consertar" código que estava certo. Decisões sem resposta registrada param com `open-decisions` e voltam para você.

</details>

<details>
<summary><b>E UI? O QA testa tela?</b></summary>

<br>

Testa, quando tem browser. Com o Claude in Chrome, o browser embutido do app desktop, um MCP de Playwright ou o Playwright do próprio repo, o QA segue os passos do critério no app que ele mesmo subiu, com os usuários de teste dele, e a evidência é o screenshot do estado final mais o texto lido na tela. Sem browser: no modo interativo ele devolve um roteiro de clique a clique para você executar, e a sua resposta vira a evidência; no `--agent`, critério só de UI sai como `UNVERIFIED`, com o motivo, e o `/flow:merge` mostra todos antes de você confirmar.

</details>

<details>
<summary><b>Quanto custa um ciclo?</b></summary>

<br>

O grosso fica no Sonnet (implementação) e no Opus (QA). Leitura de log e varredura de código vão para o Haiku, e os checks rodam só no que o diff alcança. O que mais economiza, porém, é uma issue bem escrita: cada ambiguidade que a spec deixa custa um round de QA, e um round custa mais que a investigação que teria evitado ele.

</details>

<details>
<summary><b>Em quais stacks funciona?</b></summary>

<br>

Testado de verdade em monorepos **TypeScript** (pnpm ou npm, Turborepo, Next.js, Fastify, Expo) com **Biome**, **Vitest**/**Jest** e **Playwright**, e em serviços **Python** em `services/*` com `pyproject` e **pytest**. O `wt.sh` instala dependências com pnpm, npm, yarn ou bun e cria `.venv` para esses serviços; o `scoped-checks` traz receitas para vitest, jest, biome, eslint, tsc e pytest.

Outros stacks (Go, Rust, Ruby, Java) funcionam no que depende do `CLAUDE.md`: os estágios rodam os comandos que ele lista. O que não existe para eles é a instalação automática no worktree e os checks escopados ao diff. Nesse caso, uma skill de checks em `.claude/skills/` do repo tem prioridade.

</details>

<a id="diretorio"></a>
<details>
<summary><b>Por que não está no diretório de plugins do claude.ai?</b></summary>

<br>

O diretório só aceita hooks, scripts, workflows e `allowed-tools` além de leitura (Read, Grep, Glob, LS) de organizações verificadas. O flow depende exatamente disso: o `flowctl` guarda o estado do pipeline, o `wt.sh` cria os worktrees, os hooks bloqueiam merge e push na default feitos por agente, e as skills precisam rodar `git` e `gh`. Uma versão que coubesse nas regras seria outro produto, sem o orquestrador, sem worktrees automáticos e sem guardrails.

Por isso o flow fica completo aqui, instalado direto do GitHub. Tudo o que ele executa, grava e acessa na rede está descrito no [README do plugin](plugins/flow/README.md#what-the-plugin-runs), e o código é aberto para você ler antes de instalar.

</details>

<details>
<summary><b>Por que não usa /batch, /code-review e /verify nativos?</b></summary>

<br>

Usa onde eles cabem e documenta onde não cabem. Os worktrees respeitam o `.worktreeinclude` do Claude Code (o mesmo arquivo que o recurso nativo lê). O `/batch` fatia trabalho mecânico e repetitivo; o corte do `/flow:run` é por contrato e área do código, com QA por parte e um integrador, coisa que o `/batch` não faz. O `/code-review` revisa o diff lendo o código; o QA do flow existe justamente para avaliar sem ler o código, rodando os critérios da issue. Os dois se complementam: rode o `/code-review` no PR antes do `/flow:merge` se quiser uma segunda leitura do diff.

</details>

<details>
<summary><b>Como saber se o plugin ajuda mesmo?</b></summary>

<br>

Há três casos em [`plugins/flow/evals/`](plugins/flow/evals/README.md) (`/flow:init --check`, `/flow:issue --local`, `/flow:learn`) que o `claude plugin eval` roda com e sem o plugin e mostra a diferença de nota.

Primeira medição (v2.20.0, 1 run por braço, Opus 5.5, US$ 1,17 no total):

| Caso | Com o flow | Sem plugin |
|---|---|---|
| `/flow:init --check` | **1,00** | 0,33 |
| `/flow:issue --local` | **1,00** | 0,00 |
| `/flow:learn` | **1,00** | 0,00 |

Sem o plugin, a sessão corrigiu o bug direto em vez de especificá-lo e deixou a regra de negócio só na resposta. Detalhes e limites da medição no [README das evals](plugins/flow/evals/README.md#resultado-2026-12-01-v2200). Os testes de unidade (`plugins/flow/tests`) cobrem hooks, `flowctl` e o laço de implement/QA do `--workflow` com agentes simulados, e rodam no CI a cada push.

</details>

<details>
<summary><b>Vai ganhar mais modos?</b></summary>

<br>

Não por enquanto. As features estão congeladas: o foco é medir e endurecer o que existe. O runtime principal é o Workflow, determinístico; o clássico continua para quem precisa do `--live` (experimental) ou do `--headless`. O escritório 3D é só visualização e pode ser desligado sem mudar nada no pipeline.

</details>

<br>

<div align="center">
<sub>Feito para quem prefere revisar evidência a revisar promessa.</sub><br>
<sub>Licença <a href="LICENSE">MIT</a> · <a href="CHANGELOG.md">Changelog</a> · Silvio Campos</sub>
</div>
