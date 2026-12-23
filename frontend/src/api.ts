import type { EntityBrief, EntitySummary, ExecutiveSummary, NetworkGraph, PipelineErrorsResponse, PipelineStats, PipelineTimelineResponse, RiskMatrix, SummaryStats, TracesResponse } from './types'

const BASE = '/api'

async function get<T>(path: string, tenantId = 'default'): Promise<T> {
  const sep = path.includes('?') ? '&' : '?'
  const res = await fetch(`${BASE}${path}${sep}tenant_id=${encodeURIComponent(tenantId)}`)
  if (!res.ok) throw new Error(`API ${res.status}: ${res.statusText}`)
  return res.json()
}

export const fetchSummary = (t?: string) => get<SummaryStats>('/summary', t)
export const fetchEntities = (t?: string) => get<EntitySummary[]>('/entities', t)
export const fetchNetwork = (t?: string) => get<NetworkGraph>('/network', t)
export const fetchRiskMatrix = (t?: string) => get<RiskMatrix>('/risk-matrix', t)
export const fetchEntity = (id: string, t?: string) => get<EntitySummary>(`/entities/${id}`, t)

export const fetchBriefs = (t?: string) => get<EntityBrief[]>('/agent/briefs', t)
export const fetchExecutiveSummary = (t?: string) => get<ExecutiveSummary>('/agent/summary', t).catch(() => null)

export async function triggerAgent(tenantId = 'default'): Promise<{ status: string; tenant_id: string }> {
  const res = await fetch(`${BASE}/agent/analyze?tenant_id=${encodeURIComponent(tenantId)}`, { method: 'POST' })
  if (!res.ok) throw new Error(`API ${res.status}: ${res.statusText}`)
  return res.json()
}

export async function fetchAgentStatus(tenantId: string): Promise<{ status: string; step?: string; progress?: number; total?: number; error?: string }> {
  const res = await fetch(`${BASE}/agent/status/${encodeURIComponent(tenantId)}`)
  if (!res.ok) throw new Error(`API ${res.status}: ${res.statusText}`)
  return res.json()
}

export async function triggerAgentAll(tenantId = 'default'): Promise<{ status: string; tenant_id: string }> {
  const res = await fetch(`${BASE}/agent/analyze-all?tenant_id=${encodeURIComponent(tenantId)}`, { method: 'POST' })
  if (!res.ok) throw new Error(`API ${res.status}: ${res.statusText}`)
  return res.json()
}

export async function fetchAgentStatusExtended(tenantId: string): Promise<{ status: string; step?: string; progress?: number; total?: number; error?: string }> {
  const res = await fetch(`${BASE}/agent/status-extended/${encodeURIComponent(tenantId)}`)
  if (!res.ok) throw new Error(`API ${res.status}: ${res.statusText}`)
  return res.json()
}

export const fetchTraces = (t?: string) => get<TracesResponse>('/agent/traces', t)
export const fetchPipelineStats = (t?: string) => get<PipelineStats>('/pipeline/traces', t)
export const fetchPipelineTimeline = (t?: string) => get<PipelineTimelineResponse>('/pipeline/timeline', t)
export const fetchPipelineErrors = (t?: string) => get<PipelineErrorsResponse>('/pipeline/errors', t)
export const fetchTenants = () => fetch(`${BASE}/tenants`).then(r => r.json()) as Promise<string[]>
