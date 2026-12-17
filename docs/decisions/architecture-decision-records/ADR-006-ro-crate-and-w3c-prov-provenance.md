# ADR-006: Native Workflow Run RO-Crate (WRROC) & W3C PROV-O Provenance

**Date:** 2026-12-16  
**Status:** Accepted (Class B — Reversible Data & Science Standard)  
**Decision Class:** Class B (Document & Proceed)  
**Confidence Level:** High

---

## 1. Problem Statement
Every workflow run must be reproducible, auditable, and exportable without proprietary lock-in (Part VIII). We need an interoperable provenance model from Stage 1 rather than inventing a custom JSON schema that no external repository or regulator recognizes.

## 2. Evidence & Context
- **[VERIFIED FACT — Standards Audit, 2026-12-16]:** **Workflow Run RO-Crate (WRROC)** defines three standardized profiles (`Process Run Crate`, `Workflow Run Crate`, `Provenance Run Crate`) built on Schema.org JSON-LD and mapped semantically to **W3C PROV-O** (`Entity`, `Activity`, `Agent`) (`plos.org`, `researchobject.org`, retrieved `2026-12-16`).
- **[VERIFIED FACT — Tooling Alignment, 2026-12-16]:** Nextflow (`nf-prov` ≥1.4.0), Snakemake (`snakemake-report-plugin-rocrate`), WorkflowHub, and WfExS-backend natively produce and consume WRROC archives.

## 3. Alternatives Considered
- **Option A:** Custom proprietary `run_manifest.json` only.
- **Option B:** Dual-stored **Relational Provenance Graph (PostgreSQL)** + automatic export as **Workflow Run RO-Crate (`ro-crate-metadata.json`)** mapped to **W3C PROV-O**.

## 4. Trade-Off Analysis
| Option | Advantages | Disadvantages | Interoperability |
| :--- | :--- | :--- | :--- |
| Option A (Custom JSON) | Fast to hack | Zero interoperability with Zenodo, WorkflowHub, FAIR validators, or customer data lakes | **Poor** |
| **Option B (PG Graph + WRROC / PROV-O Export)** | Fast SQL lineage queries in UI + one-click standards-compliant RO-Crate ZIP export (FAIR-ready) | Requires maintaining a clean JSON-LD serializer alongside DB models (~300 LOC) | **Industry / FAIR Gold Standard** |

## 5. Recommendation & Decision
Adopt **Option B**:
- PostgreSQL stores immutable `provenance_nodes` (`Entity`: dataset/artifact/params, `Activity`: workflow_run/step, `Agent`: user/tool/container_digest) and `provenance_edges` (`used`, `wasGeneratedBy`, `wasAssociatedWith`, `wasDerivedFrom`).
- Every completed run automatically generates a downloadable **Workflow Run RO-Crate bundle** (`ro-crate-metadata.json` + checksummed artifacts + execution logs + parameter snapshot) validated with `rocrate` schema checks.

## 6. Risks & Mitigations
- **Risk:** Large input/output datasets bloat downloadable RO-Crate ZIPs.  
  **Mitigation:** Support two export modes: **Metadata-Only Crate** (with SHA-256 + URI pointers, <1 MB) and **Full Self-Contained Crate** (including small/medium artifacts).

## 7. Consequences
- Positions the platform as an open, non-locking FAIR infrastructure layer—directly addressing vendor lock-in objections from PIs and biotech R&D heads.
