---
name: merge
description: Review and squash-merge a feature PR after CI, QA and diff gates, delete the branch and its worktree, and close the linked issues. Human-only.
argument-hint: <pr-number> [extra-issue# ...]
allowed-tools: Bash(gh:*), Bash(git:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/wt.sh:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/codemap.py:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/brain.py:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py:*), Skill
model: sonnet
disable-model-invocation: true
---

Merge feature PR #$ARGUMENTS and close its issues.

Use this for the daily flow: a feature/fix PR. Two supported shapes:
- **Integration flow**: PR targets an integration branch (e.g. `development`).
  GitHub does NOT auto-close linked issues there, so this command closes them.
- **Direct-to-main flow**: feature PRs target the default branch. GitHub
  auto-closes `Closes #N` issues on merge.

First token of `$ARGUMENTS` is the PR number. Remaining tokens are extra issue
numbers to close (for PRs that only reference `(#N)` without a `Closes`
keyword).

Speed rule: batch independent `gh`/`git` calls in one parallel message; chain
strictly sequential git steps with `&&` in a single Bash call.

## 1. Fetch everything up front (ONE parallel message)

Run these THREE calls in the same message - the closing-issues list is static
(comes from body keywords), so fetch it now, not after the merge:

```
gh pr view <PR> --json number,state,headRefName,baseRefName,isCrossRepository,author,body,url,statusCheckRollup
gh repo view --json defaultBranchRef,owner,name --jq '[.defaultBranchRef.name,.owner.login,.name] | @tsv'
gh api graphql -f query='query($o:String!,$r:String!,$n:Int!){repository(owner:$o,name:$r){pullRequest(number:$n){closingIssuesReferences(first:50){nodes{number}}}}}' -F o=<owner> -F r=<repo> -F n=<PR> --jq '.data.repository.pullRequest.closingIssuesReferences.nodes[].number'
```
(If owner/repo are not yet known for the GraphQL call, derive them first from
`git remote get-url origin` in the same message.)

Extract `headRefName` (feature branch to delete) and `baseRefName`. If
`state` is `MERGED` or `CLOSED`, skip to step 5 (still close issues).

## 2. Guards - run BOTH before anything else

**Branch guard.** If `baseRefName` EQUALS the default branch:
- `headRefName` is a long-lived integration branch (`development`, `develop`,
  `staging`, `release/*`): STOP - this is a release merge, use `/flow:release`.
- Otherwise it is the DIRECT-TO-MAIN FLOW (feature PR straight to default).
  Valid, but merging into the default branch must never happen silently: ask
  the user to explicitly confirm before merging. On merge, GitHub auto-closes
  `Closes #N` issues - step 5 adapts.

**CI guard.** Inspect `statusCheckRollup` from step 1:
- Empty (repo has no CI): continue.
- Any check FAILURE / TIMED_OUT / CANCELLED: report the failing checks and
  STOP. Do not merge over red CI.
- Any check still PENDING: report it and STOP; the user reruns after checks
  finish (or explicitly tells you to merge anyway).

## 3. QA gate - behavior first, diff second

**3a. Require a QA report.** For each linked issue, fetch its comments
(`gh issue view <N> --json comments`, batched) and find the most recent
`## QA report`.

- Most recent verdict is **FAIL** or **BLOCKED**: do NOT merge. Report which
  criteria failed and STOP.
- **No QA report at all**: do not merge on the strength of the diff alone -
  an app that reads correctly and does not run is the exact failure this gate
  exists for. Tell the user to run `/flow:verify <N>` and STOP. Override only
  if the user explicitly says to merge unverified, or the diff touches
  nothing executable (docs, comments, config with no behavior).
- Report is **PASS** but lists `UNVERIFIED` criteria: proceed, and surface
  every UNVERIFIED line in the final confirmation. The user is accepting
  those, so they have to see them.

**3b. Then read the diff** (`gh pr diff <PR>`) for what running the app
cannot reveal: secrets or credentials committed, destructive migrations,
dependencies added without need, auth or permission checks removed, changed
lines that trace to no criterion in the issue, schema changes without the
matching docs the repo's CLAUDE.md demands. Run
`${CLAUDE_PLUGIN_ROOT}/scripts/codemap.py check --changed <baseRefName>` inside the PR's worktree (or after
`gh pr checkout`): `MISSING`/`ORPHAN` lines are minor findings - list them,
they do not block. Same for `${CLAUDE_PLUGIN_ROOT}/scripts/brain.py check --changed <baseRefName>`
when the repo has `docs/brain/`: `STALE?`/`ANCHOR`/`LINK` are minor findings.

Apply the calibration in the `qa-criteria` skill: you are reviewing code you
did not write and have no stake in landing. "The intent is clear" and "minor,
can be a follow-up" are not verdicts you get to reach.

- **Critical finding**: do NOT merge. Report each as
  `path:line - problem - suggested fix` and STOP. The user decides.
- **Minor findings**: proceed, but list them in the final confirmation.
- Trivial diff (docs, typo, small mechanical change): say so and proceed.

## 4. Merge (squash)

```
gh pr merge <PR> --squash --delete-branch
```
`--delete-branch` removes the remote feature branch. If merge fails
(conflicts, checks failing), report the error and stop. Do NOT force-merge.

Then clean up local state. The pipeline left a worktree for this branch
(`wt.sh rm` is a no-op when there is none); remove it first, so the local
branch is no longer checked out anywhere:
```
${CLAUDE_PLUGIN_ROOT}/scripts/wt.sh rm <headRefName>; ${CLAUDE_PLUGIN_ROOT}/scripts/wt.sh rm <issue-number>
```

Update the base **without moving the user's checkout off what they are doing**.
Check `git branch --show-current` and `git status --porcelain` in the main
checkout, then pick exactly one:

| Main checkout is on | Do |
|---|---|
| `<baseRefName>` | `git pull --ff-only origin <baseRefName>` (uncommitted changes that would be overwritten make it fail: report, do not stash) |
| `<headRefName>`, clean | `git checkout <baseRefName> && git pull --ff-only origin <baseRefName>` |
| `<headRefName>`, dirty | stop and tell the user; do not switch |
| any other branch | `git fetch origin <baseRefName>:<baseRefName>` (fast-forwards the local base without a checkout); never switch the user's branch |

Then `git branch -d <headRefName>` (skip when `isCrossRepository` is true).
`-d` may fail because the squash commit is not an ancestor; use `-D` only
because the PR was confirmed merged above.

## 5. Close the linked issues

You already have the accurate keyword list from the step 1 GraphQL call.
Union it with any extra issue numbers passed in `$ARGUMENTS`.

- **Direct-to-main flow**: keyword issues were auto-closed by GitHub. Verify
  in ONE parallel batch (`gh issue view <N> --json state,number`); close only
  the extras and any that did not auto-close.
- **Integration flow**: nothing auto-closed. Close ALL resolved issues in ONE
  Bash call:
```
gh issue close <N1> -c "Entregue em <baseRefName> via #<PR>. Fecha manualmente porque a base nao e a branch default (GitHub nao auto-fecha)." && gh issue close <N2> -c "..." && ...
```
- If the union is empty, scan the PR `body` for bare `#N` references and ASK
  the user which of those to close (never close bare references silently).

Close the item in the orchestrator state, for every closed issue:
`${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py done <N>` (ignore "sem estado":
the issue never went through `/flow:run`).

## 6. Learn - run it, do not suggest it

The user should not have to judge whether an issue taught something. Decide
here and run the `flow:learn` skill yourself (Skill tool). Skip silently
when the repo has no `docs/brain/`.

- **Playbook.** `ls "$(${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py playbook-dir)"`
  lists a `<N>.md` for an issue just closed -> run `flow:learn` with
  `--playbook --auto`. Promoting is mechanical and dedupes, so it always runs
  when there is something pending.
- **Distill.** Run `flow:learn` with `--from <N> --auto` for a closed issue
  only when it carries a signal that something durable happened:
  - a `## QA report` with `VERIFY:FAIL` (it cost a round);
  - `## Open decisions` resolved in the body or in comments;
  - the `bug` label, a revert, or an implementer dispute / `spec-mismatch`.

  No signal -> do not run it. A clean first-round PASS rarely holds a lesson
  the code and its tests do not already carry.

The learn skill applies its own bar and often writes nothing; that is the
expected result, not a failure. Notes land in the main checkout's working
tree, uncommitted (learn never commits).

## 7. Confirm

Report: PR URL + merge status, CI status, QA verdict + round number + every
UNVERIFIED criterion the user is accepting, review verdict (minor findings if
any), remote+local feature branch and worktree deleted, issues closed
(numbers), which branch the main checkout is on and whether the local base
is at the merged commit.

Then what step 6 did, in one or two lines: notes written or updated (paths,
uncommitted - the user commits them), traps promoted, or "nada durável para
o brain" with the one-line reason. Never end with a `/flow:learn` suggestion:
step 6 already decided.
