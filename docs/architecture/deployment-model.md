# Deployment Model (Local to Institutional HPC & Cloud VPC)

**Document ID:** ARC-007  
**Date:** 2026-12-16  
**Core Rule:** Identical modular monolith codebase runs on a founder's 14 GiB laptop, a lab's Linux server, an institute's SLURM bridge, or a biotech's AWS/GCP VPC.

---

## 1. Four Supported Deployment Profiles

| Profile | Target User | Components Running | Storage & Compute | Estimated Memory |
| :--- | :--- | :--- | :--- | :---: |
| **1. Local Developer / Community Single-User** | Scholars, local evaluation, dev (`14 GiB` laptop) | `FastAPI` + `PG Worker` + `PostgreSQL 16` + static `Vite` bundle | `LocalCASStore` (`./data/objects`) + Local Docker / `uv` + Nextflow | **~0.8 – 1.4 GiB** |
| **2. Lab / Biotech Server (Docker Compose)** | 5–25 person biotech startups, CROs, academic labs | Reverse proxy (Caddy/Nginx) + `api` + `worker` + `postgres` + **RustFS/SeaweedFS (Apache 2.0)** | Local RAID/NAS volumes + multi-core Docker/Nextflow | **~2.0 – 4.0 GiB** |
| **3. Institutional HPC Bridge (Stage 3)** | University core facilities, IISER/CSIR/IIT labs | Profile 2 control plane on institution VM | `SlurmSSHAdapter` submitting Apptainer `.sif` + Nextflow to campus SLURM nodes | Control plane ~2–4 GiB |
| **4. Cloud VPC / Enterprise (Stage 4)** | Growth biotechs, pharma R&D | Containerized `api` + horizontally scaled `worker` pods + Managed RDS Postgres | AWS S3 / GCS / SeaweedFS + AWS Batch / Nextflow Tower-free executor | Auto-scaled |

---

## 2. Backup, Migration & Observability Strategy
- **Database Migrations:** `alembic upgrade head` executed via CI-tested pre-start gate; automated `pg_dump` cron backup to separate volume/S3 bucket with daily retention.
- **Object Storage Durability:** Immutable SHA-256 blobs allow incremental `rsync` / S3 replication without lock contention.
- **Observability:** Structured JSON logs (`structlog`) with `request_id` and `run_id` correlation from Day 1; optional `/metrics` Prometheus endpoint + Grafana profile (`docker compose --profile monitoring up`) omitted by default on laptops to conserve RAM.
