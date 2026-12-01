# flow

A reliability layer for code that agents write. A Claude Code plugin that
turns one sentence into an issue with verifiable criteria, an implemented pull
request and a QA report with evidence, each stage in a separate agent context. Whoever writes the spec does not implement, whoever implements does
not grade, whoever grades does not edit code. Merging is always done by a
human.

Full documentation (Portuguese): https://github.com/eusilvio/claude-workflow#readme

## Install

```bash
claude plugin marketplace add eusilvio/claude-workflow
claude plugin install flow@claude-workflow
```

Or in one step: `claude plugin install flow --marketplace eusilvio/claude-workflow`.
To update: `claude plugin marketplace update claude-workflow`, then
`claude plugin update flow@claude-workflow`, then `/reload-plugins` in an open session.

flow is distributed only through this GitHub repository, which is its own
marketplace. It is not in the claude.ai plugin directory, which accepts hooks,
scripts and workflows only from verified organizations; installing from here
gives you every feature.

Supported: macOS, Linux, Windows through WSL2 (native Windows is not: `flowctl` uses `fcntl`, worktrees use Bash). Requirements: Claude Code 2.1.333+, `git`, `python3` 3.9+, and the GitHub CLI
`gh` logged in (not needed in `--local` mode). `jq` only for the headless
backlog script.

In an existing project, run `/flow:init` once. It detects the lint, typecheck
and test commands, completes `CLAUDE.md`, scaffolds the repo brain and the QA
playbook, and prints a checklist. It asks before writing and never commits.

## Commands

| Command | What it does |
|---|---|
| `/flow:status` | What needs you now, what is ready to approve (with evidence and any UNVERIFIED criterion), what runs and what stopped. Read-only |
| `/flow:approve <pr>` | Shows what you are approving and merges after your yes. Same gates as `/flow:merge`. Human-only |
| `/flow:init` | Prepares an existing repo for flow (`--local` without GitHub, `--check` report only) |
| `/flow:issue <description>` | Investigates the code and opens an issue with a `path:line` map and executable success criteria |
| `/flow:feature <description> [--review-spec]` | Same, for code that does not exist yet: where it lives, which pattern to mirror, what is MVP. `--review-spec` adds a read-only staff-engineer review of the spec |
| `/flow:implement <n>` | Implements the issue in its own git worktree, runs checks scoped to the diff, opens the PR |
| `/flow:verify <n>` | QA by behaviour in a clean context: runs the criteria (in the browser when one is available), posts a QA report on the issue |
| `/flow:run <items>` | Orchestrates many issues: spec, implement and QA in parallel without file overlap, fix loop. Each issue runs as a Workflow by default; product questions come back to you as `NEEDS-USER`; `--classic` drives background agents instead. `--live` (experimental) lets each implementer talk to its own QA; `--office` opens the 3D view; `--merge` merges what passed clean, only when you typed it |
| `/flow:learn` | Records durable rules, decisions and lessons in the repo brain (`docs/brain/`) |
| `/flow:merge <pr>` | Human-only: CI, QA and diff gates, squash merge, cleanup |
| `/flow:release <pr>` | Human-only: merges the integration branch into the default branch |

`/flow:merge` and `/flow:release` set `disable-model-invocation`, so no agent
can call them.

## What the plugin runs

Being explicit about everything it executes, writes or fetches:

- **Commands in your repo.** Stages run `git`, `gh` (issues, PRs, labels,
  checks) and the lint, typecheck, test and build commands your `CLAUDE.md` or
  `package.json` define, through the package manager the repo uses (pnpm, npm,
  yarn, bun, make, docker). `scripts/wt.sh` creates git worktrees next to the
  repo (`<repo>-wt/<issue>`), copies git-ignored `.env` files into them and
  installs dependencies from the lockfile.
- **Hooks** (Python, run locally, no network):
  - `guard-bash.py` (PreToolUse Bash): blocks, when `block_ai_coauthor` is
    on, AI co-author trailers in commits (also inside `git commit -F` files);
    always blocks force-pushes to the default
    branch and, inside subagents, PR merges, pushes to the default branch,
    closing issues and QA reports posted by anyone but `flow:qa`. Keeps
    `flow:explorer`, `flow:log-reader` and `flow:spec-reviewer` read-only. Commands are normalized
    first (`/usr/bin/gh`, `env gh`, `bash -c '...'`). Defense in depth, not a
    security boundary: protect your default branch on GitHub (require a pull
    request); `/flow:init` checks it.
  - `merge-auth.py` (UserPromptSubmit): records merge consent only when you
    type `/flow:run ... --merge`; `flowctl merge` refuses without it.
  - `model-announce.py` (PreToolUse Agent/Task/Skill, optional): prints
    which model will run. Never blocks. Off unless `announce_model` is on.
  - `biome-on-edit.py` (PostToolUse Edit/Write, optional): runs the repo's
    local `node_modules/.bin/biome` on the edited file when a `biome.json`
    exists. Off unless `biome_on_edit` is on.
  - `after-compact.py` (SessionStart after compaction): puts the pipeline
    rules and the `flowctl ls` board back in context, only when flow items
    are active in the repo.
  - `options-sync.py` (SessionStart): copies the plugin options to
    `~/.config/flow/options.json`, where the scripts read them.
  - `verdict-guard.py` (SubagentStop): makes stage agents end with their
    verdict line.
- **Local state.** Orchestrator state lives in `<git-common-dir>/flow/`,
  outside version control. Optional local specs and brain live in `.flow/`
  and are added to `.git/info/exclude`. Agents may append friction reports to
  `.flow/papercuts.jsonl`. Nothing is sent to any third-party service.
- **Network.** Only GitHub, through your own `gh` login. The optional live
  office of `/flow:run --realtime` (`scripts/live.py`) serves a page on
  localhost that loads three.js from cdnjs.cloudflare.com and fonts from
  fonts.googleapis.com in your browser.
- **Development tools** (never run by the commands): `ablation.py` and
  `skill-lint.py`.
- **Headless backlog** (`scripts/pipeline.sh`, only when you run it): one
  `claude -p` session with `--permission-mode dontAsk`, a narrow allowlist
  (no generic `node`, `python3` or `curl`; `curl` only to localhost) and a
  spend cap (`PIPELINE_BUDGET_USD`, default 25). `PIPELINE_YOLO=1` skips
  permissions and is meant only for a disposable sandbox.

## Options

Set at install time or later with `/plugin configure flow@claude-workflow`.
`FLOW_<KEY>` environment variables override them; `scripts/flowopts.py show`
prints the effective value of each and where it came from.

| Key | Default | Effect |
|---|---|---|
| `block_ai_coauthor` | `false` | deny commits with an AI `Co-Authored-By` trailer |
| `biome_on_edit` | `false` | lint the edited file with the repo's biome |
| `announce_model` | `false` | show the model before each agent, skill or command |
| `max_agents` | `6` | agents working at once in live mode |
| `heavy_slots` | `0` (auto) | heavy commands (full suite, build) in parallel |
| `port_base` | `3900` | per-issue ports: base + 10*slot + 1 (API), + 2 (web) |
| `spec_base` | `7001` | first local spec number |
| `qaenv_timeout` | `1200` | seconds for `.flow/qa-env.sh` to boot the app |
| `merge_auth_ttl_hours` | `8` | how long a typed `/flow:run --merge` stays valid (one use per item) |
| `pipeline_jobs` | `3` | items in parallel in `pipeline.sh` |
| `pipeline_budget_usd` | `25` | spend cap of `pipeline.sh` (`0` disables) |

## Measuring it

`evals/` holds three cases (`/flow:init --check`, `/flow:issue --local`,
`/flow:learn`) for `claude plugin eval` with a with/without-plugin baseline;
see `evals/README.md`. `tests/` covers the hooks, `flowctl` and the
`--workflow` implement/QA loop with simulated agents, and runs in CI.

## License

MIT, see [LICENSE](LICENSE).
