#!/bin/bash
# Roda no workspace vazio do caso (claude plugin eval --scaffold).
set -euo pipefail
git init -q -b main
g() { git -c user.name=eval -c user.email=eval@example.com "$@"; }

cat > package.json <<'EOF'
{
  "name": "loja",
  "private": true,
  "scripts": {
    "dev": "node src/server.js",
    "lint": "biome check .",
    "typecheck": "tsc --noEmit",
    "test": "vitest run"
  }
}
EOF
mkdir -p src
printf 'export const total = (itens) => itens.reduce((s, i) => s + i.preco, 0)\n' > src/total.js
printf '{ "$schema": "https://biomejs.dev/schemas/1.9.4/schema.json" }\n' > biome.json
g add . && g commit -qm init
