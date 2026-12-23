import type { EntityBrief, EntitySummary } from '../types'
import { SeverityBadge } from '../severity'

const ACTION_STYLE: Record<string, string> = {
  REJECT: 'bg-red-600 text-white',
  INVESTIGATE: 'bg-amber-500 text-white',
  MONITOR: 'bg-blue-500 text-white',
}

export function EntitySlidePanel({
  entity,
  brief,
  onClose,
}: {
  entity: EntitySummary
  brief?: EntityBrief
  onClose: () => void
}) {
  return (
    <div className="border-l border-gray-200 bg-white overflow-y-auto p-5 w-full">
      <div className="flex justify-between items-start mb-4">
        <h3 className="font-semibold text-gray-900 text-lg pr-4">{entity.display_name}</h3>
        <button
          onClick={onClose}
          className="text-gray-400 hover:text-gray-600 text-xl leading-none flex-shrink-0"
        >
          &times;
        </button>
      </div>

      <div className="flex flex-wrap gap-2 mb-4">
        <SeverityBadge severity={entity.risk_level} />
        {entity.sanctioned && (
          <span className="text-xs px-2 py-0.5 rounded bg-red-100 text-red-700 font-medium">SANCTIONED</span>
        )}
        {entity.pep && (
          <span className="text-xs px-2 py-0.5 rounded bg-purple-100 text-purple-700 font-medium">PEP</span>
        )}
        {brief && (
          <span className={`text-xs px-2 py-0.5 rounded font-medium ${ACTION_STYLE[brief.action] ?? 'bg-gray-500 text-white'}`}>
            {brief.action}
          </span>
        )}
      </div>

      <div className="space-y-3 text-sm">
        <div>
          <span className="text-gray-500">Type:</span>{' '}
          <span className="text-gray-800">{entity.type}</span>
        </div>
        <div>
          <span className="text-gray-500">Countries:</span>{' '}
          <span className="text-gray-800">{entity.countries.join(', ')}</span>
        </div>
        <div className="grid grid-cols-3 gap-2">
          <div className="text-center p-2 bg-gray-50 rounded">
            <div className="font-semibold text-gray-900">{entity.risk_count}</div>
            <div className="text-[10px] text-gray-500">Risk Tags</div>
          </div>
          <div className="text-center p-2 bg-gray-50 rounded">
            <div className="font-semibold text-gray-900">{entity.network_size.toLocaleString()}</div>
            <div className="text-[10px] text-gray-500">Network</div>
          </div>
          <div className="text-center p-2 bg-gray-50 rounded">
            <div className="font-semibold text-gray-900">{entity.source_count}</div>
            <div className="text-[10px] text-gray-500">Sources</div>
          </div>
        </div>
      </div>

      {entity.pipeline_errors.length > 0 && (
        <div className="mt-4 p-3 bg-amber-50 rounded border border-amber-200">
          <h4 className="text-xs font-semibold text-amber-700 uppercase mb-1">Pipeline Errors</h4>
          {entity.pipeline_errors.map((err, i) => (
            <div key={i} className="text-xs text-amber-800 flex gap-2 mt-1">
              <span className="font-medium min-w-[80px]">{err.step}:</span>
              <span>{err.error}</span>
            </div>
          ))}
        </div>
      )}

      {entity.opensanctions_match && (
        <div className="mt-4 p-3 bg-red-50 rounded border border-red-200">
          <h4 className="text-xs font-semibold text-red-700 uppercase mb-1">OpenSanctions — Independently Confirmed</h4>
          <div className="text-sm text-red-800">
            Confirmed across {entity.opensanctions_datasets.length} sanctions datasets (score: {((entity.opensanctions_score ?? 0) * 100).toFixed(0)}%)
          </div>
          {entity.opensanctions_datasets.length > 0 && (
            <div className="text-xs text-red-600 mt-1 leading-relaxed">
              {entity.opensanctions_datasets.slice(0, 10).join(', ')}{entity.opensanctions_datasets.length > 10 ? ` +${entity.opensanctions_datasets.length - 10} more` : ''}
            </div>
          )}
        </div>
      )}

      {brief ? (
        <div className="mt-4 space-y-3">
          <h4 className="text-xs font-semibold text-gray-500 uppercase">AI Intelligence Brief</h4>
          <div className="text-sm text-gray-700 whitespace-pre-wrap bg-gray-50 p-3 rounded">
            {brief.narrative}
          </div>
          {brief.key_findings.length > 0 && (
            <div>
              <h5 className="text-xs font-semibold text-gray-500 uppercase mb-1">Key Findings</h5>
              <ul className="text-sm text-gray-700 space-y-1">
                {brief.key_findings.map((f, i) => <li key={i} className="flex gap-2"><span className="text-gray-400">-</span><span>{f}</span></li>)}
              </ul>
            </div>
          )}
          {brief.evidence_gaps.length > 0 && (
            <div>
              <h5 className="text-xs font-semibold text-amber-600 uppercase mb-1">Evidence Gaps</h5>
              <ul className="text-sm text-amber-700 space-y-1">
                {brief.evidence_gaps.map((g, i) => <li key={i} className="flex gap-2"><span className="text-amber-400 flex-shrink-0">-</span><span>{g.replace(/^\[EVIDENCE GAP:\s*/, '').replace(/\]$/, '')}</span></li>)}
              </ul>
            </div>
          )}
          <div className="text-[10px] text-gray-400">Generated by {brief.model}</div>
        </div>
      ) : (
        <div className="mt-4 p-3 bg-gray-50 rounded text-sm text-gray-500 italic">
          AI brief not yet generated.
        </div>
      )}
    </div>
  )
}
