---
description: Merge a release PR into the default branch (merge commit), preserving the source integration branch.
argument-hint: <pr-number>
allowed-tools: Bash(gh:*), Bash(git:*)
model: claude-sonnet-4-6
disable-model-invocation: true
---

Merge release PR #$ARGUMENTS into the default branch.

Use this ONLY for the release PR: an integration branch (e.g. `development`)
into the repo default branch (e.g. `main`). For feature PRs targeting the
integration branch, use `/close-issue-dev`.

Speed rule: batch independent `gh`/`git` calls in one parallel message; chain
strictly sequential git steps with `&&` in a single Bash call.

## 1. Fetch everything up front (ONE parallel message)

```
gh pr view $ARGUMENTS --json number,state,headRefName,baseRefName,mergeStateStatus,author,body,url,statusCheckRollup
gh repo view --json defaultBranchRef --jq .defaultBranchRef.name
```
Extract `headRefName` (source integration branch) and `baseRefName` (must be
the default branch). If `state` is `MERGED` or `CLOSED`, skip to step 4.

**Branch guard:** if `baseRefName` is NOT the default branch, STOP: this is
not a release merge. Merging into the default branch must never happen
silently, so ALSO ask the user to explicitly confirm before proceeding, even
when the base is correct.

**CI guard:** inspect `statusCheckRollup`. Empty (no CI): continue. Any check
FAILURE / TIMED_OUT / CANCELLED: report the failing checks and STOP - do not
merge over red CI. Any check PENDING: report it and STOP; the user reruns
after checks finish (or explicitly tells you to merge anyway).

## 2. Merge (merge commit, never squash, never delete the branch)

```
gh pr merge $ARGUMENTS --merge
```
- `--merge` (real merge commit), NOT `--squash`: squashing rewrites history
  and makes the default branch diverge from the still-living integration
  branch, breaking future release PRs.
- Do NOT pass `--delete-branch`: `headRefName` is long-lived and must be
  preserved.

If merge fails (conflicts, checks failing), report the error and stop. Do
NOT force-merge.

## 3. Sync local branches (single chained call)

```
git checkout <baseRefName> && git pull origin <baseRefName> && git checkout <headRefName> && git merge --ff-only origin/<baseRefName> && git push origin <headRefName>
```
If the fast-forward is rejected, report it and stop (do not force). Leave
the user on `<headRefName>` ready to keep working.

## 4. Issues

On merge into the default branch, only issues referenced with a
`Closes/Fixes/Resolves #N` keyword auto-close. Report which linked issues
(from the PR body) are still open, so the user can close leftovers with
`/close-issue-dev` semantics or `gh issue close`. Do NOT close issues
silently here.

## 5. Focuss sync (if available)

If Focuss MCP tools are available in this session: find task(s) matching the
issues delivered by this release and `complete_task` them with a note
containing the PR URL and merge commit SHA. No Focuss tools or no matching
task: skip silently - never block the flow on this.

## 6. Confirm

Report: PR URL + merge status (merge commit SHA), CI status, integration
branch preserved, default and integration branches in sync, current branch
`<headRefName>` at latest commit, any still-open linked issues, Focuss tasks
completed (or skipped).
