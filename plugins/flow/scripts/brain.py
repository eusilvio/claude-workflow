#!/usr/bin/env python3
"""brain - the repo's distilled memory: one idea per note, a short index,
anchors to the code each note describes, and a check that flags notes the
code has moved past.

Layout (default docs/brain/, override with FLOW_BRAIN_DIR):

  INDEX.md               one line per note - the only file read every time
  domain/<slug>.md       business rules and glossary
  decisions/<slug>.md    why X and not Y
  lessons/<slug>.md      mistakes that already cost something
  qa-playbook.md         QA setup + test traps (maintained by flow:qa)

Usage (anywhere inside the repo or a worktree):

  brain.py init                    scaffold the layout (idempotent)
  brain.py find <term> [term ...]  notes matching ALL terms, best first
  brain.py check [--changed [BASE]]
      - INDEX lines without a note, notes missing from INDEX
      - broken [[links]]
      - anchors that no longer exist
      - anchors changed after the note's `updated` date (possibly stale)
      --changed: only notes anchored to files this branch touches
"""
import datetime as dt
import os
import re
import subprocess
import sys

TYPES = ("domain", "decisions", "lessons")
FM = re.compile(r"^---\n(.*?)\n---\n?(.*)$", re.S)
LINK = re.compile(r"\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]")
INDEX_LINE = re.compile(r"\]\(([^)]+\.md)\)")

INDEX_TEMPLATE = """# Brain

Memória destilada deste repo. Uma linha por nota: leia este índice antes de
investigar e abra só as notas que importam para a tarefa. Formato e regras:
skill `flow:brain`.

## Domínio

## Decisões

## Lições

## QA

- [QA playbook](qa-playbook.md) - setup de QA e armadilhas de teste (mantido pelo flow:qa)
"""


def git(*args, root=None, check=True):
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(r.stderr.strip())
    return r.stdout


def repo_root():
    try:
        return git("rev-parse", "--show-toplevel").strip()
    except Exception:
        sys.exit("brain: not inside a git repository")


def brain_dir(root):
    return os.path.join(root, os.environ.get("FLOW_BRAIN_DIR", "docs/brain"))


def parse(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    m = FM.match(text)
    meta, body = {}, text
    if m:
        body = m.group(2)
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    anchors = meta.get("anchors", "").strip("[] ")
    meta["anchors"] = [a.strip().strip("'\"") for a in anchors.split(",") if a.strip()]
    return meta, body


def notes(bdir):
    out = []
    for t in TYPES:
        d = os.path.join(bdir, t)
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                if f.endswith(".md"):
                    out.append(os.path.join(t, f))
    return out


def cmd_init(root):
    bdir = brain_dir(root)
    created = []
    for t in TYPES:
        d = os.path.join(bdir, t)
        if not os.path.isdir(d):
            os.makedirs(d)
            open(os.path.join(d, ".gitkeep"), "w").close()
            created.append(os.path.relpath(d, root) + "/")
    idx = os.path.join(bdir, "INDEX.md")
    if not os.path.exists(idx):
        with open(idx, "w", encoding="utf-8") as fh:
            fh.write(INDEX_TEMPLATE)
        created.append(os.path.relpath(idx, root))
    rel = os.path.relpath(idx, root)
    print("created: " + (", ".join(created) if created else "nothing (already there)"))
    print(f"\nAdd this line near the top of CLAUDE.md so every session finds it:\n\n"
          f"> Brain (memória destilada do repo): [{rel}]({rel}) - leia o índice antes de investigar.")
    return 0


def cmd_find(root, terms):
    bdir = brain_dir(root)
    terms = [t.lower() for t in terms]
    hits = []
    for rel in notes(bdir) + (["qa-playbook.md"] if os.path.exists(os.path.join(bdir, "qa-playbook.md")) else []):
        meta, body = parse(os.path.join(bdir, rel))
        title = os.path.splitext(os.path.basename(rel))[0].replace("-", " ")
        hay_title = (title + " " + meta.get("title", "")).lower()
        hay = (hay_title + " " + body + " " + " ".join(meta["anchors"])).lower()
        if all(t in hay for t in terms):
            score = sum(10 if t in hay_title else 1 + hay.count(t) // 3 for t in terms)
            first = next((l.strip() for l in body.splitlines() if l.strip() and not l.startswith("#")), "")
            hits.append((score, rel, first[:110]))
    hits.sort(key=lambda h: (-h[0], h[1]))
    if not hits:
        print(f"no note matches: {' '.join(terms)}")
        return 1
    for _, rel, first in hits[:20]:
        print(f"{os.path.relpath(os.path.join(bdir, rel), root)}  · {first}")
    return 0


def changed_set(root, base):
    if not base:
        base = git("symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD", root=root, check=False).strip() or "origin/main"
    elif not base.startswith("origin/"):
        base = "origin/" + base
    files = set(git("diff", "--name-only", f"{base}...HEAD", root=root, check=False).split())
    for line in git("status", "--porcelain", root=root).splitlines():
        files.add(line[3:].split(" -> ")[-1])
    return files, base


def commits_since(root, path, date):
    out = git("log", "--format=%h %ad %s", "--date=short", f"--since={date}", "--", path, root=root, check=False)
    return [l for l in out.splitlines() if l.strip()]


def cmd_check(root, changed, base):
    bdir = brain_dir(root)
    if not os.path.isdir(bdir):
        print(f"brain: no {os.path.relpath(bdir, root)}/ yet (run `brain.py init`)")
        return 0
    rel_notes = notes(bdir)
    problems = 0
    scope = None
    if changed:
        scope, base = changed_set(root, base)

    idx_path = os.path.join(bdir, "INDEX.md")
    indexed = set()
    if os.path.exists(idx_path):
        with open(idx_path, encoding="utf-8") as fh:
            for target in INDEX_LINE.findall(fh.read()):
                indexed.add(os.path.normpath(target))
                # qa-playbook.md is created by flow:qa on its first round; listing it early is fine
                if not os.path.exists(os.path.join(bdir, target)) and target != "qa-playbook.md":
                    print(f"INDEX    {target} listed in INDEX.md but missing")
                    problems += 1
    else:
        print("INDEX    INDEX.md missing (run `brain.py init`)")
        problems += 1

    slugs = {os.path.splitext(os.path.basename(n))[0] for n in rel_notes} | {"qa-playbook", "INDEX"}
    today = dt.date.today().isoformat()
    for rel in rel_notes:
        meta, body = parse(os.path.join(bdir, rel))
        anchors = meta["anchors"]
        if scope is not None and not (set(anchors) & scope or os.path.relpath(os.path.join(bdir, rel), root) in scope):
            continue
        if os.path.normpath(rel) not in indexed:
            print(f"UNLISTED {rel} - add one line to INDEX.md")
            problems += 1
        for missing in [l for l in LINK.findall(body) if l.strip() not in slugs]:
            print(f"LINK     {rel}: [[{missing}]] points to no note")
            problems += 1
        for field in ("type", "source", "updated"):
            if not meta.get(field):
                print(f"META     {rel}: frontmatter without `{field}`")
                problems += 1
        updated = meta.get("updated") or "1970-01-01"
        for a in anchors:
            if not os.path.exists(os.path.join(root, a)):
                print(f"ANCHOR   {rel}: `{a}` no longer exists - fix the anchor or retire the note")
                problems += 1
                continue
            later = commits_since(root, a, (dt.date.fromisoformat(updated) + dt.timedelta(days=1)).isoformat()) \
                if re.match(r"\d{4}-\d{2}-\d{2}$", updated) and updated < today else []
            in_diff = scope is not None and a in scope
            if later or in_diff:
                why = f"{len(later)} commit(s) since {updated}" if later else "changed in this branch"
                print(f"STALE?   {rel}: `{a}` {why} - reread the note against the code; bump `updated` if still true")
                problems += 1
    where = f"changed vs {base}" if changed else "all notes"
    print(f"brain check ({where}): {len(rel_notes)} notes, {problems} to look at")
    return 1 if problems else 0


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    root = repo_root()
    cmd, rest = argv[0], argv[1:]
    if cmd == "init":
        return cmd_init(root)
    if cmd == "find" and rest:
        return cmd_find(root, rest)
    if cmd == "check":
        changed = "--changed" in rest
        base = None
        if changed:
            i = rest.index("--changed")
            base = rest[i + 1] if i + 1 < len(rest) and not rest[i + 1].startswith("-") else None
        return cmd_check(root, changed, base)
    print(__doc__.strip())
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
