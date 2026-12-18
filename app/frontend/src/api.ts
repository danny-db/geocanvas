// Typed calls to the GeoCanvas API. In the browser the base is the page's origin; the
// Node agent eval (scripts/agent_eval.ts) configures a base URL and a bearer header.
import type {
  CatalogManifest, CompileResult, LoadedWorkflow, Me, SavedRevision, TableDetail, TableHit, Target, Ticket, Workflow,
} from './types'

export class ApiError extends Error {
  constructor(public status: number, public detail: unknown) {
    super(typeof detail === 'string' ? detail : (detail as { message?: string })?.message ?? `HTTP ${status}`)
  }
}

let base = ''
let extraHeaders: Record<string, string> = {}
export function configureApi(opts: { base?: string; headers?: Record<string, string> }): void {
  base = opts.base ?? base
  extraHeaders = opts.headers ?? extraHeaders
}

async function request<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const res = await fetch(base + path, {
    method,
    headers: { ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}), ...extraHeaders },
    body: body !== undefined ? JSON.stringify(body) : undefined,
    signal,
  })
  const text = await res.text()
  const data = text ? safeJson(text) : null
  if (!res.ok) throw new ApiError(res.status, (data as { detail?: unknown })?.detail ?? text)
  return data as T
}

function safeJson(text: string): unknown {
  try { return JSON.parse(text) } catch { return text }
}

export const api = {
  me: () => request<Me>('GET', '/api/me'),
  catalog: () => request<CatalogManifest>('GET', '/api/catalog'),
  compile: (workflow: Workflow, sql: string = 'none', signal?: AbortSignal) =>
    request<CompileResult>('POST', '/api/compile', { workflow, sql }, signal),
  runs: (workflow: Workflow, targets: Target[], signal?: AbortSignal) =>
    request<{ tickets: Ticket[] }>('POST', '/api/runs', { workflow, targets }, signal),
  poll: (items: { statement_id: string; resume: string }[], signal?: AbortSignal) =>
    request<{ tickets: Ticket[] }>('POST', '/api/runs/poll', { items }, signal),
  cancel: (statement_ids: string[]) => request<unknown>('POST', '/api/runs/cancel', { statement_ids }),
  searchTables: (q: string) => request<TableHit[]>('GET', `/api/tables/search?q=${encodeURIComponent(q)}`),
  tableDetail: (table: string) => request<TableDetail>('GET', `/api/tables/detail?table=${encodeURIComponent(table)}`),
  listWorkflows: () => request<SavedRevision[]>('GET', '/api/workflows'),
  loadWorkflow: (id: string) => request<LoadedWorkflow>('GET', `/api/workflows/${id}`),
  saveWorkflow: (id: string, base_rev: number, workflow: Workflow) =>
    request<SavedRevision>('POST', `/api/workflows/${id}/revisions`, { base_rev, workflow }),
  agentTurn: <Req, Res>(body: Req, signal?: AbortSignal) => request<Res>('POST', '/api/agent/turn', body, signal),
}
