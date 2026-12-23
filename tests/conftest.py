from __future__ import annotations

import asyncio
from pathlib import Path
from typing import AsyncGenerator

import pytest
import pytest_asyncio

from backend.config import Settings
from backend.db import CacheDB
from backend.ingest import EntityRow


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def sample_entities() -> list[EntityRow]:
    return [
        EntityRow(name="Lukoil", address="11 Sretensky Boulevard, Moscow", country="RUS"),
        EntityRow(name="Shell plc", address="Shell Centre, London", country="GBR"),
        EntityRow(name="COSCO Shipping Holdings", address="628 Minsheng Road, Shanghai", country="CHN"),
    ]


def _node(eid: str, name: str, sanctioned: bool, risk: dict, countries: list) -> dict:
    return {
        "id": eid, "name": name, "name_en": "", "type": "company", "countries": countries,
        "sanctioned": sanctioned, "pep": False, "risk": risk, "degree": 0,
    }


@pytest.fixture
def sample_profile() -> dict:
    return {
        "id": "test-entity-123",
        "name": "Test Corp",
        "name_en": "",
        "type": "company",
        "countries": ["RUS", "USA"],
        "sanctioned": True,
        "pep": False,
        "status": "active",
        "risk": {
            "sanction": "critical",
            "gov.soe": "high",
            "export.risk": "medium",
            "reg.warn": "low",
        },
        "risk_categories": {
            "sanctions": "critical",
            "state_ownership": "high",
            "export_controls": "medium",
            "regulatory_action": "low",
        },
        "network_size": 100,
        "source_count": 2,
        "company_type": "",
        "registration_date": "",
        "relationship_counts": {"shareholders": 10, "subsidiaries": 0, "directors": 5},
        "trade_counts": {"sent": 0, "received": 0},
        "identifiers": [{"type": "lei", "value": "TESTLEI0000000000001"}],
    }


@pytest.fixture
def sample_traversal() -> dict:
    target = _node("target-entity-1", "Target Corp A", True, {"sanction": "high"}, ["RUS"])
    shell = _node("intermediary-1", "Shell Co", False, {}, ["CYP"])
    return {
        "data": [
            {"source": "source-entity-1", "target": target,
             "path": [{"entity": target, "relationship": "owns"}]},
            {"source": "source-entity-1", "target": shell,
             "path": [{"entity": shell, "relationship": "owned_by"}]},
        ],
    }


@pytest_asyncio.fixture
async def tmp_cache(tmp_path: Path) -> AsyncGenerator[CacheDB, None]:
    db = CacheDB(tmp_path / "test_cache.db")
    await db.connect()
    yield db
    await db.close()


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        db_path=tmp_path / "test_cache.db",
        concurrency_limit=2,
        max_retries=1,
        retry_base_delay=0.1,
    )
