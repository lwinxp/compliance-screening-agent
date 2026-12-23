from __future__ import annotations

import csv
import io

from backend.db import CacheDB

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


# [ADR-7.3] CSV formula injection prevention on output
def _safe_cell(value: str) -> str:
    if isinstance(value, str) and value and value[0] in _FORMULA_PREFIXES:
        return "'" + value
    return value


# [ADR-2.7] Enriched CSV export — reads directly from entity_results columns
FIELDNAMES = [
    "input_name", "input_address", "input_country",
    "entity_id", "matched_name", "name_en",
    "match_strength", "match_score",
    "entity_type", "sanctioned", "pep", "entity_status",
    "risk_level", "risk_count",
    "top_risk_tags_critical", "top_risk_tags_high",
    "countries", "country_count",
    "network_size", "source_count",
    "company_type", "registration_date",
    "shareholders", "subsidiaries", "directors",
    "trade_sent", "trade_received",
    "watchlist_hits",
    "ofac_sdn_number", "tax_id", "other_identifiers",
    "opensanctions_match", "opensanctions_score", "opensanctions_datasets",
    "ai_action", "ai_narrative", "ai_key_findings", "ai_evidence_gaps",
    "resolution_status",
]


async def build_enriched_csv(cache: CacheDB, tenant_id: str) -> str:
    rows = await cache.get_entity_results(tenant_id)

    output = io.StringIO()
    output.write('﻿')  # UTF-8 BOM for Excel compatibility with Cyrillic/CJK labels
    writer = csv.DictWriter(output, fieldnames=FIELDNAMES)
    writer.writeheader()

    for r in rows:
        row = {
            "input_name": r.get("input_name", ""),
            "input_address": r.get("input_address", ""),
            "input_country": r.get("input_country", ""),
            "entity_id": r.get("entity_id", ""),
            "matched_name": r.get("matched_name", ""),
            "name_en": r.get("name_en", ""),
            "match_strength": r.get("match_strength", ""),
            "match_score": r.get("match_score", ""),
            "entity_type": r.get("entity_type", ""),
            "sanctioned": r.get("sanctioned", ""),
            "pep": r.get("pep", ""),
            "entity_status": r.get("entity_status", ""),
            "risk_level": r.get("risk_level", "") if r.get("resolution_status") != "failed" else "UNRESOLVED",
            "risk_count": r.get("risk_count", 0),
            "top_risk_tags_critical": r.get("top_risk_tags_critical", ""),
            "top_risk_tags_high": r.get("top_risk_tags_high", ""),
            "countries": r.get("countries", ""),
            "country_count": r.get("country_count", 0),
            "network_size": r.get("network_size", 0),
            "source_count": r.get("source_count", 0),
            "company_type": r.get("company_type", ""),
            "registration_date": r.get("registration_date", ""),
            "shareholders": r.get("shareholders", 0),
            "subsidiaries": r.get("subsidiaries", 0),
            "directors": r.get("directors", 0),
            "trade_sent": r.get("trade_sent", 0),
            "trade_received": r.get("trade_received", 0),
            "watchlist_hits": r.get("watchlist_hits", 0),
            "ofac_sdn_number": r.get("ofac_sdn_number", ""),
            "tax_id": r.get("tax_id", ""),
            "other_identifiers": r.get("other_identifiers", ""),
            "opensanctions_match": r.get("opensanctions_match", ""),
            "opensanctions_score": r.get("opensanctions_score", ""),
            "opensanctions_datasets": r.get("opensanctions_datasets", ""),
            "ai_action": r.get("ai_action", ""),
            "ai_narrative": r.get("ai_narrative", ""),
            "ai_key_findings": r.get("ai_key_findings", ""),
            "ai_evidence_gaps": r.get("ai_evidence_gaps", ""),
            "resolution_status": r.get("resolution_status", ""),
        }
        writer.writerow({k: _safe_cell(str(v)) if isinstance(v, str) else v for k, v in row.items()})

    return output.getvalue()
