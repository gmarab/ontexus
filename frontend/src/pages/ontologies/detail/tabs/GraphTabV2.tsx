import { useState, useEffect, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { apiClientV2 } from '@/api/client'
import OntologySearchBox from '@/components/search/OntologySearchBox'
import cytoscape from 'cytoscape'

interface GraphData {
  nodes: Array<{ id: string; labels: string[]; properties: Record<string, unknown> }>
  edges: Array<{ id: string; source: string; target: string; type: string }>
}

interface GraphQuality {
  quality_score: number
  isolated_node_count: number
  duplicate_display_name_count: number
  orphan_relation_count: number
}

interface IntegrationStatus {
  chroma: { available: boolean; entity_count: number }
}

const TYPE_COLORS: Record<string, string> = {
  Supplier: '#2563eb', supplier: '#2563eb', SupplierDatabase: '#2563eb', 供应商: '#2563eb',
  Product: '#059669', product: '#059669', 产品: '#059669',
  Material: '#d97706', material: '#d97706', InventoryTransactions: '#f59e0b', 物料: '#d97706',
  Organization: '#7c3aed', organization: '#7c3aed', 组织: '#7c3aed',
  Order: '#dc2626', order: '#dc2626', SupplierOrders: '#dc2626', 订单: '#dc2626',
  Customer: '#0891b2', customer: '#0891b2', 客户: '#0891b2',
  Process: '#db2777', process: '#db2777', LogisticsPerformance: '#db2777', 流程: '#db2777',
  Document: '#ea580c', document: '#ea580c', ProcurementPolicy: '#7c3aed', SupplyChainReview: '#14b8a6', SupplyChainStrategy: '#65a30d', WarehouseManagement: '#64748b', 文档: '#ea580c',
  Disease: '#ef4444', 疾病: '#ef4444',
  Drug: '#10b981', 药物: '#10b981',
}

const FALLBACK_COLORS = [
  '#2563eb', '#059669', '#dc2626', '#7c3aed', '#d97706',
  '#0891b2', '#db2777', '#4f46e5', '#65a30d', '#be123c',
]

function stableColor(value: string): string {
  let hash = 0
  for (let i = 0; i < value.length; i += 1) hash = ((hash << 5) - hash + value.charCodeAt(i)) | 0
  return FALLBACK_COLORS[Math.abs(hash) % FALLBACK_COLORS.length]
}

function nodeColor(labels: string[]): string {
  for (const l of labels) {
    if (TYPE_COLORS[l]) return TYPE_COLORS[l]
  }
  return stableColor(labels[0] || 'Entity')
}

export default function GraphTabV2({ ontologyId }: { ontologyId: string }) {
  const navigate = useNavigate()
  const { t, i18n } = useTranslation()
  const containerRef = useRef<HTMLDivElement>(null)
  const cyRef = useRef<cytoscape.Core | null>(null)

  const [graphData, setGraphData] = useState<GraphData | null>(null)
  const [loading, setLoading] = useState(true)
  const [hideIsolated, setHideIsolated] = useState(false)
  const [quality, setQuality] = useState<GraphQuality | null>(null)
  const [integrations, setIntegrations] = useState<IntegrationStatus | null>(null)

  useEffect(() => {
    // 图谱与质量报告决定首屏, 优先加载; 集成状态徽章 (Chroma 探测)
    // 单独异步, 不阻塞图谱渲染 — 否则服务不可用时 heartbeat 超时会拖慢整页数秒。
    Promise.all([
      apiClientV2.get<GraphData>(`/ontologies/${ontologyId}/graph?limit=300`).catch(() => ({ nodes: [], edges: [] })),
      apiClientV2.get<GraphQuality | null>(`/ontologies/${ontologyId}/graph/quality`).catch(() => null),
    ])
      .then(([graph, q]) => {
        setGraphData(graph)
        setQuality(q)
      })
      .finally(() => setLoading(false))

    apiClientV2.get<IntegrationStatus>(`/ontologies/${ontologyId}/integrations/status`)
      .then((status) => setIntegrations(status))
      .catch(() => setIntegrations(null))
  }, [ontologyId])

  // Build and render Cytoscape graph whenever data or toggle changes
  useEffect(() => {
    if (!graphData || !containerRef.current) return

    const allNodes = graphData.nodes
    const allEdges = graphData.edges

    // Compute degree per node
    const degreeMap = new Map<string, number>()
    for (const n of allNodes) degreeMap.set(n.id, 0)
    for (const e of allEdges) {
      degreeMap.set(e.source, (degreeMap.get(e.source) ?? 0) + 1)
      degreeMap.set(e.target, (degreeMap.get(e.target) ?? 0) + 1)
    }

    // Filter nodes if hiding isolated
    const visibleNodes = hideIsolated
      ? allNodes.filter(n => (degreeMap.get(n.id) ?? 0) > 0)
      : allNodes

    const visibleNodeIds = new Set(visibleNodes.map(n => n.id))

    // Only keep edges whose both endpoints are visible
    const visibleEdges = allEdges.filter(
      e => visibleNodeIds.has(e.source) && visibleNodeIds.has(e.target)
    )

    const cytoscapeNodes = visibleNodes.map(n => {
      const color = nodeColor(n.labels)
      const localizedName = i18n.language?.startsWith('zh')
        ? (n.properties?.name_cn || n.properties?.display_name || n.properties?.name)
        : (n.properties?.name_en || n.properties?.display_name || n.properties?.name_cn || n.properties?.name)
      const degree = degreeMap.get(n.id) ?? 0
      const label = String(localizedName || n.labels[0] || n.id).slice(0, degree === 0 ? 12 : 20)
      const labelLen = label.length
      const size = degree === 0 ? 34 : labelLen > 8 ? 88 : labelLen > 5 ? 72 : 60
      return {
        data: {
          id: n.id,
          label,
          color,
          size,
          textMaxWidth: size - 12,
          degree,
          entityId: String(n.properties?.source_id || n.properties?.id || ''),
        }
      }
    })

    const cytoscapeEdges = visibleEdges.map(e => ({
      data: {
        id: e.id,
        source: e.source,
        target: e.target,
        label: e.type,
      }
    }))

    cyRef.current?.destroy()

    // cose 是 O(n²)/迭代的力导向布局, 固定 1600 次迭代在数百节点时要等数秒。
    // 按可见节点数自适应迭代次数: 大图大幅减少, 小图保持高质量。
    const nodeCount = cytoscapeNodes.length
    const layoutIterations = nodeCount > 400 ? 200
      : nodeCount > 150 ? 400
      : nodeCount > 60 ? 800
      : 1600

    const cy = cytoscape({
      container: containerRef.current,
      elements: [...cytoscapeNodes, ...cytoscapeEdges],
      style: [
        {
          selector: 'node',
          style: {
            label: 'data(label)',
            'background-color': 'data(color)',
            color: '#fff',
            'font-size': '11px',
            'font-weight': 'bold',
            'text-valign': 'center',
            'text-halign': 'center',
            width: 'data(size)',
            height: 'data(size)',
            'text-wrap': 'wrap',
            'text-max-width': 'data(textMaxWidth)',
            'border-width': '0px',
            'text-outline-width': '2px',
            'text-outline-color': 'data(color)',
          }
        },
        {
          selector: 'node[degree = 0]',
          style: {
            opacity: 0.7,
            'font-size': '10px',
            'border-width': '1.5px',
            'border-color': 'data(color)',
            'border-opacity': 0.5,
          }
        },
        {
          selector: 'edge',
          style: {
            label: 'data(label)',
            'font-size': '10px',
            color: '#374151',
            'line-color': '#9ca3af',
            'target-arrow-color': '#9ca3af',
            'target-arrow-shape': 'triangle',
            'curve-style': 'bezier',
            'text-background-color': '#ffffff',
            'text-background-opacity': 0.9,
            'text-background-padding': '2px',
            width: 1.5,
          }
        },
        {
          selector: ':selected',
          style: {
            'background-color': '#1d4ed8',
            'line-color': '#1d4ed8',
            'target-arrow-color': '#1d4ed8',
            'border-width': '3px',
            'border-color': '#fff',
          }
        },
      ],
      layout: {
        name: 'cose',
        animate: false,
        randomize: true,
        nodeRepulsion: () => 12000,
        nodeOverlap: 18,
        idealEdgeLength: () => 150,
        edgeElasticity: () => 80,
        nestingFactor: 1.15,
        gravity: 0.08,
        componentSpacing: 120,
        numIter: layoutIterations,
        initialTemp: 180,
        coolingFactor: 0.95,
        minTemp: 1.0,
        nodeDimensionsIncludeLabels: true,
      },
    })

    const spreadIsolatedNodes = () => {
      const isolated = cy.nodes().filter(node => (node.data('degree') ?? 0) === 0)
      if (isolated.length === 0) return
      const goldenAngle = Math.PI * (3 - Math.sqrt(5))
      const connected = cy.nodes().filter(node => (node.data('degree') ?? 0) > 0)

      if (connected.length === 0 && containerRef.current) {
        // whole graph is isolated: keep the original compact centered spiral
        const width = Math.max(containerRef.current.clientWidth, 800)
        const height = Math.max(containerRef.current.clientHeight, 600)
        const center = { x: width / 2, y: height / 2 }
        const radius = Math.min(width, height) * 0.4
        isolated.forEach((node, i) => {
          const t = (i + 1) / isolated.length
          const r = Math.sqrt(t) * radius
          const a = i * goldenAngle
          node.position({ x: center.x + Math.cos(a) * r, y: center.y + Math.sin(a) * r })
        })
      } else {
        // anchor isolated nodes in a ring just outside the connected
        // cluster's own bounding box so they read as part of the same
        // graph instead of being flung into a separately-scaled canvas
        const bbox = connected.boundingBox()
        const center = { x: (bbox.x1 + bbox.x2) / 2, y: (bbox.y1 + bbox.y2) / 2 }
        const clusterRadius = Math.max(bbox.w, bbox.h) / 2
        const ringMargin = 90 + Math.sqrt(isolated.length) * 30
        const baseRadius = clusterRadius + ringMargin
        isolated.forEach((node, i) => {
          const t = (i + 1) / isolated.length
          const r = baseRadius + Math.sqrt(t) * 60
          const a = i * goldenAngle
          node.position({ x: center.x + Math.cos(a) * r, y: center.y + Math.sin(a) * r })
        })
      }
      cy.fit(cy.elements(), 28)
    }

    const spreadTimeout = window.setTimeout(spreadIsolatedNodes, 100)
    cy.one('layoutstop', () => {
      window.clearTimeout(spreadTimeout)
      spreadIsolatedNodes()
    })

    cy.on('tap', 'node', evt => {
      cy.elements().removeClass('highlighted dimmed')
      evt.target.addClass('highlighted')
      evt.target.neighborhood().addClass('highlighted')
      evt.target.neighborhood().edges().addClass('highlighted')
      cy.elements().not('.highlighted').addClass('dimmed')
    })

    cy.on('tap', function(evt) {
      if (evt.target === cy) cy.elements().removeClass('highlighted dimmed')
    })

    // 双击节点 → 跳转实体详情页
    cy.on('dblclick', 'node', evt => {
      const nodeData = evt.target.data()
      const nid = nodeData.entityId || nodeData.id
      if (nid) navigate(`/ontologies/${ontologyId}/entities/${nid}`)
    })

    cyRef.current = cy

    return () => {
      window.clearTimeout(spreadTimeout)
      cy.destroy()
      cyRef.current = null
    }
  }, [graphData, hideIsolated, ontologyId, navigate, i18n.language])

  if (loading) return <div className="text-gray-400 text-sm py-8 text-center">{t('graphV2.loading')}</div>

  const nodes = graphData?.nodes ?? []
  const edges = graphData?.edges ?? []

  // Count isolated nodes for toggle label
  const degreeMap = new Map<string, number>()
  for (const n of nodes) degreeMap.set(n.id, 0)
  for (const e of edges) {
    degreeMap.set(e.source, (degreeMap.get(e.source) ?? 0) + 1)
    degreeMap.set(e.target, (degreeMap.get(e.target) ?? 0) + 1)
  }
  const isolatedCount = Array.from(degreeMap.values()).filter(d => d === 0).length

  // Build legend from visible node labels
  const labelColorMap = new Map<string, string>()
  for (const n of nodes) {
    for (const l of n.labels) {
      if (!labelColorMap.has(l)) labelColorMap.set(l, nodeColor([l]))
    }
  }

  const hasData = nodes.length > 0

  return (
    <div className="space-y-4">
      {/* 状态栏 */}
      <div className="flex items-center gap-3 text-xs text-gray-500 flex-wrap">
        <span>{t('graphV2.nodes_count', { count: nodes.length })}</span>
        <span>{t('graphV2.edges_count', { count: edges.length })}</span>
        {quality && (
          <>
            <span className={`px-2 py-1 rounded-full border ${quality.quality_score >= 0.8 ? 'border-green-200 bg-green-50 text-green-700' : 'border-amber-200 bg-amber-50 text-amber-700'}`}>
              {t('graphV2.quality_score', { pct: (quality.quality_score * 100).toFixed(0) })}
            </span>
            <span>{t('graphV2.duplicate_names', { count: quality.duplicate_display_name_count })}</span>
            <span>{t('graphV2.isolated_nodes', { count: quality.isolated_node_count })}</span>
            <span>{t('graphV2.orphan_relations', { count: quality.orphan_relation_count })}</span>
          </>
        )}
        {integrations && (
          <span className={`inline-flex items-center gap-1.5 px-2 py-1 rounded-full border ${integrations.chroma.available ? 'border-green-200 bg-green-50 text-green-700' : 'border-gray-200 bg-gray-50'}`}>
            <span className={`w-1.5 h-1.5 rounded-full ${integrations.chroma.available ? 'bg-green-500' : 'bg-gray-300'}`} />
            {integrations.chroma.available ? t('graphV2.chroma_connected', { count: integrations.chroma.entity_count }) : t('graphV2.chroma_disconnected')}
          </span>
        )}
        {isolatedCount > 0 && (
          <button
            onClick={() => setHideIsolated(h => !h)}
            className="px-2 py-1 rounded border border-gray-200 bg-white hover:bg-gray-50 text-gray-600 transition-colors"
          >
            {hideIsolated ? t('graphV2.show_isolated', { count: isolatedCount }) : t('graphV2.hide_isolated', { count: isolatedCount })}
          </button>
        )}
      </div>

      {/* 图例 */}
      {labelColorMap.size > 0 && (
        <div className="flex flex-wrap gap-2">
          {Array.from(labelColorMap.entries()).map(([label, color]) => (
            <span key={label} className="flex items-center gap-1 text-xs text-gray-600 bg-white border rounded-full px-2 py-0.5">
              <span className="inline-block w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ backgroundColor: color }} />
              {label}
            </span>
          ))}
        </div>
      )}

      {/* Cytoscape 图谱画布 */}
      {hasData ? (
        <div ref={containerRef} data-testid="ontology-graph-canvas" className="border rounded-xl bg-white" style={{ height: 500 }} />
      ) : (
        <div className="border rounded-xl bg-gray-50 h-64 flex items-center justify-center">
          <p className="text-sm text-gray-400">
            {t('graphV2.no_graph_data')}
          </p>
        </div>
      )}

      {/* 语义搜索 */}
      <div className="bg-white border rounded-xl p-4">
        <p className="text-xs font-medium text-gray-600 mb-3">{t('graphV2.semantic_search')}</p>
        <OntologySearchBox ontologyId={ontologyId} />
      </div>
    </div>
  )
}
