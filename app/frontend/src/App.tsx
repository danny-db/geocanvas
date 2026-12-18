import { useEffect, useState } from 'react'
import { api, ApiError } from './api'
import { ChatPanel } from './agent/ChatPanel'
import { Canvas } from './canvas/Canvas'
import { Palette } from './canvas/Palette'
import { ErrorBoundary } from './ErrorBoundary'
import { Inspector } from './inspect/Inspector'
import { NodePanel } from './params/NodePanel'
import { runs } from './runs/runs'
import { SAMPLES } from './samples'
import type { SavedRevision } from './types'
import { gc, newWorkflow, useGc } from './workflow/store'

function Notice() {
  const notice = useGc((s) => s.notice)
  const [shown, setShown] = useState<number | null>(null)
  useEffect(() => {
    if (!notice) return
    setShown(notice.at)
    const t = setTimeout(() => setShown(null), 4200)
    return () => clearTimeout(t)
  }, [notice])
  if (!notice || shown !== notice.at) return null
  return <div className={`notice ${notice.tone}`} role="status">{notice.text}</div>
}

function OpenMenu({ onClose }: { onClose: () => void }) {
  const [saved, setSaved] = useState<SavedRevision[] | null>(null)
  useEffect(() => { api.listWorkflows().then(setSaved).catch(() => setSaved([])) }, [])
  const open = async (id: string) => {
    const r = await api.loadWorkflow(id)
    gc().replaceDocument(r.workflow, r.rev)
    onClose()
  }
  return (
    <div className="menu" onMouseLeave={onClose}>
      <div className="menu-title">Samples</div>
      {SAMPLES.map((s) => (
        <button key={s.title} className="menu-item" onClick={() => { gc().replaceDocument(s.workflow(gc().get().me?.write_schema ?? 'main.geocanvas'), 0, `Open sample ${s.title}`); onClose() }}>
          <b>{s.title}</b><span>{s.blurb}</span>
        </button>
      ))}
      <div className="menu-title">Saved workflows</div>
      {saved === null && <div className="menu-empty">Loading…</div>}
      {saved?.length === 0 && <div className="menu-empty">Nothing saved yet.</div>}
      {saved?.map((w) => (
        <button key={w.id} className="menu-item" onClick={() => open(w.id)}>
          <b>{w.name || 'Untitled'}</b><span>revision {w.rev} · {w.saved_at?.slice(0, 16)}</span>
        </button>
      ))}
    </div>
  )
}

function Header() {
  const name = useGc((s) => s.doc.name)
  const me = useGc((s) => s.me)
  const agentHolds = useGc((s) => s.lease.holder === 'agent')
  const nodeCount = useGc((s) => Object.keys(s.doc.nodes ?? {}).length)
  const hasWriters = useGc((s) => Object.values(s.doc.nodes ?? {}).some((n) => s.catalog.get(n.kind)?.role === 'writer'))
  const [busy, setBusy] = useState<string | null>(null)
  const [menu, setMenu] = useState(false)

  const run = async () => {
    setBusy('run')
    try {
      const out = await runs().countAll()
      const failed = Object.keys(out.errors).length
      gc().notify(failed ? `Counted ${out.ports.length - failed} ports; ${failed} failed (see the Log tab)` : `Counted ${out.ports.length} ports`, failed ? 'warn' : 'info')
    } catch (e) {
      gc().notify(e instanceof Error ? e.message : String(e), 'error')
    } finally { setBusy(null) }
  }
  const write = async () => {
    const writers = runs().writers()
    if (!confirm(`Write ${writers.length} table${writers.length > 1 ? 's' : ''} to ${me?.write_schema ?? 'the output schema'}?`)) return
    setBusy('write')
    try {
      const results = await runs().write(writers)
      const ok = results.filter((r) => 'kind' in r).length
      gc().notify(`${ok} of ${writers.length} tables written`, ok === writers.length ? 'info' : 'warn')
    } finally { setBusy(null) }
  }
  const save = async () => {
    const s = gc().get()
    setBusy('save')
    try {
      const saved = await api.saveWorkflow(s.doc.id, s.savedRev, s.doc)
      gc().markSaved(saved.rev)
      gc().notify(`Saved revision ${saved.rev}`)
    } catch (e) {
      gc().notify(e instanceof ApiError && e.status === 409 ? 'Someone saved this workflow since you opened it. Open it again, or rename to save a copy.' : String(e), 'error')
    } finally { setBusy(null) }
  }
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement
      if (target.closest('input, textarea, select, [contenteditable]')) return
      const mod = e.metaKey || e.ctrlKey
      if (mod && e.key.toLowerCase() === 'z') { e.preventDefault(); e.shiftKey ? gc().redo() : gc().undo() }
      if (mod && e.key.toLowerCase() === 's') { e.preventDefault(); void save() }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })
  return (
    <header className="header">
      <div className="brand"><div className="brand-mark"><svg width="16" height="16" viewBox="0 0 16 16"><circle cx="5" cy="5" r="2.6" fill="#fff" /><circle cx="11" cy="11" r="2.6" fill="#fff" /><path d="M6.6 6.6 L9.4 9.4" stroke="#fff" strokeWidth="1.8" /></svg></div>GeoCanvas</div>
      <input className="wf-name" value={name ?? ''} onChange={(e) => gc().rename(e.target.value)} disabled={agentHolds} aria-label="Workflow name" data-testid="workflow-name" />
      <div style={{ position: 'relative' }}>
        <button className="btn" onClick={() => setMenu((m) => !m)} disabled={agentHolds}>Open</button>
        {menu && <OpenMenu onClose={() => setMenu(false)} />}
      </div>
      <button className="btn" disabled={agentHolds} onClick={() => { if (!gc().dirty() || confirm('Start a new workflow? Unsaved changes are kept in undo history only.')) gc().replaceDocument(newWorkflow(), 0, 'New workflow') }}>New</button>
      <button className="btn" onClick={save} disabled={busy !== null || agentHolds || !nodeCount}>{busy === 'save' ? 'Saving…' : 'Save'}</button>
      <div className="header-spacer" />
      <div className="identity">Queries run as <b>{me?.email ?? 'you'}</b></div>
      {hasWriters && <button className="btn" onClick={write} disabled={busy !== null || agentHolds} data-testid="write-button">{busy === 'write' ? 'Writing…' : 'Write tables'}</button>}
      <button className="btn btn-primary" onClick={run} disabled={busy !== null || !nodeCount} data-testid="run-button">{busy === 'run' ? 'Running…' : '▶ Run'}</button>
    </header>
  )
}

export function App() {
  const agentHolds = useGc((s) => s.lease.holder === 'agent')
  const activity = useGc((s) => s.activity)
  return (
    <div className="app">
      <Header />
      <div className="body">
        <Palette />
        <div className="center">
          <ErrorBoundary label="The canvas hit a rendering error.">
            <Canvas />
            {agentHolds && (
              <div className="agent-banner" data-testid="agent-banner">
                <span className="dot-pulse" />{activity?.label ?? 'The agent is working on the canvas'}
                <button className="btn btn-sm" onClick={() => window.dispatchEvent(new CustomEvent('geocanvas:stop-agent'))}>Stop</button>
              </div>
            )}
            <NodePanel />
          </ErrorBoundary>
          <ErrorBoundary label="The inspector hit a rendering error.">
            <Inspector />
          </ErrorBoundary>
        </div>
        <ErrorBoundary label="The agent panel hit a rendering error.">
          <ChatPanel />
        </ErrorBoundary>
      </div>
      <Notice />
    </div>
  )
}
