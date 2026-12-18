// The agent loop. It runs in the browser (design fork 1) with no DOM imports, so
// scripts/agent_eval.ts drives the same code in Node. Each step is one short request: the
// server makes one model call and returns the assistant message; tools run here, against
// the same store and runs client the canvas uses, so the canvas changes as the agent works.
import { api } from '../api'
import type { Command, Workflow } from '../types'
import { nodeFingerprints, portFingerprint } from '../workflow/fingerprint'
import { isPrimaryPort, outputPorts } from '../workflow/ports'
import type { GcStore } from '../workflow/store'
import { isError, type RunsClient } from '../runs/runs'

// ---- Wire contract with POST /api/agent/turn, generated from agent.py (src/gen/api.ts)
import type { components } from '../gen/api'
type S = components['schemas']
type Tag<T, K extends keyof T> = T & Required<Pick<T, K>>
export type ToolCall =
  | Tag<S['ApplyEditsCall'], 'tool'>
  | Tag<S['PreviewCall'], 'tool'>
  | Tag<S['RunCall'], 'tool'>
  | Tag<S['SearchTablesCall'], 'tool'>
  | Tag<S['DescribeTableCall'], 'tool'>
export type InvalidToolCall = Tag<S['InvalidToolCall'], 'tool'>
export type AssistantMessage = Tag<S['AssistantMessage'], 'role'> & { calls?: (ToolCall | InvalidToolCall)[] }
export type AgentMessage =
  | Tag<S['UserMessage'], 'role'>
  | AssistantMessage
  | Tag<S['ToolMessage'], 'role'>
  | Tag<S['GateMessage'], 'role'>
  | Tag<S['HumanEditsMessage'], 'role'>
type TurnResponse = S['AgentTurnResponse'] & { message: AssistantMessage }

export const isInvalid = (c: ToolCall | InvalidToolCall): c is InvalidToolCall => c.tool === 'invalid'

export type AgentEvent =
  | { type: 'assistant'; message: AssistantMessage; elapsed_ms: number }
  | { type: 'tool_start'; call: ToolCall }
  | { type: 'tool_end'; call: ToolCall | InvalidToolCall; ok: boolean; summary: string }
  | { type: 'gate'; reasons: string[] }
  | { type: 'status'; text: string }

export interface AgentSession {
  messages: AgentMessage[]
  steering: string[]
  /** The document when the last turn ended, to tell the agent what the human changed since. */
  lastDoc: Workflow | null
  /** Prefixed to the next user message, such as a note that the human pressed Stop. */
  note: string | null
}
export const newSession = (): AgentSession => ({ messages: [], steering: [], lastDoc: null, note: null })

/** Every tool call must have a result before the next model call, even after Stop. */
function closeOpenCalls(session: AgentSession, reason: string) {
  const lastAssistant = [...session.messages].reverse().find((m): m is AssistantMessage => m.role === 'assistant')
  if (!lastAssistant) return
  const answered = new Set(session.messages.filter((m) => m.role === 'tool').map((m) => (m as { call_id: string }).call_id))
  for (const call of lastAssistant.calls ?? []) {
    if (!answered.has(call.id)) session.messages.push({ role: 'tool', call_id: call.id, name: isInvalid(call) ? call.name : call.tool, ok: false, result: { message: reason } })
  }
}

export interface AgentDeps {
  gcs: GcStore
  runs: RunsClient
  /** Ask the human before any table is written. Resolves true when approved. */
  approveWrites: (nodes: string[], reason: string) => Promise<boolean>
  onEvent?: (e: AgentEvent) => void
  maxSteps?: number
}

export type TurnOutcome =
  | { status: 'done'; text: string; verified: boolean; steps: number }
  | { status: 'stopped'; steps: number }
  | { status: 'failed'; message: string; steps: number }

const truncate = (v: unknown, n = 80): unknown => (typeof v === 'string' && v.length > n ? `${v.slice(0, n)}…` : v)

/** What the human changed since the agent last saw the canvas, in plain words. */
export function describeHumanEdits(before: Workflow | null, after: Workflow): string[] {
  if (!before) return []
  const out: string[] = []
  const a = before.nodes ?? {}, b = after.nodes ?? {}
  for (const id of Object.keys(b)) if (!a[id]) out.push(`added node ${id} (${b[id].kind})`)
  for (const id of Object.keys(a)) if (!b[id]) out.push(`removed node ${id}`)
  for (const id of Object.keys(b)) {
    if (!a[id]) continue
    const pa = (a[id].params ?? {}) as Record<string, unknown>, pb = (b[id].params ?? {}) as Record<string, unknown>
    for (const k of new Set([...Object.keys(pa), ...Object.keys(pb)])) {
      if (JSON.stringify(pa[k]) !== JSON.stringify(pb[k])) out.push(`changed ${id}.${k} to ${JSON.stringify(pb[k] ?? null)}`)
    }
  }
  const ea = new Set((before.edges ?? []).map((e) => `${e.from} -> ${e.to}`)), eb = new Set((after.edges ?? []).map((e) => `${e.from} -> ${e.to}`))
  for (const e of eb) if (!ea.has(e)) out.push(`connected ${e}`)
  for (const e of ea) if (!eb.has(e)) out.push(`disconnected ${e}`)
  return out
}

/** Ports the agent must have looked at before it may finish: primary outputs that end a
 *  branch, and anything that feeds a writer. The rule lives here, not in the prompt. */
export function terminalPorts(gcs: GcStore): string[] {
  const s = gcs.get()
  const nodes = s.doc.nodes ?? {}
  const edges = s.doc.edges ?? []
  const used = new Set(edges.map((e) => e.from))
  const ports: string[] = []
  for (const [id, n] of Object.entries(nodes)) {
    const spec = s.catalog.get(n.kind)
    if (!spec) continue
    if (spec.role === 'writer') {
      for (const e of edges) if (e.to.split('.')[0] === id) ports.push(e.from)
      continue
    }
    for (const p of outputPorts(spec, (n.params ?? {}) as Record<string, unknown>)) {
      if (isPrimaryPort(spec, p) && !used.has(`${id}.${p}`)) ports.push(`${id}.${p}`)
    }
  }
  return [...new Set(ports)]
}

export function verificationGate(gcs: GcStore): string[] {
  const s = gcs.get()
  const reasons: string[] = []
  const errors = (s.compile?.diagnostics ?? []).filter((d) => d.severity === 'error')
  if (errors.length) reasons.push(`the workflow still has ${errors.length} error(s): ${errors.slice(0, 3).map((d) => `${d.node}: ${d.message}`).join('; ')}`)
  const fps = nodeFingerprints(s.doc)
  for (const port of terminalPorts(gcs)) {
    const fp = portFingerprint(fps, port)
    const r = fp ? s.results[fp] : undefined
    if (!r || (r.preview === undefined && r.count === undefined)) reasons.push(`${port} has not been previewed since its last change`)
    else if (r.error) reasons.push(`${port} failed: ${r.error.message}`)
    else if ((r.count ?? r.preview?.rows.length ?? 0) === 0) reasons.push(`${port} returned no rows; check the conditions upstream`)
  }
  return reasons
}

async function execute(call: ToolCall, gen: number, deps: AgentDeps, signal: AbortSignal): Promise<{ ok: boolean; result: unknown; summary: string }> {
  const { gcs, runs } = deps
  switch (call.tool) {
    case 'apply_edits': {
      const edits = (call.args.edits ?? []) as Command[]
      const first = edits.map((e) => ('id' in e ? e.id : undefined)).find(Boolean) as string | undefined
      gcs.setActivity({ node: first ?? undefined, label: call.args.intent || 'Editing the canvas' })
      const r = gcs.dispatch(edits, { kind: 'agent', generation: gen }, call.args.intent)
      if (!r.ok) return { ok: false, result: { applied: false, errors: r.errors, created: [], diagnostics: [], ports: {} }, summary: `Edit refused: ${r.errors[0]?.message}` }
      const compiled = await gcs.ensureCompiled()
      const touched = new Set<string>([...r.created, ...edits.map((e) => ('id' in e && e.id) || '').filter(Boolean)])
      const diagnostics = (compiled?.diagnostics ?? []).filter((d) => d.severity !== 'info').map((d) => ({ node: d.node, severity: d.severity, code: d.code, message: d.message, fix: d.fix }))
      const ports = Object.fromEntries(Object.entries(compiled?.outputs ?? {}).filter(([k]) => touched.has(k.split('.')[0])).map(([k, cols]) => [k, cols.map((c) => (c.srid ? `${c.name} geometry(${c.srid})` : c.name))]))
      const errs = diagnostics.filter((d) => d.severity === 'error').length
      return { ok: true, result: { applied: true, errors: [], created: r.created, diagnostics, ports, dropped_edges: r.dropped }, summary: `${call.args.intent || 'Edited the canvas'}${errs ? ` (${errs} issue${errs > 1 ? 's' : ''} to fix)` : ''}` }
    }
    case 'preview': {
      const port = call.args.port
      if (call.args.color_by) gcs.setColorBy(port, call.args.color_by)
      gcs.inspect(port)
      gcs.setActivity({ node: port.split('.')[0], port, label: `Checking ${port}` })
      const r = await runs.preview(port, 1000, signal)
      if (isError(r)) return { ok: false, result: { message: r.message, error: r.code, hint: r.hint, node: r.node, port }, summary: `Preview of ${port} failed` }
      const limit = Math.min(call.args.limit ?? 20, 200)
      const { features: _features, ...rest } = r
      return {
        ok: true,
        result: { ...rest, rows: r.rows.slice(0, limit).map((row) => row.map((v) => truncate(v))), rows_shown: Math.min(limit, r.rows.length) },
        summary: `Previewed ${port}: ${r.more ? '1,000+' : r.rows.length.toLocaleString()} features`,
      }
    }
    case 'run': {
      if (call.args.write) {
        const writers = runs.writers()
        if (!writers.length) return { ok: false, result: { message: 'there is no write_table node', counts: {}, writes: [], errors: {} }, summary: 'No writer to run' }
        gcs.setActivity({ label: 'Waiting for your approval to write tables' })
        const approved = await deps.approveWrites(writers, 'The agent wants to write the output tables.')
        if (!approved) return { ok: true, result: { counts: {}, writes: [], errors: {}, approved: false, note: 'the human declined the write' }, summary: 'Write declined' }
        const results = await runs.write(writers, signal)
        return { ok: results.every((x) => !isError(x)), result: { counts: {}, writes: results, errors: {}, approved: true }, summary: `Wrote ${results.filter((x) => !isError(x)).length} of ${writers.length} tables` }
      }
      gcs.setActivity({ label: 'Counting features on every edge' })
      const out = await runs.countAll(signal)
      const errors = Object.fromEntries(Object.entries(out.errors).map(([p, e]) => [p, { message: e.message, hint: e.hint }]))
      return { ok: !Object.keys(out.errors).length, result: { counts: out.counts, writes: [], errors, culprits: out.culprits }, summary: `Counted ${out.ports.length} ports${out.culprits.length ? `, ${out.culprits.join(', ')} failed` : ''}` }
    }
    case 'search_tables': {
      const hits = await api.searchTables(call.args.query)
      return {
        ok: true,
        result: { hits: hits.slice(0, 10).map((h) => ({ table: h.table, geometry: h.geometry, comment: truncate(h.comment, 140), columns: h.columns.slice(0, 16) })) },
        summary: `Searched tables for “${call.args.query}”: ${hits.length} found`,
      }
    }
    case 'describe_table': {
      const d = await api.tableDetail(call.args.table)
      return {
        ok: true,
        result: { table: d.table, geometry: d.geometry, columns: d.columns, sample: d.sample.map((r) => Object.fromEntries(Object.entries(r).map(([k, v]) => [k, truncate(v)]))) },
        summary: `Read the schema of ${d.table.split('.').pop()}`,
      }
    }
  }
}

export async function runTurn(session: AgentSession, text: string, deps: AgentDeps, signal: AbortSignal): Promise<TurnOutcome> {
  const { gcs } = deps
  const emit = (e: AgentEvent) => deps.onEvent?.(e)
  const maxSteps = deps.maxSteps ?? 24
  const edits = describeHumanEdits(session.lastDoc, gcs.get().doc)
  if (edits.length) session.messages.push({ role: 'human_edits', summary: edits })
  session.messages.push({ role: 'user', text: session.note ? `${session.note}\n\n${text}` : text })
  session.note = null
  const gen = gcs.beginAgentTurn()
  let steps = 0
  let nudges = 0
  let summary = text.length > 60 ? `${text.slice(0, 57)}…` : text
  try {
    while (steps < maxSteps) {
      if (signal.aborted) throw new DOMException('aborted', 'AbortError')
      for (const steer of session.steering.splice(0)) session.messages.push({ role: 'user', text: steer })
      steps++
      emit({ type: 'status', text: steps === 1 ? 'Thinking…' : 'Working…' })
      const res = await api.agentTurn<{ workflow: Workflow; messages: AgentMessage[] }, TurnResponse>({ workflow: gcs.get().doc, messages: session.messages }, signal)
      session.messages.push(res.message)
      emit({ type: 'assistant', message: res.message, elapsed_ms: res.elapsed_ms })
      const calls = res.message.calls ?? []
      if (!calls.length) {
        if (session.steering.length) continue
        const reasons = verificationGate(gcs)
        if (!reasons.length || nudges >= 2) {
          summary = res.message.text?.split('\n')[0]?.slice(0, 80) || summary
          return { status: 'done', text: res.message.text ?? '', verified: !reasons.length, steps }
        }
        nudges++
        session.messages.push({ role: 'gate', reasons })
        emit({ type: 'gate', reasons })
        continue
      }
      for (const call of calls) {
        if (isInvalid(call)) {
          session.messages.push({ role: 'tool', call_id: call.id, name: call.name, ok: false, result: { message: call.error, error: call.error } })
          emit({ type: 'tool_end', call, ok: false, summary: `Tool call could not be parsed: ${call.error}` })
          continue
        }
        emit({ type: 'tool_start', call })
        let outcome: { ok: boolean; result: unknown; summary: string }
        try {
          outcome = await execute(call, gen, deps, signal)
        } catch (e) {
          if ((e as Error).name === 'AbortError') throw e
          outcome = { ok: false, result: { message: e instanceof Error ? e.message : String(e) }, summary: `${call.tool} failed` }
        }
        session.messages.push({ role: 'tool', call_id: call.id, name: call.tool, ok: outcome.ok, result: outcome.result })
        emit({ type: 'tool_end', call, ok: outcome.ok, summary: outcome.summary })
      }
    }
    return { status: 'failed', message: `stopped after ${maxSteps} steps`, steps }
  } catch (e) {
    if ((e as Error).name === 'AbortError') {
      closeOpenCalls(session, 'stopped by the human')
      session.note = '(I pressed Stop during your previous turn, so it ended early.)'
      return { status: 'stopped', steps }
    }
    closeOpenCalls(session, 'the turn failed before this tool ran')
    return { status: 'failed', message: e instanceof Error ? e.message : String(e), steps }
  } finally {
    gcs.endAgentTurn(gen, `Agent: ${summary}`)
    session.lastDoc = gcs.get().doc
  }
}
