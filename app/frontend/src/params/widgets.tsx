// One input per ParamSpec widget type, chosen through the WIDGETS registry. Text-like inputs keep a
// local draft and commit on blur or Enter; selects, toggles and chips commit at once.
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { api } from '../api'
import type { ParamSpec, ParamWidget, PortColumn, TableDetail, TableHit } from '../types'

export interface WidgetCtx {
  /** Columns arriving on an input port, or undefined while it is unconnected or uncompiled. */
  inputColumns: (fromInput: string) => PortColumn[] | undefined
  functions: string[]
  params: Record<string, unknown>
}

type WidgetOf<T extends ParamWidget['type']> = Extract<ParamWidget, { type: T }>
interface WidgetProps<W extends ParamWidget = ParamWidget> {
  id: string
  spec: ParamSpec
  widget: W
  /** The node's value, or the spec default when unset. */
  value: unknown
  /** Commit a new value. null resets the parameter to its default. */
  onChange: (value: unknown) => void
  ctx: WidgetCtx
  invalid: boolean
}

const NUMERIC = /int|long|double|float|decimal|numeric/i
const STRINGY = /string|char|text/i
const isGeometry = (c: PortColumn) => c.srid != null || /^geo(metry|graphy)/i.test(c.type ?? '')
const asText = (v: unknown) => (v === null || v === undefined ? '' : typeof v === 'string' ? v : String(v))

/** A draft that follows the committed value until the user edits it. onCommit returns an error to keep the draft. */
function useDraft(value: string, onCommit: (text: string) => string | void, enter: 'enter' | 'mod-enter' = 'enter') {
  const [draft, setDraft] = useState(value)
  const [seen, setSeen] = useState(value)
  const [error, setError] = useState<string | null>(null)
  if (value !== seen) { setSeen(value); setDraft(value); setError(null) }
  const commit = () => {
    if (draft === value) return setError(null)
    const err = onCommit(draft)
    setError(err || null)
    if (!err) setDraft(value)
  }
  const onKeyDown = (e: KeyboardEvent) => {
    const mod = e.metaKey || e.ctrlKey
    if (e.key === 'Enter' && (enter === 'enter' ? !e.shiftKey : mod)) { e.preventDefault(); commit() }
    if (e.key === 'Escape') { setDraft(value); setError(null) }
  }
  return { draft, setDraft, commit, onKeyDown, error }
}

function TextBox({ id, value, onCommit, invalid, mono, placeholder, inputMode }: {
  id: string; value: string; onCommit: (text: string) => string | void; invalid?: boolean; mono?: boolean; placeholder?: string; inputMode?: 'decimal' | 'numeric'
}) {
  const d = useDraft(value, onCommit)
  return (
    <>
      <input id={id} className={`input ${mono ? 'mono' : ''} ${invalid || d.error ? 'invalid' : ''}`} value={d.draft} placeholder={placeholder} inputMode={inputMode}
        onChange={(e) => d.setDraft(e.target.value)} onBlur={d.commit} onKeyDown={d.onKeyDown} spellCheck={false} />
      {d.error && <div className="np-err">{d.error}</div>}
    </>
  )
}

function Select({ id, value, options, onChange, invalid, placeholder }: {
  id: string; value: string; options: { value: string; label: string }[]; onChange: (v: string) => void; invalid?: boolean; placeholder?: string
}) {
  const known = options.some((o) => o.value === value)
  return (
    <select id={id} className={`select ${invalid ? 'invalid' : ''}`} value={value} onChange={(e) => onChange(e.target.value)}>
      {placeholder !== undefined && <option value="">{placeholder}</option>}
      {!known && value !== '' && <option value={value}>{value} (not available)</option>}
      {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  )
}

function parseNumber(text: string, w: { min?: number | null; max?: number | null; integer?: boolean }): number | string {
  const n = Number(text)
  if (!text.trim() || !Number.isFinite(n)) return 'Enter a number'
  if (w.integer && !Number.isInteger(n)) return 'Enter a whole number'
  if (w.min != null && n < w.min) return `At least ${w.min}`
  if (w.max != null && n > w.max) return `At most ${w.max}`
  return n
}

function NumberW({ id, widget, value, onChange, invalid }: WidgetProps<WidgetOf<'number'>>) {
  return (
    <TextBox id={id} value={asText(value)} invalid={invalid} inputMode={widget.integer ? 'numeric' : 'decimal'} mono
      onCommit={(t) => {
        if (!t.trim()) return onChange(null)
        const n = parseNumber(t, widget)
        if (typeof n === 'string') return n
        onChange(n)
      }} />
  )
}

const UNITS = [{ value: 'm', label: 'metres' }, { value: 'km', label: 'kilometres' }, { value: 'native', label: 'native units' }]

/** Lengths arrive as 50, "50 m" or {value, unit}; they are always written back as "50 m". */
function parseLength(v: unknown): { amount: string; unit: string } {
  if (typeof v === 'number') return { amount: String(v), unit: 'm' }
  if (v && typeof v === 'object') {
    const o = v as { value?: unknown; unit?: unknown }
    return { amount: asText(o.value), unit: typeof o.unit === 'string' ? o.unit : 'm' }
  }
  const m = /^\s*(-?[\d.]+)\s*(km|m|native)?\s*$/i.exec(asText(v))
  return m ? { amount: m[1], unit: (m[2] ?? 'm').toLowerCase() } : { amount: '', unit: 'm' }
}

function LengthW({ id, value, onChange, invalid }: WidgetProps<WidgetOf<'length'>>) {
  const { amount, unit } = parseLength(value)
  return (
    <div className="np-pair">
      <TextBox id={id} value={amount} invalid={invalid} inputMode="decimal" mono
        onCommit={(t) => {
          const n = parseNumber(t, {})
          if (typeof n === 'string') return n
          onChange(`${n} ${unit}`)
        }} />
      <Select id={`${id}-unit`} value={unit} options={UNITS} onChange={(u) => onChange(`${amount || 0} ${u}`)} />
    </div>
  )
}

function ChoiceW({ id, spec, widget, value, onChange, invalid }: WidgetProps<WidgetOf<'choice'>>) {
  const optional = !spec.required && spec.default == null
  return <Select id={id} value={asText(value)} options={widget.options} invalid={invalid} placeholder={optional ? 'Default' : undefined} onChange={(v) => onChange(v || null)} />
}

function BoolW({ id, value, onChange }: WidgetProps<WidgetOf<'bool'>>) {
  return (
    <label className="np-switch">
      <input id={id} type="checkbox" checked={value === true} onChange={(e) => onChange(e.target.checked)} />
      <span className="np-switch-track" />
      <span className="np-switch-text">{value === true ? 'On' : 'Off'}</span>
    </label>
  )
}

function TextW({ id, spec, value, onChange, invalid }: WidgetProps<WidgetOf<'text'>>) {
  // some text params are lists of names (read_table.columns); those edit as comma-separated text
  if (Array.isArray(value) || Array.isArray(spec.default)) {
    const list = Array.isArray(value) ? value.map(asText) : []
    return <TextBox id={id} value={list.join(', ')} invalid={invalid} placeholder="name, name, …"
      onCommit={(t) => onChange(t.split(',').map((s) => s.trim()).filter(Boolean))} />
  }
  return <TextBox id={id} value={asText(value)} invalid={invalid} onCommit={(t) => onChange(t.trim() ? t : null)} />
}

function attributeChoices(widget: WidgetOf<'attribute'>, ctx: WidgetCtx): string[] | undefined {
  const cols = ctx.inputColumns(widget.from_input)
  if (!cols) return undefined
  const fits = (c: PortColumn) => {
    if (widget.filter === 'geometry') return isGeometry(c)
    if (isGeometry(c)) return false
    if (!c.type || widget.filter === 'any') return true
    return (widget.filter === 'numeric' ? NUMERIC : STRINGY).test(c.type)
  }
  return cols.filter(fits).map((c) => c.name)
}

function AttributeW({ id, widget, value, onChange, ctx, invalid }: WidgetProps<WidgetOf<'attribute'>>) {
  const names = attributeChoices(widget, ctx)
  const hint = !names && <div className="np-err muted">Connect the {widget.from_input} input to choose attributes.</div>
  if (!widget.multiple) {
    return (
      <>
        <Select id={id} value={asText(value)} options={(names ?? []).map((n) => ({ value: n, label: n }))} invalid={invalid}
          placeholder="Choose an attribute…" onChange={(v) => onChange(v || null)} />
        {hint}
      </>
    )
  }
  const chosen = Array.isArray(value) ? value.map(asText) : []
  const rest = (names ?? []).filter((n) => !chosen.includes(n))
  return (
    <div className={`np-chips ${invalid ? 'invalid' : ''}`}>
      {chosen.map((n) => (
        <span key={n} className={`chip np-chip ${names && !names.includes(n) ? 'missing' : ''}`} title={names && !names.includes(n) ? 'Not in the input' : undefined}>
          {n}
          <button type="button" aria-label={`Remove ${n}`} onClick={() => onChange(chosen.filter((c) => c !== n))}>×</button>
        </span>
      ))}
      {rest.length > 0 && (
        <select id={id} className="np-chip-add" value="" onChange={(e) => e.target.value && onChange([...chosen, e.target.value])}>
          <option value="">{chosen.length ? '+ Add' : '+ Add attributes'}</option>
          {rest.map((n) => <option key={n} value={n}>{n}</option>)}
        </select>
      )}
      {names && !rest.length && !chosen.length && <span className="np-muted">No attributes on the input.</span>}
      {hint}
    </div>
  )
}

const COMMON_FUNCTIONS = ['ST_Area', 'ST_Length', 'ST_Distance', 'ST_Intersects', 'ST_Contains', 'ST_X', 'ST_Y', 'ST_GeometryType']

function ExpressionW({ id, spec, widget, value, onChange, ctx, invalid }: WidgetProps<WidgetOf<'expression'>>) {
  const ref = useRef<HTMLTextAreaElement>(null)
  const d = useDraft(asText(value), (t) => onChange(t.trim() ? t : null))
  const [focused, setFocused] = useState(false)
  const [caret, setCaret] = useState(0)
  const word = /[A-Za-z_][A-Za-z0-9_]*$/.exec(d.draft.slice(0, caret))?.[0] ?? ''
  const starts = (s: string) => s.toLowerCase().startsWith(word.toLowerCase())
  const attrs = (ctx.inputColumns(widget.from_input) ?? []).map((c) => c.name).filter(starts)
  const fns = word.length >= 2 ? ctx.functions.filter(starts).slice(0, 10) : COMMON_FUNCTIONS.filter((f) => ctx.functions.includes(f))

  const insert = (text: string) => {
    const start = caret - word.length
    d.setDraft(d.draft.slice(0, start) + text + d.draft.slice(caret))
    const at = start + text.length
    setCaret(at)
    requestAnimationFrame(() => ref.current?.setSelectionRange(at, at))
  }
  const track = () => setCaret(ref.current?.selectionStart ?? 0)

  return (
    <div className="np-expr">
      <textarea ref={ref} id={id} className={`textarea ${invalid || d.error ? 'invalid' : ''}`} rows={2} value={d.draft} spellCheck={false}
        placeholder={widget.returns === 'boolean' ? 'A true or false condition, such as speed > 60' : spec.label}
        onChange={(e) => { d.setDraft(e.target.value); setCaret(e.target.selectionStart) }}
        onSelect={track} onKeyDown={d.onKeyDown} onFocus={() => setFocused(true)}
        onBlur={() => { setFocused(false); d.commit() }} />
      {focused && (attrs.length > 0 || fns.length > 0) && (
        // mousedown is cancelled so a hint click keeps the caret in the textarea
        <div className="np-hints" onMouseDown={(e) => e.preventDefault()}>
          {attrs.length > 0 && <div className="np-hint-row"><span className="np-hint-label">Attributes</span>{attrs.map((a) => <button type="button" key={a} className="np-hint attr" onClick={() => insert(a)}>{a}</button>)}</div>}
          {fns.length > 0 && <div className="np-hint-row"><span className="np-hint-label">Functions</span>{fns.map((f) => <button type="button" key={f} className="np-hint fn" onClick={() => insert(`${f}(`)}>{f}</button>)}</div>}
        </div>
      )}
    </div>
  )
}

const GEOMETRY_MODE: Record<TableHit['geometry'], string> = { geometry: 'GEOMETRY', lonlat: 'lon / lat', wkt: 'WKT', none: 'no geometry' }

function TableW({ id, widget, value, onChange, invalid }: WidgetProps<WidgetOf<'table'>>) {
  const d = useDraft(asText(value), (t) => onChange(t.trim() || null))
  const [open, setOpen] = useState(false)
  const [hits, setHits] = useState<TableHit[]>([])
  const [active, setActive] = useState(0)
  const query = d.draft

  useEffect(() => {
    if (!open) return
    let live = true
    const timer = setTimeout(() => {
      api.searchTables(query).then((h) => { if (live) { setHits(h.slice(0, 12)); setActive(0) } }).catch(() => live && setHits([]))
    }, 200)
    return () => { live = false; clearTimeout(timer) }
  }, [open, query])

  const choose = (table: string) => { setOpen(false); d.setDraft(table); if (table !== value) onChange(table) }
  const onKeyDown = (e: KeyboardEvent) => {
    if (open && hits.length && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
      e.preventDefault()
      setActive((a) => (a + (e.key === 'ArrowDown' ? 1 : hits.length - 1)) % hits.length)
    } else if (open && hits[active] && e.key === 'Enter') {
      e.preventDefault()
      choose(hits[active].table)
    } else {
      if (e.key === 'Escape') setOpen(false)
      d.onKeyDown(e)
    }
  }

  return (
    <div className="np-combo">
      <input id={id} className={`input mono ${invalid ? 'invalid' : ''}`} value={d.draft} spellCheck={false} autoComplete="off" role="combobox" aria-expanded={open}
        placeholder={widget.mode === 'write' ? 'catalog.schema.new_table' : 'Search tables…'}
        onChange={(e) => { d.setDraft(e.target.value); setOpen(true) }} onFocus={() => setOpen(true)}
        onBlur={() => { setOpen(false); d.commit() }} onKeyDown={onKeyDown} />
      {open && hits.length > 0 && (
        <ul className="np-combo-list" role="listbox" onMouseDown={(e) => e.preventDefault()}>
          {hits.map((h, i) => (
            <li key={h.table} role="option" aria-selected={i === active} className={i === active ? 'on' : ''} onMouseEnter={() => setActive(i)} onClick={() => choose(h.table)}>
              <span className="np-combo-name">{h.table}</span>
              <span className={`np-geo ${h.geometry}`}>{GEOMETRY_MODE[h.geometry]}</span>
              {h.comment && <span className="np-combo-comment">{h.comment}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function SridW({ id, spec, widget, value, onChange, invalid }: WidgetProps<WidgetOf<'srid'>>) {
  const current = typeof value === 'number' ? value : null
  const common = widget.common.some((o) => o.srid === current)
  const [custom, setCustom] = useState(current !== null && !common)
  const options = [...widget.common.map((o) => ({ value: String(o.srid), label: `${o.srid} · ${o.name}` })), { value: 'custom', label: 'Other SRID…' }]
  const selected = custom ? 'custom' : current === null ? '' : String(current)
  return (
    <>
      <Select id={id} value={selected} options={options} invalid={invalid} placeholder={spec.required ? 'Choose a coordinate system…' : 'Default'}
        onChange={(v) => {
          setCustom(v === 'custom')
          if (v !== 'custom') onChange(v ? Number(v) : null)
        }} />
      {custom && (
        <div className="np-sub">
          <TextBox id={`${id}-custom`} value={current === null ? '' : String(current)} placeholder="EPSG code, such as 32755" inputMode="numeric" mono
            onCommit={(t) => {
              const n = parseNumber(t, { integer: true, min: 1, max: 999999 })
              if (typeof n === 'string') return n
              onChange(n)
            }} />
        </div>
      )}
    </>
  )
}

const isWide = (c: ParamSpec) => c.widget.type === 'expression' || c.widget.type === 'rows' || c.widget.type === 'features'

/** Narrow columns sit side by side; an expression gets the full width under them. */
function RowsW({ id, widget, value, onChange, ctx }: WidgetProps<WidgetOf<'rows'>>) {
  const rows = Array.isArray(value) ? (value as Record<string, unknown>[]) : []
  const narrow = widget.columns.filter((c) => !isWide(c))
  const wide = widget.columns.filter(isWide)
  const template = { gridTemplateColumns: `${narrow.map(() => 'minmax(0, 1fr)').join(' ')} 24px` }
  const setCell = (i: number, name: string, v: unknown) => onChange(rows.map((r, j) => {
    if (j !== i) return r
    const next = { ...r }
    if (v === null) delete next[name]
    else next[name] = v
    return next
  }))
  const blank = () => Object.fromEntries(widget.columns.filter((c) => c.default != null).map((c) => [c.name, c.default]))
  const cell = (c: ParamSpec, r: Record<string, unknown>, i: number) => (
    <ParamInput id={`${id}-${i}-${c.name}`} spec={c} value={r[c.name] ?? c.default} ctx={ctx} invalid={false} onChange={(v) => setCell(i, c.name, v)} />
  )
  return (
    <div className="np-rows">
      {rows.length > 0 && narrow.length > 0 && (
        <div className="np-row head" style={template}>
          {narrow.map((c) => <span key={c.name} title={c.help}>{c.label}{c.required ? '' : ' (optional)'}</span>)}
        </div>
      )}
      {rows.map((r, i) => (
        <div key={i} className="np-row" style={template}>
          {narrow.map((c) => <div key={c.name} className="np-cell">{cell(c, r, i)}</div>)}
          <button type="button" className="np-row-del" aria-label="Remove row" title="Remove row" onClick={() => onChange(rows.filter((_, j) => j !== i))}>×</button>
          {wide.map((c) => <div key={c.name} className="np-cell wide" title={c.help}>{cell(c, r, i)}</div>)}
        </div>
      ))}
      {!rows.length && <div className="np-muted np-rows-empty">No rows yet.</div>}
      <button type="button" className="btn btn-sm np-add" onClick={() => onChange([...rows, blank()])}>+ Add row</button>
    </div>
  )
}

const tableDetails = new Map<string, Promise<TableDetail>>()

function useTableDetail(table: string): TableDetail | 'loading' | 'failed' | null {
  const [state, setState] = useState<{ table: string; detail: TableDetail | 'loading' | 'failed' } | null>(null)
  useEffect(() => {
    if (!table) return
    let live = true
    setState({ table, detail: 'loading' })
    if (!tableDetails.has(table)) tableDetails.set(table, api.tableDetail(table))
    tableDetails.get(table)!.then(
      (detail) => live && setState({ table, detail }),
      () => { tableDetails.delete(table); if (live) setState({ table, detail: 'failed' }) },
    )
    return () => { live = false }
  }, [table])
  return table && state?.table === table ? state.detail : null
}

const SOURCE_MODES = [
  { value: 'auto', label: 'Detect automatically' },
  { value: 'geometry', label: 'GEOMETRY column' },
  { value: 'lonlat', label: 'Longitude and latitude columns' },
  { value: 'wkt', label: 'WKT text column' },
  { value: 'none', label: 'No geometry (attributes only)' },
]

interface GeometrySource { mode?: string; column?: string | null; lon?: string | null; lat?: string | null; srid?: number | null }

function GeometrySourceW({ id, value, onChange, ctx, invalid }: WidgetProps<WidgetOf<'geometry_source'>>) {
  const src = (value && typeof value === 'object' ? value : {}) as GeometrySource
  const mode = src.mode ?? 'auto'
  const detail = useTableDetail(asText(ctx.params.table))
  const columns = typeof detail === 'object' && detail ? detail.columns : []
  const pick = (test: (c: PortColumn) => boolean) => {
    const fit = columns.filter(test)
    return (fit.length ? fit : columns).map((c) => ({ value: c.name, label: c.type ? `${c.name} · ${c.type.toLowerCase()}` : c.name }))
  }
  const set = (patch: GeometrySource) => onChange({ ...src, ...patch })
  const column = (key: 'column' | 'lon' | 'lat', label: string, test: (c: PortColumn) => boolean) => (
    <label className="np-sub">
      <span className="np-sub-label">{label}</span>
      <Select id={`${id}-${key}`} value={asText(src[key])} options={pick(test)} placeholder="Choose a column…" onChange={(v) => set({ [key]: v || null })} />
    </label>
  )
  return (
    <div className={invalid ? 'invalid' : ''}>
      <Select id={id} value={mode} options={SOURCE_MODES} onChange={(m) => set({ mode: m })} />
      {mode === 'auto' && typeof detail === 'object' && detail && (
        <div className="np-note">Detected: {detail.geometry === 'none' ? 'no geometry' : GEOMETRY_MODE[detail.geometry]}</div>
      )}
      {detail === 'failed' && <div className="np-err">Could not read the table's columns.</div>}
      {!ctx.params.table && mode !== 'auto' && mode !== 'none' && <div className="np-err muted">Choose a table first to pick its columns.</div>}
      {mode === 'geometry' && column('column', 'Column', isGeometry)}
      {mode === 'wkt' && column('column', 'Column', (c) => STRINGY.test(c.type ?? ''))}
      {mode === 'lonlat' && <>{column('lon', 'Longitude (x)', (c) => NUMERIC.test(c.type ?? ''))}{column('lat', 'Latitude (y)', (c) => NUMERIC.test(c.type ?? ''))}</>}
      {mode !== 'auto' && mode !== 'none' && (
        <label className="np-sub">
          <span className="np-sub-label">SRID</span>
          <TextBox id={`${id}-srid`} value={src.srid == null ? '' : String(src.srid)} inputMode="numeric" mono
            placeholder={mode === 'geometry' ? "The column's own" : '4326'}
            onCommit={(t) => {
              if (!t.trim()) return set({ srid: null })
              const n = parseNumber(t, { integer: true, min: 1, max: 999999 })
              if (typeof n === 'string') return n
              set({ srid: n })
            }} />
        </label>
      )}
    </div>
  )
}

type FeatureRow = { wkt?: string; geojson?: unknown; attributes?: Record<string, unknown> }

function featuresText(v: unknown): string {
  const rows = (Array.isArray(v) ? v : []) as FeatureRow[]
  const plain = rows.every((r) => typeof r?.wkt === 'string' && Object.keys(r).every((k) => k === 'wkt' || (k === 'attributes' && !Object.keys(r.attributes ?? {}).length)))
  return plain ? rows.map((r) => r.wkt).join('\n') : JSON.stringify(rows, null, 2)
}

function parseFeatures(text: string): FeatureRow[] | string {
  const t = text.trim()
  if (!t.startsWith('[') && !t.startsWith('{')) return t.split('\n').map((l) => l.trim()).filter(Boolean).map((wkt) => ({ wkt }))
  let data: unknown
  try { data = JSON.parse(t) } catch (e) { return `Not valid JSON: ${e instanceof Error ? e.message : e}` }
  const items = Array.isArray(data) ? data : [data]
  if (!items.every((x) => x && typeof x === 'object')) return 'Each feature must be an object, such as {"wkt": "POINT (144.96 -37.81)"}'
  // a bare GeoJSON geometry is accepted as shorthand for {"geojson": geometry}
  return items.map((x) => ('coordinates' in x || 'geometries' in x ? { geojson: x } : x) as FeatureRow)
}

function FeaturesW({ id, value, onChange, invalid }: WidgetProps<WidgetOf<'features'>>) {
  const d = useDraft(featuresText(value), (t) => {
    if (!t.trim()) return void onChange(null)
    const rows = parseFeatures(t)
    if (typeof rows === 'string') return rows
    onChange(rows)
  }, 'mod-enter')
  const lines = d.draft.trim() ? (d.draft.trim().startsWith('[') ? null : d.draft.trim().split('\n').length) : 0
  return (
    <>
      <textarea id={id} className={`textarea ${invalid || d.error ? 'invalid' : ''}`} rows={6} value={d.draft} spellCheck={false}
        placeholder={'POINT (144.9631 -37.8136)\nLINESTRING (144.95 -37.81, 144.97 -37.82)\n\nor JSON: [{"wkt": "…", "attributes": {"name": "…"}}]'}
        onChange={(e) => d.setDraft(e.target.value)} onBlur={d.commit} onKeyDown={d.onKeyDown} />
      {d.error ? <div className="np-err">{d.error}</div> : (
        <div className="np-note">{lines === null ? 'JSON features' : `${lines} feature${lines === 1 ? '' : 's'}`} · one WKT per line, or JSON with attributes · <span className="kbd">⌘ Enter</span> to apply</div>
      )}
    </>
  )
}

export const WIDGETS: { [T in ParamWidget['type']]: (props: WidgetProps<WidgetOf<T>>) => ReactNode } = {
  number: NumberW,
  length: LengthW,
  choice: ChoiceW,
  bool: BoolW,
  text: TextW,
  attribute: AttributeW,
  expression: ExpressionW,
  table: TableW,
  srid: SridW,
  rows: RowsW,
  geometry_source: GeometrySourceW,
  features: FeaturesW,
}

export function ParamInput(props: Omit<WidgetProps, 'widget'>) {
  const Widget = WIDGETS[props.spec.widget.type] as (p: WidgetProps) => ReactNode
  return <Widget {...props} widget={props.spec.widget} />
}
