---
description: Investigate the surrounding code and open a well-specified new-feature issue. With --agent, chains implementation + QA as background subagents in a dedicated worktree.
argument-hint: <short feature description> [--agent]
allowed-tools: Bash(gh issue:*), Bash(gh repo:*), Bash(git:*), Bash(~/.claude/scripts/wt.sh:*), Read, Grep, Glob, Task, Agent, SendMessage
disable-model-invocation: true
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

**File Map first.** Resolve paths from the File Map index in CLAUDE.md before
any grep; grep only what the index does not cover. Batch the resolved
candidates into ONE parallel Read/Grep message. Note the analogous patterns
(flow, error handling, naming) in the issue body so the implementer does not
rediscover them.

## 2. Write the issue

Follow the `feature-spec` skill. Unlike a bug: architecture decisions (where
it lives, which approach, what is MVP) are explicit as "Open decisions", not
guessed - and EVERY item carries a `Recommended resolution:` line so
`/fix-issue --auto` can proceed. The issue body is the ONLY spec the
implementer gets (Implementer notes: files to create in dependency order,
edge cases). Do NOT post a separate implementer comment.

## 3. Validate the citations - MANDATORY GATE

Downstream, `/fix-issue` trusts every path you cite blindly. Re-verify the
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
describes: `WT=$(~/.claude/scripts/wt.sh add <number> [base])`, then
`Agent(subagent_type: "issue-implementer", run_in_background: true)` with
`<number> --auto`, `WT=<path>` and the base, until its notification ends with
`PR: <url>`; then `Agent(subagent_type: "issue-qa", run_in_background: true)`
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
missing that line. That is your defect: relay the items and the agent's
recommendations so the user answers and reruns `/fix-issue <number>`.

React to every other verdict as `agent-pipeline` describes: `VERIFY:PASS`
reports the PR, worktree, round count and `UNVERIFIED` list, and hands
`/close-issue-dev <pr-number>` to the user (the chain never merges);
`PIPELINE:FAILED` / `VERIFY:BLOCKED` stop and relay the reason.

The final line of YOUR response stays `ISSUE:<number>` - put the chain report
above it.
