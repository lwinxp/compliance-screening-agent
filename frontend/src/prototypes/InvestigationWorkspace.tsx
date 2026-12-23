import { useMemo, useState } from 'react'
import type { EntityBrief, EntitySummary, NetworkGraph as NetworkGraphData } from '../types'
import { NetworkGraph } from '../components/NetworkGraph'
import { EntitySlidePanel } from '../components/EntitySlidePanel'
import { SeverityBadge } from '../severity'
import { ContextCard } from './ContextCard'

export function InvestigationWorkspace({
  entities,
  briefs,
  network,
}: {
  entities: EntitySummary[]
  briefs: EntityBrief[]
  network: NetworkGraphData
}) {
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [showEntityList, setShowEntityList] = useState(false)

  const briefMap = useMemo(() => new Map(briefs.map((b) => [b.entity_id, b])), [briefs])
  const entityMap = useMemo(() => new Map(entities.map((e) => [e.entity_id, e])), [entities])

  const selected = selectedId ? entityMap.get(selectedId) : null

  return (
    <div>
      <ContextCard
        archetype="Financial Crime Investigator"
        painPoint="I need to understand how these entities connect to each other. Show me the hidden links — shared directors, shell companies, unexpected jurisdictions."
        journey={[
          'View the network graph to see entity clusters and connections',
          'Click an entity to explore its risk profile and connections',
          'Trace ownership chains and shared intermediaries',
          'Identify hidden patterns that name-matching would miss',
        ]}
        designRationale="Graph-first layout. The network visualization is the primary view, taking most of the screen. Clicking a node opens a detail panel showing the AI-generated intelligence brief and risk data. An entity list drawer provides quick access to all entities."
        color="purple"
      />

      <div className="flex gap-0">
        <div className={`${selected ? 'w-3/5' : 'w-full'} transition-all`}>
          <NetworkGraph data={network} />
        </div>

        {selected && (
          <div className="w-2/5 max-h-[600px] overflow-y-auto">
            <EntitySlidePanel
              entity={selected}
              brief={briefMap.get(selectedId!)}
              onClose={() => setSelectedId(null)}
            />
          </div>
        )}
      </div>

      <div className="mt-4">
        <button
          onClick={() => setShowEntityList(!showEntityList)}
          className="text-sm text-gray-600 hover:text-gray-800 font-medium flex items-center gap-1"
        >
          <span className={`transition-transform ${showEntityList ? 'rotate-90' : ''}`}>&#9656;</span>
          Entity List ({entities.length} entities)
        </button>

        {showEntityList && (
          <div className="mt-2 max-h-[300px] overflow-y-auto border border-gray-200 rounded-lg">
            <table className="w-full border-collapse text-sm">
              <thead className="sticky top-0 bg-white">
                <tr className="border-b border-gray-200">
                  <th className="p-2 text-left text-xs font-medium text-gray-500">Name</th>
                  <th className="p-2 text-left text-xs font-medium text-gray-500">Risk</th>
                  <th className="p-2 text-left text-xs font-medium text-gray-500">Countries</th>
                  <th className="p-2 text-right text-xs font-medium text-gray-500">Network</th>
                </tr>
              </thead>
              <tbody>
                {entities.map((e) => (
                  <tr
                    key={e.entity_id}
                    onClick={() => setSelectedId(e.entity_id === selectedId ? null : e.entity_id)}
                    className={`border-b border-gray-100 cursor-pointer ${
                      e.entity_id === selectedId ? 'bg-purple-50' : 'hover:bg-gray-50'
                    }`}
                  >
                    <td className="p-2 font-medium text-gray-900 truncate max-w-[200px]">{e.display_name}</td>
                    <td className="p-2"><SeverityBadge severity={e.risk_level} /></td>
                    <td className="p-2 text-xs text-gray-600">{e.countries.slice(0, 3).join(', ')}</td>
                    <td className="p-2 text-right font-mono text-gray-700">{e.network_size.toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
