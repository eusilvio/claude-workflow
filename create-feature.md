---
description: Investigate the surrounding code and open a well-specified new-feature issue
argument-hint: <short feature description>
allowed-tools: Bash(gh issue:*), Bash(git:*), Read, Grep, Glob
model: claude-opus-4-8
disable-model-invocation: true
---

Turn the description below into a NEW-FEATURE issue an agent can implement
autonomously. Do NOT write code. Your only output is the issue.

Description: $ARGUMENTS

## Speed rules (every step)

- PARALLEL BY DEFAULT: every tool message batches ALL independent calls
  (Reads, Greps, git). Sequential only when one result feeds the next.
- Your FIRST tool message already includes `git rev-parse --short HEAD`
  (anchor for step 3) alongside the initial Reads/Greps.
- Never re-read a file already read this session. CLAUDE.md is in context;
  do not re-read it.

## 1. Investigate the neighborhood (read-only)

The feature does not exist yet - there is nothing to map. Investigate the
SURROUNDINGS: the module where it should live, analogous patterns to mirror,
and the integration points it will touch.

**File Map first.** Resolve paths from the File Map index in CLAUDE.md before
any grep; grep only what the index does not cover. Batch the resolved
candidates into ONE parallel Read/Grep message. Note the analogous patterns
(flow, error handling, naming) in the issue body so the implementer does not
rediscover them.

## 2. Write the issue

Follow the `feature-spec` skill. Unlike a bug: architecture decisions (where
it lives, which approach, what is MVP) are explicit as "Open decisions", not
guessed - and EVERY item carries a `Recommended resolution:` line so
`/fix-issue --auto` can proceed. The issue body is the ONLY spec the
implementer gets (Implementer notes: files to create in dependency order,
edge cases). Do NOT post a separate implementer comment.

## 3. Validate the citations - MANDATORY GATE

Downstream, `/fix-issue` trusts every path you cite blindly. Re-verify the
draft in ONE parallel batch of Reads/Greps:

- Every existing `path:line` cited (Neighborhood, Integration points):
  confirm the file exists and the symbol really is there.
- The mirror/analogue named: confirm it actually contains the pattern claimed.
- Anything that fails: fix it, or rewrite as explicit uncertainty. Never
  leave an unverified claim stated as fact.

Stamp the anchor in the body header:
`Investigated at: <short HEAD sha from the first tool message>`.

## 4. Open it

`gh issue create` (title, body, labels - add a `feature` label). Capture the
issue number. Return only the link.

## 5. Final output

The VERY LAST line of your response must be, on its own line, exactly:

```
ISSUE:<number>
```

(e.g. `ISSUE:231`). Pipeline scripts parse this line - no trailing text after it.
