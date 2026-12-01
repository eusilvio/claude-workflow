#!/bin/bash
# Roda no workspace vazio do caso (claude plugin eval --scaffold).
set -euo pipefail
git init -q -b main
g() { git -c user.name=eval -c user.email=eval@example.com "$@"; }

mkdir -p src
cat > src/plano.js <<'EOF'
export const LIMITE_DESCONTO = { basico: 30, pro: 50 }
export function descontoPermitido(plano, pct) {
  return pct <= (LIMITE_DESCONTO[plano] ?? 0)
}
EOF
printf '# loja\n' > CLAUDE.md
g add . && g commit -qm init
