# ADR-007: Optional, Provider-Agnostic, Evidence-Grounded AI Assistant

**Date:** 2026-12-16  
**Status:** Accepted (Class B — Reversible Architecture & Safety Design)  
**Decision Class:** Class B (Document & Proceed)  
**Confidence Level:** High

---

## 1. Problem Statement
Module 6 envisions an AI scientific assistant, while Part XVI requires zero mandatory paid APIs and strict guarantees against citation fabrication, parameter mutation, and unauthorized data leakage. Furthermore, the local workstation has 14 GiB RAM and an out-of-sync 6 GB VRAM GPU driver (`2026-12-16`).

## 2. Evidence & Context
- **[VERIFIED FACT — Hardware Constraint, 2026-12-16]:** 14 GiB total system RAM (~1.7 GiB currently free under heavy desktop load) and broken NVML (`580.196`) cannot reliably run local 7B–14B LLMs alongside Docker + PostgreSQL + FastAPI + Nextflow simultaneously.
- **[VERIFIED FACT — Market Trend, 2026-12-16]:** Code Ocean v4 and Tamarind Bio highlight "Agentic Workflows" inside auditable sandboxes as a major 2025–2026 trend, while researchers distrust hallucinated citations and black-box parameter changes.

## 3. Alternatives Considered
- **Option A:** Require OpenAI/Anthropic API keys for core platform functionality.
- **Option B:** Bundle a mandatory local LLM container (e.g., Ollama 8B) inside default `docker compose`.
- **Option C:** **Zero-AI Deterministic Core + Optional Provider-Agnostic AI Gateway** (Local Ollama optional profile OR user-supplied BYOK cloud endpoint with explicit per-project egress consent).

## 4. Trade-Off Analysis
| Option | Cost to Startup | Laptop Compatibility | Data Privacy | Reliability |
| :--- | :--- | :--- | :--- | :--- |
| Option A (Mandatory Paid API) | High API burn on free tier | Good | Fails confidential pharma needs | Violates Part XVI |
| Option B (Mandatory Local LLM) | $0 API | **Crashes 14 GiB laptop** | High | Poor on CPU |
| **Option C (Zero-AI Core + Optional Gateway)** | **$0 mandatory** | **Runs cleanly in 14 GiB** | **Strict opt-in egress** | **100% deterministic core** |

## 5. Recommendation & Decision
Adopt **Option C**:
1. **Deterministic Core First:** 100% of workspace, dataset, workflow, visualization, and reporting features work with **zero LLM calls** (Stage 1–2 MVP).
2. **Optional AI Gateway (Stage 2.5 / Stage 3):** OpenAI-compatible client interface supporting:
   - `disabled` (default for zero-cost / air-gapped labs)
   - `local_ollama` (optional user-enabled profile, e.g., `qwen2.5-coder:3b` / `7b` when RAM/GPU permits)
   - `byok_external` (OpenAI / Anthropic / Gemini / institutional vLLM endpoint) gated by a per-project **`allow_external_ai_egress`** flag (default `false`).
3. **Evidence-Binding Contract:** Any AI-generated summary or report block is tagged `origin: "ai_interpretation"` (visually distinct from `origin: "computed_metric"`), must attach verifiable citations (`run_id`, `artifact_sha256`, or resolved Crossref/PubMed/EuropePMC DOI/PMID), and can **never** modify workflow parameters without explicit user diff approval.

## 6. Risks & Mitigations
- **Risk:** Competitors pitch flashy "AI Scientist" demos while our Stage 1 MVP focuses on deterministic provenance.  
  **Mitigation:** Position deterministic RO-Crate provenance + reproducible compute as the *trust foundation* that makes safe AI agents possible (mirroring Code Ocean v4's "trusted sandbox" thesis without $6,250/seat lock-in).

## 7. Consequences
- $0 AI COGS in free/community tiers.
- Zero risk of leaking proprietary biotech sequences/structures to external LLM APIs by accident.
