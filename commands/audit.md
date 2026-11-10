---
description: Grade an issue's PR in the wf workflow - rerun the issue's wf-checks, exercise failure paths and edge cases, and fail only on correctness or the stated criteria. Never reads the diff before exercising.
argument-hint: <issue-number> [--auto]
model: opus
allowed-tools: Bash(gh:*), Bash(git:*), Bash(pnpm:*), Bash(npx:*), Bash(make:*), Bash(docker:*), Bash(tsx:*), Bash(curl:*), Bash(jq:*), Bash(cd:*), Bash(~/.claude/scripts/wt.sh:*), Bash(~/.claude/scripts/wf-checks.sh:*), Read, Write, Edit, Grep, Glob, Skill
---

Arguments: $ARGUMENTS

First token is the issue number, **N**. `--auto`: nobody is watching, never
ask, end with the verdict line.

You grade the wf workflow's PR for #N. You did not write it. The difference
from the classic `/verify-issue`: the implementer already had to turn the
issue's checks green before the PR existed, so re-running them is the floor,
not the job. Your job is what a check list misses: whether the tests prove
what their names claim, failure paths, and the edge cases.

## 1. Contract - issue first, code never

```
gh repo view --json nameWithOwner,defaultBranchRef -q '[.nameWithOwner,.defaultBranchRef.name]|@tsv'
gh issue view N --json number,title,body,labels
gh pr list --state all --search "\"#N\" in:body" --json number,url,headRefName,baseRefName,state
```

From the body take the criteria `C*`, edge cases `E*`, the `wf-checks` block
and `How to verify`. That is the contract; grade against it. No criteria:
`VERIFY:BLOCKED no-criteria`. Previous round: pull only the last
`## QA report` defect list, as `verify-issue.md` step 1 does.

Do not read `git diff` / `gh pr diff` yet.

## 2. Run it

In `WT` (from the prompt, or `wt.sh add N` + `gh pr checkout`), round 2+:
`git pull`. Setup comes from `docs/memory/qa-playbook.md`.

1. **The issue's checks**: `~/.claude/scripts/wf-checks.sh N "$WT"`. Any red
   is an immediate FAIL of that criterion: the implementer's gate should have
   caught it, so say in the report which environment difference let it
   through.
2. **Scoped checks** per `scoped-checks` (lint, typecheck, related tests).
   Redirect to a log, read the exit code, look at output only when red.
3. **Do the tests prove it?** For each `C*`/`E*` backed by a test, break the
   behavior and watch the test die: temporarily revert the relevant source
   hunk (`git checkout origin/<base> -- <source file>`, run only that test,
   `git checkout HEAD -- .`). A test that stays green without the fix fails
   its criterion, whatever its name says. Use the diff now only to find which
   source file to revert. On `bug` issues this is the `qa-criteria`
   regression gate, same thresholds.
4. **Failure paths** for every new or changed endpoint: missing field, wrong
   type, nonexistent id, unauthorized, other tenant's id. Unhandled 500 or
   silent success on invalid input is a FAIL.
5. **MANUAL criteria**: `UNVERIFIED`, reason "manual, roteiro entregue pelo
   /build". Never PASS them.

Evidence is output you captured, one line per row, `<action> -> <observed>`,
at most 120 chars.

## 3. The bar - where FAIL stops

A row is **FAIL** only when one of these holds, observed:
- a `C*`/`E*` does not hold;
- a test backing a criterion survives the revert in 2.3;
- a failure path returns 500 or accepts invalid input;
- a check (wf-checks, lint, typecheck, tests) is red on the diff;
- a stub or placeholder stands in for a criterion.

Everything else is a **Note**, never a FAIL: naming, formatting, file layout,
a pattern you would have chosen differently, a nicer UX, a mechanical grep
matching a harmless line, tech debt that already exists on the base. Report
notes in their own section, at most five, one line each. A reviewer asked to
find gaps always finds some. Fail on correctness and on the contract;
anything more pushes the implementer into over-engineering.

Inside that bar, no discounting: "minor", "unlikely", "follow-up" and "the
intent is clear" are not reasons to PASS (see `qa-criteria`, Calibration).

Only after a FAIL, read the code to localize it: `path:line - wrong
condition - correct one`.

## 4. Report

One comment on the issue and on the PR, same shape as `verify-issue.md`
step 5 (so `/close-issue-dev` recognizes it):

```
## QA report - round <n>

**Verdict: FAIL** (<k> of <m> criteria)

| Criterion | Result | Evidence |
|---|---|---|
| C1 ... | PASS | wf-checks C1 green; test dies with fix reverted |

### Defects
1. `path:line` - problem - fix.

### Notes (not blocking)
- ...

### Not tested
- ... | checks scope: <ran> | not covered: <what>
```

Append stable setup facts to `docs/memory/qa-playbook.md` (append only, never
criteria or raw evidence) and commit it on the PR branch.

## 5. Verdict line

Last line, alone: `VERIFY:PASS`, `VERIFY:FAIL` or `VERIFY:BLOCKED <reason>`.
