"""Unit tests for provider normalization — no network calls."""
from __future__ import annotations

from backend.providers.base import highest_severity
from backend.providers.open_data import (
    core_name,
    english_name,
    match_strength,
    name_similarity,
    risk_from_topics,
    to_alpha2,
    to_alpha3,
)
from backend.providers.sayari import (
    categorise,
    normalize_connections,
    normalize_matches,
    normalize_profile,
)


# ---------- shared ----------

def test_highest_severity_order():
    assert highest_severity([]) == "none"
    assert highest_severity(["low", "high", "medium"]) == "high"
    assert highest_severity(["unknown-level"]) == "none"


# ---------- open_data ----------

def test_core_name_strips_legal_forms_and_punctuation():
    assert core_name('PUBLIC JOINT STOCK COMPANY "LUKOIL"') == "lukoil"
    assert core_name("Shell plc") == "shell"
    assert core_name("BP p.l.c.") == "bp"
    assert core_name("Eni S.p.A.") == "eni"
    assert core_name("A.P. Møller - Mærsk A/S") == "ap moller maersk"


def test_name_similarity_prefers_exact_core_match():
    exact = name_similarity("Lukoil", 'Public Joint Stock Company "Oil company "LUKOIL"')
    partial = name_similarity("Lukoil", "LUKOIL Marine Lubricants DMCC")
    assert exact == 1.0 or exact > partial
    assert name_similarity("Shell plc", "Siemens AG") < 0.6


def test_match_strength_bands():
    assert match_strength(1.0) == "strong"
    assert match_strength(0.8) == "medium"
    assert match_strength(0.6) == "weak"


def test_country_conversion():
    assert to_alpha2("RUS") == "RU"
    assert to_alpha2("Singapore") == "SG"
    assert to_alpha3("NO") == "NOR"
    assert to_alpha2("") == "" and to_alpha2("Atlantis") == ""


def test_risk_from_topics():
    risk, categories = risk_from_topics(["sanction", "gov.soe", "role.pep", "crime.fin", "unknown.topic"])
    assert risk["sanction"] == "critical"
    assert risk["gov.soe"] == "high"
    assert risk["crime.fin"] == "high"
    assert risk["unknown.topic"] == "low"
    assert categories == {
        "sanctions": "critical",
        "state_ownership": "high",
        "political_exposure": "medium",
        "adverse_media": "high",
    }


def test_english_name_for_native_script_record():
    record = {"attributes": {"entity": {
        "legalName": {"name": 'ПАО "ПРИМЕР"'},
        "otherNames": [{"name": 'ПАО "ПРИМЕР"'}, {"name": "PJSC Example"}],
    }}}
    assert english_name(record) == "PJSC Example"
    latin = {"attributes": {"entity": {"legalName": {"name": "Example AG"}}}}
    assert english_name(latin) == ""


# ---------- sayari adapter ----------

RAW_PROFILE = {
    "id": "abc",
    "label": "ПРИМЕР",
    "translated_label": "Example",
    "type": "company",
    "countries": ["RUS"],
    "sanctioned": True,
    "pep": False,
    "related_entities_count": 42,
    "risk": {
        "sanctioned_usa_ofac_sdn": {"level": "critical"},
        "state_owned": {"level": "high"},
        "export_controls": {"level": "elevated"},
        "law_enforcement_action": {"level": "relevant"},
    },
    "latest_status": {"status": "active"},
    "source_count": {"a": 1, "b": 2},
    "relationship_count": {"has_shareholder": 3, "has_subsidiary": 7},
    "identifiers": [{"type": "usa_ofac_sdn_number", "value": "123"}, {"type": "rus_inn", "value": "77"}],
}


def test_sayari_profile_normalization():
    p = normalize_profile(RAW_PROFILE)
    assert p["name"] == "ПРИМЕР" and p["name_en"] == "Example"
    assert p["risk"]["export_controls"] == "medium"
    assert p["risk"]["law_enforcement_action"] == "low"
    assert p["network_size"] == 42 and p["source_count"] == 2
    assert p["relationship_counts"] == {"shareholders": 3, "subsidiaries": 7, "directors": 0}
    assert {"type": "ofac_sdn", "value": "123"} in p["identifiers"]
    assert {"type": "tax_id", "value": "77"} in p["identifiers"]


def test_sayari_categorise():
    cats = categorise(normalize_profile(RAW_PROFILE)["risk"])
    assert cats["sanctions"] == "critical"
    assert cats["state_ownership"] == "high"
    assert cats["export_controls"] == "medium"
    assert cats["regulatory_action"] == "low"
    assert "forced_labor" not in cats


def test_sayari_matches_and_connections():
    matches = normalize_matches({"data": [{"entity_id": "abc", "label": "X", "match_strength": {"value": "strong"}, "score": 9.1}]})
    assert matches == [{"entity_id": "abc", "name": "X", "match_strength": "strong", "score": 9.1}]

    hop_entity = {"id": "t1", "label": "T", "sanctioned": True, "risk": {"sanctioned": {"level": "high"}}}
    conns = normalize_connections({"data": [{
        "source": "abc", "target": hop_entity,
        "path": [{"field": "x", "entity": hop_entity, "relationships": {"has_subsidiary": {}}}],
    }]})
    item = conns["data"][0]
    assert item["target"]["name"] == "T" and item["target"]["risk"] == {"sanctioned": "high"}
    assert item["path"][0]["relationship"] == "has_subsidiary"
