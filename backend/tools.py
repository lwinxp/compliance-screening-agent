from __future__ import annotations

import json

from langchain_core.tools import tool

from backend.db import CacheDB
from backend.providers.base import SEVERITY_ORDER, highest_severity
from backend.prompts import summarize_entity_for_prompt, summarize_traversal_for_prompt

_cache: CacheDB | None = None
_tenant_id: str = "default"


def set_tool_context(cache: CacheDB, tenant_id: str) -> None:
    global _cache, _tenant_id
    _cache = cache
    _tenant_id = tenant_id


# [ADR-3.9] Agent tools read from cache, not live API — keeps Phase 2 cost-free and rate-limit-safe
@tool
async def get_entity_risk_profile(entity_id: str) -> str:
    """Get the risk profile summary for an entity. Returns risk tags, severity levels, risk categories, sanctions status and relationship counts."""
    assert _cache is not None
    entries = await _cache.get_all(_tenant_id, "entity")
    for entry in entries:
        if entry["entity_id"] == entity_id or entry["response"].get("id") == entity_id:
            return summarize_entity_for_prompt(entry["response"])
    return json.dumps({"error": f"Entity {entity_id} not found in cache"})


@tool
async def get_entity_connections(entity_id: str) -> str:
    """Get the network connections for an entity: who it connects to via ownership, control, directorship, and other relationships."""
    assert _cache is not None
    entries = await _cache.get_all(_tenant_id, "traversal")
    for entry in entries:
        if entry["entity_id"] == entity_id:
            return summarize_traversal_for_prompt(entry["response"])
    return json.dumps({"error": f"No traversal data for entity {entity_id}"})


@tool
async def get_entity_watchlist_hits(entity_id: str) -> str:
    """Get watchlist screening results for an entity: paths to sanctioned or politically exposed persons within the entity's network."""
    assert _cache is not None
    entries = await _cache.get_all(_tenant_id, "watchlist")
    for entry in entries:
        if entry["entity_id"] == entity_id:
            return summarize_traversal_for_prompt(entry["response"])
    return json.dumps({"error": f"No watchlist data for entity {entity_id}"})


@tool
async def list_all_entities() -> str:
    """List all screened entities with their basic risk info: name, type, sanctioned status, risk level, and entity_id."""
    assert _cache is not None
    entries = await _cache.get_all(_tenant_id, "entity")
    summaries = []
    for entry in entries:
        r = entry["response"]
        risk = r.get("risk") or {}
        summaries.append({
            "entity_id": r.get("id"),
            "name": r.get("name_en") or r.get("name", ""),
            "type": r.get("type"),
            "sanctioned": r.get("sanctioned"),
            "pep": r.get("pep"),
            "risk_level": highest_severity(risk.values()),
            "risk_tag_count": len(risk),
            "countries": r.get("countries", [])[:5],
        })
    summaries.sort(key=lambda x: (SEVERITY_ORDER.get(x["risk_level"], 99), -x["risk_tag_count"]))
    return json.dumps(summaries[:20], indent=2)


ALL_TOOLS = [
    get_entity_risk_profile,
    get_entity_connections,
    get_entity_watchlist_hits,
    list_all_entities,
]
