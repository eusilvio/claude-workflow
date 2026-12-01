# Live mode (`--live`; `--realtime` = `--live --office`) - a company, not waves

Experimental. The 3D office (`--office`) only draws what flowctl records; nothing in this mode depends on it.

Loaded on demand from step 4.6 of the `run` skill.


With `--live` or `--realtime` (and neither `--no-slice` nor `--headless`) the pipeline
runs as a living company. Steps 3.5 "Run it", 4 (QA spawn), 4.5 and the fix
round of 5 are **replaced by this section for sliced items**; everything else
(specs, gate, scheduling, merge, restart) stays. Without `--live`/`--realtime`, ignore
this section: the old behavior is unchanged.

`$F set <n> live=1` on every item in live mode (it also tells `slice check`
that shared files are pre-split). `F` and `WT_SH` as above.

**The rule:** an agent never waits for work that is not its own. You split and
dispatch; each part's implementer hands its part straight to its own QA; the
two talk **directly** (`SendMessage(to: <agentId>)`) until the part passes;
then the part reports to you and rests. You wait for all parts, integrate,
grade the whole, merge, move on.

### Cut (step 3.5, with live-mode differences)

Same decision rules. Differences:
- **The contract (`p0`) is mandatory** in live mode (even when the parts look
  independent) and is *self-sufficient*: see the implement skill, `--contract`
  in live mode. It installs every dependency (package.json + lockfile), creates
  every part's stub entry files inside that part's paths, wires the root
  barrels to re-export each planned part module, and splits unsplittable
  shared files (i18n dictionaries, config) into per-part regions
  (`// @flow-part p2 begin` ... `// @flow-part p2 end`, 3+ lines between
  regions). Shared files are therefore **not** the integrator's anymore.
- Put in the contract's prompt the list of parts and the module each will
  export, so the barrels are complete.
- After `CONTRACT:DONE`, run `$F slice <n> regions --lint --ref <contract-sha>`
  (exit 1: send the contract owner the lines, it fixes), then proceed.
- A criterion that spans parts still belongs to the integration (`int`).

### Dispatch and pairs

1. After the contract, one worktree per part (`$WT_SH add <n>-<id> <issue-branch>`)
   and spawn all part implementers in one message, as step 3.5 says plus
   "Live mode: ...; your QA peer will be introduced by message". Record
   `agent=<id>`; `$F busy <n> add impl:<id>`.
   Respect `--agents K`: `$F capacity` (exit 1 = full) before every spawn; a
   part that does not fit stays `planned` and starts the moment a slot frees
   (a working agent finishing or going to rest). Pairs already running keep
   priority over new parts.
2. **On `SLICE:DONE <branch> <sha>` of part `pi`** (arrives as a notification):
   `$F slice <n> state <id> done branch=<b> sha=<sha> pair=testing`;
   `$F busy <n> rm impl:<id>`; run `$F slice <n> regions <id>`: exit 1 means
   the part touched outside its paths/regions - SendMessage it the lines to
   fix first (no QA yet). Then immediately spawn its QA `qi`:
   ```
   WT_Q=$($WT_SH add <n>-qa-q<k> <part-branch>)     # worktree of the PART branch
   $F qapart <n> set q<k> scope=part criteria=<its criteria> "brief=<area>"
   $F qapart <n> state q<k> running wt=$WT_Q
   Agent(subagent_type: "flow:qa", description: "QA #<n> q<k>", run_in_background: true,
         prompt: "Arguments for the verify skill: `<n> --auto --part q<k> --peer <impl-agent-id>`. WT=<WT_Q>. Branch: <part-branch> @ <sha>. Live mode: your implementer is <impl-agent-id> (SendMessage to it directly).")
   ```
   Record the QA id, then **introduce them**: `SendMessage(to: <impl id>,
   "Your QA is <qa id> (qa:q<k>). Live mode: answer its messages yourself.")`;
   `$F busy <n> add qa:q<k>`. No shared QA environment for part scope (the
   part runs its own `verify:` commands on its branch); the shared env is for
   `int` only.
3. **The pair loop is theirs, not yours** (agent-pipeline, section Live pairs):
   QA FAIL -> QA `SendMessage(to: impl id)` with its FAIL rows verbatim;
   implementer fixes on the part branch, pushes, `SendMessage(to: qa id)` with
   `## Reply to QA` + sha; QA re-verifies. Cap: **3 rounds per pair**, then
   `blocked` with the reason. You **never relay FAIL rows and never fix**.
   You see the traffic in `$F ls` / the talk log, and you react only to:
   - **`SendMessage` to `main`** from QA: `QAPART:PASS|FAIL|BLOCKED <id> <sha>`
     (also in `$F slice <n> show <id>`: `pair=pass|fail|blocked`). Then
     `$F qapart <n> state q<k> done` (`blocked note=<reason>`),
     `$F busy <n> rm qa:q<k>`. The implementer rests: **do not kill it**
     (it answers questions later). Free slot -> start the next `planned`
     part (`$F capacity`).
   - **`ASK: ...` from a part implementer** about something outside its
     paths/regions: route it to the p0 owner (`$F agents <n>`; `SendMessage`
     with "ASK from p<k>: <verbatim>; add it to the contract branch, push,
     answer with the sha"), then tell the asker to rebase. This is the only
     case you relay.
   - A pair silent for a long time with `busy` set: `SendMessage` the
     implementer "status?"; no answer = treat as `failed` per step 3.5.3.
   A completion notification of a resumed agent goes to whoever resumed it
   (the peer), not to you: never rely on it - the `main` message and the
   `flowctl` state are your signals.
4. Part `failed` (second `PIPELINE:FAILED`): as step 3.5.3 (integrator takes
   its paths). Part `BLOCKED` (pair cap): note it, continue; the integrator
   and the final QA decide.

### Integration, int QA, PR

When every part is `pair=pass|blocked` or `failed`:
1. Integrator (`--integrate`): one implementer in the issue WT (a **new** one,
   or the p0 owner if still alive - cheaper, it knows the contract). Because
   shared regions are pre-split the merge of part branches is mostly
   mechanical; its prompt adds "Live mode". The integrator only joins the
   parts and opens the PR - no lint/typecheck/tests/builds: the `int` QA runs
   them next. `$F set <n> impl_agent=<id>`,
   `$F busy <n> add impl`. On `PR: <url>`: `$F busy <n> rm impl`, step 5 table
   (`PR:`), remove part worktrees as 3.5.5.
2. `$F qa-env <n> up branch=<pr-branch>` (shared env, step 4) and one `int`
   QA (`--part int`, scope `int`, prompt with the QAENV lines and
   `--peer <integrator id>`; global checks run wrapped in `flowctl heavy`).
   Introduce the pair as above. The parts' passed criteria are inherited from
   their `QAPART:PASS` rows; `int` grades the global and cross-part criteria
   and regression-checks the integrated tree. `$F qapart <n> merge sha=<sha>
   --post` writes the single QA report when `int` ends.
3. `int` <-> integrator loop exactly like a part pair (3 rounds). `int`'s
   `main` message: `VERIFY:PASS|FAIL|BLOCKED ...` via `QAPART` line; treat it
   as step 5's table says (PASS -> `ready`, step 5.5 with `--merge`; BLOCKED
   -> human). A fix touching a part's code is made by the integrator.
4. Merge (5.5) and `$F done`; free slots; start the next queued item
   immediately - items never wait for each other's QA.

### Items that were not sliced

One pair: implementer `PR:` -> QA spawned at once with `--peer <impl id>` and
the shared env; they talk directly (FAIL rows -> implementer, `Reply to QA`
-> QA), cap 3 rounds, QA reports to `main`. The fix round of step 5 is not
yours in live mode either.

### Load control

- `--agents K` (default 6) caps agents *working*; `$F busy <n> add|rm <role>`
  keeps it honest and `$F capacity` answers. Resting agents (pair done) are
  alive but free the slot.
- Tell every stage in its prompt: heavy commands (full suite, `tsc -b`,
  builds, lighthouse) run as `$F heavy -- <cmd>` (slots = `FLOW_HEAVY_SLOTS`,
  default nproc/4); scoped checks (vitest related / single files,
  `--maxWorkers=2`) run outside it. A pair waiting for a slot shows as waiting
  in the office (`FLOW_ISSUE=<n>` and `--as <role>` are in the stage skills).
- Every `Agent()` prompt in live mode ends with: "Live mode: `FLOW_ISSUE=<n>`,
  your role is `<impl:p1|qa:q1|...>`" - the stage uses it for `flowctl` calls.
