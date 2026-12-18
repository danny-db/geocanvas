// P4: drive the real agent loop (agent.ts, store.ts, runs.ts) with five fixed prompts.
//   cd app/frontend && npx tsx ../../scripts/agent_eval.mts http://localhost:8791
//   cd app/frontend && npx tsx ../../scripts/agent_eval.mts https://geocanvas-<id>.aws.databricksapps.com --token-profile <profile>
// A prompt passes when the turn ends `done`, the workflow compiles with zero errors, and the
// eval's own fresh preview of every terminal port returns at least one row. P4 needs 4 of 5.
import { execFileSync } from 'node:child_process'
import { writeFileSync } from 'node:fs'
import { api, configureApi } from '../app/frontend/src/api'
import { newSession, runTurn, terminalPorts, type AgentEvent } from '../app/frontend/src/agent/agent'
import { createRuns, isError } from '../app/frontend/src/runs/runs'
import { createGcStore } from '../app/frontend/src/workflow/store'

const PROMPTS = [
  'Count the fatal crashes inside each Victorian SA2 and show me the result.',
  'Find crash hotspots in the City of Melbourne: put each crash into a resolution 9 H3 cell and count the crashes per cell.',
  'Which Melbourne localities have the most crashes involving a pedestrian? Count them per locality.',
  'Buffer the Melbourne road network by 30 m into one corridor and keep only the City of Melbourne crashes that fall inside it.',
  'For each crash in the City of Melbourne during 2024, find the nearest road within 100 m and give its name and distance.',
]

const args = process.argv.slice(2)
const base = args.find((a) => a.startsWith('http')) ?? 'http://localhost:8791'
const profileIdx = args.indexOf('--token-profile')
const only = args.find((a) => /^\d$/.test(a))
const headers: Record<string, string> = {}
if (profileIdx >= 0) {
  const tok = JSON.parse(execFileSync('databricks', ['auth', 'token', '-p', args[profileIdx + 1]]).toString()).access_token
  headers.Authorization = `Bearer ${tok}`
}
configureApi({ base, headers })

const manifest = await api.catalog()
const me = await api.me()
const report: unknown[] = []
let passed = 0

for (const [i, prompt] of PROMPTS.entries()) {
  if (only !== undefined && Number(only) !== i + 1) continue
  const gcs = createGcStore(manifest, me, { schema_version: 1, id: crypto.randomUUID(), name: `eval ${i + 1}`, nodes: {}, edges: [] })
  const runs = createRuns(gcs)
  const tools: string[] = []
  const onEvent = (e: AgentEvent) => {
    if (e.type === 'tool_end') tools.push(`${e.ok ? 'ok ' : 'ERR'} ${e.summary}`)
    if (e.type === 'gate') tools.push(`gate: ${e.reasons.join('; ')}`)
  }
  const started = Date.now()
  const ctl = new AbortController()
  const timer = setTimeout(() => ctl.abort(), 300_000)
  const outcome = await runTurn(newSession(), prompt, { gcs, runs, approveWrites: async () => false, onEvent }, ctl.signal)
  clearTimeout(timer)
  const compiled = await gcs.ensureCompiled()
  const errors = (compiled?.diagnostics ?? []).filter((d) => d.severity === 'error')
  const terminals = terminalPorts(gcs)
  const rows: Record<string, number | string> = {}
  for (const port of terminals) {
    const r = await runs.preview(port, 50)
    rows[port] = isError(r) ? `error: ${r.message}` : r.more ? 51 : r.rows.length
  }
  const ok = outcome.status === 'done' && errors.length === 0 && terminals.length > 0 && Object.values(rows).every((n) => typeof n === 'number' && n > 0)
  passed += ok ? 1 : 0
  const doc = gcs.get().doc
  const kinds = Object.entries(doc.nodes ?? {}).map(([id, n]) => `${id}:${n.kind}`)
  const entry = { prompt, ok, status: outcome.status, verified: outcome.status === 'done' ? outcome.verified : null, steps: outcome.steps, seconds: Math.round((Date.now() - started) / 1000), nodes: kinds, edges: (doc.edges ?? []).map((e) => `${e.from}>${e.to}`), compile_errors: errors.map((d) => `${d.node}: ${d.message}`), terminal_rows: rows, tools, answer: outcome.status === 'done' ? outcome.text.slice(0, 400) : (outcome as { message?: string }).message }
  report.push(entry)
  console.log(`${ok ? 'PASS' : 'FAIL'} ${String(entry.seconds).padStart(4)}s ${String(outcome.steps).padStart(2)} steps  ${prompt}`)
  console.log(`      nodes: ${kinds.join(', ')}`)
  console.log(`      terminal rows: ${JSON.stringify(rows)}${errors.length ? `  compile errors: ${entry.compile_errors.join('; ')}` : ''}`)
  if (!ok) for (const t of tools.slice(-6)) console.log(`      ${t}`)
}

writeFileSync('/tmp/geocanvas-agent-eval.json', JSON.stringify(report, null, 2))
const total = only !== undefined ? 1 : PROMPTS.length
console.log(`\nP4: ${passed}/${total} prompts built a workflow that compiles, runs and returns rows (need ${only !== undefined ? 1 : 4}). Details: /tmp/geocanvas-agent-eval.json`)
process.exit(passed >= (only !== undefined ? 1 : 4) ? 0 : 1)
