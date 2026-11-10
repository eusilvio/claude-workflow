#!/usr/bin/env bash
# wf-checks.sh - roda o bloco ```wf-checks da issue e grava o resultado por commit.
#
# E a verificacao executavel do workflow wf (/spec -> /build -> /audit). Cada
# linha do bloco e um criterio de sucesso: `C<n>: <comando>`, exit 0 = passou.
# O resultado fica no git dir do worktree (nunca entra no commit):
#   <git-dir>/wf/checks-<sha>.log    ultima linha: RESULT: PASS|FAIL (<ok>/<total>)
# O hook wf-guard.py so deixa o wf-implementer terminar com `PR:` quando existe
# log PASS para o HEAD atual com a arvore limpa.
#
# Uso:  wf-checks.sh <issue> [worktree]      (worktree default: diretorio atual)
# Env:  WF_CHECK_TIMEOUT=300 (segundos por check), API_URL repassado aos checks.
set -uo pipefail

N=${1:?uso: wf-checks.sh <issue> [worktree]}
WT=${2:-$PWD}
cd "$WT" || { echo "wf-checks: worktree inexistente: $WT" >&2; exit 2; }

GITDIR=$(git rev-parse --absolute-git-dir 2>/dev/null) || { echo "wf-checks: $WT nao e repo git" >&2; exit 2; }
mkdir -p "$GITDIR/wf"

SHA=$(git rev-parse --short HEAD)
[ -n "$(git status --porcelain --untracked-files=no)" ] && SHA="$SHA-dirty"
LOG="$GITDIR/wf/checks-$SHA.log"

BODY=$(gh issue view "$N" --json body -q .body) || { echo "wf-checks: nao consegui ler a issue #$N" >&2; exit 2; }
BLOCK=$(printf '%s\n' "$BODY" | tr -d '\r' | awk '/^```wf-checks[[:space:]]*$/{f=1;next} f&&/^```/{exit} f')

: >"$LOG"
if [ -z "$(printf '%s' "$BLOCK" | grep -v '^[[:space:]]*\(#\|$\)')" ]; then
  echo "NO-CHECKS: issue #$N nao tem bloco wf-checks" | tee -a "$LOG"
  echo "RESULT: PASS (0/0)" | tee -a "$LOG"
  exit 0
fi

TIMEOUT=${WF_CHECK_TIMEOUT:-300}
ok=0; total=0
while IFS= read -r line; do
  case "$line" in ''|\#*) continue ;; esac
  id=${line%%:*}
  cmd=${line#*:}
  cmd=${cmd# }
  [ "$id" = "$line" ] && { id="C?"; cmd=$line; }
  total=$((total + 1))
  out=$(mktemp)
  timeout "$TIMEOUT" bash -c "$cmd" >"$out" 2>&1
  rc=$?
  if [ $rc -eq 0 ]; then
    ok=$((ok + 1))
    echo "$id PASS  \$ $cmd" | tee -a "$LOG"
  else
    echo "$id FAIL rc=$rc  \$ $cmd" | tee -a "$LOG"
    tail -15 "$out" | sed 's/^/    | /' | tee -a "$LOG"
  fi
  rm -f "$out"
done <<<"$BLOCK"

if [ $ok -eq $total ]; then
  echo "RESULT: PASS ($ok/$total)" | tee -a "$LOG"
  exit 0
fi
echo "RESULT: FAIL ($ok/$total)" | tee -a "$LOG"
exit 1
