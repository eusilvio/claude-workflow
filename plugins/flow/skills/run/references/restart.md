# Restarting a stage from a previous session

Loaded on demand from step 6 of the `run` skill.


First try the recorded agents (`$F agents <n>`): a `SendMessage` that works
means the session is the same and nothing needs restarting. Only the ids
that fail get a fresh agent, as below. With the Workflow runtime (the default) there are no agent
ids: each restart below is a `flow-item` run with the matching `start`
(step 4 of the skill), and the `qa` round comes from `$F spec qa <n> --count` + 1.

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
