// The data inspector: whatever port `state.inspected` names, as a map, a table, its SQL and the run log.
import { useEffect, useMemo, useState } from 'react'
import { runs } from '../runs/runs'
import { parsePortKey } from '../types'
import { nodeFingerprints, portFingerprint } from '../workflow/fingerprint'
import { portLabel } from '../workflow/ports'
import { gc, useGc } from '../workflow/store'
import { MapView } from './MapView'
import { RunLog, useLogCount } from './RunLog'
import { SqlView } from './SqlView'
import { TableView } from './TableView'
import './inspect.css'

const TABS = ['Map', 'Table', 'SQL', 'Log'] as const
type Tab = (typeof TABS)[number]

/** A row picked on the map or in the table. `from` says which side picked it, so the other side follows. */
export interface Pick { row: number; from: 'map' | 'table' }

const PREVIEW_LIMIT = 1000

/** Keeps a preview of `port` current: runs one whenever the port's SQL changes and no fresh result exists. */
function usePreview(port: string | null): { loading: boolean; failure: string | null } {
  const doc = useGc((s) => s.doc)
  const fp = useMemo(() => (port ? portFingerprint(nodeFingerprints(doc), port) : undefined), [doc, port])
  const [loading, setLoading] = useState(false)
  const [failure, setFailure] = useState<string | null>(null)
  useEffect(() => {
    setFailure(null)
    if (!port || !fp) return
    const { result, fresh } = gc().resultFor(port)
    if (fresh && (result?.preview || result?.error)) return
    const abort = new AbortController()
    // debounced so typing in a parameter does not fire a query per keystroke
    const timer = setTimeout(() => {
      setLoading(true)
      runs().preview(port, PREVIEW_LIMIT, abort.signal)
        .catch((e: unknown) => { if (!abort.signal.aborted) setFailure(e instanceof Error ? e.message : String(e)) })
        .finally(() => { if (!abort.signal.aborted) setLoading(false) })
    }, 300)
    return () => { clearTimeout(timer); abort.abort(); setLoading(false) }
  }, [port, fp])
  return { loading, failure }
}

function featureText(count: number | undefined, rows: number | undefined, more: boolean | undefined): string | null {
  if (count !== undefined) return `${count.toLocaleString()} feature${count === 1 ? '' : 's'}`
  if (rows === undefined) return null
  return more ? `${PREVIEW_LIMIT.toLocaleString()}+ features` : `${rows.toLocaleString()} features`
}

export function Inspector() {
  const inspected = useGc((s) => s.inspected)
  const colorBy = useGc((s) => (s.inspected ? s.colorBy[s.inspected] ?? null : null))
  const doc = useGc((s) => s.doc)
  const catalog = useGc((s) => s.catalog)
  useGc((s) => s.results) // re-render as results land; resultFor reads them from the store
  const [tab, setTab] = useState<Tab>('Map')
  const [pick, setPick] = useState<Pick | null>(null)
  const { loading, failure } = usePreview(inspected)
  const logCount = useLogCount()

  const { result, fresh } = inspected ? gc().resultFor(inspected) : { result: undefined, fresh: false }
  const preview = result?.preview
  useEffect(() => setPick(null), [preview])

  const where = inspected ? parsePortKey(inspected) : null
  const node = where ? doc.nodes?.[where.node] : undefined
  const spec = node ? catalog.get(node.kind) : undefined
  const colorVar = spec ? `--cat-${spec.category}` : '--ink-3'
  const stale = !!preview && (!fresh || loading)
  const error = result?.error && fresh ? result.error : failure ? { message: failure, hint: null } : null
  const features = featureText(result?.count, preview?.rows.length, preview?.more)

  return (
    <section className="inspector gi" data-testid="inspector">
      <div className="gi-head">
        {where && node ? (
          <div className="gi-title">
            <span className="gi-swatch" style={{ background: `var(${colorVar})` }} />
            <span className="gi-port">{where.node}.{where.port}</span>
            <span className="gi-node">{node.label || spec?.label || node.kind}{spec && where.port !== 'out' ? ` · ${portLabel(spec, where.port)}` : ''}</span>
            {features && <span className={`gi-count ${fresh ? '' : 'stale'}`} data-testid="inspector-count">{features}</span>}
            {loading && <span className="gi-loading" data-testid="inspector-loading"><span className="gi-spinner" />Querying</span>}
            {!loading && preview && fresh && <span className="gi-elapsed">{(preview.elapsed_ms / 1000).toFixed(1)} s</span>}
          </div>
        ) : (
          <div className="gi-title gi-muted">Inspector</div>
        )}
        <div className="gi-tabs" role="tablist">
          {TABS.map((t) => (
            <button key={t} role="tab" aria-selected={tab === t} className={`gi-tab ${tab === t ? 'on' : ''}`} onClick={() => setTab(t)} data-testid={`tab-${t.toLowerCase()}`}>
              {t}{t === 'Log' && logCount > 0 && <span className="gi-tab-badge">{logCount}</span>}
            </button>
          ))}
        </div>
      </div>
      <div className="gi-body">
        {(tab === 'Map' || tab === 'Table') && (
          <>
            {!inspected && <div className="empty">Select a node, or click an output port, to inspect its data.</div>}
            {inspected && !preview && !error && (
              <div className="empty">{loading ? 'Previewing the first 1,000 features…' : 'Waiting for this port to compile.'}</div>
            )}
            {inspected && error && (
              <div className="gi-error" role="alert">
                <b>This port did not run.</b>
                <div>{error.message}</div>
                {error.hint && <div className="gi-hint">{error.hint}</div>}
              </div>
            )}
          </>
        )}
        {inspected && preview && (
          <>
            <div className={`gi-pane ${tab === 'Map' ? '' : 'hidden'} ${stale ? 'stale' : ''}`}>
              <MapView preview={preview} colorVar={colorVar} pick={pick} onPick={setPick} colorBy={colorBy} onColorBy={(a) => inspected && gc().setColorBy(inspected, a)} />
            </div>
            <div className={`gi-pane ${tab === 'Table' ? '' : 'hidden'} ${stale ? 'stale' : ''}`}>
              <TableView preview={preview} total={result?.count} pick={pick} onPick={setPick} />
            </div>
          </>
        )}
        {tab === 'SQL' && (inspected ? <SqlView port={inspected} /> : <div className="empty">Select a node to see the SQL it compiles to.</div>)}
        {tab === 'Log' && <RunLog />}
      </div>
    </section>
  )
}
