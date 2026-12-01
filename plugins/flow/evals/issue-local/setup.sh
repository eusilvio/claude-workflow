#!/bin/bash
# Roda no workspace vazio do caso (claude plugin eval --scaffold).
set -euo pipefail
git init -q -b main
g() { git -c user.name=eval -c user.email=eval@example.com "$@"; }

mkdir -p src test
cat > src/desconto.js <<'EOF'
// Aplica o desconto do cupom ao total do pedido, em centavos.
export function aplicarDesconto(totalCentavos, cupom) {
  if (!cupom) return totalCentavos
  const pct = cupom.percentual / 100
  return totalCentavos - totalCentavos * pct
}
EOF
cat > test/desconto.test.js <<'EOF'
import { aplicarDesconto } from '../src/desconto.js'
import { test, expect } from 'vitest'
test('10% de 1000', () => expect(aplicarDesconto(1000, { percentual: 10 })).toBe(900))
EOF
printf '{ "name": "loja", "private": true, "scripts": { "test": "vitest run" } }\n' > package.json
printf '# loja\n\nComandos: teste `npm test`.\n' > CLAUDE.md
g add . && g commit -qm init
