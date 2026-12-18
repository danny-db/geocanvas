// Parameters for the selected node, as an overlay on the right of the canvas. The form is
// generated from the node's TransformerSpec; every edit is one set_params command.
import { Fragment, useEffect, useState, type ReactNode } from 'react'
import { CATEGORY_ICON } from '../canvas/NodeCard'
import type { Diagnostic, ParamSpec } from '../types'
import { gc, HUMAN, useGc } from '../workflow/store'
import { ParamInput, type WidgetCtx } from './widgets'
import './params.css'

/** Escape closes the panel unless the user is typing in a field. */
function EscapeCloses() {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || (e.target as HTMLElement).closest('input, textarea, select')) return
      gc().select(null)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])
  return null
}

/** Inline markdown the catalog docs use: **bold** and `code`. Rendered as elements, never as HTML. */
function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) return <b key={i}>{part.slice(2, -2)}</b>
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) return <code key={i}>{part.slice(1, -1)}</code>
    return <Fragment key={i}>{part}</Fragment>
  })
}

function Docs({ md }: { md: string }) {
  const paragraphs = md.split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean)
  if (!paragraphs.length) return null
  return <div className="np-docs">{paragraphs.map((p, i) => <p key={i}>{inline(p.replace(/\s*\n\s*/g, ' '))}</p>)}</div>
}

function Diagnostics({ items }: { items: Diagnostic[] }) {
  if (!items.length) return null
  return (
    <ul className="np-diags">
      {items.map((d, i) => (
        <li key={i} className={d.severity}>
          <div>{d.message}</div>
          {d.fix && <div className="np-fix"><b>Fix</b> {d.fix}</div>}
        </li>
      ))}
    </ul>
  )
}

function LabelInput({ id, label, placeholder }: { id: string; label: string; placeholder: string }) {
  const [draft, setDraft] = useState(label)
  const [seen, setSeen] = useState(label)
  if (label !== seen) { setSeen(label); setDraft(label) }
  const commit = () => {
    const next = draft.trim()
    if (next === label) return
    gc().dispatch([{ op: 'set_label', id, label: next || null }], HUMAN, 'Rename node')
  }
  return (
    <input className="np-label" value={draft} placeholder={placeholder} aria-label="Node label" data-testid="node-label"
      onChange={(e) => setDraft(e.target.value)} onBlur={commit}
      onKeyDown={(e) => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur(); if (e.key === 'Escape') setDraft(label) }} />
  )
}

function Field({ nodeId, spec, params, ctx, diags }: {
  nodeId: string; spec: ParamSpec; params: Record<string, unknown>; ctx: WidgetCtx; diags: Diagnostic[]
}) {
  const set = spec.name in params
  const value = set ? params[spec.name] : spec.default
  const onChange = (v: unknown) => {
    if (JSON.stringify(v) === JSON.stringify(params[spec.name])) return
    gc().dispatch([{ op: 'set_params', id: nodeId, params: { [spec.name]: v } }], HUMAN, `Edit ${spec.label}`)
  }
  const id = `np-${nodeId}-${spec.name}`
  const resettable = set && spec.default != null && JSON.stringify(value) !== JSON.stringify(spec.default)
  return (
    <div className={`field np-field ${diags.some((d) => d.severity === 'error') ? 'has-error' : ''}`} data-testid={`param-${spec.name}`}>
      <label className="field-label" htmlFor={id}>
        <span>{spec.label}{spec.required && <span className="np-req" title="Required">*</span>}</span>
        {resettable && <button type="button" className="np-reset" onClick={() => onChange(null)}>Reset</button>}
      </label>
      <ParamInput id={id} spec={spec} value={value} onChange={onChange} ctx={ctx} invalid={diags.length > 0} />
      <Diagnostics items={diags} />
      {spec.help && <div className="field-help">{spec.help}</div>}
    </div>
  )
}

export function NodePanel() {
  const id = useGc((s) => s.selectedNode)
  const node = useGc((s) => (id ? s.doc.nodes?.[id] : undefined))
  const spec = useGc((s) => (node ? s.catalog.get(node.kind) : undefined))
  const locked = useGc((s) => s.lease.holder === 'agent')
  const compile = useGc((s) => s.compile)
  const functions = useGc((s) => s.manifest.functions)
  if (!id || !node) return null

  const params = (node.params ?? {}) as Record<string, unknown>
  const diags = (compile?.diagnostics ?? []).filter((d) => d.node === id)
  const paramNames = new Set(spec?.params.map((p) => p.name))
  const nodeDiags = diags.filter((d) => !d.param || !paramNames.has(d.param))
  const ctx: WidgetCtx = {
    inputColumns: (input) => compile?.inputs?.[`${id}.${input}`],
    functions,
    params,
  }
  const color = spec ? `var(--cat-${spec.category})` : 'var(--err)'

  return (
    <aside className="np" data-testid="node-panel" aria-label="Node parameters">
      <EscapeCloses />
      <header className="np-head" style={{ background: `color-mix(in srgb, ${color} 8%, white)` }}>
        <div className="np-icon" style={{ background: color }}>{CATEGORY_ICON[spec?.category ?? ''] ?? '?'}</div>
        <div className="np-titles">
          <LabelInput key={id} id={id} label={node.label ?? ''} placeholder={spec?.label ?? node.kind} />
          <div className="np-kind">
            <span style={{ color }}>{spec?.category ?? 'unknown'}</span> · {spec?.label ?? node.kind} · <code>{id}</code>
          </div>
        </div>
        <button className="np-close" onClick={() => gc().select(null)} aria-label="Close parameters" title="Close">×</button>
      </header>
      <fieldset className="np-body" disabled={locked} key={id}>
        {locked && <div className="np-locked">The agent is editing this workflow. Press Stop to take over.</div>}
        {spec ? (
          <>
            <Docs md={spec.docs_md || spec.summary} />
            <Diagnostics items={nodeDiags} />
            {spec.params.length > 0 && <div className="np-section">Parameters</div>}
            {spec.params.map((p) => (
              <Field key={p.name} nodeId={id} spec={p} params={params} ctx={ctx} diags={diags.filter((d) => d.param === p.name)} />
            ))}
            {!spec.params.length && <div className="np-muted">This transformer has no parameters.</div>}
          </>
        ) : (
          <ul className="np-diags"><li className="error">GeoCanvas does not know the transformer kind <code>{node.kind}</code>.</li></ul>
        )}
      </fieldset>
    </aside>
  )
}
