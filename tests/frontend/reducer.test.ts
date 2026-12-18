// Run: cd app/frontend && npx tsx ../../tests/frontend/reducer.test.ts
// Exercises the real reducer and port rules with a small fake catalog.
import assert from 'node:assert/strict'
import { applyCommands, type CatalogIndex } from '../../app/frontend/src/workflow/reducer'
import { outputPorts } from '../../app/frontend/src/workflow/ports'
import { nodeFingerprints } from '../../app/frontend/src/workflow/fingerprint'
import type { Command, TransformerSpec, Workflow } from '../../app/frontend/src/types'

const spec = (kind: string, inputs: string[], outputs: TransformerSpec['outputs']): TransformerSpec => ({
  kind, label: kind, role: inputs.length ? 'transformer' : 'reader', category: 'geometry', summary: '', docs_md: '', keywords: [],
  inputs: inputs.map((name) => ({ name, label: name, requires_geometry: false, optional: false })), outputs, params: [], examples: [],
})
const out = (...names: string[]): TransformerSpec['outputs'] => ({ kind: 'static', ports: names.map((n, i) => ({ name: n, label: n, doc: '', primary: i === 0 })) })
const catalog: CatalogIndex = new Map([
  ['read_table', spec('read_table', [], out('out', 'rejected'))],
  ['buffer', spec('buffer', ['in'], out('out'))],
  ['route_by_conditions', spec('route_by_conditions', ['in'], { kind: 'per_row', param: 'routes', name_field: 'port', row_port: { name: 'route', label: 'route', doc: '', primary: true }, extra: [{ name: 'unfiltered', label: 'Unfiltered', doc: '', primary: false }] })],
])
const empty: Workflow = { schema_version: 1, id: 'test-workflow-0001', name: 't', nodes: {}, edges: [] }
const run = (doc: Workflow, cmds: Command[]) => applyCommands(doc, cmds, catalog)

// add and auto-connect
let r = run(empty, [
  { op: 'add_node', id: 'crashes', kind: 'read_table', params: { table: 'a.b.c' } },
  { op: 'add_node', id: 'buf', kind: 'buffer', params: { distance: '50 m' }, connect_from: 'crashes.out' },
])
assert.equal(r.ok, true)
assert.deepEqual(r.created, ['crashes', 'buf'])
assert.deepEqual(r.doc.edges, [{ from: 'crashes.out', to: 'buf.in' }])
assert.ok(r.doc.nodes!.buf.position!.x > r.doc.nodes!.crashes.position!.x, 'downstream node is placed to the right')
const base = r.doc

// idempotent re-add and re-connect
r = run(base, [{ op: 'add_node', id: 'buf', kind: 'buffer', params: { distance: '50 m' } }, { op: 'connect', from: 'crashes.out', to: 'buf.in' }])
assert.equal(r.ok, true)
assert.equal(r.doc.edges!.length, 1)
assert.deepEqual(r.created, [])

// id clash with different params is an error, and the batch is atomic
r = run(base, [{ op: 'set_label', id: 'buf', label: 'Zone' }, { op: 'add_node', id: 'buf', kind: 'buffer', params: { distance: '9 m' } }])
assert.equal(r.ok, false)
assert.equal(r.errors[0].index, 1)
assert.equal(r.errors[0].code, 'id_taken')
assert.equal(r.doc, base, 'nothing applied on failure')

// direction and cycle checks
r = run(base, [{ op: 'connect', from: 'buf.in', to: 'crashes.out' }])
assert.equal(r.errors[0].code, 'wrong_direction')
r = run(base, [{ op: 'add_node', id: 'b2', kind: 'buffer', connect_from: 'buf.out' }, { op: 'connect', from: 'b2.out', to: 'buf.in' }])
assert.equal(r.errors[0].code, 'cycle')

// insert into an edge
r = run(base, [{ op: 'insert_node', id: 'mid', kind: 'buffer', on: { from: 'crashes.out', to: 'buf.in' } }])
assert.equal(r.ok, true)
assert.deepEqual(new Set(r.doc.edges!.map((e) => `${e.from}>${e.to}`)), new Set(['crashes.out>mid.in', 'mid.out>buf.in']))

// per-row ports appear from params, and edges from removed rows are dropped
r = run(base, [
  { op: 'add_node', id: 'route', kind: 'route_by_conditions', params: { routes: [{ port: 'fatal', condition: 'x' }, { port: 'serious', condition: 'y' }] }, connect_from: 'crashes.out' },
  { op: 'add_node', id: 'b3', kind: 'buffer', connect_from: 'route.serious' },
])
assert.equal(r.ok, true)
assert.deepEqual(outputPorts(catalog.get('route_by_conditions')!, r.doc.nodes!.route.params as Record<string, unknown>), ['fatal', 'serious', 'unfiltered'])
const withRoute = r.doc
r = run(withRoute, [{ op: 'set_params', id: 'route', params: { routes: [{ port: 'fatal', condition: 'x' }] } }])
assert.equal(r.ok, true)
assert.deepEqual(r.dropped, [{ from: 'route.serious', to: 'b3.in' }])

// fingerprints ignore positions but follow upstream params
const moved = run(base, [{ op: 'move_nodes', positions: { crashes: { x: 999, y: 999 } } }]).doc
assert.equal(nodeFingerprints(moved).buf, nodeFingerprints(base).buf)
const retuned = run(base, [{ op: 'set_params', id: 'crashes', params: { table: 'x.y.z' } }]).doc
assert.notEqual(nodeFingerprints(retuned).buf, nodeFingerprints(base).buf)

// remove cascades edges; removing again is a no-op
r = run(base, [{ op: 'remove_nodes', ids: ['crashes'] }, { op: 'remove_nodes', ids: ['crashes'] }])
assert.equal(r.ok, true)
assert.deepEqual(r.doc.edges, [])

console.log('reducer.test.ts: all assertions passed')
