import { useEffect, useState } from 'react'

function formatTenantLabel(tid: string): string {
  const match = tid.match(/^(.+?)_(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})$/)
  if (!match) return tid
  const [, name, year, month, day, hour, minute, second] = match
  const utc = new Date(Date.UTC(+year, +month - 1, +day, +hour, +minute, +second))
  const local = utc.toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
  return `${name} — ${local}`
}

export function TenantSelector({
  current,
  onChange,
}: {
  current: string
  onChange: (tenantId: string) => void
}) {
  const [tenants, setTenants] = useState<string[]>([])

  useEffect(() => {
    fetch('/api/tenants')
      .then((r) => r.json())
      .then(setTenants)
      .catch(() => {})
  }, [current])

  const options = tenants.includes(current) ? tenants : [current, ...tenants]

  return (
    <div className="flex items-center gap-2">
      <label className="text-xs text-gray-500 font-medium">Report:</label>
      <select
        value={current}
        onChange={(e) => onChange(e.target.value)}
        className="text-sm border border-gray-300 rounded-md px-2 py-1 focus:outline-none focus:ring-1 focus:ring-blue-500"
      >
        {options.map((t) => (
          <option key={t} value={t}>{formatTenantLabel(t)}</option>
        ))}
      </select>
    </div>
  )
}
