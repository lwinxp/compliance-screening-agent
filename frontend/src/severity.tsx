export const SEVERITY_LEVELS = ['critical', 'high', 'medium', 'low', 'none'] as const
export type Severity = (typeof SEVERITY_LEVELS)[number]

export const SEVERITY_CONFIG: Record<Severity, { label: string; bg: string; text: string; dot: string }> = {
  critical: { label: 'Critical', bg: 'bg-red-600', text: 'text-white', dot: 'bg-red-600' },
  high:     { label: 'High',     bg: 'bg-orange-500', text: 'text-white', dot: 'bg-orange-500' },
  medium:   { label: 'Medium',   bg: 'bg-amber-300', text: 'text-amber-900', dot: 'bg-amber-300' },
  low:      { label: 'Low',      bg: 'bg-slate-300', text: 'text-slate-700', dot: 'bg-slate-400' },
  none:     { label: 'None',     bg: 'bg-gray-50', text: 'text-gray-300', dot: 'bg-gray-200' },
}

export function SeverityLegend() {
  return (
    <div className="flex items-center gap-4 text-xs text-gray-500">
      {SEVERITY_LEVELS.filter((s) => s !== 'none').map((s) => (
        <span key={s} className="flex items-center gap-1.5">
          <span className={`w-3 h-3 rounded-sm inline-block ${SEVERITY_CONFIG[s].dot}`} />
          {SEVERITY_CONFIG[s].label}
        </span>
      ))}
      <span className="flex items-center gap-1.5">
        <span className="w-3 h-3 rounded-sm inline-block bg-gray-100 border border-gray-200" />
        No data
      </span>
    </div>
  )
}

export function SeverityBadge({ severity }: { severity: string }) {
  const config = SEVERITY_CONFIG[severity as Severity] ?? SEVERITY_CONFIG.none
  if (severity === 'none') return null
  return (
    <span className={`text-xs px-2 py-0.5 rounded font-medium inline-flex items-center leading-none ${config.bg} ${config.text}`}>
      {config.label}
    </span>
  )
}
