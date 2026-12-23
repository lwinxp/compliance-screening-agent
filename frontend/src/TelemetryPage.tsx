import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchTraces, fetchPipelineStats, fetchPipelineErrors, fetchPipelineTimeline, fetchTenants, fetchSummary, fetchAgentStatus } from './api'
import type { Trace, TracesSummary, PipelineStats, PipelineError, PipelineStep, SummaryStats } from './types'

function formatTenantLabel(tid: string): string {
  const match = tid.match(/^(.+?)_(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})$/)
  if (!match) return tid
  const [, name, year, month, day, hour, minute, second] = match
  const utc = new Date(Date.UTC(+year, +month - 1, +day, +hour, +minute, +second))
  const local = utc.toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
  return `${name} — ${local}`
}

const HAIKU_INPUT_PRICE = 0.10 / 1_000_000
const HAIKU_OUTPUT_PRICE = 0.50 / 1_000_000

const STEP_CONFIG: Record<string, { label: string; color: string }> = {
  resolution: { label: 'Resolve Entities', color: 'bg-blue-500' },
  entity: { label: 'Fetch Profiles', color: 'bg-blue-400' },
  traversal: { label: 'Network Traversal', color: 'bg-sky-500' },
  watchlist: { label: 'Watchlist Scan', color: 'bg-sky-400' },
  opensanctions: { label: 'OpenSanctions', color: 'bg-orange-500' },
}

// [ADR-6.5] Observability — SQLite traces + custom telemetry dashboard with live streaming
export function TelemetryPage() {
  const [tenantId, setTenantId] = useState<string | null>(null)
  const [tenants, setTenants] = useState<string[]>([])
  const [traces, setTraces] = useState<Trace[]>([])
  const [tracesSummary, setTracesSummary] = useState<TracesSummary | null>(null)
  const [pipelineStats, setPipelineStats] = useState<PipelineStats | null>(null)
  const [pipelineErrors, setPipelineErrors] = useState<PipelineError[]>([])
  const [pipelineTimeline, setPipelineTimeline] = useState<PipelineStep[]>([])
  const [summary, setSummary] = useState<SummaryStats | null>(null)
  const [agentLive, setAgentLive] = useState(false)
  const livePollRef = useRef<ReturnType<typeof setInterval> | undefined>(undefined)

  useEffect(() => {
    fetchTenants().then((t) => {
      setTenants(t)
      if (t.length > 0) setTenantId(t[0])
    }).catch(() => {})
  }, [])

  const loadData = useCallback((tid: string) => {
    fetchTraces(tid).then((r) => {
      setTraces(r.traces)
      setTracesSummary(r.summary)
    }).catch(() => {})
    fetchPipelineStats(tid).then(setPipelineStats).catch(() => {})
    fetchPipelineErrors(tid).then((r) => setPipelineErrors(r.errors)).catch(() => setPipelineErrors([]))
    fetchPipelineTimeline(tid).then((r) => setPipelineTimeline(r.steps)).catch(() => setPipelineTimeline([]))
    fetchSummary(tid).then(setSummary).catch(() => setSummary(null))
  }, [])

  useEffect(() => {
    if (tenantId) loadData(tenantId)
  }, [tenantId, loadData])

  useEffect(() => {
    if (!tenantId) return
    if (livePollRef.current) clearInterval(livePollRef.current)
    livePollRef.current = setInterval(async () => {
      try {
        const s = await fetchAgentStatus(tenantId)
        const isRunning = s.status === 'running'
        setAgentLive(isRunning)
        if (isRunning) {
          const r = await fetchTraces(tenantId)
          setTraces(r.traces)
          setTracesSummary(r.summary)
        } else if (agentLive) {
          loadData(tenantId)
          setAgentLive(false)
        }
      } catch { /* ignore */ }
    }, 2000)
    return () => { if (livePollRef.current) clearInterval(livePollRef.current) }
  }, [tenantId, agentLive, loadData])

  const totalInputTokens = traces.reduce((s, t) => s + (t.tokens_in || 0), 0)
  const totalOutputTokens = traces.reduce((s, t) => s + (t.tokens_out || 0), 0)
  const totalTokens = totalInputTokens + totalOutputTokens
  const estimatedCost = totalInputTokens * HAIKU_INPUT_PRICE + totalOutputTokens * HAIKU_OUTPUT_PRICE
  const cacheHitRate = tracesSummary && tracesSummary.total_steps > 0
    ? Math.round((tracesSummary.cache_hits / tracesSummary.total_steps) * 100)
    : 0
  const totalPipelineCalls = pipelineStats?.total ?? 0
  const maxEndpointCount = pipelineStats
    ? Math.max(...Object.values(pipelineStats.endpoints), 1)
    : 1

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="border-b border-gray-200 bg-white px-8 py-5">
        <div className="max-w-5xl mx-auto flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold text-gray-900">Pipeline Telemetry</h1>
            <p className="text-xs text-gray-500 mt-0.5">
              Observability for data-provider, OpenSanctions, and AI agent calls
            </p>
          </div>
          <div className="flex items-center gap-3">
            <select
              className="text-xs border border-gray-300 rounded px-2 py-1.5 bg-white"
              value={tenantId ?? ''}
              onChange={(e) => setTenantId(e.target.value)}
            >
              {tenants.map((t) => (
                <option key={t} value={t}>{formatTenantLabel(t)}</option>
              ))}
            </select>
            <a href="/" className="text-xs text-blue-600 hover:text-blue-800">← Back to app</a>
          </div>
        </div>
      </header>

      <main className="max-w-5xl mx-auto px-8 py-6 space-y-6">
        {/* Summary tiles */}
        <div className="grid grid-cols-2 md:grid-cols-6 gap-4">
          <Tile label="Provider API Calls" value={totalPipelineCalls - (pipelineStats?.opensanctions ?? 0)} color="blue" />
          <Tile label="OpenSanctions Calls" value={pipelineStats?.opensanctions ?? 0} color="orange" />
          <Tile label="AI Tokens Used" value={totalTokens.toLocaleString()} color="purple" />
          <Tile label="Estimated AI Cost" value={`$${estimatedCost.toFixed(4)}`} color="green" />
          <Tile label="AI Cache Hit Rate" value={`${cacheHitRate}%`} color="gray" />
          <Tile label="Pipeline Errors" value={pipelineErrors.length} color={pipelineErrors.length > 0 ? 'red' : 'gray'} />
        </div>

        {/* Entity counts */}
        {summary && (
          <div className="text-xs text-gray-500 bg-white rounded-lg border border-gray-200 px-4 py-3">
            {summary.total_entities} entities screened · {summary.sanctioned_count} sanctioned · {summary.opensanctions_verified} OpenSanctions-confirmed · {summary.country_count} countries
          </div>
        )}

        {/* Pipeline Timeline */}
        {pipelineTimeline.length > 0 && (
          <section className="bg-white rounded-lg border border-gray-200 p-5">
            <h2 className="text-sm font-semibold text-gray-800 mb-4">Pipeline Timeline</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-xs border-collapse">
                <thead>
                  <tr className="border-b border-gray-200 text-gray-500">
                    <th className="p-2 text-left font-medium">Step</th>
                    <th className="p-2 text-left font-medium">Started</th>
                    <th className="p-2 text-left font-medium">Completed</th>
                    <th className="p-2 text-right font-medium">Duration</th>
                    <th className="p-2 text-left font-medium w-1/3"></th>
                  </tr>
                </thead>
                <tbody>
                  {(() => {
                    const maxDuration = Math.max(...pipelineTimeline.map(s => {
                      if (!s.started_at || !s.completed_at) return 0
                      return new Date(s.completed_at + 'Z').getTime() - new Date(s.started_at + 'Z').getTime()
                    }), 1)
                    const totalDuration = pipelineTimeline.reduce((sum, s) => {
                      if (!s.started_at || !s.completed_at) return sum
                      return sum + (new Date(s.completed_at + 'Z').getTime() - new Date(s.started_at + 'Z').getTime())
                    }, 0)
                    const STEP_LABELS: Record<string, string> = {
                      resolve: 'Resolve Entities', profiles: 'Fetch Profiles', traversals: 'Network Traversal',
                      watchlists: 'Watchlist Scan', opensanctions: 'OpenSanctions', ai_briefs: 'AI Briefs (top 5)',
                      ai_extended: 'Extended AI (all)',
                    }
                    const STEP_COLORS: Record<string, string> = {
                      resolve: 'bg-blue-500', profiles: 'bg-blue-400', traversals: 'bg-sky-500',
                      watchlists: 'bg-sky-400', opensanctions: 'bg-orange-500', ai_briefs: 'bg-purple-500',
                      ai_extended: 'bg-purple-400',
                    }
                    const fmtTime = (utc: string) => new Date(utc + 'Z').toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit' })
                    const fmtDur = (ms: number) => ms >= 60000 ? `${Math.floor(ms / 60000)}m ${Math.round((ms % 60000) / 1000)}s` : `${Math.round(ms / 1000)}s`
                    return (<>
                      {pipelineTimeline.map((s) => {
                        const dur = s.started_at && s.completed_at ? new Date(s.completed_at + 'Z').getTime() - new Date(s.started_at + 'Z').getTime() : 0
                        const pct = maxDuration > 0 ? Math.round((dur / maxDuration) * 100) : 0
                        return (
                          <tr key={s.step} className="border-b border-gray-50">
                            <td className="p-2 font-medium text-gray-700">{STEP_LABELS[s.step] || s.step}</td>
                            <td className="p-2 font-mono text-gray-600">{s.started_at ? fmtTime(s.started_at) : '-'}</td>
                            <td className="p-2 font-mono text-gray-600">{s.completed_at ? fmtTime(s.completed_at) : <span className="text-amber-500">running...</span>}</td>
                            <td className="p-2 text-right font-mono text-gray-700">{dur > 0 ? fmtDur(dur) : '-'}</td>
                            <td className="p-2">
                              <div className="h-3 bg-gray-100 rounded-full overflow-hidden">
                                <div className={`h-full rounded-full ${STEP_COLORS[s.step] || 'bg-gray-400'}`} style={{ width: `${Math.max(pct, 2)}%` }} />
                              </div>
                            </td>
                          </tr>
                        )
                      })}
                      <tr className="border-t border-gray-200 font-medium">
                        <td className="p-2 text-gray-800">Total</td>
                        <td className="p-2"></td>
                        <td className="p-2"></td>
                        <td className="p-2 text-right font-mono text-gray-800">{fmtDur(totalDuration)}</td>
                        <td className="p-2"></td>
                      </tr>
                    </>)
                  })()}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* Pipeline steps */}
        {pipelineStats && (
          <section className="bg-white rounded-lg border border-gray-200 p-5">
            <h2 className="text-sm font-semibold text-gray-800 mb-4">Phase 1: Data Collection Pipeline</h2>
            <div className="space-y-3">
              {Object.entries(STEP_CONFIG).map(([key, cfg]) => {
                const count = pipelineStats.endpoints[key] ?? 0
                const pct = maxEndpointCount > 0 ? Math.round((count / maxEndpointCount) * 100) : 0
                return (
                  <div key={key} className="flex items-center gap-3">
                    <div className="w-36 text-xs text-gray-600 text-right flex-shrink-0">{cfg.label}</div>
                    <div className="flex-1 h-5 bg-gray-100 rounded-full overflow-hidden">
                      <div
                        className={`h-full ${cfg.color} rounded-full transition-all duration-500`}
                        style={{ width: `${Math.max(pct, 2)}%` }}
                      />
                    </div>
                    <div className="w-16 text-xs text-gray-700 font-mono text-right">{count} calls</div>
                    <div className="w-14 text-[10px] text-gray-400">cached</div>
                  </div>
                )
              })}
            </div>
            <div className="mt-3 pt-3 border-t border-gray-100 text-xs text-gray-400">
              Total: {totalPipelineCalls} cached API responses · All served from SQLite with 7-day TTL
            </div>
          </section>
        )}

        {/* Pipeline Errors */}
        {pipelineErrors.length > 0 && (
          <section className="bg-white rounded-lg border border-red-200 p-5">
            <h2 className="text-sm font-semibold text-red-800 mb-1">Pipeline Errors</h2>
            <p className="text-xs text-red-400 mb-4">
              {pipelineErrors.length} error{pipelineErrors.length !== 1 ? 's' : ''} recorded for this file. Errors are persisted and queryable.
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-xs border-collapse">
                <thead>
                  <tr className="border-b border-red-100 text-red-600">
                    <th className="p-2 text-left font-medium">Step</th>
                    <th className="p-2 text-left font-medium">Entity</th>
                    <th className="p-2 text-left font-medium">Error</th>
                  </tr>
                </thead>
                <tbody>
                  {pipelineErrors.map((e, i) => (
                    <tr key={i} className="border-b border-red-50 text-red-700">
                      <td className="p-2">
                        <span className="px-1.5 py-0.5 rounded bg-red-100 text-red-800 font-medium text-[10px]">
                          {e.error.step || e.endpoint}
                        </span>
                      </td>
                      <td className="p-2 font-mono max-w-[150px] truncate" title={e.entity_id ?? e.error.name ?? ''}>
                        {e.error.name || (e.entity_id ?? '').slice(0, 16) || '-'}
                      </td>
                      <td className="p-2">{e.error.error || e.error.reason || 'Unknown error'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* AI Agent Traces */}
        {traces.length > 0 && (
          <section className="bg-white rounded-lg border border-gray-200 p-5">
            <div className="flex items-center gap-2 mb-1">
              <h2 className="text-sm font-semibold text-gray-800">Phase 2: AI Agent Traces</h2>
              {agentLive && (
                <span className="flex items-center gap-1 text-[10px] text-purple-600 font-medium">
                  <span className="w-2 h-2 rounded-full bg-purple-500 animate-pulse" />
                  LIVE
                </span>
              )}
            </div>
            <p className="text-xs text-gray-400 mb-4">
              Each row is one LLM call. {agentLive ? 'Updating in real-time as briefs generate.' : 'Cache hits cost $0 and return instantly.'}
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-xs border-collapse">
                <thead>
                  <tr className="border-b border-gray-200 text-gray-500">
                    <th className="p-2 text-left font-medium">Step</th>
                    <th className="p-2 text-left font-medium">Entity</th>
                    <th className="p-2 text-left font-medium">Model</th>
                    <th className="p-2 text-right font-medium">Tokens</th>
                    <th className="p-2 text-right font-medium">Latency</th>
                    <th className="p-2 text-right font-medium">Cost</th>
                    <th className="p-2 text-center font-medium">Cache</th>
                    <th className="p-2 text-left font-medium">Time</th>
                  </tr>
                </thead>
                <tbody>
                  {traces.map((t, i) => {
                    const tokens = (t.tokens_in || 0) + (t.tokens_out || 0)
                    const cost = (t.tokens_in || 0) * HAIKU_INPUT_PRICE + (t.tokens_out || 0) * HAIKU_OUTPUT_PRICE
                    return (
                      <tr
                        key={i}
                        className={`border-b border-gray-50 ${t.cache_hit ? 'text-gray-400' : t.error ? 'text-red-600 bg-red-50' : 'text-gray-700'}`}
                      >
                        <td className="p-2">
                          <span className={`inline-block w-2 h-2 rounded-full mr-1.5 ${t.step === 'brief' ? 'bg-purple-500' : 'bg-indigo-500'}`} />
                          {t.step}
                        </td>
                        <td className="p-2 max-w-[150px] truncate" title={t.entity_id ?? ''}>{(t.entity_id ?? '').slice(0, 12) || '-'}</td>
                        <td className="p-2 font-mono">{(t.model ?? '').split('/').pop() || '-'}</td>
                        <td className="p-2 text-right font-mono">{t.cache_hit ? '-' : tokens.toLocaleString()}</td>
                        <td className="p-2 text-right font-mono">{t.cache_hit ? '-' : `${(t.latency_ms / 1000).toFixed(1)}s`}</td>
                        <td className="p-2 text-right font-mono">{t.cache_hit ? '$0' : `$${cost.toFixed(4)}`}</td>
                        <td className="p-2 text-center">
                          {t.cache_hit ? (
                            <span className="text-green-600 font-medium">HIT</span>
                          ) : (
                            <span className="text-amber-600 font-medium">MISS</span>
                          )}
                        </td>
                        <td className="p-2 text-gray-400">{t.created_at?.slice(11, 19)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* Cost breakdown */}
        {traces.length > 0 && (
          <section className="bg-white rounded-lg border border-gray-200 p-5">
            <h2 className="text-sm font-semibold text-gray-800 mb-4">Cost Breakdown</h2>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
              <div>
                <div className="text-gray-500 text-xs">Input tokens</div>
                <div className="font-mono text-gray-900">{totalInputTokens.toLocaleString()}</div>
                <div className="text-[10px] text-gray-400">${(totalInputTokens * HAIKU_INPUT_PRICE).toFixed(4)} @ $0.10/M</div>
              </div>
              <div>
                <div className="text-gray-500 text-xs">Output tokens</div>
                <div className="font-mono text-gray-900">{totalOutputTokens.toLocaleString()}</div>
                <div className="text-[10px] text-gray-400">${(totalOutputTokens * HAIKU_OUTPUT_PRICE).toFixed(4)} @ $0.50/M</div>
              </div>
              <div>
                <div className="text-gray-500 text-xs">Total cost</div>
                <div className="font-mono text-gray-900 text-lg">${estimatedCost.toFixed(4)}</div>
                <div className="text-[10px] text-gray-400">Claude Haiku 5.5 via OpenRouter</div>
              </div>
              <div>
                <div className="text-gray-500 text-xs">Cache savings</div>
                <div className="font-mono text-gray-900">{tracesSummary?.cache_hits ?? 0} hits</div>
                <div className="text-[10px] text-gray-400">
                  {tracesSummary && tracesSummary.cache_hits > 0
                    ? `~$${(tracesSummary.cache_hits * estimatedCost / Math.max(tracesSummary.cache_misses, 1)).toFixed(4)} saved`
                    : 'No cache hits yet'}
                </div>
              </div>
            </div>
            <div className="mt-4 pt-3 border-t border-gray-100 text-xs text-gray-400">
              AI cache is prompt-hash versioned — changing the model or prompt auto-invalidates. Same inputs = permanent cache hit = $0.
              Provider API cache uses a 7-day TTL. All data persists in SQLite ({totalPipelineCalls} entries).
            </div>
          </section>
        )}

        {traces.length === 0 && !pipelineStats && (
          <div className="text-center py-16 text-gray-400">
            <p className="text-sm">No telemetry data for this tenant.</p>
            <p className="text-xs mt-1">Upload a file and run the pipeline to generate traces.</p>
          </div>
        )}
      </main>
    </div>
  )
}

function Tile({ label, value, color }: { label: string; value: string | number; color: string }) {
  const colors: Record<string, string> = {
    blue: 'bg-blue-50 text-blue-700 border-blue-200',
    orange: 'bg-orange-50 text-orange-700 border-orange-200',
    purple: 'bg-purple-50 text-purple-700 border-purple-200',
    green: 'bg-green-50 text-green-700 border-green-200',
    red: 'bg-red-50 text-red-700 border-red-200',
    gray: 'bg-gray-50 text-gray-700 border-gray-200',
  }
  return (
    <div className={`rounded-lg border p-4 ${colors[color] ?? colors.gray}`}>
      <div className="text-[10px] uppercase font-medium opacity-70">{label}</div>
      <div className="text-xl font-bold mt-1">{value}</div>
    </div>
  )
}
