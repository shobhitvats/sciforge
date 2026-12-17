# Scientific Integrity & AI Boundary Principles

**Document ID:** SCI-001  
**Date:** 2026-12-16  
**Mandate:** Scientific correctness and evidentiary traceability strictly outrank UI polish or AI fluency.

---

## 1. Non-Negotiable Scientific Rules
1. **Deterministic Computation Over Black-Box Inference:** Every quantitative metric (sequence quality score, Ramachandran dihedral angle, SASA, RMSD, p-value, FDR) must be computed by deterministic, peer-reviewed algorithms—never estimated by an LLM.
2. **Evidence-Linked Statements Only:** Every table, figure, and statistical claim in an exported report must store a machine-readable pointer (`run_id`, `dataset_sha256`, `plugin_version`).
3. **Strict Separation of Result vs. Interpretation:**
   - `origin: "computed_metric"` -> Produced by deterministic container execution.
   - `origin: "human_prose"` -> Authored/edited by researcher.
   - `origin: "ai_interpretation"` -> Optional assistant narrative, visually badged as AI-generated hypothesis requiring human verification.
4. **Zero Silent Parameter Mutation:** Neither UI presets nor AI assistants may alter a scientific cutoff (e.g., E-value, FDR alpha, probe radius) without logging the explicit parameter delta in `workflow_runs.param_overrides_json`.
5. **Zero Citation Fabrication:** Literature references must resolve via verifiable identifiers (`DOI`, `PMID`, `arXiv`, `PDB ID`) checked against Crossref/PubMed/RCSB APIs or imported directly from researcher BibTeX/Zotero libraries.
6. **Explainable ML Rule:** Any future ML ranking/scoring plugin must run alongside interpretable baselines, document training/validation splits, and never silently replace physical/geometric or statistical criteria.
