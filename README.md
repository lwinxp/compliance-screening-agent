# Compliance Screening Agent

An AI agent that screens a list of counterparties for sanctions, PEP, state-ownership and ownership-network risk, then writes analyst-style intelligence briefs with **REJECT / INVESTIGATE / MONITOR** recommendations, every claim citing its source field.

It runs on **open data out of the box** (GLEIF legal-entity and ownership records + OpenSanctions), with commercial knowledge-graph providers pluggable behind one interface.

## What It Does

1. **Upload** a CSV/XLSX of entity names, addresses and countries
2. **Phase 1 — Screen (deterministic, zero LLM tokens):** resolve each name to a legal entity, fetch its profile, walk parent/subsidiary ownership links, find paths to sanctioned or politically exposed entities, and cross-reference everything against OpenSanctions (460+ datasets)
3. **Phase 2 — Analyze (AI agent):** a LangGraph ReAct agent reads the Phase 1 cache and writes per-entity briefs plus a portfolio executive summary, with explicit `[EVIDENCE GAP]` disclosures
4. **Explore** results across 4 frontend prototypes, each designed for a different user archetype
5. **Export** an enriched CSV with 37 columns of risk intelligence
6. **Observe** pipeline telemetry at `/telemetry` — tokens, latency, cost, cache hit rates, per-step errors

## Architecture

```mermaid
flowchart TB
    subgraph Step1["① Upload — Vite + React + TypeScript + Tailwind"]
        Frontend["File Upload .csv/.xlsx\nADR-2.4 validation\nADR-4.11 polling"]
    end

    subgraph Step2["② Screen — FastAPI + Python · Phase 1 Batch · no LLM tokens"]
        direction LR
        Resolve["Resolve\nname → entity_id"]
        Profile["Profile\nrisk tags, identifiers"]
        Traverse["Traverse\nparents / subsidiaries"]
        Watchlist["Watchlist\npaths to sanctioned / PEP"]
        OSMatch["OpenSanctions\n460+ datasets\nADR-2.8"]
    end

    subgraph Providers["EntityProvider interface · ADR-2.1 · provider-neutral contract"]
        direction LR
        Open["open_data (default)\nGLEIF + OpenSanctions"]
        Plug["optional adapters\ncommercial KG APIs"]
    end

    subgraph Step3["③ Analyze — Phase 2 AI Agent · ADR-4.8 auto-triggered"]
        direction LR
        Agent["LangGraph ReAct\nADR-1.2"]
        Tools["Cache-backed Tools\nADR-3.9"]
        LLM["Claude Haiku 5.5\nOpenRouter\nADR-3.1 · ADR-7.9"]
        Prompt["CRAFT Prompt\nADR-3.2 · ADR-3.5"]
    end

    subgraph Step4["④ Store — SQLite · ADR-2.2 · ADR-2.3 tenant isolation"]
        direction LR
        Cache[("provider_cache\n7-day TTL\nADR-5.5 cache-through")]
        Results[("entity_results\n50+ columns\nADR-2.9")]
        AICache[("ai_cache\nprompt-hash versioned")]
        TracesDB[("agent_traces\nADR-6.5")]
    end

    subgraph Step5["⑤ Deliver — progressive loading ADR-4.7"]
        direction LR
        Triage["Triage Dashboard\nCompliance Analyst"]
        Report["Executive Report ★AI\nRisk Manager"]
        Investigate["Investigation Workspace\nInvestigator"]
        Export["Batch Export ★AI"]
        Telemetry["Telemetry /telemetry\nEngineering"]
    end

    Frontend -->|upload| Step2
    Step2 -->|calls| Providers
    Step2 -->|persist| Step4
    Step2 -.->|auto-trigger| Step3
    Agent -->|invoke| Tools
    Tools -.->|read cache| Cache
    Step3 -->|persist| Step4
    Step4 -->|query| Step5
```

### Data providers

All entity data flows through `backend/providers/`. Each provider translates its API into one provider-neutral contract (documented in [`base.py`](backend/providers/base.py)), so the pipeline, agent, export and UI never see vendor-specific fields. Caching, concurrency limits and 429 backoff live in a shared `CachedProvider` wrapper.

| `PROVIDER` | Data | Credentials |
|---|---|---|
| `open_data` *(default)* | [GLEIF](https://www.gleif.org/en/lei-data/gleif-api) legal entities + parent/subsidiary links; [OpenSanctions](https://www.opensanctions.org/api/) risk topics for the entity and its related entities | None for GLEIF; `OPENSANCTIONS_API_KEY` recommended (free for non-commercial use) |
| `sayari` | Commercial knowledge-graph adapter | `PROVIDER_CLIENT_ID` / `PROVIDER_CLIENT_SECRET`; install with `pip install -e ".[sayari]"` |

Adding a provider means implementing four async methods — `resolve`, `get_entity`, `traverse`, `watchlist` — in one file.

**LLM:** Claude Haiku 5.5 via OpenRouter ($0.10 / $0.50 per M tokens, ~$0.003 per run of top-5 briefs + summary), with a free-tier fallback model.

## Prerequisites

- Python 3.9+
- Node.js 18+
- OpenRouter API key (for the AI phase)
- OpenSanctions API key (optional — without it, profiles and ownership graphs still load but carry no risk tags)

## Quick Start

```sh
git clone https://github.com/<you>/compliance-screening-agent.git
cd compliance-screening-agent

cp .env.example .env        # add OPENROUTER_API_KEY, optionally OPENSANCTIONS_API_KEY

make setup                  # backend venv + deps
make frontend-setup         # frontend deps
make dev                    # backend :8000, frontend :5173
```

Then open http://localhost:5173:

1. Drag and drop `examples/sample_entities.csv` (20 energy, shipping and industrial companies)
2. Watch the screening loader step through resolve → profiles → traversals → watchlists → OpenSanctions; switch tabs while it runs — data appears progressively
3. AI briefs and the executive summary generate automatically once screening finishes
4. **Export** tab → download the enriched CSV, or "Generate Extended Export" for briefs on every entity
5. Visit http://localhost:5173/telemetry for traces, token usage, cost and errors

Or run Phase 1 from the CLI: `make fetch`.

### Input File Format

CSV or XLSX with columns `name`, `country` (optional, name or ISO code), `address` (optional). For multi-sheet XLSX the first sheet is used.

```csv
name,address,country
Equinor ASA,"Forusbeen 50, Stavanger",NOR
Keppel Ltd,"1 HarbourFront Avenue, Singapore",SGP
```

## Docker

```sh
make docker-build                                            # open-data provider
docker build --build-arg EXTRAS="[sayari]" -t compliance-screening-agent .   # with optional adapter
make docker-run
```

The container serves backend and frontend on http://localhost:9000. Docker and local runs share `data/cache.db`; `make clean-db-cache` starts fresh.

## Project Structure

```
backend/
  api.py                  — FastAPI endpoints
  pipeline.py             — Phase 1 batch orchestrator
  agent.py                — Phase 2 LangGraph AI agent
  providers/
    base.py               — provider-neutral contract + CachedProvider (cache, rate limit, retry)
    open_data.py          — GLEIF + OpenSanctions provider (default)
    sayari.py             — optional commercial adapter
  opensanctions_client.py — OpenSanctions match client with cache-through
  db.py                   — SQLite dual-layer cache
  transforms.py           — neutral data → frontend models
  ingest.py               — file validation + normalization
  export.py               — enriched CSV builder (37 columns)
  prompts.py              — CRAFT prompt templates
  tools.py                — LangChain tools for the agent
  models.py / config.py   — Pydantic models, env-driven settings

frontend/src/
  prototypes/             — 4 prototype views with context cards
  components/             — shared UI (network graph, risk matrix, table, upload…)
  TelemetryPage.tsx       — pipeline observability dashboard

examples/                 — sample input file
docs/                     — design record and engineering notes
tests/                    — 94 tests (db, ingest, transforms, providers, API, OpenSanctions)
```

## Frontend Prototypes

| Prototype | Target User | Layout |
|-----------|------------|--------|
| **Triage Dashboard** | Compliance Analyst | Table-first with action filter, click-to-detail |
| **Executive Report** | Risk Manager | Narrative-first, AI summary leads, data supports |
| **Investigation Workspace** | Financial Crime Investigator | Graph-first, side panel, network exploration |
| **Batch Export** | Back-Office Analyst | File-in/file-out, 3-step flow, enriched CSV |

Each prototype includes a context card explaining the assumed user archetype, pain point, journey and design rationale.

## Testing

```sh
make test    # 94 tests, no network required
make lint    # ruff
```

## Key Design Decisions

- **Two-phase architecture** — Phase 1 never burns LLM tokens; Phase 2 auto-triggers when it completes.
- **Provider-neutral contract** — one adapter file per data source; everything downstream is vendor-agnostic.
- **Progressive loading** — each section renders as soon as its data arrives.
- **Independent cross-reference** — OpenSanctions validates the primary provider against 460+ datasets.
- **SQLite dual-layer cache** — provider cache (7-day TTL) + AI cache (prompt-hash versioned). Re-runs cost nothing.
- **Tenant isolation** — each upload gets a tenant ID; upgrade path to PostgreSQL RLS.
- **Degrading retry** — primary model + full prompt → simplified prompt → free fallback model; partial results preserved.
- **Prompt-injection defense** — data wrapped in structured delimiters, trust rules forbid following embedded instructions, CSV formula sanitization on export.
- **Failed-entity feedback** — unresolved names are surfaced with reasons, not silently dropped.

Full rationale with options considered: [docs/DESIGN.md](docs/DESIGN.md). Agent quality evaluation and production roadmap: [docs/ENGINEERING_NOTES.md](docs/ENGINEERING_NOTES.md).
