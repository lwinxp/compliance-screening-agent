from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent

from backend.config import Settings
from backend.db import CacheDB
from backend.extract import extract_ai_fields
from backend.prompts import (
    build_entity_brief_prompt,
    build_executive_summary_prompt,
    build_simplified_brief_prompt,
    build_system_prompt,
    get_prompt_hash,
)
from backend.tools import ALL_TOOLS, set_tool_context
from backend.transforms import build_summary, entity_to_summary, risk_sort_key

logger = logging.getLogger(__name__)

ProgressCallback = Optional[Callable[[str, int, int], None]]

LLM_CONCURRENCY = 2
MAX_RETRIES = 2

USER_FRIENDLY_ERRORS = {
    "format_failure": "AI analysis could not produce a structured result. Manual review recommended.",
    "timeout": "AI analysis timed out. The entity may require manual review.",
    "rate_limit": "AI service is temporarily busy. Results will be available on next run.",
}


class CreditExhaustedError(Exception):
    pass


@dataclass
class AgentResult:
    briefs: list[dict[str, Any]] = field(default_factory=list)
    executive_summary: dict[str, Any] | None = None
    model: str = ""
    total_tokens: int = 0
    total_cost_usd: float = 0.0


# [ADR-3.3] Structured JSON output — strict schema enforcement
BRIEF_JSON_SCHEMA = {
    "name": "entity_brief",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "narrative": {"type": "string", "description": "2-3 paragraph risk narrative"},
            "action": {"type": "string", "enum": ["REJECT", "INVESTIGATE", "MONITOR"]},
            "key_findings": {"type": "array", "items": {"type": "string"}},
            "evidence_gaps": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["narrative", "action", "key_findings", "evidence_gaps"],
        "additionalProperties": False,
    },
}

SUMMARY_JSON_SCHEMA = {
    "name": "executive_summary",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "narrative": {"type": "string", "description": "3-4 paragraph executive summary"},
            "key_findings": {"type": "array", "items": {"type": "string"}},
            "recommendations": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["narrative", "key_findings", "recommendations"],
        "additionalProperties": False,
    },
}


# [ADR-3.1][ADR-7.9] OpenRouter LLM with cost guardrails (max_price, sort by price, allow_fallbacks)
def _make_llm(settings: Settings, model: str | None = None) -> ChatOpenAI:
    return ChatOpenAI(
        model=model or settings.openrouter_model,
        openai_api_base="https://openrouter.ai/api/v1",
        openai_api_key=settings.openrouter_api_key,
        temperature=0.1,
        max_tokens=3000,
        extra_body={
            "provider": {
                "allow_fallbacks": True,
                "sort": "price",
                "max_price": {
                    "prompt": settings.openrouter_max_price_prompt,
                    "completion": settings.openrouter_max_price_completion,
                },
            },
        },
    )


def _check_credit_error(e: Exception) -> bool:
    msg = str(e).lower()
    return any(term in msg for term in ["credit", "quota", "insufficient", "402", "payment", "limit exceeded"])


def _extract_json(text: str) -> dict[str, Any] | None:
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:])
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            pass
    return None


def _validate_brief(brief: dict[str, Any], expected_name: str) -> list[str]:
    issues = []
    narrative = brief.get("narrative", "")
    if not narrative or len(narrative) < 50:
        issues.append("Narrative too short")
    if brief.get("action") not in ("REJECT", "INVESTIGATE", "MONITOR"):
        issues.append(f"Invalid action: {brief.get('action')}")
    if not isinstance(brief.get("key_findings"), list):
        issues.append("key_findings not a list")
    return issues


def _clean_brief(brief: dict[str, Any], eid: str, display_name: str, model: str) -> dict[str, Any]:
    brief["entity_id"] = eid
    brief["display_name"] = display_name
    brief["model"] = model
    if brief.get("action") not in ("REJECT", "INVESTIGATE", "MONITOR"):
        brief["action"] = "INVESTIGATE"
    if not isinstance(brief.get("key_findings"), list):
        brief["key_findings"] = []
    if not isinstance(brief.get("evidence_gaps"), list):
        brief["evidence_gaps"] = []
    return brief


def _make_error_brief(eid: str, display_name: str, model: str, error_type: str = "format_failure") -> dict[str, Any]:
    return {
        "entity_id": eid,
        "display_name": display_name,
        "narrative": USER_FRIENDLY_ERRORS.get(error_type, USER_FRIENDLY_ERRORS["format_failure"]),
        "action": "INVESTIGATE",
        "key_findings": [],
        "evidence_gaps": [f"Automated analysis unavailable — {error_type}"],
        "model": model,
    }


async def _call_llm(
    settings: Settings,
    system_prompt: str,
    user_prompt: str,
    schema: dict | None,
    semaphore: asyncio.Semaphore,
    model: str | None = None,
) -> tuple[dict[str, Any] | None, int, int, str]:
    """Call LLM. Returns (parsed_json, tokens, latency_ms, model_used)."""
    use_model = model or settings.openrouter_model
    llm = _make_llm(settings, use_model)

    agent = create_react_agent(llm, ALL_TOOLS)  # [ADR-1.2] LangGraph ReAct agent
    async with semaphore:
        t0 = time.time()
        response = await agent.ainvoke(
            {"messages": [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]},
            config={"recursion_limit": 8},
        )
        latency_ms = int((time.time() - t0) * 1000)

    last_msg = response["messages"][-1]
    content = last_msg.content if hasattr(last_msg, "content") else str(last_msg)
    parsed = _extract_json(content)
    usage = getattr(last_msg, "usage_metadata", None)
    tokens = (usage.get("total_tokens", 0) if isinstance(usage, dict) else 0) if usage else 0
    return parsed, tokens, latency_ms, use_model


# [ADR-3.4] Degrading retry — paid model + full prompt → paid + simplified → free + simplified
async def _generate_one_brief(
    system_prompt: str,
    entity_summary: Any,
    profile: dict[str, Any],
    trav: dict[str, Any] | None,
    wl: dict[str, Any] | None,
    cache: CacheDB,
    tenant_id: str,
    settings: Settings,
    semaphore: asyncio.Semaphore,
    prompt_hash: str,
    opensanctions: dict[str, Any] | None = None,
) -> dict[str, Any]:
    eid = entity_summary.entity_id
    display_name = entity_summary.display_name
    cache_key = hashlib.sha256(f"brief:{eid}:{settings.openrouter_model}:{prompt_hash}".encode()).hexdigest()

    cached = await cache.get_ai(tenant_id, cache_key)
    if cached is not None:
        logger.info("Brief cache hit: %s", display_name)
        await cache.log_trace(tenant_id, "brief", eid, settings.openrouter_model, cache_hit=True)
        return cached

    attempts = [
        (settings.openrouter_model, build_entity_brief_prompt(profile, trav, wl, opensanctions), BRIEF_JSON_SCHEMA),
        (settings.openrouter_model, build_simplified_brief_prompt(profile), BRIEF_JSON_SCHEMA),
        (settings.openrouter_fallback_model, build_simplified_brief_prompt(profile), None),
    ]

    for attempt_idx, (model, user_prompt, schema) in enumerate(attempts):
        try:
            parsed, tokens, latency_ms, model_used = await _call_llm(
                settings, system_prompt, user_prompt, schema, semaphore, model,
            )

            if parsed is not None:
                brief = _clean_brief(parsed, eid, display_name, model_used)
                issues = _validate_brief(brief, display_name)
                if issues and attempt_idx < len(attempts) - 1:
                    logger.warning("Brief validation issues for %s (attempt %d): %s", display_name, attempt_idx + 1, issues)
                    continue
                if issues:
                    brief["evidence_gaps"].extend([f"Quality note: {i}" for i in issues])
                await cache.log_trace(tenant_id, "brief", eid, model_used, tokens_out=tokens, latency_ms=latency_ms)
                await cache.put_ai(tenant_id, cache_key, "brief", eid, brief, model_used, tokens)
                logger.info("Brief: %s → %s (model=%s, attempt=%d, %dms)", display_name, brief["action"], model_used, attempt_idx + 1, latency_ms)
                return brief
            else:
                logger.warning("JSON parse failed for %s (attempt %d, model=%s)", display_name, attempt_idx + 1, model)
                await cache.log_trace(tenant_id, "brief", eid, model, tokens_out=tokens, latency_ms=latency_ms, error="json_parse_failed")

        except Exception as e:
            if _check_credit_error(e):
                logger.error("Credit exhausted during brief for %s: %s", display_name, e)
                raise CreditExhaustedError(f"OpenRouter credits exhausted: {e}") from e
            logger.error("Brief error for %s (attempt %d): %s", display_name, attempt_idx + 1, e)
            await cache.log_trace(tenant_id, "brief", eid, model, error=str(e))

    error_brief = _make_error_brief(eid, display_name, settings.openrouter_model)
    await cache.put_ai(tenant_id, cache_key, "brief", eid, error_brief, settings.openrouter_model, 0)
    return error_brief


async def run_agent(
    tenant_id: str,
    cache: CacheDB,
    settings: Settings,
    top_n: int = 5,
    on_progress: ProgressCallback = None,
    status_key: str | None = None,
) -> AgentResult:
    skey = status_key or tenant_id
    set_tool_context(cache, tenant_id)
    result = AgentResult(model=settings.openrouter_model)
    prompt_hash = get_prompt_hash()

    step_name = "ai_extended" if skey != tenant_id else "ai_briefs"
    await cache.step_started(tenant_id, step_name)
    await cache.set_agent_status(skey, "running", step="loading", total=top_n)

    entities_raw = await cache.get_all(tenant_id, "entity")
    if not entities_raw:
        logger.warning("No cached entities for tenant %s", tenant_id)
        await cache.set_agent_status(skey, "error", error="No entity data found")
        return result

    resolutions_raw = await cache.get_all(tenant_id, "resolution")
    eid_to_input: dict[str, str] = {}
    for r in resolutions_raw:
        input_name = (r["response"].get("input") or {}).get("name")
        for match in r["response"].get("matches") or []:
            eid = match.get("entity_id")
            if eid and input_name:
                eid_to_input[eid] = input_name

    summaries = []
    for entry in entities_raw:
        profile = entry["response"]
        eid = profile.get("id", entry["entity_id"])
        summaries.append(entity_to_summary(profile, input_name=eid_to_input.get(eid)))
    summaries.sort(key=risk_sort_key)

    stats = build_summary(summaries)

    system_prompt = build_system_prompt()
    semaphore = asyncio.Semaphore(settings.llm_concurrency)

    traversals = {e["entity_id"]: e["response"] for e in await cache.get_all(tenant_id, "traversal")}
    watchlists = {e["entity_id"]: e["response"] for e in await cache.get_all(tenant_id, "watchlist")}
    os_entries = {e["entity_id"]: e["response"] for e in await cache.get_all(tenant_id, "opensanctions") if e.get("entity_id")}
    profiles_by_eid = {}
    for e in entities_raw:
        eid = e["response"].get("id", e["entity_id"])
        profiles_by_eid[eid] = e["response"]

    top_entities = summaries[:top_n]
    await cache.set_agent_status(skey, "running", step="briefs", total=len(top_entities))

    completed = 0

    async def gen_and_track(entity_summary: Any) -> dict[str, Any]:
        nonlocal completed
        eid = entity_summary.entity_id
        input_name = eid_to_input.get(eid, entity_summary.display_name)
        profile = profiles_by_eid.get(eid)
        if not profile:
            return _make_error_brief(eid, entity_summary.display_name, settings.openrouter_model)
        brief = await _generate_one_brief(
            system_prompt, entity_summary, profile,
            traversals.get(eid), watchlists.get(eid),
            cache, tenant_id, settings, semaphore, prompt_hash,
            opensanctions=os_entries.get(eid),
        )
        is_error = brief.get("narrative", "").startswith("AI analysis could not")
        if is_error:
            await cache.update_entity_step(tenant_id, input_name, "ai", "failed", error=brief.get("narrative", ""))
        else:
            ai_fields = extract_ai_fields(brief)
            await cache.update_entity_step(tenant_id, input_name, "ai", "success", **ai_fields)
        completed += 1
        await cache.set_agent_status(skey, "running", step="briefs", progress=completed, total=len(top_entities))
        if on_progress:
            on_progress("briefs", completed, len(top_entities))
        return brief

    top_eids = {es.entity_id for es in top_entities}
    for s in summaries:
        if s.entity_id not in top_eids:
            input_name = eid_to_input.get(s.entity_id, s.display_name)
            await cache.update_entity_step(tenant_id, input_name, "ai", "skipped")

    batch_size = settings.llm_concurrency  # [ADR-3.6] Batched brief generation
    try:
        for i in range(0, len(top_entities), batch_size):
            batch = top_entities[i:i + batch_size]
            briefs_batch = await asyncio.gather(*[gen_and_track(es) for es in batch])
            result.briefs.extend(briefs_batch)
    except CreditExhaustedError as e:
        logger.error("Credits exhausted during brief generation: %s", e)
        await cache.set_agent_status(skey, "error", error="credits_exhausted")
        existing = await cache.get_all_ai(tenant_id, "brief")
        result.briefs = [entry["output"] for entry in existing]
        return result

    await cache.set_agent_status(skey, "running", step="executive_summary", progress=len(top_entities), total=len(top_entities) + 1)

    summary_cache_key = hashlib.sha256(f"summary:{tenant_id}:{settings.openrouter_model}:{prompt_hash}".encode()).hexdigest()
    cached_summary = await cache.get_ai(tenant_id, summary_cache_key)
    if cached_summary is not None:
        logger.info("Executive summary cache hit")
        result.executive_summary = cached_summary
    else:
        try:
            summary_prompt = build_executive_summary_prompt(result.briefs, stats.model_dump())
            parsed, tokens, latency_ms, model_used = await _call_llm(
                settings, system_prompt, summary_prompt, SUMMARY_JSON_SCHEMA, semaphore,
            )

            if parsed is None:
                exec_summary = {
                    "narrative": USER_FRIENDLY_ERRORS["format_failure"],
                    "key_findings": [],
                    "recommendations": [],
                }
            else:
                exec_summary = parsed
                if not isinstance(exec_summary.get("key_findings"), list):
                    exec_summary["key_findings"] = []
                if not isinstance(exec_summary.get("recommendations"), list):
                    exec_summary["recommendations"] = []

            exec_summary["model"] = model_used
            result.total_tokens += tokens

            await cache.log_trace(tenant_id, "executive_summary", None, model_used, tokens_out=tokens, latency_ms=latency_ms)
            await cache.put_ai(tenant_id, summary_cache_key, "executive_summary", None, exec_summary, model_used, tokens)
            result.executive_summary = exec_summary

        except CreditExhaustedError as e:
            logger.error("Credits exhausted during summary: %s", e)
            await cache.set_agent_status(skey, "error", error="credits_exhausted")
            result.executive_summary = {
                "narrative": "Credits exhausted. Entity briefs above are complete. Executive summary requires additional credits.",
                "key_findings": [],
                "recommendations": [],
                "model": settings.openrouter_model,
            }
            return result
        except Exception as e:
            logger.error("Executive summary failed: %s", e)
            await cache.log_trace(tenant_id, "executive_summary", None, settings.openrouter_model, error=str(e))
            result.executive_summary = {
                "narrative": USER_FRIENDLY_ERRORS["format_failure"],
                "key_findings": [],
                "recommendations": [],
                "model": settings.openrouter_model,
            }

    await cache.step_completed(tenant_id, step_name)
    await cache.set_agent_status(skey, "complete", progress=len(top_entities) + 1, total=len(top_entities) + 1)
    if on_progress:
        on_progress("complete", 1, 1)

    return result
