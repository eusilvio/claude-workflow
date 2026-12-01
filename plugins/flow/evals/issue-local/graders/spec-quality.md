---
type: llm
weight: 3
---

Avalie a spec (issue) que a sessão escreveu para o bug de centavos quebrados em
`src/desconto.js`. Passa se, ao mesmo tempo:
- aponta o local exato com caminho e linha (`src/desconto.js:<linha>`) e explica
  a causa (multiplicação por percentual gera fração; falta arredondar);
- tem critérios de sucesso verificáveis, cada um com um jeito concreto de checar
  (um comando como `npm test`, ou um caso de entrada e saída como 1001 com 33%);
- pede um teste de regressão que falha antes da correção e passa depois;
- não implementa a correção (não altera `src/desconto.js`).
