import { BaseEdge, EdgeLabelRenderer, getBezierPath, type EdgeProps } from '@xyflow/react'
import { memo } from 'react'
import { usePortCount } from './NodeCard'

/** An edge labelled with its source port's feature count, like a live link count. */
function CountEdgeImpl(props: EdgeProps) {
  const { id, sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition, source, sourceHandleId, selected } = props
  const [path, labelX, labelY] = getBezierPath({ sourceX, sourceY, sourcePosition, targetX, targetY, targetPosition })
  const count = usePortCount(`${source}.${sourceHandleId}`)
  return (
    <>
      <BaseEdge id={id} path={path} style={{ stroke: selected ? '#2272b4' : count.state === 'err' ? '#d92d20' : '#9aa6aa', strokeWidth: selected ? 2.5 : 1.8 }} />
      {count.state !== 'none' && (
        <EdgeLabelRenderer>
          <div
            className={`gc-edge-label ${count.state === 'stale' ? 'stale' : count.state === 'err' ? 'err' : ''}`}
            style={{ position: 'absolute', transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)` }}
            title={count.title}
            data-testid="edge-count"
          >
            {count.text}
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  )
}

export const CountEdge = memo(CountEdgeImpl)
