// The only way the workflow document changes. Pure, atomic and idempotent: a batch applies
// in full or not at all (errors name the command index), and repeating a command is a no-op,
// so the agent can retry after a network error with no double effect.
import type { Command, EdgeDoc, NodeDoc, TransformerSpec, Workflow } from '../types'
import { placeAfter } from './layout'
import { inputPorts, outputPorts, primaryOutput } from './ports'

export type CatalogIndex = Map<string, TransformerSpec>

export type EditErrorCode = 'unknown_node' | 'unknown_kind' | 'unknown_port' | 'wrong_direction' | 'id_taken' | 'cycle' | 'stale_lease' | 'bad_command'
export interface EditError { index: number; code: EditErrorCode; message: string }
export interface ApplyResult { ok: boolean; doc: Workflow; created: string[]; errors: EditError[]; dropped: EdgeDoc[] }

const SLUG = /^[a-z][a-z0-9_]{0,39}$/

export function normalize(doc: Workflow): Workflow {
  return { ...doc, nodes: { ...(doc.nodes ?? {}) }, edges: [...(doc.edges ?? [])] }
}

function split(key: string): [string, string] {
  const i = key.indexOf('.')
  return [key.slice(0, i), key.slice(i + 1)]
}

function sameJson(a: unknown, b: unknown): boolean {
  return JSON.stringify(a ?? {}) === JSON.stringify(b ?? {})
}

function wouldCycle(edges: EdgeDoc[], from: string, to: string): boolean {
  // adding from -> to closes a loop if `to` already reaches `from`
  const succ = new Map<string, string[]>()
  for (const e of edges) {
    const a = split(e.from)[0], b = split(e.to)[0]
    succ.set(a, [...(succ.get(a) ?? []), b])
  }
  const stack = [to], seen = new Set<string>()
  while (stack.length) {
    const n = stack.pop()!
    if (n === from) return true
    if (seen.has(n)) continue
    seen.add(n)
    stack.push(...(succ.get(n) ?? []))
  }
  return false
}

function nextId(doc: Workflow, kind: string): string {
  let i = 1
  while (doc.nodes![`${kind}_${i}`]) i++
  return `${kind}_${i}`
}

class Batch {
  doc: Workflow
  created: string[] = []
  dropped: EdgeDoc[] = []
  constructor(doc: Workflow, private catalog: CatalogIndex) {
    this.doc = normalize(doc)
  }

  spec(nodeId: string): TransformerSpec | undefined {
    const n = this.doc.nodes![nodeId]
    return n ? this.catalog.get(n.kind) : undefined
  }

  checkFrom(key: string): EditError | null {
    const [node, port] = split(key)
    const n = this.doc.nodes![node]
    if (!n) return { index: -1, code: 'unknown_node', message: `no node ${node}` }
    const spec = this.catalog.get(n.kind)
    if (spec && !outputPorts(spec, n.params ?? {}).includes(port)) {
      const isInput = inputPorts(spec).includes(port)
      return { index: -1, code: isInput ? 'wrong_direction' : 'unknown_port', message: isInput ? `${key} is an input; connect from an output` : `${node} has no output ${port} (outputs: ${outputPorts(spec, n.params ?? {}).join(', ')})` }
    }
    return null
  }

  checkTo(key: string): EditError | null {
    const [node, port] = split(key)
    const n = this.doc.nodes![node]
    if (!n) return { index: -1, code: 'unknown_node', message: `no node ${node}` }
    const spec = this.catalog.get(n.kind)
    if (spec && !inputPorts(spec).includes(port)) {
      const isOutput = outputPorts(spec, n.params ?? {}).includes(port)
      return { index: -1, code: isOutput ? 'wrong_direction' : 'unknown_port', message: isOutput ? `${key} is an output; connect to an input` : `${node} has no input ${port} (inputs: ${inputPorts(spec).join(', ') || 'none'})` }
    }
    return null
  }

  connect(from: string, to: string): EditError | null {
    const bad = this.checkFrom(from) ?? this.checkTo(to)
    if (bad) return bad
    if (split(from)[0] === split(to)[0] || wouldCycle(this.doc.edges!, split(from)[0], split(to)[0])) {
      return { index: -1, code: 'cycle', message: `${from} -> ${to} would create a loop` }
    }
    if (!this.doc.edges!.some((e) => e.from === from && e.to === to)) this.doc.edges!.push({ from, to })
    return null
  }

  addNode(id: string | null | undefined, kind: string, params: Record<string, unknown>, position?: { x: number; y: number } | null, upstream?: string): string | EditError {
    const spec = this.catalog.get(kind)
    if (!spec) return { index: -1, code: 'unknown_kind', message: `unknown transformer kind ${kind}` }
    if (id) {
      if (!SLUG.test(id)) return { index: -1, code: 'bad_command', message: `node id ${id} must be lower_snake_case` }
      const existing = this.doc.nodes![id]
      if (existing) {
        if (existing.kind === kind && sameJson(existing.params, params)) return id
        return { index: -1, code: 'id_taken', message: `node id ${id} is already used by a ${existing.kind}` }
      }
    }
    const nid = id || nextId(this.doc, kind)
    const node: NodeDoc = { kind, params: params as NodeDoc['params'], position: position ?? placeAfter(this.doc, upstream) }
    this.doc.nodes![nid] = node
    this.created.push(nid)
    return nid
  }

  dropDeadEdges(nodeId: string): void {
    const spec = this.spec(nodeId)
    if (!spec) return
    const outs = outputPorts(spec, this.doc.nodes![nodeId].params ?? {})
    const keep: EdgeDoc[] = []
    for (const e of this.doc.edges!) {
      const [n, p] = split(e.from)
      if (n === nodeId && !outs.includes(p)) this.dropped.push(e)
      else keep.push(e)
    }
    this.doc.edges = keep
  }

  apply(c: Command): EditError | null {
    switch (c.op) {
      case 'add_node': {
        let upstream: string | undefined
        if (c.connect_from) {
          const bad = this.checkFrom(c.connect_from)
          if (bad) return bad
          upstream = split(c.connect_from)[0]
        }
        const r = this.addNode(c.id, c.kind, (c.params ?? {}) as Record<string, unknown>, c.position, upstream)
        if (typeof r !== 'string') return r
        if (c.connect_from) {
          const first = inputPorts(this.catalog.get(c.kind)!)[0]
          if (!first) return { index: -1, code: 'unknown_port', message: `${c.kind} has no input to connect to` }
          return this.connect(c.connect_from, `${r}.${first}`)
        }
        return null
      }
      case 'insert_node': {
        const edge = this.doc.edges!.find((e) => e.from === c.on.from && e.to === c.on.to)
        if (!edge) return { index: -1, code: 'unknown_port', message: `no edge ${c.on.from} -> ${c.on.to}` }
        const spec = this.catalog.get(c.kind)
        if (!spec) return { index: -1, code: 'unknown_kind', message: `unknown transformer kind ${c.kind}` }
        const fromNode = split(c.on.from)[0]
        const toPos = this.doc.nodes![split(c.on.to)[0]]?.position
        const fromPos = this.doc.nodes![fromNode]?.position
        const mid = fromPos && toPos ? { x: (fromPos.x + toPos.x) / 2, y: (fromPos.y + toPos.y) / 2 + 40 } : undefined
        const r = this.addNode(c.id, c.kind, (c.params ?? {}) as Record<string, unknown>, mid, fromNode)
        if (typeof r !== 'string') return r
        this.doc.edges = this.doc.edges!.filter((e) => e !== edge)
        const input = inputPorts(spec)[0]
        const output = primaryOutput(spec, (c.params ?? {}) as Record<string, unknown>)
        if (!input || !output) return { index: -1, code: 'unknown_port', message: `${c.kind} cannot be spliced into an edge` }
        return this.connect(c.on.from, `${r}.${input}`) ?? this.connect(`${r}.${output}`, c.on.to)
      }
      case 'set_params': {
        const n = this.doc.nodes![c.id]
        if (!n) return { index: -1, code: 'unknown_node', message: `no node ${c.id}` }
        const params: Record<string, unknown> = { ...(n.params ?? {}) }
        for (const [k, v] of Object.entries(c.params ?? {})) {
          if (v === null) delete params[k]
          else params[k] = v
        }
        this.doc.nodes![c.id] = { ...n, params: params as NodeDoc['params'] }
        this.dropDeadEdges(c.id)
        return null
      }
      case 'set_label': {
        const n = this.doc.nodes![c.id]
        if (!n) return { index: -1, code: 'unknown_node', message: `no node ${c.id}` }
        this.doc.nodes![c.id] = { ...n, label: c.label ?? null }
        return null
      }
      case 'move_nodes': {
        for (const [id, p] of Object.entries(c.positions ?? {})) {
          const n = this.doc.nodes![id]
          if (n) this.doc.nodes![id] = { ...n, position: p }
        }
        return null
      }
      case 'connect':
        return this.connect(c.from, c.to)
      case 'disconnect':
        this.doc.edges = this.doc.edges!.filter((e) => !(e.from === c.from && e.to === c.to))
        return null
      case 'remove_nodes': {
        const gone = new Set(c.ids)
        for (const id of gone) delete this.doc.nodes![id]
        this.doc.edges = this.doc.edges!.filter((e) => !gone.has(split(e.from)[0]) && !gone.has(split(e.to)[0]))
        return null
      }
      case 'load':
        this.doc = normalize(c.workflow)
        return null
      default:
        return { index: -1, code: 'bad_command', message: `unknown command ${(c as { op?: string }).op}` }
    }
  }
}

export function applyCommands(doc: Workflow, commands: Command[], catalog: CatalogIndex): ApplyResult {
  const batch = new Batch(doc, catalog)
  const errors: EditError[] = []
  commands.forEach((c, index) => {
    if (errors.length) return
    const err = batch.apply(c)
    if (err) errors.push({ ...err, index })
  })
  if (errors.length) return { ok: false, doc, created: [], errors, dropped: [] }
  return { ok: true, doc: batch.doc, created: batch.created, errors: [], dropped: batch.dropped }
}
