// Roda um script de workflows/ com agent() simulado. Uso:
//   node workflow_harness.mjs <script.js> <scenario.json>
// scenario: { args: {...}, replies: { "<agentType>": [resposta1, resposta2, ...] } }
// Imprime JSON: { result, calls: [{ agentType, label, hasSchema, prompt }] }
import { readFileSync } from 'node:fs'

const [scriptPath, scenarioPath] = process.argv.slice(2)
const scenario = JSON.parse(readFileSync(scenarioPath, 'utf8'))
const src = readFileSync(scriptPath, 'utf8').replace(/^export const meta/m, 'const meta')
const queues = Object.fromEntries(Object.entries(scenario.replies || {}).map(([k, v]) => [k, [...v]]))
const calls = []

async function agent(prompt, opts = {}) {
  calls.push({ agentType: opts.agentType, label: opts.label, hasSchema: !!opts.schema, prompt })
  const q = queues[opts.agentType] || []
  if (!q.length) throw new Error(`no scripted reply left for ${opts.agentType}`)
  return q.shift()
}
const log = () => {}
const phase = () => {}
const parallel = async (fns) => Promise.all(fns.map((f) => f()))

const AsyncFunction = Object.getPrototypeOf(async () => {}).constructor
const run = new AsyncFunction('args', 'agent', 'log', 'phase', 'parallel', src)
try {
  const result = await run(scenario.args, agent, log, phase, parallel)
  console.log(JSON.stringify({ result, calls }))
} catch (e) {
  console.log(JSON.stringify({ error: String(e.message || e), calls }))
}
