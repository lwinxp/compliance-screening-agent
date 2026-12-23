# Engineering Notes

## The problem: the analyst bottleneck

Screening counterparties is not hard because data is scarce — it is hard because there is too much of it. Registry records, ownership chains, sanctions lists, PEP lists and export-control lists each return their own fragments, in their own schemas, often in native script. Turning that into a decision for a portfolio of 50 counterparties takes an analyst days.

This agent ingests a list of entity names and delivers the finished work product of a junior compliance analyst:

- Direct triage recommendations (**REJECT / INVESTIGATE / MONITOR**)
- Auditable evidence chains citing specific data fields
- Explicit `[EVIDENCE GAP]` disclosures where data is missing
- A portfolio-wide executive summary, in minutes rather than days

## Agent quality: junior-to-mid analyst grade

Evaluating the agent across 52 cached entity briefs:

- **What it does well:** zero hallucinations; strict field-level citations enforced by the CRAFT trust rules; 100% precision on the extremes (sanctioned entities → `REJECT`, low-risk → `MONITOR`); nuanced relationship qualification (e.g. distinguishing legal representation from beneficial ownership).
- **Gaps before senior-analyst output:**
  - *Recitation over synthesis* — briefs often open with IDs and metadata instead of the most material risk.
  - *Conservative calibration (87% INVESTIGATE)* — without explicit decision boundaries the LLM over-uses the "safe" middle option.
  - *Isolated analysis* — briefs cannot benchmark an entity against its screening-batch peers.
  - *Executive-summary fragility* — single-pass portfolio synthesis struggles on large contexts.

## Path to a senior-analyst agent

1. **Prompt calibration (zero cost, days):** verdict-first structure, codified `MONITOR` vs `INVESTIGATE` thresholds, cohort statistics injected into the prompt.
2. **Architectural reflection (2× tokens, weeks):** generator → reviewer reflection loop; staged map-reduce portfolio synthesis.
3. **Systemic evaluation & routing (months):** tiered model routing (fast models for screening, larger models for multi-hop investigations) governed by LLM-as-judge and a golden reference regression suite.

See [DESIGN.md §8](DESIGN.md#8-production-roadmap-documented-not-built) for the quality scorecard, evaluation pipeline and upgrade matrix.

## Design in one paragraph

A two-phase pipeline. **Phase 1** is deterministic: resolve → profile → ownership traversal → watchlist paths → OpenSanctions cross-reference, rate-limited and cached through SQLite, zero LLM tokens. **Phase 2** is a LangGraph ReAct agent that reads only the Phase 1 cache (cost-free, rate-limit-safe tools) and writes per-entity briefs plus an executive summary under the CRAFT prompt framework. Data sources sit behind an `EntityProvider` interface with a provider-neutral contract, so the pipeline, agent, export and UI never see vendor-specific fields. Enterprise upgrades (PostgreSQL + Redis, supervisor-worker subagents, row-level tenant isolation, continuous evals) are adapters or configuration changes, not rewrites. Every decision, with options considered, is in [DESIGN.md](DESIGN.md).

## Assumptions

- The audience is compliance / due-diligence staff; language targets risk officers, not data scientists.
- Batches of ~50 entities are the target; the pipeline batches 3 concurrent provider calls with exponential backoff on 429.
- Cached data is sufficient for demos; live calls happen only on a cache miss.
- Without an OpenSanctions key the open-data provider still produces profiles and ownership graphs, but no risk tags.

## Challenges and how they were solved

**1. Error observability drove a performance fix.** Persisting per-step errors revealed that firing 50 concurrent requests per step caused silent 429 rate limits. Switching to batches of 3 with exponential backoff fixed it — the fix only happened because errors were queryable.

**2. Nested graph paths and native-script names.** Traversals return nested hop paths rather than flat edges, and legal names arrive in Cyrillic or Chinese. Solved with recursive edge parsing and a display-name chain: input name → English name → legal name, normalized once inside each provider adapter.

**3. Matching on open registry data.** GLEIF's full-text search is strict about punctuation and legal suffixes. A multi-query fallback (raw → core name → exact legal-name filter) plus similarity re-ranking across legal, other and transliterated names resolves 20/20 of the bundled sample to the correct parent entity.

**4. LLM reliability.** Free-tier models emitted unparseable "thinking" text and long outputs hit token limits. Solved with robust JSON boundary extraction and a degrading retry chain (primary model + full prompt → simplified prompt → free fallback model).

**5. Multi-view frontend state.** Four views sharing one background pipeline caused desyncs. Solved by lifting pipeline state to `App.tsx`, auto-triggering AI analysis after screening, and progressive rendering so each section appears as its data lands.

The full log is in [DESIGN.md §9](DESIGN.md#9-engineering-challenges--solutions-log).
