import { Fragment, useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { runs } from '../runs/runs'
import { gc, useGc } from '../workflow/store'
import { isInvalid, newSession, runTurn, type AgentEvent, type AgentSession, type TurnOutcome } from './agent'
import './chat.css'

type Item =
  | { kind: 'user'; text: string; steering?: boolean }
  | { kind: 'assistant'; text: string; ms: number }
  | { kind: 'tool'; id: string; label: string; state: 'running' | 'ok' | 'fail'; tool: string }
  | { kind: 'gate'; reasons: string[] }
  | { kind: 'done'; outcome: TurnOutcome }
  | { kind: 'approval'; nodes: string[]; resolve: (ok: boolean) => void; answered?: boolean }

const SUGGESTIONS = [
  'Count the fatal crashes inside each Victorian SA2, then map them.',
  'Find crash hotspots in the City of Melbourne on a resolution 9 H3 grid.',
  'Which Melbourne localities have the most crashes within 30 m of a road?',
]

const TOOL_VERB: Record<string, string> = {
  apply_edits: 'Editing the canvas', preview: 'Previewing', run: 'Counting features', search_tables: 'Searching tables', describe_table: 'Reading a table',
}

/** Small, safe markdown: paragraphs, bullet and numbered lists, **bold** and `code`. */
function Markdown({ text }: { text: string }) {
  const inline = (line: string, key: number): ReactNode => {
    const parts = line.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
    return <Fragment key={key}>{parts.map((p, i) => p.startsWith('**') && p.endsWith('**') ? <b key={i}>{p.slice(2, -2)}</b> : p.startsWith('`') && p.endsWith('`') ? <code key={i}>{p.slice(1, -1)}</code> : p)}</Fragment>
  }
  const blocks: ReactNode[] = []
  let list: { ordered: boolean; items: string[] } | null = null
  const flush = () => {
    if (!list) return
    const L = list.ordered ? 'ol' : 'ul'
    blocks.push(<L key={blocks.length}>{list.items.map((it, i) => <li key={i}>{inline(it, i)}</li>)}</L>)
    list = null
  }
  for (const raw of text.split('\n')) {
    const line = raw.trimEnd()
    const bullet = /^\s*[-*]\s+(.*)/.exec(line)
    const num = /^\s*\d+[.)]\s+(.*)/.exec(line)
    if (bullet || num) {
      const ordered = !!num
      if (!list || list.ordered !== ordered) { flush(); list = { ordered, items: [] } }
      list.items.push((bullet ?? num)![1])
      continue
    }
    flush()
    if (line.trim()) blocks.push(<p key={blocks.length}>{inline(line.replace(/^#+\s*/, ''), 0)}</p>)
  }
  flush()
  return <>{blocks}</>
}

export function ChatPanel() {
  const me = useGc((s) => s.me)
  const agentHolds = useGc((s) => s.lease.holder === 'agent')
  const canUndoTurn = useGc((s) => s.lease.holder === 'human' && s.past[s.past.length - 1]?.agent === true)
  const [items, setItems] = useState<Item[]>([])
  const [draft, setDraft] = useState('')
  const [status, setStatus] = useState<string | null>(null)
  const session = useRef<AgentSession>(newSession())
  const controller = useRef<AbortController | null>(null)
  const listRef = useRef<HTMLDivElement>(null)

  useEffect(() => { listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: 'smooth' }) }, [items, status])

  const stop = useCallback(() => { controller.current?.abort(); void runs().cancelAll() }, [])
  useEffect(() => {
    window.addEventListener('geocanvas:stop-agent', stop)
    return () => window.removeEventListener('geocanvas:stop-agent', stop)
  }, [stop])

  const onEvent = useCallback((e: AgentEvent) => {
    if (e.type === 'status') setStatus(e.text)
    if (e.type === 'assistant' && e.message.text?.trim()) setItems((xs) => [...xs, { kind: 'assistant', text: e.message.text!, ms: e.elapsed_ms }])
    if (e.type === 'tool_start') {
      const label = e.call.tool === 'apply_edits' ? e.call.args.intent : e.call.tool === 'preview' ? `Previewing ${e.call.args.port}` : TOOL_VERB[e.call.tool] ?? e.call.tool
      setItems((xs) => [...xs, { kind: 'tool', id: e.call.id, label, state: 'running', tool: e.call.tool }])
      setStatus(`${TOOL_VERB[e.call.tool] ?? 'Working'}…`)
    }
    if (e.type === 'tool_end') {
      setItems((xs) => {
        const i = xs.findIndex((x) => x.kind === 'tool' && x.id === e.call.id)
        const next: Item = { kind: 'tool', id: e.call.id, label: e.summary, state: e.ok ? 'ok' : 'fail', tool: isInvalid(e.call) ? 'invalid' : e.call.tool }
        return i >= 0 ? xs.map((x, k) => (k === i ? next : x)) : [...xs, next]
      })
    }
    if (e.type === 'gate') setItems((xs) => [...xs, { kind: 'gate', reasons: e.reasons }])
  }, [])

  const approveWrites = useCallback((nodes: string[]) => new Promise<boolean>((resolve) => {
    setItems((xs) => [...xs, { kind: 'approval', nodes, resolve }])
  }), [])

  const answer = (it: Extract<Item, { kind: 'approval' }>, ok: boolean) => {
    it.resolve(ok)
    setItems((xs) => xs.map((x) => (x === it ? { ...it, answered: true } : x)))
  }

  const send = async (text: string) => {
    const t = text.trim()
    if (!t) return
    setDraft('')
    if (agentHolds) {
      session.current.steering.push(t)
      setItems((xs) => [...xs, { kind: 'user', text: t, steering: true }])
      return
    }
    setItems((xs) => [...xs, { kind: 'user', text: t }])
    controller.current = new AbortController()
    setStatus('Thinking…')
    const outcome = await runTurn(session.current, t, { gcs: gc(), runs: runs(), approveWrites, onEvent }, controller.current.signal)
    setStatus(null)
    setItems((xs) => [...xs.map((x) => (x.kind === 'tool' && x.state === 'running' ? { ...x, state: 'fail' as const } : x)), { kind: 'done', outcome }])
  }

  return (
    <aside className="side chat" data-testid="chat">
      <div className="panel-head">
        <span className="agent-dot" />Agent
        <span className="chip" title="Foundation Model API endpoint">{me?.model ?? 'model'}</span>
        <div style={{ flex: 1 }} />
        {canUndoTurn && <button className="btn btn-sm" onClick={() => gc().undo()} title="Revert everything the agent changed in its last turn" data-testid="undo-agent-turn">Undo agent turn</button>}
      </div>
      <div className="chat-list" ref={listRef}>
        {!items.length && (
          <div className="chat-empty">
            <div className="chat-hello">Describe the spatial question. I build the workflow on the canvas, run it on your SQL warehouse as you, and check the results.</div>
            {SUGGESTIONS.map((s) => <button key={s} className="chat-suggestion" onClick={() => void send(s)}>{s}</button>)}
          </div>
        )}
        {items.map((it, i) => {
          if (it.kind === 'user') return <div key={i} className={`msg user ${it.steering ? 'steer' : ''}`}>{it.text}{it.steering && <div className="msg-note">read after the current step</div>}</div>
          if (it.kind === 'assistant') return <div key={i} className="msg assistant"><Markdown text={it.text} /></div>
          if (it.kind === 'tool') return <div key={i} className={`tool ${it.state}`} data-testid="tool-chip"><span className="tool-icon">{it.state === 'running' ? <span className="spin" /> : it.state === 'ok' ? '✓' : '✕'}</span>{it.label}</div>
          if (it.kind === 'gate') return <div key={i} className="gate">Checking before finishing: {it.reasons.join('; ')}</div>
          if (it.kind === 'approval') return (
            <div key={i} className="approval">
              <b>Write {it.nodes.length} table{it.nodes.length > 1 ? 's' : ''}?</b>
              <div>The agent wants to run {it.nodes.join(', ')} and write to {me?.write_schema ?? 'the output schema'}.</div>
              {!it.answered && (
                <div className="approval-actions">
                  <button className="btn btn-primary btn-sm" onClick={() => answer(it, true)}>Approve</button>
                  <button className="btn btn-sm" onClick={() => answer(it, false)}>Decline</button>
                </div>
              )}
            </div>
          )
          const o = it.outcome
          return (
            <div key={i} className={`done ${o.status}`} data-testid="turn-done" data-status={o.status}>
              {o.status === 'done' ? (o.verified ? 'Checked: every result was previewed after the last change.' : 'Finished, but some results were not checked.') : o.status === 'stopped' ? 'Stopped. The canvas is yours.' : `The turn failed: ${o.message}`}
            </div>
          )
        })}
        {status && <div className="chat-status"><span className="spin" />{status}</div>}
      </div>
      <div className="chat-input">
        <textarea
          className="textarea" rows={2} value={draft} placeholder={agentHolds ? 'Steer the agent; it reads this after the current step' : 'Ask for a spatial workflow…'}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void send(draft) } }}
          data-testid="chat-input"
        />
        <div className="chat-actions">
          {agentHolds ? <button className="btn btn-sm" onClick={stop} data-testid="stop-agent">Stop</button> : <span className="field-help">Enter to send</span>}
          <button className="btn btn-agent btn-sm" onClick={() => void send(draft)} disabled={!draft.trim()} data-testid="chat-send">{agentHolds ? 'Steer' : 'Send'}</button>
        </div>
      </div>
    </aside>
  )
}
