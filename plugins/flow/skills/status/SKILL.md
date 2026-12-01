---
name: status
description: "Show where every flow item stands, in plain words: what needs you, what is ready to approve (with the QA evidence and any UNVERIFIED criterion), what is running and what stopped and why, plus the cost recorded per item. Read-only."
argument-hint: "[#N ...] [--all]"
allowed-tools: Bash(${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py:*), Bash(gh pr view:*), Bash(gh pr checks:*), Bash(git worktree list:*), Read
model: sonnet
---

Arguments: $ARGUMENTS

`/flow:status` answers one question: **what do I need to do now?** It reads
the flow state and the issues; it never changes anything.
`F=${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py`.

## 1. Load, in one parallel batch

```
$F ls --all          # or only the #N the user named
$F report            # cost and time recorded per stage, when stages logged them
```

For each item that is `ready`, `blocked`, or waiting on the user (note starts
with `needs-user`), also load, in the same batch where possible:
`$F spec qa <n>` (last QA report), `gh pr view <pr> --json url,state,mergeable,headRefOid`
and `gh pr checks <pr>` when there is a PR.

## 2. Answer in this order

Group the items. Skip an empty group. One line per item, plain words, no
internal jargon (say "QA aprovou" rather than "VERIFY:PASS").

1. **Precisa de você** - items blocked on a decision only the user can make
   (`needs-user`, open decisions, spec-suspect). Quote the question and the
   options; say the command to resume: `/flow:run #<n>` after answering.
2. **Pronto para aprovar** - `ready` items. PR link, QA round, CI state, and
   every UNVERIFIED criterion by name (approving them is a waiver the user
   grants at `/flow:approve <pr>`). A ready item whose PR head changed after
   the QA report is not ready: say QA must run again.
3. **Rodando** - stage and round, how long since the last change
   (`$F idle <n>`).
4. **Parado** - failed or skipped items with the reason in one line and what
   would unblock them.
5. **Custo** - only when `$F report` has data: total per item and the most
   expensive stage. No data: one line saying stages did not log metrics.

End with the single next action you recommend, as a command the user can
type. Nothing in the flow: say so and suggest `/flow:run "<descrição>"`.
