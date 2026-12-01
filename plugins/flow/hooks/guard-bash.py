#!/usr/bin/env python3
"""PreToolUse(Bash): guardrails mecanicos do pipeline de issues.

1. Opcional (userConfig block_ai_coauthor, desligado por padrao): nunca commitar
   com trailer de co-autoria de IA, nem pela linha de comando nem pelo arquivo
   de `git commit -F`.
2. Em qualquer contexto, nunca force-push na branch default (--force, -f,
   --force-with-lease, --force-if-includes, flags curtas combinadas como -uf,
   ou refspec com '+', como `git push origin +main`).
3. Dentro de um subagente: nunca merge de PR (gh pr merge, gh api .../merge,
   mutation mergePullRequest), nunca push na branch default (inclusive
   `git push` sem refspec ou com HEAD estando na default) e nunca fechar
   issue, nem `flowctl.py merge`. Merge e o unico passo irreversivel do fluxo
   e pertence a sessao principal (/flow:merge, ou /flow:run --merge quando o
   usuario pediu o merge no comando).
4. Dentro de um subagente que nao e o flow:qa: nunca postar um "## QA report"
   (gh issue/pr comment, gh api .../comments, flowctl spec comment, qapart
   merge --post). O gate de merge confia nesse comentario.
5. flow:explorer e flow:log-reader sao so leitura: comando que grava, apaga,
   instala, faz rede ou mexe no git/GitHub e negado.
6. Ninguem mexe no marcador de merge autorizado (merge-auth), que so o hook
   merge-auth.py grava quando VOCE digita /flow:run --merge.

O comando e normalizado antes: caminho absoluto vira o nome (/usr/bin/gh -> gh),
prefixos env/command/exec/nohup/nice/time/sudo e atribuicoes FOO=1 caem, e
`bash -c "..."` / `sh -c` e analisado por dentro. Isto e defesa em
profundidade, nao fronteira: a protecao real do merge e a branch protection
do GitHub (o /flow:init confere).

"Branch default" = main, master e o HEAD do origin do repo do cwd.
Le o JSON do hook em stdin. Sem campo esperado -> nao interfere.
"""
import json
import os
import re
import shlex
import subprocess
import sys

HERE_OPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE_OPTS), "scripts"))
import flowopts  # noqa: E402

COAUTHOR = re.compile(r"co-?authored-?by", re.I)
QA_REPORT = re.compile(r"##\s*QA report|\*\*Verdict:")

WRAPPERS = {"env", "command", "exec", "nohup", "nice", "time", "sudo", "doas", "builtin", "stdbuf"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
READ_ONLY_AGENTS = {"explorer", "log-reader", "spec-reviewer"}
QA_AGENTS = {"qa"}
RO_ALLOWED = {"ls", "cat", "head", "tail", "wc", "grep", "rg", "find", "sort", "uniq", "cut", "tr", "awk",
              "jq", "sed", "echo", "printf", "test", "true", "pwd", "basename", "dirname", "realpath", "stat",
              "file", "diff", "tree", "cd", "codemap.py", "brain.py", "column", "nl", "xargs"}
RO_GIT = {"log", "show", "diff", "status", "grep", "ls-files", "blame", "rev-parse", "branch", "shortlog",
          "describe", "merge-base", "cat-file", "ls-tree", "worktree", "remote", "rev-list", "name-rev"}
RO_GH = {("issue", "view"), ("issue", "list"), ("pr", "view"), ("pr", "list"), ("pr", "diff"),
         ("pr", "checks"), ("run", "view"), ("run", "list"), ("repo", "view")}


def deny(reason: str) -> None:
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }))
    sys.exit(0)


def git_out(cwd, *args):
    try:
        r = subprocess.run(["git", *args], cwd=cwd or None, capture_output=True, text=True, timeout=2)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def default_branches(cwd):
    names = {"main", "master"}
    ref = git_out(cwd, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD")
    if ref.startswith("origin/"):
        names.add(ref[len("origin/"):])
    return names


def segments(cmd):
    """Quebra a linha de comando nos operadores de controle do shell."""
    return [s for s in re.split(r"&&|\|\||;|\||\n|\$\(|`", cmd) if s.strip()]


def tokens(seg):
    try:
        return shlex.split(seg, comments=False)
    except ValueError:
        return seg.split()


def strip_ref(ref):
    ref = ref.lstrip("+")
    for p in ("refs/heads/", "heads/"):
        if ref.startswith(p):
            ref = ref[len(p):]
    return ref


# opcoes do git push que consomem o argumento seguinte
PUSH_ARG_OPTS = {"--repo", "--receive-pack", "--exec", "-o", "--push-option", "--recurse-submodules"}
FORCE_LONG = {"--force", "--force-with-lease", "--force-if-includes"}


def analyze_push(toks, cwd, defaults):
    """Recebe tokens a partir de 'push'. Devolve (alvo_default, force)."""
    force = False
    positional = []
    i = 1
    while i < len(toks):
        t = toks[i]
        if t == "--":
            positional += toks[i + 1:]
            break
        if t.startswith("--"):
            if t.split("=")[0] in FORCE_LONG:
                force = True
            if t in PUSH_ARG_OPTS:
                i += 1
        elif t.startswith("-") and len(t) > 1:
            if "f" in t[1:]:
                force = True
            if t == "-o":
                i += 1
        else:
            positional.append(t)
        i += 1
    refspecs = positional[1:]  # positional[0] e o remote
    targets = set()
    current = None
    if not refspecs:
        current = git_out(cwd, "rev-parse", "--abbrev-ref", "HEAD")
        if current:
            targets.add(current)
    for rs in refspecs:
        if rs.startswith("+"):
            force = True
        src, _, dst = rs.partition(":")
        dst = dst or src
        if strip_ref(dst) in ("HEAD", "@"):
            current = current or git_out(cwd, "rev-parse", "--abbrev-ref", "HEAD")
            dst = current or dst
        targets.add(strip_ref(dst))
    return bool(targets & defaults), force


def git_subcommand(toks):
    """Indice do subcomando git, pulando opcoes globais (-C dir, -c k=v, --no-pager...)."""
    if not toks or toks[0] != "git":
        return None
    i = 1
    while i < len(toks):
        t = toks[i]
        if t in ("-C", "-c", "--git-dir", "--work-tree", "--namespace"):
            i += 2
            continue
        if t.startswith("-"):
            i += 1
            continue
        return i
    return None


def short_agent(data):
    a = (data.get("agent_type") or "").strip()
    return a.split(":", 1)[-1] if a else ""


def normalize(toks):
    """Tira atribuicoes FOO=1 e wrappers (env, command, sudo...), e reduz caminho ao nome."""
    while toks:
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", toks[0]):
            toks = toks[1:]
            continue
        if os.path.basename(toks[0]) in WRAPPERS:
            toks = toks[1:]
            # opcoes do wrapper (env -i, nice -n 5, sudo -u x, stdbuf -oL)
            while toks and toks[0].startswith("-"):
                opt = toks[0]
                toks = toks[1:]
                if opt in ("-u", "-n", "-g", "-C", "-S") and toks and not toks[0].startswith("-"):
                    toks = toks[1:]
            continue
        break
    if toks:
        toks = [os.path.basename(toks[0])] + toks[1:]
    return toks


def inner_shell(toks):
    """`bash -c "cmd"` -> "cmd"; senao None."""
    if toks and toks[0] in SHELLS:
        for i, t in enumerate(toks[1:], 1):
            if t == "-c" or (t.startswith("-") and not t.startswith("--") and "c" in t[1:]):
                return toks[i + 1] if i + 1 < len(toks) else ""
    return None


def file_text(path, cwd):
    if path == "-":
        return ""
    try:
        full = path if os.path.isabs(path) else os.path.join(cwd or os.getcwd(), path)
        with open(full, encoding="utf-8", errors="replace") as fh:
            return fh.read(200_000)
    except Exception:
        return ""


def option_values(toks, names):
    """Valores de opcoes como -F f, --file=f, --body-file f."""
    out = []
    for i, t in enumerate(toks):
        for n in names:
            if t == n and i + 1 < len(toks):
                out.append(toks[i + 1])
            elif n.startswith("--") and t.startswith(n + "="):
                out.append(t.split("=", 1)[1])
    return out


def is_ro_command(toks):
    head = toks[0]
    if head == "git":
        sub = git_subcommand(toks)
        if sub is None:
            return True
        name = toks[sub]
        rest = toks[sub + 1:]
        if name == "branch" and any(t in ("-d", "-D", "-m", "-M", "--delete", "--move", "-f", "-c", "-C") for t in rest):
            return False
        if name == "worktree" and rest[:1] != ["list"]:
            return False
        if name == "remote" and rest and rest[0] not in ("-v", "show", "get-url"):
            return False
        return name in RO_GIT
    if head == "gh":
        return tuple(toks[1:3]) in RO_GH
    if head == "sed" and any(t == "-i" or t.startswith("-i") or t == "--in-place" for t in toks[1:]):
        return False
    if head in ("find",) and any(t in ("-delete", "-exec", "-execdir", "-ok", "-fprint") for t in toks[1:]):
        return False
    fl = is_flowctl(toks)
    if fl is not None:
        return fl[:1] in (["get"], ["ls"], ["idle"], ["env"], ["dir"], ["models"]) \
            or fl[:2] in (["spec", "view"], ["spec", "body"], ["spec", "qa"], ["spec", "mode"], ["spec", "ls"])
    if head in ("python3", "python") and len(toks) > 1:
        return os.path.basename(toks[1]) in ("codemap.py", "brain.py")
    if head == "xargs":
        rest = normalize([t for t in toks[1:] if not t.startswith("-")])
        return bool(rest) and is_ro_command(rest)
    return head in RO_ALLOWED


def is_flowctl(toks):
    if toks[0] == "flowctl.py":
        return toks[1:]
    if toks[0] in ("python3", "python") and len(toks) > 1 and os.path.basename(toks[1]) == "flowctl.py":
        return toks[2:]
    return None


def check(cmd, data, cwd, depth=0):
    in_subagent = bool(data.get("agent_type") or data.get("agent_id"))
    agent = short_agent(data)

    block_coauthor = flowopts.get("block_ai_coauthor")
    if block_coauthor and COAUTHOR.search(cmd) and re.search(r"\bcommit\b", cmd):
        deny("Commit com trailer de co-autoria de IA e proibido neste ambiente. "
             "Remova o trailer Co-Authored-By e commite de novo.")
    if "merge-auth" in cmd:
        deny("O marcador de merge autorizado so e gravado pelo hook quando voce digita /flow:run --merge.")
    if agent in READ_ONLY_AGENTS and re.search(r"(^|[^0-9&<>])>{1,2}(?!&)\s*(?!/dev/null)[^\s&|;]", cmd):
        deny(f"flow:{agent} e so leitura: nada de redirecionar saida para arquivo.")

    defaults = None
    for seg in segments(cmd):
        toks = normalize(tokens(seg.strip()))
        if not toks:
            continue
        inner = inner_shell(toks)
        if inner is not None:
            if depth < 3:
                check(inner, data, cwd, depth + 1)
            continue

        fl = is_flowctl(toks)

        if in_subagent and agent not in QA_AGENTS:
            if fl is not None and fl[:1] == ["qapart"] and "merge" in fl and "--post" in fl:
                deny("So o orquestrador junta e posta o QA report (qapart merge --post).")
            body = " ".join(toks)
            for f in option_values(toks, ["-F", "--body-file", "--input", "--file"]):
                body += "\n" + file_text(f, cwd)
            posting = (toks[0] == "gh" and (tuple(toks[1:3]) in (("issue", "comment"), ("pr", "comment"), ("pr", "review"))
                                            or (len(toks) > 1 and toks[1] == "api" and "/comments" in body))) \
                or (fl is not None and fl[:2] == ["spec", "comment"])
            if posting and QA_REPORT.search(body):
                deny("So o flow:qa posta QA report. O gate de merge le esse comentario; outro estagio nao pode escreve-lo.")

        if agent in READ_ONLY_AGENTS and not is_ro_command(toks):
            deny(f"flow:{agent} e so leitura: `{toks[0]}` com esses argumentos pode alterar algo. "
                 "Leia e devolva a tabela; quem altera e quem te chamou.")

        sub = git_subcommand(toks)
        if block_coauthor and sub is not None and toks[sub] == "commit":
            for f in option_values(toks[sub:], ["-F", "--file"]):
                if COAUTHOR.search(file_text(f, cwd)):
                    deny("Commit com trailer de co-autoria de IA e proibido neste ambiente. "
                         "Remova o trailer do arquivo da mensagem e commite de novo.")

        if sub is not None and toks[sub] == "push":
            gcwd = cwd
            if "-C" in toks[:sub]:
                gcwd = toks[toks.index("-C") + 1]
            defaults = defaults or default_branches(gcwd)
            to_default, force = analyze_push(toks[sub:], gcwd, defaults)
            if to_default and force:
                deny("Force-push na branch default e proibido.")
            if in_subagent and to_default:
                deny("Subagente nao faz push na branch default. Entregue ate o PR aberto e termine com "
                     "a linha `PR: <url>`; o merge e feito pela sessao principal via /flow:merge.")

        if in_subagent and fl is not None:
            if fl[:1] == ["merge"]:
                deny("Subagente nao faz merge (flowctl merge e do orquestrador com /flow:run --merge). "
                     "Entregue ate o PR aberto e termine com a linha `PR: <url>`.")
            if fl[:2] == ["spec", "close"]:
                deny("Subagente nao encerra spec. O merge (/flow:merge ou /flow:run --merge) encerra.")

        if in_subagent and toks[0] == "gh":
            joined = " ".join(toks)
            if re.search(r"^gh\s+pr\s+merge\b", joined) \
                    or (len(toks) > 1 and toks[1] == "api" and (re.search(r"/pulls/\d+/merge\b", joined)
                                                               or re.search(r"mergePullRequest|enablePullRequestAutoMerge", joined))):
                deny("Subagente nao faz merge de PR. Entregue ate o PR aberto e termine com a linha "
                     "`PR: <url>`; o merge e feito pela sessao principal via /flow:merge.")
            if re.search(r"^gh\s+issue\s+close\b", joined) \
                    or (len(toks) > 1 and toks[1] == "api" and re.search(r"/issues/\d+\b", joined)
                        and re.search(r"state=closed|\"state\":\s*\"closed\"|closeIssue", joined)):
                deny("Subagente nao fecha issue. O PR fecha com `Closes #N` no merge, ou /flow:merge fecha.")


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if not cmd:
        return
    check(cmd, data, data.get("cwd") or None)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        pass
    sys.exit(0)
