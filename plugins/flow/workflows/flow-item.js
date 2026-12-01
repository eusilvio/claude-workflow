export const meta = {
  name: 'flow-item',
  description: 'flow: implement + QA + fix loop for one issue (flow:implementer / flow:qa)',
  whenToUse: 'Started by /flow:run --workflow, one run per issue. Not for direct use.',
  phases: [
    { title: 'Implement', detail: 'flow:implementer opens the PR' },
    { title: 'QA', detail: 'flow:qa grades the PR against the criteria' },
    { title: 'Fix', detail: 'flow:implementer fixes the FAIL rows on the same PR' },
  ],
}

// One issue through the flow pipeline, the same stages /flow:run spawns as background
// agents, but as a deterministic script. Every round is a fresh agent: the implement skill
// reads the last QA report on the issue as mandatory scope and the verify skill re-verifies
// from it (agent-pipeline, Agent lifetime). The orchestrator owns flowctl state, gates,
// scheduling and merge; this script only runs the stages and returns the outcome.
//
// Each stage returns a structured result (schema below) instead of the script parsing its
// last line. The agents still end their text with the usual verdict line, which the
// verdict-guard hook enforces.
//
// args: {
//   n: issue or local spec number (required)
//   wt: issue worktree (required)
//   base: base branch (required)
//   flowctl: absolute path to flowctl.py (required)
//   start: 'implement' | 'qa' | 'fix'   (default 'implement')
//   pr: PR url (required when start is 'qa' or 'fix')
//   round: QA round to run next (default 1)
//   maxRounds: QA round cap (default 3)
//   qaEnv: true when the repo has a QA environment recipe (flowctl qa-env recipe exit 0)
//   local: true in local spec mode
//   note: extra text for the first implementer call (resume, merge conflict, review finding)
// }

const A = args || {}
const n = A.n
const F = A.flowctl
const maxRounds = A.maxRounds || 3
if (!n || !A.wt || !A.base || !F) throw new Error('flow-item: n, wt, base and flowctl are required')

const WF_NOTE = [
  'Workflow mode: you run inside a Workflow, not as a live agent of the orchestrator.',
  'There is no bridge in this run: never end with `ASK:` or `ANSWER:`. A technical doubt: take',
  'your best reading, write it as an assumption in your report and go on. A fact only the user has',
  '(product behavior, a business rule, a number or message the issue does not fix): stop and return',
  'it as `question` in your structured result - the orchestrator asks the user and starts you again.',
  `Keep the board current: your first command is \`${F} set ${n} stage=<your stage> round=<round>\``,
  '(stage implement, qa or fix, as this prompt says).',
  'End your text with your usual verdict line, and return the structured result this run asks for.',
].join(' ')

const IMPL_SCHEMA = {
  type: 'object',
  required: ['outcome', 'verdictLine'],
  properties: {
    outcome: { type: 'string', enum: ['pr', 'skipped', 'failed', 'question'] },
    question: { type: 'string', description: 'when outcome is question: the product question for the user, with the options you see' },
    verdictLine: { type: 'string', description: 'your last line, verbatim: PR: <url> | PIPELINE:SKIPPED <reason> | PIPELINE:FAILED <reason>' },
    pr: { type: 'string', description: 'PR url when outcome is pr' },
    reason: { type: 'string', description: 'reason when skipped or failed' },
    replyToQa: { type: 'string', description: 'the full "## Reply to QA" block in a fix round, empty otherwise' },
    summary: { type: 'string', description: 'what you changed and what you ran, at most 15 lines' },
  },
}

const QA_SCHEMA = {
  type: 'object',
  required: ['verdict', 'verdictLine', 'failed'],
  properties: {
    verdict: { type: 'string', enum: ['PASS', 'FAIL', 'BLOCKED', 'QUESTION'] },
    question: { type: 'string', description: 'when verdict is QUESTION: what only the user can answer before you can grade, with the options' },
    verdictLine: { type: 'string', description: 'your last line, verbatim: VERIFY:PASS | VERIFY:FAIL | VERIFY:BLOCKED <reason>' },
    reason: { type: 'string', description: 'reason when BLOCKED' },
    failed: {
      type: 'array',
      description: 'one entry per FAIL row of your report',
      items: {
        type: 'object',
        required: ['id', 'evidence'],
        properties: {
          id: { type: 'string', description: 'criterion id, like C4' },
          evidence: { type: 'string', description: 'the one-line evidence of that row, verbatim' },
        },
      },
    },
    report: { type: 'string', description: 'the full QA report you posted, verbatim' },
  },
}

const history = []
const done = (outcome, extra) => ({ n, outcome, pr, rounds: round - 1, history, ...extra })
const norm = (s) => (s || '').replace(/\s+/g, ' ').trim().toLowerCase()

async function implement(promptExtra, stage, r) {
  const res = await agent(
    `Arguments for the implement skill: \`${n} --auto\`. WT=${A.wt}. Base branch: ${A.base}.` +
      (promptExtra ? `\n\n${promptExtra}` : '') +
      `\n\n${WF_NOTE} Your stage: ${stage}, round ${r}.`,
    { agentType: 'flow:implementer', label: `${stage} #${n}${r ? ` r${r}` : ''}`, phase: stage === 'fix' ? 'Fix' : 'Implement', schema: IMPL_SCHEMA },
  )
  history.push({ stage, round: r, line: res ? res.verdictLine : 'agent-died' })
  return res
}

async function qa(r, reply) {
  const env = A.qaEnv
    ? `QA environment: the orchestrator is not running it in workflow mode. Run \`${F} qa-env ${n} ${r === 1 ? 'up branch=<the PR head branch>' : 'rebuild sha=<the PR head sha>'}\` yourself and use its QAENV lines as the environment; on QAENV:FAILED boot it yourself as the verify skill says.`
    : 'No shared QA environment: boot your own as the verify skill says.'
  const again =
    r > 1
      ? `Round ${r}. A fix was pushed to the same branch and PR. Re-verify every criterion that failed in round ${r - 1}, plus any PASS that touches the same code path` +
        (reply ? `. Your implementer answered your report:\n${reply}\nAnswer every disputed row with fresh evidence.` : '.')
      : ''
  const res = await agent(
    `Arguments for the verify skill: \`${n} --auto\`. WT=${A.wt}. PR: ${pr} (read the head branch with \`gh pr view ${pr} --json headRefName,headRefOid\`).` +
      `\n\n${env}` +
      (again ? `\n\n${again}` : '') +
      `\n\n${WF_NOTE} Your stage: qa, round ${r}.`,
    { agentType: 'flow:qa', label: `QA #${n} r${r}`, phase: 'QA', schema: QA_SCHEMA },
  )
  history.push({ stage: 'qa', round: r, line: res ? res.verdictLine : 'agent-died' })
  return res
}

function implFailure(res) {
  if (!res) return 'PIPELINE:FAILED agent-died'
  if (res.outcome === 'question') return `NEEDS-USER ${res.question || 'pergunta sem texto'}`
  if (res.outcome === 'skipped') return `PIPELINE:SKIPPED ${res.reason || ''}`.trim()
  if (res.outcome === 'failed') return `PIPELINE:FAILED ${res.reason || ''}`.trim()
  if (!res.pr) return 'PIPELINE:FAILED no-pr-url'
  return null
}

let pr = A.pr || null
let round = A.round || 1
let reply = ''
const start = A.start || 'implement'
if ((start === 'qa' || start === 'fix') && !pr) throw new Error(`flow-item: start=${start} needs pr`)

if (start === 'implement' || start === 'fix') {
  const r = start === 'fix' ? round - 1 : 0
  const res = await implement(A.note || '', start, r)
  const fail = implFailure(res)
  if (fail) return done(fail, { stage: start, report: res ? res.summary || '' : '' })
  pr = res.pr
  reply = res.replyToQa || ''
}

// Same stop rule as the run skill (step 5, fix round): the same criterion failing again
// with the same evidence after a fix that claimed to address it is a spec suspect.
let prev = null
for (; round <= maxRounds; round++) {
  const res = await qa(round, reply)
  if (!res) {
    round++
    return done('PIPELINE:FAILED agent-died', {})
  }
  if (res.verdict === 'PASS') {
    round++
    return done('VERIFY:PASS', { report: res.report || '' })
  }
  if (res.verdict === 'QUESTION') {
    round++
    return done(`NEEDS-USER ${res.question || 'pergunta sem texto'}`, { stage: 'qa', report: res.report || '' })
  }
  if (res.verdict === 'BLOCKED') {
    round++
    return done(`VERIFY:BLOCKED ${res.reason || ''}`.trim(), { report: res.report || '' })
  }

  const failed = res.failed || []
  const ids = failed.map((f) => f.id).sort()
  if (round >= maxRounds) {
    round++
    return done('VERIFY:BLOCKED qa-loop-exhausted', { failIds: ids, report: res.report || '' })
  }
  if (prev) {
    const repeated = failed.filter((f) => prev.has(f.id) && norm(prev.get(f.id)) === norm(f.evidence)).map((f) => f.id)
    if (repeated.length) {
      round++
      return done(`VERIFY:BLOCKED spec-suspect: ${repeated.join(',')}`, { failIds: ids, report: res.report || '' })
    }
  }
  prev = new Map(failed.map((f) => [f.id, f.evidence]))
  log(`#${n}: QA round ${round} FAIL (${ids.join(', ') || 'sem ids'}), fix round`)

  const fix = await implement(
    `Fix round after QA round ${round}. Every FAIL row and defect of that report is in scope; it is on the issue (\`${F} spec qa ${n}\`) and here, verbatim:\n\n<qa-report round="${round}">\n${res.report || ''}\n</qa-report>\n\n` +
      'Fix in the same worktree, branch and PR. Decisions already settled in the issue are not reopened. ' +
      'End with the `## Reply to QA` block (one row per FAIL row and defect: fixed in <sha> / disputed with a reproduction / not reproducible) right above your `PR:` line, and return it in replyToQa.',
    'fix',
    round,
  )
  const fail = implFailure(fix)
  if (fail) {
    round++
    return done(fail, { stage: 'fix', failIds: ids, report: fix ? fix.summary || '' : '' })
  }
  reply = fix.replyToQa || ''
}

return done('VERIFY:BLOCKED qa-loop-exhausted', {})
