from __future__ import annotations

from backend.transforms import (
    _highest_severity,
    entity_to_summary,
    build_network_graph,
    build_risk_matrix,
    build_summary,
)


def test_highest_severity():
    assert _highest_severity({}) == "none"
    assert _highest_severity({"a": "high"}) == "high"
    assert _highest_severity({"a": "medium", "b": "critical"}) == "critical"
    assert _highest_severity({"a": "low", "b": "low"}) == "low"


def test_entity_to_summary(sample_profile):
    summary = entity_to_summary(sample_profile, match_strength="strong", match_score=225.0, input_name="Test Corp Original")
    assert summary.entity_id == "test-entity-123"
    assert summary.name == "Test Corp"
    assert summary.display_name == "Test Corp Original"
    assert summary.sanctioned is True
    assert summary.risk_level == "critical"
    assert summary.risk_count == 4
    assert summary.network_size == 100
    assert summary.match_strength == "strong"
    assert summary.source_count == 2


def test_display_name_priority_input_name(sample_profile):
    sample_profile["name_en"] = "TRANSLATED CORP"
    summary = entity_to_summary(sample_profile, input_name="Original Input Name")
    assert summary.display_name == "Original Input Name"


def test_display_name_priority_translated(sample_profile):
    sample_profile["name_en"] = "TRANSLATED CORP"
    summary = entity_to_summary(sample_profile, input_name=None)
    assert summary.display_name == "TRANSLATED CORP"


def test_display_name_fallback_to_label(sample_profile):
    summary = entity_to_summary(sample_profile, input_name=None)
    assert summary.display_name == "Test Corp"


def test_network_node_display_label(sample_traversal):
    sample_traversal["data"][0]["target"]["name_en"] = "Target Corp English"
    source_ids = {"source-entity-1"}
    graph = build_network_graph(source_ids, [sample_traversal], [])
    target_node = next(n for n in graph.nodes if n.entity_id == "target-entity-1")
    assert target_node.display_label == "Target Corp English"


def test_network_node_display_label_fallback(sample_traversal):
    source_ids = {"source-entity-1"}
    graph = build_network_graph(source_ids, [sample_traversal], [])
    target_node = next(n for n in graph.nodes if n.entity_id == "target-entity-1")
    assert target_node.display_label == "Target Corp A"


def test_build_network_graph(sample_traversal):
    source_ids = {"source-entity-1"}
    graph = build_network_graph(source_ids, [sample_traversal], [])

    assert len(graph.nodes) >= 2
    assert len(graph.edges) >= 2

    node_ids = {n.entity_id for n in graph.nodes}
    assert "target-entity-1" in node_ids
    assert "intermediary-1" in node_ids

    edge_targets = {e.target for e in graph.edges}
    assert "target-entity-1" in edge_targets or "intermediary-1" in edge_targets


def test_build_network_deduplication(sample_traversal):
    source_ids = {"source-entity-1"}
    graph = build_network_graph(source_ids, [sample_traversal, sample_traversal], [])
    id_counts = {}
    for n in graph.nodes:
        id_counts[n.entity_id] = id_counts.get(n.entity_id, 0) + 1
    for eid, count in id_counts.items():
        assert count == 1, f"Node {eid} appears {count} times"


def test_build_risk_matrix(sample_profile):
    summary = entity_to_summary(sample_profile)
    matrix = build_risk_matrix([summary])
    assert len(matrix.entities) == 1
    assert "sanctions" in matrix.categories
    row = matrix.entities[0]
    assert row.categories["sanctions"] == "critical"
    assert row.categories["forced_labor"] == "none"
    assert set(row.categories) == set(matrix.categories)


def test_build_summary(sample_profile):
    summaries = [
        entity_to_summary(sample_profile),
        entity_to_summary({
            **sample_profile,
            "id": "test-2",
            "name": "Other Corp",
            "sanctioned": False,
            "pep": True,
            "countries": ["CHN"],
            "risk": {"role.pep": "medium"},
            "risk_categories": {"political_exposure": "medium"},
            "network_size": 50,
            "source_count": 1,
        }),
    ]
    stats = build_summary(summaries)
    assert stats.total_entities == 2
    assert stats.sanctioned_count == 1
    assert stats.pep_count == 1
    assert "RUS" in stats.countries
    assert "CHN" in stats.countries
    assert stats.risk_categories["political_exposure"] == 1
    assert stats.risk_categories["sanctions"] == 1


def test_entity_to_summary_with_opensanctions(sample_profile):
    os_data = {"matched": True, "score": 0.95, "datasets": ["us_ofac_sdn", "eu_sanctions"]}
    summary = entity_to_summary(sample_profile, opensanctions_data=os_data)
    assert summary.opensanctions_match is True
    assert summary.opensanctions_score == 0.95
    assert "us_ofac_sdn" in summary.opensanctions_datasets


def test_entity_to_summary_without_opensanctions(sample_profile):
    summary = entity_to_summary(sample_profile)
    assert summary.opensanctions_match is False
    assert summary.opensanctions_score is None
    assert summary.opensanctions_datasets == []


def test_build_summary_opensanctions_verified(sample_profile):
    os_data = {"matched": True, "score": 0.95, "datasets": ["us_ofac_sdn"]}
    summaries = [
        entity_to_summary(sample_profile, opensanctions_data=os_data),
        entity_to_summary({
            **sample_profile,
            "id": "test-no-os",
            "name": "Clean Corp",
        }),
    ]
    stats = build_summary(summaries)
    assert stats.opensanctions_verified == 1
