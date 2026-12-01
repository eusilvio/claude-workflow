# Slice modes (`--contract`, `--slice <id>`, `--integrate`)

Loaded on demand by the `implement` skill when the arguments carry one of these flags.


Only `/flow:run` passes these, always with `--auto`, when it split a large
issue among several implementers. Without them, skip this section. The issue
was already gated by the orchestrator: do not re-run step 2's gate, and never
reopen how the orchestrator cut the work. Read the issue in full anyway - your
slice only makes sense inside it.

**Your scope comes from flowctl, not from your judgment:**
`F=${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py; $F slice N show <id>` prints
`paths` (what you own), `criteria` (what you must make true), `brief`,
`issue_branch`, `others` (paths other implementers own right now) and
`shared_requests` (a file path).

- **`--contract`** (slice `p0`, runs alone, first): write only what the other
  slices consume - types, schemas, protocol, public signatures, stub exports
  that compile. No behavior. In the issue worktree, on `issue_branch`
  (`git checkout -B <issue_branch>`). Typecheck must pass. Commit, push the
  branch, and end with the exact line `CONTRACT:DONE <issue_branch> <sha>`.
- **`--slice <id>`** (several run at the same time): implement your `paths`
  until your `criteria` hold, with their tests. In your own worktree, on a
  new branch `<issue_branch>--<id>`.
  - **Never edit outside your `paths`.** A file another slice owns is theirs
    even if the fix there looks like one line - write what you need in
    `shared_requests` instead.
  - **Shared files are the integrator's:** lockfile, `package.json`,
    workspace/lint/ts config, generated files, i18n dictionaries, barrel
    `index.ts` files outside your paths. Append to `shared_requests` the exact
    change (a small unified diff or "add key X = '...' to file Y"), never
    edit them. A dependency you need goes there as `add <pkg>@<range> to
    <package>/package.json`; until the integration, import it anyway and
    accept the typecheck error on that import only.
  - Step 4 (self-review) and step 5 (checks scoped to your paths) apply;
    steps 6 and 7 do not (no decision comment, no PR). Commit, push the
    branch, end with the exact line `SLICE:DONE <branch> <sha>`.
- **`--integrate`** (after every slice is done): in the issue worktree, on
  `issue_branch`. `git fetch origin` and merge every slice branch from
  `$F slice N ls --json` (state `done`, field `branch`), in order. Resolve
  conflicts by reading both sides against the issue - a conflict means two
  slices touched a shared seam, so fix the seam, do not drop either side.
  Apply every `shared_requests` file of every slice
  (`<FLOW_TMP>/slices/*.shared.md`), install, then go straight to steps 6
  and 7. **Do not run lint, typecheck, test suites, builds or bundle checks**:
  every part was already graded by its own QA, and the `int` QA runs the full
  suite on the integrated branch right after you. Your job is only to join the
  parts (merge, seams, shared files, generated artifacts) and open one PR with `Closes #N` (or `Flow-Spec: N`), ending with
  `PR: <url>`. After the PR is open, delete the slice branches on the remote
  (`git push origin --delete <branch>` for each). Later QA rounds come to
  you: fix on the issue branch like any implementer.

### Live mode (`flowctl.py get N live` prints 1, or the prompt says "Live mode")

Under `/flow:run --live` (or `--realtime`) the parts do not wait for each other and each
part is graded alone, so the contract changes. `FLOW_ISSUE=N` and your role
(`impl:<id>`, `impl`, ...) come in the prompt; export them for `flowctl`.
Announce yourself: `$F busy N add <role>` when you start working, `$F busy N rm
<role>` when you rest. A sub-agent you spawn (explorer, log-reader) is
announced with `$F agent N start <explorer|log-reader>` / `stop`.

- **`--contract` (p0) is self-sufficient.** Besides types and signatures it:
  1. installs every dependency all parts need (package.json + lockfile,
     `$F slice N ls --json` and the issue tell you which);
  2. creates per-part stub entry files inside each part's paths (they
     compile and export what the contract promises);
  3. makes every root barrel already re-export each planned part module;
  4. for files that cannot be split (i18n dictionaries, config), writes one
     region per part: `// @flow-part p2 begin` ... `// @flow-part p2 end`
     (comment syntax of the file), at least 3 lines between regions, empty
     or with stub content. Check with `$F slice N regions --lint`.
  Typecheck AND the existing tests pass on the contract branch. `CONTRACT:DONE`.
- **`--slice <id>` must be standalone-green.** You edit only your paths and
  the inside of your own `@flow-part <id>` regions (never the marker lines,
  never another region). Acceptance for a part: **your branch typechecks and
  your tests pass by themselves** - no waiting for the integrator. Check
  before `SLICE:DONE`: `$F slice N regions <id>` must print `SLICE:REGIONS:OK`.
  Shared-file requests (`shared_requests`) are replaced by `ASK:` to the
  orchestrator for anything outside your paths/regions: it routes to the
  contract owner, who adds it to the contract branch; you then
  `git fetch && git rebase origin/<issue_branch>`.
- **Your QA is your peer.** After `SLICE:DONE <branch> <sha>` you rest until
  the orchestrator introduces your QA (a message with its agent id). From then
  on you answer it **directly**: see "Talking to your QA, live mode" below.
- **Load.** Heavy commands (full suite, `tsc -b`, builds, lighthouse) run as
  `FLOW_ISSUE=N FLOW_AGENT=<role> $F heavy -- <cmd>`; scoped checks (`vitest
  related`, single files, `--maxWorkers=2`) run outside it.
- **`--integrate`**: shared regions are pre-split, so merging part branches
  is mostly mechanical; run `$F slice N regions --lint` after merging.

A slice that cannot finish ends with `PIPELINE:FAILED <reason>` naming what
is missing (for example a contract type the slice needed and `p0` did not
provide) - the orchestrator decides, you do not widen your scope.

Resolve GitHub issue: #N
