# Security & Data Privacy Policy

## Local-First & Zero Silent Egress Guarantee

- SciForge Open-Source runs **locally with zero login required** and stores datasets and provenance bundles on your own machine (`SQLite WAL` + local SHA-256 `LocalCASStore`).
- **BYOK API Keys:** User-supplied AI API keys (`byok_external`) are held strictly in memory per request and are **never stored** in SQLite databases, RO-Crate exports, or audit logs.
- **Explicit Consent Gate:** External AI requests fail closed (`HTTP 403`) unless both the project's privacy lock (`allow_external_ai_egress`) and per-request confirmation (`confirm_external_egress`) are enabled.

## Reporting a Vulnerability

If you discover a security or data-leakage vulnerability:
1. **Do not** post exploitable details or secret leaks in a public GitHub issue.
2. Open a private GitHub Security Advisory on the repository with reproduction steps, affected version, and impact assessment.
3. Maintainers acknowledge reports within 72 hours and ship patched releases with changelog credit upon verification.
