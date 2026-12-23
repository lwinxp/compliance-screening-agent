from typing import Dict, List, Optional

from pydantic import BaseModel


class EntitySummaryResponse(BaseModel):
    entity_id: str
    name: str
    display_name: str
    type: str
    countries: List[str]
    sanctioned: bool
    pep: bool
    risk_level: str
    risk_count: int
    risk_map: Dict[str, str]
    risk_categories: Dict[str, str] = {}
    network_size: int
    status: Optional[str] = None
    source_count: int = 0
    match_strength: Optional[str] = None
    match_score: Optional[float] = None
    opensanctions_match: bool = False
    opensanctions_score: Optional[float] = None
    opensanctions_datasets: List[str] = []
    resolution_error: Optional[str] = None
    pipeline_errors: List[Dict[str, str]] = []


class NetworkNode(BaseModel):
    entity_id: str
    label: str
    display_label: str
    type: str
    sanctioned: bool
    pep: bool
    risk_level: str
    countries: List[str]
    degree: int
    is_source: bool


class NetworkEdge(BaseModel):
    source: str
    target: str
    relationship: str


class NetworkGraphResponse(BaseModel):
    nodes: List[NetworkNode]
    edges: List[NetworkEdge]


class RiskMatrixRow(BaseModel):
    entity_id: str
    name: str
    categories: Dict[str, str]


class RiskMatrixResponse(BaseModel):
    entities: List[RiskMatrixRow]
    categories: List[str]


class SummaryStats(BaseModel):
    total_entities: int
    resolved_count: int
    sanctioned_count: int
    pep_count: int
    country_count: int
    risk_category_count: int
    countries: Dict[str, int]
    risk_categories: Dict[str, int]
    entity_types: Dict[str, int]
    opensanctions_verified: int = 0


class EntityBrief(BaseModel):
    entity_id: str
    display_name: str
    narrative: str
    action: str
    key_findings: List[str]
    evidence_gaps: List[str]
    model: str


class ExecutiveSummary(BaseModel):
    narrative: str
    key_findings: List[str]
    recommendations: List[str]
    model: str


class AgentStatusResponse(BaseModel):
    status: str
    step: Optional[str] = None
    progress: Optional[int] = None
    total: Optional[int] = None
    error: Optional[str] = None
