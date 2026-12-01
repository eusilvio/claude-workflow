#!/usr/bin/env bash
# pipeline.sh - backlog headless: entrega o backlog ao orquestrador /flow:run
# numa sessao `claude -p`, sem ninguem olhando.
#
# Uma sessao so, um orquestrador so: ele escreve as specs (flow:spec), aplica
# o gate, agenda implementacao + QA em paralelo sem sobreposicao de arquivo,
# aloca porta/tmp por issue, enfileira o banco de teste compartilhado, roda o
# loop de correcao e marca cada linha do backlog. Em modo --headless ele roda
# os estagios em ondas em primeiro plano, entao a sessao -p so termina quando
# tudo terminou.
#
# Uso:   pipeline.sh [arquivo-backlog]          (default: ./backlog.md)
#        pipeline.sh "fix: <descricao>" ...      (itens direto, sem arquivo)
#        rodar dentro do repositorio git alvo (checkout principal ou worktree).
#
# Env:   PIPELINE_JOBS=3      itens em implementacao/QA ao mesmo tempo (default 3)
#        PIPELINE_BUDGET_USD=25  teto de gasto da sessao em USD (--max-budget-usd; 0 desliga)
#        PIPELINE_EXTRA_TOOLS="Bash(cargo:*),..."  regras extras para a allowlist
#        PIPELINE_YOLO=1      usa --dangerously-skip-permissions em vez da allowlist.
#                             So dentro de sandbox/container descartavel: sem allowlist,
#                             qualquer comando roda sem pergunta.
#        CLAUDE_BIN=claude    binario
#
# Permissoes: --permission-mode dontAsk com allowlist estreita. O que nao esta na
# lista e negado (nao ha ninguem para perguntar). Sem node/python3/curl genericos:
# curl so para localhost, npx so para os runners de check, docker so compose.
#
# Formato do backlog (uma linha por item pendente):
#   - [ ] fix: <descricao do problema>    -> spec com a skill issue
#   - [ ] feat: <descricao da feature>    -> spec com a skill feature
#
# Marcacoes que o orquestrador aplica na propria linha:
#   - [x] pronto: QA PASS (#N + link do PR)    -> /flow:merge <pr>
#   - [?] precisa de voce: decisao aberta / spec / QA bloqueado
#   - [!] falhou: check vermelho, sem veredito
#
# O merge fica de fora de proposito: e a unica acao irreversivel e e sua.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WT_SH="$HERE/wt.sh"
CODEMAP="$HERE/codemap.py"
BRAIN="$HERE/brain.py"
FLOWCTL="$HERE/flowctl.py"
CLAUDE="${CLAUDE_BIN:-claude}"
OPTS="$(dirname "$0")/flowopts.py"
JOBS="${PIPELINE_JOBS:-$(python3 "$OPTS" get pipeline_jobs)}"

die() { echo "erro: $*" >&2; exit 1; }

TOP=$(git rev-parse --show-toplevel 2>/dev/null) || die "rode dentro de um repositorio git"
cd "$TOP" || die "nao consegui entrar em $TOP"
GITDIR=$(git rev-parse --git-common-dir)
command -v "$CLAUDE" >/dev/null || die "claude CLI nao encontrado (defina CLAUDE_BIN se necessario)"
command -v jq >/dev/null || die "jq nao encontrado"
[[ "$JOBS" =~ ^[1-9][0-9]*$ ]] || die "PIPELINE_JOBS invalido: $JOBS"

LOGDIR="$("$FLOWCTL" dir)/logs"
mkdir -p "$LOGDIR"

if [[ "${1:-}" =~ ^(fix|feat): ]]; then
  BACKLOG="$("$FLOWCTL" dir)/backlog-$(date +%Y%m%d-%H%M%S).md"
  for item in "$@"; do
    [[ "$item" =~ ^(fix|feat):\ .+ ]] || die "item invalido '$item' (prefixe com 'fix: ' ou 'feat: ')"
    printf -- '- [ ] %s\n' "$item" >> "$BACKLOG"
  done
else
  BACKLOG="${1:-backlog.md}"
  if [ ! -f "$BACKLOG" ]; then
    cat > "$BACKLOG" <<'EOF'
# Backlog do pipeline - uma linha por item, o prefixo decide a spec:
#   - [ ] fix: <descricao>   -> skill issue
#   - [ ] feat: <descricao>  -> skill feature
EOF
    grep -qxF "/$BACKLOG" "$GITDIR/info/exclude" 2>/dev/null || echo "/$BACKLOG" >> "$GITDIR/info/exclude"
    echo "criei $BACKLOG (fora do git so nesta maquina) - preencha e rode de novo."
    exit 0
  fi
fi
BACKLOG=$(cd "$(dirname "$BACKLOG")" && pwd)/$(basename "$BACKLOG")

PENDING=$("$FLOWCTL" backlog "$BACKLOG" pending | wc -l)
[ "$PENDING" -gt 0 ] || { echo "nenhum item pendente em $BACKLOG."; exit 0; }

LOG="$LOGDIR/run-$(date +%Y%m%d-%H%M%S).log"
echo "$PENDING item(ns), ate $JOBS em paralelo. Log: $LOG"
echo "Quadro ao vivo, de outro terminal: $FLOWCTL ls"

ALLOWED_TOOLS="Agent,SendMessage,Skill,Read,Edit,Write,Grep,Glob,\
Bash(gh:*),Bash(git:*),Bash(pnpm:*),Bash(npm:*),Bash(yarn:*),Bash(bun:*),Bash(make:*),\
Bash(npx vitest:*),Bash(npx jest:*),Bash(npx tsc:*),Bash(npx biome:*),Bash(npx eslint:*),Bash(npx playwright:*),\
Bash(docker compose:*),Bash(tsx:*),Bash(jq:*),\
Bash(curl http://localhost:*),Bash(curl -s http://localhost:*),Bash(curl http://127.0.0.1:*),Bash(curl -s http://127.0.0.1:*),\
Bash(cd:*),Bash(ls:*),Bash(cat:*),Bash(head:*),Bash(tail:*),Bash(grep:*),Bash(rg:*),\
Bash(wc:*),Bash(sort:*),Bash(awk:*),Bash(find:*),Bash(mkdir:*),Bash(mktemp:*),Bash(echo:*),\
Bash(printf:*),Bash(test:*),Bash(kill:*),Bash(sleep:*),\
Bash($WT_SH:*),Bash($CODEMAP:*),Bash($BRAIN:*),Bash($FLOWCTL:*),\
Bash(FLOW_ISSUE=*)"
[ -n "${PIPELINE_EXTRA_TOOLS:-}" ] && ALLOWED_TOOLS="$ALLOWED_TOOLS,$PIPELINE_EXTRA_TOOLS"

PERM_ARGS=(--permission-mode dontAsk --allowedTools "$ALLOWED_TOOLS")
if [ "${PIPELINE_YOLO:-0}" = 1 ]; then
  echo "pipeline.sh: PIPELINE_YOLO=1 - permissoes desligadas. Rode so em sandbox descartavel." >&2
  PERM_ARGS=(--dangerously-skip-permissions)
fi
BUDGET="${PIPELINE_BUDGET_USD:-$(python3 "$OPTS" get pipeline_budget_usd)}"
LIMIT_ARGS=()
[ "$BUDGET" != 0 ] && LIMIT_ARGS=(--max-budget-usd "$BUDGET")

"$CLAUDE" -p "/flow:run --headless --jobs $JOBS --backlog $BACKLOG" "${PERM_ARGS[@]}" ${LIMIT_ARGS[@]+"${LIMIT_ARGS[@]}"} \
  --output-format json 2>"$LOG.stderr" | jq -r '.result // empty' > "$LOG"
rc=${PIPESTATUS[0]}

echo
echo "================ quadro ================"
"$FLOWCTL" ls
echo
echo "backlog: $BACKLOG"
grep -E '^- \[[x?!]\] ' "$BACKLOG" | tail -n "$PENDING" || true
LEFT=$("$FLOWCTL" backlog "$BACKLOG" pending | wc -l)
[ "$LEFT" -gt 0 ] && echo "atencao: $LEFT item(ns) ainda sem marca - ver $LOG"
[ "$rc" -ne 0 ] && echo "claude saiu com codigo $rc - ver $LOG.stderr"
echo
echo "proximo passo: /flow:merge <n do PR> para cada [x]. Relatorio do orquestrador em $LOG."
exit "$rc"
