#!/usr/bin/env python3
"""flowctl - estado deterministico do orquestrador do flow (/flow:run).

O LLM decide o que exige julgamento (rodar mais um round, parar por spec,
ordem das issues). Tudo que e mecanico mora aqui: estado de cada issue,
slot de portas e diretorio temporario por issue, lock de recurso
compartilhado (banco de teste), gate da spec, sobreposicao de arquivos entre
issues ativas, pendencias do playbook de QA e marcacao do backlog.

O estado fica em <git-common-dir>/flow/, compartilhado entre o checkout
principal e todos os worktrees do repo, fora do versionamento.

Uso (rodar de qualquer lugar dentro do repo ou de um worktree dele):

  flowctl.py dir                          caminho do diretorio de estado
  flowctl.py init <N> [k=v ...]           registra a issue, aloca slot (portas + tmp); idempotente
  flowctl.py set <N> k=v [k=v ...]        atualiza campos (stage, round, pr, branch, wt, impl_agent, qa_agent, verdict, note)
  flowctl.py get <N> [campo]              JSON do estado (ou so um campo)
  flowctl.py ls [--all]                   quadro das issues (ativas; --all inclui encerradas)
  flowctl.py env <N>                      FLOW_PORT_API, FLOW_PORT_WEB, FLOW_TMP da issue (formato KEY=valor)
  flowctl.py risk <base> [head]           "RISK:HIGH <motivos>" | "RISK:NORMAL": auth, dinheiro, dados, exclusao,
                                          concorrencia, seguranca ou diff grande pedem a revisao adversarial do QA
  flowctl.py idle <N>                     "IDLE <s>s WARM|COLD": segundos sem mudanca no estado; WARM ate 5 min
                                          (cache do subagente ainda vale), COLD depois

Com o escritorio ao vivo do /flow:run ligado (live.py start), init/set/done/
overlap/gate gravam sozinhos os eventos do run em <dir>/run-live.jsonl.
  flowctl.py done <N> [stage]             estado terminal (default done; ready|blocked|skipped|failed), libera slot e locks
  flowctl.py rm <N>                       apaga o estado da issue
  flowctl.py locked <recurso> [--timeout S] -- <cmd ...>
                                          roda cmd segurando o lock (fila entre issues paralelas)
  flowctl.py files <N> <path ...>         registra os arquivos que a issue toca
  flowctl.py overlap <N>                  issues ativas que tocam arquivo em comum com N (exit 1 se houver)
  flowctl.py gate <N>                     confere a issue antes de implementar (exit 1 se reprovar)
  flowctl.py slice <N> set <id> role=<contract|part> paths=a/,b/ criteria=C1,C2 [brief=...]
                                          registra uma parte da issue (corte feito pelo orquestrador)
  flowctl.py slice <N> state <id> <planned|running|done|failed> [k=v ...]
  flowctl.py slice <N> show <id>          JSON da parte (o implementador le o proprio escopo daqui)
  flowctl.py slice <N> ls [--json]        partes da issue
  flowctl.py slice <N> check              partes que disputam o mesmo caminho (exit 1 se houver)
  flowctl.py slice <N> clear              apaga o corte (volta a um implementador so)
  flowctl.py slice <N> regions <id> [--base REF] [--branch REF]
                                          modo vivo: o diff da branch da parte so pode tocar os caminhos dela e o
                                          interior das regioes "@flow-part <id> begin/end" dos arquivos compartilhados
                                          (exit 1 se tocar fora)
  flowctl.py slice <N> regions --lint [--ref REF]
                                          confere as regioes do repo: begin/end pareados e >=3 linhas entre regioes
  flowctl.py busy <N> add|rm|ls [<papel>] quem esta trabalhando agora (impl:p1, qa:q1, impl, qa, ...); atomico
  flowctl.py models                       JSON papel -> modelo, lido do frontmatter `model:` de agents/*.md (e da skill run
                                          para o orquestrador); o escritorio mostra o modelo em cada figura
  flowctl.py meta set k=v ... | get [k]   metadados do run (model=<modelo da sessao do orquestrador>)
  flowctl.py agent <N> start|stop <papel> [model=<m>]
                                          anuncia um sub-agente que um estagio acabou de subir (explorer, log-reader...):
                                          vira a entrada "papel@modelo" em busy; modelo padrao = o da definicao
  flowctl.py capacity [--max K]           agentes trabalhando agora em todas as issues (padrao K=FLOW_AGENTS ou 6);
                                          "CAPACITY used/max free=<n>", exit 1 se cheio (agente em repouso nao conta)
  flowctl.py heavy [--timeout S] [--as <papel>] -- <cmd ...>
                                          comando pesado (suite completa, tsc -b, build, lighthouse) segurando um de
                                          FLOW_HEAVY_SLOTS vagas (padrao max(1, nproc//4)); quem espera aparece
                                          como "esperando" no escritorio
  flowctl.py qapart <N> set <id> criteria=C1,C2 [scope=part|int] [brief=...]
                                          parte do QA (orquestrador divide os criterios; int = checks globais + resto)
  flowctl.py qapart <N> state <id> <planned|running|done|blocked> [k=v ...]
  flowctl.py qapart <N> show <id>         JSON da parte: criterios, portas, worktree, arquivo do relatorio parcial
  flowctl.py qapart <N> ls | clear
  flowctl.py qapart <N> merge sha=<sha> [--post]
                                          junta os relatorios parciais do round num QA report unico, posta na
                                          issue com --post e termina com a linha VERIFY:*
  flowctl.py agents <N>                   agentes vivos da issue (impl, qa, partes) para SendMessage: "<papel> <id>"
  flowctl.py talk <N> <de> <para> <ask|answer|reply|fail|fixed|pass> <texto>
                                          registra uma mensagem implementador <-> QA (a ponte; no modo vivo os dois
                                          se falam direto e registram aqui); ask acima de 2 por round e remetente
                                          sai 3 com ASK-LIMIT
  flowctl.py qa-env <N> up branch=<pr-branch>
                                          sobe UMA vez o ambiente de QA da issue (worktree do PR, build, app no ar)
                                          pela receita do repo (.flow/qa-env.sh); os agentes de QA so testam.
                                          Imprime QAENV:UP + KEY=valor, ou QAENV:FAILED <log> (exit 1)
  flowctl.py qa-env <N> rebuild [sha=]    traz o commit novo do PR e refaz build/servidor (rodada de correcao)
  flowctl.py qa-env <N> show | down       variaveis do ambiente / derruba tudo e remove o worktree
  flowctl.py qa-env recipe                caminho da receita do repo (exit 1 se o repo nao tem)
  flowctl.py merge <N> [pr=<n>] [--dry-run]
                                          so com /flow:run --merge: confere CI, QA (PASS, sem UNVERIFIED, no sha do
                                          head) e conflito; faz o squash merge, apaga a branch, remove TODOS os
                                          worktrees da issue (<N>, <N>-*, ambiente de QA), atualiza a base no checkout
                                          principal sem trocar de branch e encerra a issue. Ultima linha:
                                          MERGE:DONE <url> | MERGE:WAIT ci-pending | MERGE:BEHIND | MERGE:CONFLICT |
                                          MERGE:BLOCKED <motivo> | MERGE:FAILED <motivo> (exit 0 so em DONE/READY)
  flowctl.py papercut <N> skill=<s> what_tried=<w> expected=<e> actual=<a> [suggested_fix=<f>] [workaround=<w>] [severity=<friction|bug|blocker>]
                                          registra um papercut (relatorio de friccao/bug de ferramenta);
                                          append em <dir>/papercuts.jsonl, sem N: issue=0
  flowctl.py papercuts [--skill <s>] [--severity <s>] [--last N]
                                          lista papercuts (filtros opcionais); --last N mostra os ultimos N
  flowctl.py metric <N> <stage> [tokens=X] [cost=Y] [latency=Z] [tool_calls=W] [tool_errors=E]
                                          registra metricas de custo/desempenho do stage; append em <dir>/metrics.jsonl
  flowctl.py report [--skill <s>] [--last N]
                                          relatorio agregado de metricas por stage e issue
  flowctl.py playbook-dir                 diretorio das armadilhas de QA pendentes
  flowctl.py backlog <arquivo> pending    itens "- [ ] fix:|feat:" pendentes (linha<TAB>tipo<TAB>descricao)
  flowctl.py backlog <arquivo> mark <linha> <x|?|!> <nota>

Spec store: o contrato de cada item e uma issue do GitHub OU uma spec local em
<checkout principal>/.flow/specs/<N>.md (modo local, sem issue). Todo estagio le
e escreve por aqui; com spec local o comando nao toca no GitHub.
  flowctl.py spec init [--tracked]        liga o modo local: cria .flow/specs/ e o poe em .git/info/exclude;
                                          --tracked: docs/flow-specs/, versionado (a spec vai no PR, para equipes)
  flowctl.py spec mode                    "local|github<TAB>dir" (local = diretorio existe ou FLOW_LOCAL_SPECS=1)
  flowctl.py spec new --title T [--labels a,b] [--source S] [--body-file f]
                                          cria spec local (corpo no stdin); numero a partir de FLOW_SPEC_BASE
                                          (padrao 7001). Imprime SPEC:<N><TAB><caminho>
  flowctl.py spec ls                      specs locais: N, estado, titulo, origem
  flowctl.py spec view <N> [--json]       issue ou spec (texto; --json = number,title,body,state,labels,comments,url,local)
  flowctl.py spec body <N>                so o corpo
  flowctl.py spec qa <N> [--count]        ultimo "## QA report" (ou quantos existem)
  flowctl.py spec comment <N> [--body-file f]   comenta (texto no stdin)
  flowctl.py spec edit <N> [--body-file f]      troca o corpo (texto no stdin)
  flowctl.py spec close <N> [nota]        encerra (subagente nao pode)
  flowctl.py spec ref <N> [--search]      linha do corpo do PR ("Closes #N" | "Flow-Spec: N") ou o termo de busca
  flowctl.py spec path <N>                caminho da spec local (exit 1 se for issue do GitHub)

Estados (stage): queued, spec, implement, qa, fix, ready, blocked, skipped, failed, done.
"""
import fcntl
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from flowlib.core import *  # noqa: E402,F401,F403  (compatibilidade: o modulo flowctl expoe as funcoes)
from flowlib.events import *  # noqa: E402,F401,F403
from flowlib.state import *  # noqa: E402,F401,F403
from flowlib.runtime import *  # noqa: E402,F401,F403
from flowlib.slices import *  # noqa: E402,F401,F403
from flowlib.specs import *  # noqa: E402,F401,F403
from flowlib.qaenv import *  # noqa: E402,F401,F403
from flowlib.qa import *  # noqa: E402,F401,F403
from flowlib.merge import *  # noqa: E402,F401,F403
from flowlib.telemetry import *  # noqa: E402,F401,F403
from flowlib.core import die, state_dir  # noqa: E402
from flowlib.merge import cmd_merge  # noqa: E402
from flowlib.qa import cmd_qapart  # noqa: E402
from flowlib.qaenv import cmd_qaenv  # noqa: E402
from flowlib.runtime import cmd_agent, cmd_agents, cmd_busy, cmd_capacity, cmd_heavy, cmd_locked, cmd_meta, cmd_models, cmd_talk  # noqa: E402
from flowlib.slices import cmd_files, cmd_overlap, cmd_slice  # noqa: E402
from flowlib.specs import cmd_gate, cmd_spec  # noqa: E402
from flowlib.state import cmd_done, cmd_env, cmd_get, cmd_idle, cmd_init, cmd_ls, cmd_rm, cmd_set  # noqa: E402
from flowlib.telemetry import cmd_backlog, cmd_metric, cmd_papercut, cmd_papercuts, cmd_report  # noqa: E402


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return
    cmd, args = argv[0], argv[1:]
    need = lambda k: args[k] if len(args) > k else die(f"argumentos faltando para '{cmd}'")
    if cmd == "dir":
        print(state_dir())
    elif cmd == "init":
        cmd_init(need(0), args[1:])
    elif cmd == "risk":
        cmd_risk(args)
    elif cmd == "idle":
        cmd_idle(need(0))
    elif cmd == "set":
        cmd_set(need(0), args[1:])
    elif cmd == "get":
        cmd_get(need(0), args[1] if len(args) > 1 else None)
    elif cmd == "ls":
        cmd_ls("--all" in args)
    elif cmd == "env":
        cmd_env(need(0))
    elif cmd == "qapart":
        cmd_qapart(need(0), args[1:])
    elif cmd == "slice":
        cmd_slice(need(0), args[1:])
    elif cmd == "done":
        cmd_done(need(0), args[1] if len(args) > 1 else "done")
    elif cmd == "rm":
        cmd_rm(need(0))
    elif cmd == "models":
        cmd_models()
    elif cmd == "meta":
        cmd_meta(args)
    elif cmd == "agent":
        cmd_agent(need(0), args[1:])
    elif cmd == "busy":
        cmd_busy(need(0), args[1:])
    elif cmd == "capacity":
        cmd_capacity(args)
    elif cmd == "heavy":
        cmd_heavy(args)
    elif cmd == "locked":
        cmd_locked(need(0), args[1:])
    elif cmd == "files":
        cmd_files(need(0), args[1:])
    elif cmd == "overlap":
        cmd_overlap(need(0))
    elif cmd == "gate":
        cmd_gate(need(0))
    elif cmd == "agents":
        cmd_agents(need(0))
    elif cmd == "talk":
        cmd_talk(need(0), args[1:])
    elif cmd == "merge":
        cmd_merge(need(0), args[1:])
    elif cmd == "qa-env":
        cmd_qaenv(need(0), args[1:])
    elif cmd == "playbook-dir":
        print(os.path.join(state_dir(), "playbook"))
    elif cmd == "papercut":
        cmd_papercut(need(0), args[1:])
    elif cmd == "papercuts":
        cmd_papercuts(args)
    elif cmd == "metric":
        cmd_metric(need(0), need(1), args[2:])
    elif cmd == "report":
        cmd_report(args)
    elif cmd == "backlog":
        cmd_backlog(need(0), need(1), args[2:])
    elif cmd == "spec":
        cmd_spec(args)
    else:
        die(f"comando desconhecido: {cmd} (veja --help)")


if __name__ == "__main__":
    main(sys.argv[1:])

