#!/usr/bin/env bash
# pipeline.sh - consome um backlog e roda issue -> PR -> QA sem intervencao,
# varios itens em paralelo, cada um numa sessao headless propria.
#
# Cada item vira `claude -p "/flow:issue <desc> --agent"` (ou /flow:feature).
# O --agent ja faz tudo: abre a issue, cria o worktree da issue, implementa,
# roda o QA e fecha o loop de correcao. O checkout principal nao muda de branch,
# entao rodar N itens ao mesmo tempo e seguro.
#
# Uso:   pipeline.sh [arquivo-backlog]          (default: ./backlog.md)
#        pipeline.sh "fix: <descricao>" ...      (itens direto, sem arquivo)
#        rodar na raiz do repositorio git alvo.
#
# Env:   PIPELINE_JOBS=3      paralelismo (default 3)
#        PIPELINE_YOLO=1      usa --dangerously-skip-permissions em vez da allowlist
#        CLAUDE_BIN=claude    binario
#
# Formato do backlog (uma linha por item pendente):
#   - [ ] fix: <descricao do problema>    -> /flow:issue  --agent
#   - [ ] feat: <descricao da feature>    -> /flow:feature --agent
#
# Marcacoes que o script aplica na propria linha:
#   - [x] concluido: QA PASS (#N + link do PR)     -> /flow:merge <pr>
#   - [?] pulado: decisao aberta / spec-mismatch / QA bloqueado (ver log)
#   - [!] falhou: sem issue, sem PR ou check vermelho (ver log)
#
# O merge fica de fora de proposito: e a unica acao irreversivel e e sua.

set -uo pipefail

LOGDIR=".pipeline-logs"
WT_SH="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/wt.sh"
CODEMAP="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/codemap.py"
BRAIN="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/brain.py"
CLAUDE="${CLAUDE_BIN:-claude}"
JOBS="${PIPELINE_JOBS:-3}"

ALLOWED_TOOLS="Agent,SendMessage,Skill,Read,Edit,Write,Grep,Glob,Bash(gh:*),Bash(git:*),Bash(pnpm:*),Bash(npx:*),Bash(npm:*),Bash(make:*),Bash(docker:*),Bash(tsx:*),Bash(curl:*),Bash(cd:*),Bash(ls:*),Bash(cat:*),Bash(grep:*),Bash(yarn:*),Bash(bun:*),Bash($WT_SH:*),Bash($CODEMAP:*),Bash($BRAIN:*)"

die() { echo "erro: $*" >&2; exit 1; }

[ -d .git ] || die "rode na raiz de um repositorio git"
command -v "$CLAUDE" >/dev/null || die "claude CLI nao encontrado (defina CLAUDE_BIN se necessario)"

if [[ "${1:-}" =~ ^(fix|feat): ]]; then
  BACKLOG=$(mktemp "${TMPDIR:-/tmp}/pipeline-backlog.XXXXXX")
  trap 'rm -f "$BACKLOG"' EXIT
  for item in "$@"; do
    [[ "$item" =~ ^(fix|feat): ]] || die "item invalido '$item' (prefixe com fix: ou feat:)"
    echo "- [ ] $item" >> "$BACKLOG"
  done
  DIRECT_MODE=1
else
  BACKLOG="${1:-backlog.md}"
  DIRECT_MODE=0
fi

if [ "$DIRECT_MODE" = 0 ] && [ ! -f "$BACKLOG" ]; then
  cat > "$BACKLOG" <<'EOF'
# Backlog do pipeline - uma linha por item, o prefixo decide o comando:
#   - [ ] fix: <descricao>   -> /flow:issue --agent
#   - [ ] feat: <descricao>  -> /flow:feature --agent
EOF
  echo "criei $BACKLOG - preencha e rode de novo."
  exit 0
fi

# backlog e logs sao pessoais - fora do git so nesta maquina
EXCLUDES=("$LOGDIR/")
[ "$DIRECT_MODE" = 0 ] && EXCLUDES+=("$BACKLOG")
for entry in "${EXCLUDES[@]}"; do
  grep -qxF "$entry" .git/info/exclude 2>/dev/null || echo "$entry" >> .git/info/exclude
done

mapfile -t PENDING < <(grep -nE '^- \[ \] (fix|feat): ' "$BACKLOG")
[ ${#PENDING[@]} -gt 0 ] || { echo "nenhum item pendente em $BACKLOG."; exit 0; }

mkdir -p "$LOGDIR"
echo "${#PENDING[@]} item(ns), ate $JOBS em paralelo. Logs em $LOGDIR/ (tail -f $LOGDIR/<arquivo>)"

PERM_ARGS=(--permission-mode acceptEdits --allowedTools "$ALLOWED_TOOLS")
[ "${PIPELINE_YOLO:-0}" = 1 ] && PERM_ARGS=(--dangerously-skip-permissions)

# run_item <linha> <texto>  - roda um item; escreve resultado em $LOGDIR/<ts>-L<ln>.result
run_item() {
  local ln=$1 line=$2 kind desc cmd ts log out issue pr verdict status
  kind=$(sed -E 's/^- \[ \] (fix|feat):.*/\1/' <<<"$line")
  desc=$(sed -E 's/^- \[ \] (fix|feat): //' <<<"$line")
  cmd=$([ "$kind" = feat ] && echo flow:feature || echo flow:issue)
  ts=$(date +%Y%m%d-%H%M%S)
  log="$LOGDIR/$ts-L$ln.log"

  echo "  -> L$ln [$kind] $desc  (log: $log)"
  out=$("$CLAUDE" -p "/$cmd $desc --agent" "${PERM_ARGS[@]}" --output-format json 2>"$log.stderr" \
        | jq -r '.result // empty' 2>/dev/null | tee "$log")

  issue=$(grep -oE '^ISSUE:[0-9]+' <<<"$out" | tail -1 | cut -d: -f2)
  [ -n "$issue" ] || issue=$(grep -oE 'issues/[0-9]+' <<<"$out" | tail -1 | grep -oE '[0-9]+' || true)
  pr=$(grep -oE 'https://github.com/[^ )>]+/pull/[0-9]+' <<<"$out" | tail -1 || true)
  verdict=$(grep -oE 'VERIFY:(PASS|FAIL|BLOCKED[^ ]*)|PIPELINE:(SKIPPED|FAILED)[^ ]*' <<<"$out" | tail -1 || true)

  if [ -z "$issue" ]; then
    status='!'; note="(sem issue, ver $log)"
  elif [ "$verdict" = "VERIFY:PASS" ] && [ -n "$pr" ]; then
    status='x'; note="(#$issue, $pr)"
  elif [[ "$verdict" =~ ^(PIPELINE:SKIPPED|VERIFY:BLOCKED) ]]; then
    status='?'; note="(#$issue, $verdict${pr:+, $pr}, ver $log)"
  else
    status='!'; note="(#$issue, ${verdict:-sem veredito}${pr:+, $pr}, ver $log)"
  fi
  printf '%s\t%s\t%s\n' "$ln" "$status" "$note" > "$log.result"
}
# paralelismo: ate $JOBS itens ao mesmo tempo (bash >= 4.3 pelo wait -n)
running=0
for entry in "${PENDING[@]}"; do
  ln="${entry%%:*}"; line="${entry#*:}"
  run_item "$ln" "$line" &
  running=$((running + 1))
  if [ "$running" -ge "$JOBS" ]; then wait -n; running=$((running - 1)); fi
done
wait

# aplicar marcacoes no backlog (depois de tudo, para nao mexer em linhas em uso)
DONE=() SKIPPED=() FAILED=()
for r in "$LOGDIR"/*.result; do
  [ -f "$r" ] || continue
  IFS=$'\t' read -r ln st note < "$r"
  sed -i "${ln}s/^- \[ \]/- [${st}]/" "$BACKLOG"
  sed -i "${ln}s|\$| ${note}|" "$BACKLOG"
  case "$st" in x) DONE+=("$note");; '?') SKIPPED+=("$note");; *) FAILED+=("$note");; esac
  rm -f "$r"
done

echo
echo "================ resumo ================"
echo "prontos p/ merge: ${#DONE[@]}  pendentes de decisao: ${#SKIPPED[@]}  falhas: ${#FAILED[@]}"
[ ${#DONE[@]} -gt 0 ]    && printf '  QA PASS: %s\n' "${DONE[@]}"
[ ${#SKIPPED[@]} -gt 0 ] && printf '  pulado:  %s\n' "${SKIPPED[@]}"
[ ${#FAILED[@]} -gt 0 ]  && printf '  falhou:  %s\n' "${FAILED[@]}"
echo
echo "proximo passo: /flow:merge <n do PR> para cada QA PASS. Worktrees em ../$(basename "$PWD")-wt/ ($WT_SH ls)."
