# Classic runtime (`--classic`): background agents

Loaded by the `run` skill when the run uses the classic runtime: `--classic`,
`--live`/`--realtime` (live mode needs it) or `--headless` (a Workflow's
notification may never arrive in `claude -p`). The default runtime is the
Workflow one in the skill itself. Everything else in the skill (parse, specs,
gate, scheduling, merge, board, final report) applies here unchanged.

In this runtime the orchestrator spawns named agents, keeps them alive between
rounds (`SendMessage`), carries questions between implementer and QA (the
bridge) and runs the fix loop itself. Section numbers below match the old
skill, so cross-references like "step 3.5" still read right.

## 3.5 Slice - split a big issue into parts

Only when an issue touches 3+ areas of the repo and `--no-slice` is absent.
Read `${CLAUDE_PLUGIN_ROOT}/skills/run/references/slice.md` before cutting: contract part
first, at most `--parts` implementers, one integrator, `$F slice` records
every part. Items you do not slice skip this step.

## 4. Spawn stages

Prompts carry only arguments; the agent definitions own everything else.
A split issue (step 3.5) spawns its contract, parts and integrator as that
step says; QA is spawned the same way for every issue.

```
Agent(subagent_type: "flow:implementer", description: "Implement #<n>",
      prompt: "Arguments for the implement skill: `<n> --auto`. WT=<path>. Base branch: <base>.")
Agent(subagent_type: "flow:qa", description: "QA #<n>",
      prompt: "Arguments for the verify skill: `<n> --auto`. WT=<path>. PR: <url>, branch <name>.")
```

**The QA environment is the orchestrator's job, not each QA agent's.** Before
spawning any QA (round 1, split or not), when `$F qa-env recipe` exits 0:
```
$F qa-env <n> up branch=<pr-branch>      # worktree of the PR, build, app up - ONCE
```
`QAENV:UP` -> paste its lines into every QA prompt ("QA environment already
up - do not build or boot:\n<lines>"). `QAENV:FAILED <log>` -> do not judge
it yourself: paste "QAENV:FAILED <log> - the orchestrator could not boot the
PR; boot it yourself and grade what you see" into the QA prompt. No recipe
-> each QA agent boots its own, as before. Before every later round:
`$F qa-env <n> rebuild sha=<sha>` (same lines to the QA). `$F done` takes the
environment down with the slot. A QA `ASK: qa-env ...` is addressed to you,
not to the implementer: `$F qa-env <n> rebuild` and answer with its lines.

Record the id each `Agent()` call returns, right away: `$F set <n>
impl_agent=<id>` / `qa_agent=<id>`. **No agent of an item dies before
`/flow:merge`** (`agent-pipeline`, section Agent lifetime): never `TaskStop`
one, never spawn a replacement while `SendMessage` to the old id still works.

**Interactive:** `run_in_background: true` for both. Start every item that
step 3 allows in one message, then end your turn with the board. Each
completion arrives as a notification; react to it (step 5) and end the turn
again. Never poll, never sleep, never guess a result that has not arrived.

**Headless:** notifications may never arrive after your turn ends, so do not
end it while work remains. Run in **waves**: put every stage that can run
now in one message, in the foreground (no `run_in_background`); the message
returns when all of them finish. Process every result (step 5), schedule
again, next wave. Later rounds continue the same agents with `SendMessage`,
in the wave like any stage. Only when `SendMessage` fails because the id is
gone, spawn a fresh `Agent()` with the round-1 arguments: the implement skill
reads the last QA report on the issue as mandatory scope and the verify skill
re-verifies from it, so nothing is lost.

## 4.5 Split QA

An issue with many criteria, or one you sliced, gets several QA agents and
one report. Read `${CLAUDE_PLUGIN_ROOT}/skills/run/references/qa-split.md` when you split it.

## 4.6 Live mode (`--live`, or `--realtime`, without `--no-slice`)

Read `${CLAUDE_PLUGIN_ROOT}/skills/run/references/live.md` before dispatching: pairs of
implementer and QA talk directly, parts never wait for unrelated parts,
`--agents K` caps who works at once. The 3D office is only a view of the
flowctl events; the pipeline rules are the same with or without it.

## 5. React to each result

Read the LAST line of the report.

| Stage | Line | Do |
|---|---|---|
| implementer (`--contract`) | `CONTRACT:DONE <branch> <sha>` | step 3.5, run 1 -> spawn the parts |
| implementer (`--slice`) | `SLICE:DONE <branch> <sha>` | step 3.5, run 3; all parts done -> integration |
| implementer | `PR: <url>` | `$F set <n> stage=qa pr=<url> branch=<name> round=1`; spawn QA |
| implementer | `PIPELINE:SKIPPED <r>` | `$F done <n> skipped` + `note=<r>`; relay (open decisions: step 2 gate missed one, say so) |
| implementer | `PIPELINE:FAILED <r>` | `$F done <n> failed` + `note=<r>`; relay what is red |
| QA part | `QAPART:<X> <id>` | step 4.5: record it; all parts in -> `qapart merge`, whose `VERIFY:` line goes through this table |
| QA | `VERIFY:PASS` | `$F set <n> verdict=PASS`; with `--merge` step 5.5, else `$F done <n> ready` |
| QA | `VERIFY:FAIL` | fix round, below |
| QA | `VERIFY:BLOCKED <r>` | `$F done <n> blocked` + `note=<r>`; relay |
| any | `ASK: <question>` | the bridge, below - not a verdict; the stage resumes after the answer |
| any | `ANSWER: <summary>` | the bridge, below: carry the answer back to whoever asked |
| any | no line | `$F done <n> failed` + `note=no-verdict` |

(`$F set <n> note=...` before `$F done`; `done` only takes the stage.)

**Fix round** (round `r` just failed):

1. Read the QA comment once:
   `$F spec qa <n>`.
2. **Decide whether another round is worth it.** Stop with
   `$F set <n> note="spec-suspect: <criterion>"` and `$F done <n> blocked`
   when any of these holds - a loop that will not converge only burns
   rounds:
   - `r` is 3 (cap reached: `note=qa-loop-exhausted`);
   - the same criterion failed in the previous round with the same evidence
     after a fix that claimed to address it;
   - the implementer disputed a criterion with a reproduction that shows the
     criterion contradicts the code or another criterion (a spec defect);
   - the FAIL is in a criterion QA could only grade by improvising
     (gate WARN: no `verify:`) and the two sides read it differently.
3. Otherwise `$F set <n> stage=fix` and `SendMessage(to: <impl_agent>, ...)`
   (interactive and headless alike; a fresh implementer only if the id is
   gone). The message carries the QA's FAIL rows and defects **verbatim**
   with their evidence - never your summary of them - says the decisions
   already settled in the issue are not reopened, and asks for the pushed sha
   and the `## Reply to QA` block (one row per FAIL/defect: fixed in
   `<sha>` / disputed with a reproduction / not reproducible).
4. On the implementer's `PR:` reply: `$F talk <n> impl qa reply "<its
   Reply to QA block>"`, `$F set <n> stage=qa round=<r+1>` (split QA:
   rerun every part as step 4.5 "Later rounds" says, pasting each part the
   rows of its own criteria, then merge) and `SendMessage(to: <qa_agent>,
   "Round <r+1>. Fix pushed to the same branch (<sha>), same WT. Your
   implementer answered your report:\n<Reply to QA, verbatim>\nRe-verify
   every criterion you failed in round <r>, plus any PASS that touches the
   same code path; answer every disputed row with fresh evidence. End with
   your verdict line.")` (a fresh QA with the round-1 arguments only if the id
   is gone). If the implementer instead ends with `PIPELINE:FAILED`/`SKIPPED`,
   treat it as the table says.

**The bridge** (`agent-pipeline`, section The bridge). A stage ending in
`ASK: <question>`:
1. `$F talk <n> <asker> <pair> ask "<question + the body's why>"` - roles as
   `$F agents <n>` prints them (`impl`, `qa`, `impl:p1`, `qa:q1`, ...).
   Exit 3 (`ASK-LIMIT`): SendMessage the asker "No answer this round: proceed
   with your best reading and record it as an assumption." and stop there.
2. Otherwise `SendMessage(to: <pair id>, "Question from your <QA|implementer>
   on #<n> (round <r>):\n<the asker's body and question, verbatim>\nAnswer
   with facts you have (commands, outputs, intent of a change), then end
   with ANSWER: <one-line summary>. Do not change code for this.")`.
3. On the pair's `ANSWER:` line: `$F talk <n> <pair> <asker> answer
   "<summary>"` and `SendMessage(to: <asker id>, "Answer from your <pair>:\n
   <the whole answer, verbatim>\nResume where you stopped and end with your
   usual line.")`.
An idle pair answers in seconds; the asker's stage stays as it was on the
board (`$F set <n> note="ASK <asker> -> <pair>"` while it waits). Never answer
a question yourself, and never rephrase one: the point is that the two who
know talk.

After every terminal state: mark the backlog line when the item came from
one (`$F backlog <file> mark <line> <x|?|!> "<#n or spec n, pr-url or reason>"` -
`x` ready, `?` skipped/blocked, `!` failed), then go back to step 3: a slot
or a file just freed up.
