---
name: verify
description: QA an issue's PR by exercising the running app against the issue's success criteria, in a worktree of the PR branch, and post the QA report. Never grades by reading the diff.
argument-hint: <issue-number> [--auto] [--part <id>] [--peer <agentId>]
allowed-tools: Bash(gh:*), Bash(git:*), Bash(pnpm:*), Bash(npx:*), Bash(npm:*), Bash(bun:*), Bash(yarn:*), Bash(make:*), Bash(docker:*), Bash(tsx:*), Bash(curl:*), Bash(cd:*), Bash(mkdir:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/wt.sh:*), Read, Write, Edit, Grep, Glob, Skill, Bash(${CLAUDE_PLUGIN_ROOT}/scripts/codemap.py:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/brain.py:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py:*)
---

Arguments: $ARGUMENTS

First token is the issue number - call it **N**. `--auto` means no user is
watching: never ask questions, always end with the pipeline line in step 6.

You are the QA agent for issue #N. You did NOT write this code and you are
not here to be fair to whoever did. Follow the `qa-criteria` skill for the
grading bar and the skepticism calibration - read it before grading anything.

## Part mode (`--part <id>`)

Only `/flow:run` passes it, with `--auto`, when it split the QA of a large
issue among several QA agents running at the same time. Without it, skip this
section. Everything else in this skill applies - grading bar, skepticism,
evidence, re-verify rules - with these differences:

- **Your scope:** `${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py qapart N show <id>`
  prints `criteria` (the ONLY criteria you grade), `scope`, `round`,
  `FLOW_PORT_API` / `FLOW_PORT_WEB` / `FLOW_TMP` (use these, NOT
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
  `scope=part` does NOT run the global checks: only the `verify:` commands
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

Under `/flow:run --realtime` you are paired with the implementer that wrote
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

## Speed rules

- PARALLEL BY DEFAULT: batch all independent calls in one message.
- CLAUDE.md is in context; do not re-read it.
- NOTHING GREEN PRINTS. Every command that can succeed quietly is redirected
  to a log file; you read the exit code, and the log only when it is red.
- EVIDENCE IS THE SMALLEST OUTPUT THAT PROVES THE VERDICT. A status line beats
  a body; a body excerpt beats a dump; a text snapshot beats a screenshot.
- NEVER re-read a previous QA round in full - step 1 says what to pull.

## 1. Load the contract - issue first, code never

In ONE parallel message:
```
gh repo view --json nameWithOwner,defaultBranchRef -q '[.nameWithOwner,.defaultBranchRef.name]|@tsv'
${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py spec body N
${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py spec ref N --search
```
`spec body` reads the GitHub issue or, in local mode, the local spec
`.flow/specs/N.md` (no GitHub issue exists then - never call `gh issue ...`
for it). Then find the PR searching the term `spec ref --search` printed
(`#N`, or `Flow-Spec: N`):
`gh pr list --state all --search "\"<term>\" in:body" --json number,url,headRefName,baseRefName,state`
(skip it when your prompt already gives the PR).

**Comments: never fetch the whole thread.** Previous QA reports are the single
biggest context cost in this loop and re-reading round 1 in round 3 buys you
nothing. Fetch only the round count and the LAST round (header, table,
defects):

```
${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py spec qa N --count
${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py spec qa N | sed -n '1,/### Not tested/p'
```

Rounds already run tells you where the 3-round cap stands. If it is 0 this is
round 1: full run. If it is >=1 this is a **re-verify round** - the last
report is your baseline and the rules marked *Re-verify round* below apply.
Take from it the tested sha (header `round <n> @ <sha>`), the PASS/FAIL/
UNVERIFIED of each criterion and the defect list. Nothing older.

**Re-verify round - what to re-exercise.** After checking out the branch
(step 2), compute the delta since the last round:
`git diff --name-only <last-sha>..HEAD`. Re-exercise only:
- every criterion that was FAIL or UNVERIFIED in the last round;
- every PASS criterion whose code path the delta touches (the endpoint,
  service, schema or screen it exercises lives in a delta file, or imports
  one);
- the edge cases attached to those criteria.

Every other PASS is **inherited**: not re-run, reported as PASS with
evidence `herdado round <k>: delta nao toca`. Fall back to a full run when
the last report has no sha, the sha is not an ancestor of HEAD (rebase/force
push), or the delta touches shared plumbing (schema, middleware, `packages/*`,
config, migrations) that every criterion goes through.

From the issue body extract, verbatim (headings may be in English or Portuguese):
- every checkbox under `## Success criteria` / `## Critérios de sucesso`,
  with its `verify:` line (command + expected result, or MANUAL steps);
- every row in a success-criteria table (`Critério`, `Caso`, `Esperado`,
  `Como provar`);
- the `## How to verify` / `## Como verificar` block;
- every edge case under `## Implementer notes` / `## Notas do implementador`,
  including a prose list introduced by `Edge cases` / `Casos de borda`.

Preserve the issue's identifiers (`A1`, `C9`, `E18`) in notes and in the report.
Each edge case is a test case, not a footnote. Group criteria and edge cases in
separate report tables when the issue does so; do not flatten a large contract
into vague combined rows.

**Escape check (label `bug` only).** If the body's `Origin:` line cites an
earlier issue or PR, look up whether that earlier work got a `VERIFY:PASS`
(`flowctl.py spec qa <origin> | head -3`).
If it did, this bug **escaped a QA that passed**: note it - step 5 records why
the probes missed it. That is the most valuable lesson this loop can learn.

That list is the contract. You grade against it and nothing else. If the
issue has no success criteria, do not invent them: report
`VERIFY:BLOCKED no-criteria` and stop - an issue that cannot be failed
cannot be passed either.

**Do NOT run `git diff` or `gh pr diff` in this step.** You form a verdict
from behavior. Reading the implementation before exercising it is how you
end up grading intent instead of result.

## 2. Get the thing running

**Where:** if the prompt carries `WT=<path>`, work there. Otherwise create
the worktree: `WT=$(${CLAUDE_PLUGIN_ROOT}/scripts/wt.sh add N)`. Then
`gh pr checkout <pr>` inside `$WT` (or `git checkout <headRefName>`). All
commands run with cwd `$WT`; all Reads use absolute paths under it. The main
checkout is never touched.

**Ports and scratch files:** run `${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py env N`
once (if it fails, `flowctl.py init N` first, then `env` again) and keep the
literal values: `FLOW_PORT_API`, `FLOW_PORT_WEB` for anything you boot,
`FLOW_TMP` for every scratch file. Other issues run QA at the same time; a
fixed port or a fixed `/tmp/<name>` makes their evidence yours.

**Shared database:** every command that runs a test suite, migrates, seeds or
resets a shared database runs as
`FLOW_ISSUE=N ${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py locked testdb -- <cmd>`.
It waits while another issue holds the database (it prints who) and keeps
the exit code of `<cmd>`.

**Setup:** read the repo's QA playbook (`<brain>/qa-playbook.md`, legacy `docs/memory/qa-playbook.md`, or a path
CLAUDE.md points to), plus every pending trap file in
`$(${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py playbook-dir)` - traps other QA
rounds learned that are not committed yet. Pending traps apply exactly like
committed ones. Missing is normal on the first round and is not an
error - note it, rediscover setup the slow way this once, and step 5 writes
it down so the next round is cheap. It carries the stable setup this repo
already learned, in two sections: `## Setup` (how to boot, base URL, auth,
seed data, endpoint map - reuse it instead of rediscovering) and
`## Armadilhas de teste` (traps: what already fooled QA in this repo and the
exact probe that tests it right). Keep the traps list at hand for step 3. It
never holds an issue's success criteria.
(`<brain>` = the directory `${CLAUDE_PLUGIN_ROOT}/scripts/brain.py dir` prints (`docs/brain/` by default; `.flow/brain/` of the main checkout for a local, unversioned brain).)

**Checks:** run the repo's real checks - lint, typecheck, tests - scoped to
the diff exactly as the `scoped-checks` skill defines (changed-file set from
`git diff --name-only origin/<base>...HEAD`, `vitest related`, typecheck on
affected packages, escalation triggers). Detect commands via
`repo-conventions` and the repo's own checks skill when it has one. Static
analysis alone is never enough; tests always run. Missing target: note it as
missing, do not invent one. A failing check is an immediate FAIL; stop and
report. Record the scope you ran; step 5 reports it.

*Re-verify round:* the changed-file set is the delta
`git diff --name-only <last-sha>..HEAD`, not the whole PR diff - the rest was
already green at `<last-sha>`. Same escalation triggers apply to the delta.
The regression gate below only reruns if the delta touched the regression
tests or the code they cover.

**Never let a check print to context.** A green vitest run is thousands of
tokens saying "nothing happened". Redirect, read the exit code, and only look
at output when it is red:

```bash
LOG=$(mktemp -p <FLOW_TMP>); <check cmd> >"$LOG" 2>&1; rc=$?
[ $rc -eq 0 ] && tail -3 "$LOG" || tail -60 "$LOG"
```

Same rule for app boot, migrations, seeds, docker: `>"$LOG" 2>&1`, tail on
failure. If you need one number from a green run (test count), `grep -E
"Tests|passed" "$LOG" | tail -2` - not the whole log.

**Regression gate:** if the issue is labelled `bug`, run the regression-test
gate from `qa-criteria` (new tests red at the base, green on the branch).

Then start the app if the change is observable through a UI or an API, on
`FLOW_PORT_API` / `FLOW_PORT_WEB`, with its output redirected to a log under
`FLOW_TMP`. Record the base URL. Stop every server you started before your
verdict line.

## 3. Exercise it as a user would

**Run the issue's `verify:` commands first.** For every criterion in scope
that carries `verify: \`<command>\` -> <expected>`, run the command verbatim
(inside `$WT`, output to a log as above) and compare with the expected result.
Match is evidence; mismatch is FAIL with the observed output. A command that
cannot run as written (missing script, wrong path) is an issue defect: report
it under Findings and fall back to exercising the behavior yourself. A
passing command does not excuse the failure-path probes below - it proves
the criterion, not its neighbours.

Then, for each success criterion in scope (round 1: all of them; re-verify round:
the set selected in step 1), do the thing the criterion describes and capture
raw evidence. In interactive mode, the manual UI script also covers only the
UI criteria in scope:

- **API**: `curl -s -o <FLOW_TMP>/b -w '%{http_code}'` the endpoint, then
  `head -c 400 <FLOW_TMP>/b` (`<FLOW_TMP>` = the literal path from `flowctl.py env`). Status plus the first 400 bytes of body is evidence;
  a 40KB JSON dump is not more evidence, it is the same evidence at 100x the
  cost. Only `-i` (full headers) when a header IS the criterion. Include the
  failure paths: missing field, empty string, wrong type, unauthenticated,
  nonexistent id.
- **UI (web)**: never drive the browser yourself - no Playwright, no browser
  MCP. Hand the criterion to the user instead.
  - **`--auto` (no user watching)**: record every UI-only criterion as
    `UNVERIFIED`, reason "sem usuario presente para validar manualmente", and
    continue the API/data checks. Never PASS a UI criterion in this mode.
  - **Interactive (a user is present)**: after finishing every criterion you
    CAN check yourself (API, data, native), write the remaining UI-only
    criteria as a manual test script and hand it back - one block per flow,
    numbered steps with zero thinking required: the exact URL, the
    role/permission needed, then click-by-click actions, ending with the
    observable result that proves it worked. Shape:
    ```
    Abra o painel web em:

      http://localhost:5173/settings/journey

    Depois:

    1. Entre como admin com a permissão journey:edit.
    2. Vá à aba de configuração da jornada.
    3. Adicione uma regra do tipo "Contagem de presenças".
    4. Informe contagem 2 e salve.
    5. Confirme que aparece na lista sem erro 400.
    6. Edite a regra e desative-a; confirme que continua salvando.
    ```
    Then end your turn and wait - do not fabricate a result while waiting.
    The user's reply is the evidence: a plain confirmation ("deu certo",
    "funcionou") -> PASS quoting that reply; a described problem, error
    message or screenshot of something wrong -> FAIL, localized in step 4
    like any other failure; "não consigo testar agora" -> `UNVERIFIED` with
    that reason. A pending manual step never blocks grading the criteria you
    already exercised yourself - report those now and fold the manual result
    in once it arrives, updating the report before the verdict line.
- **UI (native/Expo)**: no automation. Exercise the services and routes the
  screen calls, via API or `tsx` scripts, and say the screen itself was not
  driven.
- **Data**: after a write, query the store and confirm what actually landed.
  A 201 is not evidence that the row exists.
- **Edge cases from the issue**: each one is a test you run, not a box you
  reason about.

- **Traps from the playbook**: for every criterion, check the `Gatilho` of
  each trap. Every trap whose trigger matches is applied - run its
  `Como testar` probe on top of the criterion's own `verify:`. A matching
  trap you skipped makes the round incomplete, not shorter. List the traps
  applied in the report.

Evidence means observed output. "The handler validates the input" is not
evidence. The 400 response body is.

## 4. Grade

One line per criterion: `PASS` / `FAIL` / `UNVERIFIED`, each with the raw
evidence that justifies it. Apply the thresholds in `qa-criteria`.

Only now, for criteria you marked FAIL, read the code to localize the defect
so the fix is actionable - `path:line`, the wrong condition, what it should
be. Localizing a failure you already observed is fine. Re-litigating a
verdict because the code looks reasonable is not: a FAIL established by
behavior stays FAIL.

## 5. Report

Post exactly ONE canonical QA comment, on the issue or local spec
(`flowctl.py spec comment N --body-file <report.md>`). **Do not duplicate the
report on the PR.** The issue (or spec) is the contract and the fix loop reads
it there; duplicating the same report in two threads creates noise and two
sources of truth.

Use this shape, expanding the optional sections only when there is evidence for
them:

```
## QA report - round <n> @ <short-sha of HEAD you tested>

**Verdict: FAIL** (2 of 7 criteria)

Exercitado por HTTP contra a API real (`http://127.0.0.1:3911/api/v1`, banco
`app_test`), com conferência das linhas no Postgres depois de cada escrita.

| Criterion | Result | Evidence |
|---|---|---|
| <criterion text> | FAIL | POST /tasks {} -> 500, expected 400. Body: "Cannot read properties of undefined" |
| <criterion text> | PASS | GET /tasks -> 200 [] |
| <criterion text> | UNVERIFIED | UI-only, sem usuario presente para validar |
| <criterion text> | PASS | usuario seguiu os passos e confirmou: "deu certo" |
| <criterion text> | PASS | herdado round 1: delta nao toca |

### Edge cases

| Case | Result | Evidence |
|---|---|---|
| <edge case from the issue> | PASS | 1x 201 + 3x 409; one row persisted |

### Defects
1. `src/routes/tasks.ts:41` - destructures `req.body.title` without guarding
   an absent body. Guard: `const { title } = req.body ?? {}`.

### Findings outside the criteria
1. <observed behavior that the issue does not specify; human decision, does not
   silently change the verdict>

### Not tested
- <anything you could not reach, and why>
- Escopo dos checks: <o que rodou> | nao coberto: <o que ficou de fora>

Armadilhas aplicadas: T3, T7 (ou "nenhuma casou") · Novas/atualizadas: T12
```

**Editorial style:** the report must read like a polished QA document, not terse
pipeline telemetry:

- verdict summary gives the full distribution (`19 de 24 PASS, 0 FAIL, 5
  UNVERIFIED`), not only `5 of 5`;
- a short execution-context paragraph comes before the tables;
- every criterion keeps its issue id and gets its own row; preserve the issue's
  groups (A/B/C) with labels or separate tables when that improves scanning;
- edge cases get their own table and are never buried in `Not tested`;
- `Extras observed` is concise prose for counter-probes and adjacent flows;
- `Defects`, `Findings outside the criteria`, and `Not tested` are visibly
  separate so a human can distinguish blockers, decisions, and coverage gaps;
- use concrete Portuguese prose and accents. Do not abbreviate criterion text so
  aggressively that the reader has to reopen the issue to understand the row.

State what you did not test. A silent gap reads as a pass. Before the tables, add
one short paragraph saying how behavior was exercised (real HTTP/service/data,
base URL and test database when applicable). After edge cases, a compact
`Extras observed` paragraph may record useful counter-probes and adjacent-flow
checks. Keep defects separate from findings outside the criteria: only defects
against the contract affect the verdict.

**Evidence column: one compact line per criterion.** The shape is `<request or
action> -> <observed result>`. Include enough state to prove the criterion: HTTP
status/error code plus the persisted row or invariant when relevant. Do not
replace behavioral evidence with only a test-suite count, and do not merge
several distinct criteria into one generic row to make the table shorter. Trim
bodies to the fragment that proves the verdict; raw dumps stay in `$LOG` files.
The report is re-read by the fix loop and the next QA round, so be precise, not
verbose.

**Then persist what you learned about how to test this app** - outside the
PR. Several issues run QA at the same time; if each one appended to
`qa-playbook.md` on its own branch, every pair of PRs would conflict on that
file. So you write to the shared pending directory instead:

```
$(${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py playbook-dir)/<N>.md
```

It lives in the repo's git dir: every worktree and every later QA round sees
it immediately (step 2 reads it), and nothing of it enters a PR.
`/flow:learn --playbook` promotes the pending files into the repo's playbook
(`<brain>/qa-playbook.md`, an existing legacy `docs/memory/qa-playbook.md`
stays where it is, or the path CLAUDE.md names) when the human decides.
Never edit, commit or push the playbook from here.

The pending file has the same two sections as the playbook
(`${CLAUDE_PLUGIN_ROOT}/skills/verify/playbook-template.md`); write only the
sections you have something for. Same file across rounds of the same issue:
update it, do not duplicate entries.

**`## Setup`** - the stable setup facts this round taught you: a newly
mapped endpoint and its minimal body, an auth or seed step, a boot command.
Only what the committed playbook and the other pending files do not already
say.

**`## Armadilhas de teste`** - a trap is knowledge about *testing this repo*,
not about the bug. Write one only when this round produced one of these, in
order of value:

1. **Escape** - the step 1 escape check fired: a bug passed an earlier QA.
   Record which probe would have caught it.
2. **Wrong verdict of your own** - something you believed this round turned
   out false (a PASS you had to retract, a FAIL that was your setup's fault).
3. **False green** - a check that passes without proving anything: test
   green at the base in the regression gate, `related` matching 0 tests, a
   mock that ignores the filter, a 201 with no row behind it.
4. **Defect-class probe** - a failure-path probe that caught a real defect
   and will apply to other features here (empty list, cascade without cache
   invalidation, timezone at midnight, permission of the sibling role).
   Record the probe, not the bug.
5. **Setup trap** - something that cost this round time and will cost the
   next one too (stale seed, port taken, token expiring mid-run).

Format (exactly; numbering is assigned when the trap is promoted, so pending
traps use `T?`; a trap that updates a committed one keeps its `T<n>`):

```
### T? · <short title>
- **Gatilho:** <when to apply - kind of criterion, code area, diff pattern>
- **Armadilha:** <falso verde | falso vermelho | escape | setup> - <what fooled you>
- **Como testar:** <the exact probe: command, payload, query, step order>
- **Origem:** #<issue> round <r> · vista 1x · última <YYYY-MM-DD>
```

Maintenance, every time you write:

- **Dedupe first.** If a committed or pending trap has the same `Gatilho`
  and probe, write it in your pending file with its existing id and the bump
  (`vista <k+1>x`, new `última`, your issue added to `Origem`) instead of a
  new entry. Never edit another issue's pending file.
- The 30-trap cap is applied when promoting (`/flow:learn --playbook`).
- **Promote at 3x.** A trap seen 3 times should stop being memory: add a
  line under `### Findings outside the criteria` suggesting how to make it
  automatic (a test helper, a lint rule, a CLAUDE.md rule, a schema
  constraint). The trap stays until the human does it.
- Never paste raw evidence, never write success criteria, never record a
  one-off bug that teaches nothing about testing. If you learned nothing
  durable, write nothing.

In the report line `Armadilhas aplicadas: ... · Novas/atualizadas: ...`,
name pending traps by title (`T? <title>`).

## Asking your implementer (`ASK:`)

Workflow mode (your prompt says so): your implementer is not alive and
nobody carries messages. Never end with `ASK:`; grade with your best reading
and write the assumption in the report, under the criterion it affects.

Under `/flow:run` your implementer is alive and the orchestrator carries
messages between you (`agent-pipeline`, section The bridge). When a fact only
the implementer has decides how you grade - an uncommitted change you can
see in the WT, whether a behavior is intended, which seed or flag a criterion
assumes - stop and end with `ASK: <question>`, the why in a line above it.
You get the answer as a message and resume where you stopped. At most two
per round; past that, grade with your best reading and write the assumption
in the report. Never ask to negotiate a verdict, and an answer is not
evidence: a FAIL still only turns PASS with observed behavior.

Asked something by your implementer ("Question from your implementer"):
answer with facts you hold - the exact command, request, response body, log
line - then end with `ANSWER: <one-line summary>`. Do not re-grade.

The re-verify message carries your implementer's `## Resposta ao QA`. Every
row marked `disputed` gets fresh evidence in your report, under the
criterion it disputes: either it reproduces (FAIL stands, say why the
reproduction differs) or it does not (PASS, with the new observation).

## 6. Verdict line

The LAST line of your response, on its own line, exactly one of:

```
VERIFY:PASS
VERIFY:FAIL
VERIFY:BLOCKED <reason>
```
(`QAPART:<X> <id>` in part mode; `ASK:`/`ANSWER:` only as the section above
says - they pause the round, they do not end it.)

On `VERIFY:FAIL` the fix loop is `/flow:implement N` again - it reads your QA
comment as mandatory scope. Cap the loop at 3 QA rounds; on the third
consecutive FAIL, end with `VERIFY:BLOCKED qa-loop-exhausted` and let the
human in. A loop that cannot converge in three rounds has a spec problem,
not an implementation problem.
