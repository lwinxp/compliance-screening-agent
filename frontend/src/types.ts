export interface EntitySummary {
  entity_id: string
  name: string
  display_name: string
  type: string
  countries: string[]
  sanctioned: boolean
  pep: boolean
  risk_level: string
  risk_count: number
  risk_map: Record<string, string>
  network_size: number
  status: string | null
  source_count: number
  match_strength: string | null
  match_score: number | null
  opensanctions_match: boolean
  opensanctions_score: number | null
  opensanctions_datasets: string[]
  resolution_error: string | null
  pipeline_errors: { step: string; error: string }[]
}

export interface NetworkNode {
  entity_id: string
  label: string
  display_label: string
  type: string
  sanctioned: boolean
  pep: boolean
  risk_level: string
  countries: string[]
  degree: number
  is_source: boolean
}

export interface NetworkEdge {
  source: string
  target: string
  relationship: string
}

export interface NetworkGraph {
  nodes: NetworkNode[]
  edges: NetworkEdge[]
}

export interface RiskMatrixRow {
  entity_id: string
  name: string
  categories: Record<string, string>
}

export interface RiskMatrix {
  entities: RiskMatrixRow[]
  categories: string[]
}

export interface SummaryStats {
  total_entities: number
  resolved_count: number
  sanctioned_count: number
  pep_count: number
  country_count: number
  risk_category_count: number
  countries: Record<string, number>
  risk_categories: Record<string, number>
  entity_types: Record<string, number>
  opensanctions_verified: number
}

export interface EntityBrief {
  entity_id: string
  display_name: string
  narrative: string
  action: string
  key_findings: string[]
  evidence_gaps: string[]
  model: string
}

export interface ExecutiveSummary {
  narrative: string
  key_findings: string[]
  recommendations: string[]
  model: string
}

export interface Trace {
  step: string
  entity_id: string
  model: string
  tokens_in: number
  tokens_out: number
  latency_ms: number
  cache_hit: boolean
  error: string | null
  created_at: string
}

export interface TracesSummary {
  total_steps: number
  total_tokens: number
  total_latency_ms: number
  cache_hits: number
  cache_misses: number
}

export interface TracesResponse {
  traces: Trace[]
  summary: TracesSummary
}

export interface PipelineStats {
  endpoints: Record<string, number>
  total: number
  opensanctions: number
}

export interface PipelineError {
  endpoint: string
  entity_id: string | null
  error: { step?: string; error?: string; name?: string; reason?: string }
}

export interface PipelineErrorsResponse {
  errors: PipelineError[]
  total: number
}

export interface PipelineStep {
  step: string
  started_at: string | null
  completed_at: string | null
}

export interface PipelineTimelineResponse {
  steps: PipelineStep[]
}
