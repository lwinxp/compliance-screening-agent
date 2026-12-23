"""Provider-neutral data contract and the cache-through wrapper every provider runs behind.

Every entity-data provider translates its own API responses into the shapes below, so the
pipeline, AI agent, transforms, export and frontend never see provider-specific fields.

Match (one element of ``resolve`` output)::

    {"entity_id": str, "name": str, "match_strength": "strong" | "medium" | "weak", "score": float}

Entity profile (``get_entity`` output)::

    {
        "id": str,
        "name": str,                 # legal / native-script name
        "name_en": str,              # English or transliterated name ("" if same as name)
        "type": "company" | "person" | ...,
        "countries": [ISO-3166 alpha-3, ...],
        "sanctioned": bool,
        "pep": bool,
        "status": str,               # e.g. "active", "inactive"
        "risk": {tag: severity},     # provider tags, severity in SEVERITY_LEVELS
        "risk_categories": {category: severity},   # category in RISK_CATEGORIES
        "network_size": int,         # number of related entities known to the provider
        "source_count": int,         # number of distinct data sources behind the profile
        "company_type": str,
        "registration_date": str,
        "relationship_counts": {"shareholders": int, "subsidiaries": int, "directors": int},
        "trade_counts": {"sent": int, "received": int},
        "identifiers": [{"type": str, "value": str}],  # types: ofac_sdn, tax_id, lei, registration, ...
    }

Connections (``traverse`` and ``watchlist`` output)::

    {"data": [{"source": entity_id, "target": Node, "path": [{"entity": Node, "relationship": str}]}]}

    Node = {"id", "name", "name_en", "type", "countries", "sanctioned", "pep", "risk", "degree"}
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from abc import ABC, abstractmethod
from typing import Any, Awaitable, Callable, Optional

from backend.config import Settings
from backend.db import CacheDB

logger = logging.getLogger(__name__)

SEVERITY_LEVELS = ("critical", "high", "medium", "low")
SEVERITY_ORDER = {level: i for i, level in enumerate(SEVERITY_LEVELS)}

RISK_CATEGORIES = (
    "sanctions",
    "export_controls",
    "state_ownership",
    "political_exposure",
    "forced_labor",
    "adverse_media",
    "regulatory_action",
    "ownership_risk",
)


def highest_severity(levels: Any) -> str:
    """Return the most severe level in an iterable of levels, or "none"."""
    best = "none"
    best_order = len(SEVERITY_LEVELS)
    for level in levels:
        order = SEVERITY_ORDER.get(level, len(SEVERITY_LEVELS))
        if order < best_order:
            best_order, best = order, level
    return best


def empty_profile(entity_id: str) -> dict[str, Any]:
    return {
        "id": entity_id,
        "name": "",
        "name_en": "",
        "type": "company",
        "countries": [],
        "sanctioned": False,
        "pep": False,
        "status": "",
        "risk": {},
        "risk_categories": {},
        "network_size": 0,
        "source_count": 0,
        "company_type": "",
        "registration_date": "",
        "relationship_counts": {"shareholders": 0, "subsidiaries": 0, "directors": 0},
        "trade_counts": {"sent": 0, "received": 0},
        "identifiers": [],
    }


class EntityProvider(ABC):
    """Interface every entity-data provider implements. Outputs follow the module docstring."""

    name: str = "base"

    @abstractmethod
    async def resolve(self, name: str, country: str, address: str) -> list[dict[str, Any]]:
        """Match an input row to provider entities, best match first."""

    @abstractmethod
    async def get_entity(self, entity_id: str) -> dict[str, Any]:
        """Full risk profile for one entity."""

    @abstractmethod
    async def traverse(self, entity_id: str) -> dict[str, Any]:
        """Ownership / control network around the entity."""

    @abstractmethod
    async def watchlist(self, entity_id: str) -> dict[str, Any]:
        """Paths from the entity to sanctioned or politically exposed entities."""

    async def close(self) -> None:
        return None


def _cache_key(provider: str, endpoint: str, entity_id: Optional[str], params: dict) -> str:
    raw = provider + endpoint + (entity_id or "") + json.dumps(params, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def _is_rate_limit(e: Exception) -> bool:
    status = getattr(e, "status_code", None)
    if status is None:
        status = getattr(getattr(e, "response", None), "status_code", None)
    if status is not None:
        return status == 429
    return "429" in str(e)


# [ADR-2.11][ADR-5.5] Cache-through: check cache → call provider on miss → store normalized result
class CachedProvider:
    """Wraps any EntityProvider with SQLite caching, a concurrency limit and 429 backoff."""

    def __init__(self, provider: EntityProvider, settings: Settings, cache: CacheDB):
        self._provider = provider
        self._settings = settings
        self._cache = cache
        self._semaphore = asyncio.Semaphore(settings.concurrency_limit)

    @property
    def name(self) -> str:
        return self._provider.name

    async def _call(self, fn: Callable[..., Awaitable[Any]], *args: Any) -> Any:
        for attempt in range(self._settings.max_retries + 1):
            async with self._semaphore:
                try:
                    return await fn(*args)
                except Exception as e:
                    if _is_rate_limit(e) and attempt < self._settings.max_retries:
                        delay = self._settings.retry_base_delay * (2 ** attempt)
                        logger.warning(
                            "Rate limited (429), retry in %.1fs (attempt %d/%d)",
                            delay, attempt + 1, self._settings.max_retries,
                        )
                        await asyncio.sleep(delay)
                        continue
                    raise

    async def _cached(
        self,
        endpoint: str,
        entity_id: Optional[str],
        params: dict,
        tenant_id: str,
        fetch: Callable[[], Awaitable[Any]],
    ) -> Any:
        key = _cache_key(self._provider.name, endpoint, entity_id, params)
        cached = await self._cache.get(tenant_id, key)
        if cached is not None:
            return cached
        data = await self._call(fetch)
        await self._cache.put(tenant_id, key, endpoint, entity_id, data, ttl_days=self._settings.cache_ttl_days)
        return data

    async def resolve_entity(
        self, name: str, country: str, address: str, tenant_id: str = "default",
    ) -> dict[str, Any]:
        params = {"name": name, "country": country, "address": address}

        async def fetch() -> dict[str, Any]:
            matches = await self._provider.resolve(name, country, address)
            return {"input": params, "matches": matches}

        return await self._cached("resolution", None, params, tenant_id, fetch)

    async def get_entity(self, entity_id: str, tenant_id: str = "default") -> dict[str, Any]:
        return await self._cached(
            "entity", entity_id, {}, tenant_id, lambda: self._provider.get_entity(entity_id),
        )

    async def traverse(self, entity_id: str, tenant_id: str = "default") -> dict[str, Any]:
        return await self._cached(
            "traversal", entity_id, {}, tenant_id, lambda: self._provider.traverse(entity_id),
        )

    async def watchlist(self, entity_id: str, tenant_id: str = "default") -> dict[str, Any]:
        return await self._cached(
            "watchlist", entity_id, {}, tenant_id, lambda: self._provider.watchlist(entity_id),
        )

    async def close(self) -> None:
        await self._provider.close()
