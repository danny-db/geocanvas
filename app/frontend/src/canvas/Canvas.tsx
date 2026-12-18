import {
  Background, BackgroundVariant, Controls, MiniMap, ReactFlow, applyNodeChanges, useReactFlow,
  type Connection, type Edge, type Node, type NodeChange, type OnSelectionChangeParams,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { HUMAN, gc, useGc } from '../workflow/store'
import { primaryOutput } from '../workflow/ports'
import { tidy } from '../workflow/layout'
import { CountEdge } from './CountEdge'
import { NodeCard } from './NodeCard'
import { DRAG_MIME } from './Palette'

const nodeTypes = { gc: NodeCard }
const edgeTypes = { count: CountEdge }

export function Canvas() {
  const doc = useGc((s) => s.doc)
  const agentHolds = useGc((s) => s.lease.holder === 'agent')
  const selected = useGc((s) => s.selectedNode)
  const { screenToFlowPosition, fitView } = useReactFlow()
  const [rfNodes, setRfNodes] = useState<Node[]>([])
  const dragging = useRef(false)
  const nodeCount = Object.keys(doc.nodes ?? {}).length

  // Project the document into React Flow nodes, keeping local drag positions while dragging.
  useEffect(() => {
    if (dragging.current) return
    setRfNodes(Object.entries(doc.nodes ?? {}).map(([id, n]) => ({
      id, type: 'gc', position: n.position ?? { x: 0, y: 0 }, data: {}, selected: id === selected,
      draggable: !agentHolds, connectable: !agentHolds,
    })))
  }, [doc, selected, agentHolds])

  const edges: Edge[] = useMemo(() => (doc.edges ?? []).map((e) => {
    const [source, sourceHandle] = e.from.split('.')
    const [target, targetHandle] = e.to.split('.')
    return { id: `${e.from}->${e.to}`, source, sourceHandle, target, targetHandle, type: 'count', deletable: !agentHolds }
  }), [doc.edges, agentHolds])

  // Fit the view when another workflow opens, or while the agent adds nodes. Never on a
  // human drop: moving the view under the cursor makes the next drop land in the wrong place.
  const prevCount = useRef(nodeCount)
  const prevDoc = useRef(doc.id)
  useEffect(() => {
    const opened = doc.id !== prevDoc.current
    const agentAdded = agentHolds && nodeCount !== prevCount.current
    prevCount.current = nodeCount
    prevDoc.current = doc.id
    if (!opened && !agentAdded) return
    const t = setTimeout(() => fitView({ padding: 0.25, duration: 450, maxZoom: 1.1 }), 60)
    return () => clearTimeout(t)
  }, [nodeCount, doc.id, agentHolds, fitView])
  // A restored draft opens fitted; an empty canvas keeps the default view, so drops land where they are dropped.
  useEffect(() => {
    if (!nodeCount) return
    const t = setTimeout(() => fitView({ padding: 0.3, maxZoom: 1 }), 120)
    return () => clearTimeout(t)
  }, [])  // eslint-disable-line react-hooks/exhaustive-deps

  const onNodesChange = useCallback((changes: NodeChange[]) => {
    setRfNodes((nds) => applyNodeChanges(changes, nds))
    for (const c of changes) {
      if (c.type === 'position') dragging.current = !!c.dragging
    }
  }, [])

  const onNodeDragStop = useCallback((_: unknown, _node: Node, nodes: Node[]) => {
    dragging.current = false
    const positions = Object.fromEntries(nodes.map((n) => [n.id, { x: Math.round(n.position.x), y: Math.round(n.position.y) }]))
    gc().dispatch([{ op: 'move_nodes', positions }], HUMAN, 'Move')
  }, [])

  const onConnect = useCallback((c: Connection) => {
    if (!c.sourceHandle || !c.targetHandle) return
    const r = gc().dispatch([{ op: 'connect', from: `${c.source}.${c.sourceHandle}`, to: `${c.target}.${c.targetHandle}` }], HUMAN, 'Connect')
    if (!r.ok && r.errors[0]?.code !== 'stale_lease') gc().notify(r.errors[0].message, 'warn')
  }, [])

  const onDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    const kind = e.dataTransfer.getData(DRAG_MIME)
    if (!kind) return
    const p = screenToFlowPosition({ x: e.clientX, y: e.clientY })
    const spec = gc().catalogSpec(kind)
    const r = gc().dispatch([{ op: 'add_node', kind, params: {}, position: { x: Math.round(p.x - 110), y: Math.round(p.y - 30) } }], HUMAN, `Add ${spec?.label ?? kind}`)
    if (r.ok && r.created[0]) gc().select(r.created[0])
  }, [screenToFlowPosition])

  const onSelectionChange = useCallback(({ nodes }: OnSelectionChangeParams) => {
    const id = nodes[0]?.id ?? null
    const s = gc().get()
    if (id === s.selectedNode) return
    gc().select(id)
    if (id && !s.pinned) {
      const n = s.doc.nodes?.[id]
      const spec = n ? s.catalog.get(n.kind) : undefined
      const port = spec ? primaryOutput(spec, (n?.params ?? {}) as Record<string, unknown>) : undefined
      if (port) gc().inspect(`${id}.${port}`)
    }
  }, [])

  const onNodesDelete = useCallback((nodes: Node[]) => {
    gc().dispatch([{ op: 'remove_nodes', ids: nodes.map((n) => n.id) }], HUMAN, `Delete ${nodes.length} node${nodes.length > 1 ? 's' : ''}`)
  }, [])
  const onEdgesDelete = useCallback((es: Edge[]) => {
    gc().dispatch(es.map((e) => ({ op: 'disconnect' as const, from: `${e.source}.${e.sourceHandle}`, to: `${e.target}.${e.targetHandle}` })), HUMAN, 'Disconnect')
  }, [])

  return (
    <div className="canvas-wrap" onDragOver={(e) => { e.preventDefault(); e.dataTransfer.dropEffect = 'move' }} onDrop={onDrop} data-testid="canvas">
      <ReactFlow
        nodes={rfNodes}
        edges={edges}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        onNodesChange={onNodesChange}
        onNodeDragStop={onNodeDragStop}
        onConnect={onConnect}
        onSelectionChange={onSelectionChange}
        onNodesDelete={onNodesDelete}
        onEdgesDelete={onEdgesDelete}
        deleteKeyCode={agentHolds ? null : ['Backspace', 'Delete']}
        nodesDraggable={!agentHolds}
        nodesConnectable={!agentHolds}
        minZoom={0.2}
        proOptions={{ hideAttribution: true }}
      >
        <Background variant={BackgroundVariant.Dots} gap={18} size={1.2} color="#d6d9d4" />
        <Controls showInteractive={false} position="bottom-left" />
        <MiniMap pannable zoomable position="bottom-right" nodeColor={(n) => {
          const kind = gc().get().doc.nodes?.[n.id]?.kind
          const cat = kind ? gc().catalogSpec(kind)?.category : undefined
          return cat ? `var(--cat-${cat})` : '#ccc'
        }} style={{ width: 150, height: 96 }} />
      </ReactFlow>
      <div className="canvas-toolbar">
        <button className="btn btn-sm" disabled={agentHolds} onClick={() => gc().undo()} title="Undo (Ctrl+Z)">Undo</button>
        <button className="btn btn-sm" disabled={agentHolds} onClick={() => gc().redo()} title="Redo (Ctrl+Shift+Z)">Redo</button>
        <button className="btn btn-sm" disabled={agentHolds || !nodeCount} onClick={() => {
          gc().dispatch([{ op: 'move_nodes', positions: tidy(gc().get().doc) }], HUMAN, 'Tidy layout')
          setTimeout(() => fitView({ padding: 0.25, duration: 400 }), 50)
        }}>Tidy</button>
      </div>
      {!nodeCount && (
        <div className="canvas-empty">
          <div>
            <h2>Build a spatial workflow</h2>
            <div>Drag a reader from the left, or ask the agent on the right.</div>
          </div>
        </div>
      )}
    </div>
  )
}
