# flow

A Claude Code plugin that turns one sentence into a well-specified issue, an
implemented pull request and a QA report, with each stage in a separate agent
context. Whoever writes the spec does not implement, whoever implements does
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

Requirements: Claude Code 2.1.275+, `git`, `python3` 3.9+, and the GitHub CLI
`gh` logged in (not needed in `--local` mode). `jq` only for the headless
backlog script.

In an existing project, run `/flow:init` once. It detects the lint, typecheck
and test commands, completes `CLAUDE.md`, scaffolds the repo brain and the QA
playbook, and prints a checklist. It asks before writing and never commits.

## Commands

| Command | What it does |
|---|---|
| `/flow:init` | Prepares an existing repo for flow (`--local` without GitHub, `--check` report only) |
| `/flow:issue <description>` | Investigates the code and opens an issue with a `path:line` map and executable success criteria |
| `/flow:feature <description>` | Same, for code that does not exist yet: where it lives, which pattern to mirror, what is MVP |
| `/flow:implement <n>` | Implements the issue in its own git worktree, runs checks scoped to the diff, opens the PR |
| `/flow:verify <n>` | QA by behaviour in a clean context: runs the criteria, posts a QA report on the issue |
| `/flow:run <items>` | Orchestrates many issues: spec, implement and QA in parallel without file overlap, fix loop |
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
  - `guard-bash.py` (PreToolUse Bash): blocks commits with `Co-Authored-By`,
    force-pushes to the default branch, and, inside subagents, PR merges,
    pushes to the default branch and closing issues.
  - `model-announce.py` (PreToolUse Agent/Task/Skill): prints which model
    will run. Never blocks.
  - `biome-on-edit.py` (PostToolUse Edit/Write): runs the repo's local
    `node_modules/.bin/biome` on the edited file when a `biome.json` exists.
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
- **Maintainer scripts** (never run by the commands): `sync-agy.py` and
  `sync-codex.py` mirror the skills into Antigravity and Codex config folders
  in your home directory when you run them by hand; `ablation.py` and
  `skill-lint.py` are development tools.

## License

MIT, see [LICENSE](LICENSE).
