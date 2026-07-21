---
description: Investigate the codebase and open a well-specified issue (change to existing code)
argument-hint: <short problem description>
allowed-tools: Bash(gh issue:*), Bash(git:*), Read, Grep, Glob
model: claude-opus-4-8
disable-model-invocation: true
---

Turn the description below into an issue an agent can resolve autonomously.
Do NOT write code. Your only output is the issue.

Description: $ARGUMENTS

## Speed rules (every step)

- PARALLEL BY DEFAULT: every tool message batches ALL independent calls
  (Reads, Greps, git). Sequential only when one result feeds the next.
- Your FIRST tool message already includes `git rev-parse --short HEAD`
  (anchor for step 3) alongside the initial Reads/Greps.
- Never re-read a file already read this session. CLAUDE.md is in context;
  do not re-read it.

## 1. Investigate (read-only)

Find the exact files, symbols and types involved.

**File Map first.** Resolve paths from the File Map index in CLAUDE.md before
any grep; grep only what the index does not cover. Batch the resolved
candidates into ONE parallel Read/Grep message. Mirror existing patterns:
find the closest analogue and note its flow, error handling and naming.

## 2. Write the issue

Follow the `issue-spec` skill (format + quality rules). The issue body is the
ONLY spec the implementer gets: map (path+line, types, conflicts), Implementer
notes (integration checklist, edge cases) and success criteria all live there.
Do NOT post a separate implementer comment.

## 3. Validate the citations - MANDATORY GATE

Downstream, `/fix-issue` trusts every path you cite blindly. Re-verify the
draft in ONE parallel batch of Reads/Greps:

- Every `path:line` cited: confirm the file exists and the symbol really is
  at (or near) that line. No guessed ranges.
- Every type origin: confirm the definition exists where stated.
- Anything that fails: fix it, or rewrite as explicit uncertainty
  ("not located - verify during implementation"). Never leave an unverified
  claim stated as fact.

Stamp the anchor in the body header:
`Investigated at: <short HEAD sha from the first tool message>`.

## 4. Open it

`gh issue create` (title, body, labels). Capture the issue number. Return
only the link.

## 5. Final output

The VERY LAST line of your response must be, on its own line, exactly:

```
ISSUE:<number>
```

(e.g. `ISSUE:231`). Pipeline scripts parse this line - no trailing text after it.
