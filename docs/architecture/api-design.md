# API Design & Contracts (FastAPI / OpenAPI 3.1)

**Document ID:** ARC-003  
**Date:** 2026-12-16  
**Style:** Versioned REST (`/api/v1/...`), strict Pydantic v2 request/response models, RFC 9457 Problem Details error envelopes, and Server-Sent Events (SSE) for real-time workflow logs.

---

## 1. Core API Principles
1. **Explicit Versioning:** All routes live under `/api/v1`.
2. **Idempotency:** `POST /runs` and `POST /datasets/upload` support an optional `Idempotency-Key` header to prevent duplicate HPC/Nextflow submissions on flaky lab Wi-Fi.
3. **Pagination & Filtering:** Cursor-based pagination (`?limit=50&cursor=...`) on all collection endpoints.
4. **Standard Error Envelope (`application/problem+json`):**
   ```json
   {
     "type": "https://sciplatform.local/errors/format-validation-failed",
     "title": "Dataset format validation failed",
     "status": 422,
     "detail": "PDB file missing ATOM/HETATM coordinate records on line 14",
     "instance": "/api/v1/projects/proj_123/datasets",
     "request_id": "req_9f8c7a"
   }
   ```

---

## 2. Endpoint Surface (Stage 1–2 MVP)

### Auth & Tenancy
- `POST /api/v1/auth/register` / `POST /api/v1/auth/login` / `POST /api/v1/auth/logout`
- `GET /api/v1/me` — Current user, organizations, and active roles.

### Research Workspace & Knowledge Graph
- `POST /api/v1/projects` / `GET /api/v1/projects` / `GET /api/v1/projects/{project_id}`
- `POST /api/v1/projects/{project_id}/items` — Create Objective, Hypothesis, Note, Task, LiteratureRef (with optional DOI auto-lookup via Crossref/PubMed public APIs).
- `POST /api/v1/projects/{project_id}/links` — Connect Workspace items, Datasets, Runs, and Reports.
- `GET /api/v1/projects/{project_id}/graph` — Returns nodes + edges for workspace lineage view.

### Scientific Data Registry
- `POST /api/v1/projects/{project_id}/datasets` — Multipart streaming upload or local-path registration; returns SHA-256, detected format, and validation summary.
- `GET /api/v1/datasets/{dataset_id}/versions` — Full immutable version list.
- `GET /api/v1/datasets/{dataset_id}/preview` — Truncated safe preview (PDB header, FASTQ read stats, CSV first 100 rows).
- `GET /api/v1/datasets/{dataset_id}/download` — Streaming download with `Content-Digest: sha-256=...`.

### Plugin Registry & Workflows
- `GET /api/v1/plugins` — Filter by `domain`, `input_format`, `min_validation_level`.
- `GET /api/v1/plugins/{plugin_key}/{version}` — Returns full `plugin.yaml` manifest + JSON Schema for dynamic UI rendering.
- `POST /api/v1/projects/{project_id}/workflows` — Save or import workflow definition.

### Workflow Execution & Monitoring
- `POST /api/v1/projects/{project_id}/runs` — Enqueues run transactionally into `workflow_runs` + `job_queue`; returns `202 Accepted` with `run_id`.
- `GET /api/v1/runs/{run_id}` — Status, step statuses, parameter snapshot, container digest, output dataset IDs.
- `GET /api/v1/runs/{run_id}/logs/stream` — **SSE (`text/event-stream`)** tailing step stdout/stderr live.
- `POST /api/v1/runs/{run_id}/cancel` — Sends cancel signal to active adapter (`docker kill` / Nextflow SIGTERM / `scancel`).
- `POST /api/v1/runs/{run_id}/retry` — Creates child run linked via `prov:wasDerivedFrom` using `-resume` where supported.
- `GET /api/v1/runs/compare?run_a=...&run_b=...` — Parameter, software digest, and output metric diff.

### Provenance & Scientific Reporting
- `GET /api/v1/runs/{run_id}/provenance` — W3C PROV-O JSON-LD graph.
- `GET /api/v1/runs/{run_id}/ro-crate?mode=metadata|full` — Streams compliant **Workflow Run RO-Crate `.zip`**.
- `POST /api/v1/projects/{project_id}/reports` — Compiles report blocks from selected `run_ids` + `dataset_ids`.
- `GET /api/v1/reports/{report_id}/export?format=html|pdf|latex|docx|csv|xlsx|json` — Streams compiled report artifact.
