---
name: approve
description: "Approve and merge a finished item: shows what you are approving (CI, the QA evidence, every UNVERIFIED criterion you would be waiving, the diff review) and merges only after you confirm. The same gates as /flow:merge, by the name of the action. Human-only."
argument-hint: "<pr-number | #issue>"
allowed-tools: Bash(gh:*), Bash(git:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/wt.sh:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/codemap.py:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/brain.py:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py:*), Read, Skill, SendMessage, AskUserQuestion
model: sonnet
disable-model-invocation: true
---

Arguments: $ARGUMENTS

`/flow:approve` is `/flow:merge` named for what the user is doing: approving.
Nothing about the gates changes.

1. Resolve the PR. A plain number that is a PR -> use it. `#N` or a number
   that is an issue in the flow -> `${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py get <N> pr`.
   No PR found -> say so and stop.
2. Before any merge step, show the user what they are approving, in one
   block: PR title and link, CI state, QA verdict and round, every
   UNVERIFIED criterion with the reason QA gave (approving merges without
   that evidence: a waiver), and the head sha the QA report graded. Then ask
   once to confirm (`AskUserQuestion`: approve and merge / do not merge).
3. Confirmed -> follow `${CLAUDE_PLUGIN_ROOT}/skills/merge/SKILL.md` exactly,
   with the PR number and the user's confirmation already given for the
   UNVERIFIED rows listed in step 2 (record the `QA waiver:` comment as that
   skill says). Every gate of that skill still applies: a FAIL, a missing QA
   report, a QA report older than the PR head or a critical finding in the
   diff review stops the merge even after the user said yes.
4. Not confirmed -> stop, and say what would make the item approvable.
