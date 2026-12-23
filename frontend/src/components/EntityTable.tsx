import { useState } from 'react'
import type { EntitySummary } from '../types'
import { SeverityBadge } from '../severity'

type SortKey = keyof EntitySummary
type SortDir = 'asc' | 'desc'


export function EntityTable({ entities }: { entities: EntitySummary[] }) {
  const [sortKey, setSortKey] = useState<SortKey>('risk_count')
  const [sortDir, setSortDir] = useState<SortDir>('desc')

  const sorted = [...entities].sort((a, b) => {
    const av = a[sortKey]
    const bv = b[sortKey]
    if (av == null && bv == null) return 0
    if (av == null) return 1
    if (bv == null) return -1
    const cmp = av < bv ? -1 : av > bv ? 1 : 0
    return sortDir === 'asc' ? cmp : -cmp
  })

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir(sortDir === 'asc' ? 'desc' : 'asc')
    } else {
      setSortKey(key)
      setSortDir('desc')
    }
  }

  const TH = ({ k, label }: { k: SortKey; label: string }) => (
    <th
      className="p-2 text-left text-xs font-medium text-gray-500 cursor-pointer hover:text-gray-800 select-none"
      onClick={() => toggleSort(k)}
    >
      {label} {sortKey === k ? (sortDir === 'asc' ? '↑' : '↓') : ''}
    </th>
  )

  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr className="border-b border-gray-200">
            <th
              className="p-2 text-left text-xs font-medium text-gray-500 cursor-pointer hover:text-gray-800 select-none sticky left-0 z-20 bg-white min-w-[120px] max-w-[180px] border-r border-gray-200"
              onClick={() => toggleSort('display_name')}
            >
              Name {sortKey === 'display_name' ? (sortDir === 'asc' ? '↑' : '↓') : ''}
            </th>
            <TH k="type" label="Type" />
            <th className="p-2 text-left text-xs font-medium text-gray-500">Countries</th>
            <TH k="sanctioned" label="Sanctioned" />
            <TH k="pep" label="PEP" />
            <th className="p-2 text-left text-xs font-medium text-gray-500 cursor-pointer hover:text-gray-800 select-none" onClick={() => toggleSort('opensanctions_match')} title="OpenSanctions independent cross-reference">
              OpenSanctions {sortKey === 'opensanctions_match' ? (sortDir === 'asc' ? '↑' : '↓') : ''}
            </th>
            <TH k="risk_level" label="Risk" />
            <TH k="risk_count" label="Tags" />
            <TH k="network_size" label="Network" />
            <TH k="status" label="Status" />
          </tr>
        </thead>
        <tbody>
          {sorted.map((e) => (
            e.resolution_error ? (
              <tr key={e.entity_id} className="border-b border-gray-100 bg-amber-50/50">
                <td
                  className="p-2 font-medium text-gray-900 max-w-[180px] truncate sticky left-0 z-10 border-r border-gray-200 bg-amber-50/50"
                  title={e.display_name}
                >
                  {e.display_name}
                </td>
                <td colSpan={9} className="p-2 text-xs text-amber-700">
                  <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 font-medium mr-2">Not found</span>
                  {e.resolution_error}
                </td>
              </tr>
            ) : (
              <tr key={e.entity_id} className="border-b border-gray-100 hover:bg-gray-50 group">
                <td
                  className="p-2 font-medium text-gray-900 max-w-[180px] truncate sticky left-0 z-10 border-r border-gray-200 bg-white group-hover:bg-gray-50"
                  title={e.display_name}
                >
                  {e.display_name}
                </td>
                <td className="p-2 text-gray-600">{e.type}</td>
                <td className="p-2 text-gray-600 text-xs">{e.countries.slice(0, 3).join(', ')}{e.countries.length > 3 ? ` +${e.countries.length - 3}` : ''}</td>
                <td className="p-2">
                  {e.sanctioned ? (
                    <span className="text-xs px-1.5 py-0.5 rounded bg-red-100 text-red-700 font-medium">Yes</span>
                  ) : (
                    <span className="text-xs text-gray-400">No</span>
                  )}
                </td>
                <td className="p-2">
                  {e.pep ? (
                    <span className="text-xs px-1.5 py-0.5 rounded bg-purple-100 text-purple-700 font-medium">Yes</span>
                  ) : (
                    <span className="text-xs text-gray-400">No</span>
                  )}
                </td>
                <td className="p-2">
                  {e.opensanctions_match ? (
                    <span className="text-xs px-1.5 py-0.5 rounded bg-red-50 text-red-700 font-medium border border-red-200" title={`Confirmed in ${e.opensanctions_datasets.length} datasets: ${e.opensanctions_datasets.slice(0, 5).join(', ')}`}>{e.opensanctions_datasets.length} lists</span>
                  ) : (
                    <span className="text-xs text-gray-300">-</span>
                  )}
                </td>
                <td className="p-2">
                  <SeverityBadge severity={e.risk_level} />
                </td>
                <td className="p-2 text-right font-mono text-gray-700">{e.risk_count}</td>
                <td className="p-2 text-right font-mono text-gray-700">{e.network_size.toLocaleString()}</td>
                <td className="p-2 text-gray-600">{e.status ?? '-'}</td>
              </tr>
            )
          ))}
        </tbody>
      </table>
    </div>
  )
}
