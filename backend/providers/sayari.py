"""Optional adapter for the Sayari knowledge-graph API (requires `pip install -e ".[sayari]"`).

Translates SDK responses into the provider-neutral contract in ``backend.providers.base``.
Credentials come from PROVIDER_CLIENT_ID / PROVIDER_CLIENT_SECRET.
"""
from __future__ import annotations

from typing import Any, Optional

from backend.config import Settings
from backend.providers.base import EntityProvider, highest_severity

LEVEL_MAP = {"critical": "critical", "high": "high", "elevated": "medium", "relevant": "low"}

# Keyword → category mapping for this provider's risk-tag vocabulary
RISK_KEYWORDS = {
    "sanctions": [
        "sanctioned", "ofac_sdn", "eu_sanctioned", "formerly_sanctioned",
        "controlled_by_uk_sanctioned",
    ],
    "export_controls": ["export_controls", "usa_bis_entity", "meu_list_contractors"],
    "state_ownership": ["state_owned", "soe_adjacent", "psa_owner_of_soe", "psa_owned_by_soe"],
    "political_exposure": ["pep", "pep_adjacent"],
    "forced_labor": ["forced_labor", "xinjiang_geospatial", "uflpa", "modern_slavery"],
    "adverse_media": ["reputational_risk"],
    "regulatory_action": ["regulatory_action", "law_enforcement_action"],
    "ownership_risk": [
        "shell_company_risk", "ofac_50_percent_rule", "owned_by_sanctioned_entity",
        "owner_of_sanctioned_entity",
    ],
}

IDENTIFIER_MAP = {"usa_ofac_sdn_number": "ofac_sdn"}


def _level(v: Any) -> str:
    raw = v.get("level", "") if isinstance(v, dict) else ""
    return LEVEL_MAP.get(raw, "low")


def normalize_risk(raw_risk: Optional[dict]) -> dict[str, str]:
    return {tag: _level(v) for tag, v in (raw_risk or {}).items()}


def categorise(risk: dict[str, str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for category, keywords in RISK_KEYWORDS.items():
        levels = [lvl for tag, lvl in risk.items() if any(kw in tag.lower() for kw in keywords)]
        best = highest_severity(levels)
        if best != "none":
            result[category] = best
    return result


def _identifier_type(raw: str) -> str:
    if raw in IDENTIFIER_MAP:
        return IDENTIFIER_MAP[raw]
    if "inn" in raw or "tax" in raw:
        return "tax_id"
    return raw


def normalize_node(e: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": e.get("id", ""),
        "name": e.get("label", ""),
        "name_en": e.get("translated_label") or "",
        "type": e.get("type", "unknown"),
        "countries": e.get("countries") or [],
        "sanctioned": bool(e.get("sanctioned", False)),
        "pep": bool(e.get("pep", False)),
        "risk": normalize_risk(e.get("risk")),
        "degree": e.get("degree", 0) or 0,
    }


def normalize_profile(p: dict[str, Any]) -> dict[str, Any]:
    risk = normalize_risk(p.get("risk"))
    rel = p.get("relationship_count") or {}
    trade = p.get("trade_count") or {}
    return {
        "id": p.get("id", ""),
        "name": p.get("label", ""),
        "name_en": p.get("translated_label") or "",
        "type": p.get("type", "unknown"),
        "countries": p.get("countries") or [],
        "sanctioned": bool(p.get("sanctioned", False)),
        "pep": bool(p.get("pep", False)),
        "status": (p.get("latest_status") or {}).get("status", "") or "",
        "risk": risk,
        "risk_categories": categorise(risk),
        "network_size": p.get("related_entities_count", 0) or 0,
        "source_count": len(p.get("source_count") or {}),
        "company_type": p.get("company_type") or "",
        "registration_date": p.get("registration_date") or "",
        "relationship_counts": {
            "shareholders": rel.get("has_shareholder", 0),
            "subsidiaries": rel.get("has_subsidiary", 0),
            "directors": rel.get("has_director", 0),
        },
        "trade_counts": {"sent": trade.get("sent", 0), "received": trade.get("received", 0)},
        "identifiers": [
            {"type": _identifier_type(i.get("type", "")), "value": i.get("value", "")}
            for i in (p.get("identifiers") or [])
        ],
    }


def normalize_connections(t: dict[str, Any]) -> dict[str, Any]:
    items = []
    for item in t.get("data") or []:
        path = []
        for hop in item.get("path") or []:
            rels = list((hop.get("relationships") or {}).keys())
            path.append({
                "entity": normalize_node(hop.get("entity") or {}),
                "relationship": rels[0] if rels else hop.get("field", "linked_to"),
            })
        items.append({
            "source": item.get("source", ""),
            "target": normalize_node(item.get("target") or {}),
            "path": path,
        })
    return {"data": items}


def normalize_matches(r: dict[str, Any]) -> list[dict[str, Any]]:
    matches = []
    for m in r.get("data") or []:
        ms = m.get("match_strength")
        matches.append({
            "entity_id": m.get("entity_id"),
            "name": m.get("label", ""),
            "match_strength": (ms.get("value") if isinstance(ms, dict) else ms) or "",
            "score": m.get("score"),
        })
    return matches


class SayariProvider(EntityProvider):
    name = "sayari"

    def __init__(self, settings: Settings):
        from sayari.client import AsyncSayari

        if not settings.provider_client_id or not settings.provider_client_secret:
            raise ValueError("PROVIDER_CLIENT_ID and PROVIDER_CLIENT_SECRET are required for this provider")
        self._sdk = AsyncSayari(
            client_id=settings.provider_client_id,
            client_secret=settings.provider_client_secret,
        )

    async def resolve(self, name: str, country: str, address: str) -> list[dict[str, Any]]:
        resp = await self._sdk.resolution.resolution(
            name=name, country=country, address=address, type="company",
        )
        return normalize_matches(resp.model_dump(mode="json"))

    async def get_entity(self, entity_id: str) -> dict[str, Any]:
        resp = await self._sdk.entity.get_entity(entity_id)
        return normalize_profile(resp.model_dump(mode="json"))

    async def traverse(self, entity_id: str) -> dict[str, Any]:
        resp = await self._sdk.traversal.traversal(entity_id, limit=10, max_depth=3, sanctioned=True)
        return normalize_connections(resp.model_dump(mode="json"))

    async def watchlist(self, entity_id: str) -> dict[str, Any]:
        resp = await self._sdk.traversal.watchlist(entity_id, limit=10, max_depth=2)
        return normalize_connections(resp.model_dump(mode="json"))
