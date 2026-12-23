import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import ForceGraph2D from 'react-force-graph-2d'
import type { NetworkGraph as NetworkGraphData, NetworkNode } from '../types'
import { SeverityLegend } from '../severity'

interface GraphNode extends NetworkNode {
  id: string
  x?: number
  y?: number
}

interface GraphLink {
  source: string | { id: string }
  target: string | { id: string }
  relationship: string
}

const RISK_COLORS: Record<string, string> = {
  critical: '#dc2626',
  high: '#f97316',
  medium: '#eab308',
  low: '#9ca3af',
  none: '#22c55e',
}

type ViewMode = 'source' | 'full' | 'focus'

export function NetworkGraph({ data }: { data: NetworkGraphData }) {
  const [selected, setSelected] = useState<GraphNode | null>(null)
  const [viewMode, setViewMode] = useState<ViewMode>('source')
  const [focusId, setFocusId] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const graphRef = useRef<any>(null)

  const sourceIds = useMemo(
    () => new Set(data.nodes.filter((n) => n.is_source).map((n) => n.entity_id)),
    [data],
  )

  const focusNeighborIds = useMemo(() => {
    if (!focusId) return new Set<string>()
    const neighbors = new Set<string>([focusId])
    for (const e of data.edges) {
      if (e.source === focusId) neighbors.add(e.target)
      if (e.target === focusId) neighbors.add(e.source)
    }
    return neighbors
  }, [data, focusId])

  const { nodes, links } = useMemo(() => {
    let filteredNodeIds: Set<string>

    if (viewMode === 'source') {
      filteredNodeIds = sourceIds
    } else if (viewMode === 'focus' && focusId) {
      filteredNodeIds = focusNeighborIds
    } else {
      filteredNodeIds = new Set(data.nodes.map((n) => n.entity_id))
    }

    const filteredNodes: GraphNode[] = data.nodes
      .filter((n) => filteredNodeIds.has(n.entity_id))
      .map((n) => ({ ...n, id: n.entity_id }))

    const filteredLinks: GraphLink[] = data.edges
      .filter((e) => filteredNodeIds.has(e.source) && filteredNodeIds.has(e.target))
      .map((e) => ({ source: e.source, target: e.target, relationship: e.relationship }))

    return { nodes: filteredNodes, links: filteredLinks }
  }, [data, viewMode, focusId, sourceIds, focusNeighborIds])

  const searchResults = useMemo(() => {
    if (search.length < 2) return []
    const q = search.toLowerCase()
    return data.nodes
      .filter((n) => n.display_label.toLowerCase().includes(q) || n.label.toLowerCase().includes(q))
      .slice(0, 8)
  }, [data, search])

  const handleNodeClick = useCallback(
    (node: any) => {
      const n = node as GraphNode
      setSelected(n)
      if (n.is_source && viewMode !== 'focus') {
        setFocusId(n.entity_id)
        setViewMode('focus')
      }
    },
    [viewMode],
  )

  const handleSearchSelect = useCallback(
    (entityId: string) => {
      setSearch('')
      setFocusId(entityId)
      setViewMode('focus')
      const node = data.nodes.find((n) => n.entity_id === entityId)
      if (node) setSelected({ ...node, id: node.entity_id } as GraphNode)
    },
    [data],
  )

  const drawDiamond = (ctx: CanvasRenderingContext2D, x: number, y: number, size: number) => {
    ctx.beginPath()
    ctx.moveTo(x, y - size)
    ctx.lineTo(x + size, y)
    ctx.lineTo(x, y + size)
    ctx.lineTo(x - size, y)
    ctx.closePath()
  }

  const nodeCanvasObject = useCallback(
    (node: any, ctx: CanvasRenderingContext2D, globalScale: number) => {
      const n = node as GraphNode
      const isSourceView = viewMode === 'source'
      const isFocusCenter = viewMode === 'focus' && n.entity_id === focusId
      const baseSize = isSourceView ? 8 : isFocusCenter ? 14 : Math.max(4, Math.min(10, Math.log2(n.degree + 1) * 1.5))
      const color = RISK_COLORS[n.risk_level] ?? RISK_COLORS.none

      if (n.type === 'person') {
        drawDiamond(ctx, node.x, node.y, baseSize)
      } else {
        ctx.beginPath()
        ctx.arc(node.x, node.y, baseSize, 0, 2 * Math.PI)
      }
      ctx.fillStyle = color
      ctx.fill()

      if (n.is_source || isFocusCenter) {
        ctx.strokeStyle = isFocusCenter ? '#ffffff' : '#1e3a5f'
        ctx.lineWidth = isFocusCenter ? 3 : 2
        ctx.stroke()
      }

      const showLabels = isSourceView
        ? globalScale > 0.5
        : viewMode === 'focus'
          ? globalScale > 0.3
          : globalScale > 2.0
      if (showLabels) {
        const fontSize = 12 / globalScale
        ctx.font = `${fontSize}px sans-serif`
        ctx.textAlign = 'center'
        const maxChars = viewMode === 'full' ? 15 : 25
        const text = n.display_label.slice(0, maxChars)
        const textY = node.y + baseSize + fontSize * 0.8

        ctx.strokeStyle = 'rgba(255, 255, 255, 0.85)'
        ctx.lineWidth = 3 / globalScale
        ctx.lineJoin = 'round'
        ctx.strokeText(text, node.x, textY)

        ctx.fillStyle = '#1f2937'
        ctx.fillText(text, node.x, textY)
      }
    },
    [viewMode, focusId],
  )

  useEffect(() => {
    const fg = graphRef.current as any
    if (!fg) return
    const charge = fg.d3Force('charge')
    if (charge) {
      charge.strength(viewMode === 'source' ? -200 : viewMode === 'focus' ? -150 : -30)
    }
    const link = fg.d3Force('link')
    if (link) {
      link.distance(viewMode === 'source' ? 80 : viewMode === 'focus' ? 60 : 30)
    }
    fg.d3ReheatSimulation()
  }, [viewMode, nodes.length])

  const focusEntity = focusId ? data.nodes.find((n) => n.entity_id === focusId) : null

  return (
    <div>
      <div className="flex flex-wrap items-center gap-3 mb-3">
        <div className="flex gap-1">
          <button
            onClick={() => { setViewMode('source'); setFocusId(null); setSelected(null) }}
            className={`text-xs px-3 py-1.5 rounded-md border font-medium transition-colors ${
              viewMode === 'source' ? 'bg-blue-600 text-white border-blue-600' : 'bg-white text-gray-600 border-gray-300 hover:bg-gray-50'
            }`}
          >
            Source entities ({sourceIds.size})
          </button>
          <button
            onClick={() => { setViewMode('full'); setFocusId(null); setSelected(null) }}
            className={`text-xs px-3 py-1.5 rounded-md border font-medium transition-colors ${
              viewMode === 'full' ? 'bg-blue-600 text-white border-blue-600' : 'bg-white text-gray-600 border-gray-300 hover:bg-gray-50'
            }`}
          >
            Full network ({data.nodes.length})
          </button>
          {viewMode === 'focus' && focusEntity && (
            <span className="text-xs px-3 py-1.5 rounded-md bg-purple-600 text-white border border-purple-600 font-medium">
              Focus: {focusEntity.display_label.slice(0, 20)} ({focusNeighborIds.size} nodes)
            </span>
          )}
        </div>

        <div className="relative flex-1 max-w-xs">
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search entities..."
            className="w-full text-sm px-3 py-1.5 border border-gray-300 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500"
          />
          {searchResults.length > 0 && (
            <div className="absolute top-full left-0 right-0 mt-1 bg-white border border-gray-200 rounded-md shadow-lg z-10 max-h-60 overflow-y-auto">
              {searchResults.map((n) => (
                <button
                  key={n.entity_id}
                  onClick={() => handleSearchSelect(n.entity_id)}
                  className="w-full text-left px-3 py-2 text-sm hover:bg-gray-50 flex items-center gap-2 border-b border-gray-100 last:border-0"
                >
                  <span className={`w-2.5 h-2.5 rounded-full flex-shrink-0 ${
                    n.sanctioned ? 'bg-red-500' : 'bg-green-500'
                  }`} />
                  <span className="truncate">{n.display_label}</span>
                  <span className="text-xs text-gray-400 flex-shrink-0">{n.type}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="border border-gray-200 rounded-lg overflow-hidden bg-gray-50">
        <ForceGraph2D
          ref={graphRef}
          graphData={{ nodes, links }}
          nodeCanvasObject={nodeCanvasObject}
          nodePointerAreaPaint={(node: any, color, ctx) => {
            const size = 12
            ctx.beginPath()
            ctx.arc(node.x, node.y, size, 0, 2 * Math.PI)
            ctx.fillStyle = color
            ctx.fill()
          }}
          linkColor={() => viewMode === 'full' ? 'rgba(156, 163, 175, 0.15)' : 'rgba(100, 116, 139, 0.4)'}
          linkWidth={viewMode === 'full' ? 0.3 : 1.5}
          onNodeClick={handleNodeClick}
          height={500}
          cooldownTicks={150}
          nodeId="id"
          warmupTicks={50}
          d3VelocityDecay={0.3}
          d3AlphaMin={0.05}
        />
      </div>

      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 mt-3">
        <SeverityLegend />
        <div className="flex items-center gap-4 text-xs text-gray-500 border-l border-gray-200 pl-4">
          <span className="flex items-center gap-1.5"><span className="w-3 h-3 rounded-full border-2 border-blue-900 inline-block" /> Source entity</span>
          <span className="flex items-center gap-1.5"><span className="w-3 h-3 rounded-full inline-block bg-gray-400" /> Company</span>
          <span className="flex items-center gap-1.5"><span className="w-3 h-3 rotate-45 inline-block bg-gray-400" /> Person</span>
        </div>
      </div>

      {viewMode === 'focus' && (
        <p className="mt-2 text-xs text-purple-600">
          Showing {focusEntity?.display_label}'s direct connections. Click another source entity to refocus, or switch view above.
        </p>
      )}
      {viewMode === 'source' && (
        <p className="mt-2 text-xs text-blue-600">
          Click any source entity to focus and see its direct connections from the full network.
        </p>
      )}

      {selected && (
        <div className="mt-4 p-4 border border-gray-200 rounded-lg bg-white">
          <div className="flex items-center gap-2 mb-2">
            <span className="font-semibold text-gray-900">{selected.display_label}</span>
            <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${
              selected.sanctioned ? 'bg-red-100 text-red-700' : 'bg-green-100 text-green-700'
            }`}>
              {selected.sanctioned ? 'SANCTIONED' : 'CLEAN'}
            </span>
            {selected.pep && (
              <span className="text-xs px-2 py-0.5 rounded-full bg-purple-100 text-purple-700 font-medium">PEP</span>
            )}
          </div>
          <div className="text-sm text-gray-600 space-y-1">
            <div>Type: {selected.type} | Risk: {selected.risk_level} | Connections: {selected.degree.toLocaleString()}</div>
            <div>Countries: {selected.countries.join(', ')}</div>
            {selected.is_source && <div className="text-blue-700 font-medium">Source entity (from your screening list)</div>}
          </div>
        </div>
      )}
    </div>
  )
}
