---
description: Read an issue and implement it. Recommends manual verification - never auto-runs tests (except lint/typecheck in --auto mode).
argument-hint: <issue-number> [--auto]
allowed-tools: Bash(gh:*), Bash(git:*), Bash(npm:*), Bash(npx:*), Bash(bun:*), Read, Edit, Write, Grep, Glob
model: claude-sonnet-4-6
disable-model-invocation: true
---

Arguments: $ARGUMENTS

Parse the arguments: the first token is the issue number - call it **N** and
use it everywhere below. If the arguments contain `--auto`, you are in
**AUTONOMOUS MODE**: no user is watching, you cannot ask questions. Autonomous
mode changes steps 2 and 5 as described there; everything else is identical.

Resolve GitHub issue: #N

## Speed rules (every step)

- PARALLEL BY DEFAULT: batch ALL independent tool calls in one message.
- Never re-read a file already read this session. CLAUDE.md is in context;
  do not re-read it.
- Independent Edits to different files go in the same message.

## 1. Read the issue

In ONE parallel message run BOTH:
```
gh repo view --json nameWithOwner -q .nameWithOwner
gh issue view N --json number,title,body,labels,comments,assignees
```
(`gh issue view` resolves the repo from the cwd; keep the first result as
REPO for later `gh issue comment` calls.)

Never use `gh issue view` without `--json` fields - the default query fetches
`projectCards` (deprecated, exits 1).

**Focuss sync (if available):** if Focuss MCP tools are available in this
session, find the task matching issue N and `start_task` it (status →
in_progress). No Focuss tools or no matching task: skip silently - never
block the flow on this.

**Spec source:**
The issue body IS the contract - including its `## Implementer notes` section
(integration checklist, edge cases) when present.
**Legacy issues:** scan the `comments` array for comments whose body starts
with `## Implementer Prompt`. If found, output exactly: "🎉 Implementer Prompt
found - using as primary spec." and treat it as the contract, overriding the
body wherever they conflict. If SEVERAL exist, the most recent wins.

Then, in ONE parallel message: Read EVERY file the issue cites (resolve paths
via the File Map in CLAUDE.md; do not grep blindly) AND, if the body has an
`Investigated at: <sha>` line, run the drift check in the same batch:
`git diff <sha>..HEAD --stat -- <cited paths>`. Any cited file that changed
since the investigation: the current code is the truth, the issue is the
intent. Without the stamp, still confirm the code matches the issue; if it
drifted, flag it before implementing.

**Sanity check the spec:** the issue was written by another agent - do not
trust it blindly. If a cited symbol does not exist, a claimed pattern is not
there, or the proposed approach contradicts what the code actually does,
STOP and flag the mismatch (in `--auto`: comment on the issue and end with
`PIPELINE:SKIPPED spec-mismatch`).

## 2. Open decisions - MANDATORY GATE

If the issue body contains an "## Open decisions" section (even one item),
STOP here. Do NOT implement anything yet.

**Interactive mode (default):** present each item as an enumerated option
with your recommendation, then ask the user to choose. Resume step 3 only
after the user explicitly resolves every item. Skipping this gate is
forbidden regardless of how obvious the choice seems.

**Autonomous mode (`--auto`):** you cannot ask. Resolve like this:
1. If every item carries a `Recommended resolution:` line in the body (or,
   on legacy issues, the Implementer Prompt records a resolution for every
   item), adopt those resolutions and proceed to step 3.
2. If any item lacks a recorded resolution, do NOT implement. Post a comment
   listing each unresolved item with your recommended option
   (`gh issue comment N -R $REPO --body "..."`), end with the exact line
   `PIPELINE:SKIPPED open-decisions` and stop. The user resolves and reruns
   `/fix-issue N` interactively.

## 3. Implement

Implement inline. Mirror existing patterns - find the closest analogue and
follow the same flow, error handling, and naming. Do not invent new patterns
or abstractions. Respect the issue's scope and do/don't list. Commands and
conventions are in CLAUDE.md (already in context - do not re-read it).

## 4. Self-review the diff - MANDATORY

Before anything else, run `git diff` and re-read the FULL diff with fresh
eyes against the issue's success criteria. Check for:
- Logic errors, wrong conditions, missed edge cases from the issue's list
- Orphans created by the change (unused imports, vars, functions) - remove
- Scope creep - every changed line must trace to the issue; revert extras
- Pattern violations vs the analogue you mirrored

Fix what you find, then diff again until clean. This is the last line of
defense before the PR - do not skip it because the change "looks simple".

## 5. Verify - recommend, do NOT run

**Autonomous mode exception:** in `--auto` mode there is no user to catch a
broken build before the PR, so run the repo's fast static check (lint +
typecheck - detect from CLAUDE.md/package.json) before committing. Fix what
it reports. Still do NOT run the test suite. If the check cannot be made to
pass, end with the exact line `PIPELINE:FAILED check` and do not open the PR.

Interactive mode: do NOT run tests, typecheck or lint automatically - that
burns tokens. Tell the user the exact commands to run manually (from
`package.json` / CLAUDE.md) and list the issue's success criteria to check.

When the change is testable through a UI or running app, also tell the user
**where to go to test it**:
- The route/URL of the affected page (e.g. `http://localhost:5173/agenda`).
- The **absolute path** of each file changed.

Put this same "where to test" info in the PR body alongside the success
criteria - not just in the chat output.

## 6. Comment decisions on the issue

Before opening the PR, post a comment explaining non-obvious implementation
decisions (`gh issue comment N -R $REPO --body "..."`). Include only what is
not self-evident from the diff:
- Why an approach was chosen over alternatives considered
- Tradeoffs accepted (e.g. performance vs simplicity)
- Constraints discovered mid-implementation that shaped the solution
- Anything a future reader would wonder "why didn't they just..."

Skip if implementation followed the issue exactly with no forks.

## 7. Deliver

Follow the `pr-delivery` skill: commit in the repo's style, create a branch,
open the PR with `Closes #N`. Do not close the issue by hand.

The final response MUST contain the line `PR: <pr-url>` (the pr-delivery
skill already prints it) - in autonomous mode the pipeline parses that line.
