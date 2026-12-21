// Does the agent describe its own edits as its own, both when it extends a workflow the human started and when it
// builds one on an empty canvas?
//   cd app/frontend && npx tsx ../../scripts/agent_attribution_check.mts <url> --token-profile <profile> [runs] [--start nodes|empty]
// `nodes` (the default) starts from the two nodes the demo video builds by hand (crashes -> fatal test); `empty` starts
// from a blank canvas. Asks the video's question and fails a run if any of the agent's messages in the turn, not only
// its final answer, says the workflow was already there or that nothing needed changing.
import { execFileSync } from 'node:child_process'
import { writeFileSync } from 'node:fs'
import { api, configureApi } from '../app/frontend/src/api'
import { newSession, runTurn } from '../app/frontend/src/agent/agent'
import { createRuns } from '../app/frontend/src/runs/runs'
import { createGcStore } from '../app/frontend/src/workflow/store'

const PROMPT = 'Count the fatal crashes inside each Victorian SA2, then map them.'
const DISOWN = /(workflow|pipeline|canvas) (was |is )?already (set up|did|does|do|had|has|on|there|in place|answers?|counts?)|edits? (didn'?t change|changed) (anything|nothing)|didn'?t need to (change|add|edit)|no changes? (were |was )?needed|nothing (to change|needed changing)/i

const args = process.argv.slice(2)
const base = args.find((a) => a.startsWith('http')) ?? 'http://localhost:8791'
const pIdx = args.indexOf('--token-profile')
const n = Number(args.find((a) => /^\d+$/.test(a)) ?? 3)
const sIdx = args.indexOf('--start')
const start = sIdx >= 0 ? args[sIdx + 1] : 'nodes'
const headers: Record<string, string> = {}
if (pIdx >= 0) headers.Authorization = `Bearer ${JSON.parse(execFileSync('databricks', ['auth', 'token', '-p', args[pIdx + 1]]).toString()).access_token}`
configureApi({ base, headers })

const manifest = await api.catalog()
const me = await api.me()
const T = me.write_schema  // the demo layers live in the app's write schema
let failed = 0
const transcripts: unknown[] = []
for (let i = 1; i <= n; i++) {
  const gcs = createGcStore(manifest, me, {
    schema_version: 1, id: crypto.randomUUID(), name: 'Untitled workflow',
    nodes: start === 'empty' ? {} : {
      read_table_1: { kind: 'read_table', params: { table: `${T}.vic_road_crashes` }, position: { x: 60, y: 60 } },
      test_condition_1: { kind: 'test_condition', params: { condition: "severity = 'Fatal accident'" }, position: { x: 340, y: 60 } },
    },
    edges: start === 'empty' ? [] : [{ from: 'read_table_1.out', to: 'test_condition_1.in' }],
  })
  const session = newSession()
  const t0 = Date.now()
  const outcome = await runTurn(session, PROMPT, { gcs, runs: createRuns(gcs), approveWrites: async () => false }, new AbortController().signal)
  const text = outcome.status === 'done' ? outcome.text : `(${outcome.status})`
  // every message the agent wrote this turn: its progress notes between tool calls show in the chat too
  const said = session.messages.flatMap((m) => (m.role === 'assistant' && m.text ? [m.text] : []))
  const disowning = said.filter((t) => DISOWN.test(t))
  const bad = outcome.status !== 'done' || disowning.length > 0
  failed += bad ? 1 : 0
  const nodes = Object.entries(gcs.get().doc.nodes ?? {}).map(([id, x]) => `${id}:${x.kind}`)
  console.log(`${bad ? 'FAIL' : 'PASS'} run ${i} in ${Math.round((Date.now() - t0) / 1000)}s, ${outcome.steps} steps; nodes ${nodes.join(', ')}`)
  for (const t of disowning) console.log(`      disowns: ${t.replace(/\s+/g, ' ').slice(0, 200)}`)
  console.log(`      ${text.replace(/\s+/g, ' ').slice(0, 420)}`)
  transcripts.push({ run: i, bad, text, messages: session.messages })
}
writeFileSync('/tmp/geocanvas-attribution.json', JSON.stringify(transcripts, null, 2))
console.log(`\n${n - failed}/${n} turns (start: ${start}) describe the agent's own edits as its own in every message. Transcripts: /tmp/geocanvas-attribution.json`)
process.exit(failed ? 1 : 0)
