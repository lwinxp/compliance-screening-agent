import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchSummary, fetchEntities, fetchNetwork, fetchRiskMatrix, fetchBriefs, fetchExecutiveSummary, triggerAgent, fetchAgentStatus, triggerAgentAll, fetchAgentStatusExtended } from './api'
import type { EntityBrief, EntitySummary, ExecutiveSummary, NetworkGraph, RiskMatrix, SummaryStats } from './types'
import { FileUpload } from './components/FileUpload'
import { TenantSelector } from './components/TenantSelector'
import { PrototypeSwitcher } from './prototypes/PrototypeSwitcher'

export default function App() {
  const [tenantId, setTenantId] = useState<string | null>(null)
  const [summary, setSummary] = useState<SummaryStats | null>(null)
  const [entities, setEntities] = useState<EntitySummary[] | null>(null)
  const [network, setNetwork] = useState<NetworkGraph | null>(null)
  const [riskMatrix, setRiskMatrix] = useState<RiskMatrix | null>(null)
  const [briefs, setBriefs] = useState<EntityBrief[]>([])
  const [execSummary, setExecSummary] = useState<ExecutiveSummary | null>(null)
  const [agentRunning, setAgentRunning] = useState(false)
  const [agentStep, setAgentStep] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [, setPhase1Loading] = useState(false)
  const [pipelineRunning, setPipelineRunning] = useState(false)
  const [pipelineStep, setPipelineStep] = useState('')
  const [processingTenantId, setProcessingTenantId] = useState<string | null>(null)
  const [extAgentRunning, setExtAgentRunning] = useState(false)
  const [extAgentStep, setExtAgentStep] = useState('')
  const [extAgentDone, setExtAgentDone] = useState(false)
  // [ADR-4.11] State management — useState + useRef polling, no Redux/React Query
  const pollRef = useRef<ReturnType<typeof setInterval> | undefined>(undefined)
  const pipelinePollRef = useRef<ReturnType<typeof setInterval> | undefined>(undefined)
  const extPollRef = useRef<ReturnType<typeof setInterval> | undefined>(undefined)

  useEffect(() => {
    fetch('/api/tenants')
      .then((r) => r.json())
      .then((tenants: string[]) => {
        if (tenants.length > 0) setTenantId(tenants[0])
      })
      .catch(() => {})
  }, [])

  const clearData = useCallback(() => {
    setSummary(null)
    setEntities(null)
    setNetwork(null)
    setRiskMatrix(null)
    setBriefs([])
    setExecSummary(null)
    setExtAgentRunning(false)
    setExtAgentDone(false)
    setExtAgentStep('')
    setError(null)
  }, [])

  const startAI = useCallback(async (tid: string) => {
    setAgentRunning(true)
    setAgentStep('starting...')
    try {
      await triggerAgent(tid)
      pollRef.current = setInterval(async () => {
        try {
          const s = await fetchAgentStatus(tid)
          setAgentStep(`${s.step || ''} ${s.progress && s.total ? `(${s.progress}/${s.total})` : ''}`)
          fetchBriefs(tid).then(setBriefs).catch(() => {})
          if (s.status === 'complete' || s.status === 'error') {
            clearInterval(pollRef.current)
            setAgentRunning(false)
            setAgentStep(s.error || '')
            fetchBriefs(tid).then(setBriefs).catch(() => {})
            fetchExecutiveSummary(tid).then(setExecSummary).catch(() => {})
          }
        } catch { /* ignore */ }
      }, 2000)
    } catch (e: any) {
      setAgentRunning(false)
      setAgentStep(e.message)
    }
  }, [])

  const startExtendedAI = useCallback(async (tid: string) => {
    setExtAgentRunning(true)
    setExtAgentStep('starting...')
    setExtAgentDone(false)
    try {
      await triggerAgentAll(tid)
      extPollRef.current = setInterval(async () => {
        try {
          const s = await fetchAgentStatusExtended(tid)
          setExtAgentStep(`${s.step || ''} ${s.progress && s.total ? `(${s.progress}/${s.total})` : ''}`)
          if (s.status === 'complete' || s.status === 'error') {
            clearInterval(extPollRef.current)
            setExtAgentRunning(false)
            setExtAgentDone(true)
            setExtAgentStep(s.error || '')
            fetchBriefs(tid).then(setBriefs).catch(() => {})
          }
        } catch { /* ignore */ }
      }, 2000)
    } catch (e: any) {
      setExtAgentRunning(false)
      setExtAgentStep(e.message)
    }
  }, [])

  const loadData = useCallback((tid: string) => {
    setPhase1Loading(true)
    setError(null)
    let hasEntities = false
    Promise.all([
      fetchSummary(tid).then(setSummary),
      fetchEntities(tid).then((e) => { setEntities(e); hasEntities = e.length > 0 }),
      fetchNetwork(tid).then(setNetwork),
      fetchRiskMatrix(tid).then(setRiskMatrix),
    ])
      .then(() => {
        fetchBriefs(tid).then((b) => {
          setBriefs(b)
          if (b.length === 0 && hasEntities) { // [ADR-4.8] Auto-trigger AI after Phase 1
            startAI(tid)
          }
        }).catch(() => setBriefs([]))
        fetchExecutiveSummary(tid).then(setExecSummary).catch(() => setExecSummary(null))
        fetchAgentStatusExtended(tid).then((s) => {
          if (s.status === 'complete') setExtAgentDone(true)
          else if (s.status === 'running') startExtendedAI(tid)
        }).catch(() => {})
      })
      .catch((e) => setError(e.message))
      .finally(() => setPhase1Loading(false))
  }, [startAI, startExtendedAI])

  useEffect(() => {
    if (tenantId) loadData(tenantId)
  }, [tenantId, loadData])

  const handleExtendedAI = useCallback(async () => {
    if (!tenantId) return
    await startExtendedAI(tenantId)
  }, [tenantId, startExtendedAI])

  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current)
      if (pipelinePollRef.current) clearInterval(pipelinePollRef.current)
      if (extPollRef.current) clearInterval(extPollRef.current)
    }
  }, [])

  const handleUploadComplete = useCallback((tid: string) => {
    if (pipelinePollRef.current) clearInterval(pipelinePollRef.current)
    if (pollRef.current) clearInterval(pollRef.current)
    clearData()
    setAgentRunning(false)
    setTenantId(tid)
    setProcessingTenantId(tid)
    setPipelineRunning(true)
    setPipelineStep('')

    pipelinePollRef.current = setInterval(async () => {
      try {
        const res = await fetch(`/api/upload/status/${encodeURIComponent(tid)}`)
        if (!res.ok) return
        const status = await res.json()

        if (status.status === 'complete' || status.status === 'error') {
          clearInterval(pipelinePollRef.current)
          setPipelineRunning(false)
          setPipelineStep('')
          setProcessingTenantId(null)
          loadData(tid)
        } else {
          const stepLabel = status.step || ''
          const prog = status.progress && status.total ? ` (${status.progress}/${status.total})` : ''
          setPipelineStep(`${stepLabel}${prog}`)
          fetchSummary(tid).then(setSummary).catch(() => {})
          fetchEntities(tid).then(setEntities).catch(() => {})
          fetchNetwork(tid).then(setNetwork).catch(() => {})
          fetchRiskMatrix(tid).then(setRiskMatrix).catch(() => {})
        }
      } catch { /* ignore */ }
    }, 3000)
  }, [clearData, loadData])

  const handleTenantChange = useCallback((tid: string) => {
    clearData()
    setTenantId(tid)
  }, [clearData])

  const isViewingProcessing = processingTenantId !== null && tenantId === processingTenantId
  const failedEntities = (entities ?? []).filter(e => e.resolution_error)
  const resolvedEntities = (entities ?? []).filter(e => !e.resolution_error)

  if (!tenantId) {
    return (
      <div className="min-h-screen bg-white">
        <header className="border-b border-gray-200 bg-gray-50 px-8 py-5">
          <div className="max-w-6xl mx-auto">
            <h1 className="text-xl font-bold text-gray-900">Compliance Screening Agent</h1>
            <p className="text-xs text-gray-500 mt-0.5">Upload an entity list to begin screening</p>
          </div>
        </header>
        <main className="max-w-2xl mx-auto px-8 py-16">
          <div className="text-center mb-8">
            <h2 className="text-lg font-semibold text-gray-800 mb-2">No data loaded</h2>
            <p className="text-sm text-gray-500">Upload a CSV or XLSX file with columns: name, address, country</p>
          </div>
          <FileUpload onComplete={handleUploadComplete} />
        </main>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-white">
      <header className="border-b border-gray-200 bg-gray-50 px-8 py-5">
        <div className="flex items-start justify-between max-w-6xl mx-auto">
          <div>
            <h1 className="text-xl font-bold text-gray-900">Compliance Screening Agent</h1>
            <p className="text-xs text-gray-500 mt-0.5">
              {summary
                ? `${summary.total_entities} entities · ${summary.sanctioned_count} sanctioned${summary.opensanctions_verified ? ` · ${summary.opensanctions_verified} OpenSanctions-confirmed` : ''} · ${summary.country_count} countries`
                : isViewingProcessing ? 'Processing uploaded file...' : 'Loading...'}
            </p>
          </div>
          <div className="flex items-center gap-3">
            <TenantSelector current={tenantId} onChange={handleTenantChange} />
            {agentRunning && isViewingProcessing && (
              <div className="flex items-center gap-2 text-xs text-purple-600">
                <div className="animate-spin w-3.5 h-3.5 border-2 border-purple-300 border-t-purple-600 rounded-full" />
                <span>{agentStep}</span>
              </div>
            )}
            {pipelineRunning && isViewingProcessing && (
              <div className="flex items-center gap-2 text-xs text-blue-600">
                <div className="animate-spin w-3.5 h-3.5 border-2 border-blue-300 border-t-blue-600 rounded-full" />
                <span>Screening: {pipelineStep || 'starting...'}</span>
              </div>
            )}
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-8 py-6">
        <div className="mb-6">
          {/* [ADR-4.9] Sequential uploads — blocked during pipeline/AI/extended */}
          <FileUpload onComplete={handleUploadComplete} disabled={pipelineRunning || agentRunning || extAgentRunning} />
        </div>

        {error && (
          <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700">
            {error}
            <p className="text-xs text-red-400 mt-1">Make sure the backend is running: <code className="bg-red-100 px-1 rounded">make run</code></p>
          </div>
        )}

        {failedEntities.length > 0 && (
          <div className="mb-6 border border-amber-200 bg-amber-50 rounded-lg p-4">
            <div className="text-sm font-medium text-amber-800 mb-2">
              {resolvedEntities.length} resolved, {failedEntities.length} not found by the data provider
            </div>
            <div className="space-y-1">
              {failedEntities.map((e, i) => (
                <div key={i} className="text-xs text-amber-800 flex items-start gap-2">
                  <span className="text-amber-400">-</span>
                  <span><span className="font-medium">{e.display_name}</span>{e.countries.length ? ` (${e.countries[0]})` : ''} — {e.resolution_error}</span>
                </div>
              ))}
            </div>
            <p className="text-[11px] text-amber-600 mt-2">
              To retry: check spelling, try the legal entity name, or remove the country filter. Re-upload with corrected names.
            </p>
          </div>
        )}

        <PrototypeSwitcher
          tenantId={tenantId}
          entities={entities}
          briefs={briefs}
          summary={summary}
          execSummary={execSummary}
          network={network}
          riskMatrix={riskMatrix}
          agentRunning={agentRunning}
          pipelineRunning={pipelineRunning}
          extAgentRunning={extAgentRunning}
          extAgentStep={extAgentStep}
          extAgentDone={extAgentDone}
          onExtendedAI={handleExtendedAI}
        />
      </main>
    </div>
  )
}
