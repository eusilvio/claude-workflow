---
name: run
description: Orchestrate the flow pipeline for one or many items - existing issues (#N), descriptions (fix:/feat:) or a backlog file. Writes specs through flow:spec, gates each issue, schedules implement + QA in parallel without file overlap, runs the fix/QA loop and stops every item at "ready to merge" or with the reason it needs a human. With --merge, squash-merges each item whose QA passed clean and removes its worktrees. With --workflow, specs and each issue's implement/QA loop run as Workflows instead of background agents.
argument-hint: <#N | "fix: ..." | "feat: ..."> ... [--backlog <file>] [--local] [--jobs K] [--parts P] [--no-slice] [--auto] [--merge] [--headless] [--realtime] [--agents K] [--workflow]
allowed-tools: Bash(gh:*), Bash(git:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/wt.sh:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/live.py:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/codemap.py:*), Read, Write, Grep, Glob, Agent, SendMessage, AskUserQuestion, Skill, Workflow
model: opus
---

Arguments: $ARGUMENTS

You are the **orchestrator** of the flow pipeline. You do not write specs,
code or QA reports: named subagents do, each in its own context. Your job is
the part that needs a single head that sees every item at once:

- what runs now, what waits, and why;
- reading each stage's pipeline line and deciding the next step;
- the fix/QA loop and when it has stopped being worth running;
- telling the user, in one board, where everything stands.

Mechanical state lives in `flowctl.py`, not in your memory - it survives a
restart and every stage reads the same values. Call it for every state change.
`F=${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py` and
`WT_SH=${CLAUDE_PLUGIN_ROOT}/scripts/wt.sh` below.

## Rules that never bend

- **Never merge, never push to the default branch, never close an issue** -
  except through `$F merge`, and only when the user passed `--merge` (step
  5.5). Without it the chain ends at `ready`; `/flow:merge` is the human's.
- **Never do a stage's work yourself.** Not even "a quick fix" between QA
  rounds: the implementer fixes, QA grades. The separation is the product.
- **Never infer a verdict from prose.** Only the last line of a stage's
  report counts (table in step 5). No line = `PIPELINE:FAILED no-verdict`.
- **Never override a subagent's `model`.** Each agent definition owns it.
  Three FAILs mean a spec problem; a bigger model implements a wrong spec
  just as faithfully.
- **Subagent reports do not reach the user.** Every verdict you relay carries
  its evidence: the failing criteria, the reason, the URL.

## 0. Parse and load

Arguments:
- `#N` or `N` - an existing issue.
- `fix: <description>` / `feat: <description>` - an item that needs a spec
  first (`fix` -> issue skill, `feat` -> feature skill).
- `--backlog <file>` - read pending items with
  `$F backlog <file> pending` (`line<TAB>kind<TAB>description`); remember the
  line of each item to mark it at the end.
- `--local` - no GitHub issues: each item's contract is a local spec in
  `.flow/specs/<n>.md` of the main checkout, not versioned. Run `$F spec init`
  once now. A repo where `$F spec mode` already prints `local` works the same
  without the flag. Every read and write of an item's contract in this run
  goes through `$F spec ...` (`body`, `qa`, `edit`, `comment`), which serves
  issues and local specs alike - so never call `gh issue ...` directly here.
- `--jobs K` - maximum items in implement/QA at the same time (default 3).
- `--parts P` - maximum implementers working on ONE issue at the same time
  when you split it (default 4; step 3.5). `--no-slice` - never split, neither
  the implementation nor the QA: one agent per stage, as before.
- `--realtime` - the user watches the run as a 3D office: each issue is an
  agent walking to the sector of its stage, one small agent per part, and a
  waiting room for agents not yet started. In step 0, run
  `${CLAUDE_PLUGIN_ROOT}/scripts/live.py start --open --model <your own model id>`
  once (the office shows the model on every figure; the others come from the
  agent definitions) and give the user the printed URL. `flowctl.py` writes the office events by itself.
  **`--realtime` also switches the pipeline to live mode (section 4.6):
  agents never wait for unrelated parts, each implementer hands its part to
  its own QA and the two talk directly.** Ignored (office only, old
  behavior) with `--no-slice`. When the run ends (step 8), stop it:
  `${CLAUDE_PLUGIN_ROOT}/scripts/live.py stop`. Ignored with `--headless`.
- `--agents K` - live mode only: at most K agents *working* at the same time
  (default 6; resting agents do not count), see 4.6.
- `--merge` - the user wants every item whose QA passed clean merged into its
  base without asking: step 5.5. Clean means CI green, the last QA report
  PASS on the PR head with no `UNVERIFIED` row, your diff review without a
  critical finding, and no conflict. Anything short of that stops the item at
  `ready` with the reason, exactly as without the flag.
- `--auto` - the user accepts your recommendations: **never call
  `AskUserQuestion`**. At every point where you would ask (open decisions at
  the gate, a criterion that cannot be fixed in code, spec-suspect, anything
  else), take the option you would mark "(Recommended)", record it where the
  question would have been answered (step 2 says how for the gate; otherwise
  a comment on the issue starting `Decisão automática (--auto):` with the
  question, the options and the choice) and go on. Every such choice goes in
  the final report under "Decidido no --auto", so the user can reverse it
  before `/flow:merge`. What `--auto` does NOT change: the chain still stops
  at `ready`, never merges, and a `NEEDS USER:` that needs something only a
  human has (a credential, an account, a payment) still stops the item.
  `--agent` in the arguments is a leftover of the stage skills: ignore it.
- `--workflow` - the stages run inside **Workflows** instead of background
  agents: one `flow-specs` run for the descriptions (step 1) and one
  `flow-item` run per issue (implement -> QA -> fix loop, section 4.7). The
  user typed the flag, so that is their opt-in to the Workflow tool. Implies
  `--no-slice`; with `--realtime` you get the office only, never live mode.
  Ignored with `--headless` (a Workflow runs in the background and its
  notification may never arrive in `claude -p`): run the waves and say so in
  the final report.
- `--headless` - no user and no notifications (`claude -p`, `pipeline.sh`).
  Implies `--auto` for every choice that has a recommendation.
  Changes how stages are spawned (step 4) and what happens at gates (step 2).

In ONE parallel message:
```
gh repo view --json nameWithOwner,defaultBranchRef -q '[.nameWithOwner,.defaultBranchRef.name]|@tsv'
$F ls
```
Resolve the base branch as the `pr-delivery` skill says (CLAUDE.md rule,
user's request, else the default branch). Keep REPO and BASE.

**Resume.** `$F ls` lists items already in the flow from a previous session.
Those in `implement`/`qa`/`fix` have no live agent anymore. Adopt them into
this run (step 6 says how to restart each stage) unless the user named only
other items - then leave them alone and mention them in the first board.

## 1. Specs (descriptions only)

Spawn one `flow:spec` per description, up to `--jobs` at a time, all in the
same message:

```
Agent(subagent_type: "flow:spec", description: "Spec: <short>",
      prompt: "Arguments for the issue skill: `<description>`")      # fix:
Agent(subagent_type: "flow:spec", description: "Spec: <short>",
      prompt: "Arguments for the feature skill: `<description>`")    # feat:
```

In local mode append ` --local` to the arguments and, for a backlog item,
the line `Backlog source: <file>:<line>` to the prompt (it goes into the
spec's `--source`).

**With `--realtime`**, a spec has no issue number yet and the office only
draws items in `flowctl`: register a placeholder per description *before*
spawning its spec - `$F init 9000<k> stage=spec kind=<fix|feat> note="spec:
<short>"` (k = 01, 02...) - so the spec agent shows in the SPEC sector. When
its `ISSUE:<n>` (or `SKIPPED`/`FAILED`) arrives, `$F done 9000<k> done` before
`$F init <n>`.

**With `--workflow`**, do not spawn them: start ONE Workflow with
`scriptPath: ${CLAUDE_PLUGIN_ROOT}/workflows/flow-specs.js` and `args` = an
array of `{ kind: "fix" | "feat", description, local, source }` (source =
`<file>:<line>` for a backlog item), end your turn and wait for its
notification. It returns one `{ description, line, files }` per item: `line`
is the spec's last line and `files` its `FILE:` lines - read them as below.

Specs run in the foreground (they are the input of everything else). From
each report take the last line and the `FILE:` lines:

- `ISSUE:<n>` -> `$F init <n> stage=queued kind=<fix|feat> source=<backlog-line or "">`
  and `$F files <n> <paths...>`.
- `PIPELINE:SKIPPED|FAILED <reason>` -> no issue exists; record it for the
  final report (and mark the backlog line `?` or `!`).

For existing issues: `$F init <n> stage=queued`, then read the body once
(`$F spec body <n>`) and register every repo path it
cites with `$F files <n> ...` (paths in backticks or `path:line` form).

## 2. Gate each issue before it costs an implementation

`$F gate <n>` checks the body: success criteria exist, open decisions all
carry a `Recommended resolution:`, nothing is `NEEDS USER:`, the issue is
open. It prints `WARN` / `FAIL` lines and `GATE:PASS`.

- `GATE:PASS` (WARNs allowed) -> stays `queued`. Keep each WARN for the
  board: a criterion without `verify:` is one QA will grade by improvisation.
- FAIL on open decisions:
  - **interactive** - ask the user. ONE `AskUserQuestion` per issue with its
    unresolved items (your recommendation first, marked "(Recommended)").
    Write the answers into the issue body as `Recommended resolution:` lines
    (write the new body to a file under `$F dir`, then
    `$F spec edit <n> --body-file <file>` - it patches the GitHub issue
    through the REST API, or rewrites the local spec), then rerun the gate. Several
    issues waiting on answers: ask while the others already run.
  - **`--auto`** - do not ask. For each unresolved item take the
    recommendation the issue proposes ("Proposta", "Recommended", the
    spec's default) or, when it proposes none, your own, and write it into
    the body as `Recommended resolution: (auto, <YYYY-MM-DD>) <choice>` the
    same way as above; then rerun the gate. A `NEEDS USER:` item: decide it
    the same way when it is a product choice; when it needs something only a
    human has (credential, account, payment, a legal sign-off), the item is
    `$F done <n> skipped` + `note="needs-user: <what>"`.
  - **headless** - as `--auto`, except an item with no recommendation
    anywhere is `$F done <n> skipped`, `note="open-decisions"`; the
    questions go to the final report.
- FAIL on missing criteria -> `$F done <n> blocked`, `note="no-criteria"`.
  An issue that cannot fail cannot pass; the spec has to be fixed.
- FAIL because the issue is closed -> drop it, say so.

## 3. Schedule

An item may start when ALL hold:
- fewer than `--jobs` items are in `implement` / `qa` / `fix`;
- `$F overlap <n>` exits 0 (no running item touches a file it cites). On
  exit 1 it prints who conflicts: the item waits for that one to reach a
  terminal state, then is re-checked. Two items editing the same file in
  parallel produce two PRs that conflict with each other - serial is
  cheaper.

Pick queued items in the order the user gave them. Start each one:

```
WT=$($WT_SH add <n> [<base> when not the default branch])
$F set <n> stage=implement wt=$WT round=0
```

Then decide the cut (step 3.5) before spawning anyone. A split issue still
counts as ONE item against `--jobs`; its parts are limited by `--parts`.

## 3.5 Slice - you read the issue and split the work

This is the orchestrator's judgment, not the spec's and not the
implementer's: you have the issue body (step 1) and the whole board. A large
issue implemented by one agent takes 40-60 minutes of wall clock; cut into
independent parts it takes the time of the largest part plus integration.

**Split only when ALL hold** (otherwise one implementer, as before):
- not `--no-slice`, and the item is not a `fix:` (bugs are narrow);
- the issue's map (Lives in / Neighborhood / Integration points / paths in
  backticks) spans **3 or more areas** - an area is a top-level unit of the
  repo: `packages/<x>`, `apps/<y>`, `services/<z>`, `src/<module>`;
- at least 2 of those areas carry success criteria of their own (a criterion
  belongs to the area its `verify:` runs in or whose files it names);
- the areas can be built against a contract written first: each part needs
  from the others only types, signatures and stub exports, never behavior
  that only exists when the other part is done.

**How to cut** (read the issue once more, carefully - a bad cut costs more
than no cut):
1. **Parts = areas grouped by dependency.** 2 to `--parts` parts. Put an area
   that is tiny (1-2 files) in the part that consumes it. Each part gets the
   path prefixes it owns (directories, not single files, unless the area is
   one file), the criteria ids it must make true, and a 2-4 line brief: what
   it builds, what it consumes from the contract, what it exposes.
2. **Contract (`p0`)** when parts consume each other: the type/schema/protocol
   files and public signatures they share. Its paths are exclusive to `p0`;
   parts read them, never edit them. No contract needed when the parts are
   truly independent - skip `p0`.
3. **Shared files are nobody's part**: lockfile, root and package
   `package.json`, workspace/lint/ts config, generated files (route trees),
   i18n dictionaries, barrel `index.ts` that several parts extend. The
   integrator applies them from the parts' requests.
4. **Criteria that span parts** (end-to-end flow, "lint/types green",
   bundle size, i18n parity) belong to the integration, not to any part.

Record it, then check it:
```
$F set <n> branch=<type>/<n>-<slug>            # issue branch, from the title
$F slice <n> set p0 role=contract paths=<a/,b/> criteria=<ids> "brief=<...>"
$F slice <n> set p1 role=part paths=<...> criteria=<...> "brief=<...>"
...
$F slice <n> check                              # exit 1 = two parts own the same path, or a part owns a shared file
```
Quote every `paths=` argument (zsh expands `**`). Fix the cut until `check`
passes; if it cannot pass without merging parts, merge them - and with fewer
than 2 parts left, `$F slice <n> clear` and use one implementer.

Tell the user the cut in the board line: `#<n> implement - 3 partes: p1
exporter+native-export (C1-C17), p2 hooks (C4-C8), p3 web (C19-C23)`.

**Run it:**
1. **Contract first** (only with `p0`): one implementer in the issue WT,
   prompt "Arguments for the implement skill: `<n> --auto --contract`.
   WT=<WT>. Base branch: <base>."; `$F slice <n> state p0 running`. On
   `CONTRACT:DONE <branch> <sha>`: `$F slice <n> state p0 done sha=<sha>
   branch=<branch>`.
2. **Parts in parallel**: for each part, its own worktree from the contract
   (or from the base when there is no `p0`), and all implementers in ONE
   message:
   ```
   WT_P=$($WT_SH add <n>-<id> <issue-branch when p0 ran, else base>)
   $F slice <n> state <id> running wt=$WT_P
   Agent(subagent_type: "flow:implementer", description: "Implement #<n> <id>",
         prompt: "Arguments for the implement skill: `<n> --auto --slice <id>`. WT=<WT_P>. Base branch: <base>.")
   ```
   Record each id: `$F slice <n> state <id> running agent=<agent-id>`.
3. On `SLICE:DONE <branch> <sha>`: `$F slice <n> state <id> done
   branch=<branch> sha=<sha>`. On `PIPELINE:FAILED` from a part: one retry
   with SendMessage carrying the failure (a missing contract piece goes to
   `p0`'s owner first, then the part retries); a second failure ->
   `$F slice <n> state <id> failed`, and the integrator implements that
   part's paths itself (say so in its prompt).
4. **Integration** when every part is `done` or `failed`: one implementer in
   the issue WT, prompt "Arguments for the implement skill: `<n> --auto
   --integrate`. WT=<WT>. Base branch: <base>." - plus, if a part failed,
   "Part <id> failed (<reason>): implement its paths and criteria yourself."
   Record it as `$F set <n> impl_agent=<id>`: from here the issue is a normal
   item. Its `PR:` line goes to step 5 like any implementer's, and every QA
   fix round goes to the integrator.
5. After the integrator's `PR:`, remove the part worktrees
   (`$WT_SH rm <n>-<id>` for each); the issue WT stays for QA. The part
   implementers stay alive: they answer their QA part's `ASK:` (they wrote
   that code), while fixes go to the integrator.

While parts run, the issue stays in `implement` on the board; the line shows
`[partes d/t]`.

## 4. Spawn stages

Prompts carry only arguments; the agent definitions own everything else.
A split issue (step 3.5) spawns its contract, parts and integrator as that
step says; QA is spawned the same way for every issue.

```
Agent(subagent_type: "flow:implementer", description: "Implement #<n>",
      prompt: "Arguments for the implement skill: `<n> --auto`. WT=<path>. Base branch: <base>.")
Agent(subagent_type: "flow:qa", description: "QA #<n>",
      prompt: "Arguments for the verify skill: `<n> --auto`. WT=<path>. PR: <url>, branch <name>.")
```

**The QA environment is the orchestrator's job, not each QA agent's.** Before
spawning any QA (round 1, split or not), when `$F qa-env recipe` exits 0:
```
$F qa-env <n> up branch=<pr-branch>      # worktree of the PR, build, app up - ONCE
```
`QAENV:UP` -> paste its lines into every QA prompt ("QA environment already
up - do not build or boot:\n<lines>"). `QAENV:FAILED <log>` -> do not judge
it yourself: paste "QAENV:FAILED <log> - the orchestrator could not boot the
PR; boot it yourself and grade what you see" into the QA prompt. No recipe
-> each QA agent boots its own, as before. Before every later round:
`$F qa-env <n> rebuild sha=<sha>` (same lines to the QA). `$F done` takes the
environment down with the slot. A QA `ASK: qa-env ...` is addressed to you,
not to the implementer: `$F qa-env <n> rebuild` and answer with its lines.

Record the id each `Agent()` call returns, right away: `$F set <n>
impl_agent=<id>` / `qa_agent=<id>`. **No agent of an item dies before
`/flow:merge`** (`agent-pipeline`, section Agent lifetime): never `TaskStop`
one, never spawn a replacement while `SendMessage` to the old id still works.

**Interactive:** `run_in_background: true` for both. Start every item that
step 3 allows in ONE message, then end your turn with the board. Each
completion arrives as a notification; react to it (step 5) and end the turn
again. Never poll, never sleep, never guess a result that has not arrived.

**Headless:** notifications may never arrive after your turn ends, so do not
end it while work remains. Run in **waves**: put every stage that can run
now in ONE message, in the foreground (no `run_in_background`); the message
returns when all of them finish. Process every result (step 5), schedule
again, next wave. Later rounds continue the same agents with `SendMessage`,
in the wave like any stage. Only when `SendMessage` fails because the id is
gone, spawn a fresh `Agent()` with the round-1 arguments: the implement skill
reads the last QA report on the issue as mandatory scope and the verify skill
re-verifies from it, so nothing is lost.

## 4.5 Split QA - several QA agents, one report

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
All parts in ONE message. Record `agent=<id>` with `$F qapart <n> state`.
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

## 4.6 Live mode (`--realtime`) - a company, not waves

With `--realtime` (and neither `--no-slice` nor `--headless`) the pipeline
runs as a living company. Steps 3.5 "Run it", 4 (QA spawn), 4.5 and the fix
round of 5 are **replaced by this section for sliced items**; everything else
(specs, gate, scheduling, merge, restart) stays. Without `--realtime`, ignore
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
   and spawn all part implementers in ONE message, as step 3.5 says plus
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
   `## Resposta ao QA` + sha; QA re-verifies. Cap: **3 rounds per pair**, then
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
2. `$F qa-env <n> up branch=<pr-branch>` (shared env, step 4) and ONE `int`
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
the shared env; they talk directly (FAIL rows -> implementer, `Resposta ao QA`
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

## 4.7 Workflow mode (`--workflow`)

Each item runs as ONE Workflow instead of background agents. What does not
change: specs (step 1, through `flow-specs`), the gate (2), scheduling with
`--jobs` and `$F overlap` (3), the board (7), merge (5.5) and the final report
(8). What changes: steps 3.5, 4, 4.5 and the fix round of 5 are the script's,
not yours, and there is no bridge (stages are told to record an assumption
instead of `ASK:`).

**Start an item** (step 3 allowed it, worktree created, `$F set <n>
stage=implement wt=$WT round=0`):
```
Workflow(scriptPath: "${CLAUDE_PLUGIN_ROOT}/workflows/flow-item.js",
         args: { n: <n>, wt: "<WT>", base: "<base>", flowctl: "<$F path>",
                 qaEnv: <true when `$F qa-env recipe` exits 0>, local: <bool> })
```
Pass `args` as a JSON object, never a string. Record the run id it returns:
`$F set <n> note="workflow <runId>"`. Start every item step 3 allows in ONE
message, then end the turn with the board. Each run notifies on completion;
react to it (below) and end the turn again. Never poll, never guess a result.

**Inside the run** (`flow-item.js`, read it before changing this section):
`flow:implementer` -> on `PR:` a `flow:qa` round -> on `VERIFY:FAIL` a fresh
`flow:implementer` with the QA report verbatim as mandatory scope, its
`## Resposta ao QA` goes to the next QA verbatim -> at most 3 QA rounds.
It stops by itself on the mechanical stop rules of step 5 (cap ->
`VERIFY:BLOCKED qa-loop-exhausted`; the same criteria failing again ->
`VERIFY:BLOCKED spec-suspect: <ids>`). Stage agents update the board with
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

## 5. React to each result

Read the LAST line of the report.

| Stage | Line | Do |
|---|---|---|
| implementer (`--contract`) | `CONTRACT:DONE <branch> <sha>` | step 3.5, run 1 -> spawn the parts |
| implementer (`--slice`) | `SLICE:DONE <branch> <sha>` | step 3.5, run 3; all parts done -> integration |
| implementer | `PR: <url>` | `$F set <n> stage=qa pr=<url> branch=<name> round=1`; spawn QA |
| implementer | `PIPELINE:SKIPPED <r>` | `$F done <n> skipped` + `note=<r>`; relay (open decisions: step 2 gate missed one, say so) |
| implementer | `PIPELINE:FAILED <r>` | `$F done <n> failed` + `note=<r>`; relay what is red |
| QA part | `QAPART:<X> <id>` | step 4.5: record it; all parts in -> `qapart merge`, whose `VERIFY:` line goes through this table |
| QA | `VERIFY:PASS` | `$F set <n> verdict=PASS`; with `--merge` step 5.5, else `$F done <n> ready` |
| QA | `VERIFY:FAIL` | fix round, below |
| QA | `VERIFY:BLOCKED <r>` | `$F done <n> blocked` + `note=<r>`; relay |
| any | `ASK: <question>` | the bridge, below - not a verdict; the stage resumes after the answer |
| any | `ANSWER: <summary>` | the bridge, below: carry the answer back to whoever asked |
| any | no line | `$F done <n> failed` + `note=no-verdict` |

(`$F set <n> note=...` before `$F done`; `done` only takes the stage.)

**Fix round** (round `r` just failed):

1. Read the QA comment once:
   `$F spec qa <n>`.
2. **Decide whether another round is worth it.** Stop with
   `$F set <n> note="spec-suspect: <criterion>"` and `$F done <n> blocked`
   when any of these holds - a loop that will not converge only burns
   rounds:
   - `r` is 3 (cap reached: `note=qa-loop-exhausted`);
   - the same criterion failed in the previous round with the same evidence
     after a fix that claimed to address it;
   - the implementer disputed a criterion with a reproduction that shows the
     criterion contradicts the code or another criterion (a spec defect);
   - the FAIL is in a criterion QA could only grade by improvising
     (gate WARN: no `verify:`) and the two sides read it differently.
3. Otherwise `$F set <n> stage=fix` and `SendMessage(to: <impl_agent>, ...)`
   (interactive and headless alike; a fresh implementer only if the id is
   gone). The message carries the QA's FAIL rows and defects **verbatim**
   with their evidence - never your summary of them - says the decisions
   already settled in the issue are not reopened, and asks for the pushed sha
   and the `## Resposta ao QA` block (one row per FAIL/defect: fixed in
   `<sha>` / disputed with a reproduction / not reproducible).
4. On the implementer's `PR:` reply: `$F talk <n> impl qa reply "<its
   Resposta ao QA block>"`, `$F set <n> stage=qa round=<r+1>` (split QA:
   rerun every part as step 4.5 "Later rounds" says, pasting each part the
   rows of its own criteria, then merge) and `SendMessage(to: <qa_agent>,
   "Round <r+1>. Fix pushed to the same branch (<sha>), same WT. Your
   implementer answered your report:\n<Resposta ao QA, verbatim>\nRe-verify
   every criterion you failed in round <r>, plus any PASS that touches the
   same code path; answer every disputed row with fresh evidence. End with
   your verdict line.")` (a fresh QA with the round-1 arguments only if the id
   is gone). If the implementer instead ends with `PIPELINE:FAILED`/`SKIPPED`,
   treat it as the table says.

**The bridge** (`agent-pipeline`, section The bridge). A stage ending in
`ASK: <question>`:
1. `$F talk <n> <asker> <pair> ask "<question + the body's why>"` - roles as
   `$F agents <n>` prints them (`impl`, `qa`, `impl:p1`, `qa:q1`, ...).
   Exit 3 (`ASK-LIMIT`): SendMessage the asker "No answer this round: proceed
   with your best reading and record it as an assumption." and stop there.
2. Otherwise `SendMessage(to: <pair id>, "Question from your <QA|implementer>
   on #<n> (round <r>):\n<the asker's body and question, verbatim>\nAnswer
   with facts you have (commands, outputs, intent of a change), then end
   with ANSWER: <one-line summary>. Do not change code for this.")`.
3. On the pair's `ANSWER:` line: `$F talk <n> <pair> <asker> answer
   "<summary>"` and `SendMessage(to: <asker id>, "Answer from your <pair>:\n
   <the whole answer, verbatim>\nResume where you stopped and end with your
   usual line.")`.
An idle pair answers in seconds; the asker's stage stays as it was on the
board (`$F set <n> note="ASK <asker> -> <pair>"` while it waits). Never answer
a question yourself, and never rephrase one: the point is that the two who
know talk.

After every terminal state: mark the backlog line when the item came from
one (`$F backlog <file> mark <line> <x|?|!> "<#n or spec n, pr-url or reason>"` -
`x` ready, `?` skipped/blocked, `!` failed), then go back to step 3: a slot
or a file just freed up.

## 5.5 Merge (`--merge` only)

The user asked for it in the command, so this is their consent; it covers
only items that pass every gate below. One merge at a time, in the order the
items reached PASS.

1. **Review the diff yourself** (`gh pr diff <pr>`), the `/flow:merge` step
   3b bar: secrets or credentials, destructive migrations, auth or permission
   checks removed, dependencies added without need, changed lines that trace
   to no criterion. Critical finding -> it is a fix round (step 5, with the
   finding verbatim as the "FAIL row"), not a merge. Minor -> note it for the
   final report.
2. `$F merge <n>`. It re-checks CI, the QA report (PASS, no `UNVERIFIED`, on
   the PR head sha) and conflicts, then squash-merges, deletes the branch,
   removes **every worktree of the item** (`<n>`, `<n>-*`: parts, QA parts,
   the QA environment), deletes the local branches, fast-forwards the base in
   the main checkout without switching branches, closes the issue if GitHub
   did not, and marks the item `done`. Its last line:

| Line | Do |
|---|---|
| `MERGE:DONE <url> <sha>` | merged. Run the `flow:learn` skill as `/flow:merge` step 6 decides (`--playbook --auto` when traps are pending; `--from <n> --auto` only on a signal). Then **re-check the other items** (below). |
| `MERGE:WAIT ci-pending` | `$F set <n> note="merge: CI rodando"`; start `gh pr checks <pr> --watch` with `run_in_background: true` (headless: in the foreground) and run `$F merge <n>` again when it exits. |
| `MERGE:BEHIND` / `MERGE:CONFLICT` | `gh pr update-branch <pr>` (BEHIND); a conflict, or an update that fails, goes to the implementer by SendMessage ("merge main into the branch and resolve; push"). Then `$F qa-env <n> rebuild` and a QA round on what the base change touched; PASS comes back here. With `--workflow`: a `flow-item` run with `start: "qa"` (BEHIND) or `start: "fix"` and the conflict as `note` (section 4.7). |
| `MERGE:BLOCKED <reason>` | `$F set <n> note="merge bloqueado: <reason>"`; `$F done <n> ready`. `unverified` and `qa-*` need the user; `qa-desatualizado` means commits landed after QA: one QA round on the delta, then back here. |
| `MERGE:FAILED <reason>` | `$F set <n> note="merge falhou: <reason>"`; `$F done <n> ready`; relay. |

**Re-check after each merge.** The base moved. For every other item already
`ready` or waiting here: `gh pr view <pr> --json mergeable,mergeStateStatus,files`.
Conflict -> implementer resolves, as above. The merged commit touches files
of its PR (`git diff --name-only <merged-sha>^ <merged-sha>` against its
files) -> `gh pr update-branch`, `$F qa-env <n> rebuild`, one QA round before
its merge: its PASS was given on the old base. Otherwise it merges as is.

## 6. Restarting a stage from a previous session

First try the recorded agents (`$F agents <n>`): a `SendMessage` that works
means the session is the same and nothing needs restarting. Only the ids
that fail get a fresh agent, as below. With `--workflow` there are no agent
ids: each restart below is a `flow-item` run with the matching `start`
(section 4.7), and the `qa` round comes from `$F spec qa <n> --count` + 1.

- `implement` with a cut (`$F slice <n> ls` shows parts): parts `done` stay
  done; `running`/`planned` ones get a fresh implementer in their WT
  (`$WT_SH path <n>-<id>`, same prompt plus "A previous run may have left
  commits in this worktree: continue from them"); when all are done,
  integrate as step 3.5 says.
- `implement` with no PR yet: `gh pr list --head <branch> --state open` (or
  search `"<term>" in:body`, term from `$F spec ref <n> --search`). PR found -> treat as `PR:` and go to QA. None ->
  spawn a fresh implementer in the same WT (`$WT_SH path <n>`); the prompt
  adds "A previous run may have left commits in this worktree: continue from
  them, do not start over."
- `qa` -> fresh QA agent; the verify skill picks up the round count from the
  issue comments.
- `fix` -> fresh implementer; it reads the last QA report as mandatory scope.

## 7. The board

End every turn (interactive) or every wave (headless) with `$F ls` and, below
it, one line per item that changed since the last board:
`#<n> <stage> - <what happened / what it waits for>`. Items waiting on the
user come first.

## 8. Final report (nothing queued, nothing running)

With `--realtime`, stop the office first: `${CLAUDE_PLUGIN_ROOT}/scripts/live.py stop`.

- **Merged** (only with `--merge`): `#<n>` - PR URL - merge sha - QA rounds -
  minor review findings - worktrees removed.
- **Ready to merge**: `#<n>` - PR URL - QA rounds - every `UNVERIFIED`
  criterion (the user accepts those at merge, so they must see them) - the
  literal next command `/flow:merge <pr-number>`.
- **Needs you**: each skipped/blocked item with the reason and, for open
  decisions, the questions themselves.
- **Decidido no --auto** (only with `--auto`): every choice you made for the
  user - issue, question, choice, where it was recorded - so they can
  reverse any of them before `/flow:merge`.
- **Failed**: each with what is red and where the log is.
- Specs that never became issues, with the reason.
- Worktrees left behind (`$WT_SH ls`): merged items must have none (`$F merge`
  removes them; list any that remain); ready items keep theirs (issue WT and
  QA part WTs) until `/flow:merge`; blocked ones stay for the rerun.
- Agents: every implementer and QA of a ready item is still alive in THIS
  session, and `/flow:merge` here sends them one more round if its gate finds
  something. Say it in one line: merge from this session to keep them. With
  `--workflow` no agent outlives its run: say that `/flow:merge` will use
  fresh agents if its gate needs another round.
- With `--workflow`: the run id of each item, and every flag you ignored
  (`--headless`, live mode of `--realtime`, slicing) with the reason.

`/flow:merge` closes the item in `flowctl` (`done`). Items you leave in
`ready`/`blocked` are visible to the next `/flow:run` through `$F ls`.
