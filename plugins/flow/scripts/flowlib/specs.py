"""flowctl - specs. Parte de scripts/flowctl.py; o CLI continua sendo flowctl.py."""
import fcntl
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import flowopts  # noqa: E402

from .core import _Guard, _gh_json, _now, die, git, main_root
from .events import emit_run


SPEC_BASE = flowopts.get("spec_base")


SPEC_COMMENT_RE = re.compile(r"^<!-- flow:comment (\S+) -->$", re.M)


SPEC_FIELDS = ("number", "title", "state", "labels", "source", "created", "updated")


TRACKED_SPECS = os.path.join("docs", "flow-specs")


def specs_dir():
    """Onde moram as specs locais. Versionadas (docs/flow-specs/, vão no PR junto com o
    código, para equipes) quando esse diretório existe; senão .flow/specs/, fora do git."""
    if os.environ.get("FLOW_SPECS_DIR"):
        return os.environ["FLOW_SPECS_DIR"]
    tracked = os.path.join(main_root(), TRACKED_SPECS)
    if os.path.isdir(tracked):
        return tracked
    return os.path.join(main_root(), ".flow", "specs")


def spec_mode():
    return "local" if os.environ.get("FLOW_LOCAL_SPECS") == "1" or os.path.isdir(specs_dir()) else "github"


def spec_file(n):
    if not re.fullmatch(r"\d+", str(n)):
        die(f"numero de spec invalido: {n}")
    return os.path.join(specs_dir(), f"{n}.md")


def is_local_spec(n):
    return os.path.isfile(spec_file(n))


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
        tracked = "--tracked" in rest
        d = os.path.join(main_root(), TRACKED_SPECS) if tracked else specs_dir()
        os.makedirs(d, exist_ok=True)
        root = main_root()
        rel = os.path.relpath(d, root)
        if tracked:
            keep = os.path.join(d, ".gitkeep")
            if not os.path.exists(keep):
                open(keep, "w").close()
            print(f"SPECS: {d}\n(versionadas: commite o diretório; cada spec vai no PR junto com o código)")
            return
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
