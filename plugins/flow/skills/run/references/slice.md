# Slice - you read the issue and split the work

Loaded on demand from step 3.5 of the `run` skill (`$F` = flowctl.py, as there).


This is the orchestrator's judgment, not the spec's and not the
implementer's: you have the issue body (step 1) and the whole board. A large
issue implemented by one agent takes 40-60 minutes of wall clock; cut into
independent parts it takes the time of the largest part plus integration.

**Split only when all hold** (otherwise one implementer, as before):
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
   (or from the base when there is no `p0`), and all implementers in one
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
