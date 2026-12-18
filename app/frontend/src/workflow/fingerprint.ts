// A port's fingerprint hashes everything its rows depend on: the node's kind and params and
// the fingerprints of every port feeding it. Positions and labels are excluded. Results are
// cached by fingerprint, so a result at the current fingerprint is fresh and one at an older
// fingerprint is stale (drawn greyed), with no bookkeeping.
import type { Workflow } from '../types'

function canonical(v: unknown): string {
  if (Array.isArray(v)) return `[${v.map(canonical).join(',')}]`
  if (v && typeof v === 'object') {
    const o = v as Record<string, unknown>
    return `{${Object.keys(o).sort().map((k) => `${JSON.stringify(k)}:${canonical(o[k])}`).join(',')}}`
  }
  return JSON.stringify(v ?? null)
}

function fnv1a(text: string): string {
  let h = 0x811c9dc5
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i)
    h = Math.imul(h, 0x01000193)
  }
  return (h >>> 0).toString(16).padStart(8, '0')
}

/** Fingerprint of every node (its semantic state including upstream), by node id. */
export function nodeFingerprints(doc: Workflow): Record<string, string> {
  const nodes = doc.nodes ?? {}
  const edges = doc.edges ?? []
  const memo: Record<string, string> = {}
  const visiting = new Set<string>()
  const visit = (id: string): string => {
    if (memo[id]) return memo[id]
    if (visiting.has(id)) return 'cycle'
    visiting.add(id)
    const node = nodes[id]
    const inputs: Record<string, string[]> = {}
    for (const e of edges) {
      const [toNode, toPort] = e.to.split('.')
      if (toNode !== id) continue
      const [fromNode, fromPort] = e.from.split('.')
      if (!nodes[fromNode]) continue
      ;(inputs[toPort] ??= []).push(`${visit(fromNode)}:${fromPort}`)
    }
    for (const k of Object.keys(inputs)) inputs[k].sort()
    visiting.delete(id)
    memo[id] = fnv1a(canonical({ kind: node?.kind, params: node?.params ?? {}, inputs }))
    return memo[id]
  }
  for (const id of Object.keys(nodes)) visit(id)
  return memo
}

export function portFingerprint(nodeFps: Record<string, string>, portKey: string): string | undefined {
  const [node, port] = portKey.split('.')
  const fp = nodeFps[node]
  return fp ? `${fp}:${port}` : undefined
}
