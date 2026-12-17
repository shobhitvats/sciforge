# ADR-003: Hardware-Aware Lean Modular Monolith Stack (React+Vite, FastAPI Python 3.12, PostgreSQL 16)

**Date:** 2026-12-16  
**Status:** Accepted (Class B — Reversible Engineering Architecture)  
**Decision Class:** Class B (Document & Proceed)  
**Confidence Level:** High

---

## 1. Problem Statement
Part VII of the Master Project Brief proposes candidate technologies (Next.js, FastAPI, PostgreSQL, Redis+Celery, Prometheus+Grafana, external IdP). We must validate these choices against our **14 GiB usable RAM local workstation**, self-hosted lab/HPC deployment reality, and small-team maintenance budget.

## 2. Evidence & Context
- **[VERIFIED FACT — Local Hardware Audit, 2026-12-16]:** `vats-GF65-Thin-10UE` has `14 GiB` total RAM (~13 GiB currently used under desktop/IDE load, leaving 1.7 GiB free), 12 CPU threads (i7-10750H), and an RTX 3060 Mobile with an NVML driver mismatch (`580.196`).
- **[VERIFIED FACT — System Python Audit, 2026-12-16]:** System `python3` is `3.14.4`, while `uv` is installed at `~/.local/bin/uv`. Many scientific Python C-extension packages (`rdkit`, `biotite`, `numba`, `scipy`) lag behind Python 3.14 binary wheels.
- **[HYPOTHESIS — Deployment Simplicity]:** Self-hosted lab servers and VPC customers strongly prefer a 2–3 container stack (`api`, `worker`, `postgres` + optional static UI) over a 9-container distributed stack (Next.js SSR + Redis + Celery + Beat + Flower + Keycloak + MinIO + Prometheus + Grafana).

## 3. Alternatives Considered
1. **Frontend:** React 19 + Vite + TypeScript SPA vs Next.js (App Router SSR).
2. **Backend & Runtime:** Python 3.12 (`uv`) + FastAPI vs Django vs Go/Rust.
3. **Background Job Queue:** PostgreSQL-backed queue (`Procrastinate` / `SKIP LOCKED` worker) vs Redis + Celery.
4. **Auth:** Built-in JWT/Session + Argon2id + optional OIDC client vs self-hosted Keycloak JVM container.

## 4. Trade-Off Analysis
| Component | Candidate in Brief | Recommended Choice | Why It Wins |
| :--- | :--- | :--- | :--- |
| **Frontend** | Next.js | **React 19 + Vite + TypeScript** | Authenticated scientific workbench needs zero SEO SSR. Vite serves static assets via FastAPI/Nginx (0 MB Node SSR runtime in prod, ~3x lower dev RAM). |
| **Backend** | Python + FastAPI | **Python 3.12 (`uv`) + FastAPI** | Native ecosystem match for scientific Python, Pydantic v2 contracts, OpenAPI auto-docs, async SSE logs. Pinning `3.12` avoids Python 3.14 wheel gaps. |
| **Job Queue** | Redis + Celery | **PostgreSQL 16 Queue (`Procrastinate` / `SKIP LOCKED`)** | Eliminates Redis broker, eliminates dual-state drift between Celery & DB, saves ~300–500 MB RAM, gives transactional job enqueueing (`BEGIN; INSERT run; INSERT job; COMMIT;`). |
| **Auth** | External/OSS IdP | **Built-in Argon2id + HttpOnly Sessions/JWT + OIDC/Keycloak adapter (Stage 4)** | Keycloak JVM eats 512 MB–1 GB RAM for zero Stage 1 value. Built-in RBAC + OIDC interface allows instant enterprise SSO later. |

## 5. Recommendation & Decision
Adopt a **3-process Modular Monolith**:
1. **Web Client:** React 19 + Vite + TypeScript + Tailwind + Plotly + Mol* (built as static bundle).
2. **API Server:** FastAPI (Python 3.12 via `uv`) + SQLAlchemy 2.0 + Alembic + structlog.
3. **Worker Process:** Single Python worker polling PostgreSQL (`SKIP LOCKED` / `Procrastinate`) dispatching containerized/Nextflow runs, keeping total dev footprint under ~1.2 GiB RAM.

## 6. Risks & Mitigations
- **Risk:** High job throughput (>500 jobs/sec) outgrows Postgres queue polling.  
  **Mitigation:** Scientific runs are long-lived (seconds to hours), not millisecond web tasks; Postgres handles thousands of scientific jobs/min effortlessly. An abstract `JobDispatcher` interface allows swapping in Redis/Valkey/Temporal in Stage 4+ without touching business logic.

## 7. Consequences
- Single `docker compose up` or native `uv run` starts the entire platform on a 14 GiB laptop or institutional VM.
- Zero Redis/Keycloak/Next.js SSR operational tax during MVP.
