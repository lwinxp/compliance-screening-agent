from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import aiosqlite

# [ADR-2.2] SQLite persistence — single file, zero infrastructure, ACID
SCHEMA = """
CREATE TABLE IF NOT EXISTS provider_cache (
    tenant_id   TEXT NOT NULL DEFAULT 'default',
    cache_key   TEXT NOT NULL,
    endpoint    TEXT NOT NULL,
    entity_id   TEXT,
    response    TEXT NOT NULL,
    cached_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    ttl_days    INTEGER DEFAULT 7,
    PRIMARY KEY (tenant_id, cache_key)  -- [ADR-2.3] Tenant isolation via composite key
);

CREATE TABLE IF NOT EXISTS ai_cache (
    tenant_id   TEXT NOT NULL DEFAULT 'default',
    cache_key   TEXT NOT NULL,
    skill       TEXT NOT NULL,
    entity_id   TEXT,
    output      TEXT NOT NULL,
    model       TEXT NOT NULL,
    tokens_used INTEGER,
    cached_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (tenant_id, cache_key)
);

CREATE TABLE IF NOT EXISTS agent_traces (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id   TEXT NOT NULL,
    step        TEXT NOT NULL,
    entity_id   TEXT,
    model       TEXT,
    tokens_in   INTEGER DEFAULT 0,
    tokens_out  INTEGER DEFAULT 0,
    latency_ms  INTEGER DEFAULT 0,
    cache_hit   BOOLEAN DEFAULT FALSE,
    error       TEXT,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS agent_runs (
    tenant_id   TEXT PRIMARY KEY,
    status      TEXT NOT NULL DEFAULT 'idle',
    step        TEXT,
    progress    INTEGER DEFAULT 0,
    total       INTEGER DEFAULT 0,
    error       TEXT,
    started_at  TIMESTAMP,
    completed_at TIMESTAMP,
    updated_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- [ADR-2.9] Normalized data model — queryable columns, per-step status/error
CREATE TABLE IF NOT EXISTS entity_results (
    tenant_id               TEXT NOT NULL,
    input_name              TEXT NOT NULL,
    input_address           TEXT DEFAULT '',
    input_country           TEXT DEFAULT '',
    entity_id               TEXT,
    match_strength          TEXT,
    match_score             REAL,
    resolution_status       TEXT NOT NULL DEFAULT 'pending',
    resolution_error        TEXT,
    matched_name            TEXT,
    name_en                 TEXT,
    entity_type             TEXT,
    sanctioned              BOOLEAN,
    pep                     BOOLEAN,
    entity_status           TEXT,
    risk_level              TEXT,
    risk_count              INTEGER DEFAULT 0,
    top_risk_tags_critical  TEXT DEFAULT '',
    top_risk_tags_high      TEXT DEFAULT '',
    countries               TEXT DEFAULT '',
    country_count           INTEGER DEFAULT 0,
    network_size            INTEGER DEFAULT 0,
    source_count            INTEGER DEFAULT 0,
    company_type            TEXT,
    registration_date       TEXT,
    shareholders            INTEGER DEFAULT 0,
    subsidiaries            INTEGER DEFAULT 0,
    directors               INTEGER DEFAULT 0,
    trade_sent              INTEGER DEFAULT 0,
    trade_received          INTEGER DEFAULT 0,
    ofac_sdn_number         TEXT DEFAULT '',
    tax_id                  TEXT DEFAULT '',
    other_identifiers       TEXT DEFAULT '',
    profile_status          TEXT NOT NULL DEFAULT 'pending',
    profile_error           TEXT,
    traversal_status        TEXT NOT NULL DEFAULT 'pending',
    traversal_error         TEXT,
    watchlist_hits          INTEGER DEFAULT 0,
    watchlist_status        TEXT NOT NULL DEFAULT 'pending',
    watchlist_error         TEXT,
    opensanctions_match     BOOLEAN,
    opensanctions_score     REAL,
    opensanctions_datasets  TEXT DEFAULT '',
    opensanctions_status    TEXT NOT NULL DEFAULT 'pending',
    opensanctions_error     TEXT,
    ai_action               TEXT,
    ai_narrative            TEXT,
    ai_key_findings         TEXT DEFAULT '',
    ai_evidence_gaps        TEXT DEFAULT '',
    ai_status               TEXT NOT NULL DEFAULT 'pending',
    ai_error                TEXT,
    created_at              TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (tenant_id, input_name)
);

CREATE TABLE IF NOT EXISTS pipeline_steps (
    tenant_id       TEXT NOT NULL,
    step            TEXT NOT NULL,
    started_at      TIMESTAMP,
    completed_at    TIMESTAMP,
    PRIMARY KEY (tenant_id, step)
);
"""


class CacheDB:
    def __init__(self, db_path: Path):
        self._db_path = db_path
        self._db: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(str(self._db_path))
        self._db.row_factory = aiosqlite.Row
        await self._db.executescript(SCHEMA)
        await self._db.commit()

    async def close(self) -> None:
        if self._db:
            await self._db.close()
            self._db = None

    async def get(self, tenant_id: str, cache_key: str) -> dict[str, Any] | None:
        assert self._db is not None
        cursor = await self._db.execute(
            """SELECT response FROM provider_cache
               WHERE tenant_id = ? AND cache_key = ?
               AND cached_at > datetime('now', '-' || ttl_days || ' days')""",
            (tenant_id, cache_key),
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        return json.loads(row[0])

    async def put(
        self,
        tenant_id: str,
        cache_key: str,
        endpoint: str,
        entity_id: str | None,
        response: dict[str, Any],
        ttl_days: int = 7,
    ) -> None:
        assert self._db is not None
        await self._db.execute(
            """INSERT OR REPLACE INTO provider_cache
               (tenant_id, cache_key, endpoint, entity_id, response, ttl_days)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (tenant_id, cache_key, endpoint, entity_id, json.dumps(response), ttl_days),
        )
        await self._db.commit()

    async def clear(self, tenant_id: str) -> None:
        assert self._db is not None
        await self._db.execute("DELETE FROM provider_cache WHERE tenant_id = ?", (tenant_id,))
        await self._db.execute("DELETE FROM ai_cache WHERE tenant_id = ?", (tenant_id,))
        await self._db.execute("DELETE FROM entity_results WHERE tenant_id = ?", (tenant_id,))
        await self._db.execute("DELETE FROM pipeline_steps WHERE tenant_id = ?", (tenant_id,))
        await self._db.commit()

    async def get_all(
        self, tenant_id: str, endpoint: str
    ) -> list[dict[str, Any]]:
        assert self._db is not None
        cursor = await self._db.execute(
            """SELECT entity_id, response FROM provider_cache
               WHERE tenant_id = ? AND endpoint = ?
               AND cached_at > datetime('now', '-' || ttl_days || ' days')""",
            (tenant_id, endpoint),
        )
        rows = await cursor.fetchall()
        return [
            {"entity_id": r[0], "response": json.loads(r[1])}
            for r in rows
        ]

    async def get_ai(self, tenant_id: str, cache_key: str) -> dict[str, Any] | None:
        assert self._db is not None
        cursor = await self._db.execute(
            "SELECT output FROM ai_cache WHERE tenant_id = ? AND cache_key = ?",
            (tenant_id, cache_key),
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        return json.loads(row[0])

    async def put_ai(
        self,
        tenant_id: str,
        cache_key: str,
        skill: str,
        entity_id: str | None,
        output: dict[str, Any],
        model: str,
        tokens_used: int | None = None,
    ) -> None:
        assert self._db is not None
        await self._db.execute(
            """INSERT OR REPLACE INTO ai_cache
               (tenant_id, cache_key, skill, entity_id, output, model, tokens_used)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (tenant_id, cache_key, skill, entity_id, json.dumps(output), model, tokens_used),
        )
        await self._db.commit()

    async def get_all_ai(self, tenant_id: str, skill: str) -> list[dict[str, Any]]:
        assert self._db is not None
        cursor = await self._db.execute(
            "SELECT entity_id, output FROM ai_cache WHERE tenant_id = ? AND skill = ?",
            (tenant_id, skill),
        )
        rows = await cursor.fetchall()
        return [
            {"entity_id": r[0], "output": json.loads(r[1])}
            for r in rows
        ]

    async def log_trace(
        self,
        tenant_id: str,
        step: str,
        entity_id: str | None = None,
        model: str | None = None,
        tokens_in: int = 0,
        tokens_out: int = 0,
        latency_ms: int = 0,
        cache_hit: bool = False,
        error: str | None = None,
    ) -> None:
        assert self._db is not None
        await self._db.execute(
            """INSERT INTO agent_traces
               (tenant_id, step, entity_id, model, tokens_in, tokens_out, latency_ms, cache_hit, error)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (tenant_id, step, entity_id, model, tokens_in, tokens_out, latency_ms, cache_hit, error),
        )
        await self._db.commit()

    async def get_traces(self, tenant_id: str) -> list[dict[str, Any]]:
        assert self._db is not None
        cursor = await self._db.execute(
            """SELECT step, entity_id, model, tokens_in, tokens_out, latency_ms, cache_hit, error, created_at
               FROM agent_traces WHERE tenant_id = ? ORDER BY id""",
            (tenant_id,),
        )
        rows = await cursor.fetchall()
        return [
            {"step": r[0], "entity_id": r[1], "model": r[2], "tokens_in": r[3],
             "tokens_out": r[4], "latency_ms": r[5], "cache_hit": bool(r[6]),
             "error": r[7], "created_at": r[8]}
            for r in rows
        ]

    async def set_agent_status(
        self, tenant_id: str, status: str,
        step: str | None = None, progress: int = 0, total: int = 0,
        error: str | None = None,
    ) -> None:
        assert self._db is not None
        if status == "running":
            await self._db.execute(
                """INSERT OR REPLACE INTO agent_runs
                   (tenant_id, status, step, progress, total, error, started_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)""",
                (tenant_id, status, step, progress, total, error),
            )
        elif status == "complete":
            await self._db.execute(
                """UPDATE agent_runs SET status = ?, step = ?, progress = ?, total = ?,
                   completed_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                   WHERE tenant_id = ?""",
                (status, step, progress, total, tenant_id),
            )
        else:
            await self._db.execute(
                """INSERT OR REPLACE INTO agent_runs
                   (tenant_id, status, step, progress, total, error, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)""",
                (tenant_id, status, step, progress, total, error),
            )
        await self._db.commit()

    async def get_agent_status(self, tenant_id: str) -> dict[str, Any] | None:
        assert self._db is not None
        cursor = await self._db.execute(
            "SELECT status, step, progress, total, error, started_at, completed_at FROM agent_runs WHERE tenant_id = ?",
            (tenant_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        return {
            "status": row[0], "step": row[1], "progress": row[2],
            "total": row[3], "error": row[4], "started_at": row[5], "completed_at": row[6],
        }

    async def create_entity_row(
        self, tenant_id: str, input_name: str, input_address: str = "", input_country: str = "",
    ) -> None:
        assert self._db is not None
        await self._db.execute(
            """INSERT OR IGNORE INTO entity_results (tenant_id, input_name, input_address, input_country)
               VALUES (?, ?, ?, ?)""",
            (tenant_id, input_name, input_address, input_country),
        )
        await self._db.commit()

    async def update_entity_step(
        self, tenant_id: str, input_name: str, step: str,
        status: str = "success", error: str | None = None, **fields: Any,
    ) -> None:
        assert self._db is not None
        updates: list[str] = [f"{step}_status = ?", f"{step}_error = ?"]
        params: list[Any] = [status, error]
        for col, val in fields.items():
            updates.append(f"{col} = ?")
            params.append(val)
        params.extend([tenant_id, input_name])
        await self._db.execute(
            f"UPDATE entity_results SET {', '.join(updates)} WHERE tenant_id = ? AND input_name = ?",
            params,
        )
        await self._db.commit()

    async def get_entity_results(self, tenant_id: str) -> list[dict[str, Any]]:
        assert self._db is not None
        cursor = await self._db.execute(
            "SELECT * FROM entity_results WHERE tenant_id = ? ORDER BY input_name",
            (tenant_id,),
        )
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    async def get_entity_errors(self, tenant_id: str) -> list[dict[str, Any]]:
        assert self._db is not None
        cursor = await self._db.execute(
            """SELECT * FROM entity_results WHERE tenant_id = ? AND (
                resolution_status = 'failed' OR profile_status = 'failed' OR
                traversal_status = 'failed' OR watchlist_status = 'failed' OR
                opensanctions_status = 'failed' OR ai_status = 'failed'
            ) ORDER BY input_name""",
            (tenant_id,),
        )
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    async def step_started(self, tenant_id: str, step: str) -> None:
        assert self._db is not None
        await self._db.execute(
            """INSERT OR REPLACE INTO pipeline_steps (tenant_id, step, started_at)
               VALUES (?, ?, CURRENT_TIMESTAMP)""",
            (tenant_id, step),
        )
        await self._db.commit()

    async def step_completed(self, tenant_id: str, step: str) -> None:
        assert self._db is not None
        await self._db.execute(
            "UPDATE pipeline_steps SET completed_at = CURRENT_TIMESTAMP WHERE tenant_id = ? AND step = ?",
            (tenant_id, step),
        )
        await self._db.commit()

    async def get_pipeline_steps(self, tenant_id: str) -> list[dict[str, Any]]:
        assert self._db is not None
        cursor = await self._db.execute(
            "SELECT step, started_at, completed_at FROM pipeline_steps WHERE tenant_id = ? ORDER BY started_at",
            (tenant_id,),
        )
        rows = await cursor.fetchall()
        return [{"step": r[0], "started_at": r[1], "completed_at": r[2]} for r in rows]

    async def list_tenants(self) -> list[str]:
        assert self._db is not None
        cursor = await self._db.execute(
            """SELECT DISTINCT tenant_id FROM (
                SELECT tenant_id FROM provider_cache
                UNION SELECT tenant_id FROM entity_results
            ) ORDER BY tenant_id"""
        )
        rows = await cursor.fetchall()
        return [r[0] for r in rows]
