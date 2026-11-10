---
name: agent-pipeline
description: How to chain workflow commands as isolated subagents (--agent mode) - one worktree per issue, background stages, which named subagent runs each stage, how they talk via SendMessage, parsing the pipeline line, and the fix/QA loop with its stop conditions. Use in /flow:issue, /flow:feature and /flow:implement when the arguments contain --agent.
user-invocable: false
---

# Agent pipeline

`--agent` turns a command into an orchestrator: it runs its own stage inline,
then hands the next stages to **named subagents** with fresh contexts, reads
the pipeline line each one returns, and decides what happens next.

The point is not parallelism between stages - they are strictly sequential.
The point is that each stage grades or implements without the previous stage's
context in its head, which is what makes a QA verdict worth anything.

## Rule 0 - `--agent` implies `--auto`

No user watches a subagent. Every stage runs with autonomous-mode semantics:
never ask, always end with the pipeline line the target command defines. A
stage that would need to ask stops and reports instead.

## Rule 1 - one worktree per issue, the main checkout never moves

Before spawning the first stage, the orchestrator creates the issue's worktree:

```bash
WT=$(${CLAUDE_PLUGIN_ROOT}/scripts/wt.sh add <N>)            # base = default branch of origin
WT=$(${CLAUDE_PLUGIN_ROOT}/scripts/wt.sh add <N> <base>)     # when CLAUDE.md names another base
```

It lands at `<parent>/<repo>-wt/<N>`, detached at `origin/<base>`, with the
git-ignored `.env*` files copied and the node dependencies installed with
whatever lockfile the repo has (pnpm, npm, yarn or bun). Every
stage receives `WT=<path>` in its prompt and does ALL of its work there: shell
commands run with that cwd, Read/Edit use absolute paths under it. Nobody
touches the main checkout, so the user keeps working and several issues can
run at once. A diff that touches `services/*` (Python) needs
`${CLAUDE_PLUGIN_ROOT}/scripts/wt.sh python <N>` before pytest.

`/flow:merge` removes the worktree after the merge. A stage never removes
it - rounds 2 and 3 need it.

## Rule 2 - stages run in the background

Spawn every stage with `run_in_background: true`. The orchestrator's turn ends,
the user's session stays free, and the completion notification carries the
report. React to the notification; never poll, never guess a result that has
not arrived.

## The named agents

Each stage is a subagent definition in this plugin's `agents/`. The
definition owns the model and the hard rules; the orchestrator only supplies
arguments.

| Stage | `subagent_type` | Model | Ends with |
|---|---|---|---|
| implement | `flow:implementer` | sonnet | `PR: <url>` |
| QA | `flow:qa` | opus | `VERIFY:PASS` / `FAIL` / `BLOCKED` |

Helpers any stage may call for cheap, checkable work (both read-only, both
haiku):

| Helper | Use it for |
|---|---|
| `flow:explorer` | broad "where is / who consumes" sweeps during investigation |
| `flow:log-reader` | a red check whose log is longer than ~200 lines |

Each stage agent reads the skill file it follows (`implement`, `verify`) from
the plugin directory, so the stage prompt only carries arguments.

### Model policy

Edits and judgment stay on the stage's own model; reading, searching and log
triage go to the haiku helpers. The pipeline never escalates on its own: no
model override, no effort bump between rounds, no switch to a bigger model
(Fable included). A loop that does not converge stops at the round cap and
goes back to the human - three FAILs mean a spec problem, and a bigger model
implements a wrong spec just as faithfully.

```
Agent(
  subagent_type: "flow:implementer",
  run_in_background: true,
  description: "Implement #N",
  prompt: "Arguments for the implement skill: `N --auto`. WT=<path>. Base branch: <base>."
)
Agent(
  subagent_type: "flow:qa",
  run_in_background: true,
  description: "QA #N",
  prompt: "Arguments for the verify skill: `N --auto`. WT=<path>. PR: <url>, branch <name>."
)
```

- Never override `model`. Downgrading QA to save tokens is how a FAIL becomes
  a PASS.
- The subagent's report is NOT shown to the user. The orchestrator relays the
  verdict, the evidence behind it and the issue/PR URL in its own words.
- Agent tool unavailable (nesting depth): follow the target skill file
  inline and say in the final report that the stage ran without isolation.

## Keep it flat

- **`/flow:implement N --agent`**: implements inline in the main checkout (the user
  is there), then spawns only `flow:qa`, which creates its own worktree via
  `wt.sh add N` and checks out the PR branch there.
- **`/flow:issue ... --agent` / `/flow:feature ... --agent`**: writes the
  issue, creates the worktree, then drives BOTH stages as direct siblings -
  `flow:implementer` (with `N --auto`, never `--agent`) then `flow:qa`.

Never nest: an implementer invoked with `--agent` would spawn QA inside
itself, at a depth where the orchestrator can no longer `SendMessage` either
party. Flat siblings keep both contexts alive for the whole loop.

## The stages talk - `SendMessage`, not respawn

A new `Agent()` call starts a fresh context. `SendMessage` continues an agent
that already exists, with everything it observed still in its head:

- **Round 1**: `Agent(subagent_type: "flow:qa", ...)` - boots, reads the
  issue, exercises every criterion.
- **Round 2+**: `SendMessage(to: <qa-agent-id>, message: ...)` - it knows which
  criteria failed and with what evidence, so it re-exercises the failures and
  their neighbours instead of the whole contract.

```
SendMessage(
  to: <qa-agent-id>,
  message: "Round 2. Fix pushed to the same branch (<sha>), same WT. Re-verify
            every criterion you failed in round 1, plus any PASS that touches
            the same code path. End with your verdict line."
)
```

The implementer side works the same way: `SendMessage(to: <implementer-agent-id>,
...)` with the QA findings verbatim; it still has the code in its head. If a
FAIL row is not reproducible from the QA comment, ask QA once for the raw
evidence ("the exact curl and response body for criterion 3") before guessing.

Address `SendMessage` with the id (or name) the `Agent()` call returned for
that stage - not with the agent type. Keep both ids for the whole loop.

Respawn a fresh agent only when the previous one is gone (session restarted,
agent died) or the branch was rebased such that its recorded state is stale.

## Reading the result

Parse the LAST line of the subagent's report:

| Line | Meaning | Orchestrator does |
|---|---|---|
| `ISSUE:<n>` | issue opened | chain to the implement stage |
| `PR: <url>` | PR opened | chain to the QA stage |
| `VERIFY:PASS` | QA green | stop, hand the merge to the user |
| `VERIFY:FAIL` | QA red | fix round (below) |
| `VERIFY:BLOCKED <reason>` | QA could not grade | stop, relay the reason |
| `PIPELINE:SKIPPED <reason>` | stage refused to run | stop, relay the reason |
| `PIPELINE:FAILED <reason>` | check went red | stop, relay the reason |

No line at all: treat as `PIPELINE:FAILED no-verdict` and stop (a hook already
pushes the stage back to print it, so this should be rare). Never infer a
verdict from prose. `SKIPPED` and `BLOCKED` are terminal: a human has to
decide something.

## The fix/QA loop

```
implement -> PR -> QA(spawn) -> PASS ? stop : fix(SendMessage) -> QA(SendMessage) -> ...
```

On `VERIFY:FAIL`:

1. The QA comment on the issue is mandatory scope - every FAIL row and every
   listed defect. The verdict is not negotiable (see `qa-criteria`).
2. Fix via `SendMessage` to the implementer (or inline if you implemented
   inline). Commit and push to the EXISTING branch. Never a second PR.
3. `SendMessage` the same QA agent with the round number and the new sha.

Cap at 3 QA rounds. On the third consecutive FAIL, stop with
`VERIFY:BLOCKED qa-loop-exhausted` and hand it to the user: a loop that does
not converge in three rounds has a spec problem.

## Checks are scoped to the diff

Both stages run lint/typecheck/tests through the `scoped-checks` skill and
report the scope they ran. A scoped green proves that nothing which can see
the diff broke, not that nothing regressed; "all tests passed" after a subset
run is a false green.

## Where the automation ends - not negotiable

The chain stops at `VERIFY:PASS`. It does NOT merge, does not push to the
default branch and does not close issues (a PreToolUse hook enforces this for
subagents). Merging is the one irreversible step and `/flow:merge`
demands a human confirmation before touching the default branch.

Final report on PASS: issue number, PR URL, worktree path, QA round count,
every `UNVERIFIED` criterion, the scope the checks ran at, and the literal next
command: `/flow:merge <pr-number>`.
