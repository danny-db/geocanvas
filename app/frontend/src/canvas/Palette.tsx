import { useMemo, useState } from 'react'
import { HUMAN, gc, useGc } from '../workflow/store'
import type { TransformerSpec } from '../types'

export const DRAG_MIME = 'application/x-geocanvas-kind'

const CATEGORY_NAME: Record<string, string> = {
  sources: 'Sources', attributes: 'Attributes', filters: 'Filters and routing', aggregate: 'Aggregate', joins: 'Joins',
  geometry: 'Geometry', measure: 'Measure', grids: 'Grids', sinks: 'Outputs',
}

function matches(t: TransformerSpec, q: string): boolean {
  if (!q) return true
  const hay = `${t.label} ${t.kind} ${t.summary} ${t.keywords.join(' ')}`.toLowerCase()
  return q.toLowerCase().split(/\s+/).every((w) => hay.includes(w))
}

/** Add a transformer next to the selected node, connected to its primary output when possible. */
export function quickAdd(kind: string) {
  const s = gc().get()
  const sel = s.selectedNode
  const spec = s.catalog.get(kind)
  let connect_from: string | undefined
  if (sel && spec?.inputs.length) {
    const node = s.doc.nodes?.[sel]
    const selSpec = node ? s.catalog.get(node.kind) : undefined
    if (selSpec?.outputs) {
      const out = selSpec.outputs.kind === 'static' ? (selSpec.outputs.ports.find((p) => p.primary) ?? selSpec.outputs.ports[0])?.name : undefined
      if (out) connect_from = `${sel}.${out}`
    }
  }
  const r = gc().dispatch([{ op: 'add_node', kind, params: {}, connect_from }], HUMAN, `Add ${spec?.label ?? kind}`)
  if (r.ok && r.created[0]) gc().select(r.created[0])
}

export function Palette() {
  const manifest = useGc((s) => s.manifest)
  const agentHolds = useGc((s) => s.lease.holder === 'agent')
  const [q, setQ] = useState('')
  const groups = useMemo(() => {
    const byCat = new Map<string, TransformerSpec[]>()
    for (const t of manifest.transformers) if (matches(t, q)) byCat.set(t.category, [...(byCat.get(t.category) ?? []), t])
    return [...byCat.entries()]
  }, [manifest, q])
  return (
    <aside className="palette" data-testid="palette">
      <div className="palette-search">
        <input className="input" placeholder={`Search ${manifest.transformers.length} transformers`} value={q} onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && groups[0]?.[1][0]) quickAdd(groups[0][1][0].kind) }} data-testid="palette-search" />
      </div>
      <div className="palette-list">
        {groups.map(([cat, items]) => (
          <div key={cat}>
            <div className="palette-cat"><i style={{ background: `var(--cat-${cat})` }} />{CATEGORY_NAME[cat] ?? cat}</div>
            {items.map((t) => (
              <div
                key={t.kind}
                className="palette-item"
                draggable={!agentHolds}
                onDragStart={(e) => { e.dataTransfer.setData(DRAG_MIME, t.kind); e.dataTransfer.effectAllowed = 'move' }}
                onDoubleClick={() => !agentHolds && quickAdd(t.kind)}
                title="Drag onto the canvas, or double-click to add after the selected node"
                data-testid={`palette-${t.kind}`}
              >
                <div className="bar" style={{ background: `var(--cat-${cat})` }} />
                <div>
                  <div className="name">{t.label}</div>
                  <div className="sum">{t.summary}</div>
                </div>
              </div>
            ))}
          </div>
        ))}
        {!groups.length && <div className="empty">No transformer matches “{q}”.</div>}
      </div>
    </aside>
  )
}
