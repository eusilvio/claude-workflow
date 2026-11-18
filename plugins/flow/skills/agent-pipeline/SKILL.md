---
name: agent-pipeline
description: Contract between the flow orchestrator (/flow:run) and its stage subagents - which named agent runs each stage, the pipeline lines they end with, worktree and port isolation, model policy and where automation stops. Use in /flow:issue, /flow:feature and /flow:implement when the arguments contain --agent (they hand off to /flow:run), and whenever a stage needs to know what its caller expects.
user-invocable: false
---

# Agent pipeline

`--agent` means "let the orchestrator drive the rest". There is exactly one
orchestrator: the `run` skill, pinned to Opus in its frontmatter.
`/flow:issue --agent` and `/flow:feature --agent` open the issue and then
invoke it through the `Skill` tool (`flow:run`, args `#<n>`);
`/flow:implement N --agent` does the same with `#N`. Always through the
`Skill` tool, never by reading the file: only the tool applies the model. Nobody else spawns stages, so the loop logic, the round cap
and the state live in one place.

The point is not parallelism between stages - for one issue they are
strictly sequential. The point is that each stage grades or implements
without the previous stage's context in its head, which is what makes a QA
verdict worth anything. Parallelism is between issues, and `run` owns it.

## Rule 0 - stages run headless

No user watches a subagent. Every stage runs with autonomous-mode semantics
(`--auto`): never ask, always end with its pipeline line. A stage that would
need to ask stops and reports instead.

## Rule 1 - isolation per issue

- **Worktree:** `wt.sh add <N>` creates `<parent>/<repo>-wt/<N>`, detached at
  `origin/<base>`, with the git-ignored `.env*` copied and node dependencies
  installed. Every stage gets `WT=<path>` and works only there. The main
  checkout never moves. A diff in `services/*` (Python) needs
  `wt.sh python <N>` before pytest. `/flow:merge` removes the worktree.
- **Ports and scratch:** `flowctl.py env <N>` gives `FLOW_PORT_API`,
  `FLOW_PORT_WEB` and `FLOW_TMP`, unique per active issue. Never a fixed port
  or a fixed `/tmp/<name>`.
- **Shared database:** test runs, migrations and seeds against a shared
  database go through `FLOW_ISSUE=<N> flowctl.py locked testdb -- <cmd>`.
  Issues queue on the database; everything else stays parallel.
- **Files:** `run` does not start two issues that cite the same file
  (`flowctl.py overlap`).

## The named agents

| Stage | `subagent_type` | Model | Prompt starts with | Ends with |
|---|---|---|---|---|
| orchestrator | - (skill `flow:run`, main session) | opus | - | board / final report |
| spec | `flow:spec` | opus | `Arguments for the issue skill:` / `feature skill:` | `ISSUE:<n>` |
| implement | `flow:implementer` | sonnet | `Arguments for the implement skill:` | `PR: <url>` |
| QA | `flow:qa` | opus | `Arguments for the verify skill:` | `VERIFY:PASS` / `FAIL` / `BLOCKED` |

The prompt prefix matters: the `verdict-guard` hook uses it to recognize the
stage when the agent type is not available.

Helpers any stage may call for cheap, checkable work (both read-only, haiku):

| Helper | Use it for |
|---|---|
| `flow:explorer` | broad "where is / who consumes" sweeps during investigation |
| `flow:log-reader` | a red check whose log is longer than ~200 lines |

## Pipeline lines

| Line | Meaning |
|---|---|
| `ISSUE:<n>` | issue opened |
| `PR: <url>` | PR opened, ready for QA |
| `VERIFY:PASS` | QA green - ready to merge |
| `VERIFY:FAIL` | QA red - fix round |
| `VERIFY:BLOCKED <reason>` | QA could not grade - human decides |
| `PIPELINE:SKIPPED <reason>` | stage refused to run (open decisions, spec mismatch) |
| `PIPELINE:FAILED <reason>` | a check went red, or no verdict |

Only the last line counts. A `SubagentStop` hook sends a stage back to work
when its line is missing. `SKIPPED` and `BLOCKED` are terminal: a human has
to decide something.

## Model policy

Edits and judgment stay on the stage's own model; reading, searching and log
triage go to the haiku helpers. The pipeline never escalates on its own: no
`model` override, no effort bump between rounds, no switch to a bigger model.
A loop that does not converge stops (round cap or spec-suspect, see `run`)
and goes back to the human.

## Keep it flat

Only the orchestrator spawns stages. A stage never spawns another stage
(the implementer is called with `--auto`, never `--agent`): a QA nested inside
an implementer sits at a depth where the orchestrator can no longer
`SendMessage` it. If the Agent tool is unavailable (nesting depth), follow the
target skill inline and say in the report that the stage ran without
isolation.

## Talking between rounds

Interactive `run` continues the same agents with `SendMessage` (id recorded
in `flowctl`), so QA re-verifies with round 1 still in its head and the
implementer fixes with the code still in its head. Headless `run` uses fresh
agents per round; the QA comment on the issue carries everything they need.

## Where the automation ends - not negotiable

The chain stops at `VERIFY:PASS`. It does NOT merge, does not push to the
default branch and does not close issues; a PreToolUse hook enforces all
three for subagents. Merging is the one irreversible step, and `/flow:merge`
demands a human.
