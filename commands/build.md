---
description: Build an issue in the wf workflow - test-writer writes red tests from the criteria, implementer makes them green and runs the issue's checks before the PR, auditor grades in a fresh context. Stops at PASS; merge stays with /close-issue-dev.
argument-hint: <issue-number>
model: opus
allowed-tools: Bash(gh:*), Bash(git:*), Bash(~/.claude/scripts/wt.sh:*), Bash(~/.claude/scripts/wf-checks.sh:*), Read, Grep, Glob, Skill, Agent, SendMessage
---

Arguments: $ARGUMENTS

First token is the issue number, **N**. You are the orchestrator. You do not
write code, tests or verdicts: three named subagents do, each in a fresh
context, all in one worktree. Your job is to start them in order, route
messages between them, and relay the result with its evidence (their reports
never reach the user).

```
test-writer -> TESTS:RED -> implementer -> PR -> auditor -> PASS : stop
                  ^             |                   |
                  +- dispute ---+                   +- FAIL -> implementer -> auditor (round 2, last)
```

Follow `agent-pipeline` for the mechanics (background stages, SendMessage to
continue an agent, parse the LAST line, never infer a verdict from prose).
Every spawn is `run_in_background: true` with no `model` override.

## 1. Preflight (one parallel message)

```
gh repo view --json nameWithOwner,defaultBranchRef -q '[.nameWithOwner,.defaultBranchRef.name]|@tsv'
gh issue view N --json number,title,body,labels,state
```

Stop and tell the user, without spawning anything, when:
- the issue is closed;
- it has `## Open decisions` with any item lacking `Recommended resolution:`;
- it has no `## Success criteria`.

No `wf-checks` block (a classic issue): continue, but say so up front. The
implementer's gate then only proves the scoped checks, and the round count
will look like the old workflow.

## 2. Worktree and branch

```bash
WT=$(~/.claude/scripts/wt.sh path N 2>/dev/null || ~/.claude/scripts/wt.sh add N)
git -C "$WT" checkout -b <feat|fix>/N-<slug>     # fix/ when labelled bug
```

Reuse an existing worktree and branch if they are already there (a resumed
run). Every prompt below carries `WT=$WT`, the branch and the base.

## 3. Tests first

```
Agent(subagent_type: "wf-test-writer", run_in_background: true, description: "Tests #N",
      prompt: "Stage: wf-test-writer. Issue N. WT=<path>. Branch <b>. Base <base>.")
```

- `TESTS:RED <k>` -> step 4.
- `TESTS:NONE <reason>` (nothing automatable, e.g. only MANUAL criteria) ->
  step 4, and tell the implementer there are no locked tests.
- `PIPELINE:FAILED` / `PIPELINE:BLOCKED` -> stop, relay.

## 4. Implement

```
Agent(subagent_type: "wf-implementer", run_in_background: true, description: "Implement #N",
      prompt: "Stage: wf-implementer. Issue N. WT=<path>. Branch <b>. Base <base>.")
```

- `PR: <url>` -> step 5. (A hook already refused this line unless the
  issue's checks were green on the pushed HEAD.)
- `PIPELINE:BLOCKED test-dispute <file:line> <why>` -> `SendMessage` the
  test-writer with the dispute verbatim. It either fixes the test
  (`TESTS:RED`) or keeps it with a reason; relay either answer to the
  implementer with `SendMessage`. Two disputes on the same test: stop, the
  spec is ambiguous, hand it to the user with both positions.
- `PIPELINE:SKIPPED` / `PIPELINE:FAILED` -> stop, relay.

## 5. Audit

```
Agent(subagent_type: "wf-auditor", run_in_background: true, description: "Audit #N",
      prompt: "Stage: wf-auditor. $ARGUMENTS for audit.md: `N --auto`. WT=<path>. PR: <url>, branch <b>. Round 1.")
```

- `VERIFY:PASS` -> step 6.
- `VERIFY:FAIL` -> round 2, the last one: `SendMessage` the implementer with
  the defect list from the QA report verbatim; when it answers `PR:` again,
  `SendMessage` the auditor "Round 2, sha <sha>". A second FAIL ends the run
  as `VERIFY:BLOCKED audit-exhausted`: two rounds after a red-test start
  means the spec is wrong, not the code. Hand it to the user with the
  remaining defects.
- `VERIFY:BLOCKED <reason>` -> stop, relay.

## 6. Report and hand off

Report to the user: issue, PR URL, worktree path, audit rounds, the
`wf-checks` result line, every `UNVERIFIED` criterion.

Then, for every `MANUAL` criterion, write the manual test script. The code
lives in the worktree, not in the user's checkout, so the script starts with
the exact command that boots this branch from `$WT` on ports that do not clash
with the user's own dev server (take them from `docs/memory/qa-playbook.md`).
Then one block per flow: the exact URL on that port, the role or permission
to log in with, numbered click-by-click steps, and the observable result that
proves it. Nothing to think about while following it.

End with the next command: `/close-issue-dev <pr-number>` once the manual
steps look right. Never merge, never close the issue.
