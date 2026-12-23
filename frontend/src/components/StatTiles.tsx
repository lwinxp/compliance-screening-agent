import type { SummaryStats } from '../types'

const TILES = [
  { key: 'total_entities', label: 'Entities Screened', color: 'bg-blue-600' },
  { key: 'sanctioned_count', label: 'Sanctioned', color: 'bg-red-600' },
  { key: 'pep_count', label: 'PEP Flagged', color: 'bg-purple-600' },
  { key: 'country_count', label: 'Countries', color: 'bg-emerald-600' },
  { key: 'risk_category_count', label: 'Risk Categories', color: 'bg-orange-500' },
] as const

export function StatTiles({ data }: { data: SummaryStats }) {
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
      {TILES.map(({ key, label, color }) => (
        <div key={key} className="rounded-lg border border-gray-200 p-4">
          <div className={`text-3xl font-bold text-white ${color} rounded-md px-3 py-1 inline-block mb-2`}>
            {data[key as keyof SummaryStats] as number}
          </div>
          <div className="text-sm text-gray-500 font-medium">{label}</div>
        </div>
      ))}
    </div>
  )
}
