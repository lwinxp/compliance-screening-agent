import { useEffect, useState } from 'react'
import type { EntityBrief, SummaryStats } from '../types'
import { ContextCard } from './ContextCard'

interface PreviewData {
  columns: string[]
  rows: Record<string, string>[]
  total: number
}

export function BatchExport({
  tenantId,
  summary,
  briefs,
  agentRunning,
  pipelineRunning,
  extAgentRunning = false,
  extAgentStep = '',
  extAgentDone = false,
  onExtendedAI,
}: {
  tenantId: string | null
  summary: SummaryStats | null
  briefs: EntityBrief[]
  agentRunning: boolean
  pipelineRunning: boolean
  extAgentRunning?: boolean
  extAgentStep?: string
  extAgentDone?: boolean
  onExtendedAI: () => void
}) {
  const [preview, setPreview] = useState<PreviewData | null>(null)

  useEffect(() => {
    if (tenantId && summary) {
      fetch(`/api/export/preview?tenant_id=${encodeURIComponent(tenantId)}&limit=5`)
        .then((r) => r.json())
        .then(setPreview)
        .catch(() => setPreview(null))
    } else {
      setPreview(null)
    }
  }, [tenantId, summary, briefs.length])

  const phase1Done = summary !== null
  const phase2Done = briefs.length > 0 && !agentRunning
  const downloadReady = phase2Done
  const estimatedPhase2Time = '~1-2 min'
  const estimatedTokens = '~6K tokens (~$0.003)'

  return (
    <div className="max-w-3xl mx-auto">
      <ContextCard
        archetype="Batch Operations / Back-Office Analyst"
        painPoint="I need to screen hundreds of entities as part of a larger workflow. Give me my file back with risk data added so I can drop it into our existing compliance systems."
        journey={[
          'Upload entity list using the file upload area above',
          'System screens all entities against registry, ownership and sanctions data',
          'Optionally: AI generates risk assessments per entity (~1-2 min, ~$0.003)',
          'Download enriched file with 30+ new columns of risk intelligence',
        ]}
        designRationale="File-in, file-out. The enriched CSV adds provider risk data, OpenSanctions cross-references, sanctions status, network metrics, identifiers, and AI assessments directly to the original file. Compatible with Excel, compliance tools, and ERP imports. All results cached — re-download costs nothing."
        color="blue"
      />

      <div className="space-y-6">
        {/* Step 1: Data Collection */}
        <div className="border border-gray-200 rounded-lg p-6">
          <div className="flex items-center gap-3 mb-4">
            <div className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-bold ${
              phase1Done ? 'bg-green-100 text-green-700' : pipelineRunning ? 'bg-blue-600 text-white' : 'bg-gray-100 text-gray-400'
            }`}>
              {phase1Done ? '✓' : '1'}
            </div>
            <h3 className="font-semibold text-gray-900">Entity Screening</h3>
            {phase1Done && (
              <span className="text-xs text-green-600 font-medium">
                {summary.total_entities} entities · {summary.sanctioned_count} sanctioned · {summary.country_count} countries
              </span>
            )}
          </div>

          <div className="w-full h-2 bg-gray-100 rounded-full overflow-hidden">
            <div className={`h-full rounded-full transition-all duration-500 ${
              phase1Done ? 'bg-green-500 w-full' : pipelineRunning ? 'bg-blue-500 w-1/2 animate-pulse' : 'bg-gray-200 w-0'
            }`} />
          </div>

          {!phase1Done && !pipelineRunning && (
            <p className="text-xs text-gray-400 mt-2">Upload a file above to begin screening.</p>
          )}
        </div>

        {/* Step 2: AI Analysis (optional) */}
        <div className={`border rounded-lg p-6 ${phase2Done ? 'border-gray-200' : 'border-dashed border-gray-300'}`}>
          <div className="flex items-center gap-3 mb-3">
            <div className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-bold ${
              phase2Done ? 'bg-green-100 text-green-700' : agentRunning ? 'bg-purple-600 text-white' : 'bg-gray-100 text-gray-400'
            }`}>
              {phase2Done ? '✓' : '2'}
            </div>
            <div>
              <h3 className="font-semibold text-gray-900">AI Risk Analysis <span className="text-xs font-normal text-gray-400">(optional)</span></h3>
              <p className="text-xs text-gray-500">Adds ai_action, ai_narrative, ai_key_findings columns to the export</p>
            </div>
          </div>

          {phase2Done ? (
            <div className="flex items-center gap-2 text-sm text-green-700">
              <span className="font-medium">{briefs.length} AI briefs generated</span>
              <span className="text-xs text-gray-400">— included in download</span>
            </div>
          ) : agentRunning ? (
            <div>
              <div className="w-full h-2 bg-gray-100 rounded-full overflow-hidden mb-2">
                <div className="h-full bg-purple-500 w-1/2 rounded-full animate-pulse" />
              </div>
              <div className="flex items-center gap-1.5 text-xs text-purple-600">
                <div className="animate-spin w-3 h-3 border-2 border-purple-300 border-t-purple-600 rounded-full" />
                Generating AI briefs...
              </div>
            </div>
          ) : phase1Done ? (
            <p className="text-xs text-gray-500">
              AI analysis starts automatically after screening. Estimated: {estimatedPhase2Time}, {estimatedTokens}. Download available after analysis completes.
            </p>
          ) : (
            <p className="text-xs text-gray-400">Available after screening completes.</p>
          )}
        </div>

        {/* Step 3: Download — only shown after AI analysis completes */}
        {downloadReady ? (
          <div className="border border-gray-200 rounded-lg p-6">
            <div className="flex items-center gap-3 mb-4">
              <div className="w-8 h-8 rounded-full flex items-center justify-center text-sm font-bold bg-green-600 text-white">
                ✓
              </div>
              <h3 className="font-semibold text-gray-900">Download Enriched File</h3>
            </div>

            <div>
              <div className="flex items-center justify-between mb-4">
                <div className="text-sm text-gray-600">
                  <span className="font-medium text-green-700">{summary!.total_entities} entities enriched</span>
                  <span className="text-gray-400 mx-1">·</span>
                  <span className="text-gray-500">37 columns</span>
                  {briefs.length > 0 && (
                    <>
                      <span className="text-gray-400 mx-1">·</span>
                      <span className="text-purple-600">{briefs.length} AI briefs</span>
                    </>
                  )}
                </div>
                <button
                  onClick={() => {
                    if (!tenantId) return
                    const ext = extAgentDone ? '&extended=true' : ''
                    window.open(`/api/export/csv?tenant_id=${encodeURIComponent(tenantId)}${ext}`, '_blank')
                  }}
                  className={`px-4 py-2 text-white rounded-md text-sm font-medium transition-colors ${
                    extAgentDone ? 'bg-purple-600 hover:bg-purple-700' : 'bg-green-600 hover:bg-green-700'
                  }`}
                >
                  {extAgentDone ? 'Download Extended CSV' : 'Download CSV'}
                </button>
              </div>

              <p className="text-xs text-gray-400 mb-3">
                Includes: sanctions status, risk level, risk tags, countries, network size, identifiers, trade data, watchlist hits, OpenSanctions cross-reference
                {briefs.length > 0 && ', AI action recommendations, AI narratives'}
                . Cached — re-downloading is instant and free.
              </p>

              {preview && (
                <div>
                  <h4 className="text-xs font-semibold text-gray-500 uppercase mb-2">Preview ({preview.rows.length} of {preview.total} rows)</h4>
                  <div className="overflow-x-auto border border-gray-200 rounded">
                    <table className="text-[11px] border-collapse w-full">
                      <thead>
                        <tr>
                          {preview.columns.slice(0, 10).map((col) => (
                            <th key={col} className="p-1.5 text-left font-medium text-gray-500 border-b bg-gray-50 whitespace-nowrap">{col}</th>
                          ))}
                          {preview.columns.length > 10 && (
                            <th className="p-1.5 text-left font-medium text-gray-400 border-b bg-gray-50">+{preview.columns.length - 10} more</th>
                          )}
                        </tr>
                      </thead>
                      <tbody>
                        {preview.rows.map((row, i) => (
                          <tr key={i} className="border-b border-gray-100">
                            {preview.columns.slice(0, 10).map((col) => (
                              <td key={col} className="p-1.5 text-gray-700 max-w-[120px] truncate whitespace-nowrap" title={row[col]}>
                                {row[col] || '-'}
                              </td>
                            ))}
                            {preview.columns.length > 10 && <td className="p-1.5 text-gray-400">...</td>}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          </div>
        ) : null}

        {/* Extended Export */}
        {phase1Done && phase2Done && (
          <div className="border-t border-gray-200 pt-6 mt-6">
            <div className="border border-dashed border-purple-300 rounded-lg p-6 bg-purple-50/30">
              <div className="flex items-center gap-3 mb-3">
                <h3 className="font-semibold text-gray-900">Extended Export <span className="text-xs font-normal text-purple-500">optional</span></h3>
              </div>
              <p className="text-xs text-gray-600 mb-4">
                Generate AI analysis for all remaining {summary.total_entities - briefs.length} entities (top {briefs.length} already done).
                Estimated: ~{Math.ceil((summary.total_entities - briefs.length) * 0.4)} min, ~${((summary.total_entities - briefs.length) * 0.00006).toFixed(3)}.
                Does not block other features.
              </p>

              {extAgentDone ? (
                <div className="flex items-center gap-2 text-sm text-green-700">
                  <span className="font-medium">All {summary.total_entities} entities now have AI briefs.</span>
                  <span className="text-xs text-gray-500">Re-download above to get the extended file.</span>
                </div>
              ) : extAgentRunning ? (
                <div>
                  <div className="w-full h-2 bg-purple-100 rounded-full overflow-hidden mb-2">
                    <div className="h-full bg-purple-500 rounded-full animate-pulse" style={{ width: '50%' }} />
                  </div>
                  <div className="flex items-center gap-1.5 text-xs text-purple-600">
                    <div className="animate-spin w-3 h-3 border-2 border-purple-300 border-t-purple-600 rounded-full" />
                    Generating extended briefs: {extAgentStep}
                  </div>
                </div>
              ) : (
                <button
                  onClick={onExtendedAI}
                  disabled={agentRunning || pipelineRunning}
                  className="text-xs px-4 py-2 rounded-md bg-purple-600 text-white font-medium hover:bg-purple-700 disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  Generate Extended Export
                </button>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
