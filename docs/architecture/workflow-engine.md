# Scientific Workflow Engine & Execution Adapter Architecture

**Document ID:** ARC-004  
**Date:** 2026-12-16  
**Decision Basis:** `ADR-004` (Wrap Nextflow + Containers via `ExecutionAdapter`; do not invent a custom DAG scheduler).

---

## 1. Execution Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> QUEUED: POST /runs (DB transaction + job_queue)
    QUEUED --> STAGING: Worker claims job (SKIP LOCKED)
    STAGING --> RUNNING: Inputs verified (SHA-256) & adapter launched
    RUNNING --> COLLECTING: Process exited 0
    RUNNING --> FAILED: Non-zero exit / OOM / validation fail
    RUNNING --> CANCELED: User cancel signal
    QUEUED --> CANCELED: User cancel before start
    COLLECTING --> SUCCEEDED: Outputs hashed, registered & WRROC built
    COLLECTING --> FAILED: Missing declared outputs / checksum error
    FAILED --> QUEUED: User Retry (spawns child run_id + -resume)
```

---

## 2. `ExecutionAdapter` Python Interface

Every compute backend implements one strict async/sync interface:

```python
class ExecutionAdapter(Protocol):
    adapter_key: str  # "local_container" | "nextflow_local" | "slurm_ssh" | "snakemake"

    def stage_inputs(self, run_spec: RunSpec, workdir: Path) -> StagedWorkspace: ...
    def submit(self, run_spec: RunSpec, staged: StagedWorkspace) -> ExternalHandle: ...
    def poll(self, handle: ExternalHandle) -> AdapterStatus: ...
    def stream_logs(self, handle: ExternalHandle) -> Iterator[LogChunk]: ...
    def cancel(self, handle: ExternalHandle) -> None: ...
    def collect_outputs(self, run_spec: RunSpec, staged: StagedWorkspace) -> RunArtifacts: ...
```

---

## 3. Supported Execution Adapters (Phased)

### Adapter 1: `LocalContainerAdapter` (Stage 1 MVP)
- **Use Case:** Fast single-step tools (Gemmi/Biotite structure inspection, Biopython sequence validation, Polars statistical plots) taking <60s.
- **Execution:** Runs pinned OCI container image (`docker run --rm --read-only --network=none --cpus=... --memory=... -v ...:ro -v out:rw`) — or isolated `uv` Python 3.12 subprocess in local dev mode when Docker socket is restricted.
- **Why Both Local Container & Nextflow:** Avoids Nextflow's 3–5s JVM cold-start penalty on interactive 1-second previews while maintaining identical `RunSpec` and RO-Crate output contracts.

### Adapter 2: `NextflowAdapter` (Stage 1 MVP)
- **Use Case:** Multi-step bioinformatics pipelines (e.g., FastQC -> trimming -> MultiQC; future `nf-core` workflows).
- **Execution:**
  - Generates clean `params.json` + pinned `nextflow.config` (`docker.enabled = true` or `apptainer.enabled = true`, CPU/RAM limits).
  - Invokes `nextflow run <pipeline.nf> -params-file params.json -with-trace trace.txt -with-report report.html -with-dag dag.mmd`.
  - Enables **`nf-prov`** plugin (`ro-crate-metadata.json` native emission) and parses `trace.txt` into `run_steps` rows (CPU%, peak RSS, duration, exit code, container hash).
  - Supports `-resume` via preserved `work/` directory keyed to project workspace for cheap retries!

### Adapter 3: `SlurmSSHAdapter` (Stage 3 — Institutional HPC)
- **Use Case:** Labs & CROs running Nextflow/Apptainer on campus or cloud SLURM clusters (`sbatch`, `squeue`, `sacct`, `scancel`).
- **Mechanism:** Connects over user-authenticated SSH/Paramiko or OpenSSH ControlMaster to submit either a head Nextflow SLURM-executor job (`process.executor = 'slurm'`, `apptainer.enabled = true`) or standalone `sbatch` container script, streaming logs back incrementally.
- **Security:** Never requires root privileges on the HPC cluster; respects cluster Apptainer image caches and institutional fair-share queues.

### Adapter 4: `SnakemakeAdapter` (Stage 4)
- Wraps `snakemake --cores N --use-apptainer` + `snakemake-report-plugin-rocrate` for Python-native academic pipelines.
