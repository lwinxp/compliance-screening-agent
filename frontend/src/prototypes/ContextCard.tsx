import { useState } from 'react'

interface ContextCardProps {
  archetype: string
  painPoint: string
  journey: string[]
  designRationale: string
  color?: string
}

export function ContextCard({ archetype, painPoint, journey, designRationale, color = 'blue' }: ContextCardProps) {
  const [collapsed, setCollapsed] = useState(false)

  const colors: Record<string, { bg: string; border: string; text: string; accent: string }> = {
    blue: { bg: 'bg-blue-50', border: 'border-blue-200', text: 'text-blue-800', accent: 'text-blue-600' },
    amber: { bg: 'bg-amber-50', border: 'border-amber-200', text: 'text-amber-800', accent: 'text-amber-600' },
    purple: { bg: 'bg-purple-50', border: 'border-purple-200', text: 'text-purple-800', accent: 'text-purple-600' },
  }
  const c = colors[color] ?? colors.blue

  if (collapsed) {
    return (
      <button
        onClick={() => setCollapsed(false)}
        className={`w-full text-left text-xs ${c.accent} hover:underline mb-4`}
      >
        Show design context for this view
      </button>
    )
  }

  return (
    <div className={`${c.bg} ${c.border} border rounded-lg p-4 mb-6`}>
      <div className="flex justify-between items-start">
        <div>
          <div className={`text-xs font-semibold uppercase tracking-wide ${c.accent} mb-1`}>
            Designed for: {archetype}
          </div>
          <div className={`text-sm font-medium ${c.text} mb-2`}>
            "{painPoint}"
          </div>
        </div>
        <button
          onClick={() => setCollapsed(true)}
          className={`text-xs ${c.accent} hover:underline flex-shrink-0 ml-4`}
        >
          Hide
        </button>
      </div>
      <div className="grid sm:grid-cols-2 gap-3 mt-2">
        <div>
          <div className={`text-[10px] font-semibold uppercase ${c.accent} mb-1`}>User Journey</div>
          <ol className={`text-xs ${c.text} space-y-0.5 list-decimal list-inside`}>
            {journey.map((step, i) => <li key={i}>{step}</li>)}
          </ol>
        </div>
        <div>
          <div className={`text-[10px] font-semibold uppercase ${c.accent} mb-1`}>Design Rationale</div>
          <p className={`text-xs ${c.text}`}>{designRationale}</p>
        </div>
      </div>
    </div>
  )
}
