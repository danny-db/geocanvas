import { Handle, Position, type NodeProps } from '@xyflow/react'
import { memo, useMemo } from 'react'
import { gc, useGc } from '../workflow/store'
import { isPrimaryPort, outputPorts, portLabel } from '../workflow/ports'
import { nodeFingerprints, portFingerprint } from '../workflow/fingerprint'

export const CATEGORY_ICON: Record<string, string> = {
  sources: '⤵', attributes: '≡', filters: '⑂', aggregate: 'Σ', joins: '⋈', geometry: '◯', measure: '⇔', grids: '⬡', sinks: '⤓',
}

export function formatCount(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`
  if (n >= 10_000) return `${Math.round(n / 1000)}k`
  return n.toLocaleString()
}

/** The count badge state for one output port: fresh, stale (greyed) or error. */
export function usePortCount(portKey: string): { text?: string; state: 'fresh' | 'stale' | 'err' | 'none'; title?: string } {
  const doc = useGc((s) => s.doc)
  const results = useGc((s) => s.results)
  const lastFp = useGc((s) => s.lastFp)
  return useMemo(() => {
    const fp = portFingerprint(nodeFingerprints(doc), portKey)
    const fresh = fp ? results[fp] : undefined
    const r = fresh ?? (lastFp[portKey] ? results[lastFp[portKey]] : undefined)
    if (!r) return { state: 'none' }
    if (r.error) return { text: '!', state: 'err', title: r.error.message }
    if (r.count === undefined) return { state: 'none' }
    return { text: formatCount(r.count), state: fresh ? 'fresh' : 'stale', title: `${r.count.toLocaleString()} features${fresh ? '' : ' (before your last change)'}` }
  }, [doc, results, lastFp, portKey])
}

function PortCount({ portKey }: { portKey: string }) {
  const c = usePortCount(portKey)
  if (c.state === 'none') return null
  return (
    <span className={`count ${c.state === 'stale' ? 'stale' : c.state === 'err' ? 'err' : ''}`} title={c.title} data-testid="port-count">
      {c.text}
    </span>
  )
}

function NodeCardImpl({ id, selected }: NodeProps) {
  const node = useGc((s) => s.doc.nodes?.[id])
  const spec = useGc((s) => (node ? s.catalog.get(node.kind) : undefined))
  const summary = useGc((s) => s.compile?.summaries?.[id])
  // Select the stable array and filter outside the selector: zustand 5 re-renders forever on a fresh array.
  const allDiags = useGc((s) => s.compile?.diagnostics)
  const diags = (allDiags ?? []).filter((d) => d.node === id && d.severity !== 'info')
  const active = useGc((s) => s.activity?.node === id)
  const created = useGc((s) => s.lease.holder === 'agent' && !(s.turnStart?.nodes ?? {})[id])
  if (!node) return null
  const color = spec ? `var(--cat-${spec.category})` : 'var(--err)'
  const outs = spec ? outputPorts(spec, (node.params ?? {}) as Record<string, unknown>) : []
  const ins = spec?.inputs ?? []
  const errors = diags.filter((d) => d.severity === 'error')
  const rows = Math.max(ins.length, outs.length)
  const inspect = (port: string) => {
    gc().inspect(`${id}.${port}`)
  }
  return (
    <div className={`gc-node ${selected ? 'selected' : ''} ${errors.length ? 'has-error' : ''} ${active ? 'agent-active' : ''} ${created ? 'fresh' : ''}`} data-testid={`node-${id}`}>
      <div className="gc-node-head" style={{ background: `color-mix(in srgb, ${color} 9%, white)` }}>
        <div className="gc-node-icon" style={{ background: color }}>{CATEGORY_ICON[spec?.category ?? ''] ?? '?'}</div>
        <div style={{ minWidth: 0 }}>
          <div className="gc-node-title">{node.label || spec?.label || node.kind}</div>
          <div className="gc-node-kind">{id}</div>
        </div>
        {errors.length > 0 && <span className="gc-badge err" title={errors.map((e) => e.message + (e.fix ? ` (fix: ${e.fix})` : '')).join('\n')}>{errors.length} issue{errors.length > 1 ? 's' : ''}</span>}
        {!errors.length && diags.length > 0 && <span className="gc-badge warn" title={diags.map((d) => d.message).join('\n')}>!</span>}
      </div>
      <div className="gc-node-sum">{summary ?? spec?.summary ?? ''}</div>
      {rows > 0 && (
        <div className="gc-node-ports">
          {Array.from({ length: rows }).map((_, i) => {
            const inp = ins[i]
            const out = outs[i]
            const secondary = out && spec ? !isPrimaryPort(spec, out) : false
            return (
              <div key={i} style={{ display: 'contents' }}>
                <div className="gc-port in" style={{ gridColumn: 1 }}>
                  {inp && (
                    <>
                      <Handle type="target" position={Position.Left} id={inp.name} className="gc-handle" />
                      {inp.label}
                    </>
                  )}
                </div>
                <div className={`gc-port out ${secondary ? 'secondary' : ''}`} style={{ gridColumn: 2 }} onClick={(e) => { if (out) { e.stopPropagation(); inspect(out) } }}>
                  {out && (
                    <>
                      <PortCount portKey={`${id}.${out}`} />
                      <span style={{ cursor: 'pointer' }} title="Click to inspect this port">{spec ? portLabel(spec, out) : out}</span>
                      <Handle type="source" position={Position.Right} id={out} className={`gc-handle out ${secondary ? 'secondary' : ''}`} />
                    </>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

export const NodeCard = memo(NodeCardImpl)
