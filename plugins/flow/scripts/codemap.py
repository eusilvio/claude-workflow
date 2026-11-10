#!/usr/bin/env python3
"""codemap - code index with line numbers that never goes stale.

Two layers, merged at query time:

- symbols: exported functions, classes, types, consts, HTTP routes, DB tables
  and file routes, with their line numbers. Extracted mechanically and cached
  per file by mtime+size; every query re-extracts only the files that changed,
  so a line number is never older than the file on disk.
- purpose: the one-line "what this file does" from the repo's own file-map
  docs (markdown table rows "| `path` | purpose |"), when the repo has them.

Usage (run anywhere inside the repo or one of its worktrees):

  codemap.py find <term> [term ...] [--limit N]   symbols/files matching ALL terms
  codemap.py file <path>                          outline of one file
  codemap.py check [--changed [BASE]]             file-map rows missing or orphaned
  codemap.py stats                                index and map coverage

Cache: <git-dir>/flow-codemap.json (per worktree, never committed).
"""
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict

SRC_EXT = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".go", ".rs", ".vue", ".svelte"}
SKIP_DIRS = ("node_modules/", "dist/", "build/", ".next/", "coverage/", ".turbo/", ".expo/",
             "vendor/", "__pycache__/", ".venv/", "venv/", "target/")
CACHE_VERSION = 3

ID = r"[A-Za-z_$][\w$]*"
HTTP = r"(get|post|put|patch|delete|head|options)"
PATTERNS = {
    "js": [
        (re.compile(rf"^\s*export\s+(?:default\s+)?(?:async\s+)?function\*?\s+({ID})"), "fn"),
        (re.compile(rf"^\s*export\s+(?:default\s+)?(?:abstract\s+)?class\s+({ID})"), "class"),
        (re.compile(rf"^\s*export\s+(?:declare\s+)?(?:interface|type)\s+({ID})"), "type"),
        (re.compile(rf"^\s*export\s+(?:declare\s+)?(?:const\s+)?enum\s+({ID})"), "enum"),
        (re.compile(rf"^\s*export\s+(?:declare\s+)?(?:const|let|var)\s+({ID})"), "const"),
        (re.compile(rf"^(?:async\s+)?function\*?\s+({ID})"), "fn"),
        (re.compile(rf"^(?:const|let)\s+({ID})\s*=\s*(?:async\s*)?(?:\([^)]*\)|{ID})\s*=>"), "fn"),
    ],
    "py": [
        (re.compile(r"^(?:async\s+)?def\s+(\w+)"), "fn"),
        (re.compile(r"^class\s+(\w+)"), "class"),
        (re.compile(r"^\s{4}(?:async\s+)?def\s+(\w+)"), "method"),
    ],
    "go": [
        (re.compile(r"^func\s+(?:\([^)]*\)\s*)?(\w+)"), "fn"),
        (re.compile(r"^type\s+(\w+)"), "type"),
    ],
    "rs": [
        (re.compile(r"^\s*pub(?:\([^)]*\))?\s+(?:async\s+)?fn\s+(\w+)"), "fn"),
        (re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:struct|enum|trait)\s+(\w+)"), "type"),
    ],
}
# kinds whose "name" is built from two groups (method + path)
ROUTE_JS = re.compile(rf"\b{ID}\.{HTTP}\(\s*['\"`](/[^'\"`]*)['\"`]")
ROUTE_PY = re.compile(rf"@\w+\.{HTTP}\(\s*['\"](/[^'\"]*)['\"]")
TABLE = re.compile(r"\b(?:pgTable|mysqlTable|sqliteTable)\(\s*['\"](\w+)['\"]")
TABLE_OPEN = re.compile(r"\b(?:pgTable|mysqlTable|sqliteTable)\(\s*$")
TABLE_NAME = re.compile(r"^\s*['\"](\w+)['\"]")
FILE_ROUTE = re.compile(r"\bcreate(?:File|LazyFile)Route\(\s*['\"]([^'\"]+)['\"]")
MAP_ROW = re.compile(r"^\|\s*`?([^`|]+?)`?\s*\|\s*(.*?)\s*\|")


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout


def repo_root():
    try:
        return git("rev-parse", "--show-toplevel").strip()
    except Exception:
        sys.exit("codemap: not inside a git repository")


def lang(path):
    ext = os.path.splitext(path)[1]
    if ext == ".py":
        return "py"
    if ext == ".go":
        return "go"
    if ext == ".rs":
        return "rs"
    return "js"


def is_source(path):
    return os.path.splitext(path)[1] in SRC_EXT and not any(f"/{d}" in f"/{path}" for d in SKIP_DIRS)


def is_test_or_generated(path):
    base = os.path.basename(path)
    return (".test." in base or ".spec." in base or "__tests__/" in path or base.endswith(".d.ts")
            or ".gen." in base or base.startswith("test_") or "/tests/" in f"/{path}")


def extract(abspath, path):
    try:
        with open(abspath, encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
    except OSError:
        return []
    out, seen = [], set()
    pats = PATTERNS[lang(path)]
    for n, line in enumerate(lines, 1):
        if len(line) > 400:
            continue
        for rx, kind in pats:
            m = rx.match(line)
            if m:
                key = (m.group(1), kind)
                if key not in seen:
                    seen.add(key)
                    out.append([n, kind, m.group(1)])
                break
        if lang(path) == "py":
            m = ROUTE_PY.search(line)
        else:
            m = ROUTE_JS.search(line)
        if m:
            out.append([n, "route", f"{m.group(1).upper()} {m.group(2)}"])
        m = TABLE.search(line)
        if not m and TABLE_OPEN.search(line) and n < len(lines):
            m = TABLE_NAME.match(lines[n])  # pgTable(\n  'name', ...
        if m:
            out.append([n, "table", m.group(1)])
        m = FILE_ROUTE.search(line)
        if m:
            out.append([n, "page", m.group(1)])
    return out


def list_files(root):
    raw = git("ls-files", "-co", "--exclude-standard", "-z", cwd=root)
    return [p for p in raw.split("\0") if p]


def load_index(root):
    git_dir = git("rev-parse", "--absolute-git-dir", cwd=root).strip()
    cache_path = os.path.join(git_dir, "flow-codemap.json")
    try:
        with open(cache_path, encoding="utf-8") as fh:
            cache = json.load(fh)
        if cache.get("v") != CACHE_VERSION:
            cache = {}
    except Exception:
        cache = {}
    files = cache.get("files", {})
    all_files = list_files(root)
    sources = [p for p in all_files if is_source(p)]
    fresh, changed = {}, 0
    for p in sources:
        ap = os.path.join(root, p)
        try:
            st = os.stat(ap)
        except OSError:
            continue
        sig = [int(st.st_mtime), st.st_size]
        entry = files.get(p)
        if entry and entry["sig"] == sig:
            fresh[p] = entry
        else:
            fresh[p] = {"sig": sig, "sym": extract(ap, p)}
            changed += 1
    if changed or len(fresh) != len(files):
        tmp = cache_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"v": CACHE_VERSION, "files": fresh}, fh, separators=(",", ":"))
        os.replace(tmp, cache_path)
    return fresh, all_files


def load_maps(root, all_files):
    """Rows of the repo's file-map docs, resolved to repo paths."""
    tracked = set(all_files)
    by_suffix = defaultdict(list)
    for p in all_files:
        parts = p.split("/")
        for i in range(len(parts)):
            by_suffix["/".join(parts[i:])].append(p)
    # file maps live in docs/; notes (docs/memory) and changelogs also use path tables, skip them
    md_files = [p for p in all_files if p.endswith(".md") and (p.startswith("docs/") or "/" not in p)
                and not p.startswith("docs/memory/") and "changelog" not in p.lower()]
    maps = []  # (md_file, rows=[(row_path, purpose, resolved or None, candidates)])
    for md in md_files:
        try:
            with open(os.path.join(root, md), encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        rows = []
        for line in text.splitlines():
            m = MAP_ROW.match(line)
            if not m:
                continue
            row, purpose = m.group(1).strip(), m.group(2).strip()
            if "/" not in row or not os.path.splitext(row)[1] or " " in row:
                continue
            row = row.lstrip("./")
            cands = [row] if row in tracked else by_suffix.get(row, [])
            rows.append([row, purpose, cands[0] if len(cands) == 1 else None, cands])
        if len(rows) >= 5:
            maps.append((md, rows))
    # second pass: disambiguate with the map's dominant root
    for md, rows in maps:
        roots = Counter(r[2][: len(r[2]) - len(r[0])] for r in rows if r[2])
        root_pref = roots.most_common(1)[0][0] if roots else ""
        for r in rows:
            if r[2] is None and r[3]:
                pick = [c for c in r[3] if c == root_pref + r[0]]
                r[2] = pick[0] if pick else None
    return maps


def purposes(maps):
    out = {}
    # biggest map wins when two docs describe the same file
    for _, rows in sorted(maps, key=lambda m: len(m[1])):
        for row, purpose, resolved, _ in rows:
            if resolved and purpose:
                out[resolved] = purpose
    return out


def short(text, n=90):
    text = re.sub(r"\s+", " ", text)
    return text if len(text) <= n else text[: n - 1] + "…"


def cmd_find(root, terms, limit):
    files, all_files = load_index(root)
    purp = purposes(load_maps(root, all_files))
    terms = [t.lower() for t in terms]
    hits = []
    for path, entry in files.items():
        lp, pu = path.lower(), purp.get(path, "").lower()
        file_ctx = lp + " " + pu
        # file-level hit
        if all(t in file_ctx for t in terms):
            score = sum(15 if t in lp else 10 for t in terms) + (5 if not is_test_or_generated(path) else 0)
            hits.append((score, path, 0, "file", "", purp.get(path, "")))
        for line, kind, name in entry["sym"]:
            ln = name.lower()
            score = 0
            ok = True
            for t in terms:
                if ln == t:
                    score += 100
                elif ln.startswith(t):
                    score += 60
                elif t in ln:
                    score += 40
                elif t in file_ctx:
                    score += 8
                else:
                    ok = False
                    break
            if ok and score >= 40:
                score += {"route": 6, "table": 6, "page": 5, "class": 3, "fn": 2}.get(kind, 0)
                if is_test_or_generated(path):
                    score -= 30
                hits.append((score, path, line, kind, name, purp.get(path, "")))
    hits.sort(key=lambda h: (-h[0], h[1], h[2]))
    if not hits:
        print(f"no match for: {' '.join(terms)}  ({len(files)} files indexed)")
        return 1
    for score, path, line, kind, name, purpose in hits[:limit]:
        loc = f"{path}:{line}" if line else path
        tail = f"  · {short(purpose)}" if purpose else ""
        label = f"{kind:6} {name}" if name else f"{kind:6}"
        print(f"{loc}  {label}{tail}")
    if len(hits) > limit:
        print(f"... {len(hits) - limit} more (narrow the terms or raise --limit)")
    return 0


def cmd_file(root, path):
    files, all_files = load_index(root)
    rel = os.path.relpath(os.path.abspath(path), root) if os.path.exists(path) else path
    if rel not in files:
        cands = [p for p in files if p.endswith(rel)]
        if len(cands) != 1:
            print(f"codemap: {path}: {'ambiguous: ' + ', '.join(cands[:5]) if cands else 'not indexed'}")
            return 1
        rel = cands[0]
    purp = purposes(load_maps(root, all_files)).get(rel)
    print(rel + (f"  · {purp}" if purp else ""))
    for line, kind, name in files[rel]["sym"]:
        print(f"  {line:>5}  {kind:6} {name}")
    return 0


def changed_files(root, base):
    if not base:
        try:
            base = git("symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD", cwd=root).strip()
        except Exception:
            base = "origin/main"
    elif not base.startswith("origin/"):
        base = f"origin/{base}"
    added, removed = set(), set()
    for spec in (f"{base}...HEAD",):
        out = git("diff", "--name-status", "-M", spec, cwd=root)
        for line in out.splitlines():
            parts = line.split("\t")
            st = parts[0]
            if st.startswith("R"):
                removed.add(parts[1]); added.add(parts[2])
            elif st == "D":
                removed.add(parts[1])
            elif st in ("A", "M", "C"):
                added.add(parts[-1])
    for line in git("status", "--porcelain", cwd=root).splitlines():
        st, p = line[:2], line[3:]
        if " -> " in p:
            old, new = p.split(" -> ", 1)
            removed.add(old); added.add(new)
        elif "D" in st:
            removed.add(p)
        else:
            added.add(p)
    return added, removed, base


def cmd_check(root, changed, base):
    _, all_files = load_index(root)
    maps = load_maps(root, all_files)
    if not maps:
        print("codemap check: no file-map docs found (markdown rows \"| `path` | purpose |\" under docs/)")
        return 0
    added = removed = None
    if changed:
        added, removed, base = changed_files(root, base)
    problems = 0
    covered_by_dir = defaultdict(set)
    mapped = set()
    for md, rows in maps:
        for row, _, resolved, _ in rows:
            if resolved:
                mapped.add(resolved)
                top = resolved[: len(resolved) - len(row)] + row.split("/")[0] + "/"
                covered_by_dir[top].add(md)
    orphans = []
    for md, rows in maps:
        for row, _, resolved, cands in rows:
            if resolved:
                continue
            if changed and not any(r.endswith(row) for r in removed):
                continue
            orphans.append((md, row, "ambiguous" if cands else "file not found"))
    missing = []
    for p in all_files:
        if p in mapped or not is_source(p) or is_test_or_generated(p):
            continue
        if changed and p not in added:
            continue
        docs = next((mds for d, mds in covered_by_dir.items() if p.startswith(d)), None)
        if docs and os.path.exists(os.path.join(root, p)):
            missing.append((p, sorted(docs)))
    scope = f"changed vs {base}" if changed else "whole repo"
    for md, row, why in orphans:
        print(f"ORPHAN   {md}: `{row}` ({why}) - fix the path or delete the row")
        problems += 1
    for p, docs in missing:
        print(f"MISSING  {p} - add a row to {' or '.join(docs)}")
        problems += 1
    total_rows = sum(len(r) for _, r in maps)
    print(f"codemap check ({scope}): {len(maps)} map docs, {total_rows} rows, "
          f"{len(orphans)} orphan, {len(missing)} missing")
    return 1 if problems else 0


def cmd_stats(root):
    files, all_files = load_index(root)
    maps = load_maps(root, all_files)
    nsym = sum(len(e["sym"]) for e in files.values())
    kinds = Counter(k for e in files.values() for _, k, _ in e["sym"])
    print(f"{len(files)} source files, {nsym} symbols ({', '.join(f'{k} {v}' for k, v in kinds.most_common())})")
    for md, rows in maps:
        ok = sum(1 for r in rows if r[2])
        print(f"map {md}: {len(rows)} rows, {ok} resolved")
    if not maps:
        print("no file-map docs found")
    return 0


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    root = repo_root()
    cmd, rest = argv[0], argv[1:]
    if cmd == "find":
        limit = 30
        if "--limit" in rest:
            i = rest.index("--limit")
            limit = int(rest[i + 1])
            rest = rest[:i] + rest[i + 2:]
        if not rest:
            sys.exit("usage: codemap.py find <term> [term ...]")
        return cmd_find(root, rest, limit)
    if cmd == "file" and rest:
        return cmd_file(root, rest[0])
    if cmd == "check":
        changed = "--changed" in rest
        base = None
        if changed:
            i = rest.index("--changed")
            base = rest[i + 1] if i + 1 < len(rest) and not rest[i + 1].startswith("-") else None
        return cmd_check(root, changed, base)
    if cmd == "stats":
        return cmd_stats(root)
    print(__doc__.strip())
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
