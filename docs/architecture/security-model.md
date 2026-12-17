# Security, Privacy & Compliance Model

**Document ID:** ARC-006  
**Date:** 2026-12-16  
**Compliance Baselines:** India **DPDP Act 2023 & Rules** (`2026-12-16`), OWASP ASVS Level 1–2, and Biotech/CRO IP Confidentiality.

---

## 1. Threat Model & Key Assets
1. **Proprietary Scientific Data:** Novel protein sequences, drug targets, clinical FASTQ cohorts uploaded by biotech/CRO users.
2. **Compute Credentials:** Institutional SLURM SSH private keys and customer cloud tokens.
3. **Provenance Integrity:** Tamper resistance of `audit_logs`, `object_blobs` SHA-256 checksums, and `workflow_runs` results.

---

## 2. Security Controls by Layer

### Authentication & Authorization
- **Password Hashing:** `Argon2id` (memory-hard, OWASP recommended).
- **Session Model:** Short-lived JWT access tokens + rotating HttpOnly/SameSite=Lax refresh cookies (never localStorage raw long-lived tokens).
- **RBAC:** Organization roles (`org_admin`, `member`) + Project-level roles (`owner`, `maintainer`, `researcher`, `viewer`). Every FastAPI route enforces dependency-injected `require_project_role(...)` checks—zero wildcard CORS in production (explicit allowlist configured per environment).
- **Enterprise Auth (Stage 4):** Pluggable OIDC / SAML 2.0 adapter (`Okta`, `Azure AD`, `Keycloak`, university Shibboleth/OIDC).

### Secrets & Compute Credentials
- Zero secrets in source code, git, or unencrypted DB columns.
- SLURM SSH keys / BYOK AI API keys encrypted at rest with `AES-GCM` / `Fernet` using a master key injected via environment / Docker Secrets / Vault.
- Containerized runs receive **only** explicit input file mounts—never environment variables containing DB passwords or other tenants' secrets.

### Container & Execution Sandboxing
- `LocalContainerAdapter` launches containers with:
  - `--user <non-root-uid>`
  - `--cap-drop=ALL` & `--security-opt=no-new-privileges`
  - `--network=none` by default (prevents silent phone-home or unlogged external downloads during deterministic runs)
  - `--read-only` root filesystem + isolated `/tmp` and `/output` scratch volumes
  - Strict `--memory` and `--cpus` cgroups (prevents runaway jobs from OOM-killing a 14 GiB workstation).

### AI Data-Egress Guardrail (`ADR-007`)
- Every project defaults to `allow_external_ai_egress = false`.
- When `false`, external LLM providers (OpenAI, Anthropic, Gemini) are **hard-blocked at the API gateway layer**. Only local air-gapped Ollama or deterministic non-AI logic may run.

### DPDP Act 2023 Compliance (India)
- **[VERIFIED FACT — `2026-12-16`]:** DPDP Act 2023 applies to startups without turnover exemptions.
- Platform implements: (1) explicit granular privacy notice at signup, (2) user-triggered data export & account deletion cascade (anonymizing audit references where legal retention applies while purging personal data), and (3) documented 72-hour breach response playbook for DPBI notification.
