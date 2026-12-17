# Database Design & Provenance Schema (PostgreSQL 16)

**Document ID:** ARC-002  
**Date:** 2026-12-16  
**ORM / Migrations:** SQLAlchemy 2.0 (async/sync typed models) + Alembic versioned migrations.

---

## 1. Entity-Relationship Overview

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ USERS_ROLES : has
    ORGANIZATIONS ||--o{ PROJECTS : owns
    USERS ||--o{ USERS_ROLES : belongs_to
    PROJECTS ||--o{ WORKSPACE_ITEMS : contains
    PROJECTS ||--o{ DATASETS : registers
    DATASETS ||--o{ DATASET_VERSIONS : versions
    DATASET_VERSIONS }o--|| OBJECT_BLOBS : stored_in
    PROJECTS ||--o{ WORKFLOW_DEFINITIONS : defines
    WORKFLOW_DEFINITIONS ||--o{ WORKFLOW_RUNS : executes
    WORKFLOW_RUNS ||--o{ RUN_STEPS : tracks
    WORKFLOW_RUNS ||--o{ PROVENANCE_EDGES : emits
    PROJECTS ||--o{ REPORTS : generates
    WORKFLOW_RUNS ||--o{ JOB_QUEUE : queued_as
```

---

## 2. Core Table Groups

### Group A: Tenancy, Users & Security
- `organizations` (`id`, `name`, `slug`, `plan_tier`, `storage_quota_bytes`, `created_at`)
- `users` (`id`, `email`, `password_hash_argon2id`, `full_name`, `is_active`, `created_at`)
- `org_memberships` (`id`, `org_id`, `user_id`, `role` [`org_admin`, `member`])
- `project_memberships` (`id`, `project_id`, `user_id`, `role` [`owner`, `maintainer`, `researcher`, `viewer`])
- `audit_logs` (`id`, `org_id`, `actor_user_id`, `action`, `resource_type`, `resource_id`, `ip_address`, `metadata_json`, `created_at` — **append-only**)

### Group B: Connected Research Workspace
- `projects` (`id`, `org_id`, `slug`, `title`, `description`, `allow_external_ai_egress` DEFAULT `false`, `created_by`, `created_at`)
- `workspace_items` (`id`, `project_id`, `item_type` [`objective`, `hypothesis`, `task`, `milestone`, `note`, `meeting`, `literature_ref`], `title`, `body_md`, `status`, `structured_meta_json` [e.g., DOI, BibTeX, due_date], `version`, `created_by`, `updated_at`)
- `workspace_links` (`id`, `project_id`, `source_type`, `source_id`, `target_type`, `target_id`, `relation` [`supports`, `tests`, `uses_dataset`, `cites`, `documents`], `created_at`)

### Group C: Content-Addressed Scientific Data Registry
- `object_blobs` (`sha256` PK, `byte_size`, `storage_backend` [`local_cas`, `s3`], `storage_key`, `ref_count`, `created_at`)
- `datasets` (`id`, `project_id`, `name`, `scientific_format` [`pdb`, `mmcif`, `fasta`, `fastq`, `csv`, `tsv`, `json`, `sdf`, `mol`, `smiles`], `description`, `latest_version_num`, `created_by`, `created_at`)
- `dataset_versions` (`id`, `dataset_id`, `version_num`, `blob_sha256` FK, `original_filename`, `validation_status` [`pending`, `valid`, `invalid`], `validation_report_json`, `summary_stats_json`, `user_metadata_json`, `created_by`, `created_at`)

### Group D: Plugins, Workflows, Runs & Job Queue
- `plugins` (`id`, `plugin_key`, `version`, `domain`, `validation_level` [1–6], `manifest_json`, `container_image_digest`, `license_spdx`, `is_active`, `created_at`)
- `compute_targets` (`id`, `org_id`, `name`, `target_type` [`local_docker`, `local_uv`, `nextflow_local`, `slurm_ssh`, `aws_batch`], `config_encrypted_json`, `max_cpus`, `max_mem_gb`, `created_at`)
- `workflow_definitions` (`id`, `project_id`, `name`, `engine` [`container_step`, `nextflow_dsl2`], `plugin_id` nullable, `definition_yaml_or_nf`, `default_params_json`, `git_commit_sha`, `version_num`, `created_at`)
- `workflow_runs` (`id`, `project_id`, `workflow_def_id`, `compute_target_id`, `status` [`queued`, `running`, `succeeded`, `failed`, `canceled`], `approval_status` [`draft`, `reviewed`, `approved`], `params_json`, `param_overrides_json`, `engine_version`, `container_digest`, `started_at`, `completed_at`, `wall_time_ms`, `exit_code`, `error_summary`, `ro_crate_blob_sha256`, `created_by`)
- `run_steps` (`id`, `run_id`, `step_name`, `process_id`, `external_job_id` [e.g., SLURM job id], `status`, `cpu_ms`, `peak_rss_mb`, `stdout_blob_sha256`, `stderr_blob_sha256`, `started_at`, `completed_at`)
- `job_queue` (`id`, `run_id`, `status` [`pending`, `locked`, `done`, `failed`], `attempts`, `max_attempts`, `locked_by`, `locked_at`, `scheduled_at` — polled via `SELECT ... FOR UPDATE SKIP LOCKED`)

### Group E: W3C PROV-O Provenance & Evidence-Bound Reporting
- `provenance_nodes` (`id`, `project_id`, `prov_class` [`Entity`, `Activity`, `Agent`], `ref_table`, `ref_id`, `sha256_digest`, `attributes_json`)
- `provenance_edges` (`id`, `project_id`, `subject_node_id`, `predicate` [`prov:used`, `prov:wasGeneratedBy`, `prov:wasAssociatedWith`, `prov:wasDerivedFrom`], `object_node_id`, `created_at`)
- `reports` (`id`, `project_id`, `title`, `template_key`, `content_json` [blocks tagged `computed_metric` | `ai_interpretation` | `human_prose` with `evidence_refs`], `exported_formats_json`, `created_by`, `created_at`)

---

## 3. Data Integrity Rules
1. `object_blobs` and `dataset_versions` are **immutable**. Fixing or cleaning a dataset creates `version_num + 1` linked via `prov:wasDerivedFrom`.
2. Deleting a project soft-deletes workspace rows first and decrements `object_blobs.ref_count` safely so shared content-addressed artifacts never corrupt sibling projects.
3. Sensitive compute credentials (`slurm_ssh` keys/hosts) are encrypted at rest via envelope encryption (`Fernet` / KMS key from env, never stored in git).
