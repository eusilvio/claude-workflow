---
name: implement
description: Read a GitHub issue and implement it - bug or feature. Runs lint/typecheck/tests scoped to the diff, opens the PR with Closes #N. With --agent, chains QA as a background subagent in its own worktree and loops on FAIL.
argument-hint: <issue-number> [--auto] [--agent]
allowed-tools: Bash(gh:*), Bash(git:*), Bash(pnpm:*), Bash(npx:*), Bash(npm:*), Bash(bun:*), Bash(yarn:*), Bash(make:*), Bash(docker:*), Bash(tsx:*), Bash(cd:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/wt.sh:*), Read, Edit, Write, Grep, Glob, Skill, Agent, SendMessage, Bash(${CLAUDE_PLUGIN_ROOT}/scripts/codemap.py:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/brain.py:*)
model: sonnet
---

Arguments: $ARGUMENTS

Parse the arguments: the first token is the issue number - call it **N** and
use it everywhere below. If the arguments contain `--auto`, you are in
**AUTONOMOUS MODE**: no user is watching, you cannot ask questions. Autonomous
mode changes steps 2 and 5 as described there; everything else is identical.

If the arguments contain `--agent`, you are in **PIPELINE MODE**: `--agent`
implies `--auto`, and step 8 chains QA as a subagent instead of handing it to
the user. Follow the `agent-pipeline` skill for how to spawn a stage and read
its verdict.

If the prompt carries `WT=<path>`, that worktree is your working directory:
every shell command runs there (`cd "$WT" && ...`), every Read/Edit/Write uses
an absolute path under it, and the main checkout is never touched.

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
(keep the first result as REPO for later `gh issue comment` calls.)

Never use `gh issue view` without `--json` fields - the default query fetches
`projectCards` (deprecated, exits 1).

**Spec source:**
The issue body IS the contract - including its `## Implementer notes` section
(integration checklist, edge cases) when present.
**QA rounds:** scan the `comments` array for comments starting with
`## QA report`. If the most recent one has `Verdict: FAIL`, every FAIL row and
every listed defect is MANDATORY scope for this run - implement all of them
before anything else, and do not argue with a verdict. QA graded observed
behavior; you are reading code. If you believe a finding is wrong, reproduce
it first and put the reproduction in your issue comment (step 6). Never mark
a FAIL as resolved without changing something that makes the observed
behavior change.
**Brain notes:** if the header has `Brain: [[slug]], ...`, read those notes
in `docs/brain/` with the files they anchor - they are part of the contract.

**Legacy issues:** a comment whose body starts with `## Implementer Prompt`
overrides the body wherever they conflict; the most recent wins.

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
   `/flow:implement N` interactively.

## 3. Implement

Implement inline. Mirror existing patterns - find the closest analogue and
follow the same flow, error handling, and naming. Do not invent new patterns
or abstractions. Respect the issue's scope and do/don't list. Commands and
conventions are in CLAUDE.md (already in context - do not re-read it).

**Bug issues (label `bug`)**: write the regression test FIRST and watch it
fail, then fix. QA will check that the test is red at the base and green on
the branch; a test that passes on both sides fails the round. If CLAUDE.md
asks for a lessons-learned entry on bugs, that entry is in scope.

A hook runs `biome check` on every file you edit and returns the errors in
the same turn. Fix them as they appear; do not leave them for step 5.

## 4. Self-review the diff - MANDATORY

Run `git diff` and re-read the FULL diff. This pass catches MECHANICAL
defects only - the things visible in the text of the diff itself:
- Orphans created by the change (unused imports, vars, functions) - remove
- Scope creep - every changed line must trace to the issue; revert extras
- Pattern violations vs the analogue you mirrored
- Leftovers: debug logs, commented-out code, TODOs you added, stubbed
  returns you meant to replace
- File-map rows for new, moved or removed files and schema changes: run
  `${CLAUDE_PLUGIN_ROOT}/scripts/codemap.py check --changed <base>` - it lists every changed file missing from
  the repo's map docs (`MISSING`) and every row whose file your diff
  removed or renamed (`ORPHAN`). Add or fix those rows in the same diff, in
  the map's own format. No map docs in the repo: nothing to do.
- Brain notes anchored to what you changed: run
  `${CLAUDE_PLUGIN_ROOT}/scripts/brain.py check --changed <base>`. Every `STALE?` note is reread
  against your new code - still true: bump `updated`; no longer true: fix
  or delete it (with its INDEX line) in this diff. `ANCHOR`/`LINK` lines
  caused by your diff are fixed here too.

Fix what you find, then diff again until clean.

**This is not verification and it does not establish that the change works.**
You wrote this code; re-reading it confirms it says what you meant it to say.
Whether the behavior is correct is decided in step 5 by running it, and by QA
after the PR. Do not let a clean self-review reduce how hard you check in
step 5.

## 5. Verify - run what a machine can decide, hand back what it cannot

**Always run, both modes**, in ONE batch: lint, typecheck and tests scoped to
the diff, exactly as the `scoped-checks` skill defines (changed-file set from
git, `vitest related`, typecheck on affected packages, escalation triggers).
Detect the targets via `repo-conventions` and the repo's own checks skill
when it has one; a target that does not exist is not invented.

Fix what they report and rerun until green. If a check cannot be made to
pass, do NOT open the PR: in `--auto` end with the exact line
`PIPELINE:FAILED check`; interactive, report what fails and stop.

State the scope you ran. "Green" after a subset run means nothing that can see
the diff broke - it does not mean the suite is green.

If the issue's `## How to verify` names a command, run that one too.

**Run the repo's QA traps yourself.** If the QA playbook
(`docs/brain/qa-playbook.md`, legacy `docs/memory/qa-playbook.md`, or the path CLAUDE.md names) has
`## Armadilhas de teste`, run the `Como testar` probe of every trap whose
`Gatilho` matches your diff, and fix what it catches before opening the PR.
QA will run them anyway; finding it here costs one step instead of a round.

**What you hand back:** anything whose verdict is a judgment call - does the
UI feel right, is the flow sensible, does it look correct on a real screen.
Tell the user:
- The route/URL of the affected page.
- The **absolute path** of each file changed.
- The issue's success criteria as a checklist.

Do not claim the criteria are met. Green checks mean nothing broke, not that
the feature works - QA decides that after the PR is open.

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

**Durable knowledge goes to the brain, in the diff.** If the repo has
`docs/brain/`, anything from the list above that will still matter after
this PR - a decision between real alternatives, a business rule the issue
settled that applies beyond this feature, a mistake with a rule that
prevents it - also becomes a note (format and dedupe in the `brain` skill),
with `source: "#N"` and anchors to the files it describes. The issue
comment keeps the story; the note keeps the rule. Most PRs add zero notes.

## 7. Deliver

Follow the `pr-delivery` skill: commit in the repo's style, create the branch
(inside `WT` when given), open the PR with `Closes #N` against the resolved
base. Do not close the issue by hand.

The final response MUST contain the line `PR: <pr-url>` (the pr-delivery
skill already prints it) - in autonomous mode the pipeline parses that line.

## 8. Hand off to QA

The work is not done, it is ready to be graded. End by telling the user to
run `/flow:verify N`. `/flow:merge` refuses to merge without a passing
QA report, so skipping this step does not save a round.

**In `--agent` mode, you run that handoff yourself**, as `agent-pipeline`
describes: `Agent(subagent_type: "flow:qa", run_in_background: true)`, no
`model` override, with the args for the `verify` skill (`N --auto`), the PR URL
and the branch name. QA creates its own worktree for N and checks the branch
out there; your checkout stays where it is.

You do not grade your own work and you do not argue with the verdict. React
to the last line of its report:

- `VERIFY:PASS` - stop. Report: issue N, the PR URL, how many QA rounds, every
  `UNVERIFIED` criterion, and the next command `/flow:merge <pr-number>`.
  Do NOT merge, do NOT close the issue.
- `VERIFY:FAIL` - QA round `r+1`. Go back to step 1 and re-read the issue: the
  QA comment it just posted is mandatory scope. Implement, self-review
  (step 4), run the checks (step 5), then commit and push to the SAME branch -
  never open a second PR for issue N. Then continue the **same** QA agent with
  `SendMessage(to: <qa-agent-id>, ...)` and the new sha. If a FAIL row is not
  reproducible from the QA comment, `SendMessage` it for the raw evidence
  before guessing. Cap at 3 rounds; on the third consecutive FAIL stop with
  `VERIFY:BLOCKED qa-loop-exhausted` and hand it to the user.
- `VERIFY:BLOCKED <reason>` or no verdict line - stop and relay the reason.
  Do not respawn.

The subagent's report is not visible to the user, so every verdict you relay
must carry the evidence: the failing criteria, not just the word FAIL.
