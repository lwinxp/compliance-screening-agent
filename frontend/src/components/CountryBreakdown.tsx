import type { SummaryStats } from '../types'

export function CountryBreakdown({ data }: { data: SummaryStats }) {
  const entries = Object.entries(data.countries)
    .sort(([, a], [, b]) => b - a)
    .slice(0, 15)
  const max = entries[0]?.[1] ?? 1

  return (
    <div className="space-y-2">
      {entries.map(([country, count]) => (
        <div key={country} className="flex items-center gap-3">
          <span className="w-10 text-sm font-mono font-semibold text-gray-700">{country}</span>
          <div className="flex-1 h-7 bg-gray-100 rounded overflow-hidden">
            <div
              className="h-full rounded bg-red-500 transition-all duration-500"
              style={{ width: `${(count / max) * 100}%`, opacity: 0.6 + (count / max) * 0.4 }}
            />
          </div>
          <span className="w-8 text-right text-sm font-mono text-gray-600">{count}</span>
        </div>
      ))}
    </div>
  )
}
