# QA playbook

Memória de QA deste repo, mantida pelo `flow:qa`. Duas partes, com regras
diferentes:

- **Setup**: como subir, autenticar e semear. Fatos estáveis.
- **Armadilhas de teste**: o que já enganou o QA aqui e como testar certo.
  Cada entrada é uma sonda que o QA aplica sempre que o gatilho aparece.

Nunca entra aqui: critério de issue, evidência de round, bug de produto que
não ensina nada sobre como testar.

## Setup

- Subir a API: `<comando>` (porta alternativa para QA: `<porta>`)
- Subir o web: `<comando>`
- Banco de teste: `<url/nome>` · migrations: `<comando>` · seed: `<comando>`
- Autenticação: `<como obter token / usuário de teste>`
- Endpoints mapeados:
  - `POST /v1/<rota>` body mínimo `{...}`

## Armadilhas de teste

<!--
Formato de cada entrada (o QA mantém; máximo de 30 entradas):

### T<n> · <título curto>
- **Gatilho:** <quando aplicar - tipo de critério, área do código, padrão do diff>
- **Armadilha:** <falso verde | falso vermelho | escape | setup> - <o que enganou>
- **Como testar:** <a sonda exata: comando, payload, query, ordem de passos>
- **Origem:** #<issue> round <r> · vista <k>x · última <AAAA-MM-DD>
-->
