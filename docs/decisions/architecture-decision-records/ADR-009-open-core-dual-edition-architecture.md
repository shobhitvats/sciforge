# ADR-009: Open-Core Dual-Edition Architecture & Cross-Platform Local Mode

**Date:** 2026-12-17  
**Status:** Accepted (Class B — Architecture Separation; Public GitHub Push Remains Class C Founder Gate)  
**Decision Class:** Class B (Document & Proceed)  
**Confidence Level:** High

---

## 1. Problem Statement
SciPlatform must simultaneously serve two distinct missions:
1. **Open-Source Community & Academic Workbench (Apache-2.0):** A frictionless, **no-login** single-user research workbench compatible with Linux, macOS, and Windows (SQLite WAL + `LocalCASStore`, Bring-Your-Own-Key / Ollama AI, all 16 scientific engines across 5 domains, 60 ready workflows, 150k+ federated catalog, WRROC provenance) that builds GitHub adoption and stands as a strong standalone engineering portfolio.
2. **Closed-Source Commercial Edition (`sciplatform-enterprise`, Proprietary):** A team, CRO, and institutional platform reserving high-willingness-to-pay capabilities (multi-user RBAC & SSO, organization quotas & WORM audit trails, SLURM HPC & S3/SeaweedFS storage, parallel cluster sweeps, and metered team AI) with a lossless 1-command migration path from Open Source.

## 2. Architecture Decision
Adopt a **Clean-Core + Lazy Extension Seams** topology rather than in-repo boolean feature flags or hard forks:
1. **5 Extension Seams:**
   - `edition.py` (`effective_edition`, `effective_auth_mode`, `get_capabilities`, `enforce_storage_quota`, `enforce_run_quota`): defaults to `NoOpQuotaGuard` and `local_single_user` auth in OSS mode, lazily wiring `quotas.py` in Enterprise builds.
   - `auth.py` (`ensure_local_single_user_workspace`): auto-provisions an idempotent solo researcher workspace (`local@sciplatform.local`) on startup when `auth_mode == "local_single_user"`, preserving full `project_id` / `org_id` / SHA-256 relational parity for seamless `OSS -> Enterprise` migration.
   - `packages/execution_sdk/adapters.py` (`register_adapter`) + optional `enterprise_adapters.py`: keeps `local_subprocess`, `local_container`, and `nextflow_local` in OSS; isolates `SlurmSshAdapter` behind lazy optional registration.
   - `applications/api/dependencies.py` (`register_storage_backend`, `SCIPLATFORM_EXTRA_PLUGINS_DIR`): defaults OSS to `LocalCASStore` and lazy-loads `S3ObjectStore` only in Enterprise mode.
   - `GET /api/v1/system/capabilities`: tells the React workbench (`App.tsx`) whether login, RBAC, SLURM, Run Approvals, and `platform_collab_api` are enabled, ensuring zero broken calls or 404s in OSS mode.
2. **Standalone OSS Export & Lossless Migration (`scripts/export_oss_repo.py`, `scripts/migrate_oss_to_enterprise.py`):**
   - `export_oss_repo.py` produces a self-contained Apache-2.0 repository tree with all proprietary/strategy files stripped and passes `check_hygiene.py --oss-strict` + full OSS `pytest`.
   - `migrate_oss_to_enterprise.py` imports any OSS `backup_restore.py` archive (SQLite + LocalCAS) into Enterprise Postgres/DB preserving 100% of SHA-256 checksums and provenance DAGs.
3. **Cross-Platform Guarantees (Linux, macOS, Windows):**
   - `sqlalchemy.engine.make_url` SQLite path parsing (Windows drive-letter support) + SQLite `WAL` / `busy_timeout=5000`.
   - Windows `python3` entrypoint resolution, `.as_posix()` Docker volume mounts, `SIGBREAK` worker signal handling, actionable Windows `NextflowAdapter` WSL2/Docker guidance, and optional single-port `--serve-web` (`SCIPLATFORM_SERVE_WEB_DIST=true`) static UI serving.

## 3. Consequences
- Open-Source users run SciPlatform locally in under 3 minutes with zero login walls, zero PostgreSQL setup, and full scientific reproducibility.
- Commercial customers convert for real team/cluster/compliance superpowers (`SSO`, `SLURM`, `S3`, `21 CFR Part 11`, `SKIP LOCKED` parallel sweeps, org quotas, and `platform_collab_api`) via a lossless 1-command migration.
