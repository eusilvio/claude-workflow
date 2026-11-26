#!/usr/bin/env python3
"""PreToolUse(Bash): guardrails mecanicos do pipeline de issues.

1. Nunca commitar com trailer de co-autoria de IA (Co-Authored-By e variantes).
2. Em qualquer contexto, nunca force-push na branch default (--force, -f,
   --force-with-lease, --force-if-includes, flags curtas combinadas como -uf,
   ou refspec com '+', como `git push origin +main`).
3. Dentro de um subagente: nunca merge de PR (gh pr merge, gh api .../merge,
   mutation mergePullRequest), nunca push na branch default (inclusive
   `git push` sem refspec ou com HEAD estando na default) e nunca fechar
   issue, nem `flowctl.py merge`. Merge e o unico passo irreversivel do fluxo
   e pertence a sessao principal (/flow:merge, ou /flow:run --merge quando o
   usuario pediu o merge no comando).

"Branch default" = main, master e o HEAD do origin do repo do cwd.
Le o JSON do hook em stdin. Sem campo esperado -> nao interfere.
"""
import json
import re
import shlex
import subprocess
import sys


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


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if not cmd:
        return
    cwd = data.get("cwd") or None
    in_subagent = bool(data.get("agent_type") or data.get("agent_id"))

    if re.search(r"\bgit\b[^|;&]*\bcommit\b", cmd) and re.search(r"co-?authored-?by", cmd, re.I):
        deny("Commit com trailer de co-autoria de IA e proibido neste ambiente. "
             "Remova o trailer Co-Authored-By e commite de novo.")

    defaults = None
    for seg in segments(cmd):
        toks = tokens(seg.strip())
        # pula atribuicoes de env (FOO=1 git push) e 'cd x' ja foi separado
        while toks and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", toks[0]):
            toks = toks[1:]
        if not toks:
            continue

        sub = git_subcommand(toks)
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

        if in_subagent and toks[0].endswith("flowctl.py") or (in_subagent and toks[0] in ("python3", "python") and len(toks) > 1 and toks[1].endswith("flowctl.py")):
            rest = toks[1:] if toks[0].endswith("flowctl.py") else toks[2:]
            if rest[:1] == ["merge"]:
                deny("Subagente nao faz merge (flowctl merge e do orquestrador com /flow:run --merge). "
                     "Entregue ate o PR aberto e termine com a linha `PR: <url>`.")
            if rest[:2] == ["spec", "close"]:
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


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        pass
    sys.exit(0)
