---
description: Investigate the codebase and open a well-specified issue (change to existing code). With --agent, chains implementation + QA as background subagents in a dedicated worktree.
argument-hint: <short problem description> [--agent]
allowed-tools: Bash(gh issue:*), Bash(gh repo:*), Bash(git:*), Bash(~/.claude/scripts/wt.sh:*), Read, Grep, Glob, Task, Agent, SendMessage
disable-model-invocation: true
---

Turn the description below into an issue an agent can resolve autonomously.
Do NOT write code. Your only output is the issue.

Description: $ARGUMENTS

If the arguments contain `--agent`, strip that token from the description and
run step 6 after opening the issue.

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

A bug gets the `bug` label and a success criterion of the form "regression
test `<name>` is red at the base and green on the branch" - QA verifies that
literally (see `qa-criteria`). If the repo's CLAUDE.md asks for a lessons
file entry on bugs, list it under Implementer notes.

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

`gh issue create` (title, body, labels - the module label plus `bug` or
`enhancement`). Capture the issue number. Return only the link.

## 5. Final output

The VERY LAST line of your response must be, on its own line, exactly:

```
ISSUE:<number>
```

(e.g. `ISSUE:231`). Pipeline scripts parse this line - no trailing text after it.

## 6. Chain the implementation (`--agent` only)

You are the orchestrator of a flat two-agent loop. `agent-pipeline` owns the
mechanics (worktree, background spawn, SendMessage rounds, verdict table);
follow it to the letter. The shape:

1. `WT=$(~/.claude/scripts/wt.sh add <number> [base])` - base only when
   CLAUDE.md names one other than the repo default.
2. `Agent(subagent_type: "issue-implementer", run_in_background: true)` with
   `<number> --auto`, `WT=<path>` and the base branch. No `model` override.
   Its notification ends with `PR: <url>`.
3. `Agent(subagent_type: "issue-qa", run_in_background: true)` with
   `<number> --auto`, `WT=<path>`, the PR URL and branch. Ends with a verdict.
4. On `VERIFY:FAIL`: `SendMessage(to: "issue-implementer", ...)` with the QA
   comment as mandatory scope, then `SendMessage(to: "issue-qa", ...)` for
   round `r+1`. Cap at 3 rounds.

Pass `--auto`, never `--agent`, to the implementer: `--agent` would make it
spawn its own QA one level deeper.

Do NOT implement the issue yourself. You wrote the spec - the same head that
invented a wrong assumption will implement around it instead of tripping on
it, which is the whole reason the stages are separate.

React to the last verdict line:

- `VERIFY:PASS` - report the issue number, the PR URL, the worktree path, the
  QA round count, every `UNVERIFIED` criterion, and the next command
  `/close-issue-dev <pr-number>`. The chain never merges.
- `PIPELINE:SKIPPED open-decisions` - your issue left a decision unresolved.
  Relay the items with the agent's recommendations so the user can answer and
  rerun `/fix-issue <number>` interactively.
- `PIPELINE:SKIPPED spec-mismatch` - the issue does not match the code. Relay
  the mismatch verbatim; it is a defect in step 3, not in the implementation.
- Any other `PIPELINE:FAILED` / `VERIFY:BLOCKED` - stop and relay the reason.

In every case the final line of YOUR response stays `ISSUE:<number>`, so a
wrapping script still parses it - put the chain report above that line.
