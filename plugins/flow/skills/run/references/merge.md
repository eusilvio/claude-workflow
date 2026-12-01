# Merge (`--merge` only)

Loaded on demand from step 5.5 of the `run` skill.


The user asked for it in the command, so this is their consent; it covers
only items that pass every gate below. The consent is mechanical, not your
reading of the arguments: a hook records it only when the person types
`/flow:run ... --merge`, and `$F merge` answers `MERGE:BLOCKED
merge-nao-autorizado` without that record. Then stop the item at `ready` and
tell the user to type the command with `--merge`; never try to create the
record. One merge at a time, in the order the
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
