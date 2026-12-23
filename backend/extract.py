"""Extract flat fields from provider-neutral profiles for the entity_results table."""
from __future__ import annotations

from typing import Any

from backend.providers.base import SEVERITY_ORDER, highest_severity


def extract_profile_fields(profile: dict[str, Any]) -> dict[str, Any]:
    risk = profile.get("risk") or {}
    rel_counts = profile.get("relationship_counts") or {}
    identifiers = profile.get("identifiers") or []
    trade = profile.get("trade_counts") or {}

    sorted_risks = sorted(risk.items(), key=lambda x: SEVERITY_ORDER.get(x[1], 99))
    critical_tags = [t for t, lvl in sorted_risks if lvl == "critical"][:5]
    high_tags = [t for t, lvl in sorted_risks if lvl == "high"][:5]

    ofac = next((i["value"] for i in identifiers if i.get("type") == "ofac_sdn"), "")
    tax_ids = [f"{i['type']}:{i['value']}" for i in identifiers if i.get("type") == "tax_id"]
    other_ids = [
        f"{i['type']}:{i['value']}" for i in identifiers if i.get("type") not in ("ofac_sdn", "tax_id")
    ][:5]
    countries = profile.get("countries") or []

    return {
        "matched_name": profile.get("name", ""),
        "name_en": profile.get("name_en", ""),
        "entity_type": profile.get("type", ""),
        "sanctioned": profile.get("sanctioned", False),
        "pep": profile.get("pep", False),
        "entity_status": profile.get("status", ""),
        "risk_level": highest_severity(risk.values()),
        "risk_count": len(risk),
        "top_risk_tags_critical": "; ".join(critical_tags),
        "top_risk_tags_high": "; ".join(high_tags),
        "countries": "; ".join(countries),
        "country_count": len(countries),
        "network_size": profile.get("network_size", 0),
        "source_count": profile.get("source_count", 0),
        "company_type": profile.get("company_type", ""),
        "registration_date": profile.get("registration_date", ""),
        "shareholders": rel_counts.get("shareholders", 0),
        "subsidiaries": rel_counts.get("subsidiaries", 0),
        "directors": rel_counts.get("directors", 0),
        "trade_sent": trade.get("sent", 0),
        "trade_received": trade.get("received", 0),
        "ofac_sdn_number": ofac,
        "tax_id": "; ".join(tax_ids),
        "other_identifiers": "; ".join(other_ids),
    }


def extract_watchlist_fields(watchlist: dict[str, Any]) -> dict[str, Any]:
    return {"watchlist_hits": len(watchlist.get("data", []))}


def extract_opensanctions_fields(os_data: dict[str, Any]) -> dict[str, Any]:
    return {
        "opensanctions_match": os_data.get("matched", False),
        "opensanctions_score": os_data.get("score"),
        "opensanctions_datasets": "; ".join(os_data.get("datasets", [])),
    }


def extract_ai_fields(brief: dict[str, Any]) -> dict[str, Any]:
    return {
        "ai_action": brief.get("action", ""),
        "ai_narrative": brief.get("narrative", ""),
        "ai_key_findings": "; ".join(brief.get("key_findings", [])),
        "ai_evidence_gaps": "; ".join(brief.get("evidence_gaps", [])),
    }
