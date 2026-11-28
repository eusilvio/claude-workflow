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
  'There is no bridge in this run: never end with `ASK:` or `ANSWER:`. When you would ask,',
  'take your best reading, write it as an assumption in your report and go on.',
  `Keep the board current: your first command is \`${F} set ${n} stage=<your stage> round=<round>\``,
  '(stage implement, qa or fix, as this prompt says).',
].join(' ')

const lines = (t) =>
  typeof t === 'string'
    ? t
        .split('\n')
        .map((l) => l.trim())
        .filter(Boolean)
    : []
const lastLine = (t) => lines(t).pop() || ''
const tail = (t, k) => lines(t).slice(-k).join('\n')

// Criteria the QA failed: lines with a criterion id (C4, C12...) and the word FAIL
function failIds(text) {
  const ids = new Set()
  for (const l of lines(text)) {
    if (!/\bFAIL\b/.test(l) || /^VERIFY:/.test(l)) continue
    for (const m of l.matchAll(/\bC(\d+)\b/g)) ids.add(`C${m[1]}`)
  }
  return [...ids].sort()
}

// The implementer's `## Resposta ao QA` block, up to (not including) its last line
function respostaAoQa(text) {
  if (typeof text !== 'string') return ''
  const i = text.indexOf('## Resposta ao QA')
  if (i < 0) return ''
  const block = text.slice(i).split('\n')
  return block
    .filter((l) => !/^\s*PR:\s/.test(l))
    .join('\n')
    .trim()
}

const history = []
const done = (outcome, extra) => ({ n, outcome, pr, rounds: round - 1, history, ...extra })

async function implement(promptExtra, stage, r) {
  const out = await agent(
    `Arguments for the implement skill: \`${n} --auto\`. WT=${A.wt}. Base branch: ${A.base}.` +
      (promptExtra ? `\n\n${promptExtra}` : '') +
      `\n\n${WF_NOTE} Your stage: ${stage}, round ${r}.`,
    { agentType: 'flow:implementer', label: `${stage} #${n}${r ? ` r${r}` : ''}`, phase: stage === 'fix' ? 'Fix' : 'Implement' },
  )
  const line = lastLine(out)
  history.push({ stage, round: r, line })
  return { out, line }
}

async function qa(r, resposta) {
  const env = A.qaEnv
    ? `QA environment: the orchestrator is not running it in workflow mode. Run \`${F} qa-env ${n} ${r === 1 ? 'up branch=<the PR head branch>' : 'rebuild sha=<the PR head sha>'}\` yourself and use its QAENV lines as the environment; on QAENV:FAILED boot it yourself as the verify skill says.`
    : 'No shared QA environment: boot your own as the verify skill says.'
  const again =
    r > 1
      ? `Round ${r}. A fix was pushed to the same branch and PR. Re-verify every criterion that failed in round ${r - 1}, plus any PASS that touches the same code path` +
        (resposta
          ? `. Your implementer answered your report:\n${resposta}\nAnswer every disputed row with fresh evidence.`
          : '.')
      : ''
  const out = await agent(
    `Arguments for the verify skill: \`${n} --auto\`. WT=${A.wt}. PR: ${pr} (read the head branch with \`gh pr view ${pr} --json headRefName,headRefOid\`).` +
      `\n\n${env}` +
      (again ? `\n\n${again}` : '') +
      `\n\n${WF_NOTE} Your stage: qa, round ${r}. End with your verdict line.`,
    { agentType: 'flow:qa', label: `QA #${n} r${r}`, phase: 'QA' },
  )
  const line = lastLine(out)
  history.push({ stage: 'qa', round: r, line })
  return { out, line }
}

let pr = A.pr || null
let round = A.round || 1
let resposta = ''
const start = A.start || 'implement'
if ((start === 'qa' || start === 'fix') && !pr) throw new Error(`flow-item: start=${start} needs pr`)

if (start === 'implement' || start === 'fix') {
  const r = start === 'fix' ? round - 1 : 0
  const { out, line } = await implement(A.note || '', start, r)
  const m = line.match(/^PR:\s*(\S+)/)
  if (!m) {
    const outcome = /^PIPELINE:(SKIPPED|FAILED)\b/.test(line) ? line : 'PIPELINE:FAILED no-verdict'
    return done(outcome, { report: tail(out, 40) })
  }
  pr = m[1]
  resposta = respostaAoQa(out)
}

let prevFails = null
for (; round <= maxRounds; round++) {
  const { out, line } = await qa(round, resposta)
  if (line === 'VERIFY:PASS') {
    round++
    return done('VERIFY:PASS', { report: tail(out, 40) })
  }
  if (/^VERIFY:BLOCKED\b/.test(line)) {
    round++
    return done(line, { report: tail(out, 40) })
  }
  if (line !== 'VERIFY:FAIL') {
    round++
    return done('PIPELINE:FAILED no-verdict', { report: tail(out, 40) })
  }

  // The run skill's stop rules (step 5, fix round), the mechanical ones: round cap and the
  // same criteria failing again after a fix that claimed to address them.
  const fails = failIds(out)
  if (round >= maxRounds) {
    round++
    return done('VERIFY:BLOCKED qa-loop-exhausted', { failIds: fails, report: tail(out, 40) })
  }
  if (prevFails && fails.length && fails.join(',') === prevFails.join(',')) {
    round++
    return done(`VERIFY:BLOCKED spec-suspect: ${fails.join(',')}`, { failIds: fails, report: tail(out, 40) })
  }
  prevFails = fails
  log(`#${n}: QA round ${round} FAIL (${fails.join(', ') || 'sem ids'}), fix round`)

  const fix = await implement(
    `Fix round after QA round ${round}. Every FAIL row and defect of that report is mandatory scope; it is on the issue (\`${F} spec qa ${n}\`) and here, verbatim:\n\n<qa-report round="${round}">\n${out}\n</qa-report>\n\n` +
      'Fix in the SAME worktree, branch and PR. Decisions already settled in the issue are not reopened. ' +
      'End with the `## Resposta ao QA` block (one row per FAIL row and defect: fixed in <sha> / disputed with a reproduction / not reproducible) right above your `PR:` line.',
    'fix',
    round,
  )
  if (!/^PR:\s*\S+/.test(fix.line)) {
    round++
    const outcome = /^PIPELINE:(SKIPPED|FAILED)\b/.test(fix.line) ? fix.line : 'PIPELINE:FAILED no-verdict'
    return done(outcome, { failIds: fails, report: tail(fix.out, 40) })
  }
  resposta = respostaAoQa(fix.out)
}

return done('VERIFY:BLOCKED qa-loop-exhausted', {})
