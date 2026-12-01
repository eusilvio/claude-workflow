export const meta = {
  name: 'flow-specs',
  description: 'flow: write one spec (issue or local spec) per description with flow:spec, in parallel',
  whenToUse: 'Started by /flow:run --workflow for fix:/feat: descriptions. Not for direct use.',
  phases: [{ title: 'Spec', detail: 'one flow:spec per description' }],
}

// Step 1 of /flow:run as a Workflow. Each item becomes one flow:spec agent returning a
// structured result (schema below); the orchestrator reads `line` (ISSUE:<n> or
// PIPELINE:SKIPPED|FAILED) and `files` and goes on with the gate. Concurrency is the
// Workflow's own cap.
//
// args: [{ kind: 'fix' | 'feat', description: string, local?: boolean, source?: string }]

const items = Array.isArray(args) ? args : []
if (!items.length) throw new Error('flow-specs: args must be a non-empty array of descriptions')

const SPEC_SCHEMA = {
  type: 'object',
  required: ['verdictLine', 'files'],
  properties: {
    verdictLine: { type: 'string', description: 'your last line, verbatim: ISSUE:<n> | PIPELINE:SKIPPED <reason> | PIPELINE:FAILED <reason>' },
    files: { type: 'array', items: { type: 'string' }, description: 'the paths the issue says the change touches (your FILE: lines)' },
  },
}

phase('Spec')
const results = await parallel(
  items.map((it, i) => async () => {
    const skill = it.kind === 'feat' ? 'feature' : 'issue'
    const argsLine = `${it.description}${it.local ? ' --local' : ''}`
    const out = await agent(
      `Arguments for the ${skill} skill: \`${argsLine}\`` +
        (it.source ? `\nBacklog source: ${it.source}` : '') +
        '\n\nWorkflow mode: you run inside a Workflow, no user is reachable. End with your usual last line and return the structured result.',
      { agentType: 'flow:spec', label: `spec ${i + 1}: ${it.description.slice(0, 40)}`, phase: 'Spec', schema: SPEC_SCHEMA },
    )
    if (!out) return null
    return {
      index: i,
      description: it.description,
      kind: it.kind,
      source: it.source || null,
      line: out.verdictLine || 'PIPELINE:FAILED no-verdict',
      files: out.files || [],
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
