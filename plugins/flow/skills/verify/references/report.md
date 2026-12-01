# QA report format

Loaded by step 5 of the `verify` skill. A PASS with `UNVERIFIED` rows is not a full PASS: `/flow:run --merge` refuses it, and `/flow:merge` merges it only after the user waives each row explicitly (a `QA waiver:` comment with who, which criteria and the head sha). `flowctl merge` and `qapart merge` parse this format: keep the heading, the Verdict line and the table columns exactly.


Post exactly one canonical QA comment, on the issue or local spec
(`flowctl.py spec comment N --body-file <report.md>`). **Do not duplicate the
report on the PR.** The issue (or spec) is the contract and the fix loop reads
it there; duplicating the same report in two threads creates noise and two
sources of truth.

Use this shape, expanding the optional sections only when there is evidence for
them:

```
## QA report - round <n> @ <short-sha of HEAD you tested>

**Verdict: FAIL** (2 of 7 criteria)

Exercitado por HTTP contra a API real (`http://127.0.0.1:3911/api/v1`, banco
`app_test`), com conferência das linhas no Postgres depois de cada escrita.

| Criterion | Result | Evidence |
|---|---|---|
| <criterion text> | FAIL | POST /tasks {} -> 500, expected 400. Body: "Cannot read properties of undefined" |
| <criterion text> | PASS | GET /tasks -> 200 [] |
| <criterion text> | PASS | browser: `$FLOW_TMP/c3-final.png`, tela mostra "Regra salva" sem erro no console |
| <criterion text> | UNVERIFIED | UI-only, sem browser e sem usuario presente para validar |
| <criterion text> | PASS | usuario seguiu os passos e confirmou: "deu certo" |
| <criterion text> | PASS | herdado round 1: delta nao toca |

### Edge cases

| Case | Result | Evidence |
|---|---|---|
| <edge case from the issue> | PASS | 1x 201 + 3x 409; one row persisted |

### Defects
1. `src/routes/tasks.ts:41` - destructures `req.body.title` without guarding
   an absent body. Guard: `const { title } = req.body ?? {}`.

### Findings outside the criteria
1. <observed behavior that the issue does not specify; human decision, does not
   silently change the verdict>

### Not tested
- <anything you could not reach, and why>
- Escopo dos checks: <o que rodou> | nao coberto: <o que ficou de fora>

Traps applied: T3, T7 (ou "nenhuma casou") · New/updated: T12
```

**Editorial style:** the report must read like a polished QA document, not terse
pipeline telemetry:

- verdict summary gives the full distribution (`19 de 24 PASS, 0 FAIL, 5
  UNVERIFIED`), not only `5 of 5`;
- a short execution-context paragraph comes before the tables;
- every criterion keeps its issue id and gets its own row; preserve the issue's
  groups (A/B/C) with labels or separate tables when that improves scanning;
- edge cases get their own table and are never buried in `Not tested`;
- `Extras observed` is concise prose for counter-probes and adjacent flows;
- `Defects`, `Findings outside the criteria`, and `Not tested` are visibly
  separate so a human can distinguish blockers, decisions, and coverage gaps;
- use concrete Portuguese prose and accents. Do not abbreviate criterion text so
  aggressively that the reader has to reopen the issue to understand the row.

State what you did not test. A silent gap reads as a pass. Before the tables, add
one short paragraph saying how behavior was exercised (real HTTP/service/data,
base URL and test database when applicable). After edge cases, a compact
`Extras observed` paragraph may record useful counter-probes and adjacent-flow
checks. Keep defects separate from findings outside the criteria: only defects
against the contract affect the verdict.

**Evidence column: one compact line per criterion.** The shape is `<request or
action> -> <observed result>`. Include enough state to prove the criterion: HTTP
status/error code plus the persisted row or invariant when relevant. Do not
replace behavioral evidence with only a test-suite count, and do not merge
several distinct criteria into one generic row to make the table shorter. Trim
bodies to the fragment that proves the verdict; raw dumps stay in `$LOG` files.
The report is re-read by the fix loop and the next QA round, so be precise, not
verbose.

**Then persist what you learned about how to test this app** - outside the
PR. Several issues run QA at the same time; if each one appended to
`qa-playbook.md` on its own branch, every pair of PRs would conflict on that
file. So you write to the shared pending directory instead:

```
$(${CLAUDE_PLUGIN_ROOT}/scripts/flowctl.py playbook-dir)/<N>.md
```

It lives in the repo's git dir: every worktree and every later QA round sees
it immediately (step 2 reads it), and nothing of it enters a PR.
`/flow:learn --playbook` promotes the pending files into the repo's playbook
(`<brain>/qa-playbook.md`, an existing legacy `docs/memory/qa-playbook.md`
stays where it is, or the path CLAUDE.md names) when the human decides.
Never edit, commit or push the playbook from here.

The pending file has the same two sections as the playbook
(`${CLAUDE_PLUGIN_ROOT}/skills/verify/playbook-template.md`); write only the
sections you have something for. Same file across rounds of the same issue:
update it, do not duplicate entries.

**`## Setup`** - the stable setup facts this round taught you: a newly
mapped endpoint and its minimal body, an auth or seed step, a boot command.
Only what the committed playbook and the other pending files do not already
say.

**`## Test traps`** - a trap is knowledge about *testing this repo*,
not about the bug. Write one only when this round produced one of these, in
order of value:

1. **Escape** - the step 1 escape check fired: a bug passed an earlier QA.
   Record which probe would have caught it.
2. **Wrong verdict of your own** - something you believed this round turned
   out false (a PASS you had to retract, a FAIL that was your setup's fault).
3. **False green** - a check that passes without proving anything: test
   green at the base in the regression gate, `related` matching 0 tests, a
   mock that ignores the filter, a 201 with no row behind it.
4. **Defect-class probe** - a failure-path probe that caught a real defect
   and will apply to other features here (empty list, cascade without cache
   invalidation, timezone at midnight, permission of the sibling role).
   Record the probe, not the bug.
5. **Setup trap** - something that cost this round time and will cost the
   next one too (stale seed, port taken, token expiring mid-run).

Format (exactly; numbering is assigned when the trap is promoted, so pending
traps use `T?`; a trap that updates a committed one keeps its `T<n>`):

```
### T? · <short title>
- **Trigger:** <when to apply - kind of criterion, code area, diff pattern>
- **Trap:** <falso verde | falso vermelho | escape | setup> - <what fooled you>
- **How to test:** <the exact probe: command, payload, query, step order>
- **Source:** #<issue> round <r> · seen 1x · last <YYYY-MM-DD>
```

Maintenance, every time you write:

- **Dedupe first.** If a committed or pending trap has the same `Trigger`
  and probe, write it in your pending file with its existing id and the bump
  (`seen <k+1>x`, new `last`, your issue added to `Source`) instead of a
  new entry. Never edit another issue's pending file.
- The 30-trap cap is applied when promoting (`/flow:learn --playbook`).
- **Promote at 3x.** A trap seen 3 times should stop being memory: add a
  line under `### Findings outside the criteria` suggesting how to make it
  automatic (a test helper, a lint rule, a CLAUDE.md rule, a schema
  constraint). The trap stays until the human does it.
- Never paste raw evidence, never write success criteria, never record a
  one-off bug that teaches nothing about testing. If you learned nothing
  durable, write nothing.

In the report line `Traps applied: ... · New/updated: ...`,
name pending traps by title (`T? <title>`).
