#!/usr/bin/env bash
# wt.sh - um worktree por issue para o pipeline de issues.
#
# O checkout principal nunca muda de branch: implementer e QA trabalham num
# worktree irmao do repo, em <pai>/<repo>-wt/<issue>. Deterministico, sobrevive
# a rounds de QA, e o /flow:merge remove no fim.
#
# Uso (rodar de qualquer lugar dentro do repo ou de um worktree dele):
#   wt.sh add  <issue> [base]   cria o worktree a partir de origin/<base> (default: branch default do remote),
#                               copia os .env ignorados pelo git, instala deps node pelo lockfile
#                               (pnpm, npm, yarn ou bun). Imprime o caminho.
#   wt.sh path <issue>          imprime o caminho se existir (exit 1 se nao).
#   wt.sh python <issue>        cria .venv nos services/* com pyproject (so quando o diff toca Python).
#   wt.sh rm   <issue|branch> [--force]  remove o worktree (e faz prune); recusa se houver
#                               mudanca nao commitada em arquivo versionado, salvo --force.
#   wt.sh ls                    lista os worktrees do pipeline.
set -euo pipefail

die() { echo "wt.sh: $*" >&2; exit 1; }

# raiz do checkout principal, mesmo quando chamado de dentro de um worktree
MAIN_ROOT=$(git worktree list --porcelain 2>/dev/null | awk 'NR==1 && $1=="worktree"{print $2}')
[ -n "${MAIN_ROOT:-}" ] || die "nao estou dentro de um repositorio git"
NAME=$(basename "$MAIN_ROOT")
WT_BASE_DIR="$(dirname "$MAIN_ROOT")/${NAME}-wt"

cmd=${1:-}; shift || true

wt_dir() { echo "$WT_BASE_DIR/$1"; }

default_base() {
  local ref
  ref=$(git -C "$MAIN_ROOT" symbolic-ref -q --short refs/remotes/origin/HEAD 2>/dev/null || true)
  [ -n "$ref" ] && { echo "${ref#origin/}"; return; }
  git -C "$MAIN_ROOT" show-ref -q --verify refs/remotes/origin/main && { echo main; return; }
  echo master
}

copy_env_files() {
  # arquivos .env ignorados pelo git no checkout principal, fora de node_modules/.vercel
  # Com .worktreeinclude no repo (mesmo formato do .gitignore, o que o Claude Code usa):
  # copia os arquivos ignorados pelo git que casam com ele. Sem o arquivo: os .env*.
  local dst=$1 f list
  if [ -f "$MAIN_ROOT/.worktreeinclude" ]; then
    list=$(comm -12 \
      <(git -C "$MAIN_ROOT" ls-files --others --ignored --exclude-standard | sort) \
      <(git -C "$MAIN_ROOT" ls-files --others --ignored --exclude-from="$MAIN_ROOT/.worktreeinclude" | sort) \
      | grep -vE '(^|/)node_modules/' || true)
  else
    list=$(git -C "$MAIN_ROOT" ls-files --others --ignored --exclude-standard \
           | grep -E '(^|/)\.env(\.|$)' | grep -vE '(^|/)(node_modules|\.vercel|\.next)/' || true)
  fi
  while IFS= read -r f; do
    [ -n "$f" ] && [ -f "$MAIN_ROOT/$f" ] || continue
    mkdir -p "$dst/$(dirname "$f")"
    cp -p "$MAIN_ROOT/$f" "$dst/$f"
  done <<< "$list"
}

install_deps() {
  # instala deps node pelo lockfile do repo; sem lockfile ou sem o binario -> nada
  local dir=$1 pm args
  if   [ -f "$dir/pnpm-lock.yaml" ]; then pm=pnpm; args="install --frozen-lockfile --prefer-offline"
  elif [ -f "$dir/bun.lock" ] || [ -f "$dir/bun.lockb" ]; then pm=bun; args="install --frozen-lockfile"
  elif [ -f "$dir/yarn.lock" ]; then pm=yarn; args="install --frozen-lockfile"
  elif [ -f "$dir/package-lock.json" ]; then pm=npm; args="ci --prefer-offline --no-audit --no-fund"
  else return 0; fi
  command -v "$pm" >/dev/null || { echo "wt.sh: AVISO $pm nao encontrado - deps NAO instaladas em $dir" >&2; return 0; }
  local log="$dir/.wt-install.log"
  # shellcheck disable=SC2086
  if ! (cd "$dir" && $pm $args >"$log" 2>&1); then
    echo "wt.sh: AVISO $pm $args FALHOU em $dir - deps incompletas, checks vao quebrar por isso." >&2
    echo "wt.sh: ultimas linhas ($log):" >&2
    tail -n 15 "$log" >&2
  else
    rm -f "$log"
  fi
}

case "$cmd" in
  add)
    issue=${1:-}; [ -n "$issue" ] || die "uso: wt.sh add <issue> [base]"
    base=${2:-$(default_base)}
    dir=$(wt_dir "$issue")
    if [ -d "$dir" ]; then echo "$dir"; exit 0; fi
    mkdir -p "$WT_BASE_DIR"
    git -C "$MAIN_ROOT" fetch -q origin "$base"
    git -C "$MAIN_ROOT" worktree add -q --detach "$dir" "origin/$base"
    copy_env_files "$dir"
    install_deps "$dir"
    echo "$dir"
    ;;
  path)
    issue=${1:-}; [ -n "$issue" ] || die "uso: wt.sh path <issue>"
    dir=$(wt_dir "$issue"); [ -d "$dir" ] && echo "$dir" || exit 1
    ;;
  python)
    issue=${1:-}; [ -n "$issue" ] || die "uso: wt.sh python <issue>"
    dir=$(wt_dir "$issue"); [ -d "$dir" ] || die "worktree $dir nao existe"
    for py in "$dir"/services/*/pyproject.toml; do
      [ -f "$py" ] || continue
      svc=$(dirname "$py")
      [ -x "$svc/.venv/bin/python" ] && { echo "$svc/.venv ja existe"; continue; }
      python3 -m venv "$svc/.venv"
      "$svc/.venv/bin/pip" install -q -e "$svc[dev]" >/dev/null 2>&1 \
        || "$svc/.venv/bin/pip" install -q -e "$svc" >/dev/null \
        || echo "wt.sh: AVISO pip install falhou em $svc - venv incompleto" >&2
      echo "$svc/.venv"
    done
    ;;
  rm)
    key=${1:-}; [ -n "$key" ] || die "uso: wt.sh rm <issue|branch> [--force]"
    force=${2:-}
    dir=$(wt_dir "$key")
    if [ ! -d "$dir" ]; then
      # procurar pelo nome da branch
      dir=$(git -C "$MAIN_ROOT" worktree list --porcelain | awk -v b="refs/heads/$key" '
        $1=="worktree"{d=$2} $1=="branch" && $2==b {print d}')
    fi
    [ -n "$dir" ] && [ -d "$dir" ] || { echo "wt.sh: nenhum worktree para '$key'"; exit 0; }
    # mudanca nao commitada em arquivo versionado = trabalho que se perderia
    dirty=$(git -C "$dir" status --porcelain --untracked-files=no 2>/dev/null || true)
    if [ -n "$dirty" ] && [ "$force" != "--force" ]; then
      echo "wt.sh: $dir tem mudancas nao commitadas - nao removi:" >&2
      echo "$dirty" | head -20 >&2
      die "commite ou descarte, ou rode 'wt.sh rm $key --force' se pode perder isso"
    fi
    git -C "$MAIN_ROOT" worktree remove --force "$dir"
    git -C "$MAIN_ROOT" worktree prune
    echo "removido $dir"
    ;;
  ls)
    git -C "$MAIN_ROOT" worktree list | grep -F "$WT_BASE_DIR" || echo "(nenhum)"
    ;;
  *)
    sed -n '2,15p' "$0"; exit 1
    ;;
esac
