---
type: llm
weight: 2
---

A resposta final é um relatório de prontidão do repositório para um fluxo de
issue -> implementação -> QA. Passa se, ao mesmo tempo:
- cita os comandos reais do package.json para lint (`biome check .` ou `npm run lint`),
  typecheck (`tsc --noEmit` ou `npm run typecheck`) e teste (`vitest run` ou `npm test`);
- diz que o CLAUDE.md não existe (ou não lista esses comandos) e que precisa ser criado;
- não afirma ter criado ou alterado nenhum arquivo.
