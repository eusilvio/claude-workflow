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
  flowctl.py spec init                    liga o modo local: cria .flow/specs/ e o poe em .git/info/exclude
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

ACTIVE = {"queued", "spec", "implement", "qa", "fix"}
TERMINAL = {"ready", "blocked", "skipped", "failed", "done"}
PORT_BASE = int(os.environ.get("FLOW_PORT_BASE", "3900"))
PORT_STEP = 10
MAX_SLOTS = 50
# arquivos que nenhuma parte pode ser dona num corte comum: ficam com o integrador
# (no modo vivo o contrato ja os reparte em regioes, ver `slice regions`)
SHARED_HINT = ("package.json", "pnpm-lock", "package-lock", "yarn.lock", "bun.lock", "bun.lockb",
               "pnpm-workspace", "tsconfig", "biome.json", ".eslintrc", "eslint.config")
DEFAULT_AGENTS = 6


def die(msg, code=2):
    sys.stderr.write(f"flowctl: {msg}\n")
    sys.exit(code)


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def state_dir():
    env = os.environ.get("FLOW_STATE_DIR")
    if env:
        d = env
    else:
        r = git("rev-parse", "--git-common-dir")
        if r.returncode != 0:
            die("nao estou dentro de um repositorio git")
        common = r.stdout.strip()
        if not os.path.isabs(common):
            common = os.path.abspath(common)
        d = os.path.join(common, "flow")
    for sub in ("runs", "locks", "playbook", "tmp"):
        os.makedirs(os.path.join(d, sub), exist_ok=True)
    return d


def run_path(n):
    if not re.fullmatch(r"\d+", str(n)):
        die(f"numero de issue invalido: {n}")
    return os.path.join(state_dir(), "runs", f"{n}.json")


class _Guard:
    """Lock exclusivo do diretorio de estado: leitura-modificacao-escrita atomica."""

    def __enter__(self):
        self.fh = open(os.path.join(state_dir(), ".state.lock"), "w")
        fcntl.flock(self.fh, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        fcntl.flock(self.fh, fcntl.LOCK_UN)
        self.fh.close()


def load(n):
    p = run_path(n)
    if not os.path.isfile(p):
        return None
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def save(n, data):
    p = run_path(n)
    data["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(p), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def all_runs():
    d = os.path.join(state_dir(), "runs")
    out = []
    for f in sorted(os.listdir(d), key=lambda x: int(x.split(".")[0]) if x.split(".")[0].isdigit() else 0):
        if f.endswith(".json"):
            with open(os.path.join(d, f), encoding="utf-8") as fh:
                try:
                    out.append(json.load(fh))
                except Exception:
                    pass
    return out


def port_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def alloc_slot(n):
    used = {r.get("slot") for r in all_runs() if r.get("slot") is not None and str(r.get("issue")) != str(n)}
    for k in range(1, MAX_SLOTS + 1):
        if k in used:
            continue
        api, web = PORT_BASE + k * PORT_STEP + 1, PORT_BASE + k * PORT_STEP + 2
        if port_free(api) and port_free(web):
            return k
    die("sem slot de porta livre")


def parse_kv(pairs):
    out = {}
    for p in pairs:
        if "=" not in p:
            die(f"esperava chave=valor, recebi '{p}'")
        k, v = p.split("=", 1)
        out[k] = int(v) if re.fullmatch(r"-?\d+", v) and k in ("round", "slot") else v
    return out


def cmd_init(n, pairs):
    with _Guard():
        data = load(n) or {"issue": int(n), "stage": "queued", "round": 0, "created": time.strftime("%Y-%m-%dT%H:%M:%S")}
        if data.get("slot") is None or data.get("stage") in TERMINAL:
            data["slot"] = alloc_slot(n)
            if data.get("stage") in TERMINAL:
                data["stage"] = "queued"
        tmp = os.path.join(state_dir(), "tmp", str(n))
        os.makedirs(tmp, exist_ok=True)
        data["tmp"] = tmp
        data.update(parse_kv(pairs))
        save(n, data)
    emit_stage(data)
    print(json.dumps(data, ensure_ascii=False))


def cmd_set(n, pairs):
    with _Guard():
        data = load(n)
        if data is None:
            die(f"issue {n} sem estado - rode init antes")
        data.update(parse_kv(pairs))
        save(n, data)
    emit_stage(data)
    print(json.dumps(data, ensure_ascii=False))


def cmd_get(n, field=None):
    data = load(n)
    if data is None:
        die(f"issue {n} sem estado", 1)
    if field:
        v = data.get(field)
        print("" if v is None else (json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v))
    else:
        print(json.dumps(data, ensure_ascii=False, indent=2))


def cmd_ls(show_all=False):
    runs = [r for r in all_runs() if show_all or r.get("stage") not in ("done",)]
    if not runs:
        print("(nenhuma issue no flow)")
        return
    print(f"{'issue':>6}  {'stage':<9} {'rnd':>3}  {'portas':<9}  pr / nota")
    for r in runs:
        slot = r.get("slot")
        ports = f"{PORT_BASE + slot * PORT_STEP + 1}/{PORT_BASE + slot * PORT_STEP + 2}" if slot else "-"
        tail = r.get("pr") or ""
        if r.get("verdict"):
            tail = f"{tail} {r['verdict']}".strip()
        if r.get("note"):
            tail = f"{tail} - {r['note']}".strip(" -")
        if r.get("slices") and r.get("stage") in ("implement", "spec"):
            sl = r["slices"].values()
            tail = f"{tail} [partes {sum(1 for x in sl if x.get('state') == 'done')}/{len(r['slices'])}]".strip()
        if r.get("busy"):
            tail = f"{tail} [trabalhando: {r['busy']}{' | esperando: ' + r['waiting'] if r.get('waiting') else ''}]".strip()
        print(f"{'#' + str(r.get('issue')):>6}  {r.get('stage', '?'):<9} {r.get('round', 0):>3}  {ports:<9}  {tail}")


def cmd_env(n):
    data = load(n)
    if data is None or data.get("slot") is None:
        die(f"issue {n} sem slot - rode init antes", 1)
    slot = data["slot"]
    print(f"FLOW_PORT_API={PORT_BASE + slot * PORT_STEP + 1}")
    print(f"FLOW_PORT_WEB={PORT_BASE + slot * PORT_STEP + 2}")
    print(f"FLOW_TMP={data['tmp']}")


RUN_LIVE_FILE = "run-live.jsonl"


def emit_run(ev):
    """Evento do escritorio ao vivo do run. No-op sem <dir>/run-live.on."""
    d = state_dir()
    if not os.path.exists(os.path.join(d, "run-live.on")):
        return
    ev = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **ev}
    try:
        with open(os.path.join(d, RUN_LIVE_FILE), "a", encoding="utf-8") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
            fcntl.flock(fh, fcntl.LOCK_UN)
    except OSError:
        pass


def emit_stage(data):
    emit_run({"type": "stage", "issue": data.get("issue"), "stage": data.get("stage"), "round": data.get("round", 0),
              "note": data.get("note", ""), "pr": data.get("pr", ""), "verdict": data.get("verdict", ""),
              "busy": [x for x in str(data.get("busy", "")).split(",") if x],
              "waiting": [x for x in str(data.get("waiting", "")).split(",") if x]})


def _norm_path(p):
    p = p.strip().strip("`")
    p = re.sub(r"(/\*\*.*|/\*.*|\*.*)$", "", p)  # glob -> prefixo
    return p.rstrip("/")


def _covers(a, b):
    """True se o caminho a contem b (ou sao iguais)."""
    return a == b or b.startswith(a + "/") or a == ""


def cmd_slice(n, args):
    if not args:
        die("slice <N> set|state|show|ls|check|clear")
    action, rest = args[0], args[1:]
    if action in ("set", "state", "clear"):
        with _Guard():
            data = load(n)
            if data is None:
                die(f"issue {n} sem estado - rode init antes")
            slices = data.setdefault("slices", {})
            if action == "clear":
                data.pop("slices", None)
            elif action == "set":
                if not rest:
                    die("slice set <id> k=v ...")
                sid, kv = rest[0], parse_kv(rest[1:])
                cur = slices.get(sid, {"id": sid, "state": "planned"})
                for k in ("paths", "criteria"):
                    if k in kv:
                        kv[k] = [x.strip() for x in str(kv[k]).split(",") if x.strip()]
                cur.update(kv)
                cur.setdefault("role", "part")
                slices[sid] = cur
            else:
                if len(rest) < 2:
                    die("slice state <id> <planned|running|done|failed|blocked> [k=v ...]")
                sid, st = rest[0], rest[1]
                if sid not in slices:
                    die(f"parte {sid} nao existe na issue {n}")
                if st not in ("planned", "running", "done", "failed", "blocked"):
                    die(f"estado invalido: {st}")
                slices[sid]["state"] = st
                slices[sid].update(parse_kv(rest[2:]))
            save(n, data)
        if action != "clear":
            sid = rest[0]
            sl = data["slices"][sid]
            emit_run({"type": "slice", "issue": int(n), "slice": sid, "role": sl.get("role"), "state": sl.get("state"),
                      "brief": sl.get("brief", ""), "pair": sl.get("pair", ""),
                      "done": sum(1 for x in data["slices"].values() if x.get("state") == "done"),
                      "total": len(data["slices"])})
            print(json.dumps(sl, ensure_ascii=False))
        else:
            emit_run({"type": "slice", "issue": int(n), "slice": None, "state": "cleared", "done": 0, "total": 0})
            print(f"#{n}: corte apagado")
        return
    if action == "regions" and "--lint" in rest:
        slice_regions(n, {}, {}, rest)
    data = load(n)
    if data is None:
        die(f"issue {n} sem estado", 1)
    slices = data.get("slices") or {}
    if action == "show":
        sid = rest[0] if rest else die("slice show <id>")
        if sid not in slices:
            die(f"parte {sid} nao existe na issue {n}", 1)
        sl = dict(slices[sid])
        sl["issue"] = int(n)
        sl["issue_branch"] = data.get("branch", "")
        sl["others"] = {k: v.get("paths", []) for k, v in slices.items() if k != sid}
        sl["shared_requests"] = os.path.join(data.get("tmp") or os.path.join(state_dir(), "tmp", str(n)), "slices", f"{sid}.shared.md")
        print(json.dumps(sl, ensure_ascii=False, indent=2))
    elif action == "ls":
        if "--json" in rest:
            print(json.dumps(list(slices.values()), ensure_ascii=False, indent=2))
            return
        if not slices:
            print(f"#{n}: sem corte (um implementador)")
            return
        for sl in slices.values():
            print(f"{sl['id']:<6} {sl.get('role', 'part'):<8} {sl.get('state', '?'):<8} "
                  f"{','.join(sl.get('criteria', [])) or '-':<24} {', '.join(sl.get('paths', []))}")
    elif action == "regions":
        slice_regions(n, data, slices, rest)
    elif action == "check":
        parts = [(k, [_norm_path(p) for p in v.get("paths", [])]) for k, v in slices.items()]
        roles = {k: v.get("role", "part") for k, v in slices.items()}
        live = str(data.get("live", "")) in ("1", "true", "yes")
        bad = []
        for i, (a, pa) in enumerate(parts):
            for b, pb in parts[i + 1:]:
                for x in pa:
                    for y in pb:
                        if _covers(x, y) or _covers(y, x):
                            bad.append(f"{a} x {b}\t{x} <-> {y}")
            for x in pa if not live and roles.get(a) != "contract" else []:
                if any(h in x.split("/")[-1] for h in SHARED_HINT):
                    bad.append(f"{a}\t{x} e arquivo compartilhado: fica com o integrador")
        for l in bad:
            print(l)
        if not bad:
            print(f"SLICE:OK {len(parts)} parte(s)")
        sys.exit(1 if bad else 0)
    else:
        die(f"acao desconhecida: slice {action}")



# ---------------------------------------------------------------- modo vivo: regioes
REGION_RE = re.compile(r"@flow-part\s+(\S+)\s+(begin|end)\b")
REGION_GAP = 3


def _regions(text):
    """{parte: [(linha_begin, linha_end)]} (1-based) e erros de pareamento."""
    out, errs, open_ = {}, [], {}
    for i, line in enumerate(text.splitlines(), 1):
        m = REGION_RE.search(line)
        if not m:
            continue
        pid, kind = m.groups()
        if kind == "begin":
            if pid in open_:
                errs.append(f"linha {i}: regiao {pid} aberta de novo (begin sem end na linha {open_[pid]})")
            open_[pid] = i
        else:
            if pid not in open_:
                errs.append(f"linha {i}: end da regiao {pid} sem begin")
            else:
                out.setdefault(pid, []).append((open_.pop(pid), i))
    errs += [f"linha {ln}: regiao {pid} sem end" for pid, ln in open_.items()]
    return out, errs


def _gap_errors(regs):
    spans = sorted((b, e, pid) for pid, rs in regs.items() for b, e in rs)
    errs = []
    for (b1, e1, p1), (b2, e2, p2) in zip(spans, spans[1:]):
        if b2 - e1 - 1 < REGION_GAP:
            errs.append(f"regioes {p1} (fim {e1}) e {p2} (inicio {b2}) com menos de {REGION_GAP} linhas entre elas")
    return errs


def _hunks(repo, base, branch, path):
    r = git("diff", "-U0", f"{base}...{branch}", "--", path, cwd=repo)
    out = []
    for m in re.finditer(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", r.stdout, re.M):
        out.append((int(m.group(1)), int(m.group(2)) if m.group(2) is not None else 1))
    return out


def slice_regions(n, data, slices, rest):
    repo = os.getcwd()
    opt = {}
    flags, pos = {}, []
    i = 0
    while i < len(rest):
        if rest[i] in ("--base", "--branch", "--ref") and i + 1 < len(rest):
            flags[rest[i]] = rest[i + 1]
            i += 2
        else:
            pos.append(rest[i])
            i += 1
    if "--lint" in pos:
        ref = flags.get("--ref", "HEAD")
        g = git("grep", "-l", "@flow-part", ref, cwd=repo)
        bad = []
        for f in [l.split(":", 1)[-1] for l in g.stdout.splitlines() if l]:
            txt = git("show", f"{ref}:{f}", cwd=repo).stdout
            regs, errs = _regions(txt)
            bad += [f"{f}: {e}" for e in errs + _gap_errors(regs)]
        for l in bad:
            print(l)
        if not bad:
            print("REGIONS:OK")
        sys.exit(1 if bad else 0)
    if not pos:
        die("slice regions <id> [--base REF] [--branch REF]  |  slice regions --lint [--ref REF]")
    sid = pos[0]
    if sid not in slices:
        die(f"parte {sid} nao existe na issue {n}", 1)
    sl = slices[sid]
    issue_branch = data.get("branch", "")
    contract = slices.get("p0") or {}
    base = flags.get("--base") or sl.get("base") or contract.get("sha") or (f"origin/{issue_branch}" if issue_branch else "")
    branch = flags.get("--branch") or sl.get("branch") or (f"{issue_branch}--{sid}" if issue_branch else "HEAD")
    if not base:
        die("sem base: passe --base REF (a issue ainda nao tem branch nem contrato)")
    own = [_norm_path(p) for p in sl.get("paths", [])]
    d = git("diff", "--name-only", f"{base}...{branch}", cwd=repo)
    if d.returncode != 0:
        die(f"git diff {base}...{branch} falhou: {d.stderr.strip()}", 2)
    bad, checked = [], 0
    for f in [l for l in d.stdout.splitlines() if l]:
        checked += 1
        if any(_covers(p, f) for p in own):
            continue
        txt = git("show", f"{branch}:{f}", cwd=repo)
        if txt.returncode != 0:
            bad.append(f"{f}\tapagado fora dos caminhos de {sid}")
            continue
        regs, errs = _regions(txt.stdout)
        mine = regs.get(sid, [])
        if not mine:
            bad.append(f"{f}\tfora dos caminhos de {sid} e sem regiao '@flow-part {sid}' (peca ao dono do contrato: ASK:)")
            continue
        for e in errs:
            bad.append(f"{f}\t{e}")
        for start, cnt in _hunks(repo, base, branch, f):
            last = start + max(cnt, 1) - 1
            ok = any((b < start and last < e) if cnt else (b <= start < e) for b, e in mine)
            if not ok:
                bad.append(f"{f}:{start}\tmudanca fora da regiao de {sid}")
        base_txt = git("show", f"{base}:{f}", cwd=repo).stdout
        if _regions(base_txt)[0].get(sid) is None:
            bad.append(f"{f}\ta regiao de {sid} nao existe no contrato (base): quem a criou foi a parte")
        bad += [f"{f}\t{e}" for e in _gap_errors(regs)]
    for l in bad:
        print(l)
    if not bad:
        print(f"SLICE:REGIONS:OK {sid} ({checked} arquivo(s) no diff)")
    sys.exit(1 if bad else 0)


# ---------------------------------------------------------------- modo vivo: busy, capacity, heavy
def _csv(v):
    return [x for x in str(v or "").split(",") if x]


def _set_csv(n, field, op, who):
    """Adiciona/remove <who> de um campo csv da issue sob lock. Devolve a lista nova."""
    with _Guard():
        data = load(n)
        if data is None:
            die(f"issue {n} sem estado - rode init antes")
        cur = _csv(data.get(field))
        if op == "add" and who not in cur:
            cur.append(who)
        elif op == "rm":
            cur = [x for x in cur if x != who]
        data[field] = ",".join(cur)
        save(n, data)
    emit_stage(data)
    return cur


def cmd_busy(n, args):
    if not args or args[0] not in ("add", "rm", "ls"):
        die("busy <N> add|rm|ls [<papel>]")
    if args[0] == "ls":
        data = load(n) or {}
        print(data.get("busy", ""))
        return
    if len(args) < 2:
        die("busy <N> add|rm <papel>")
    print(",".join(_set_csv(n, "busy", args[0], args[1])))


def working_count():
    return sum(len(_csv(r.get("busy"))) for r in all_runs() if r.get("stage") in ACTIVE)


def cmd_capacity(args):
    mx = int(os.environ.get("FLOW_AGENTS", DEFAULT_AGENTS))
    if args[:1] == ["--max"] and len(args) > 1:
        mx = int(args[1])
    used = working_count()
    print(f"CAPACITY {used}/{mx} free={max(0, mx - used)}")
    sys.exit(0 if used < mx else 1)


def heavy_slots():
    env = os.environ.get("FLOW_HEAVY_SLOTS")
    if env and env.isdigit() and int(env) > 0:
        return int(env)
    return max(1, (os.cpu_count() or 4) // 4)


def cmd_heavy(rest):
    timeout, who = 3600.0, os.environ.get("FLOW_AGENT", "")
    while rest and rest[0] in ("--timeout", "--as"):
        if len(rest) < 2:
            die(f"{rest[0]} precisa de valor")
        if rest[0] == "--timeout":
            timeout = float(rest[1])
        else:
            who = rest[1]
        rest = rest[2:]
    if rest[:1] == ["--"]:
        rest = rest[1:]
    if not rest:
        die("uso: flowctl.py heavy [--timeout S] [--as <papel>] -- <cmd ...>")
    slots, lockdir = heavy_slots(), os.path.join(state_dir(), "locks")
    issue = os.environ.get("FLOW_ISSUE", "")
    issue = issue if issue.isdigit() else ""
    start, announced, fh = time.time(), False, None
    try:
        while fh is None:
            for i in range(slots):
                f = open(os.path.join(lockdir, f"heavy.{i}.lock"), "w")
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fh = f
                    break
                except BlockingIOError:
                    f.close()
            if fh is not None:
                break
            if not announced:
                sys.stderr.write(f"flowctl: {slots} vaga(s) pesada(s) ocupada(s), aguardando...\n")
                if issue and who and load(issue):
                    _set_csv(issue, "waiting", "add", who)
                announced = True
            if time.time() - start > timeout:
                die("timeout esperando vaga pesada", 75)
            time.sleep(1.5)
    finally:
        if announced and issue and who and load(issue):
            _set_csv(issue, "waiting", "rm", who)
    try:
        rc = subprocess.call(rest)
    finally:
        fcntl.flock(fh, fcntl.LOCK_UN)
        fh.close()
    sys.exit(rc)


# ---------------------------------------------------------------- modelos por papel
ROLE_FILES = {"impl": "implementer", "qa": "qa", "spec": "spec", "explorer": "explorer", "log-reader": "log-reader"}


def _frontmatter_model(path):
    try:
        with open(path, encoding="utf-8") as fh:
            head = fh.read(2000)
    except OSError:
        return ""
    m = re.match(r"---\n(.*?)\n---", head, re.S)
    mm = re.search(r"^model:\s*(\S+)", m.group(1), re.M) if m else None
    return mm.group(1) if mm else ""


def meta_path():
    return os.path.join(state_dir(), "run-meta.json")


def load_meta():
    try:
        with open(meta_path(), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def role_models():
    """papel -> modelo, sempre lido das definicoes (muda la, muda aqui). 'orchestrator' = modelo real da sessao
    (meta model=) ou, sem ele, o da skill run."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = {}
    for role, f in ROLE_FILES.items():
        mod = _frontmatter_model(os.path.join(root, "agents", f + ".md"))
        if mod:
            out[role] = mod
    orch = load_meta().get("model") or _frontmatter_model(os.path.join(root, "skills", "run", "SKILL.md"))
    if orch:
        out["orchestrator"] = orch
    return out


def cmd_models():
    print(json.dumps(role_models(), ensure_ascii=False, indent=2))


def cmd_meta(args):
    if not args or args[0] not in ("set", "get"):
        die("meta set k=v ... | get [k]")
    meta = load_meta()
    if args[0] == "set":
        meta.update(parse_kv(args[1:]))
        with open(meta_path(), "w", encoding="utf-8") as fh:
            json.dump(meta, fh, ensure_ascii=False)
        emit_run({"type": "models", "models": role_models()})
    elif len(args) > 1:
        print(meta.get(args[1], ""))
        return
    print(json.dumps(meta, ensure_ascii=False))


def cmd_agent(n, args):
    if len(args) < 2 or args[0] not in ("start", "stop"):
        die("agent <N> start|stop <papel> [model=<m>]")
    op, role = args[0], args[1]
    if not re.fullmatch(r"[A-Za-z0-9_.:-]+", role):
        die(f"papel invalido: {role}")
    model = parse_kv(args[2:]).get("model") or role_models().get(role.split(":")[0], "")
    entry = f"{role}@{model}" if model else role
    if op == "stop":  # tira com ou sem o modelo
        _set_csv(n, "busy", "rm", entry)
        _set_csv(n, "busy", "rm", role)
    else:
        _set_csv(n, "busy", "add", entry)
    print(entry)


QA_PART_PORTS = 3  # pares API/WEB extras por issue: +4/+5, +6/+7, +8/+9 (int usa +1/+2)


def _qa_dir(data, n):
    tmp = data.get("tmp") or os.path.join(state_dir(), "tmp", str(n))
    return os.path.join(tmp, "qa", f"round{data.get('round') or 1}")


def _md_sections(text):
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^#{2,3}\s+(.+?)\s*$", line)
        if m:
            cur = m.group(1).strip().lower()
            out.setdefault(cur, [])
            continue
        if cur is not None:
            out[cur].append(line)
    return out


def _table_rows(lines):
    rows = []
    for l in lines:
        t = l.strip()
        if not t.startswith("|") or re.match(r"^\|[\s:|-]+\|$", t):
            continue
        cells = [c.strip() for c in t.strip("|").split("|")]
        if cells and cells[0].lower() in ("criterion", "critério", "criterio", "case", "caso"):
            continue
        rows.append(cells)
    return rows


def _crit_key(cells):
    m = re.match(r"^\D*?(\d+)", cells[0] if cells else "")
    return (0, int(m.group(1))) if m else (1, cells[0] if cells else "")


def _find(sec, *names):
    for k, v in sec.items():
        if any(k.startswith(n) for n in names):
            return v
    return []


def qa_merge(n, data, sha, post):
    parts = data.get("qa_parts") or {}
    qd = _qa_dir(data, n)
    crit, edge, defects, findings, nottested, context, traps, missing, blocked = [], [], [], [], [], [], [], [], []
    for pid, p in parts.items():
        f = os.path.join(qd, f"{pid}.md")
        if p.get("state") == "blocked":
            blocked.append(f"{pid}: {p.get('note', 'sem motivo')}")
        if not os.path.isfile(f):
            missing.append(pid)
            continue
        sec = _md_sections(open(f, encoding="utf-8").read())
        crit += [r + [pid] for r in _table_rows(_find(sec, "criteria", "critérios", "criterios"))]
        edge += [r + [pid] for r in _table_rows(_find(sec, "edge", "casos de borda"))]
        for name, acc in (("defect", defects), ("defeito", defects), ("finding", findings), ("achado", findings),
                          ("not tested", nottested), ("não testado", nottested), ("nao testado", nottested)):
            for l in _find(sec, name):
                t = re.sub(r"^\s*(?:\d+\.|[-*])\s+", "", l).strip()
                if t:
                    acc.append(f"[{pid}] {t}")
        ctx = " ".join(l.strip() for l in _find(sec, "context", "contexto") if l.strip())
        if ctx:
            context.append(f"**{pid}** ({', '.join(p.get('criteria', [])) or 'checks globais'}): {ctx}")
        for l in _find(sec, "traps", "armadilhas"):
            if l.strip():
                traps.append(l.strip())
    crit.sort(key=_crit_key)
    res = lambda rows, v: sum(1 for r in rows if len(r) > 1 and r[1].upper().startswith(v))
    cp, cf, cu = res(crit, "PASS"), res(crit, "FAIL"), res(crit, "UNVERIFIED")
    ep, ef, eu = res(edge, "PASS"), res(edge, "FAIL"), res(edge, "UNVERIFIED")
    rnd = data.get("round") or 1
    if cf or ef:
        verdict = "FAIL"
    elif blocked or missing:
        verdict = "BLOCKED"
    else:
        verdict = "PASS"
    out = [f"## QA report - round {rnd} @ {sha}", "",
           f"**Verdict: {verdict}** ({cp} de {len(crit)} PASS, {cf} FAIL, {cu} UNVERIFIED · casos de borda: "
           f"{ep} PASS, {ef} FAIL, {eu} UNVERIFIED)", "",
           f"QA em {len(parts)} partes paralelas, cada uma no seu worktree e nas suas portas; "
           f"este relatório junta as partes (coluna Parte).", ""]
    out += [f"- {c}" for c in context] + ([""] if context else [])
    out += ["| Criterion | Result | Evidence | Parte |", "|---|---|---|---|"]
    out += [f"| {r[0]} | {r[1] if len(r) > 1 else ''} | {' | '.join(r[2:-1]) if len(r) > 3 else ''} | {r[-1]} |" for r in crit]
    if edge:
        out += ["", "### Edge cases", "", "| Case | Result | Evidence | Parte |", "|---|---|---|---|"]
        out += [f"| {r[0]} | {r[1] if len(r) > 1 else ''} | {' | '.join(r[2:-1]) if len(r) > 3 else ''} | {r[-1]} |" for r in edge]
    if defects:
        out += ["", "### Defects"] + [f"{i}. {d}" for i, d in enumerate(defects, 1)]
    if findings:
        out += ["", "### Findings outside the criteria"] + [f"{i}. {d}" for i, d in enumerate(findings, 1)]
    nt = nottested + [f"parte {m}: sem relatório parcial" for m in missing] + [f"parte bloqueada - {b}" for b in blocked]
    out += ["", "### Not tested"] + ([f"- {x}" for x in nt] or ["- nada fora do que as partes listaram"])
    if traps:
        out += ["", "Armadilhas: " + " · ".join(dict.fromkeys(traps))]
    report = "\n".join(out) + "\n"
    os.makedirs(qd, exist_ok=True)
    rp = os.path.join(qd, "report.md")
    with open(rp, "w", encoding="utf-8") as fh:
        fh.write(report)
    print(f"relatorio: {rp}")
    if post:
        print(f"REPORT: {issue_comment(n, report)}")
    if verdict == "FAIL" and rnd >= 3:
        print("VERIFY:BLOCKED qa-loop-exhausted")
    elif verdict == "BLOCKED":
        print("VERIFY:BLOCKED " + ("; ".join(blocked) or "parte(s) sem relatorio: " + ", ".join(missing)))
    else:
        print(f"VERIFY:{verdict}")


def cmd_qapart(n, args):
    if not args:
        die("qapart <N> set|state|show|ls|clear|merge")
    action, rest = args[0], args[1:]
    if action in ("set", "state", "clear"):
        with _Guard():
            data = load(n)
            if data is None:
                die(f"issue {n} sem estado - rode init antes")
            parts = data.setdefault("qa_parts", {})
            if action == "clear":
                data.pop("qa_parts", None)
            elif action == "set":
                if not rest:
                    die("qapart set <id> criteria=... [scope=part|int]")
                pid, kv = rest[0], parse_kv(rest[1:])
                if "criteria" in kv:
                    kv["criteria"] = [x.strip() for x in str(kv["criteria"]).split(",") if x.strip()]
                cur = parts.get(pid, {"id": pid, "state": "planned", "criteria": []})
                cur.update(kv)
                cur.setdefault("scope", "part")
                # modo vivo: QA de parte testa a branch da parte no proprio WT, sem porta reservada
                shared = (data.get("qa_env") or {}).get("state") == "up" or str(data.get("live", "")) == "1"
                if shared and pid not in parts and cur["scope"] != "int" and len([p for p in parts.values() if p.get("scope") != "int"]) >= QAENV_MAX_PARTS:
                    die(f"no maximo {QAENV_MAX_PARTS} partes de QA alem da int")
                if "port_index" not in cur and not shared:
                    if cur["scope"] == "int":
                        cur["port_index"] = 0
                    else:
                        used = {p.get("port_index") for p in parts.values()}
                        free = [k for k in range(1, QA_PART_PORTS + 1) if k not in used]
                        if not free:
                            die(f"no maximo {QA_PART_PORTS} partes de QA alem da int (portas por issue)")
                        cur["port_index"] = free[0]
                parts[pid] = cur
            else:
                if len(rest) < 2:
                    die("qapart state <id> <planned|running|done|blocked> [k=v ...]")
                pid, st = rest[0], rest[1]
                if pid not in parts:
                    die(f"parte de QA {pid} nao existe na issue {n}")
                if st not in ("planned", "running", "done", "blocked"):
                    die(f"estado invalido: {st}")
                parts[pid]["state"] = st
                parts[pid].update(parse_kv(rest[2:]))
            save(n, data)
        if action == "clear":
            print(f"#{n}: QA sem partes")
            return
        p = data["qa_parts"][rest[0]]
        emit_run({"type": "qapart", "issue": int(n), "part": p["id"], "state": p.get("state"),
                  "scope": p.get("scope", "part"), "brief": p.get("brief", ""),
                  "done": sum(1 for x in data["qa_parts"].values() if x.get("state") in ("done", "blocked")),
                  "total": len(data["qa_parts"])})
        print(json.dumps(p, ensure_ascii=False))
        return
    data = load(n)
    if data is None:
        die(f"issue {n} sem estado", 1)
    parts = data.get("qa_parts") or {}
    if action == "show":
        pid = rest[0] if rest else die("qapart show <id>")
        if pid not in parts:
            die(f"parte de QA {pid} nao existe na issue {n}", 1)
        p = dict(parts[pid])
        slot = data.get("slot")
        env = data.get("qa_env") or {}
        if env.get("state") == "up":
            # ambiente compartilhado: app ja no ar, worktree so de leitura para as partes
            p.update(env.get("ports", {}))
            p["shared_env"] = {"wt": env["wt"], "sha": env.get("sha"), **env.get("vars", {})}
        elif slot:
            k = p.get("port_index", 0)
            base = PORT_BASE + slot * PORT_STEP
            p["FLOW_PORT_API"], p["FLOW_PORT_WEB"] = (base + 1, base + 2) if k == 0 else (base + 2 + 2 * k, base + 3 + 2 * k)
        qd = _qa_dir(data, n)
        p["FLOW_TMP"] = os.path.join(qd, pid)
        p["report_path"] = os.path.join(qd, f"{pid}.md")
        p["round"] = data.get("round") or 1
        p["others"] = {k: v.get("criteria", []) for k, v in parts.items() if k != pid}
        os.makedirs(p["FLOW_TMP"], exist_ok=True)
        print(json.dumps(p, ensure_ascii=False, indent=2))
    elif action == "ls":
        if not parts:
            print(f"#{n}: QA sem partes (um agente)")
            return
        for p in parts.values():
            print(f"{p['id']:<6} {p.get('scope', 'part'):<5} {p.get('state', '?'):<8} {','.join(p.get('criteria', [])) or '(checks globais)'}")
    elif action == "merge":
        kv = parse_kv([a for a in rest if "=" in a])
        qa_merge(n, data, kv.get("sha", "?"), "--post" in rest)
    else:
        die(f"acao desconhecida: qapart {action}")


ASK_LIMIT = 2
QAENV_TIMEOUT = int(os.environ.get("FLOW_QAENV_TIMEOUT", "1200"))
QAENV_MAX_PARTS = 8  # com ambiente compartilhado as partes nao precisam de portas proprias


def main_root():
    r = git("worktree", "list", "--porcelain")
    for line in r.stdout.splitlines():
        if line.startswith("worktree "):
            return line[len("worktree "):]
    die("nao estou dentro de um repositorio git")


# ------------------------------------------------------------------ spec store
# O contrato de cada item do pipeline mora numa issue do GitHub (padrao) ou num
# arquivo local <checkout principal>/.flow/specs/<N>.md (modo local: nenhuma
# issue e criada). Os estagios leem e escrevem pelo `flowctl.py spec ...`, entao
# os skills funcionam igual nos dois modos. A spec local vive no checkout
# principal, fora do versionamento (`spec init` grava em .git/info/exclude), e e
# lida dali mesmo de dentro de um worktree (que nao tem arquivos nao rastreados).

SPEC_BASE = int(os.environ.get("FLOW_SPEC_BASE", "7001"))
SPEC_COMMENT_RE = re.compile(r"^<!-- flow:comment (\S+) -->$", re.M)
SPEC_FIELDS = ("number", "title", "state", "labels", "source", "created", "updated")


def specs_dir():
    return os.environ.get("FLOW_SPECS_DIR") or os.path.join(main_root(), ".flow", "specs")


def spec_mode():
    return "local" if os.environ.get("FLOW_LOCAL_SPECS") == "1" or os.path.isdir(specs_dir()) else "github"


def spec_file(n):
    if not re.fullmatch(r"\d+", str(n)):
        die(f"numero de spec invalido: {n}")
    return os.path.join(specs_dir(), f"{n}.md")


def is_local_spec(n):
    return os.path.isfile(spec_file(n))


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _spec_parse(text):
    meta, rest = {}, text
    if text.startswith("---\n"):
        end = text.find("\n---\n", 3)
        if end != -1:
            for line in text[4:end].splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip()
            rest = text[end + 5:]
    marks = list(SPEC_COMMENT_RE.finditer(rest))
    body = (rest[:marks[0].start()] if marks else rest).strip("\n")
    comments = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(rest)
        comments.append({"createdAt": m.group(1), "body": rest[m.end():end].strip("\n")})
    return meta, body, comments


def _spec_render(meta, body, comments):
    head = ["---"] + [f"{k}: {meta[k]}" for k in SPEC_FIELDS if meta.get(k) not in (None, "")]
    head += [f"{k}: {v}" for k, v in meta.items() if k not in SPEC_FIELDS and v not in (None, "")]
    out = "\n".join(head + ["---", ""]) + "\n" + body.strip("\n") + "\n"
    for c in comments:
        out += f"\n<!-- flow:comment {c['createdAt']} -->\n" + c["body"].strip("\n") + "\n"
    return out


def _spec_load(n):
    with open(spec_file(n), encoding="utf-8") as fh:
        return _spec_parse(fh.read())


def _spec_save(n, meta, body, comments):
    meta["updated"] = _now()
    p = spec_file(n)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(p), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(_spec_render(meta, body, comments))
    os.replace(tmp, p)


def issue_view(n):
    """(dados, erro): number, title, body, state, labels, comments, url da issue ou da spec local."""
    if is_local_spec(n):
        meta, body, comments = _spec_load(n)
        labels = [{"name": l.strip()} for l in (meta.get("labels") or "").split(",") if l.strip()]
        return {"number": int(n), "title": meta.get("title", ""), "body": body,
                "state": (meta.get("state") or "OPEN").upper(), "labels": labels, "comments": comments,
                "url": spec_file(n), "source": meta.get("source", ""), "local": True}, ""
    data, err = _gh_json("issue", "view", str(n), "--json", "number,title,body,state,labels,comments,url")
    if isinstance(data, dict):
        data["local"] = False
    return data, err


def _gh_with_body(args, text):
    fd, tmp = tempfile.mkstemp(suffix=".md")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    try:
        return subprocess.run(["gh", *[a.replace("@BODY", tmp) for a in args]], capture_output=True, text=True)
    finally:
        os.unlink(tmp)


def issue_comment(n, text):
    if is_local_spec(n):
        with _Guard():
            meta, body, comments = _spec_load(n)
            comments.append({"createdAt": _now(), "body": text})
            _spec_save(n, meta, body, comments)
        return f"{spec_file(n)}#comentario-{len(comments)}"
    r = _gh_with_body(["issue", "comment", str(n), "--body-file", "@BODY"], text)
    if r.returncode != 0:
        die(f"gh issue comment falhou: {r.stderr.strip()}", 1)
    return r.stdout.strip()


def issue_edit_body(n, text):
    if is_local_spec(n):
        with _Guard():
            meta, _, comments = _spec_load(n)
            _spec_save(n, meta, text, comments)
        return
    # gh issue edit quebra com projectCards; a API REST nao
    r = _gh_with_body(["api", "-X", "PATCH", f"repos/{{owner}}/{{repo}}/issues/{n}", "-F", "body=@@BODY"], text)
    if r.returncode != 0:
        die(f"gh api PATCH issue falhou: {r.stderr.strip()}", 1)


def issue_close(n, note):
    if is_local_spec(n):
        with _Guard():
            meta, body, comments = _spec_load(n)
            meta["state"] = "CLOSED"
            if note:
                comments.append({"createdAt": _now(), "body": note})
            _spec_save(n, meta, body, comments)
        return
    subprocess.run(["gh", "issue", "close", str(n), *(["-c", note] if note else [])], capture_output=True, text=True)


def qa_reports(view):
    return [c.get("body") or "" for c in (view or {}).get("comments") or []
            if (c.get("body") or "").startswith("## QA report")]


def _text_arg(rest):
    if "--body-file" in rest:
        i = rest.index("--body-file")
        if i + 1 >= len(rest):
            die("--body-file sem caminho")
        with open(rest[i + 1], encoding="utf-8") as fh:
            return fh.read()
    if sys.stdin.isatty():
        die("texto esperado no stdin ou em --body-file")
    return sys.stdin.read()


def _opt(rest, name, default=""):
    if name in rest:
        i = rest.index(name)
        if i + 1 < len(rest):
            return rest[i + 1]
        die(f"{name} sem valor")
    return default


def _need_view(n):
    data, err = issue_view(n)
    if not isinstance(data, dict):
        die(f"#{n}: nem spec local nem issue do GitHub ({err[:160]})", 1)
    return data


def cmd_spec(args):
    if not args:
        die("acoes: init | mode | new | ls | view | body | comment | edit | close | qa | ref | path")
    act, rest = args[0], args[1:]
    if act == "init":
        d = specs_dir()
        os.makedirs(d, exist_ok=True)
        root = main_root()
        rel = os.path.relpath(d, root)
        if not rel.startswith(".."):
            common = git("rev-parse", "--git-common-dir", cwd=root).stdout.strip()
            common = common if os.path.isabs(common) else os.path.join(root, common)
            exc = os.path.join(common, "info", "exclude")
            os.makedirs(os.path.dirname(exc), exist_ok=True)
            pat = "/" + rel.replace(os.sep, "/") + "/"
            cur = open(exc, encoding="utf-8").read() if os.path.isfile(exc) else ""
            if pat not in cur.splitlines():
                with open(exc, "a", encoding="utf-8") as fh:
                    fh.write(("" if not cur or cur.endswith("\n") else "\n") + pat + "\n")
        print(f"SPECS: {d}")
    elif act == "mode":
        print(f"{spec_mode()}\t{specs_dir()}")
    elif act == "new":
        title = _opt(rest, "--title")
        if not title:
            die("uso: spec new --title <titulo> [--labels a,b] [--source <origem>] [--body-file f] (corpo no stdin)")
        body = _text_arg(rest)
        d = specs_dir()
        os.makedirs(d, exist_ok=True)
        with _Guard():
            nums = [int(f[:-3]) for f in os.listdir(d) if re.fullmatch(r"\d+\.md", f)]
            n = max(nums + [SPEC_BASE - 1]) + 1
            meta = {"number": n, "title": title, "state": "OPEN", "labels": _opt(rest, "--labels"),
                    "source": _opt(rest, "--source"), "created": _now()}
            _spec_save(n, meta, body, [])
        print(f"SPEC:{n}\t{spec_file(n)}")
    elif act == "ls":
        d = specs_dir()
        files = sorted((f for f in os.listdir(d) if re.fullmatch(r"\d+\.md", f)), key=lambda f: int(f[:-3])) \
            if os.path.isdir(d) else []
        for f in files:
            meta, _, _ = _spec_load(f[:-3])
            print(f"{f[:-3]}\t{meta.get('state', 'OPEN')}\t{meta.get('title', '')}\t{meta.get('source', '')}")
    elif act in ("view", "body", "qa", "path", "ref"):
        n = rest[0] if rest else die(f"uso: spec {act} <N>")
        if act == "path":
            if not is_local_spec(n):
                die(f"#{n} nao e spec local", 1)
            print(spec_file(n))
        elif act == "ref":
            local = is_local_spec(n)
            if "--search" in rest:
                print(f"Flow-Spec: {n}" if local else f"#{n}")
            else:
                print(f"Flow-Spec: {n}" if local else f"Closes #{n}")
        else:
            data = _need_view(n)
            if act == "body":
                print(data.get("body") or "")
            elif act == "qa":
                reps = qa_reports(data)
                print(len(reps) if "--count" in rest else (reps[-1] if reps else ""))
            elif "--json" in rest:
                print(json.dumps(data, ensure_ascii=False, indent=2))
            else:
                reps = len(qa_reports(data))
                where = f"spec local {data['url']}" if data.get("local") else data.get("url", "")
                print(f"# {data.get('title', '')}\n#{n} · {data.get('state')} · {where}\n")
                print(data.get("body") or "")
                print(f"\n({len(data.get('comments') or [])} comentario(s), {reps} QA report(s); "
                      f"`spec qa {n}` mostra o ultimo, `spec view {n} --json` traz todos)")
    elif act in ("comment", "edit", "close"):
        n = rest[0] if rest else die(f"uso: spec {act} <N>")
        _need_view(n)
        if act == "close":
            issue_close(n, " ".join(rest[1:]))
            print(f"#{n} encerrada")
        elif act == "comment":
            print(issue_comment(n, _text_arg(rest[1:])))
        else:
            issue_edit_body(n, _text_arg(rest[1:]))
            print(f"#{n} corpo atualizado")
    else:
        die(f"acao desconhecida: spec {act}")


def qaenv_recipe():
    env = os.environ.get("FLOW_QAENV_RECIPE")
    if env:
        return env if os.path.isfile(env) else None
    p = os.path.join(main_root(), ".flow", "qa-env.sh")
    return p if os.path.isfile(p) else None


def _wt_sh():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "wt.sh")


def _qaenv_kill(env):
    import signal
    pg = env.get("pgid")
    if pg:
        try:
            os.killpg(int(pg), signal.SIGTERM)
            time.sleep(1)
            os.killpg(int(pg), signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            pass


def _qaenv_run(n, data, action, env_state):
    """Roda a receita (<up|rebuild|down>) no worktree compartilhado. A receita sobe os servidores em
    segundo plano, escreve KEY=valor em $FLOW_QAENV_DIR/env e so sai 0 com o app respondendo."""
    recipe = qaenv_recipe()
    d = env_state["dir"]
    os.makedirs(d, exist_ok=True)
    log = os.path.join(d, f"{action}.log")
    slot = data["slot"]
    base = PORT_BASE + slot * PORT_STEP
    envv = dict(os.environ, FLOW_ISSUE=str(n), FLOW_WT=env_state["wt"], FLOW_QAENV_DIR=d,
                FLOW_PORT_API=str(base + 1), FLOW_PORT_WEB=str(base + 2), FLOW_TMP=data["tmp"])
    if action == "up":
        open(os.path.join(d, "env"), "w").close()
    with open(log, "w") as fh:
        # sessao propria: down mata o grupo inteiro (servidores em segundo plano incluidos);
        # saida em arquivo, nao em pipe, senao o filho em segundo plano segura o run
        try:
            pr = subprocess.Popen(["bash", recipe, action], cwd=env_state["wt"], env=envv,
                                  stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        except OSError as e:
            fh.write(str(e))
            return False, log
        if action != "down":
            env_state["pgid"] = pr.pid
        try:
            rc = pr.wait(timeout=QAENV_TIMEOUT)
        except subprocess.TimeoutExpired:
            fh.write(f"\nflowctl: receita passou de {QAENV_TIMEOUT}s\n")
            rc = 124
    env_state["ports"] = {"FLOW_PORT_API": base + 1, "FLOW_PORT_WEB": base + 2}
    vals = {}
    try:
        for line in open(os.path.join(d, "env"), encoding="utf-8"):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.rstrip("\n").split("=", 1)
                vals[k.strip()] = v.strip()
    except OSError:
        pass
    env_state["vars"] = vals
    return rc == 0, log


def _qaenv_print(n, env, ok, log):
    if not ok:
        tail = ""
        try:
            tail = "".join(open(log, encoding="utf-8", errors="replace").readlines()[-25:])
        except OSError:
            pass
        print(tail.rstrip())
        print(f"QAENV:FAILED {log}")
        return
    print("QAENV:UP")
    print(f"QAENV_WT={env['wt']}")
    print(f"QAENV_SHA={env.get('sha', '')}")
    for k, v in env.get("ports", {}).items():
        print(f"{k}={v}")
    for k, v in env.get("vars", {}).items():
        print(f"{k}={v}")


def cmd_qaenv(n, args):
    if n == "recipe":
        r = qaenv_recipe()
        if not r:
            die("o repo nao tem receita de ambiente de QA (.flow/qa-env.sh)", 1)
        print(r)
        return
    action, rest = (args[0] if args else "show"), args[1:]
    kv = parse_kv([a for a in rest if "=" in a])
    data = load(n)
    if data is None:
        die(f"issue {n} sem estado - rode init antes")
    env = data.get("qa_env") or {}
    if action == "show":
        if env.get("state") != "up":
            die(f"#{n}: ambiente de QA nao esta de pe ({env.get('state', 'nunca subiu')})", 1)
        _qaenv_print(n, env, True, "")
        return
    if action == "down":
        if env:
            if env.get("wt") and os.path.isdir(env["wt"]) and qaenv_recipe() and data.get("slot") is not None:
                _qaenv_run(n, data, "down", dict(env))
            _qaenv_kill(env)
            subprocess.run([_wt_sh(), "rm", f"{n}-qaenv"], capture_output=True, text=True)
        with _Guard():
            data = load(n)
            data["qa_env"] = {"state": "down"}
            save(n, data)
        emit_run({"type": "qaenv", "issue": int(n), "state": "down"})
        print(f"#{n}: ambiente de QA derrubado")
        return
    if action not in ("up", "rebuild"):
        die("qa-env <N> up|rebuild|show|down")
    if not qaenv_recipe():
        die("o repo nao tem receita de ambiente de QA (.flow/qa-env.sh): cada agente de QA sobe o proprio", 1)
    if data.get("slot") is None:
        die(f"issue {n} sem slot - rode init antes")
    branch = kv.get("branch") or env.get("branch") or data.get("branch")
    if not branch:
        die("qa-env up branch=<branch do PR>")
    if action == "up" and env.get("state") == "up":
        _qaenv_kill(env)
    if action == "rebuild" and env.get("state") != "up":
        action = "up"
    key = f"{n}-qaenv"
    p = subprocess.run([_wt_sh(), "path", key], capture_output=True, text=True)
    if p.returncode != 0:
        p = subprocess.run([_wt_sh(), "add", key, branch], capture_output=True, text=True)
        if p.returncode != 0:
            print(p.stdout + p.stderr)
            print("QAENV:FAILED worktree")
            sys.exit(1)
    wt = p.stdout.strip().splitlines()[-1]
    git("fetch", "-q", "origin", branch, cwd=wt)
    co = git("checkout", "-q", "--detach", f"origin/{branch}", cwd=wt)
    if co.returncode != 0:
        print(co.stderr)
        print("QAENV:FAILED checkout")
        sys.exit(1)
    sha = git("rev-parse", "--short", "HEAD", cwd=wt).stdout.strip()
    if kv.get("sha") and not sha.startswith(kv["sha"][:7]) and not kv["sha"].startswith(sha):
        print(f"aviso: origin/{branch} esta em {sha}, nao em {kv['sha']} (push ainda nao chegou?)")
    env = {**env, "state": "starting", "branch": branch, "wt": wt, "sha": sha,
           "dir": os.path.join(data["tmp"], "qa-env")}
    emit_run({"type": "qaenv", "issue": int(n), "state": "starting", "sha": sha})
    ok, log = _qaenv_run(n, data, action, env)
    env["state"] = "up" if ok else "failed"
    env["log"] = log
    if not ok:
        _qaenv_kill(env)
    with _Guard():
        cur = load(n)
        cur["qa_env"] = env
        save(n, cur)
    emit_run({"type": "qaenv", "issue": int(n), "state": env["state"], "sha": sha})
    _qaenv_print(n, env, ok, log)
    if not ok:
        sys.exit(1)


def cmd_agents(n):
    data = load(n)
    if data is None:
        die(f"issue {n} sem estado", 1)
    out = []
    if data.get("impl_agent"):
        out.append(("impl", data["impl_agent"]))
    for sid, sl in (data.get("slices") or {}).items():
        if sl.get("agent"):
            out.append((f"impl:{sid}", sl["agent"]))
    if data.get("qa_agent"):
        out.append(("qa", data["qa_agent"]))
    for pid, qp in (data.get("qa_parts") or {}).items():
        if qp.get("agent"):
            out.append((f"qa:{pid}", qp["agent"]))
    if not out:
        die(f"#{n}: nenhum agente registrado", 1)
    for role, aid in out:
        print(f"{role} {aid}")


def cmd_talk(n, args):
    if len(args) < 4:
        die("talk <N> <de> <para> <ask|answer|reply|fail|fixed|pass> <texto>")
    frm, to, kind, text = args[0], args[1], args[2], " ".join(args[3:])
    if kind not in ("ask", "answer", "reply", "fail", "fixed", "pass"):
        die("talk: tipo deve ser ask, answer, reply, fail, fixed ou pass")
    with _Guard():
        data = load(n)
        if data is None:
            die(f"issue {n} sem estado - rode init antes")
        rnd = data.get("round", 0)
        log = data.setdefault("talk", [])
        asks = sum(1 for t in log if t.get("round") == rnd and t.get("from") == frm and t.get("kind") == "ask")
        if kind == "ask" and asks >= ASK_LIMIT:
            print(f"ASK-LIMIT {frm} ja perguntou {asks}x no round {rnd}: siga sem resposta e registre como suposicao")
            sys.exit(3)
        log.append({"round": rnd, "from": frm, "to": to, "kind": kind, "text": text[:2000],
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%S")})
        save(n, data)
    emit_run({"type": "talk", "issue": int(n), "from": frm, "to": to, "kind": kind, "text": text[:280]})
    if kind == "ask":
        print(f"ASKS {asks + 1}/{ASK_LIMIT} ({frm}, round {rnd})")
    else:
        print(f"ok ({kind} {frm} -> {to}, round {rnd})")


CI_BAD = {"FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE", "ERROR"}
CI_WAIT = {"PENDING", "QUEUED", "IN_PROGRESS", "EXPECTED", "WAITING", "REQUESTED"}


def _gh_json(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if r.returncode != 0:
        return None, r.stderr.strip()
    try:
        return json.loads(r.stdout or "null"), ""
    except ValueError:
        return None, "json invalido do gh"


def _merge_out(line, code):
    print(line)
    sys.exit(code)


def _ci_state(rollup):
    bad, wait = [], []
    for c in rollup or []:
        name = c.get("name") or c.get("context") or "?"
        concl = (c.get("conclusion") or "").upper()
        st = (c.get("status") or c.get("state") or "").upper()
        if concl in CI_BAD or st in ("FAILURE", "ERROR"):
            bad.append(name)
        elif (not concl and st and st != "COMPLETED") or st in CI_WAIT:
            wait.append(name)
    return bad, wait


def _last_qa_report(n):
    data, err = issue_view(n)
    if not isinstance(data, dict):
        return None, None, err
    reps = qa_reports(data)
    return (reps[-1] if reps else ""), data.get("state"), ""


def _issue_worktrees(n):
    """Worktrees do pipeline desta issue: <base>/<repo>-wt/<N> e <N>-* (partes, QA, ambiente)."""
    root = main_root()
    base_dir = os.path.join(os.path.dirname(root), os.path.basename(root) + "-wt")
    out = []
    for line in git("worktree", "list", "--porcelain").stdout.splitlines():
        if line.startswith("worktree "):
            path = line[len("worktree "):]
            name = os.path.basename(path)
            if os.path.dirname(path) == base_dir and (name == str(n) or name.startswith(f"{n}-")):
                out.append(path)
    return out


def _update_base(base, head):
    root = main_root()
    cur = git("branch", "--show-current", cwd=root).stdout.strip()
    dirty = [l for l in git("status", "--porcelain", "--untracked-files=no", cwd=root).stdout.splitlines() if l.strip()]
    if cur == base:
        r = git("pull", "-q", "--ff-only", "origin", base, cwd=root)
        return f"checkout principal em {base}: " + ("atualizado" if r.returncode == 0 else "NAO atualizado (" + r.stderr.strip()[:120] + ")")
    if cur == head:
        if dirty:
            return f"checkout principal esta em {head} com mudancas: nao troquei de branch"
        r = git("checkout", "-q", base, cwd=root)
        r2 = git("pull", "-q", "--ff-only", "origin", base, cwd=root) if r.returncode == 0 else r
        return f"checkout principal voltou para {base}" + ("" if r2.returncode == 0 else " (pull falhou)")
    r = git("fetch", "-q", "origin", f"{base}:{base}", cwd=root)
    return f"checkout principal segue em {cur or '(detached)'}; {base} local " + ("atualizada" if r.returncode == 0 else "nao atualizada")


def cmd_merge(n, args):
    kv = parse_kv([a for a in args if "=" in a])
    dry = "--dry-run" in args
    data = load(n)
    if data is None:
        die(f"issue {n} sem estado", 1)
    pr = str(kv.get("pr") or data.get("pr") or "")
    m = re.search(r"(\d+)\s*$", pr.rstrip("/"))
    if not m:
        _merge_out("MERGE:BLOCKED sem-pr", 1)
    pr = m.group(1)
    info, err = _gh_json("pr", "view", pr, "--json",
                         "number,state,url,headRefName,baseRefName,headRefOid,mergeable,mergeStateStatus,statusCheckRollup,isCrossRepository")
    if info is None:
        _merge_out(f"MERGE:FAILED gh: {err[:160]}", 1)
    head, base = info["headRefName"], info["baseRefName"]
    if info["state"] == "CLOSED":
        _merge_out("MERGE:BLOCKED pr-fechado-sem-merge", 1)
    if info["state"] != "MERGED":
        bad, wait = _ci_state(info.get("statusCheckRollup"))
        if bad:
            _merge_out(f"MERGE:BLOCKED ci-vermelha {','.join(bad)[:160]}", 1)
        if wait:
            _merge_out(f"MERGE:WAIT ci-pending {','.join(wait)[:160]}", 3)
        report, _, err = _last_qa_report(n)
        if report is None:
            _merge_out(f"MERGE:FAILED gh: {err[:160]}", 1)
        if not report:
            _merge_out("MERGE:BLOCKED sem-qa-report", 1)
        vm = re.search(r"\*\*Verdict:\s*(PASS|FAIL|BLOCKED)", report)
        if not vm or vm.group(1) != "PASS":
            _merge_out(f"MERGE:BLOCKED qa-{(vm.group(1) if vm else 'sem-veredito').lower()}", 1)
        unv = [r for r in report.splitlines() if re.match(r"^\|.*\|\s*UNVERIFIED\s*\|", r)]
        if unv:
            ids = [re.sub(r"^\|\s*", "", u).split(" ")[0] for u in unv]
            _merge_out(f"MERGE:BLOCKED unverified {','.join(ids)[:160]}", 1)
        sm = re.search(r"^## QA report[^\n]*@\s*([0-9a-f]{7,40})", report, re.M)
        if not sm or not info["headRefOid"].startswith(sm.group(1)[:7]):
            _merge_out(f"MERGE:BLOCKED qa-desatualizado head {info['headRefOid'][:7]} != qa {sm.group(1)[:7] if sm else '?'}", 1)
        if info.get("mergeable") == "CONFLICTING":
            _merge_out("MERGE:CONFLICT", 1)
        if info.get("mergeStateStatus") == "BEHIND":
            _merge_out("MERGE:BEHIND", 1)
        if dry:
            _merge_out(f"MERGE:READY {info['url']}", 0)
        r = subprocess.run(["gh", "pr", "merge", pr, "--squash", "--delete-branch"], capture_output=True, text=True)
        if r.returncode != 0:
            again, _ = _gh_json("pr", "view", pr, "--json", "state")
            if not again or again.get("state") != "MERGED":
                _merge_out(f"MERGE:FAILED {(r.stderr or r.stdout).strip()[:200]}", 1)
    # limpeza: ambiente de QA, todos os worktrees da issue, branches locais
    if (data.get("qa_env") or {}).get("state") in ("up", "starting", "failed"):
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            cmd_qaenv(n, ["down"])
    removed = []
    for path in _issue_worktrees(n):
        r = git("worktree", "remove", "--force", path, cwd=main_root())
        if r.returncode == 0:
            removed.append(os.path.basename(path))
    git("worktree", "prune", cwd=main_root())
    if not info.get("isCrossRepository"):
        for b in [head] + [l.strip(" *+") for l in git("branch", "--list", f"{head}--*", cwd=main_root()).stdout.splitlines()]:
            if b:
                git("branch", "-D", b, cwd=main_root())
    note = _update_base(base, head)
    _, istate, _ = _last_qa_report(n)
    if istate == "OPEN":
        issue_close(n, f"Entregue em {base} via #{pr} (/flow:run --merge).")
    sha = ""
    after, _ = _gh_json("pr", "view", pr, "--json", "mergeCommit,url")
    if after and after.get("mergeCommit"):
        sha = (after["mergeCommit"].get("oid") or "")[:7]
    with _Guard():
        cur = load(n)
        cur["note"] = f"mergeado {sha}".strip()
        cur["merged"] = sha
        save(n, cur)
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        cmd_done(n, "done")
    print(f"worktrees removidos: {', '.join(removed) or '(nenhum)'}")
    print(note)
    _merge_out(f"MERGE:DONE {info['url']} {sha}".strip(), 0)


def cmd_done(n, stage="done"):
    pre = load(n)
    if pre and (pre.get("qa_env") or {}).get("state") in ("up", "starting", "failed") and stage in TERMINAL:
        # as portas do ambiente sao do slot, que done libera: o ambiente cai junto
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            cmd_qaenv(n, ["down"])
    with _Guard():
        data = load(n)
        if data is None:
            die(f"issue {n} sem estado", 1)
        if stage not in TERMINAL:
            die(f"done aceita so estados terminais: {', '.join(sorted(TERMINAL))}")
        data["stage"] = stage
        data["slot"] = None  # portas so servem enquanto o QA roda; init realoca ao retomar
        save(n, data)
    emit_stage(data)
    # locks ficam em arquivos com flock: o SO solta quando o processo morre,
    # mas um holder registrado desta issue e limpo aqui
    for f in os.listdir(os.path.join(state_dir(), "locks")):
        p = os.path.join(state_dir(), "locks", f)
        if f.endswith(".holder"):
            try:
                with open(p, encoding="utf-8") as fh:
                    if fh.read().strip().split(" ")[0] == str(n):
                        os.remove(p)
            except OSError:
                pass
    print(f"#{n} -> {stage}")


def cmd_rm(n):
    p = run_path(n)
    if os.path.isfile(p):
        os.remove(p)
    print(f"#{n} removido do estado")


def cmd_locked(resource, rest):
    timeout = 1800.0
    if rest[:1] == ["--timeout"]:
        if len(rest) < 2:
            die("--timeout precisa de segundos")
        timeout = float(rest[1])
        rest = rest[2:]
    if rest[:1] == ["--"]:
        rest = rest[1:]
    if not rest:
        die("uso: flowctl.py locked <recurso> [--timeout S] -- <cmd ...>")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", resource):
        die(f"nome de recurso invalido: {resource}")
    lockdir = os.path.join(state_dir(), "locks")
    fh = open(os.path.join(lockdir, f"{resource}.lock"), "w")
    holder = os.path.join(lockdir, f"{resource}.holder")
    start = time.time()
    announced = False
    while True:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            if not announced:
                who = ""
                try:
                    with open(holder, encoding="utf-8") as h:
                        who = h.read().strip()
                except OSError:
                    pass
                sys.stderr.write(f"flowctl: '{resource}' ocupado ({who or 'outro processo'}), aguardando...\n")
                announced = True
            if time.time() - start > timeout:
                die(f"timeout esperando '{resource}'", 75)
            time.sleep(2)
    with open(holder, "w", encoding="utf-8") as h:
        h.write(f"{os.environ.get('FLOW_ISSUE', '?')} pid={os.getpid()} {time.strftime('%H:%M:%S')}\n")
    try:
        rc = subprocess.call(rest)
    finally:
        try:
            os.remove(holder)
        except OSError:
            pass
        fcntl.flock(fh, fcntl.LOCK_UN)
        fh.close()
    sys.exit(rc)


def norm(p):
    p = p.strip().strip("`").split(":")[0]
    return p[2:] if p.startswith("./") else p


def cmd_files(n, paths):
    with _Guard():
        data = load(n)
        if data is None:
            die(f"issue {n} sem estado - rode init antes")
        files = set(data.get("files") or [])
        files.update(norm(p) for p in paths if p.strip())
        data["files"] = sorted(files)
        save(n, data)
    print(f"#{n}: {len(data['files'])} arquivo(s)")


def cmd_overlap(n):
    data = load(n)
    if data is None:
        die(f"issue {n} sem estado", 1)
    mine = set(data.get("files") or [])
    hits = []
    for r in all_runs():
        if str(r.get("issue")) == str(n) or r.get("stage") not in ACTIVE - {"queued"}:
            continue
        common = mine & set(r.get("files") or [])
        if common:
            hits.append((r["issue"], sorted(common)))
    for issue, common in hits:
        print(f"#{issue}\t{', '.join(common[:8])}{' ...' if len(common) > 8 else ''}")
    emit_run({"type": "wait", "issue": int(n), "on": [h[0] for h in hits],
              "files": sorted({f for h in hits for f in h[1]})[:5]})
    sys.exit(1 if hits else 0)


SECTION_RE = re.compile(r"^#{2,3}\s+(.+?)\s*$", re.M)


def sections(body):
    out = {}
    marks = list(SECTION_RE.finditer(body))
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(body)
        out[m.group(1).strip().lower()] = body[m.end():end]
    return out


def find_section(secs, names):
    for k, v in secs.items():
        if any(k.startswith(n) for n in names):
            return v
    return None


def gate_body(body):
    """Devolve (problemas, avisos) da issue. Problemas reprovam o gate."""
    problems, warnings = [], []
    secs = sections(body)
    crit = find_section(secs, ("success criteria", "critérios de sucesso", "criterios de sucesso"))
    if crit is None:
        problems.append("sem secao '## Success criteria' / '## Critérios de sucesso'")
    else:
        items = re.findall(r"^\s*[-*]\s+\[[ xX]\]\s+(.+)$", crit, re.M)
        rows = [l for l in crit.splitlines() if l.strip().startswith("|") and not re.match(r"^\s*\|[\s:|-]+\|\s*$", l)]
        if not items and len(rows) < 2:
            problems.append("secao de criterios vazia (nenhum checkbox nem linha de tabela)")
        lines = crit.splitlines()
        missing = []
        for i, l in enumerate(lines):
            if re.match(r"^\s*[-*]\s+\[[ xX]\]", l):
                block = [l]
                for nxt in lines[i + 1:]:
                    if re.match(r"^\s*[-*]\s+\[[ xX]\]", nxt) or nxt.startswith("#"):
                        break
                    block.append(nxt)
                if not re.search(r"verify:|como provar|MANUAL", "\n".join(block), re.I):
                    missing.append(l.strip()[:80])
        if missing:
            warnings.append(f"{len(missing)} criterio(s) sem 'verify:': " + " | ".join(missing[:5]))
    dec = find_section(secs, ("open decisions", "decisões em aberto", "decisoes em aberto"))
    if dec is not None:
        items = re.split(r"^\s*(?:[-*]|\d+\.)\s+", dec, flags=re.M)[1:]
        unresolved = [i.strip().splitlines()[0][:80] for i in items if i.strip()
                      and (re.search(r"NEEDS USER:", i) or not re.search(r"Recommended resolution:|Resolução recomendada:", i, re.I))]
        if unresolved:
            problems.append(f"{len(unresolved)} decisao(oes) aberta(s) sem resolucao: " + " | ".join(unresolved[:4]))
    return problems, warnings


def cmd_gate(n):
    data, err = issue_view(n)
    if not isinstance(data, dict):
        die(f"issue/spec {n} nao encontrada: {err.strip()}", 1)
    state, body = data.get("state"), data.get("body")
    problems, warnings = gate_body(body or "")
    if state != "OPEN":
        problems.insert(0, f"issue esta {state}")
    for w in warnings:
        print(f"WARN\t{w}")
    for p in problems:
        print(f"FAIL\t{p}")
    if not problems:
        print("GATE:PASS")
    emit_run({"type": "gate", "issue": int(n), "result": "FAIL" if problems else "PASS",
              "decisions": any("decis" in p for p in problems), "problems": problems[:3], "warnings": len(warnings)})
    sys.exit(1 if problems else 0)


def cmd_backlog(path, action, rest):
    if not os.path.isfile(path):
        die(f"backlog {path} nao existe", 1)
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    if action == "pending":
        for i, l in enumerate(lines, 1):
            m = re.match(r"^- \[ \] (fix|feat): (.+)$", l)
            if m:
                print(f"{i}\t{m.group(1)}\t{m.group(2).strip()}")
        return
    if action == "mark":
        if len(rest) < 3:
            die("uso: backlog <arquivo> mark <linha> <x|?|!> <nota>")
        ln, mark, note = int(rest[0]), rest[1], " ".join(rest[2:])
        if mark not in ("x", "?", "!"):
            die("marca deve ser x, ? ou !")
        if not (1 <= ln <= len(lines)) or not lines[ln - 1].startswith("- [ ] "):
            die(f"linha {ln} nao e um item pendente", 1)
        lines[ln - 1] = f"- [{mark}] " + lines[ln - 1][6:] + f" ({note})"
        with _Guard():
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines))
        print(lines[ln - 1])
        return
    die("acoes: pending | mark")


def _append_jsonl(filename, record):
    p = os.path.join(state_dir(), filename)
    record = {"ts": _now(), **record}
    with open(p, "a", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        fcntl.flock(fh, fcntl.LOCK_UN)
    return p


def _read_jsonl(filename):
    p = os.path.join(state_dir(), filename)
    if not os.path.isfile(p):
        return []
    out = []
    with open(p, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def cmd_papercut(n, pairs):
    kv = parse_kv(pairs)
    for req in ("skill", "what_tried", "expected", "actual"):
        if not kv.get(req):
            die(f"papercut: campo obrigatorio '{req}' ausente")
    rec = {
        "issue": int(n) if str(n).isdigit() else 0,
        "skill": kv["skill"],
        "what_tried": kv["what_tried"],
        "expected": kv["expected"],
        "actual": kv["actual"],
        "suggested_fix": kv.get("suggested_fix", ""),
        "workaround": kv.get("workaround", ""),
        "stage": kv.get("stage", ""),
        "severity": kv.get("severity", "friction"),
    }
    p = _append_jsonl("papercuts.jsonl", rec)
    print(f"PAPERCUT:OK {p}")


def cmd_papercuts(args):
    skill_f = _opt(args, "--skill")
    sev_f = _opt(args, "--severity")
    last_n = int(_opt(args, "--last", "0") or 0)
    rows = _read_jsonl("papercuts.jsonl")
    if skill_f:
        rows = [r for r in rows if skill_f in r.get("skill", "")]
    if sev_f:
        rows = [r for r in rows if r.get("severity") == sev_f]
    if last_n > 0:
        rows = rows[-last_n:]
    if not rows:
        print("(nenhum papercut)")
        return
    for r in rows:
        iss = f"#{r['issue']}" if r.get("issue") else "-"
        print(f"[{r.get('ts', '?')}] {r.get('severity', '?'):<8} {iss:<6} {r.get('skill', '?')}: {r.get('what_tried', '')[:60]} -> {r.get('actual', '')[:60]}")


def cmd_metric(n, stage, pairs):
    kv = parse_kv(pairs)
    rec = {"issue": int(n) if str(n).isdigit() else 0, "stage": stage}
    for k in ("tokens", "cost", "latency", "tool_calls", "tool_errors"):
        if k in kv:
            try:
                rec[k] = float(kv[k]) if k in ("cost", "latency") else int(kv[k])
            except ValueError:
                rec[k] = kv[k]
    p = _append_jsonl("metrics.jsonl", rec)
    print(f"METRIC:OK {stage} #{rec['issue']} -> {p}")


def cmd_report(args):
    skill_f = _opt(args, "--skill")
    last_n = int(_opt(args, "--last", "0") or 0)
    rows = _read_jsonl("metrics.jsonl")
    if skill_f:
        rows = [r for r in rows if r.get("stage") == skill_f]
    if last_n > 0:
        rows = rows[-last_n:]
    if not rows:
        print("(nenhuma metrica registrada)")
        return
    by_stage = {}
    for r in rows:
        st = r.get("stage", "?")
        agg = by_stage.setdefault(st, {"count": 0, "tokens": 0, "cost": 0.0, "latency": 0.0, "tool_calls": 0, "tool_errors": 0})
        agg["count"] += 1
        agg["tokens"] += int(r.get("tokens") or 0)
        agg["cost"] += float(r.get("cost") or 0.0)
        agg["latency"] += float(r.get("latency") or 0.0)
        agg["tool_calls"] += int(r.get("tool_calls") or 0)
        agg["tool_errors"] += int(r.get("tool_errors") or 0)
    print(f"{'stage':<14} {'runs':>5} {'tokens':>10} {'cost($)':>9} {'lat(s)':>8} {'calls':>7} {'errs':>6}")
    for st, a in sorted(by_stage.items()):
        print(f"{st:<14} {a['count']:>5} {a['tokens']:>10} {a['cost']:>9.4f} {a['latency']:>8.1f} {a['tool_calls']:>7} {a['tool_errors']:>6}")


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
