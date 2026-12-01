# Split QA - several QA agents, one report

Loaded on demand from step 4.5 of the `run` skill.


The same judgment as step 3.5, for grading. QA only reads, so splitting it is
cheap and safe; what matters is that every criterion is graded exactly once
and the global checks run once.

**Split the QA when** not `--no-slice` AND (the issue was sliced in step 3.5
OR it has 20+ success criteria). Otherwise one QA agent, as before.

**The cut:**
- Sliced issue: one QA part per implementation part, with that part's
  criteria (`q1` <- `p1`, ...). The contract's criteria go to `int`.
- Not sliced, 20+ criteria: group the criteria yourself by the area their
  `verify:` exercises (same area = same app to boot, same fixtures), 2-3
  groups.
- Always one `int` part (scope `int`): global checks (lint, typecheck, full
  suite, build, bundle), the cross-cutting criteria (end-to-end flow,
  "types/lint green", i18n parity, bundle size) and the edge cases no part
  owns.
- With the shared environment up (`QAENV:UP`), parts need no ports or builds
  of their own: cut finer - groups of 2-5 criteria that share fixtures, up to
  8 parts besides `int`. Without it (no recipe, or the boot failed), at most
  3 parts besides `int`, each with its own port pair and worktree.

```
$F qapart <n> set int scope=int criteria=<ids>
$F qapart <n> set q1 criteria=<ids> "brief=<area>"
...
```
Every criterion of the issue in exactly one part - check it before spawning.

**Run a round:** `$F set <n> round=<r>` first (the parts read it), and the
shared environment up before `qapart set` (it lifts the 3-part limit). With
it, every part's `WT_Q` is `QAENV_WT` (read-only for them) and `int` keeps the
issue WT for the global checks and the regression gate. Without it, each
part gets its own worktree of the PR branch:
```
WT_Q=$($WT_SH add <n>-qa-<id> <pr-branch>)       # no shared env; int: the issue WT
$F qapart <n> state <id> running wt=$WT_Q
Agent(subagent_type: "flow:qa", description: "QA #<n> <id>",
      prompt: "Arguments for the verify skill: `<n> --auto --part <id>`. WT=<WT_Q>. PR: <url>, branch <name>.")
```
All parts in one message. Record `agent=<id>` with `$F qapart <n> state`.
On `QAPART:<X> <id>`: `$F qapart <n> state <id> done` (`blocked
note=<reason>` for BLOCKED). When every part is done or blocked:
```
$F qapart <n> merge sha=<short-sha tested> --post
```
It writes the single `## QA report - round <r> @ <sha>` on the issue (prints
`REPORT: <url>`) and ends with a `VERIFY:` line - treat that line exactly as
a QA agent's last line in step 5.

**Later rounds:** reuse the same parts. Shared environment:
`$F qa-env <n> rebuild sha=<sha>` once. Without it, in each part's worktree
`git fetch && git checkout --detach origin/<pr-branch>` first. Then
SendMessage to each part's own agent (`$F agents <n>`; a fresh agent only if
the id is gone): "Round <r>.
Fix pushed (<sha>). Re-verify per the verify skill's re-verify rules, your
criteria only." Every part runs again even if all its criteria passed - it
re-confirms in seconds and the merge needs its rows. The QA worktrees stay
while the item is `ready` or `blocked` - their agents are still alive and
`/flow:merge` may send them one more round; merge removes them. Remove them
here only for `skipped`/`failed` (`$WT_SH rm <n>-qa-<id>`).
