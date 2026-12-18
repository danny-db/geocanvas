// Previews, counts, describes and writes. Each target is its own statement; the
// server waits up to 10 s and returns Pending for anything slower, which we poll. Results
// land in the store by port fingerprint, so the canvas and inspector update as they arrive.
import { api } from '../api'
import type { CountResult, DescribeResult, ExecError, ExecResult, PreviewResult, Target, Ticket, Workflow, WriteResult } from '../types'
import { nodeFingerprints, portFingerprint } from '../workflow/fingerprint'
import { outputPorts } from '../workflow/ports'
import type { GcStore } from '../workflow/store'

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))
export const isError = (x: unknown): x is ExecError => !!x && typeof x === 'object' && 'message' in x && !('kind' in x)

export interface CountAllOutcome {
  counts: Record<string, number>
  errors: Record<string, ExecError>
  culprits: string[]
  ports: string[]
}

export function createRuns(gcs: GcStore) {
  const pending = new Set<string>()

  async function execute(doc: Workflow, targets: Target[], signal?: AbortSignal): Promise<(ExecResult | ExecError)[]> {
    const out: (ExecResult | ExecError)[] = []
    for (let i = 0; i < targets.length; i += 8) {
      const chunk = targets.slice(i, i + 8)
      let { tickets } = await api.runs(doc, chunk, signal)
      tickets.forEach((t) => t.state === 'pending' && pending.add(t.statement_id))
      let waited = 0
      while (tickets.some((t) => t.state === 'pending')) {
        if (signal?.aborted) {
          const ids = tickets.filter((t): t is Extract<Ticket, { state: 'pending' }> => t.state === 'pending').map((t) => t.statement_id)
          void api.cancel(ids)
          throw new DOMException('aborted', 'AbortError')
        }
        await sleep(waited < 5000 ? 700 : 1500)
        waited += 700
        const open = tickets.filter((t): t is Extract<Ticket, { state: 'pending' }> => t.state === 'pending')
        const polled = (await api.poll(open.map((t) => ({ statement_id: t.statement_id, resume: t.resume })), signal)).tickets
        let j = 0
        tickets = tickets.map((t) => (t.state === 'pending' ? polled[j++] : t))
      }
      tickets.forEach((t, k) => {
        if (t.state === 'done') out.push(t.result)
        else if (t.state === 'failed') out.push(t.error)
        else out.push({ message: `still running (${chunk[k].kind})` })
      })
      pending.clear()
    }
    return out
  }

  function record(doc: Workflow, port: string, patch: Parameters<GcStore['putResult']>[2]) {
    const fp = portFingerprint(nodeFingerprints(doc), port)
    if (fp) gcs.putResult(fp, port, patch)
  }

  async function preview(port: string, limit = 1000, signal?: AbortSignal): Promise<PreviewResult | ExecError> {
    const doc = gcs.get().doc
    const [r] = await execute(doc, [{ kind: 'preview', port, limit }], signal)
    if (isError(r)) record(doc, port, { error: r })
    else if (r.kind === 'preview') record(doc, port, { preview: r, columns: r.columns, error: undefined, ...(r.more ? {} : { count: r.rows.length }) })
    return r as PreviewResult | ExecError
  }

  async function count(port: string, signal?: AbortSignal): Promise<CountResult | ExecError> {
    const doc = gcs.get().doc
    const [r] = await execute(doc, [{ kind: 'count', port }], signal)
    if (isError(r)) record(doc, port, { error: r })
    else if (r.kind === 'count') record(doc, port, { count: r.count, error: undefined })
    return r as CountResult | ExecError
  }

  async function describe(ports: string[], signal?: AbortSignal): Promise<(DescribeResult | ExecError)[]> {
    const doc = gcs.get().doc
    const rs = await execute(doc, ports.map((port) => ({ kind: 'describe', port })), signal)
    rs.forEach((r, i) => { if (!isError(r) && r.kind === 'describe') record(doc, ports[i], { columns: r.columns }) })
    return rs as (DescribeResult | ExecError)[]
  }

  /** Every output port in topological order, so counts fill in left to right. */
  function portsInOrder(doc: Workflow): string[] {
    const nodes = doc.nodes ?? {}
    const indeg: Record<string, number> = Object.fromEntries(Object.keys(nodes).map((n) => [n, 0]))
    const succ: Record<string, string[]> = {}
    for (const e of doc.edges ?? []) {
      const a = e.from.split('.')[0], b = e.to.split('.')[0]
      if (!(a in indeg) || !(b in indeg)) continue
      indeg[b]++
      ;(succ[a] ??= []).push(b)
    }
    const order: string[] = []
    const ready = Object.keys(indeg).filter((n) => indeg[n] === 0).sort((a, b) => (nodes[a].position?.x ?? 0) - (nodes[b].position?.x ?? 0))
    while (ready.length) {
      const n = ready.shift()!
      order.push(n)
      for (const m of succ[n] ?? []) if (--indeg[m] === 0) ready.push(m)
    }
    const ports: string[] = []
    for (const n of order) {
      const spec = gcs.catalogSpec(nodes[n].kind)
      if (spec) for (const p of outputPorts(spec, (nodes[n].params ?? {}) as Record<string, unknown>)) ports.push(`${n}.${p}`)
    }
    return ports
  }

  async function countAll(signal?: AbortSignal): Promise<CountAllOutcome> {
    const doc = gcs.get().doc
    const ports = portsInOrder(doc)
    const counts: Record<string, number> = {}
    const errors: Record<string, ExecError> = {}
    for (let i = 0; i < ports.length; i += 6) {
      const wave = ports.slice(i, i + 6)
      const rs = await execute(doc, wave.map((port) => ({ kind: 'count', port })), signal)
      rs.forEach((r, k) => {
        const port = wave[k]
        if (isError(r)) { errors[port] = r; record(doc, port, { error: r }) }
        else if (r.kind === 'count') { counts[port] = r.count; record(doc, port, { count: r.count, error: undefined }) }
      })
    }
    // the culprit is a failing node whose own inputs all succeeded
    const failingNodes = [...new Set(Object.keys(errors).map((p) => p.split('.')[0]))]
    const culprits = failingNodes.filter((n) =>
      (doc.edges ?? []).filter((e) => e.to.split('.')[0] === n).every((e) => !errors[e.from]),
    )
    return { counts, errors, culprits, ports }
  }

  async function write(nodes: string[], signal?: AbortSignal): Promise<(WriteResult | ExecError)[]> {
    const doc = gcs.get().doc
    return (await execute(doc, nodes.map((node) => ({ kind: 'write', node })), signal)) as (WriteResult | ExecError)[]
  }

  function writers(): string[] {
    const doc = gcs.get().doc
    return Object.entries(doc.nodes ?? {}).filter(([, n]) => gcs.catalogSpec(n.kind)?.role === 'writer').map(([id]) => id)
  }

  async function cancelAll() {
    if (pending.size) await api.cancel([...pending])
    pending.clear()
  }

  return { preview, count, describe, countAll, write, writers, cancelAll, portsInOrder }
}

export type RunsClient = ReturnType<typeof createRuns>

let currentRuns: RunsClient | null = null
export function setRuns(r: RunsClient) { currentRuns = r }
export function runs(): RunsClient {
  if (!currentRuns) throw new Error('runs not created')
  return currentRuns
}
