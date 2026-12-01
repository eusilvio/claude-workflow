# Part, live and shared-environment QA

Loaded on demand by the `verify` skill when the prompt has `--part`, `--peer` or `QAENV:UP`.

## Part mode (`--part <id>`)

Only `/flow:run` passes it, with `--auto`, when it split the QA of a large
issue among several QA agents running at the same time. Without it, skip this
section. Everything else in this skill applies - grading bar, skepticism,
evidence, re-verify rules - with these differences:

- **Your scope:** `${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py qapart N show <id>`
  prints `criteria` (the only criteria you grade), `scope`, `round`,
  `FLOW_PORT_API` / `FLOW_PORT_WEB` / `FLOW_TMP` (use these, not
  `flowctl.py env N`: other parts of the same issue run next to you),
  `report_path` and `others` (criteria other parts grade - never touch them).
- **Your worktree:** with a shared environment (`shared_env` in `qapart
  show`, section Shared QA environment) you test against it and need no build
  of your own. Without one, the worktree in `WT=` is yours alone; build and
  boot there on your ports.
- **Edge cases:** grade the ones attached to your criteria. Scope `int`
  grades the global checks (step 2: lint, typecheck, full suite, build),
  its criteria (usually the cross-cutting ones: end-to-end flow, lint/types
  green, bundle, i18n parity) and every edge case no part owns. A part
  `scope=part` does not run the global checks: only the `verify:` commands
  and probes of its own criteria.
- **Re-verify round:** apply the step 1 rules to your criteria only; rows you
  inherit still go in your table, marked `herdado round <r-1>`.
- **No comment on the issue.** Write your partial report to `report_path`
  with exactly these sections (the orchestrator merges every part into one
  `## QA report` mechanically - headings and table columns must match):
  ```
  ### Context
  <one paragraph: how you exercised your criteria, ports, data>
  ### Criteria
  | Criterion | Result | Evidence |
  |---|---|---|
  | C7 <criterion text> | PASS | <action -> observed> |
  ### Edge cases
  | Case | Result | Evidence |
  |---|---|---|
  ### Defects
  1. `path:line` - problem - suggested fix
  ### Findings outside the criteria
  1. ...
  ### Not tested
  - ...
  ### Traps
  T3, T12
  ```
  Every criterion of yours gets a row starting with its id. Traps you learn
  still go to the pending playbook file (step 5), appended - other parts
  write to the same file.
- **Last line:** `QAPART:PASS <id>`, `QAPART:FAIL <id>` or
  `QAPART:BLOCKED <id> <reason>` - not a `VERIFY:` line; the merged verdict
  is the orchestrator's.

## Live mode part QA (`--peer <agentId>`, `flowctl.py get N live` = 1)

Under `/flow:run --live` (or `--realtime`) you are paired with the implementer that wrote
your part (`--peer` is its agent id; your role is `qa:<id>`, `FLOW_ISSUE=N`).
You test a **part branch** in your own worktree (`WT=`), alone, as soon as
the part is done: no shared QA environment (that is for scope `int`), no
global checks, only the `verify:` commands and probes of your criteria on
that branch - which typechecks and passes its tests standalone by contract.
Announce: `$F busy N add qa:<id>` while working, `rm` when you rest; heavy
commands (full suite, `tsc -b`, builds, lighthouse) as `FLOW_ISSUE=N
FLOW_AGENT=qa:<id> $F heavy -- <cmd>`, scoped checks outside it.

The loop, directly with your implementer (`SendMessage(to: <peer>)`), each
message logged with `$F talk N qa:<id> <impl role> <fail|ask|pass> "<text>"`:
1. Write the partial report (Part mode) and `$F qapart N state <id> running`.
2. All PASS -> go to the end below.
3. Any FAIL/defect -> `SendMessage(to: <peer>)` with your FAIL rows and
   defects **verbatim, with their evidence**, `$F slice N state <part>
   pair=fail`, and end your turn with `WAIT: <impl role> fix of <criteria>`.
   The implementer's reply arrives as a message (its completion is delivered
   to you, not to the orchestrator): `git pull` the part branch, re-verify
   per the re-verify rules (every failed criterion from scratch, every
   `disputed` row with fresh evidence, passed criteria touching the same
   code). Back to step 2.
4. **Cap: 3 rounds.** A third FAIL = `blocked` with the reason
   (`qa-loop-exhausted` or the dispute).
5. **End of the pair:** `$F slice N state <part> pair=<pass|fail|blocked>`,
   `$F qapart N state <id> done` (`blocked note=<reason>`), `$F busy N rm
   qa:<id>`, then **`SendMessage(to: "main")`** with
   `QAPART:PASS|FAIL|BLOCKED <id> <sha tested>` (+ one line of reason on
   BLOCKED/FAIL), and make that same text your last line. The orchestrator
   may never see a resumed agent's completion; the message and the flowctl
   state are what it reads. You stay alive afterwards (the integrator or a
   merge gate may ask you something).

For the `int` QA of an integrated PR the same loop runs against the
integrator, with the shared environment and the global checks of Part mode.
A part that is not live (no `--peer`) behaves as Part mode says.

## Shared QA environment (`QAENV`)

Under `/flow:run`, when the repo has a QA recipe (`.flow/qa-env.sh`), the
orchestrator builds and boots the PR ONCE and every QA agent tests against
it. Your prompt then carries the `QAENV:UP` lines (`QAENV_WT`, `QAENV_SHA`,
`FLOW_PORT_API`/`FLOW_PORT_WEB`, URLs such as `WEB_URL`); in part mode,
`qapart show` carries the same under `shared_env`. Then:

- **Skip the build and boot of step 2.** Exercise the URLs you were given.
  Still run `flowctl.py env N` (or `qapart show`) for your `FLOW_TMP`.
- **The shared worktree is read-only for you.** Run `verify:` commands and
  probes with cwd `QAENV_WT`, but never edit a file there, never `git
  checkout`/`stash`, never install, never stop or restart a server. Other QA
  agents test the same tree at the same time.
- **Your data is yours.** Create the users, orgs, projects you need with your
  part id in the name (`qa-<N>-<part>-...`) and only touch those; never reset
  or reseed shared data. Commands that migrate, seed or reset the test
  database still go through `flowctl.py locked testdb`.
- **The regression gate** (`qa-criteria`: checkout of base sources) never
  runs in `QAENV_WT`: do it in the issue WT (`WT=` of your prompt) or in a
  worktree of your own (`wt.sh add <N>-qa-<part> <pr-branch>`).
- **The app went down or answers with an old sha** (`QAENV_SHA` differs from
  the PR head): retry once, then end with `ASK: qa-env <what you saw>`; the
  orchestrator rebuilds it and answers. Never boot a second copy on the same
  ports.
- **`QAENV:FAILED` in your prompt** means the orchestrator's boot failed: run
  step 2 yourself as usual. If it fails for you too, that is evidence: the
  log goes in the report and the criteria that need the app FAIL or BLOCK as
  the grading bar says.
