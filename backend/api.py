from __future__ import annotations

import asyncio
import hashlib
import logging
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict

from fastapi import FastAPI, BackgroundTasks, HTTPException, Query, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware

import re

from backend.config import get_settings, Settings
from backend.db import CacheDB
from backend.ingest import load_file
from backend.pipeline import run_pipeline
from backend.agent import run_agent
from backend.models import (
    AgentStatusResponse,
    EntityBrief,
    EntitySummaryResponse,
    ExecutiveSummary,
    NetworkGraphResponse,
    RiskMatrixResponse,
    SummaryStats,
)
from backend.transforms import (
    build_network_graph,
    build_risk_matrix,
    build_summary,
    entity_to_summary,
    node_from_entity,
    risk_sort_key,
)

logger = logging.getLogger(__name__)

cache: CacheDB | None = None
settings: Settings | None = None

pipeline_status: Dict[str, Dict[str, Any]] = {}



@asynccontextmanager
async def lifespan(app: FastAPI):
    global cache, settings
    settings = get_settings()
    cache = CacheDB(settings.db_path)
    await cache.connect()
    yield
    await cache.close()


app = FastAPI(
    title="Compliance Screening Agent API",
    description="AI-powered entity screening and risk analysis",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# [ADR-7.5] Tenant ID validation — prevents path traversal, SQL injection
_TENANT_RE = re.compile(r"^[a-zA-Z0-9_.\- ]{1,128}$")


@app.middleware("http")
async def validate_tenant_id(request, call_next):
    tid = request.query_params.get("tenant_id")
    if tid and not _TENANT_RE.match(tid):
        from starlette.responses import JSONResponse
        return JSONResponse(status_code=400, content={"detail": "Invalid tenant_id"})
    return await call_next(request)


async def _get_entity_summaries(tenant_id: str) -> list[EntitySummaryResponse]:
    assert cache is not None
    entities = await cache.get_all(tenant_id, "entity")
    resolutions = await cache.get_all(tenant_id, "resolution")
    os_entries = await cache.get_all(tenant_id, "opensanctions")
    entity_rows = await cache.get_entity_results(tenant_id)
    er_by_name = {r["input_name"]: r for r in entity_rows}

    eid_to_resolution: dict[str, dict[str, Any]] = {}
    for r in resolutions:
        input_name = (r["response"].get("input") or {}).get("name")
        for match in (r["response"].get("matches") or []):
            eid = match.get("entity_id")
            if eid:
                eid_to_resolution[eid] = {
                    "match_strength": match.get("match_strength"),
                    "match_score": match.get("score"),
                    "input_name": input_name,
                }

    eid_to_os: dict[str, dict[str, Any]] = {}
    for entry in os_entries:
        eid = entry.get("entity_id")
        if eid:
            eid_to_os[eid] = entry["response"]

    seen_names: set[str] = set()
    summaries: list[EntitySummaryResponse] = []
    for entry in entities:
        profile = entry["response"]
        eid = profile.get("id", entry["entity_id"])
        res_info = eid_to_resolution.get(eid, {})
        input_name = res_info.get("input_name")
        s = entity_to_summary(
            profile,
            match_strength=res_info.get("match_strength"),
            match_score=res_info.get("match_score"),
            input_name=input_name,
            opensanctions_data=eid_to_os.get(eid),
        )
        er = er_by_name.get(input_name or "") or {}
        errors = []
        for step in ("profile", "traversal", "watchlist", "opensanctions", "ai"):
            if er.get(f"{step}_status") == "failed":
                errors.append({"step": step, "error": er.get(f"{step}_error") or "Unknown error"})
        s.pipeline_errors = errors
        summaries.append(s)
        if input_name:
            seen_names.add(input_name)

    for er in entity_rows:
        if er["input_name"] in seen_names:
            continue
        if er["resolution_status"] == "failed":
            summaries.append(EntitySummaryResponse(
                entity_id=f"unresolved:{er['input_name']}",
                name=er["input_name"],
                display_name=er["input_name"],
                type="unknown",
                countries=[er["input_country"]] if er.get("input_country") else [],
                sanctioned=False,
                pep=False,
                risk_level="unknown",
                risk_count=0,
                risk_map={},
                network_size=0,
                resolution_error=er.get("resolution_error") or "No match found",
            ))

    summaries.sort(key=risk_sort_key)
    return summaries


@app.get("/api/entities", response_model=list[EntitySummaryResponse])
async def list_entities(tenant_id: str = Query(default="default")):
    return await _get_entity_summaries(tenant_id)


@app.get("/api/entities/{entity_id}", response_model=EntitySummaryResponse)
async def get_entity(entity_id: str, tenant_id: str = Query(default="default")):
    assert cache is not None
    entities = await cache.get_all(tenant_id, "entity")
    for entry in entities:
        if entry["entity_id"] == entity_id or entry["response"].get("id") == entity_id:
            return entity_to_summary(entry["response"])
    raise HTTPException(status_code=404, detail="Entity not found")


@app.get("/api/network", response_model=NetworkGraphResponse)
async def get_network(tenant_id: str = Query(default="default")):
    assert cache is not None
    entities = await cache.get_all(tenant_id, "entity")
    source_profiles = [e["response"] for e in entities if "id" in e["response"]]
    source_ids = {p["id"] for p in source_profiles}

    traversals = await cache.get_all(tenant_id, "traversal")
    watchlists = await cache.get_all(tenant_id, "watchlist")

    trav_responses = [t["response"] for t in traversals]
    wl_responses = [w["response"] for w in watchlists]

    graph = build_network_graph(source_ids, trav_responses, wl_responses)
    existing = {n.entity_id for n in graph.nodes}
    for profile in source_profiles:
        if profile["id"] not in existing:
            graph.nodes.append(node_from_entity(profile, is_source=True))
    return graph


@app.get("/api/risk-matrix", response_model=RiskMatrixResponse)
async def get_risk_matrix(tenant_id: str = Query(default="default")):
    summaries = await _get_entity_summaries(tenant_id)
    return build_risk_matrix(summaries)


@app.get("/api/summary", response_model=SummaryStats)
async def get_summary(tenant_id: str = Query(default="default")):
    summaries = await _get_entity_summaries(tenant_id)
    return build_summary(summaries)


@app.get("/api/tenants", response_model=list[str])
async def list_tenants():
    assert cache is not None
    return await cache.list_tenants()


async def _run_pipeline_background(tenant_id: str, file_path: Path, filename: str) -> None:
    assert cache is not None and settings is not None
    pipeline_status[tenant_id] = {"status": "running", "step": "loading", "progress": 0, "total": 0}
    try:
        ingest_result = load_file(file_path)
        if ingest_result.is_empty:
            pipeline_status[tenant_id] = {"status": "error", "error": "No valid entities after validation"}
            return
        entities = ingest_result.entities
        pipeline_status[tenant_id]["total"] = len(entities)
        pipeline_status[tenant_id]["step"] = "resolve"

        def on_progress(step: str, current: int, total: int) -> None:
            pipeline_status[tenant_id].update({"step": step, "progress": current, "total": total})

        result = await run_pipeline(
            entities, settings, cache,
            tenant_id=tenant_id,
            on_progress=on_progress,
        )
        pipeline_status[tenant_id] = {
            "status": "complete",
            "resolved": result.resolved_count,
            "failed": result.failed_count,
            "total": result.resolved_count + result.failed_count,
        }
    except Exception as e:
        logger.exception("Pipeline failed for tenant %s", tenant_id)
        pipeline_status[tenant_id] = {"status": "error", "error": str(e)}
    finally:
        file_path.unlink(missing_ok=True)


@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...)):
    assert cache is not None and settings is not None
    file_bytes = await file.read()
    if len(file_bytes) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large (max 5MB)")

    filename = file.filename or "upload.csv"
    suffix = Path(filename).suffix
    if suffix not in (".csv", ".xlsx"):
        raise HTTPException(status_code=400, detail="Only .csv and .xlsx files accepted")

    tmp = Path(tempfile.mktemp(suffix=suffix, dir="data"))
    tmp.write_bytes(file_bytes)

    ingest_result = load_file(tmp)
    warnings = [{"row": w.row, "field": w.field, "message": w.message} for w in ingest_result.warnings]

    if ingest_result.is_empty:
        tmp.unlink(missing_ok=True)
        return {
            "status": "validation_error",
            "filename": filename,
            "entity_count": 0,
            "warnings": warnings,
            "message": "No valid entities found. Check warnings for details.",
        }

    from datetime import datetime
    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    tenant_id = f"{Path(filename).stem}_{ts}"

    asyncio.create_task(_run_pipeline_background(tenant_id, tmp, filename))  # [ADR-2.6] Background task

    return {
        "status": "started",
        "tenant_id": tenant_id,
        "filename": filename,
        "entity_count": len(ingest_result.entities),
        "skipped": ingest_result.skipped_rows,
        "duplicates": ingest_result.duplicate_count,
        "country_normalized": ingest_result.country_normalized_count,
        "warnings": warnings[:10],
    }


@app.get("/api/upload/status/{tenant_id}")
async def upload_status(tenant_id: str):
    status = pipeline_status.get(tenant_id)
    if status is None:
        raise HTTPException(status_code=404, detail="No pipeline running for this tenant")
    return status


async def _run_agent_background(tenant_id: str) -> None:
    assert cache is not None and settings is not None
    try:
        result = await run_agent(tenant_id, cache, settings, top_n=5)
        logger.info(
            "Agent complete for %s: %d briefs, %d tokens",
            tenant_id, len(result.briefs), result.total_tokens,
        )
    except Exception as e:
        logger.exception("Agent failed for tenant %s", tenant_id)
        await cache.set_agent_status(tenant_id, "error", error=str(e))


@app.post("/api/agent/analyze")
async def trigger_agent(tenant_id: str = Query(default="default")):
    assert cache is not None and settings is not None
    if not settings.openrouter_api_key:
        raise HTTPException(status_code=400, detail="OPENROUTER_API_KEY not configured")
    current = await cache.get_agent_status(tenant_id)
    if current and current.get("status") == "running":
        return {"status": "already_running", "tenant_id": tenant_id}
    asyncio.create_task(_run_agent_background(tenant_id))
    return {"status": "started", "tenant_id": tenant_id}


# [ADR-2.12] Extended export status namespacing — separate key to avoid collision
def _ext_key(tenant_id: str) -> str:
    return f"ext:{tenant_id}"


async def _run_agent_extended_background(tenant_id: str) -> None:
    assert cache is not None and settings is not None
    skey = _ext_key(tenant_id)
    try:
        result = await run_agent(tenant_id, cache, settings, top_n=999, status_key=skey)
        logger.info(
            "Extended agent complete for %s: %d briefs, %d tokens",
            tenant_id, len(result.briefs), result.total_tokens,
        )
    except Exception as e:
        logger.exception("Extended agent failed for tenant %s", tenant_id)
        await cache.set_agent_status(skey, "error", error=str(e))


@app.post("/api/agent/analyze-all")
async def trigger_agent_all(tenant_id: str = Query(default="default")):
    assert cache is not None and settings is not None
    if not settings.openrouter_api_key:
        raise HTTPException(status_code=400, detail="OPENROUTER_API_KEY not configured")
    skey = _ext_key(tenant_id)
    current = await cache.get_agent_status(skey)
    if current and current.get("status") == "running":
        return {"status": "already_running", "tenant_id": tenant_id}
    asyncio.create_task(_run_agent_extended_background(tenant_id))
    return {"status": "started", "tenant_id": tenant_id}


@app.get("/api/agent/status-extended/{tenant_id}", response_model=AgentStatusResponse)
async def get_agent_status_extended(tenant_id: str):
    assert cache is not None
    skey = _ext_key(tenant_id)
    db_status = await cache.get_agent_status(skey)
    if db_status:
        return AgentStatusResponse(
            status=db_status["status"],
            step=db_status.get("step"),
            progress=db_status.get("progress"),
            total=db_status.get("total"),
            error=db_status.get("error"),
        )
    return AgentStatusResponse(status="idle")


@app.get("/api/agent/status/{tenant_id}", response_model=AgentStatusResponse)
async def get_agent_status(tenant_id: str):
    assert cache is not None
    db_status = await cache.get_agent_status(tenant_id)
    if db_status:
        return AgentStatusResponse(
            status=db_status["status"],
            step=db_status.get("step"),
            progress=db_status.get("progress"),
            total=db_status.get("total"),
            error=db_status.get("error"),
        )
    existing = await cache.get_all_ai(tenant_id, "brief")
    if existing:
        return AgentStatusResponse(status="complete", progress=len(existing), total=len(existing))
    return AgentStatusResponse(status="idle")


@app.get("/api/agent/briefs", response_model=list[EntityBrief])
async def get_agent_briefs(tenant_id: str = Query(default="default")):
    assert cache is not None
    entries = await cache.get_all_ai(tenant_id, "brief")
    briefs = []
    for entry in entries:
        output = entry["output"]
        briefs.append(EntityBrief(
            entity_id=output.get("entity_id", entry.get("entity_id", "")),
            display_name=output.get("display_name", ""),
            narrative=output.get("narrative", ""),
            action=output.get("action", "INVESTIGATE"),
            key_findings=output.get("key_findings", []),
            evidence_gaps=output.get("evidence_gaps", []),
            model=output.get("model", ""),
        ))
    return briefs


@app.get("/api/agent/summary", response_model=ExecutiveSummary)
async def get_agent_summary(tenant_id: str = Query(default="default")):
    assert cache is not None
    entries = await cache.get_all_ai(tenant_id, "executive_summary")
    if not entries:
        raise HTTPException(status_code=404, detail="No executive summary generated yet")
    output = entries[0]["output"]
    return ExecutiveSummary(
        narrative=output.get("narrative", ""),
        key_findings=output.get("key_findings", []),
        recommendations=output.get("recommendations", []),
        model=output.get("model", ""),
    )


@app.get("/api/agent/traces")
async def get_agent_traces(tenant_id: str = Query(default="default")):
    assert cache is not None
    traces = await cache.get_traces(tenant_id)
    total_tokens = sum(t.get("tokens_out", 0) for t in traces)
    total_latency = sum(t.get("latency_ms", 0) for t in traces)
    cache_hits = sum(1 for t in traces if t.get("cache_hit"))
    cache_misses = sum(1 for t in traces if not t.get("cache_hit"))
    return {
        "traces": traces,
        "summary": {
            "total_steps": len(traces),
            "total_tokens": total_tokens,
            "total_latency_ms": total_latency,
            "cache_hits": cache_hits,
            "cache_misses": cache_misses,
            "tokens_saved_by_cache": 0,
        },
    }


@app.get("/api/export/csv")
async def export_csv(tenant_id: str = Query(default="default"), extended: bool = Query(default=False)):
    assert cache is not None
    from starlette.responses import Response
    from backend.export import build_enriched_csv
    csv_content = await build_enriched_csv(cache, tenant_id)

    db_status = await cache.get_agent_status(tenant_id)
    generated_at = (db_status or {}).get("completed_at", "")
    if generated_at:
        ts = generated_at.replace(" ", "_").replace(":", "")[:15]
    else:
        from datetime import datetime
        ts = datetime.utcnow().strftime("%Y%m%d_%H%M")

    stem = tenant_id.rsplit("_", 1)[0] if "_" in tenant_id else tenant_id
    tag = "extended" if extended else "enriched"
    filename = f"{stem}_{tag}_{ts}.csv"

    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=\"{filename}\""},
    )


@app.get("/api/export/preview")
async def export_preview(tenant_id: str = Query(default="default"), limit: int = Query(default=5)):
    assert cache is not None
    from backend.export import build_enriched_csv
    import csv as csv_mod
    import io
    csv_content = await build_enriched_csv(cache, tenant_id)
    reader = csv_mod.DictReader(io.StringIO(csv_content))
    rows = []
    for i, row in enumerate(reader):
        if i >= limit:
            break
        rows.append(row)
    return {"columns": reader.fieldnames or [], "rows": rows, "total": sum(1 for _ in csv_mod.DictReader(io.StringIO(csv_content)))}


@app.get("/api/pipeline/traces")
async def get_pipeline_traces(tenant_id: str = Query(default="default")):
    assert cache is not None
    endpoints = {}
    for endpoint in ["resolution", "entity", "traversal", "watchlist", "opensanctions"]:
        entries = await cache.get_all(tenant_id, endpoint)
        endpoints[endpoint] = len(entries)
    return {"endpoints": endpoints, "total": sum(endpoints.values()), "opensanctions": endpoints.get("opensanctions", 0)}


@app.get("/api/pipeline/timeline")
async def get_pipeline_timeline(tenant_id: str = Query(default="default")):
    assert cache is not None
    steps = await cache.get_pipeline_steps(tenant_id)
    return {"steps": steps}


@app.get("/api/pipeline/errors")
async def get_pipeline_errors(tenant_id: str = Query(default="default")):
    assert cache is not None
    error_rows = await cache.get_entity_errors(tenant_id)
    errors = []
    for r in error_rows:
        for step in ("resolution", "profile", "traversal", "watchlist", "opensanctions", "ai"):
            if r.get(f"{step}_status") == "failed":
                errors.append({
                    "endpoint": step,
                    "entity_id": r.get("entity_id"),
                    "error": {"step": step, "error": r.get(f"{step}_error", ""), "name": r["input_name"]},
                })
    return {"errors": errors, "total": len(errors)}


@app.get("/api/health")
async def health():
    return {"status": "ok", "cache_connected": cache is not None, "provider": settings.provider if settings else None}


# [ADR-6.7] Serve frontend static files in production (when built)
import os
_frontend_dist = Path(os.path.dirname(__file__)).parent / "frontend" / "dist"
if _frontend_dist.exists():
    from starlette.staticfiles import StaticFiles
    from starlette.responses import FileResponse

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        file_path = _frontend_dist / full_path
        if file_path.is_file():
            return FileResponse(file_path)
        return FileResponse(_frontend_dist / "index.html")

    app.mount("/assets", StaticFiles(directory=str(_frontend_dist / "assets")), name="assets")
