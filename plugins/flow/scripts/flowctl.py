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
  flowctl.py env <N>                      FLOW_PORT_API, FLOW_PORT_WEB, FLOW_PORT_LIVE, FLOW_TMP da issue (formato KEY=valor)
  flowctl.py event <N> <type> [k=v ...]   anexa um evento do QA ao vivo em <tmp>/qa-live.jsonl (sem efeito se --realtime nao estiver ligado)
  flowctl.py event <N> --json '<obj>'     idem, com o objeto JSON inteiro

Com o escritorio ao vivo do /flow:run ligado (qa-live.py run start), init/set/done/
overlap/gate gravam sozinhos os eventos do run em <dir>/run-live.jsonl.
  flowctl.py done <N> [stage]             estado terminal (default done; ready|blocked|skipped|failed), libera slot e locks
  flowctl.py rm <N>                       apaga o estado da issue
  flowctl.py locked <recurso> [--timeout S] -- <cmd ...>
                                          roda cmd segurando o lock (fila entre issues paralelas)
  flowctl.py files <N> <path ...>         registra os arquivos que a issue toca
  flowctl.py overlap <N>                  issues ativas que tocam arquivo em comum com N (exit 1 se houver)
  flowctl.py gate <N>                     confere a issue antes de implementar (exit 1 se reprovar)
  flowctl.py playbook-dir                 diretorio das armadilhas de QA pendentes
  flowctl.py backlog <arquivo> pending    itens "- [ ] fix:|feat:" pendentes (linha<TAB>tipo<TAB>descricao)
  flowctl.py backlog <arquivo> mark <linha> <x|?|!> <nota>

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
        print(f"{'#' + str(r.get('issue')):>6}  {r.get('stage', '?'):<9} {r.get('round', 0):>3}  {ports:<9}  {tail}")


def cmd_env(n):
    data = load(n)
    if data is None or data.get("slot") is None:
        die(f"issue {n} sem slot - rode init antes", 1)
    slot = data["slot"]
    print(f"FLOW_PORT_API={PORT_BASE + slot * PORT_STEP + 1}")
    print(f"FLOW_PORT_WEB={PORT_BASE + slot * PORT_STEP + 2}")
    print(f"FLOW_PORT_LIVE={PORT_BASE + slot * PORT_STEP + 3}")
    print(f"FLOW_TMP={data['tmp']}")


LIVE_FILE = "qa-live.jsonl"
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
              "note": data.get("note", ""), "pr": data.get("pr", ""), "verdict": data.get("verdict", "")})


def cmd_event(n, args):
    """Evento do QA ao vivo. So grava quando o qa-live.py da issue esta ligado
    (marcador <tmp>/qa-live.on); sem ele e um no-op silencioso, para o QA poder
    emitir sempre sem saber se alguem esta assistindo."""
    data = load(n)
    if data is None or not data.get("tmp"):
        return
    tmp = data["tmp"]
    if not os.path.exists(os.path.join(tmp, "qa-live.on")):
        return
    if args and args[0] == "--json":
        if len(args) < 2:
            die("event --json precisa do objeto")
        try:
            ev = json.loads(args[1])
        except ValueError as e:
            die(f"JSON invalido: {e}")
        if not isinstance(ev, dict) or "type" not in ev:
            die("evento precisa ser objeto com 'type'")
    else:
        if not args:
            die("event precisa do tipo (stage|cmd|log|criterion|verdict)")
        ev = {"type": args[0]}
        for p in args[1:]:
            if "=" not in p:
                die(f"esperava chave=valor, recebi '{p}'")
            k, v = p.split("=", 1)
            ev[k] = v
    ev = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **ev}
    line = json.dumps(ev, ensure_ascii=False) + "\n"
    with open(os.path.join(tmp, LIVE_FILE), "a", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        fh.write(line)
        fcntl.flock(fh, fcntl.LOCK_UN)


def cmd_done(n, stage="done"):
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
    r = subprocess.run(["gh", "issue", "view", str(n), "--json", "body,state", "-q", "[.state,.body]|@json"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        die(f"gh issue view {n} falhou: {r.stderr.strip()}", 1)
    state, body = json.loads(r.stdout)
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
    elif cmd == "event":
        cmd_event(need(0), args[1:])
    elif cmd == "done":
        cmd_done(need(0), args[1] if len(args) > 1 else "done")
    elif cmd == "rm":
        cmd_rm(need(0))
    elif cmd == "locked":
        cmd_locked(need(0), args[1:])
    elif cmd == "files":
        cmd_files(need(0), args[1:])
    elif cmd == "overlap":
        cmd_overlap(need(0))
    elif cmd == "gate":
        cmd_gate(need(0))
    elif cmd == "playbook-dir":
        print(os.path.join(state_dir(), "playbook"))
    elif cmd == "backlog":
        cmd_backlog(need(0), need(1), args[2:])
    else:
        die(f"comando desconhecido: {cmd} (veja --help)")


if __name__ == "__main__":
    main(sys.argv[1:])
