// Compile diagnostics and run errors in one list. Clicking an entry selects its node.
import { useMemo } from 'react'
import { parsePortKey } from '../types'
import { nodeFingerprints, portFingerprint } from '../workflow/fingerprint'
import { gc, useGc } from '../workflow/store'

interface LogEntry {
  key: string
  source: 'compile' | 'run'
  severity: 'error' | 'warning' | 'info'
  node?: string | null
  where?: string | null
  message: string
  fix?: string | null
  /** A run error from before the latest edit to its port. */
  stale?: boolean
}

function useLogEntries(): LogEntry[] {
  const compile = useGc((s) => s.compile)
  const compileError = useGc((s) => s.compileError)
  const results = useGc((s) => s.results)
  const lastFp = useGc((s) => s.lastFp)
  const doc = useGc((s) => s.doc)
  return useMemo(() => {
    const out: LogEntry[] = []
    if (compileError) out.push({ key: 'compile', source: 'compile', severity: 'error', message: `The compiler could not be reached: ${compileError}` })
    ;(compile?.diagnostics ?? []).forEach((d, i) => out.push({
      key: `d${i}`, source: 'compile', severity: d.severity, node: d.node, where: d.param ?? d.port, message: d.message, fix: d.fix,
    }))
    const fps = nodeFingerprints(doc)
    for (const [port, fp] of Object.entries(lastFp)) {
      const error = results[fp]?.error
      if (!error) continue
      out.push({
        key: `r${port}`, source: 'run', severity: 'error', node: error.node ?? parsePortKey(port).node, where: port,
        message: error.message, fix: error.hint, stale: portFingerprint(fps, port) !== fp,
      })
    }
    const rank = { error: 0, warning: 1, info: 2 }
    return out.sort((a, b) => Number(!!a.stale) - Number(!!b.stale) || rank[a.severity] - rank[b.severity])
  }, [compile, compileError, results, lastFp, doc])
}

/** Errors and warnings that are current, for the tab badge. */
export function useLogCount(): number {
  return useLogEntries().filter((e) => e.severity !== 'info' && !e.stale).length
}

export function RunLog() {
  const entries = useLogEntries()
  const nodes = useGc((s) => s.doc.nodes) ?? {}
  const catalog = useGc((s) => s.catalog)
  const selected = useGc((s) => s.selectedNode)
  if (!entries.length) {
    return <div className="empty" data-testid="log">No problems. Compile diagnostics and run errors show up here.</div>
  }
  return (
    <ul className="gi-log" data-testid="log">
      {entries.map((e) => {
        const n = e.node ? nodes[e.node] : undefined
        const name = n ? n.label || catalog.get(n.kind)?.label || n.kind : null
        return (
          <li key={e.key} className={`gi-log-item ${e.severity} ${e.stale ? 'stale' : ''} ${e.node && e.node === selected ? 'on' : ''}`}>
            <button disabled={!n} onClick={() => e.node && gc().select(e.node)}>
              <span className={`gi-sev ${e.severity}`}>{e.severity}</span>
              <span className="gi-log-main">
                <span className="gi-log-where">
                  {name && <b>{name}</b>}
                  {e.where && <code>{e.where}</code>}
                  <span className="gi-log-src">{e.source === 'run' ? 'run' : 'compile'}{e.stale ? ' · before your last change' : ''}</span>
                </span>
                <span className="gi-log-msg">{e.message}</span>
                {e.fix && <span className="gi-log-fix"><b>Fix</b> {e.fix}</span>}
              </span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}
