---
name: feature
description: Investigate the surrounding code and open a well-specified new-feature issue. With --agent, chains implementation + QA as background subagents in a dedicated worktree.
argument-hint: <short feature description> [--agent]
allowed-tools: Bash(gh issue:*), Bash(gh repo:*), Bash(git:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/wt.sh:*), Read, Grep, Glob, Task, Agent, SendMessage, AskUserQuestion, Bash(${CLAUDE_PLUGIN_ROOT}/scripts/codemap.py:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/brain.py:*)
---

Turn the description below into a NEW-FEATURE issue an agent can implement
autonomously. Do NOT write code. Your only output is the issue.

Description: $ARGUMENTS

If the arguments contain `--agent`, strip that token from the description and
run step 6 after opening the issue.

## Speed rules (every step)

- PARALLEL BY DEFAULT: every tool message batches ALL independent calls
  (Reads, Greps, git). Sequential only when one result feeds the next.
- Your FIRST tool message already includes `git rev-parse --short HEAD`
  (anchor for step 3) alongside the initial Reads/Greps.
- Never re-read a file already read this session. CLAUDE.md is in context;
  do not re-read it.

## 1. Investigate the neighborhood (read-only)

The feature does not exist yet - there is nothing to map. Investigate the
SURROUNDINGS: the module where it should live, analogous patterns to mirror,
and the integration points it will touch.

**Brain first.** If the repo has `docs/brain/INDEX.md`, read it and open the
notes that touch this task (`${CLAUDE_PLUGIN_ROOT}/scripts/brain.py find <terms>` when the index is long),
following the read protocol of the `brain` skill. Notes are claims: check
their anchors against the code, and cite every note you relied on in the
issue header as `Brain: [[slug]], ...`. A note the code contradicts goes
under `## Problem` as stale.

**Codemap first, grep last.** `${CLAUDE_PLUGIN_ROOT}/scripts/codemap.py find <term> [term ...]` answers
"where is X" in one call: symbols with `path:line` (functions, types, HTTP
routes, DB tables, pages), each with the file's purpose from the repo's file
map when it has one. Line numbers are recomputed for changed files on every
query, so they are never stale. `${CLAUDE_PLUGIN_ROOT}/scripts/codemap.py file <path>` gives a file's outline
before you open it. Grep only for what the index cannot see (string literals,
call sites, config keys).
Batch the resolved candidates into ONE parallel Read message. Note the analogous patterns
(flow, error handling, naming) in the issue body so the implementer does not
rediscover them.

**Broad sweeps go to `flow:explorer`.** When a question needs many files
("every consumer of field X", "every screen that renders Y"), delegate it to
the `flow:explorer` subagent (haiku, read-only) and keep its path:line table.
Read yourself, in full, only the files you will cite in the issue - the
explorer finds, you verify.

## 1.5 Ask what the request does not say - MANDATORY GATE

The code tells you WHERE and HOW. Only the user knows WHAT SHOULD HAPPEN.
Before writing, list every observable behavior the feature needs that is
neither stated in the description nor already fixed by an existing
analogous flow. Typical gaps:

- **Success:** what the user sees/where they go after it works (redirect
  target, toast text, list refresh, modal closes, stays on page).
- **Failure:** what is shown on error, validation rules and their messages.
- **Who:** which role/plan sees it; what the others see (hidden, disabled,
  upsell).
- **Data:** which fields, required vs optional, defaults.
- **Entry point:** where the user triggers it (which screen, button, menu).
- **MVP edge:** what is explicitly NOT in the first version.

Example: "add a login form" says nothing about where success lands, what an
invalid password shows, or whether there is "forgot password". Those are
questions, not recommendations.

For each gap the code cannot answer: **ask, do not invent.** Batch them in
ONE `AskUserQuestion` call (up to 4 questions; put your recommendation as
the first option, marked "(Recommended)", based on the analogue you found).
More than 4 gaps -> ask the 4 that change the most behavior, then a second
call. Write the answers into the issue as settled facts (MVP / Success
criteria), not as Open decisions.

Do NOT ask about things the code answers (where it lives, pattern to mirror,
naming) - those stay as Open decisions with `Recommended resolution:` per
step 2.

**No user available** (`AskUserQuestion` fails or is unavailable, e.g.
headless `claude -p` from `pipeline.sh`): put each unanswered gap under
`## Open decisions` WITHOUT a `Recommended resolution:` line, prefixed
`NEEDS USER:`. That makes `/flow:implement --auto` stop with
`PIPELINE:SKIPPED open-decisions` instead of shipping a guess. This is the
one exception to "every item carries a Recommended resolution".

## 2. Write the issue

Follow the `feature-spec` skill. Unlike a bug: architecture decisions (where
it lives, which approach, what is MVP) are explicit as "Open decisions", not
guessed - and EVERY item carries a `Recommended resolution:` line so
`/flow:implement --auto` can proceed. The issue body is the ONLY spec the
implementer gets (Implementer notes: files to create in dependency order,
edge cases). Do NOT post a separate implementer comment.

**Use the repo's QA traps.** If the QA playbook (`docs/brain/qa-playbook.md`, legacy `docs/memory/qa-playbook.md`,
or the path CLAUDE.md names) has `## Armadilhas de teste`, read it before
writing criteria. Every trap whose `Gatilho` matches this change becomes part
of the issue: its probe goes into the matching criterion's `verify:` or into
an edge case, citing the trap (`(T7)`). A trap QA has to remember is a round
lost; a trap the spec already carries is a bug that never ships.

## 3. Validate the citations - MANDATORY GATE

Downstream, `/flow:implement` trusts every path you cite blindly. Re-verify the
draft in ONE parallel batch of Reads/Greps:

- Every existing `path:line` cited (Neighborhood, Integration points):
  confirm the file exists and the symbol really is there.
- The mirror/analogue named: confirm it actually contains the pattern claimed.
- Anything that fails: fix it, or rewrite as explicit uncertainty. Never
  leave an unverified claim stated as fact.

Stamp the anchor in the body header:
`Investigated at: <short HEAD sha from the first tool message>`.

## 4. Open it

`gh issue create` (title, body, labels - the module label plus `feature`).
Capture the issue number. Return only the link.

## 5. Final output

The VERY LAST line of your response must be, on its own line, exactly:

```
ISSUE:<number>
```

(e.g. `ISSUE:231`). Pipeline scripts parse this line - no trailing text after it.

## 6. Chain the implementation (`--agent` only)

You are the orchestrator of a flat two-agent loop, exactly as `agent-pipeline`
describes: `WT=$(${CLAUDE_PLUGIN_ROOT}/scripts/wt.sh add <number> [base])`, then
`Agent(subagent_type: "flow:implementer", run_in_background: true)` with
`<number> --auto`, `WT=<path>` and the base, until its notification ends with
`PR: <url>`; then `Agent(subagent_type: "flow:qa", run_in_background: true)`
with `<number> --auto`, `WT=<path>`, PR URL and branch; then on `VERIFY:FAIL`
`SendMessage` the implementer (fix) and the QA agent (round `r+1`) in turn,
capped at 3 rounds. No `model` override - each agent definition owns its model.

Pass `--auto` and not `--agent` to the implementer, so it does not spawn its
own QA one level deeper.

Do NOT implement it yourself - the head that wrote the spec implements around
its own wrong assumptions instead of tripping on them.

A feature issue always carries `## Open decisions`. Step 2 already requires a
`Recommended resolution:` on every item, so `--auto` can proceed - but if the
agent comes back with `PIPELINE:SKIPPED open-decisions`, one of your items is
missing that line. If it is a `NEEDS USER:` item from step 1.5, that is
expected: relay the question. Otherwise it is your defect: relay the items and the agent's
recommendations so the user answers and reruns `/flow:implement <number>`.

React to every other verdict as `agent-pipeline` describes: `VERIFY:PASS`
reports the PR, worktree, round count and `UNVERIFIED` list, and hands
`/flow:merge <pr-number>` to the user (the chain never merges);
`PIPELINE:FAILED` / `VERIFY:BLOCKED` stop and relay the reason.

The final line of YOUR response stays `ISSUE:<number>` - put the chain report
above it.
