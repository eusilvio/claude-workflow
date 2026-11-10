---
name: repo-conventions
description: How to detect and follow a repo's conventions — File Map lookup, check commands, code patterns to mirror, commit style. Use when investigating or implementing in any command of this workflow.
user-invocable: false
---

# Repo conventions

Never assume script names or patterns. Detect them in the current repo.

## File Map (check first)

If `CLAUDE.md` has a File Map — a one-line-per-file navigation index — use it to
resolve paths before grepping. It is cheaper and more accurate than scanning.
Only grep for what the map does not cover.

## Detecting check commands

1. Read `CLAUDE.md` — if it lists commands, that is the primary source.
2. Read the `scripts` in `package.json` (or `Makefile`, `pyproject`, etc. per
   stack). Look for test, lint, typecheck, and an aggregate CI target.
3. Names vary (`test`, `lint`, `check`, `typecheck`, `ci`). Do not assume —
   confirm. If a target does not exist, do not invent it.

## Code patterns to mirror

- Before writing, find the existing analogue in the codebase and mirror it
  (same flow, same error handling, same naming convention).
- Do not introduce a new pattern, lib or abstraction when an established path
  for the same problem already exists.
- Respect the repo's auto-formatter (Biome/Prettier/ESLint/etc.).

## Commit style

- Follow the history's pattern (`git log --oneline -20` to infer). If the repo
  uses Conventional Commits, follow it; otherwise mirror the dominant style.