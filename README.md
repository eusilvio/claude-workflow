# flow

Plugin do Claude Code para o ciclo **issue → implementação → QA → merge**, com o GitHub como memória do projeto.

Cada estágio roda numa cabeça separada: quem escreve a spec não implementa, quem implementa não avalia, e o merge é sempre humano. O resultado é um PR que chega com evidência de que funciona, não com a promessa de que deveria funcionar.

```
/flow:issue "botão de salvar orçamento não persiste o desconto" --agent
```

Esse comando investiga o código e abre a issue. Depois cria um worktree só para ela, implementa, abre o PR, roda um QA independente contra o app de verdade e corrige até passar (máximo de 3 rodadas). Ao final, entrega o número do PR para você mergear. Sua sessão fica livre o tempo todo.

---

## Instalação

**Pré-requisitos:** Claude Code ≥ 2.1.275, `gh` autenticado (`gh auth login`), `git`, `python3` e `jq` (este só para o backlog headless).

```bash
claude plugin marketplace add eusilvio/claude-workflow
claude plugin install flow@claude-workflow
```

O repositório é privado: o `marketplace add` usa as credenciais git da sua máquina. Se você não usa chave SSH no GitHub, rode `gh auth setup-git` antes, ou exporte `CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1`.

Para atualizar: `claude plugin update flow@claude-workflow`, depois `/reload-plugins` na sessão.

### Para quem mantém o plugin

Clone o repo e registre o diretório local como marketplace. Plugins com `source` relativo são lidos direto do diretório, então qualquer edição vale no próximo `/reload-plugins`, sem reinstalar:

```bash
git clone git@github.com:eusilvio/claude-workflow.git ~/Documentos/Projetos/claude-workflow
claude plugin marketplace add ~/Documentos/Projetos/claude-workflow
claude plugin install flow@claude-workflow
claude plugin validate ~/Documentos/Projetos/claude-workflow/plugins/flow   # antes de cada push
```

---

## O ciclo

```mermaid
flowchart LR
    A["/flow:issue<br/>/flow:feature"] -->|"issue #N"| B["/flow:implement N"]
    B -->|"PR"| C["/flow:verify N"]
    C -->|"FAIL"| B
    C -->|"PASS"| D["/flow:merge PR"]
    D -->|"quando for release"| E["/flow:release PR"]
```

| Comando | O que faz | Termina com |
|---|---|---|
| `/flow:issue <descrição>` | Investiga o código e abre uma issue de correção ou melhoria: mapa `path:linha`, contratos, decisões em aberto e critérios de sucesso executáveis | `ISSUE:<n>` |
| `/flow:feature <descrição>` | Igual, para algo que ainda não existe: onde vai morar, qual padrão espelhar, o que é MVP | `ISSUE:<n>` |
| `/flow:implement <n>` | Lê a issue, passa pelo gate de decisões em aberto, implementa, faz self-review, roda os checks escopados ao diff e abre o PR com `Closes #n` | `PR: <url>` |
| `/flow:verify <n>` | QA por comportamento: roda os comandos `verify:` da issue, exercita a API e os dados, e posta o `## QA report` na issue. Nunca avalia lendo o diff | `VERIFY:PASS` / `FAIL` / `BLOCKED` |
| `/flow:merge <pr>` | Gates de CI, QA e review do diff, depois squash merge, apaga branch e worktree, fecha as issues | relatório |
| `/flow:release <pr>` | Merge commit da branch de integração na default, preservando a de integração | relatório |

`/flow:merge` e `/flow:release` só rodam quando **você** digita o comando: o Claude não consegue chamá-los sozinho (`disable-model-invocation`).

### Modo autônomo: `--agent`

```
/flow:issue "descrição" --agent
/flow:feature "descrição" --agent
/flow:implement N --agent
```

Com `--agent`, o comando vira orquestrador:

1. Abre a issue (em `issue`/`feature`).
2. Cria um worktree só dela em `../<repo>-wt/N`, com os `.env*` copiados e as dependências instaladas pelo lockfile (pnpm, npm, yarn ou bun). O seu checkout não muda de branch.
3. Sobe o `flow:implementer` em background, que termina em `PR: <url>`.
4. Sobe o `flow:qa` em background, no mesmo worktree, que termina com um veredito.
5. Em `FAIL`, devolve os achados ao **mesmo** implementer via `SendMessage` e pede o round seguinte ao **mesmo** QA. Os dois mantêm o contexto entre rounds.
6. Para em `PASS` e entrega `/flow:merge <pr>`. Nunca faz merge.

Como cada issue tem seu worktree e os estágios rodam em background, dá para disparar várias issues na mesma sessão.

### Backlog headless

Vários itens em paralelo, sem sessão interativa, cada um num `claude -p` próprio:

```bash
# na raiz do repo alvo; o script fica dentro do plugin instalado
PIPE=$(find ~/.claude/plugins ~/Documentos/Projetos/claude-workflow -path '*flow/scripts/pipeline.sh' 2>/dev/null | head -1)

$PIPE backlog.md
$PIPE "fix: botão X não salva" "feat: exportar CSV"

PIPELINE_JOBS=3    # paralelismo (default 3)
PIPELINE_YOLO=1    # --dangerously-skip-permissions em vez da allowlist
```

Formato do `backlog.md`, uma linha por item:

```
- [ ] fix: <descrição>     -> /flow:issue --agent
- [ ] feat: <descrição>    -> /flow:feature --agent
```

Ao terminar, o script marca cada linha: `[x]` para QA PASS (com o link do PR), `[?]` quando precisa de decisão humana e `[!]` quando falhou. Os logs ficam em `.pipeline-logs/`.

---

## Critérios executáveis

Cada critério de sucesso da issue traz a prova junto, numa linha `verify:`:

```markdown
## Success criteria
- [ ] C1 Desconto aplicado uma única vez no total do orçamento
  verify: `npx vitest run src/modules/quotes/__tests__/discount.test.ts -t "applies discount once"` -> 1 passed
- [ ] C2 POST sem itens é rejeitado
  verify: `curl -s -o /dev/null -w '%{http_code}' -X POST $API/v1/quotes -d '{}'` -> 400
- [ ] C3 Badge "com desconto" aparece na lista
  verify: MANUAL - /orcamentos, perfil comercial, abrir lista, badge laranja na linha do orçamento
```

O QA roda cada comando exatamente como está escrito e só depois testa os caminhos de falha em volta dele. Isso tira do QA a parte cara e subjetiva: deduzir como provar cada critério.

`MANUAL` é exceção, reservada para aparência de UI e fluxos que nenhum comando alcança. No modo `--agent` não há humano olhando, então esses critérios saem como `UNVERIFIED`, nunca como PASS.

---

## Modelos e custo

O plugin segue a lógica de [Which Claude model should you build with?](https://claude.dev/blog/which-claude-model-should-you-build-with/): edição e julgamento ficam no modelo forte, e trabalho fácil de conferir vai para o modelo barato.

| Peça | Modelo | Por quê |
|---|---|---|
| Sua sessão (`/flow:issue`, `/flow:feature`, `/flow:implement` interativo) | o da sessão; recomendado **Opus 5.5 · medium** | investigação e decisões |
| `flow:implementer` | **sonnet** | a issue já é uma spec fechada, e trabalho guiado por spec é a faixa do Sonnet |
| `flow:qa` | **opus** | julgamento cético; rebaixar o QA é como um FAIL vira PASS |
| `flow:explorer` | **haiku** | varreduras amplas de "onde está / quem consome" (só leitura) |
| `flow:log-reader` | **haiku** | resume log vermelho longo para não inflar o contexto caro |
| `/flow:merge`, `/flow:release` | **sonnet** | passos mecânicos com gates |

**O pipeline nunca escala sozinho.** Não troca de modelo, não sobe o esforço entre rounds e não usa Fable. Uma issue que falha 3 vezes volta para você, porque o problema geralmente está na spec, e um modelo maior implementaria a spec errada com a mesma fidelidade. Se for usar Fable, use à mão (`/model fable`), numa sessão nova, para migração grande ou arquitetura.

Configuração recomendada no seu `~/.claude/settings.json` (o plugin não mexe nele):

```json
{
  "model": "opus",
  "effortLevel": "medium",
  "env": { "CLAUDE_CODE_SUBAGENT_MODEL": "sonnet" }
}
```

Opcional: para o `Explore` embutido rodar em Haiku em vez do modelo da sessão, crie `~/.claude/agents/Explore.md` com `name: Explore` e `model: haiku`. Agente de plugin não consegue substituir o Explore, por isso essa configuração fica no seu usuário.

---

## Linhas de pipeline

Toda etapa termina com uma linha sozinha, que o orquestrador ou o script lê. Prosa não vale como veredito.

| Linha | Significado | Próximo passo |
|---|---|---|
| `ISSUE:<n>` | issue aberta | implementar |
| `PR: <url>` | PR aberto | QA |
| `VERIFY:PASS` | QA verde | `/flow:merge <pr>` (humano) |
| `VERIFY:FAIL` | QA vermelho | round de correção no mesmo PR |
| `VERIFY:BLOCKED <motivo>` | QA não conseguiu avaliar, ou 3 rounds sem convergir | humano decide |
| `PIPELINE:SKIPPED open-decisions` | issue tem decisão sem `Recommended resolution` | responder e rodar `/flow:implement N` |
| `PIPELINE:SKIPPED spec-mismatch` | issue não bate com o código | defeito da issue, não da implementação |
| `PIPELINE:FAILED <motivo>` | check vermelho ou base inexistente | humano decide |

---

## Guardrails (hooks)

São regras determinísticas, aplicadas fora do prompt. Vêm com o plugin e não precisam de configuração.

| Hook | Evento | Faz |
|---|---|---|
| `guard-bash.py` | `PreToolUse` · Bash | nega commit com `Co-Authored-By`; nega `gh pr merge` e push na default dentro de subagente; nega force-push na default em qualquer contexto |
| `biome-on-edit.py` | `PostToolUse` · Edit/Write | roda `biome check` no arquivo editado e devolve o erro no mesmo turno (só em repo com `biome.json`) |
| `verdict-guard.py` | `SubagentStop` | `flow:qa` e `flow:implementer` não terminam sem a linha de veredito |

O que a automação **nunca** faz:

- Merge, push na branch default ou fechar issue. A cadeia para em `VERIFY:PASS`.
- Commit com co-autoria de IA.
- Rodar a suíte inteira por reflexo. Os checks são escopados ao diff e o relatório diz o que rodou e o que não rodou. Escrever "todos os testes passaram" depois de rodar só um subconjunto é falso verde.
- Avaliar lendo o código. O QA só abre o diff depois de observar o comportamento, e só para localizar um defeito que já constatou.

---

## O que o repo alvo precisa ter

- **`CLAUDE.md`** com os comandos de lint, typecheck e teste. Se tiver um **File Map** (índice com uma linha por arquivo), os comandos consultam ele antes de qualquer grep.
- **Regra de base do PR** no `CLAUDE.md`, quando não for a branch default (ex.: "PRs vão para `development`").
- **`docs/memory/qa-playbook.md`** (o QA cria sozinho na primeira rodada): setup estável de QA, como subir o app, autenticar e semear dados. Guarda só o setup, nunca critério de issue.
- **Skill de checks própria** em `.claude/skills/` (opcional): quando existe, ela vale mais que os comandos genéricos do `scoped-checks`.

---

## Estrutura

```
.claude-plugin/marketplace.json     marketplace "claude-workflow"
plugins/flow/
├── .claude-plugin/plugin.json
├── skills/
│   ├── issue/ feature/ implement/ verify/ merge/ release/   ← comandos /flow:*
│   └── issue-spec/ feature-spec/ agent-pipeline/ qa-criteria/
│       scoped-checks/ pr-delivery/ repo-conventions/          ← apoio (não aparecem no menu)
├── agents/      implementer · qa · explorer · log-reader
├── hooks/       hooks.json + guard-bash · biome-on-edit · verdict-guard
└── scripts/     wt.sh · pipeline.sh · sync-codex.py · sync-agy.py
```

### Worktrees (`wt.sh`)

```bash
wt.sh add N [base]   # cria ../<repo>-wt/N a partir de origin/<base>, copia .env*, instala deps
wt.sh path N         # caminho, se existir
wt.sh python N       # .venv nos services/* com pyproject (só se o diff toca Python)
wt.sh rm N|branch    # remove (o /flow:merge chama depois do merge)
wt.sh ls
```

### Codex e Antigravity

O mesmo workflow pode ser espelhado em outros CLIs. O plugin continua sendo a fonte da verdade: os scripts geram cópias traduzidas e removem as que ficaram obsoletas.

```bash
python3 plugins/flow/scripts/sync-codex.py [repo ...]   # ~/.agents/skills/flow-*, ~/.codex/agents/flow-*.toml, hooks
python3 plugins/flow/scripts/sync-agy.py                # ~/.gemini/config/skills/flow-*
```

---

## Migrando da versão 1 (comandos em `~/.claude`)

| Antes | Agora |
|---|---|
| `/create-issue` | `/flow:issue` |
| `/create-feature` | `/flow:feature` |
| `/fix-issue` | `/flow:implement` |
| `/verify-issue` | `/flow:verify` |
| `/close-issue-dev` | `/flow:merge` |
| `/close-issue` | `/flow:release` |
| agentes `issue-implementer` / `issue-qa` | `flow:implementer` / `flow:qa` |
| `~/.claude/scripts/issue-pipeline.sh` | `plugins/flow/scripts/pipeline.sh` |

Issues e QA reports abertos na v1 continuam válidos: o formato não mudou, só ganhou a linha `verify:`. Depois de instalar o plugin, remova os arquivos antigos de `~/.claude/commands`, `agents`, `skills`, `hooks` e `scripts`, e tire do `settings.json` os hooks que apontavam para eles. Sem isso, os comandos aparecem duplicados e os hooks rodam duas vezes.

O experimento `wf` (`/spec`, `/build`, `/audit`) foi descontinuado. A única ideia dele que se mostrou útil, os critérios executáveis, entrou no `flow`. O código continua no histórico do git (`f7736e1`).
