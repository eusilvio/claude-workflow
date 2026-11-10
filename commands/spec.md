---
description: Write an issue whose success criteria are executable (wf workflow). Every criterion ships with the command that proves it, in a wf-checks block. With --build, chains /build.
argument-hint: <short description> [--feature] [--build]
model: opus
allowed-tools: Bash(gh issue:*), Bash(gh repo:*), Bash(gh label:*), Bash(git:*), Read, Grep, Glob, Skill, Agent
---

Arguments: $ARGUMENTS

Strip `--feature` and `--build` from the description.

You write the spec of the **wf** workflow (`/spec` -> `/build` -> `/audit` ->
`/close-issue-dev`). Its one difference from the classic issue: a success
criterion is not done until it carries the command that proves it. The
implementer runs those commands before opening the PR, a hook refuses the PR
while any is red, and the auditor runs them again. A criterion without a check
is a criterion nobody verifies until QA.

## 1. Investigate and draft

Follow `~/.claude/commands/create-issue.md` (or `create-feature.md` with
`--feature`) steps 1 to 4 exactly: investigation, draft with the
`issue-spec` / `feature-spec` skill, citation gate, self-lint. Do not open the
issue yet and ignore its `--agent` step. Then apply the overrides below before
step 5.

## 2. Overrides to the draft

**Criteria get ids.** Number every success criterion `C1..Cn`, and every edge
case that is a test case `E1..En`. The id is how test names, checks, QA rows
and defects refer to it.

```
## Success criteria
- [ ] C1 - PATCH /visitors/:id/stage as cell leader of the visitor -> 200 - check: wf-checks C1
- [ ] C2 - same call as leader without link -> 403 - check: wf-checks C2
- [ ] C3 - stage chip shows the new stage after the move - check: MANUAL
```

**Add a `## Checks` section** right after Success criteria, with one fenced
block tagged `wf-checks`. One line per automatable criterion or edge case,
`<id>: <shell command>`, exit 0 means the criterion holds. Commands run from
the repo root of the worktree.

````
## Checks
```wf-checks
C1: pnpm --filter @semeia/api test -- -t "C1"
C2: pnpm --filter @semeia/api test -- -t "C2"
E1: pnpm --filter @semeia/api test -- -t "E1"
C4: ! git grep -n "toISOString().slice(0, 10)" -- apps/api/src/modules/visitors
C5: curl -sf "$API_URL/health" | jq -e '.status == "ok"'
```
````

Rules for a good check:

- **Discriminating.** Red on today's code, green only on the right change.
  If it would pass on `main` right now, it proves nothing: sharpen it. For a
  bug, the check that reproduces the bug is mandatory.
- **Prefer a named test** (`-t "<id>"`). The wf-test-writer will write a test
  whose name starts with the id, so `-t "C1"` selects exactly it. Say in the
  criterion what the test must observe (status, row, value), not how.
- **Grep checks are negated or counted**: `! git grep ...` for "must not
  exist", `test "$(git grep -c ... | wc -l)" -eq 1` for "exactly one source".
- **HTTP checks** use `$API_URL` and assume the API is up; the playbook
  (`docs/memory/qa-playbook.md`) says how to boot it. Use them only when a
  test cannot reach the behavior.
- **UI-only criteria stay `check: MANUAL`** and out of the block. Write them
  as the observable result a person will confirm, since `/build` turns them
  into a click-by-click script for the user.
- **Failure paths are criteria too.** Every new endpoint gets at least one
  invalid-input edge case (missing field, wrong type, nonexistent id,
  unauthorized) with its expected status, and its check.

Self-lint addition: every criterion and edge case has either a `wf-checks`
line or `MANUAL`; no line in the block lacks a matching criterion.

## 3. Open it

Step 5 and 6 of the base command (open with template + module label, print
the issue URL). Final line: `ISSUE:<n>`.

## 4. `--build`

With `--build`, continue in this same session by following
`~/.claude/commands/build.md` with arguments `<n>`.
