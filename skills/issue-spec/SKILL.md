---
name: issue-spec
description: Format and quality rules for writing an issue an agent resolves autonomously. Use in /create-issue. Ensures a precise map (path+line, types, conflicts) without dictating implementation.
---

# Writing an agent-resolvable issue

The issue body is the ONLY spec the implementer gets — there is no separate
implementer comment. It carries the MAP (where, what, integration order) but
not design choices: architecture judgment stays with /fix-issue.

## Format

```
Origin: <PR/issue/context, if any>
Investigated at: <short SHA of HEAD during the investigation>

## Problem
<what is wrong/missing today, with exact paths>
<fields/data left out, by name, and where the type comes from>

## Map
- <path:line> — <symbol/function> — <why it is the entry point>
- Types: <TypeX (path:line)> consumed at <path:line>, <path:line>
- Mirror: <existing analogous pattern to follow, with path>

## Scope
- <what to do>
- <explicit do/don't: what NOT to reuse/break, and WHY>

## Open decisions (stop and ask the user before implementing)
- <points where the agent has judgment freedom>
  Recommended resolution: <your pick, stated concretely — lets --auto proceed>
- <real conflict to evaluate, e.g. rowClick vs expand>
(omit the whole section if there is no genuine decision)

## Implementer notes
- Checklist: <ordered list of files to change, outermost dependency →
  innermost; each item names the symbol touched and the one-line change>
- Edge cases: <trigger condition → failure mode → required guard, one per line>
(omit for trivial issues)

## How to verify
- <test command to run, or "no test: verify manually by doing X">
- <convention to mirror, if a similar pattern exists>

## Success criteria
- [ ] <observable result 1>
- [ ] <observable result 2>
```

## Quality rules

- **Vague paths are failure #1.** Every code reference has a real path+line
  behind it. Confirm the line exists — do not guess ranges.
- **Types with full origin:** where defined, where consumed, what is missing.
- **Real conflicts become "Open decisions"**, not closed scope. Hunt for them.
- **Do not invent.** If you did not find it in the codebase, say so.
- **Success criteria are behavioral and checkable**, not "do X".
- **Do not dictate design:** the Implementer notes checklist fixes the
  integration ORDER, never the architecture choice — that stays with /fix-issue.
- **Proportionality:** trivial issue (one symbol, obvious change) → Problem +
  Map + Success criteria are enough; omit the rest. Never pad a section to
  fill the template — an invented edge case dilutes the real ones.