# Workflow runtime (default) - details

Loaded once per session from step 4 of the `run` skill. The skill has the call and the result table; this file has the fallback, the inside of the run and starting from a later point.


Each item runs as one Workflow instead of background agents. What does not
change: specs (step 1, through `flow-specs`), the gate (2), scheduling with
`--jobs` and `$F overlap` (3), the board (7), merge (5.5) and the final report
(8). What changes: steps 3.5, 4, 4.5 and the fix round of 5 are the script's,
not yours, and there is no bridge (stages are told to record an assumption
instead of `ASK:`).

**Start an item** (step 3 allowed it, worktree created, `$F set <n>
stage=implement wt=$WT round=0`):
```
Workflow(name: "flow:flow-item",
         args: { n: <n>, wt: "<WT>", base: "<base>", flowctl: "<$F path>",
                 qaEnv: <true when `$F qa-env recipe` exits 0>, local: <bool> })
```
The plugin ships `flow-item` and `flow-specs` in `workflows/`; call them by
name (`flow:flow-item`, `flow:flow-specs`). Only when the name does not
resolve (an older Claude Code, or the plugin loaded from a skills folder),
fall back to `scriptPath: "${CLAUDE_PLUGIN_ROOT}/workflows/flow-item.js"` with
the same `args`. Both also appear in the `/` menu; that menu entry is not for
direct use (their `whenToUse` says so) because they need the args above.
Pass `args` as a JSON object, never a string. Record the run id it returns:
`$F set <n> note="workflow <runId>"`. Start every item step 3 allows in one
message, then end the turn with the board. Each run notifies on completion;
react to it (below) and end the turn again. Never poll, never guess a result.

**Inside the run** (`flow-item.js`, read it before changing this section):
`flow:implementer` -> on `PR:` a `flow:qa` round -> on `VERIFY:FAIL` a fresh
`flow:implementer` with the QA report verbatim as mandatory scope, its
`## Reply to QA` goes to the next QA verbatim -> at most 3 QA rounds.
It stops by itself on the mechanical stop rules of step 5 (cap ->
`VERIFY:BLOCKED qa-loop-exhausted`; the same criterion failing again with the
same evidence -> `VERIFY:BLOCKED spec-suspect: <ids>`, the same rule as step 5).
Each stage returns a structured result (a JSON schema in the script), so the
script never parses prose. Stage agents update the board with
`$F set <n> stage=... round=...` as they start; with `qaEnv` the QA agent
boots the shared environment itself (`$F qa-env <n> up|rebuild`). Every
round is a fresh agent: nothing lives after the run ends.

**On the notification** the result is `{ n, outcome, pr, rounds, failIds,
history, report }`. `$F set <n> pr=<pr> round=<rounds>` (branch from
`gh pr view <pr> --json headRefName`), then treat `outcome` as the last line
in the step 5 table: `VERIFY:PASS` -> verdict and `ready` (or 5.5 with
`--merge`); `VERIFY:BLOCKED <r>` -> `blocked` with `note=<r>`, and a
`spec-suspect` or `qa-loop-exhausted` carries `failIds` and `report` to the
user; `PIPELINE:SKIPPED|FAILED <r>` as the table says. `report` is the tail of
the last stage's output: relay its evidence, the full QA report is on the
issue (`$F spec qa <n>`). A run that errors or is stopped -> step 6 restart.

**Judgment you still own.** The script stops only on mechanical rules. Before
marking `ready`, read the last QA report once (`$F spec qa <n>`): an
`UNVERIFIED` row or a disputed row the QA did not answer goes to the user as
in step 8. A `spec-suspect` you disagree with (the ids repeat but the
evidence changed) may get one more run: `start: "fix"`, below.

**Run again from a later point** - same script, more args:
- `start: "qa", pr: "<url>", round: <r>` - only QA from round `r` (after
  `gh pr update-branch`, a base that moved under a ready item, step 5.5).
- `start: "fix", pr: "<url>", round: <r>, note: "<what to fix>"` - a fix
  then QA from round `r`: a merge conflict ("merge <base> into the branch,
  resolve, push"), a critical finding of your diff review (verbatim), a
  restart in `fix`.
- `start: "implement", note: "A previous run may have left commits in this
  worktree: continue from them, do not start over."` - restart in
  `implement` with no PR.
