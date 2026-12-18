import { ReactFlowProvider } from '@xyflow/react'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { api } from './api'
import { App } from './App'
import { ErrorBoundary } from './ErrorBoundary'
import { createRuns, setRuns } from './runs/runs'
import { createGcStore, setCurrentStore } from './workflow/store'
import './styles.css'

async function boot() {
  const root = createRoot(document.getElementById('root')!)
  try {
    const [manifest, me] = await Promise.all([api.catalog(), api.me().catch(() => null)])
    const store = createGcStore(manifest, me)
    setCurrentStore(store)
    const runs = createRuns(store)
    setRuns(runs)
    // Test hook for scripts/e2e.mjs and debugging: read-only views plus the same actions the UI uses.
    ;(window as unknown as { __geocanvas: unknown }).__geocanvas = { store, runs, state: () => store.get() }
    root.render(
      <StrictMode>
        <ErrorBoundary label="GeoCanvas hit a rendering error.">
          <ReactFlowProvider>
            <App />
          </ReactFlowProvider>
        </ErrorBoundary>
      </StrictMode>,
    )
  } catch (e) {
    root.render(
      <div className="error-card">
        <b>GeoCanvas could not start.</b>
        <pre style={{ whiteSpace: 'pre-wrap' }}>{e instanceof Error ? e.message : String(e)}</pre>
      </div>,
    )
  }
}

void boot()
