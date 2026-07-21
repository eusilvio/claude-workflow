---
description: Review, merge a feature PR (squash), delete the feature branch, and close the linked issues.
argument-hint: <pr-number> [extra-issue# ...]
allowed-tools: Bash(gh:*), Bash(git:*)
model: claude-sonnet-4-6
disable-model-invocation: true
---

Merge feature PR #$ARGUMENTS and close its issues.

Use this for the daily flow: a feature/fix PR. Two supported shapes:
- **Integration flow**: PR targets an integration branch (e.g. `development`).
  GitHub does NOT auto-close linked issues there, so this command closes them.
- **Direct-to-main flow**: repo has no integration branch and feature PRs
  target the default branch. GitHub auto-closes `Closes #N` issues on merge.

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
`git remote get-url origin` in the same message; fall back to running the
GraphQL call second only if that fails.)

Extract `headRefName` (feature branch to delete) and `baseRefName`. If
`state` is `MERGED` or `CLOSED`, skip to step 5 (still close issues).

## 2. Guards - run BOTH before anything else

**Branch guard.** If `baseRefName` EQUALS the default branch:
- `headRefName` is a long-lived integration branch (`development`, `develop`,
  `staging`, `release/*`): STOP - this is a release merge, use `/close-issue`.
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

## 3. Pre-merge review gate

Fetch the diff and review it before merging:

```
gh pr diff <PR>
```

Look ONLY for real defects: bugs, broken logic, security issues, changes that
contradict the linked issue's spec. Ignore style and nits.

- **Critical finding** (would break behavior or violate the issue): do NOT
  merge. Report each finding as `path:line - problem - suggested fix` and
  STOP. The user decides.
- **Minor findings**: proceed, but list them in the final confirmation.
- Trivial diff (docs, typo, small mechanical change): say so and proceed.

## 4. Merge (squash)

```
gh pr merge <PR> --squash --delete-branch
```
`--delete-branch` removes the remote feature branch. If merge fails
(conflicts, checks failing), report the error and stop. Do NOT force-merge.

Then sync local in a single chained call:
```
git checkout <baseRefName> && git pull origin <baseRefName> && git branch -d <headRefName>
```
`-d` may fail if the local feature branch is not fully merged locally; use
`-D` only if the PR was confirmed merged above. Skip branch deletion when
`isCrossRepository` is true (fork).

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

## 6. Focuss sync (if available)

If Focuss MCP tools are available in this session: find the task matching the
closed issue(s) and `complete_task` it with a note containing the PR URL and
merge commit hash. No Focuss tools or no matching task: skip silently - never
block the flow on this.

## 7. Confirm

Report: PR URL + merge status, CI status, review verdict (minor findings if
any), remote+local feature branch deleted, issues closed (numbers), Focuss
task completed (or skipped), current branch `<baseRefName>` at latest commit.
