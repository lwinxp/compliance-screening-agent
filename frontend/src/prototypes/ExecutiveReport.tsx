import type { EntityBrief, EntitySummary, ExecutiveSummary, RiskMatrix, SummaryStats } from '../types'
import { StatTiles } from '../components/StatTiles'
import { CountryBreakdown } from '../components/CountryBreakdown'
import { RiskMatrix as RiskMatrixView } from '../components/RiskMatrix'
import { EntityBriefs } from '../components/EntityBriefs'
import { EntityTable } from '../components/EntityTable'
import { SkeletonExecSummary, SkeletonBlock, SkeletonBriefs } from '../components/Skeleton'
import { ContextCard } from './ContextCard'

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mb-10">
      <h2 className="text-lg font-semibold text-gray-900 mb-3 pb-2 border-b border-gray-200">
        {title}
      </h2>
      {children}
    </section>
  )
}

export function ExecutiveReport({
  entities,
  briefs,
  summary,
  execSummary,
  riskMatrix,
  agentRunning,
}: {
  entities: EntitySummary[]
  briefs: EntityBrief[]
  summary: SummaryStats | null
  execSummary: ExecutiveSummary | null
  riskMatrix: RiskMatrix | null
  agentRunning: boolean
}) {
  const hasBriefs = briefs.length > 0
  const hasExec = execSummary !== null

  return (
    <div className="max-w-4xl mx-auto">
      <ContextCard
        archetype="Risk Manager / Executive"
        painPoint="I need to brief the board on our sanctions exposure. Give me the big picture in a format I can present."
        journey={[
          'Open report — read executive summary for the headline',
          'Review key findings and recommendations',
          'Scan supporting data (risk breakdown, country exposure)',
          'Share or print the report for stakeholders',
        ]}
        designRationale="Narrative-first layout. AI-generated executive summary leads the report. Key findings and recommendations are prominent. Supporting data charts and the full entity table are below for reference. Optimized for print/PDF export."
        color="amber"
      />

      {/* [ADR-4.7] Three-state loading: content / skeleton (agentRunning) / placeholder (idle) */}
      <Section title="Executive Summary">
        {hasExec ? (
          <>
            <div className="p-4 bg-blue-50 border border-blue-200 rounded-lg mb-4">
              <div className="flex items-center gap-2 mb-2">
                <h3 className="text-sm font-semibold text-blue-800">AI-Generated Analysis</h3>
                <span className="text-[10px] text-blue-400">by {execSummary.model}</span>
              </div>
              <div className="text-sm text-gray-700 whitespace-pre-wrap leading-relaxed">{execSummary.narrative}</div>
            </div>
          </>
        ) : agentRunning ? (
          <SkeletonExecSummary />
        ) : (
          <div className="p-4 bg-gray-50 border border-dashed border-gray-300 rounded-lg text-sm text-gray-500 text-center">
            AI executive summary will appear here once analysis completes.
          </div>
        )}
        {summary && (
          <div className="mt-4">
            <StatTiles data={summary} />
          </div>
        )}
      </Section>

      {hasExec && execSummary.key_findings.length > 0 && (
        <Section title="Key Findings">
          <div className="space-y-2">
            {execSummary.key_findings.map((f, i) => (
              <div key={i} className="flex gap-3 p-3 bg-red-50 border border-red-100 rounded">
                <span className="text-red-600 font-bold text-sm flex-shrink-0">{i + 1}.</span>
                <span className="text-sm text-gray-800">{f}</span>
              </div>
            ))}
          </div>
        </Section>
      )}
      {!hasExec && agentRunning && (
        <Section title="Key Findings">
          <SkeletonBlock lines={4} />
        </Section>
      )}

      {hasExec && execSummary.recommendations.length > 0 && (
        <Section title="Recommendations">
          <div className="space-y-2">
            {execSummary.recommendations.map((r, i) => (
              <div key={i} className="flex gap-3 p-3 bg-blue-50 border border-blue-100 rounded">
                <span className="text-blue-600 font-bold text-sm flex-shrink-0">{i + 1}.</span>
                <span className="text-sm text-gray-800">{r}</span>
              </div>
            ))}
          </div>
        </Section>
      )}
      {!hasExec && agentRunning && (
        <Section title="Recommendations">
          <SkeletonBlock lines={3} />
        </Section>
      )}

      {summary && (
        <Section title="Country Exposure">
          <p className="text-sm text-gray-600 mb-3">
            Geographic distribution of screened entities.
            {summary.countries['RUS'] && ` Russia dominates with ${summary.countries['RUS']} entity connections.`}
          </p>
          <CountryBreakdown data={summary} />
        </Section>
      )}

      <Section title="Risk Assessment">
        {riskMatrix ? (
          <>
            <p className="text-sm text-gray-600 mb-3">
              {summary?.total_entities ?? 0} entities across {riskMatrix.categories.length} risk categories.
            </p>
            <RiskMatrixView data={riskMatrix} />
          </>
        ) : (
          <SkeletonBlock lines={4} />
        )}
      </Section>

      <Section title="Highest-Risk Entity Briefs">
        {hasBriefs ? (
          <EntityBriefs entities={entities} briefs={briefs} />
        ) : agentRunning ? (
          <SkeletonBriefs count={5} />
        ) : (
          <EntityBriefs entities={entities} briefs={[]} />
        )}
      </Section>

      <Section title="Appendix: All Screened Entities">
        <EntityTable entities={entities} />
      </Section>

      <div className="text-center text-xs text-gray-400 mt-8 mb-4 print:mt-4">
        Compliance Screening Agent &middot; Generated {new Date().toLocaleDateString()}
      </div>
    </div>
  )
}
