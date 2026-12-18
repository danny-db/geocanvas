// The SQL the inspected port compiles to, or the whole workflow as an export script.
import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { gc, semanticKey, useGc } from '../workflow/store'

/** The last SQL stays on screen, greyed, while a newer compile is in flight. */
interface Compiled { sql: string | null; loading: boolean; error: string | null }

export function SqlView({ port }: { port: string }) {
  const doc = useGc((s) => s.doc)
  const key = useMemo(() => semanticKey(doc), [doc])
  const [script, setScript] = useState(false)
  const [compiled, setCompiled] = useState<Compiled>({ sql: null, loading: true, error: null })

  useEffect(() => {
    const abort = new AbortController()
    setCompiled((c) => ({ ...c, loading: true }))
    const timer = setTimeout(() => {
      api.compile(gc().get().doc, script ? 'script' : port, abort.signal)
        .then((r) => setCompiled({ sql: r.sql ?? '', loading: false, error: null }))
        .catch((e: unknown) => { if (!abort.signal.aborted) setCompiled({ sql: null, loading: false, error: e instanceof Error ? e.message : String(e) }) })
    }, 150)
    return () => { clearTimeout(timer); abort.abort() }
  }, [key, port, script])

  const { sql, loading, error } = compiled
  const copy = () => Promise.resolve().then(() => navigator.clipboard.writeText(sql ?? '')).then(
    () => gc().notify(script ? 'Export script copied' : 'SQL copied'),
    () => gc().notify('The browser blocked clipboard access. Select the SQL and copy it instead.', 'warn'),
  )

  return (
    <div className="gi-sql" data-testid="sql">
      <div className="gi-sql-bar">
        <div className="gi-seg" role="radiogroup" aria-label="SQL scope">
          <button role="radio" aria-checked={!script} className={!script ? 'on' : ''} onClick={() => setScript(false)}>This port</button>
          <button role="radio" aria-checked={script} className={script ? 'on' : ''} onClick={() => setScript(true)} data-testid="sql-script">Export script</button>
        </div>
        <span className="gi-muted">{script ? 'Every writer as one runnable statement each' : `Databricks SQL for ${port}`}</span>
        <button className="btn btn-sm gi-copy" onClick={copy} disabled={!sql}>Copy</button>
      </div>
      {error && <div className="gi-error" role="alert"><b>Could not compile.</b><div>{error}</div></div>}
      {!loading && sql === '' && <div className="empty">This port does not compile yet. The Log tab says why.</div>}
      {sql && (
        <pre className={`gi-code ${loading ? 'stale' : ''}`}>
          {sql.split('\n').map((line, i) => (
            <div key={i} className={line.trimStart().startsWith('--') ? 'c' : undefined}>{line || ' '}</div>
          ))}
        </pre>
      )}
      {loading && sql === null && <div className="empty">Compiling…</div>}
    </div>
  )
}
