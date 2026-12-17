# ADR-004: Pluggable Execution Adapter Wrapping Nextflow & OCI Containers

**Date:** 2026-12-16  
**Status:** Accepted (Class B — Reversible Engineering Architecture)  
**Decision Class:** Class B (Document & Proceed)  
**Confidence Level:** High

---

## 1. Problem Statement
Module 3 & Module 4 require creating, running, monitoring, pausing/canceling, retrying, and reproducing scientific pipelines across laptops, lab servers, SLURM HPC clusters, and cloud accounts. Should we build a custom Python DAG workflow scheduler or wrap an established scientific workflow engine?

## 2. Evidence & Context
- **[VERIFIED FACT — Local Environment, 2026-12-16]:** `nextflow` and `docker` are already installed on the founder's workstation (`~/.local/bin/nextflow`, `/usr/bin/docker`).
- **[VERIFIED FACT — Industry Standards, 2026-12-16]:** Nextflow (`nf-core`) and Snakemake are the dominant bioinformatics workflow engines, with academic citations more than doubling (`nih.gov`, `2026-12-16`). Nextflow natively supports Local, Docker, Apptainer/Singularity, SLURM, PBS, AWS Batch, Google Batch, and Kubernetes executors, plus native `nf-prov` RO-Crate provenance export.
- **[VERIFIED FACT — Brief Principle #6]:** *"Prefer established, scientifically validated open-source engines over unnecessary reinvention."*

## 3. Alternatives Considered
- **Option A:** Build a custom Python DAG workflow engine from scratch.
- **Option B:** Wrap **Nextflow** first + direct containerized Python/R task runner via an abstract `ExecutionAdapter` interface (adding SLURM SSH in Stage 2 and Snakemake/CWL adapters in Stage 3+).
- **Option C:** Embed Galaxy as the backend execution engine.

## 4. Trade-Off Analysis
| Option | Advantages | Disadvantages | Maintenance Cost |
| :--- | :--- | :--- | :--- |
| Option A (Custom DAG Engine) | Full control over Python internals | Reinvents SLURM/Apptainer/resume/retry/caching edge cases that took Nextflow 10+ years to harden | **Prohibitive** |
| Option B (ExecutionAdapter -> Nextflow + Container Runner) | Instant access to `nf-core` ecosystem, native SLURM/Apptainer/cloud executors, `-resume` caching, and `nf-prov` RO-Crate | Requires Java runtime for Nextflow; DSL2 learning curve hidden behind our typed `plugin.yaml` UI | **Low & Battle-Tested** |
| Option C (Embed Galaxy) | Huge existing tool shed | Heavy legacy Python monolith, Galaxy-centric data model clashes with our project-centric knowledge graph | **High coupling** |

## 5. Recommendation & Decision
Adopt **Option B**:
1. Define a clean `ExecutionAdapter` protocol (`submit`, `poll_status`, `stream_logs`, `cancel`, `collect_outputs`, `export_prov`).
2. **Stage 1 Adapters:**
   - `LocalContainerAdapter`: runs single-step deterministic tools (`docker run` / subprocess in pinned `uv` venv for dev) directly with resource caps.
   - `NextflowAdapter`: executes multi-step `.nf` pipelines (`nextflow run -with-trace -with-timeline -with-dag` + `nf-prov`).
3. **Stage 2 Adapter:** `SlurmSSHAdapter` (submits Nextflow or Apptainer jobs to institutional SLURM clusters using user-configured SSH/key agents without requiring root on the HPC).
4. **Stage 3+ Adapters:** `SnakemakeAdapter` and `CloudBatchAdapter`.

## 6. Risks & Mitigations
- **Risk:** Nextflow JVM startup adds ~3–5s overhead for tiny single-tool runs.  
  **Mitigation:** Use `LocalContainerAdapter` for fast interactive single-step analyses (<10s) and `NextflowAdapter` for multi-step pipelines and HPC batch runs.

## 7. Consequences
- Zero custom DAG scheduler bugs.
- Immediate compatibility with community `nf-core` pipelines in bioinformatics.
