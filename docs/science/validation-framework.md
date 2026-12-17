# Six-Level Scientific Validation Framework

**Document ID:** SCI-002  
**Date:** 2026-12-16  
**Core Rule:** Never conflate implementation with scientific validation. Every plugin in the registry must carry an explicit, evidence-backed Validation Level (`1`–`6`).

---

## 1. The 6-Level Validation Ladder

| Level | Label | Required Evidence Gate | Permitted Claim |
| :---: | :--- | :--- | :--- |
| **1** | **Implemented** | Plugin manifest parses; runs cleanly on synthetic smoke input inside pinned container. | *"Software module implemented (unverified)."* |
| **2** | **Unit Tested** | ≥80% branch coverage on parser/math adapters, edge-case guards (empty chains, malformed lines, NaNs) pass in CI. | *"Code behavior unit tested."* |
| **3** | **Reference Tested** | Output matches known golden reference datasets (`docs/science/reference-datasets.md`) within documented numerical tolerances (`atol`/`rtol`). | *"Verified against standard reference examples."* |
| **4** | **Benchmarked** | Runtime, memory footprint, and agreement metrics measured against established gold-standard CLI tools (e.g., Biopython/DSSP/FastQC) across ≥20 diverse structures/samples. | *"Benchmarked for accuracy & performance."* |
| **5** | **Independently Reviewed** | External domain scientist (design partner or peer reviewer) audited criteria, edge cases, and report outputs with signed review record. | *"Independently peer-reviewed."* |
| **6** | **Scientifically Validated** | Published peer-reviewed validation study or formal domain benchmark paper for a documented biological application. | *"Scientifically validated for [specific scope]."* |

---

## 2. Stage 2 Launch Bar
- **Minimum Required for MVP Release:** Every plugin in the Clean-Room CompBio Launch Pack (`compbio-seq-qc`, `compbio-struct-qc`, `compbio-stats`) must reach **at least Level 3 (Reference Tested)** and target **Level 4 (Benchmarked)** before Stage 3 pilot deployment.
- **Release Validation Report:** Every `v0.x` / `v1.x` release generates `docs/operations/validation-reports/vX.Y.Z.md` listing exact test counts, reference checksums, tolerance thresholds, and known limitations.
