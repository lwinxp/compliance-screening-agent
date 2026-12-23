"""Tests for OpenSanctions client."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.opensanctions_client import OpenSanctionsClient, _cache_key


@pytest.fixture
def mock_settings():
    s = MagicMock()
    s.opensanctions_api_key = "test-key"
    s.concurrency_limit = 5
    return s


@pytest.fixture
def mock_settings_no_key():
    s = MagicMock()
    s.opensanctions_api_key = ""
    s.concurrency_limit = 5
    return s


@pytest.fixture
def mock_cache():
    cache = AsyncMock()
    cache.get = AsyncMock(return_value=None)
    cache.put = AsyncMock()
    return cache


def _make_response(matched: bool, score: float, datasets: list[str]):
    return {
        "responses": {
            "q1": {
                "results": [
                    {
                        "id": "NK-test123",
                        "caption": "Test Entity",
                        "schema": "Company",
                        "match": matched,
                        "score": score,
                        "datasets": datasets,
                    }
                ] if matched else [],
                "total": {"value": 1 if matched else 0},
            }
        }
    }


@pytest.mark.asyncio
async def test_available_with_key(mock_settings, mock_cache):
    client = OpenSanctionsClient(mock_settings, mock_cache)
    assert client.available is True


@pytest.mark.asyncio
async def test_not_available_without_key(mock_settings_no_key, mock_cache):
    client = OpenSanctionsClient(mock_settings_no_key, mock_cache)
    assert client.available is False


@pytest.mark.asyncio
async def test_match_returns_none_without_key(mock_settings_no_key, mock_cache):
    client = OpenSanctionsClient(mock_settings_no_key, mock_cache)
    result = await client.match_entity("Lukoil")
    assert result is None


@pytest.mark.asyncio
async def test_cache_hit(mock_settings, mock_cache):
    cached_data = {"matched": True, "score": 0.95, "datasets": ["us_ofac_sdn"]}
    mock_cache.get = AsyncMock(return_value=cached_data)

    client = OpenSanctionsClient(mock_settings, mock_cache)
    result = await client.match_entity("Lukoil")
    assert result == cached_data
    mock_cache.put.assert_not_called()


@pytest.mark.asyncio
async def test_match_hit(mock_settings, mock_cache):
    resp = MagicMock()
    resp.status_code = 200
    resp.raise_for_status = MagicMock()
    resp.json.return_value = _make_response(True, 0.95, ["us_ofac_sdn", "eu_sanctions"])

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(return_value=resp)

    client = OpenSanctionsClient(mock_settings, mock_cache)
    client._client = mock_http

    result = await client.match_entity("Lukoil", entity_id="eid123", tenant_id="test")
    assert result is not None
    assert result["matched"] is True
    assert result["score"] == 0.95
    assert "us_ofac_sdn" in result["datasets"]
    assert result["entity_url"] == "https://www.opensanctions.org/entities/NK-test123/"
    mock_cache.put.assert_called_once()


@pytest.mark.asyncio
async def test_match_no_results(mock_settings, mock_cache):
    resp = MagicMock()
    resp.status_code = 200
    resp.raise_for_status = MagicMock()
    resp.json.return_value = _make_response(False, 0.0, [])

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(return_value=resp)

    client = OpenSanctionsClient(mock_settings, mock_cache)
    client._client = mock_http

    result = await client.match_entity("Clean Corp", entity_id="eid456", tenant_id="test")
    assert result is not None
    assert result["matched"] is False
    assert result["datasets"] == []


@pytest.mark.asyncio
async def test_api_error_returns_none(mock_settings, mock_cache):
    mock_http = AsyncMock()
    mock_http.post = AsyncMock(side_effect=Exception("Connection error"))

    client = OpenSanctionsClient(mock_settings, mock_cache)
    client._client = mock_http

    result = await client.match_entity("Lukoil", entity_id="eid123")
    assert result is None


def test_cache_key_deterministic():
    k1 = _cache_key("Lukoil", "Company", ["RUS", "USA"])
    k2 = _cache_key("Lukoil", "Company", ["USA", "RUS"])
    assert k1 == k2


def test_cache_key_different_for_different_inputs():
    k1 = _cache_key("Lukoil", "Company", ["RUS"])
    k2 = _cache_key("Cosco", "Company", ["CHN"])
    assert k1 != k2
