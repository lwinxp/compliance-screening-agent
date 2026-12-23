from __future__ import annotations

from collections import Counter
from typing import Any

from backend.models import (
    EntitySummaryResponse,
    NetworkEdge,
    NetworkGraphResponse,
    NetworkNode,
    RiskMatrixResponse,
    RiskMatrixRow,
    SummaryStats,
)
from backend.providers.base import RISK_CATEGORIES, SEVERITY_ORDER, highest_severity


def risk_sort_key(e: EntitySummaryResponse) -> tuple[int, int]:
    order = {**SEVERITY_ORDER, "none": len(SEVERITY_ORDER), "unknown": len(SEVERITY_ORDER) + 1}
    return (order.get(e.risk_level, len(SEVERITY_ORDER)), -e.risk_count)


def _highest_severity(risk_map: dict[str, Any]) -> str:
    return highest_severity(risk_map.values())


# [ADR-2.5] Display name priority chain: input name → English name → legal name
def _display_name(profile: dict[str, Any], input_name: str | None = None) -> str:
    if input_name:
        return input_name
    return profile.get("name_en") or profile.get("name", "")


def _display_label(entity: dict[str, Any]) -> str:
    return entity.get("name_en") or entity.get("name", "")


def entity_to_summary(
    profile: dict[str, Any],
    match_strength: str | None = None,
    match_score: float | None = None,
    input_name: str | None = None,
    opensanctions_data: dict[str, Any] | None = None,
) -> EntitySummaryResponse:
    risk = profile.get("risk") or {}
    os = opensanctions_data or {}
    return EntitySummaryResponse(
        entity_id=profile["id"],
        name=profile.get("name", ""),
        display_name=_display_name(profile, input_name),
        type=profile.get("type", "unknown"),
        countries=profile.get("countries") or [],
        sanctioned=profile.get("sanctioned", False),
        pep=profile.get("pep", False),
        risk_level=_highest_severity(risk),
        risk_count=len(risk),
        risk_map=dict(risk),
        risk_categories=dict(profile.get("risk_categories") or {}),
        network_size=profile.get("network_size", 0),
        status=profile.get("status") or None,
        source_count=profile.get("source_count", 0),
        match_strength=match_strength,
        match_score=match_score,
        opensanctions_match=os.get("matched", False),
        opensanctions_score=os.get("score"),
        opensanctions_datasets=os.get("datasets", []),
    )


def node_from_entity(entity: dict[str, Any], is_source: bool = False) -> NetworkNode:
    return NetworkNode(
        entity_id=entity["id"],
        label=entity.get("name", ""),
        display_label=_display_label(entity),
        type=entity.get("type", "unknown"),
        sanctioned=entity.get("sanctioned", False),
        pep=entity.get("pep", False),
        risk_level=_highest_severity(entity.get("risk") or {}),
        countries=entity.get("countries") or [],
        degree=entity.get("degree", 0),
        is_source=is_source,
    )


def build_network_graph(
    source_entity_ids: set[str],
    traversals: list[dict[str, Any]],
    watchlists: list[dict[str, Any]],
) -> NetworkGraphResponse:
    nodes: dict[str, NetworkNode] = {}
    edges: set[tuple[str, str, str]] = set()

    def _add_node(entity: dict[str, Any]) -> str | None:
        eid = entity.get("id")
        if not eid:
            return None
        if eid not in nodes:
            nodes[eid] = node_from_entity(entity, is_source=eid in source_entity_ids)
        return eid

    for dataset in [traversals, watchlists]:
        for result in dataset:
            for item in result.get("data") or []:
                item_source = item.get("source", "")
                target_id = _add_node(item.get("target") or {})
                if not target_id:
                    continue

                path = item.get("path") or []
                if not path:
                    edges.add((item_source, target_id, "linked_to"))
                    continue

                prev_id = item_source
                for hop in path:
                    hop_id = _add_node(hop.get("entity") or {})
                    rel = hop.get("relationship") or "linked_to"
                    if hop_id and prev_id:
                        edges.add((prev_id, hop_id, rel))
                        prev_id = hop_id

    return NetworkGraphResponse(
        nodes=list(nodes.values()),
        edges=[NetworkEdge(source=s, target=t, relationship=r) for s, t, r in edges if s and t],
    )


def _full_categories(entity: EntitySummaryResponse) -> dict[str, str]:
    return {cat: entity.risk_categories.get(cat, "none") for cat in RISK_CATEGORIES}


def build_risk_matrix(
    entities: list[EntitySummaryResponse],
) -> RiskMatrixResponse:
    rows = [
        RiskMatrixRow(entity_id=e.entity_id, name=e.display_name, categories=_full_categories(e))
        for e in entities
    ]
    return RiskMatrixResponse(entities=rows, categories=sorted(RISK_CATEGORIES))


def build_summary(
    entities: list[EntitySummaryResponse],
) -> SummaryStats:
    country_counter: Counter[str] = Counter()
    risk_cat_counter: Counter[str] = Counter()
    type_counter: Counter[str] = Counter()

    for e in entities:
        for c in e.countries:
            country_counter[c] += 1
        type_counter[e.type] += 1
        for cat, severity in e.risk_categories.items():
            if severity != "none":
                risk_cat_counter[cat] += 1

    return SummaryStats(
        total_entities=len(entities),
        resolved_count=len(entities),
        sanctioned_count=sum(1 for e in entities if e.sanctioned),
        pep_count=sum(1 for e in entities if e.pep),
        country_count=len(country_counter),
        risk_category_count=len(risk_cat_counter),
        countries=dict(country_counter.most_common()),
        risk_categories=dict(risk_cat_counter.most_common()),
        entity_types=dict(type_counter.most_common()),
        opensanctions_verified=sum(1 for e in entities if e.opensanctions_match),
    )
