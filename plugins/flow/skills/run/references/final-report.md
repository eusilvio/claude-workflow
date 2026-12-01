# Final report

Loaded by step 8 of the `run` skill when nothing is queued or running.


With `--office` (or `--realtime`), stop the office first: `${CLAUDE_PLUGIN_ROOT}/scripts/live.py stop`.

- **Merged** (only with `--merge`): `#<n>` - PR URL - merge sha - QA rounds -
  minor review findings - worktrees removed.
- **Ready to merge**: `#<n>` - PR URL - QA rounds - every `UNVERIFIED` (each needs your explicit waiver at `/flow:merge`)
  criterion (the user accepts those at merge, so they must see them) - the
  literal next command `/flow:merge <pr-number>`.
- **Needs you**: each skipped/blocked item with the reason and, for open
  decisions, the questions themselves.
- **Decided under --auto** (only with `--auto`): every choice you made for the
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
  (`--headless`, live mode of `--live`/`--realtime`, slicing) with the reason.

`/flow:merge` closes the item in `flowctl` (`done`). Items you leave in
`ready`/`blocked` are visible to the next `/flow:run` through `$F ls`.
