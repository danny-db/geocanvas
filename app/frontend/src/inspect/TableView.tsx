// The preview's attributes as a plain table. Rows are memoised so moving the pick
// re-renders two rows, not a thousand.
import { memo, useEffect, useMemo, useRef } from 'react'
import type { PortColumn, PreviewResult } from '../types'
import type { Pick } from './Inspector'

const NUMERIC = /int|long|double|float|decimal|numeric/i

export function formatCell(v: unknown): string {
  if (v === null || v === undefined) return 'null'
  if (typeof v === 'object') return JSON.stringify(v)
  return String(v)
}

const Row = memo(function Row({ index, cells, numeric, picked, onPick }: {
  index: number
  cells: unknown[]
  numeric: boolean[]
  picked: boolean
  onPick: (p: Pick) => void
}) {
  return (
    <tr className={picked ? 'picked' : ''} data-row={index} onClick={() => onPick({ row: index, from: 'table' })}>
      <td className="gi-rownum">{index + 1}</td>
      {cells.map((v, i) => (
        <td key={i} className={numeric[i] ? 'num' : ''} title={formatCell(v)}>
          {v === null || v === undefined ? <span className="gi-null">null</span> : formatCell(v)}
        </td>
      ))}
    </tr>
  )
})

function ColumnHead({ col }: { col: PortColumn }) {
  return (
    <th>
      <span className="gi-col-name">{col.name}</span>
      {col.type && <span className="gi-col-type">{col.type.toLowerCase()}</span>}
    </th>
  )
}

export function TableView({ preview, total, pick, onPick }: {
  preview: PreviewResult
  total?: number
  pick: Pick | null
  onPick: (p: Pick) => void
}) {
  const body = useRef<HTMLTableSectionElement>(null)
  const numeric = useMemo(() => preview.columns.map((c) => NUMERIC.test(c.type ?? '')), [preview.columns])
  const shown = preview.rows.length
  const of = total !== undefined ? total.toLocaleString() : preview.more ? `${shown.toLocaleString()}+` : shown.toLocaleString()

  useEffect(() => {
    if (pick?.from === 'map') body.current?.querySelector(`[data-row="${pick.row}"]`)?.scrollIntoView({ block: 'nearest' })
  }, [pick])

  return (
    <div className="gi-table-wrap" data-testid="table">
      <div className="gi-table-bar">
        <b>{shown.toLocaleString()}</b> of <b>{of}</b> features
        <span className="gi-muted"> · {preview.columns.length} attribute{preview.columns.length === 1 ? '' : 's'}{preview.geometry ? ' plus geometry' : ''}</span>
      </div>
      {preview.columns.length === 0 ? (
        <div className="empty">This port has geometry only. See the Map tab.</div>
      ) : (
        <div className="gi-table-scroll">
          <table className="gi-table">
            <thead>
              <tr><th className="gi-rownum">#</th>{preview.columns.map((c) => <ColumnHead key={c.name} col={c} />)}</tr>
            </thead>
            <tbody ref={body}>
              {preview.rows.map((cells, i) => (
                <Row key={i} index={i} cells={cells} numeric={numeric} picked={pick?.row === i} onPick={onPick} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
