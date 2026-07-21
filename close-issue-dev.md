---
description: Merge a feature PR into its integration branch (squash), delete the feature branch, and explicitly close the linked issues.
argument-hint: <pr-number> [extra-issue# ...]
allowed-tools: Bash(gh:*), Bash(git:*)
model: claude-sonnet-4-6
disable-model-invocation: true
---

Merge feature PR #$ARGUMENTS and close its issues.

Use this for the daily flow: a feature/fix PR that targets the integration
branch (e.g. `development`), NOT the repo default branch. Because the base is
not the default branch, GitHub does NOT auto-close linked issues on merge, so
this command closes them explicitly.

First token of `$ARGUMENTS` is the PR number. Any remaining tokens are extra
issue numbers to close (for PRs that only reference `(#N)` without a `Closes`
keyword).

Speed rule: batch independent `gh`/`git` calls in one parallel message; chain
strictly sequential git steps with `&&` in a single Bash call.

## 1. Fetch everything up front (ONE parallel message)

Run these THREE calls in the same message - the closing-issues list is static
(comes from body keywords), so fetch it now, not after the merge:

```
gh pr view <PR> --json number,state,headRefName,baseRefName,isCrossRepository,author,body,url
gh repo view --json defaultBranchRef,owner,name --jq '[.defaultBranchRef.name,.owner.login,.name] | @tsv'
gh api graphql -f query='query($o:String!,$r:String!,$n:Int!){repository(owner:$o,name:$r){pullRequest(number:$n){closingIssuesReferences(first:50){nodes{number}}}}}' -F o=<owner> -F r=<repo> -F n=<PR> --jq '.data.repository.pullRequest.closingIssuesReferences.nodes[].number'
```
(If owner/repo are not yet known for the GraphQL call, derive them first from
`git remote get-url origin` in the same message; fall back to running the
GraphQL call second only if that fails.)

Extract `headRefName` (feature branch to delete) and `baseRefName`
(integration target). If `state` is `MERGED` or `CLOSED`, skip to step 4
(still close issues).

**Guard:** if `baseRefName` EQUALS the default branch, STOP: this is a
release merge, use `/close-issue` instead. Continue only when the base is an
integration branch.

## 2. Merge (squash)

```
gh pr merge <PR> --squash --delete-branch
```
`--delete-branch` removes the remote feature branch. If merge fails
(conflicts, checks failing), report the error and stop. Do NOT force-merge.

## 3. Sync local integration branch, delete local feature branch

Single chained call:
```
git checkout <baseRefName> && git pull origin <baseRefName> && git branch -d <headRefName>
```
`-d` may fail if the local feature branch is not fully merged locally; use
`-D` only if the PR was confirmed merged in step 2. Skip branch deletion when
`isCrossRepository` is true (fork).

## 4. Close the linked issues

The base is not the default branch, so nothing auto-closed. You already have
the accurate list from the step 1 GraphQL call (populated only by
`Closes/Fixes/Resolves #N` keywords).

1. Union that list with any extra issue numbers passed in `$ARGUMENTS`.
2. If the union is empty, scan the PR `body` for bare `#N` references and ASK
   the user which of those to close (never close bare references silently).

Close ALL resolved issues in ONE Bash call:
```
gh issue close <N1> -c "Entregue em <baseRefName> via #<PR>. Fecha manualmente porque a base nao e a branch default (GitHub nao auto-fecha)." && gh issue close <N2> -c "..." && ...
```

## 5. Confirm

Report: PR URL + merge status, remote+local feature branch deleted, issues
closed (numbers), current branch `<baseRefName>` at latest commit.
