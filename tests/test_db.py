from __future__ import annotations

import pytest
from backend.db import CacheDB


@pytest.mark.asyncio
async def test_put_and_get(tmp_cache: CacheDB):
    await tmp_cache.put("t1", "key1", "entity", "eid1", {"foo": "bar"})
    result = await tmp_cache.get("t1", "key1")
    assert result == {"foo": "bar"}


@pytest.mark.asyncio
async def test_cache_miss(tmp_cache: CacheDB):
    result = await tmp_cache.get("t1", "nonexistent")
    assert result is None


@pytest.mark.asyncio
async def test_tenant_isolation(tmp_cache: CacheDB):
    await tmp_cache.put("tenant_a", "key1", "entity", "e1", {"data": "a"})
    await tmp_cache.put("tenant_b", "key1", "entity", "e1", {"data": "b"})

    a = await tmp_cache.get("tenant_a", "key1")
    b = await tmp_cache.get("tenant_b", "key1")
    assert a == {"data": "a"}
    assert b == {"data": "b"}


@pytest.mark.asyncio
async def test_overwrite(tmp_cache: CacheDB):
    await tmp_cache.put("t1", "key1", "entity", "e1", {"v": 1})
    await tmp_cache.put("t1", "key1", "entity", "e1", {"v": 2})
    result = await tmp_cache.get("t1", "key1")
    assert result == {"v": 2}


@pytest.mark.asyncio
async def test_clear_tenant(tmp_cache: CacheDB):
    await tmp_cache.put("t1", "k1", "entity", "e1", {"x": 1})
    await tmp_cache.put("t2", "k1", "entity", "e1", {"x": 2})
    await tmp_cache.clear("t1")
    assert await tmp_cache.get("t1", "k1") is None
    assert await tmp_cache.get("t2", "k1") == {"x": 2}


@pytest.mark.asyncio
async def test_get_all(tmp_cache: CacheDB):
    await tmp_cache.put("t1", "k1", "entity", "e1", {"label": "A"})
    await tmp_cache.put("t1", "k2", "entity", "e2", {"label": "B"})
    await tmp_cache.put("t1", "k3", "traversal", "e1", {"data": []})

    entities = await tmp_cache.get_all("t1", "entity")
    assert len(entities) == 2
    labels = {e["response"]["label"] for e in entities}
    assert labels == {"A", "B"}


@pytest.mark.asyncio
async def test_list_tenants(tmp_cache: CacheDB):
    await tmp_cache.put("alpha", "k1", "entity", "e1", {})
    await tmp_cache.put("beta", "k1", "entity", "e1", {})
    tenants = await tmp_cache.list_tenants()
    assert "alpha" in tenants
    assert "beta" in tenants


@pytest.mark.asyncio
async def test_ttl_expired(tmp_cache: CacheDB):
    await tmp_cache.put("t1", "k1", "entity", "e1", {"x": 1}, ttl_days=0)
    result = await tmp_cache.get("t1", "k1")
    # ttl_days=0 means cached_at must be > now - 0 days = now, which is false
    assert result is None


@pytest.mark.asyncio
async def test_entity_results_create_and_update(tmp_cache: CacheDB):
    await tmp_cache.create_entity_row("t1", "Lukoil", "Moscow", "RUS")
    await tmp_cache.update_entity_step("t1", "Lukoil", "resolution", "success", entity_id="abc123", match_strength="strong", match_score=0.95)
    await tmp_cache.update_entity_step("t1", "Lukoil", "profile", "success", sanctioned=True, risk_level="critical", risk_count=12)
    results = await tmp_cache.get_entity_results("t1")
    assert len(results) == 1
    r = results[0]
    assert r["input_name"] == "Lukoil"
    assert r["resolution_status"] == "success"
    assert r["entity_id"] == "abc123"
    assert r["sanctioned"] == 1
    assert r["risk_level"] == "critical"


@pytest.mark.asyncio
async def test_entity_results_failed_resolution(tmp_cache: CacheDB):
    await tmp_cache.create_entity_row("t1", "Dana", "", "USA")
    await tmp_cache.update_entity_step("t1", "Dana", "resolution", "failed", error="No match found")
    errors = await tmp_cache.get_entity_errors("t1")
    assert len(errors) == 1
    assert errors[0]["input_name"] == "Dana"
    assert errors[0]["resolution_status"] == "failed"
    assert errors[0]["resolution_error"] == "No match found"


@pytest.mark.asyncio
async def test_entity_errors_tenant_isolated(tmp_cache: CacheDB):
    """Errors for file 1 don't appear when querying file 2."""
    await tmp_cache.create_entity_row("file1", "Lukoil", "", "RUS")
    await tmp_cache.update_entity_step("file1", "Lukoil", "traversal", "failed", error="timeout")
    await tmp_cache.create_entity_row("file2", "Cosco", "", "CHN")
    await tmp_cache.update_entity_step("file2", "Cosco", "opensanctions", "failed", error="rate limit")

    file1_errors = await tmp_cache.get_entity_errors("file1")
    file2_errors = await tmp_cache.get_entity_errors("file2")

    assert len(file1_errors) == 1
    assert file1_errors[0]["input_name"] == "Lukoil"
    assert file1_errors[0]["traversal_error"] == "timeout"

    assert len(file2_errors) == 1
    assert file2_errors[0]["input_name"] == "Cosco"
    assert file2_errors[0]["opensanctions_error"] == "rate limit"


@pytest.mark.asyncio
async def test_entity_results_all_steps(tmp_cache: CacheDB):
    await tmp_cache.create_entity_row("t1", "Test Corp", "Addr", "USA")
    await tmp_cache.update_entity_step("t1", "Test Corp", "resolution", "success", entity_id="e1")
    await tmp_cache.update_entity_step("t1", "Test Corp", "profile", "success", risk_level="high", sanctioned=False)
    await tmp_cache.update_entity_step("t1", "Test Corp", "traversal", "success")
    await tmp_cache.update_entity_step("t1", "Test Corp", "watchlist", "success", watchlist_hits=3)
    await tmp_cache.update_entity_step("t1", "Test Corp", "opensanctions", "success", opensanctions_match=True, opensanctions_score=0.85)
    await tmp_cache.update_entity_step("t1", "Test Corp", "ai", "success", ai_action="MONITOR", ai_narrative="Low risk entity.")
    results = await tmp_cache.get_entity_results("t1")
    r = results[0]
    assert r["resolution_status"] == "success"
    assert r["profile_status"] == "success"
    assert r["traversal_status"] == "success"
    assert r["watchlist_status"] == "success"
    assert r["watchlist_hits"] == 3
    assert r["opensanctions_status"] == "success"
    assert r["opensanctions_match"] == 1
    assert r["ai_status"] == "success"
    assert r["ai_action"] == "MONITOR"
