// Output port resolution, mirroring catalog/spec.py resolve_ports. This is the one rule
// written in both languages, so the canvas can show a new route port the instant a row is
// added; tests/frontend/ports.test.ts replays the backend's conformance vectors.
import type { TransformerSpec } from '../types'

const SLUG = /^[a-z][a-z0-9_]{0,39}$/

export function outputPorts(spec: TransformerSpec, params: Record<string, unknown>): string[] {
  const out = spec.outputs
  if (!out) return []
  if (out.kind === 'per_row') {
    const names: string[] = []
    const rows = params[out.param]
    if (Array.isArray(rows)) {
      for (const row of rows) {
        const v = row && typeof row === 'object' ? (row as Record<string, unknown>)[out.name_field] : undefined
        if (typeof v === 'string' && SLUG.test(v) && !names.includes(v)) names.push(v)
      }
    }
    for (const e of out.extra) if (!names.includes(e.name)) names.push(e.name)
    return names
  }
  return out.ports.map((p) => p.name)
}

export function inputPorts(spec: TransformerSpec): string[] {
  return spec.inputs.map((p) => p.name)
}

export function primaryOutput(spec: TransformerSpec, params: Record<string, unknown>): string | undefined {
  const out = spec.outputs
  if (!out) return undefined
  if (out.kind === 'per_row') return outputPorts(spec, params)[0]
  return (out.ports.find((p) => p.primary) ?? out.ports[0])?.name
}

export function isPrimaryPort(spec: TransformerSpec, port: string): boolean {
  const out = spec.outputs
  if (!out) return false
  if (out.kind === 'per_row') return !out.extra.some((e) => e.name === port) || out.extra.some((e) => e.name === port && e.primary)
  return !!out.ports.find((p) => p.name === port)?.primary
}

export function portLabel(spec: TransformerSpec, port: string): string {
  const out = spec.outputs
  if (out?.kind === 'static') return out.ports.find((p) => p.name === port)?.label ?? port
  if (out?.kind === 'per_row') return out.extra.find((e) => e.name === port)?.label ?? port
  return port
}
