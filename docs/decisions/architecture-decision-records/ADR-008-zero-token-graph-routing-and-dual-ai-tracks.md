# ADR-008: Zero-Token Capability Graph Routing, Strict Token Budgets & Dual AI Tracks

**Date:** 2026-12-17  
**Status:** Accepted (Class B — Reversible Architecture & Cost-Control Design)  
**Decision Class:** Class B (Document & Proceed)  
**Confidence Level:** High

---

## 1. Problem Statement
As SciPlatform scaled to 16 clean-room plugins, 60 verified multi-step workflows, and 30 curated reference workflows (alongside 150,000+ federated global catalog records), naive LLM tool-calling or prompt-stuffing would serialize ~39,670 tokens of JSON schemas per planning/routing turn—causing prohibitive latency, runaway platform token burn, and fragile multi-turn context buildup. At the same time, the founder requires **Dual AI Tracks**: either zero-cost local execution / user-supplied **Bring Your Own API Key (BYOK)** or a metered **Platform AI Collaboration API Track** where infrastructure token spend approaches zero.

## 2. Evidence & Context
- **[VERIFIED FACT — Measured Catalog Footprint, 2026-12-17]:** Serializing all 16 plugin manifests + 60 workflows + 30 curated reference workflows in compact JSON equals **39,670 tokens** (`~158.7 KB`). Passing this context to an LLM on every query makes free/academic economics unviable.
- **[VERIFIED FACT — Measured Graph Router Performance, 2026-12-17]:** `CapabilityGraphIndex` (`packages/core_ai/graph_index.py`) builds a 123-node, 392-edge capability graph (106 routable capabilities, 1,350 inverted index terms) in **90.13 ms** once at startup and serves 5-domain routing queries in **0.054 ms** average (**0 LLM tokens**, **100.0% savings**).
- **[VERIFIED FACT — GZip & Bundle Measurements, 2026-12-17]:** `SelectiveGZipMiddleware` shrinks `/api/v1/workflows/catalog` JSON by **83.0%** (`82,835 B -> 14,066 B`), and `React.lazy` + manual Vite chunking shrinks initial entry JS (`index-*.js`) by **29.1%** (`406.16 kB -> 288.13 kB`; gzip `114.97 kB -> 87.88 kB`).

## 3. Alternatives Considered
- **Option A:** Pass all plugin JSON schemas and workflow descriptions into every LLM system prompt (naive function-calling loop).
- **Option B:** Require vector embeddings + external vector DB + LLM reranker per workflow search.
- **Option C:** **In-Memory Capability Graph + Inverted Posting Router (`0` LLM tokens) + Compact Minified Prompt Engine (`<= 550` in / `280` out) + LRU Cache + Dual AI Tracks (`BYOK` & Quota-Metered `Platform Collab API`)**.

## 4. Recommendation & Decision
Adopt **Option C**:
1. **Zero-Token Capability Graph (`packages/core_ai/graph_index.py`):** Pre-warmed at FastAPI startup; traverses typed `domain`, `format`, `plugin`, `workflow`, and `hub_workflow` edges + synonym-expanded inverted postings in `O(q + k)` sub-millisecond time at **0 LLM tokens**.
2. **Hard Token Ceilings & Caching (`packages/core_ai/token_budget.py`):**
   - `compact_json()` strips all indentation whitespace.
   - `clamp_prompt_text()` caps external/Ollama prompts (`<= 550` input tokens in Auditor, `<= 450` in Planner) and explicitly passes `max_tokens <= 280` (or Ollama `num_predict <= 280`).
   - `PromptResponseCache` (thread-safe 256-entry LRU + 900s TTL keyed by SHA-256) returns repeated queries at **0 billed tokens** (`cache_hit: true`).
3. **Four Explicit AI Tracks (`local_deterministic`, `local_ollama`, `byok_external`, `platform_collab_api`):**
   - Default remains `local_deterministic` (`0` tokens, `$0.00`).
   - `byok_external` reads caller keys strictly in-memory (never stored in DB or `AuditLog`).
   - `platform_collab_api` uses server env vars (`SCIPLATFORM_COLLAB_AI_*`), still requires per-project + per-request egress confirmation (`HTTP 403`), and enforces monthly per-organization token quotas (`HTTP 429`).
4. **Query & Transport Performance:** Replaced `N+1` `DatasetVersion`/`Dataset` SQL loops in `datasets.py` and `assistant.py` with batched `IN (...)` lookups, added `SelectiveGZipMiddleware` (skipping SSE streams), and lazy-loaded Workbench frontend tabs.

## 5. Consequences
- Platform infrastructure token cost for skill/workflow discovery is strictly **0 tokens**.
- Even when optional LLM synthesis is enabled, token consumption drops by **~98–99%** vs naive catalog prompting (`~100–250` tokens vs `39,670` naive tokens, dropping to `0` on cache hits).
- Fast first paint and low memory usage comfortably fit the 14 GiB workstation ceiling (`ADR-003`).
