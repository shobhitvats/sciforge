# System Architecture (Modular Monolith Control Plane)

**Document ID:** ARC-001  
**Date:** 2026-12-16  
**Key ADRs:** `ADR-003` (Lean Stack), `ADR-004` (ExecutionAdapter), `ADR-005` (Storage Protocol), `ADR-006` (RO-Crate/PROV), `ADR-007` (Optional AI).

---

## 1. Architectural Philosophy
1. **Modular Monolith First:** Single FastAPI application with strict internal package boundaries (`workspace`, `datasets`, `registry`, `workflows`, `execution`, `provenance`, `reporting`, `ai_gateway`) backed by one PostgreSQL 16 database. Microservices are deferred until proven bottlenecks demand splitting.
2. **Control Plane vs. Compute Plane Separation:** The control plane (API, UI, PostgreSQL, CAS metadata) never executes heavy scientific workloads in-process. All scientific code executes inside isolated **Execution Adapters** (Docker, Apptainer, Nextflow, SLURM).
3. **14 GiB Workstation Compatibility:** Eliminates Redis, Celery, Keycloak JVM, Next.js SSR, and deprecated MinIO in MVP (`ADR-003`, `ADR-005`), keeping total platform memory overhead under **1.5 GiB**.

---

## 2. Component Diagram (C4 Container View)

```mermaid
flowchart TB
    User["Researcher / Bioinformatician / Admin"] --> Web["Web SPA (React 19 + Vite + TypeScript)<br/>Mol* 3D Viewer | Plotly Charts | Guided + YAML Forms"]
    Web -->|"HTTPS REST + SSE Logs"| API["FastAPI Modular Monolith (Python 3.12 via uv)"]
    
    subgraph ControlPlane["Control Plane (Modular Monolith)"]
        API --> AuthMod["Auth & RBAC Module"]
        API --> WorkMod["Research Workspace Graph"]
        API --> DataMod["Dataset Registry & Format Sniffer"]
        API --> RegMod["Plugin Registry (plugin.yaml)"]
        API --> WfMod["Workflow & Run Orchestrator"]
        API --> ProvMod["Provenance Engine (WRROC + W3C PROV-O)"]
        API --> RepMod["Evidence-Bound Report Builder"]
        API --> AIMod["Optional AI Gateway (Disabled / Ollama / BYOK)"]
    end

    ControlPlane --> PG[("PostgreSQL 16<br/>Relational State + SKIP LOCKED Queue")]
    ControlPlane --> ObjStore["ObjectStore Protocol<br/>Dev: Local CAS | Prod: SeaweedFS / RustFS / S3"]
    
    PG --> Worker["Async Worker Process (Python 3.12)"]
    Worker -->|"ExecutionAdapter"| LocalExec["Local Docker / uv Sandbox"]
    Worker -->|"ExecutionAdapter"| NFExec["Nextflow DSL2 + nf-prov"]
    Worker -->|"Stage 3 SLURM SSH"| SlurmExec["Institutional SLURM + Apptainer"]
```

---

## 3. Monorepo Directory Layout (Planned for Stage 1)

```text
scientific-platform/
├── applications/
│   ├── api/                 # FastAPI app, routers, OpenAPI, Alembic migrations
│   ├── worker/              # Postgres SKIP LOCKED / Procrastinate job runner
│   └── web/                 # React 19 + Vite + TypeScript SPA
├── packages/
│   ├── core-domain/         # Pure domain models, RBAC policies, Workspace graph
│   ├── core-storage/        # ObjectStore protocol (LocalCAS, S3/SeaweedFS)
│   ├── core-provenance/     # W3C PROV-O graph + Workflow Run RO-Crate builder
│   ├── core-reporting/      # HTML/PDF/LaTeX/DOCX/CSV evidence-linked compiler
│   └── execution-sdk/       # ExecutionAdapter interface + Nextflow/Docker/SLURM
├── integrations/
│   ├── compbio-seq-qc/      # Clean-room Sequence & FASTQ QC plugin
│   ├── compbio-struct-qc/   # Clean-room PDB/mmCIF inspection (Gemmi/Biotite)
│   └── compbio-stats/       # Clean-room Polars/SciPy/Plotly statistical QC
├── tests/                   # Unit, API integration, and golden scientific regression tests
├── infrastructure/          # Docker Compose profiles (dev, lab-server), CI workflows
└── docs/                    # Persistent knowledge & decision system (Stage 0)
```

---

## 4. RAM & Process Budget (Local 14 GiB Workstation Target)

| Process | MVP Idle RAM | Notes |
| :--- | :---: | :--- |
| PostgreSQL 16 | ~150–250 MB | Tuned `shared_buffers=256MB` for local dev |
| FastAPI (`uvicorn`) | ~120–180 MB | Async I/O + streaming uploads |
| Python Worker | ~80–120 MB | Spawns transient containers/Nextflow only during active runs |
| React + Vite (dev) / Static (prod) | ~250 MB dev / 0 MB prod | Built bundle served via FastAPI or Nginx |
| **Total Platform Overhead** | **~600 MB – 800 MB** | Leaves >12 GiB on clean boot for scientific containers |
