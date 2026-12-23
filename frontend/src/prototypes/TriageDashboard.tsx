import { useMemo, useState } from 'react'
import type { EntityBrief, EntitySummary, SummaryStats } from '../types'
import { SeverityBadge } from '../severity'
import { EntitySlidePanel } from '../components/EntitySlidePanel'
import { ContextCard } from './ContextCard'

const ACTION_STYLE: Record<string, string> = {
  REJECT: 'bg-red-600 text-white',
  INVESTIGATE: 'bg-amber-500 text-white',
  MONITOR: 'bg-blue-500 text-white',
}

type FilterAction = 'all' | 'REJECT' | 'INVESTIGATE' | 'MONITOR' | 'UNREVIEWED'

export function TriageDashboard({
  entities,
  briefs,
  summary,
}: {
  entities: EntitySummary[]
  briefs: EntityBrief[]
  summary: SummaryStats | null
}) {
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [filterAction, setFilterAction] = useState<FilterAction>('all')

  const briefMap = useMemo(() => new Map(briefs.map((b) => [b.entity_id, b])), [briefs])

  const enriched = useMemo(() =>
    entities.map((e) => ({ entity: e, brief: briefMap.get(e.entity_id) })),
    [entities, briefMap],
  )

  const filtered = useMemo(() => {
    if (filterAction === 'all') return enriched
    if (filterAction === 'UNREVIEWED') return enriched.filter((e) => !e.brief)
    return enriched.filter((e) => e.brief?.action === filterAction)
  }, [enriched, filterAction])

  const counts = useMemo(() => {
    const c = { REJECT: 0, INVESTIGATE: 0, MONITOR: 0, UNREVIEWED: 0 }
    enriched.forEach(({ brief }) => {
      if (!brief) c.UNREVIEWED++
      else if (brief.action in c) (c as any)[brief.action]++
    })
    return c
  }, [enriched])

  const selected = selectedId ? enriched.find((e) => e.entity.entity_id === selectedId) : null

  return (
    <div>
      <ContextCard
        archetype="Compliance Analyst"
        painPoint="I have 50 entities to screen and need a clear action for each — REJECT, INVESTIGATE, or MONITOR. I don't have time to read paragraphs."
        journey={[
          'Upload entity list (CSV/XLSX)',
          'See action recommendation for each entity at a glance',
          'Click flagged entities to review AI analysis',
          'Export triage results for records',
        ]}
        designRationale="Table-first layout with color-coded action badges. Every entity is visible with its recommended action. Click any row for the AI-generated intelligence brief in a side panel. Filter to focus on REJECT or INVESTIGATE entities only."
        color="blue"
      />

      <div className="flex flex-wrap items-center gap-3 mb-4 p-3 bg-gray-50 rounded-lg">
        <span className="text-sm text-gray-600 font-medium">{summary?.total_entities ?? entities.length} entities:</span>
        {(['all', 'REJECT', 'INVESTIGATE', 'MONITOR', 'UNREVIEWED'] as const).map((action) => {
          const count = action === 'all' ? enriched.length : counts[action]
          const isActive = filterAction === action
          const colors: Record<string, string> = {
            all: isActive ? 'bg-gray-800 text-white' : 'bg-white text-gray-700 border-gray-300',
            REJECT: isActive ? 'bg-red-600 text-white' : 'bg-white text-red-700 border-red-300',
            INVESTIGATE: isActive ? 'bg-amber-500 text-white' : 'bg-white text-amber-700 border-amber-300',
            MONITOR: isActive ? 'bg-blue-500 text-white' : 'bg-white text-blue-700 border-blue-300',
            UNREVIEWED: isActive ? 'bg-gray-500 text-white' : 'bg-white text-gray-600 border-gray-300',
          }
          return (
            <button
              key={action}
              onClick={() => setFilterAction(action)}
              className={`text-xs px-3 py-1.5 rounded-md border font-medium transition-colors ${colors[action]}`}
            >
              {action === 'all' ? 'All' : action} ({count})
            </button>
          )
        })}
      </div>

      <div className={`flex ${selected ? 'gap-0' : ''}`}>
        <div className={`${selected ? 'w-3/5' : 'w-full'} overflow-x-auto transition-all`}>
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-gray-200">
                <th className="p-2 text-left text-xs font-medium text-gray-500 sticky left-0 z-10 bg-white">Name</th>
                <th className="p-2 text-left text-xs font-medium text-gray-500">Action</th>
                <th className="p-2 text-left text-xs font-medium text-gray-500">Risk</th>
                <th className="p-2 text-left text-xs font-medium text-gray-500">Countries</th>
                <th className="p-2 text-right text-xs font-medium text-gray-500">Tags</th>
                <th className="p-2 text-right text-xs font-medium text-gray-500">Network</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map(({ entity: e, brief: b }) => (
                <tr
                  key={e.entity_id}
                  onClick={() => setSelectedId(e.entity_id === selectedId ? null : e.entity_id)}
                  className={`border-b border-gray-100 cursor-pointer transition-colors ${
                    e.entity_id === selectedId ? 'bg-blue-50' : 'hover:bg-gray-50'
                  }`}
                >
                  <td className="p-2 font-medium text-gray-900 max-w-[200px] truncate sticky left-0 z-10 bg-inherit" title={e.display_name}>
                    {e.display_name}
                  </td>
                  <td className="p-2">
                    {b ? (
                      <span className={`text-xs px-2 py-0.5 rounded font-medium ${ACTION_STYLE[b.action] ?? 'bg-gray-500 text-white'}`}>
                        {b.action}
                      </span>
                    ) : (
                      <span className="text-xs text-gray-400">—</span>
                    )}
                  </td>
                  <td className="p-2"><SeverityBadge severity={e.risk_level} /></td>
                  <td className="p-2 text-xs text-gray-600">{e.countries.slice(0, 3).join(', ')}</td>
                  <td className="p-2 text-right font-mono text-gray-700">{e.risk_count}</td>
                  <td className="p-2 text-right font-mono text-gray-700">{e.network_size.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {selected && (
          <div className="w-2/5 border-l border-gray-200 max-h-[80vh] overflow-y-auto">
            <EntitySlidePanel
              entity={selected.entity}
              brief={selected.brief}
              onClose={() => setSelectedId(null)}
            />
          </div>
        )}
      </div>
    </div>
  )
}
