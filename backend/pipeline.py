from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Callable, Optional

from backend.config import Settings
from backend.db import CacheDB
from backend.extract import extract_profile_fields, extract_watchlist_fields, extract_opensanctions_fields
from backend.ingest import EntityRow
from backend.opensanctions_client import OpenSanctionsClient, OpenSanctionsCreditError
from backend.providers import CachedProvider, make_cached_provider

logger = logging.getLogger(__name__)

ProgressCallback = Optional[Callable[[str, int, int], None]]


@dataclass
class ResolvedEntity:
    input_row: EntityRow
    entity_id: Optional[str] = None
    match_strength: Optional[str] = None
    score: Optional[float] = None
    resolution_raw: Optional[dict] = None
    profile_raw: Optional[dict] = None
    traversal_raw: Optional[dict] = None
    watchlist_raw: Optional[dict] = None
    opensanctions_raw: Optional[dict] = None
    error: Optional[str] = None


@dataclass
class PipelineResult:
    entities: list[ResolvedEntity] = field(default_factory=list)
    resolved_count: int = 0
    failed_count: int = 0


# [ADR-5.3] Batched processing — 3 concurrent to respect provider API rate limits
BATCH_SIZE = 3


async def _run_batched(coros: list, batch_size: int = BATCH_SIZE) -> list:
    results = []
    for i in range(0, len(coros), batch_size):
        batch = coros[i:i + batch_size]
        results.extend(await asyncio.gather(*batch))
    return results


async def run_pipeline(
    entities: list[EntityRow],
    settings: Settings,
    cache: CacheDB,
    tenant_id: str = "default",
    on_progress: ProgressCallback = None,
) -> PipelineResult:
    client = make_cached_provider(settings, cache, tenant_id)
    result = PipelineResult()

    for row in entities:
        await cache.create_entity_row(tenant_id, row.name, row.address, row.country)

    await cache.step_started(tenant_id, "resolve")
    result.entities = await _step_resolve(client, entities, tenant_id, cache, on_progress)
    await cache.step_completed(tenant_id, "resolve")
    result.resolved_count = sum(1 for e in result.entities if e.entity_id)
    result.failed_count = sum(1 for e in result.entities if not e.entity_id)
    logger.info("Resolution: %d resolved, %d failed", result.resolved_count, result.failed_count)

    successful = [e for e in result.entities if e.entity_id]

    await cache.step_started(tenant_id, "profiles")
    await _step_profiles(client, successful, tenant_id, cache, on_progress)
    await cache.step_completed(tenant_id, "profiles")

    await cache.step_started(tenant_id, "traversals")
    await _step_traversals(client, successful, tenant_id, cache, on_progress)
    await cache.step_completed(tenant_id, "traversals")

    await cache.step_started(tenant_id, "watchlists")
    await _step_watchlists(client, successful, tenant_id, cache, on_progress)
    await cache.step_completed(tenant_id, "watchlists")

    os_client = OpenSanctionsClient(settings, cache)
    if os_client.available:
        await cache.step_started(tenant_id, "opensanctions")
        await _step_opensanctions(os_client, successful, tenant_id, cache, on_progress)
        await cache.step_completed(tenant_id, "opensanctions")
        await os_client.close()

    await client.close()
    return result


async def _step_resolve(
    client: CachedProvider,
    entities: list[EntityRow],
    tenant_id: str,
    cache: CacheDB,
    on_progress: ProgressCallback,
) -> list[ResolvedEntity]:
    completed = 0

    async def resolve_one(row: EntityRow) -> ResolvedEntity:
        nonlocal completed
        re = ResolvedEntity(input_row=row)
        try:
            data = await client.resolve_entity(
                name=row.name, country=row.country, address=row.address,
                tenant_id=tenant_id,
            )
            matches = data.get("matches") or []
            if matches:
                top = matches[0]
                re.entity_id = top.get("entity_id")
                re.match_strength = top.get("match_strength")
                re.score = top.get("score")
                # [ADR-2.10] Persist step result to entity_results
                await cache.update_entity_step(
                    tenant_id, row.name, "resolution", "success",
                    entity_id=re.entity_id, match_strength=re.match_strength, match_score=re.score,
                )
            else:
                await cache.update_entity_step(tenant_id, row.name, "resolution", "failed", error="No match found — try alternative name or spelling")
            re.resolution_raw = data
        except Exception as e:
            logger.error("Resolution failed for %s: %s", row.name, e)
            re.error = str(e)
            await cache.update_entity_step(tenant_id, row.name, "resolution", "failed", error=str(e))
        completed += 1
        if on_progress:
            on_progress("resolve", completed, len(entities))
        return re

    return list(await _run_batched([resolve_one(row) for row in entities]))


async def _step_profiles(
    client: CachedProvider,
    entities: list[ResolvedEntity],
    tenant_id: str,
    cache: CacheDB,
    on_progress: ProgressCallback,
) -> None:
    completed = 0

    async def fetch_one(entity: ResolvedEntity) -> None:
        nonlocal completed
        try:
            entity.profile_raw = await client.get_entity(
                entity.entity_id, tenant_id=tenant_id,
            )
            fields = extract_profile_fields(entity.profile_raw)
            await cache.update_entity_step(tenant_id, entity.input_row.name, "profile", "success", **fields)
        except Exception as e:
            logger.error("Profile fetch failed for %s: %s", entity.entity_id, e)
            await cache.update_entity_step(tenant_id, entity.input_row.name, "profile", "failed", error=str(e))
        completed += 1
        if on_progress:
            on_progress("profiles", completed, len(entities))

    await _run_batched([fetch_one(e) for e in entities])


async def _step_traversals(
    client: CachedProvider,
    entities: list[ResolvedEntity],
    tenant_id: str,
    cache: CacheDB,
    on_progress: ProgressCallback,
) -> None:
    completed = 0

    async def traverse_one(entity: ResolvedEntity) -> None:
        nonlocal completed
        try:
            entity.traversal_raw = await client.traverse(entity.entity_id, tenant_id=tenant_id)
            await cache.update_entity_step(tenant_id, entity.input_row.name, "traversal", "success")
        except Exception as e:
            logger.error("Traversal failed for %s: %s", entity.entity_id, e)
            await cache.update_entity_step(tenant_id, entity.input_row.name, "traversal", "failed", error=str(e))
        completed += 1
        if on_progress:
            on_progress("traversals", completed, len(entities))

    await _run_batched([traverse_one(e) for e in entities])


async def _step_watchlists(
    client: CachedProvider,
    entities: list[ResolvedEntity],
    tenant_id: str,
    cache: CacheDB,
    on_progress: ProgressCallback,
) -> None:
    completed = 0

    async def watchlist_one(entity: ResolvedEntity) -> None:
        nonlocal completed
        try:
            entity.watchlist_raw = await client.watchlist(entity.entity_id, tenant_id=tenant_id)
            fields = extract_watchlist_fields(entity.watchlist_raw)
            await cache.update_entity_step(tenant_id, entity.input_row.name, "watchlist", "success", **fields)
        except Exception as e:
            logger.error("Watchlist failed for %s: %s", entity.entity_id, e)
            await cache.update_entity_step(tenant_id, entity.input_row.name, "watchlist", "failed", error=str(e))
        completed += 1
        if on_progress:
            on_progress("watchlists", completed, len(entities))

    await _run_batched([watchlist_one(e) for e in entities])


async def _step_opensanctions(
    client: OpenSanctionsClient,
    entities: list[ResolvedEntity],
    tenant_id: str,
    cache: CacheDB,
    on_progress: ProgressCallback,
) -> None:
    completed = 0

    credits_exhausted = False

    async def match_one(entity: ResolvedEntity) -> None:
        nonlocal completed, credits_exhausted
        if credits_exhausted:
            await cache.update_entity_step(tenant_id, entity.input_row.name, "opensanctions", "skipped", error="OpenSanctions credits exhausted")
            completed += 1
            if on_progress:
                on_progress("opensanctions", completed, len(entities))
            return
        try:
            entity_type = (entity.profile_raw or {}).get("type", "company")
            schema = "Person" if entity_type == "person" else "Company"
            countries = (entity.profile_raw or {}).get("countries") or []
            entity.opensanctions_raw = await client.match_entity(
                name=entity.input_row.name,
                schema=schema,
                countries=countries[:5],
                tenant_id=tenant_id,
                entity_id=entity.entity_id,
            )
            fields = extract_opensanctions_fields(entity.opensanctions_raw)
            await cache.update_entity_step(tenant_id, entity.input_row.name, "opensanctions", "success", **fields)
        except OpenSanctionsCreditError as e:
            logger.error("OpenSanctions credits exhausted: %s", e)
            credits_exhausted = True
            await cache.update_entity_step(tenant_id, entity.input_row.name, "opensanctions", "failed", error="OpenSanctions credits exhausted")
        except Exception as e:
            logger.error("OpenSanctions match failed for %s: %s", entity.entity_id, e)
            await cache.update_entity_step(tenant_id, entity.input_row.name, "opensanctions", "failed", error=str(e))
        completed += 1
        if on_progress:
            on_progress("opensanctions", completed, len(entities))

    await _run_batched([match_one(e) for e in entities])
