from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from typing import Any, Optional

import httpx

from backend.config import Settings
from backend.db import CacheDB

logger = logging.getLogger(__name__)

API_BASE = "https://api.opensanctions.org"


class OpenSanctionsCreditError(Exception):
    pass


def _cache_key(name: str, schema: str, countries: list[str]) -> str:
    raw = "opensanctions" + name + schema + json.dumps(sorted(countries))
    return hashlib.sha256(raw.encode()).hexdigest()


# [ADR-2.8] External enrichment — OpenSanctions independent sanctions cross-reference
class OpenSanctionsClient:
    def __init__(self, settings: Settings, cache: CacheDB):
        self._api_key = settings.opensanctions_api_key
        self._cache = cache
        self._semaphore = asyncio.Semaphore(settings.concurrency_limit)
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def available(self) -> bool:
        return bool(self._api_key)

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=API_BASE,
                headers={"Authorization": f"ApiKey {self._api_key}"},
                timeout=30.0,
            )
        return self._client

    async def match_entity(
        self,
        name: str,
        schema: str = "Company",
        countries: Optional[list[str]] = None,
        tenant_id: str = "default",
        entity_id: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        if not self._api_key:
            return None

        countries = countries or []
        key = _cache_key(name, schema, countries)

        cached = await self._cache.get(tenant_id, key)
        if cached is not None:
            return cached

        properties: dict[str, Any] = {"name": [name]}
        if countries:
            properties["nationality"] = countries

        payload = {
            "queries": {
                "q1": {
                    "schema": schema,
                    "properties": properties,
                }
            }
        }

        async with self._semaphore:
            try:
                client = await self._get_client()
                resp = await client.post("/match/default", json=payload)
                if resp.status_code in (402, 429):
                    raise OpenSanctionsCreditError(f"OpenSanctions API {resp.status_code}: {resp.text[:200]}")
                resp.raise_for_status()
            except OpenSanctionsCreditError:
                raise
            except Exception as e:
                logger.warning("OpenSanctions match failed for %s: %s", name, e)
                return None

        body = resp.json()
        results = body.get("responses", {}).get("q1", {}).get("results", [])

        if not results:
            data: dict[str, Any] = {
                "matched": False,
                "score": 0.0,
                "datasets": [],
                "caption": "",
                "topics": [],
                "entity_url": "",
            }
        else:
            top = results[0]
            os_id = top.get("id", "")
            data = {
                "matched": top.get("match", False),
                "score": round(top.get("score", 0.0), 3),
                "datasets": top.get("datasets", []),
                "caption": top.get("caption", ""),
                "topics": (top.get("properties") or {}).get("topics", []),
                "entity_url": f"https://www.opensanctions.org/entities/{os_id}/" if os_id else "",
            }

        await self._cache.put(tenant_id, key, "opensanctions", entity_id, data)
        return data

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
