"""Default provider built entirely on open data — no paid credentials required.

* GLEIF (Global Legal Entity Identifier Foundation) — free, keyless API: entity matching,
  legal profile, and parent/subsidiary ownership links (Level 2 relationship data).
* OpenSanctions (optional, OPENSANCTIONS_API_KEY) — sanctions, PEP, export-control,
  state-ownership and crime topics for the entity and its related entities.

Without an OpenSanctions key the pipeline still runs: profiles and ownership graphs come
from GLEIF, risk tags are simply empty.
"""
from __future__ import annotations

import asyncio
import logging
import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any, Optional

import httpx
import pycountry

from backend.config import Settings
from backend.db import CacheDB
from backend.opensanctions_client import OpenSanctionsClient
from backend.providers.base import EntityProvider, empty_profile, highest_severity

logger = logging.getLogger(__name__)

# OpenSanctions topic → (severity, category). Unknown topics become low-severity, uncategorised.
TOPIC_RULES: dict[str, tuple[str, Optional[str]]] = {
    "sanction": ("critical", "sanctions"),
    "sanction.linked": ("high", "ownership_risk"),
    "sanction.counter": ("medium", "sanctions"),
    "export.control": ("high", "export_controls"),
    "export.risk": ("medium", "export_controls"),
    "debarment": ("high", "regulatory_action"),
    "gov.soe": ("high", "state_ownership"),
    "role.oligarch": ("high", "political_exposure"),
    "role.pep": ("medium", "political_exposure"),
    "role.rca": ("low", "political_exposure"),
    "reg.action": ("medium", "regulatory_action"),
    "reg.warn": ("low", "regulatory_action"),
    "corp.disqual": ("medium", "regulatory_action"),
    "poi": ("low", "adverse_media"),
}

LEGAL_FORM_TOKENS = {
    "ab", "ag", "as", "asa", "bhd", "bv", "co", "company", "corp", "corporation", "gmbh", "inc",
    "incorporated", "jsc", "kg", "limited", "llc", "ltd", "nv", "oao", "ooo", "oyj", "pao", "pjsc",
    "plc", "public", "joint", "stock", "pte", "pty", "sa", "sas", "se", "spa", "srl", "the", "of",
    "and", "ojsc", "cjsc", "ao", "llp", "lp", "kgaa", "tbk", "sdn", "aktiengesellschaft", "mbh",
    "societa", "per", "azioni", "sociedad", "anonima", "aktieselskab", "aktiebolag", "nyrt",
}


def topic_rule(topic: str) -> tuple[str, Optional[str]]:
    if topic in TOPIC_RULES:
        return TOPIC_RULES[topic]
    if topic.startswith("crime"):
        return ("high", "adverse_media")
    if topic.startswith("gov."):
        return ("medium", "state_ownership")
    return ("low", None)


def risk_from_topics(topics: list[str]) -> tuple[dict[str, str], dict[str, str]]:
    risk: dict[str, str] = {}
    by_category: dict[str, list[str]] = {}
    for topic in topics:
        level, category = topic_rule(topic)
        risk[topic] = level
        if category:
            by_category.setdefault(category, []).append(level)
    return risk, {c: highest_severity(levels) for c, levels in by_category.items()}


_TRANSLITERATE = str.maketrans({"ø": "o", "Ø": "O", "æ": "ae", "Æ": "AE", "ß": "ss", "đ": "d", "ł": "l"})


def core_name(name: str) -> str:
    text = name.translate(_TRANSLITERATE)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[./]", "", text)  # "A/S", "S.p.A.", "p.l.c." → "as", "spa", "plc"
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    tokens = [t for t in text.split() if t not in LEGAL_FORM_TOKENS and len(t) > 1]
    return " ".join(tokens)


def name_similarity(query: str, candidate: str) -> float:
    q, c = core_name(query), core_name(candidate)
    if not q or not c:
        return 0.0
    if q == c:
        return 1.0
    ratio = SequenceMatcher(None, q, c).ratio()
    q_tokens, c_tokens = set(q.split()), set(c.split())
    jaccard = len(q_tokens & c_tokens) / len(q_tokens | c_tokens)
    return round(max(ratio, jaccard), 3)


def to_alpha2(country: str) -> str:
    if not country:
        return ""
    try:
        return pycountry.countries.lookup(country).alpha_2
    except LookupError:
        return ""


def to_alpha3(country: str) -> str:
    if not country:
        return ""
    try:
        return pycountry.countries.lookup(country).alpha_3
    except LookupError:
        return ""


def _is_ascii(text: str) -> bool:
    return all(ord(ch) < 128 for ch in text)


def record_names(record: dict[str, Any]) -> list[str]:
    entity = record.get("attributes", {}).get("entity", {})
    names = [entity.get("legalName", {}).get("name", "")]
    for key in ("otherNames", "transliteratedOtherNames"):
        names.extend(n.get("name", "") for n in entity.get(key) or [])
    return [n for n in names if n]


def english_name(record: dict[str, Any]) -> str:
    names = record_names(record)
    if names and _is_ascii(names[0]):
        return ""
    return next((n for n in names[1:] if _is_ascii(n)), "")


def match_strength(score: float) -> str:
    if score >= 0.9:
        return "strong"
    if score >= 0.75:
        return "medium"
    return "weak"


class OpenDataProvider(EntityProvider):
    name = "open_data"

    def __init__(self, settings: Settings, cache: CacheDB, tenant_id: str = "default"):
        self._settings = settings
        self._tenant_id = tenant_id
        self._http = httpx.AsyncClient(
            base_url=settings.gleif_api_base,
            headers={"Accept": "application/vnd.api+json"},
            timeout=30.0,
        )
        self._os = OpenSanctionsClient(settings, cache)
        self._records: dict[str, dict[str, Any]] = {}
        self._networks: dict[str, dict[str, Any]] = {}
        self._network_locks: dict[str, asyncio.Lock] = {}

    # ---------- GLEIF helpers ----------

    async def _get(self, path: str, params: Optional[dict] = None) -> Optional[dict[str, Any]]:
        resp = await self._http.get(path, params=params)
        if resp.status_code == 404:
            return None
        resp.raise_for_status()  # 429 surfaces as HTTPStatusError → CachedProvider backs off
        return resp.json()

    async def _record(self, lei: str) -> Optional[dict[str, Any]]:
        if lei not in self._records:
            body = await self._get(f"/lei-records/{lei}")
            if not body:
                return None
            self._records[lei] = body["data"]
        return self._records[lei]

    async def _related(self, lei: str, relation: str, size: int = 10) -> tuple[list[dict[str, Any]], int]:
        body = await self._get(f"/lei-records/{lei}/{relation}", params={"page[size]": size})
        if not body:
            return [], 0
        data = body.get("data")
        records = data if isinstance(data, list) else [data] if data else []
        for r in records:
            self._records.setdefault(r["id"], r)
        total = (body.get("meta") or {}).get("pagination", {}).get("total", len(records))
        return records, total

    # ---------- OpenSanctions helpers ----------

    async def _screen(self, name: str, countries: list[str], lei: str) -> dict[str, Any]:
        if not self._os.available:
            return {}
        try:
            return await self._os.match_entity(
                name=name, schema="Company", countries=countries[:5],
                tenant_id=self._tenant_id, entity_id=lei,
            ) or {}
        except Exception as e:  # credit exhaustion or outage: degrade to "no risk data"
            logger.warning("OpenSanctions screening failed for %s: %s", name, e)
            return {}

    async def _node(self, record: dict[str, Any], screen: bool) -> dict[str, Any]:
        entity = record.get("attributes", {}).get("entity", {})
        name = entity.get("legalName", {}).get("name", "")
        name_en = english_name(record)
        countries = self._countries(entity)
        risk: dict[str, str] = {}
        sanctioned = pep = False
        if screen:
            hit = await self._screen(name_en or name, countries, record["id"])
            if hit.get("matched"):
                risk, _ = risk_from_topics(hit.get("topics", []))
                sanctioned = "sanction" in risk
                pep = "role.pep" in risk
        return {
            "id": record["id"],
            "name": name,
            "name_en": name_en,
            "type": "company",
            "countries": countries,
            "sanctioned": sanctioned,
            "pep": pep,
            "risk": risk,
            "degree": 0,
        }

    @staticmethod
    def _countries(entity: dict[str, Any]) -> list[str]:
        codes = []
        for key in ("legalAddress", "headquartersAddress"):
            code = to_alpha3((entity.get(key) or {}).get("country", ""))
            if code and code not in codes:
                codes.append(code)
        return codes

    # ---------- EntityProvider ----------

    async def _search(self, params: dict[str, Any], alpha2: str) -> list[dict[str, Any]]:
        query = {**params, "page[size]": 15}
        if alpha2:
            query["filter[entity.legalAddress.country]"] = alpha2
        body = await self._get("/lei-records", params=query)
        return (body or {}).get("data") or []

    async def _candidates(self, name: str, alpha2: str) -> list[dict[str, Any]]:
        """GLEIF full-text search is strict about punctuation and legal suffixes, so try several
        query forms and stop as soon as one yields a strong name match."""
        core = core_name(name)
        attempts = [{"filter[fulltext]": name}]
        if core and core != name.lower():
            attempts.append({"filter[fulltext]": core})
        attempts.append({"filter[entity.legalName]": name})

        seen: dict[str, dict[str, Any]] = {}
        for params in attempts:
            for country_filter in ([alpha2, ""] if alpha2 else [""]):
                for r in await self._search(params, country_filter):
                    seen.setdefault(r["id"], r)
                if seen:
                    break
            best = max((name_similarity(name, n) for r in seen.values() for n in record_names(r)), default=0.0)
            if best >= 0.95:
                break
        return list(seen.values())

    async def resolve(self, name: str, country: str, address: str) -> list[dict[str, Any]]:
        records = await self._candidates(name, to_alpha2(country))

        scored = []
        for r in records:
            self._records.setdefault(r["id"], r)
            best = max((name_similarity(name, n) for n in record_names(r)), default=0.0)
            entity = r.get("attributes", {}).get("entity", {})
            if entity.get("status") == "ACTIVE":
                best += 0.01  # tie-break toward active entities
            scored.append((best, r))
        scored.sort(key=lambda x: -x[0])

        matches = []
        for score, r in scored[:3]:
            score = min(round(score, 3), 1.0)
            if score < 0.6:
                continue
            entity = r["attributes"]["entity"]
            matches.append({
                "entity_id": r["id"],
                "name": english_name(r) or entity["legalName"]["name"],
                "match_strength": match_strength(score),
                "score": score,
            })
        return matches

    async def get_entity(self, entity_id: str) -> dict[str, Any]:
        record = await self._record(entity_id)
        profile = empty_profile(entity_id)
        if record is None:
            return profile

        attrs = record.get("attributes", {})
        entity = attrs.get("entity", {})
        registration = attrs.get("registration", {})
        legal_form = entity.get("legalForm") or {}

        parents, _ = await self._related(entity_id, "direct-parent", size=1)
        _, child_total = await self._related(entity_id, "direct-children", size=1)

        profile.update({
            "name": entity.get("legalName", {}).get("name", ""),
            "name_en": english_name(record),
            "countries": self._countries(entity),
            "status": (entity.get("status") or "").lower(),
            "network_size": len(parents) + child_total,
            "source_count": 1,
            "company_type": legal_form.get("other") or legal_form.get("id") or "",
            "registration_date": (entity.get("creationDate") or registration.get("initialRegistrationDate") or "")[:10],
            "relationship_counts": {"shareholders": len(parents), "subsidiaries": child_total, "directors": 0},
            "identifiers": [{"type": "lei", "value": entity_id}],
        })
        if entity.get("registeredAs"):
            profile["identifiers"].append({"type": "registration", "value": entity["registeredAs"]})

        hit = await self._screen(profile["name_en"] or profile["name"], profile["countries"], entity_id)
        if hit.get("matched"):
            risk, categories = risk_from_topics(hit.get("topics", []))
            profile.update({
                "risk": risk,
                "risk_categories": categories,
                "sanctioned": "sanction" in risk,
                "pep": "role.pep" in risk,
                "source_count": 1 + len(hit.get("datasets", [])),
            })
        return profile

    async def traverse(self, entity_id: str) -> dict[str, Any]:
        lock = self._network_locks.setdefault(entity_id, asyncio.Lock())
        async with lock:
            if entity_id in self._networks:
                return self._networks[entity_id]

            budget = self._settings.max_screened_connections
            items: list[dict[str, Any]] = []

            def screen_next() -> bool:
                nonlocal budget
                if budget <= 0:
                    return False
                budget -= 1
                return True

            direct, _ = await self._related(entity_id, "direct-parent", size=1)
            ultimate, _ = await self._related(entity_id, "ultimate-parent", size=1)
            if direct:
                parent = await self._node(direct[0], screen_next())
                items.append({"source": entity_id, "target": parent,
                              "path": [{"entity": parent, "relationship": "owned_by"}]})
                if ultimate and ultimate[0]["id"] != direct[0]["id"]:
                    top = await self._node(ultimate[0], screen_next())
                    items.append({"source": entity_id, "target": top, "path": [
                        {"entity": parent, "relationship": "owned_by"},
                        {"entity": top, "relationship": "owned_by"},
                    ]})

            children, _ = await self._related(entity_id, "direct-children", size=10)
            for child_record in children:
                child = await self._node(child_record, screen_next())
                items.append({"source": entity_id, "target": child,
                              "path": [{"entity": child, "relationship": "owns"}]})

            self._networks[entity_id] = {"data": items}
            return self._networks[entity_id]

    async def watchlist(self, entity_id: str) -> dict[str, Any]:
        network = await self.traverse(entity_id)
        flagged = [
            item for item in network["data"]
            if any(hop["entity"]["sanctioned"] or hop["entity"]["pep"] for hop in item["path"])
        ]
        return {"data": flagged}

    async def close(self) -> None:
        await self._http.aclose()
        await self._os.close()
