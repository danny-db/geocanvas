// The single owner of the live workflow. Human and agent edits both go through dispatch(),
// and a generation-numbered lease decides who may write: while the agent holds
// it, human document edits are refused and the canvas is read-only; Stop takes it back.
// History is whole-document snapshots, and an agent turn is one history entry.
import { createStore, type StoreApi } from 'zustand/vanilla'
import { useStore } from 'zustand'
import { api } from '../api'
import type {
  CatalogManifest, Command, CompileResult, ExecError, Me, PortColumn, PreviewResult, TransformerSpec, Workflow,
} from '../types'
import { nodeFingerprints, portFingerprint } from './fingerprint'
import { applyCommands, normalize, type ApplyResult, type CatalogIndex } from './reducer'

export type Actor = { kind: 'human' } | { kind: 'agent'; generation: number }
export const HUMAN: Actor = { kind: 'human' }
export type Lease = { holder: 'human' } | { holder: 'agent'; generation: number; since: number }

export interface PortResult {
  count?: number
  preview?: PreviewResult
  columns?: PortColumn[]
  error?: ExecError
  at: number
}

interface HistoryEntry { doc: Workflow; label: string; agent: boolean }

export interface GcState {
  manifest: CatalogManifest
  catalog: CatalogIndex
  me: Me | null
  doc: Workflow
  savedRev: number
  savedJson: string
  past: HistoryEntry[]
  future: HistoryEntry[]
  lease: Lease
  turnStart: Workflow | null
  compile: CompileResult | null
  compiledKey: string
  compiling: boolean
  compileError: string | null
  results: Record<string, PortResult>
  lastFp: Record<string, string>
  selectedNode: string | null
  inspected: string | null
  pinned: boolean
  activity: { node?: string; port?: string; label: string } | null
  /** Map shading per port: a numeric attribute for a sequential choropleth, or none. UI state only. */
  colorBy: Record<string, string | null>
  notice: { text: string; tone: 'info' | 'warn' | 'error'; at: number } | null
}

const DRAFT_KEY = 'geocanvas.draft.v1'

export function newWorkflow(name = 'Untitled workflow'): Workflow {
  return { schema_version: 1, id: crypto.randomUUID(), name, nodes: {}, edges: [] }
}

/** Everything that changes SQL: kinds, params and edges. Positions and labels excluded. */
export function semanticKey(doc: Workflow): string {
  const fps = nodeFingerprints(doc)
  return Object.keys(fps).sort().map((k) => `${k}=${fps[k]}`).join('|')
}

function hasStorage(): boolean {
  try { return typeof localStorage !== 'undefined' } catch { return false }
}

export function createGcStore(manifest: CatalogManifest, me: Me | null, initial?: Workflow) {
  const catalog: CatalogIndex = new Map(manifest.transformers.map((t) => [t.kind, t]))
  let draft: Workflow | undefined
  if (!initial && hasStorage()) {
    try { draft = JSON.parse(localStorage.getItem(DRAFT_KEY) ?? 'null') ?? undefined } catch { draft = undefined }
  }
  const doc = normalize(initial ?? draft ?? newWorkflow())
  const store = createStore<GcState>(() => ({
    manifest, catalog, me, doc, savedRev: 0, savedJson: '', past: [], future: [], lease: { holder: 'human' }, turnStart: null,
    compile: null, compiledKey: '', compiling: false, compileError: null, results: {}, lastFp: {},
    selectedNode: null, inspected: null, pinned: false, activity: null, notice: null, colorBy: {},
  }))
  return withActions(store)
}

function withActions(store: StoreApi<GcState>) {
  const get = store.getState
  const set = store.setState
  let compileTimer: ReturnType<typeof setTimeout> | undefined
  let compileSeq = 0
  let generation = 0
  let inflightCompile: Promise<CompileResult | null> | null = null

  const runCompile = async (): Promise<CompileResult | null> => {
    const seq = ++compileSeq
    const doc = get().doc
    const key = semanticKey(doc)
    set({ compiling: true })
    try {
      const result = await api.compile(doc)
      if (seq === compileSeq) set({ compile: result, compiledKey: key, compiling: false, compileError: null })
      return result
    } catch (e) {
      if (seq === compileSeq) set({ compiling: false, compileError: e instanceof Error ? e.message : String(e) })
      return null
    }
  }

  const scheduleCompile = (delay = 250) => {
    clearTimeout(compileTimer)
    compileTimer = setTimeout(() => { inflightCompile = runCompile() }, delay)
  }

  const persistDraft = () => {
    if (!hasStorage()) return
    try { localStorage.setItem(DRAFT_KEY, JSON.stringify(get().doc)) } catch { /* quota or private mode */ }
  }

  const commit = (next: Workflow, label: string, actor: Actor) => {
    const prev = get().doc
    const semantic = semanticKey(prev) !== semanticKey(next)
    if (actor.kind === 'human') {
      set({ doc: next, past: [...get().past, { doc: prev, label, agent: false }].slice(-100), future: [] })
    } else {
      set({ doc: next })
    }
    persistDraft()
    if (semantic) scheduleCompile()
  }

  const actions = {
    store,
    get,
    set,
    catalogSpec(kind: string): TransformerSpec | undefined {
      return get().catalog.get(kind)
    },

    dispatch(commands: Command[], actor: Actor, label = 'Edit'): ApplyResult {
      const s = get()
      const refused = (message: string): ApplyResult => ({ ok: false, doc: s.doc, created: [], dropped: [], errors: [{ index: 0, code: 'stale_lease', message }] })
      if (actor.kind === 'human' && s.lease.holder === 'agent') {
        set({ notice: { text: 'The agent is editing. Press Stop to take over the canvas.', tone: 'warn', at: Date.now() } })
        return refused('the agent holds the canvas')
      }
      if (actor.kind === 'agent' && (s.lease.holder !== 'agent' || s.lease.generation !== actor.generation)) {
        return refused('the human took the canvas back; this edit was not applied')
      }
      const result = applyCommands(s.doc, commands, s.catalog)
      if (result.ok && result.doc !== s.doc) commit(result.doc, label, actor)
      return result
    },

    undo() {
      const s = get()
      if (s.lease.holder === 'agent' || !s.past.length) return
      const entry = s.past[s.past.length - 1]
      set({ doc: entry.doc, past: s.past.slice(0, -1), future: [{ doc: s.doc, label: entry.label, agent: entry.agent }, ...s.future] })
      persistDraft()
      scheduleCompile(50)
    },

    redo() {
      const s = get()
      if (s.lease.holder === 'agent' || !s.future.length) return
      const [entry, ...rest] = s.future
      set({ doc: entry.doc, future: rest, past: [...s.past, { doc: s.doc, label: entry.label, agent: entry.agent }] })
      persistDraft()
      scheduleCompile(50)
    },

    beginAgentTurn(): number {
      generation += 1
      set({ lease: { holder: 'agent', generation, since: Date.now() }, turnStart: get().doc })
      return generation
    },

    /** Ends the turn (also used by Stop). The whole turn becomes one undo entry. */
    endAgentTurn(gen: number, summary = 'Agent turn') {
      const s = get()
      if (s.lease.holder !== 'agent' || s.lease.generation !== gen) return
      const start = s.turnStart
      const changed = start && JSON.stringify(start) !== JSON.stringify(s.doc)
      set({
        lease: { holder: 'human' },
        turnStart: null,
        activity: null,
        past: changed ? [...s.past, { doc: start!, label: summary, agent: true }].slice(-100) : s.past,
        future: changed ? [] : s.future,
      })
    },

    takeBack() {
      const s = get()
      if (s.lease.holder === 'agent') actions.endAgentTurn(s.lease.generation, 'Agent turn (stopped)')
    },

    async ensureCompiled(): Promise<CompileResult | null> {
      const s = get()
      if (s.compile && s.compiledKey === semanticKey(s.doc)) return s.compile
      clearTimeout(compileTimer)
      inflightCompile = runCompile()
      return inflightCompile
    },

    recompile() { scheduleCompile(0) },

    fingerprints(): Record<string, string> {
      return nodeFingerprints(get().doc)
    },

    resultFor(portKey: string): { result?: PortResult; fresh: boolean } {
      const s = get()
      const fp = portFingerprint(nodeFingerprints(s.doc), portKey)
      if (fp && s.results[fp]) return { result: s.results[fp], fresh: true }
      const old = s.lastFp[portKey]
      return { result: old ? s.results[old] : undefined, fresh: false }
    },

    putResult(fp: string, portKey: string, patch: Partial<PortResult>) {
      const s = get()
      const prior = s.results[fp] ?? { at: 0 }
      set({ results: { ...s.results, [fp]: { ...prior, ...patch, at: Date.now() } }, lastFp: { ...s.lastFp, [portKey]: fp } })
    },

    select(nodeId: string | null) { set({ selectedNode: nodeId }) },
    inspect(portKey: string | null, pin = false) { set({ inspected: portKey, pinned: pin }) },
    setActivity(a: GcState['activity']) { set({ activity: a }) },
    setColorBy(port: string, attribute: string | null) { set({ colorBy: { ...get().colorBy, [port]: attribute } }) },
    notify(text: string, tone: 'info' | 'warn' | 'error' = 'info') { set({ notice: { text, tone, at: Date.now() } }) },
    rename(name: string) {
      const s = get()
      if (s.lease.holder === 'agent') return
      set({ doc: { ...s.doc, name } })
      persistDraft()
    },

    markSaved(rev: number) { set({ savedRev: rev, savedJson: JSON.stringify(get().doc) }) },
    dirty(): boolean { return get().savedJson !== JSON.stringify(get().doc) },

    replaceDocument(doc: Workflow, rev: number, label = 'Open workflow') {
      const s = get()
      set({ doc: normalize(doc), savedRev: rev, savedJson: JSON.stringify(normalize(doc)), past: [...s.past, { doc: s.doc, label, agent: false }], future: [], results: s.results })
      persistDraft()
      scheduleCompile(0)
    },
  }
  scheduleCompile(0)
  return actions
}

export type GcStore = ReturnType<typeof createGcStore>

let current: GcStore | null = null
export function setCurrentStore(s: GcStore) { current = s }
export function gc(): GcStore {
  if (!current) throw new Error('store not created')
  return current
}

export function useGc<T>(selector: (s: GcState) => T): T {
  return useStore(gc().store, selector)
}
