import { useState } from 'react'
import type { EntityBrief, EntitySummary, ExecutiveSummary, NetworkGraph, RiskMatrix, SummaryStats } from '../types'
import { TriageDashboard } from './TriageDashboard'
import { ExecutiveReport } from './ExecutiveReport'
import { InvestigationWorkspace } from './InvestigationWorkspace'
import { BatchExport } from './BatchExport'

function SectionSkeleton() {
  return (
    <div className="space-y-4 animate-pulse">
      <div className="h-24 bg-gray-100 rounded-lg" />
      <div className="h-48 bg-gray-50 rounded-lg" />
      <div className="h-64 bg-gray-100 rounded-lg" />
    </div>
  )
}

type View = 'triage' | 'report' | 'investigate' | 'export'

const TABS: { key: View; label: string; description: string; ai?: boolean }[] = [
  { key: 'triage', label: 'Triage', description: 'Screen & decide' },
  { key: 'report', label: 'Report', description: 'Executive summary', ai: true },
  { key: 'investigate', label: 'Investigate', description: 'Explore network' },
  { key: 'export', label: 'Export', description: 'Enriched file', ai: true },
]

export function PrototypeSwitcher({
  tenantId,
  entities,
  briefs,
  summary,
  execSummary,
  network,
  riskMatrix,
  agentRunning = false,
  pipelineRunning = false,
  extAgentRunning = false,
  extAgentStep = '',
  extAgentDone = false,
  onExtendedAI,
}: {
  tenantId: string | null
  entities: EntitySummary[] | null
  briefs: EntityBrief[]
  summary: SummaryStats | null
  execSummary: ExecutiveSummary | null
  network: NetworkGraph | null
  riskMatrix: RiskMatrix | null
  agentRunning?: boolean
  pipelineRunning?: boolean
  extAgentRunning?: boolean
  extAgentStep?: string
  extAgentDone?: boolean
  onExtendedAI?: () => void
}) {
  const [view, setView] = useState<View>('triage')

  return (
    <div>
      <div className="flex gap-1 mb-6 bg-gray-100 p-1 rounded-lg w-fit">
        {TABS.map((tab) => (
          <button
            key={tab.key}
            onClick={() => setView(tab.key)}
            className={`px-4 py-2 rounded-md text-sm font-medium transition-colors ${
              view === tab.key
                ? 'bg-white text-gray-900 shadow-sm'
                : 'text-gray-600 hover:text-gray-800'
            }`}
          >
            <span>{tab.label}</span>
            {tab.ai && <span className="ml-1 text-[9px] font-semibold text-purple-500 uppercase">AI</span>}
            <span className="hidden sm:inline text-xs text-gray-400 ml-1.5">{tab.description}</span>
          </button>
        ))}
      </div>

      {view === 'triage' && (
        entities ? (
          <TriageDashboard entities={entities} briefs={briefs} summary={summary} />
        ) : (
          <SectionSkeleton />
        )
      )}
      {view === 'report' && (
        entities ? (
          <ExecutiveReport
            entities={entities} briefs={briefs} summary={summary}
            execSummary={execSummary} riskMatrix={riskMatrix}
            agentRunning={agentRunning}
          />
        ) : (
          <SectionSkeleton />
        )
      )}
      {view === 'investigate' && (
        network ? (
          <InvestigationWorkspace entities={entities ?? []} briefs={briefs} network={network} />
        ) : (
          <SectionSkeleton />
        )
      )}
      {view === 'export' && (
        <BatchExport
          tenantId={tenantId}
          summary={summary}
          briefs={briefs}
          agentRunning={agentRunning}
          pipelineRunning={pipelineRunning}
          extAgentRunning={extAgentRunning}
          extAgentStep={extAgentStep}
          extAgentDone={extAgentDone}
          onExtendedAI={onExtendedAI ?? (() => {})}
        />
      )}
    </div>
  )
}
