import type { RiskMatrix as RiskMatrixData } from '../types'
import { SEVERITY_CONFIG, SeverityLegend, type Severity } from '../severity'

const CATEGORY_LABELS: Record<string, string> = {
  sanctions: 'Sanctions',
  export_controls: 'Export Controls',
  state_ownership: 'State Owned',
  political_exposure: 'PEP',
  forced_labor: 'Forced Labor',
  adverse_media: 'Adverse Media',
  regulatory_action: 'Regulatory',
  ownership_risk: 'Ownership Risk',
}

export function RiskMatrix({ data }: { data: RiskMatrixData }) {
  return (
    <div>
      <div className="mb-4">
        <SeverityLegend />
      </div>

      <div className="overflow-x-auto">
        <table className="w-full border-collapse">
          <thead>
            <tr>
              <th className="text-left p-2 text-xs font-medium text-gray-500 sticky left-0 z-20 bg-white min-w-[120px] max-w-[180px] border-b border-gray-200 border-r border-r-gray-200">
                Entity
              </th>
              {data.categories.map((cat) => (
                <th key={cat} className="p-2 text-xs font-medium text-gray-500 text-center border-b border-gray-200 min-w-[80px]">
                  {CATEGORY_LABELS[cat] ?? cat}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.entities.map((row, i) => (
              <tr key={row.entity_id} className={i % 2 === 0 ? 'bg-white' : 'bg-gray-50/50'}>
                <td
                  className="p-2 text-sm font-medium text-gray-800 truncate max-w-[180px] sticky left-0 z-10 border-r border-gray-200"
                  style={{ backgroundColor: i % 2 === 0 ? '#ffffff' : '#f9fafb' }}
                  title={row.name}
                >
                  {row.name}
                </td>
                {data.categories.map((cat) => {
                  const severity = (row.categories[cat] ?? 'none') as Severity
                  const config = SEVERITY_CONFIG[severity] ?? SEVERITY_CONFIG.none
                  return (
                    <td key={cat} className="p-1.5 text-center" title={`${row.name}\n${CATEGORY_LABELS[cat] ?? cat}: ${config.label}`}>
                      <div className={`w-full h-7 rounded ${config.bg}`} />
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
