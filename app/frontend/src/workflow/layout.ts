// Placement for nodes added without a position (palette double-click, the agent): to the
// right of the upstream node, nudged down until the slot is free.
import type { Position, Workflow } from '../types'

export const COL = 290
export const ROW = 150

function occupied(doc: Workflow, p: Position, except?: string): boolean {
  return Object.entries(doc.nodes ?? {}).some(
    ([id, n]) => id !== except && Math.abs((n.position?.x ?? 0) - p.x) < COL * 0.6 && Math.abs((n.position?.y ?? 0) - p.y) < ROW * 0.6,
  )
}

export function placeAfter(doc: Workflow, upstream: string | undefined): Position {
  const nodes = doc.nodes ?? {}
  let p: Position
  if (upstream && nodes[upstream]) {
    const u = nodes[upstream].position ?? { x: 0, y: 0 }
    p = { x: u.x + COL, y: u.y }
  } else {
    const xs = Object.values(nodes).map((n) => n.position?.x ?? 0)
    p = { x: xs.length ? Math.min(...xs) : 80, y: 80 }
    const ysAtX = Object.values(nodes).filter((n) => Math.abs((n.position?.x ?? 0) - p.x) < COL * 0.6).map((n) => n.position?.y ?? 0)
    if (ysAtX.length) p = { x: p.x, y: Math.max(...ysAtX) + ROW }
  }
  let guard = 0
  while (occupied(doc, p) && guard++ < 40) p = { x: p.x, y: p.y + ROW }
  return p
}

/** Layered left-to-right layout by depth, used by "Tidy" and after an agent turn. */
export function tidy(doc: Workflow): Record<string, Position> {
  const ids = Object.keys(doc.nodes ?? {})
  const preds: Record<string, string[]> = Object.fromEntries(ids.map((i) => [i, []]))
  for (const e of doc.edges ?? []) {
    const a = e.from.split('.')[0], b = e.to.split('.')[0]
    if (preds[b] && doc.nodes[a]) preds[b].push(a)
  }
  const depth: Record<string, number> = {}
  const d = (id: string, seen = new Set<string>()): number => {
    if (depth[id] !== undefined) return depth[id]
    if (seen.has(id)) return 0
    seen.add(id)
    depth[id] = preds[id].length ? Math.max(...preds[id].map((p) => d(p, seen) + 1)) : 0
    return depth[id]
  }
  ids.forEach((id) => d(id))
  const rows: Record<number, number> = {}
  const out: Record<string, Position> = {}
  for (const id of [...ids].sort((a, b) => depth[a] - depth[b] || (doc.nodes[a].position?.y ?? 0) - (doc.nodes[b].position?.y ?? 0))) {
    const col = depth[id]
    const row = (rows[col] = (rows[col] ?? -1) + 1)
    out[id] = { x: 80 + col * COL, y: 80 + row * ROW }
  }
  return out
}
