export const meta = {
  name: 'flow-specs',
  description: 'flow: write one spec (issue or local spec) per description with flow:spec, in parallel',
  whenToUse: 'Started by /flow:run --workflow for fix:/feat: descriptions. Not for direct use.',
  phases: [{ title: 'Spec', detail: 'one flow:spec per description' }],
}

// Step 1 of /flow:run as a Workflow. Each item becomes one flow:spec agent; the orchestrator
// reads the returned last line (ISSUE:<n> or PIPELINE:SKIPPED|FAILED) and FILE: lines and goes
// on with the gate. Concurrency is the Workflow's own cap.
//
// args: [{ kind: 'fix' | 'feat', description: string, local?: boolean, source?: string }]

const items = Array.isArray(args) ? args : []
if (!items.length) throw new Error('flow-specs: args must be a non-empty array of descriptions')

const lines = (t) =>
  typeof t === 'string'
    ? t
        .split('\n')
        .map((l) => l.trim())
        .filter(Boolean)
    : []

phase('Spec')
const results = await parallel(
  items.map((it, i) => async () => {
    const skill = it.kind === 'feat' ? 'feature' : 'issue'
    const argsLine = `${it.description}${it.local ? ' --local' : ''}`
    const out = await agent(
      `Arguments for the ${skill} skill: \`${argsLine}\`` +
        (it.source ? `\nBacklog source: ${it.source}` : '') +
        '\n\nWorkflow mode: you run inside a Workflow, no user is reachable. End with your usual last line.',
      { agentType: 'flow:spec', label: `spec ${i + 1}: ${it.description.slice(0, 40)}`, phase: 'Spec' },
    )
    const ls = lines(out)
    return {
      index: i,
      description: it.description,
      kind: it.kind,
      source: it.source || null,
      line: ls[ls.length - 1] || 'PIPELINE:FAILED no-verdict',
      files: ls.filter((l) => /^FILE:/.test(l)).map((l) => l.replace(/^FILE:\s*/, '')),
    }
  }),
)

return results.map(
  (r, i) =>
    r || {
      index: i,
      description: items[i].description,
      kind: items[i].kind,
      source: items[i].source || null,
      line: 'PIPELINE:FAILED agent-died',
      files: [],
    },
)
