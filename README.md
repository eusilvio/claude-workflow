# claude-workflow

Configuração global do Claude Code (`~/.claude`) para o ciclo **issue -> implementação -> QA -> PR**, com o GitHub como memória do projeto. Cada estágio roda numa cabeça separada: quem escreve a spec não implementa, quem implementa não avalia. O merge é sempre humano.

## Instalação

```bash
git clone git@github.com:eusilvio/claude-workflow.git ~/.claude
```

Se `~/.claude` já existe (histórico, sessões, credenciais), clone em outro lugar e copie só o que está versionado: `commands/`, `agents/`, `skills/`, `scripts/`, `hooks/`, `CLAUDE.md`. O `.gitignore` é uma whitelist; nada além disso entra no repo.

Depois, registre os hooks no `settings.json` (ver [Hooks](#hooks)) e, por projeto, o Playwright MCP para QA de UI web:

```bash
claude mcp add --scope local playwright -- npx -y @playwright/mcp@latest --headless --browser chromium
```

## O ciclo

```
/create-issue "descrição"        -> issue #N bem especificada (mapa path:linha, critérios de sucesso)
/fix-issue N                     -> implementa, roda checks escopados ao diff, abre PR "Closes #N"
/verify-issue N                  -> QA exercita o app contra os critérios, posta "QA report" na issue
/close-issue-dev <pr>            -> gate de CI + QA + review do diff, merge squash, fecha issues
```

Feature nova usa `/create-feature` no lugar de `/create-issue`. Release (branch de integração -> default) usa `/close-issue`.

### Modo autônomo: `--agent`

```
/create-issue "descrição" --agent
/create-feature "descrição" --agent
/fix-issue N --agent
```

Com `--agent` o comando vira orquestrador e roda a cadeia inteira até o QA passar:

1. Abre a issue.
2. Cria um worktree só dela (`scripts/wt.sh add N`), em `../<repo>-wt/N`, com `.env*` copiados e dependências instaladas. O seu checkout não muda de branch.
3. Sobe `issue-implementer` em background no worktree. Termina em `PR: <url>`.
4. Sobe `issue-qa` em background no mesmo worktree. Termina em `VERIFY:PASS`, `VERIFY:FAIL` ou `VERIFY:BLOCKED <motivo>`.
5. Em `FAIL`, manda os achados de volta ao **mesmo** implementer via `SendMessage`, depois pede round `r+1` ao **mesmo** QA. Máximo 3 rounds.
6. Em `PASS`, para e entrega o comando `/close-issue-dev <pr>`. Nunca faz merge.

Como os estágios rodam em background e em worktree próprio, dá para disparar várias issues ao mesmo tempo na mesma sessão. A sessão fica livre entre as notificações.

### Backlog headless

Vários itens sem sessão interativa, em paralelo, cada um numa `claude -p` própria:

```bash
# na raiz do repo alvo
~/.claude/scripts/issue-pipeline.sh backlog.md
~/.claude/scripts/issue-pipeline.sh "fix: botão X não salva" "feat: exportar CSV"

PIPELINE_JOBS=3    # paralelismo (default 3)
PIPELINE_YOLO=1    # --dangerously-skip-permissions em vez da allowlist
```

Formato do `backlog.md`, uma linha por item:

```
- [ ] fix: <descrição>     -> /create-issue --agent
- [ ] feat: <descrição>    -> /create-feature --agent
```

O script marca cada linha ao terminar: `[x]` QA PASS com link do PR, `[?]` precisa de decisão humana (open decision, spec-mismatch, QA bloqueado), `[!]` falhou. Logs em `.pipeline-logs/`. O merge fica de fora de propósito.

## Peças

### Comandos (`commands/`)

| Comando | Faz | Termina com |
|---|---|---|
| `create-issue` | investiga o código e abre issue de correção (skill `issue-spec`) | `ISSUE:<n>` |
| `create-feature` | investiga a vizinhança e abre issue de feature nova (skill `feature-spec`) | `ISSUE:<n>` |
| `fix-issue` | lê a issue, gate de open decisions, implementa, self-review, checks escopados, PR | `PR: <url>` |
| `verify-issue` | QA por comportamento, nunca por leitura do diff; posta `## QA report` | `VERIFY:...` |
| `close-issue-dev` | merge squash de PR de feature com gate de CI, QA e review | relatório |
| `close-issue` | merge commit de release (integração -> default) | relatório |

Todos têm `disable-model-invocation: true`: só o humano invoca. Subagentes seguem o arquivo do comando por indicação do agente.

### Agentes (`agents/`)

| Agente | Modelo | Contrato | Regras duras |
|---|---|---|---|
| `issue-implementer` | sonnet | `commands/fix-issue.md` | headless, trabalha no `WT`, nunca merge, um PR por issue, vivo entre rounds |
| `issue-qa` | opus | `commands/verify-issue.md` | headless, nunca edita código, evidência bruta em toda linha FAIL, rounds não lavam veredito |

O orquestrador nunca sobrescreve `model`. Baixar o modelo do QA para economizar token é como um FAIL vira PASS.

### Skills (`skills/`)

| Skill | Usada por | Conteúdo |
|---|---|---|
| `issue-spec` | create-issue | formato da issue de correção: Problem, Map, Scope, Open decisions, Implementer notes, Success criteria |
| `feature-spec` | create-feature | formato da issue de feature: Goal, Neighborhood, Integration points, MVP, Open decisions com `Recommended resolution` |
| `agent-pipeline` | todos com `--agent` | worktree por issue, background, SendMessage, tabela de vereditos, loop e limites |
| `scoped-checks` | fix-issue, verify-issue | lint nos arquivos alterados, `vitest related`, typecheck por pacote, quando escalar para a suíte |
| `qa-criteria` | verify-issue, close-issue-dev | barra de avaliação: default FAIL, evidência observada, gate de regressão para `bug` |
| `pr-delivery` | fix-issue | commit, branch, resolução da base (CLAUDE.md > pedido > default), corpo do PR |
| `repo-conventions` | todos | File Map, detecção de comandos de check, padrões a espelhar, estilo de commit |

Skills específicas de um repo ficam no `.claude/skills` daquele repo (ex.: `rodar-checks` no Semeia). Os comandos mandam consultá-las quando existem.

### Scripts (`scripts/`)

`wt.sh`: um worktree por issue.

```bash
~/.claude/scripts/wt.sh add N [base]   # cria ../<repo>-wt/N a partir de origin/<base>, copia .env*, pnpm install
~/.claude/scripts/wt.sh path N         # caminho, se existir
~/.claude/scripts/wt.sh python N       # cria .venv nos services/* com pyproject (só se o diff toca Python)
~/.claude/scripts/wt.sh rm N|branch    # remove (o /close-issue-dev chama isso após o merge)
~/.claude/scripts/wt.sh ls
```

`issue-pipeline.sh`: backlog headless, descrito acima.

### Hooks (`hooks/`)

Guardrails determinísticos, fora do prompt:

| Hook | Evento | Faz |
|---|---|---|
| `guard-bash.py` | `PreToolUse` em `Bash` | nega commit com `Co-Authored-By`; nega `gh pr merge` e push na branch default dentro de subagente; nega force-push na default em qualquer contexto |
| `biome-on-edit.py` | `PostToolUse` em `Edit\|Write\|MultiEdit` | roda `biome check` no arquivo tocado e devolve o erro no mesmo turno |
| `verdict-guard.py` | `SubagentStop` | `issue-qa` e `issue-implementer` não terminam sem a linha de veredito |

Registro no `settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      { "matcher": "Bash", "hooks": [{ "type": "command", "command": "python3 \"$HOME/.claude/hooks/guard-bash.py\"", "timeout": 5 }] }
    ],
    "PostToolUse": [
      { "matcher": "Edit|Write|MultiEdit", "hooks": [{ "type": "command", "command": "python3 \"$HOME/.claude/hooks/biome-on-edit.py\"", "timeout": 30 }] }
    ],
    "SubagentStop": [
      { "hooks": [{ "type": "command", "command": "python3 \"$HOME/.claude/hooks/verdict-guard.py\"", "timeout": 10 }] }
    ]
  }
}
```

## Linhas de pipeline

Toda etapa termina com uma linha sozinha, que o orquestrador (ou o script) lê. Prosa não vale como veredito.

| Linha | Significado | Próximo passo |
|---|---|---|
| `ISSUE:<n>` | issue aberta | implementar |
| `PR: <url>` | PR aberto | QA |
| `VERIFY:PASS` | QA verde | `/close-issue-dev <pr>` (humano) |
| `VERIFY:FAIL` | QA vermelho | round de correção no mesmo PR |
| `VERIFY:BLOCKED <motivo>` | QA não conseguiu avaliar | humano decide |
| `PIPELINE:SKIPPED open-decisions` | issue tem decisão sem `Recommended resolution` | responder e rodar `/fix-issue N` |
| `PIPELINE:SKIPPED spec-mismatch` | issue não bate com o código | defeito da issue, não da implementação |
| `PIPELINE:FAILED <motivo>` | check vermelho ou base inexistente | humano decide |

## O que a automação nunca faz

- Merge, push na branch default, fechar issue. A cadeia para em `VERIFY:PASS`; `/close-issue-dev` pede confirmação humana antes de tocar a default. Um hook bloqueia subagentes que tentem.
- Commit com co-autoria de IA.
- Suíte inteira por reflexo: checks são escopados ao diff e o relatório diz o que rodou e o que não rodou. "Todos os testes passaram" depois de um subconjunto é falso verde.
- Grade por leitura de código: o QA só lê o diff depois de observar o comportamento, para localizar um defeito já constatado.

## Convenções que os repos precisam ter

- `CLAUDE.md` com comandos de check e, se houver, o File Map (índice de arquivos) que os comandos consultam antes de qualquer grep.
- Regra de base do PR no `CLAUDE.md` quando não for a default branch.
- `docs/memory/qa-playbook.md` (opcional): setup estável de QA que os rounds acumulam. Só setup, nunca critério de issue nem evidência de round.
- Labels de módulo nas issues.
