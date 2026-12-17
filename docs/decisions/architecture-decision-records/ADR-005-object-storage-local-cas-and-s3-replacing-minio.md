# ADR-005: Content-Addressed Storage Protocol (Local FS + SeaweedFS/RustFS/S3) Replacing MinIO

**Date:** 2026-12-16  
**Status:** Accepted (Class B — Reversible Infrastructure Choice)  
**Decision Class:** Class B (Document & Proceed)  
**Confidence Level:** High

---

## 1. Problem Statement
Part VII of the brief suggested "S3-compatible storage or MinIO" for dataset artifacts, execution outputs, and provenance bundles. We must select an object storage backend that is commercially safe (permissive license), actively maintained, and lightweight on local 14 GiB RAM hardware.

## 2. Evidence & Context
- **[VERIFIED FACT — Ecosystem Audit, 2026-12-16]:** MinIO transitioned to **AGPLv3**, stripped features from its community console, withheld open-source binary releases, and **archived/deprecated its community GitHub repository** (`checkthat.ai`, `auroraiq.cloud`, `dev.to`, retrieved `2026-12-16`).
- **[VERIFIED FACT — Alternatives Audit, 2026-12-16]:**
  - **SeaweedFS:** Active, **Apache 2.0** license, excels at millions of small files + large blobs, supports S3 API, Object Lock, and bucket versioning.
  - **RustFS:** Active, **Apache 2.0** license, lightweight single-binary S3-compatible server written in Rust, low RAM footprint.
  - **Garage:** Active, small footprint (<1 GB RAM) for edge/geo-distribution, but **AGPL-3.0**.

## 3. Alternatives Considered
- **Option A:** MinIO (Brief candidate).
- **Option B:** `ObjectStore` abstraction with `LocalCASStore` (dev/laptop) + `S3CompatibleStore` targeting **SeaweedFS** or **RustFS** (self-hosted Apache 2.0) / **AWS S3 / Cloudflare R2** (cloud).
- **Option C:** Garage (AGPL-3.0).

## 4. Trade-Off Analysis
| Option | License | Maintenance | Local Laptop RAM | Enterprise Compatibility |
| :--- | :--- | :--- | :--- | :--- |
| MinIO | AGPLv3 | **Archived / Read-only** | Medium | High legal/upgrade risk |
| Garage | AGPL-3.0 | Active | Low | Copyleft risk for commercial dist |
| **LocalCASStore + SeaweedFS / RustFS / S3** | **Apache 2.0 / Managed** | **Active** | **0 MB (LocalCAS) / Low (RustFS)** | **100% Standard S3 SDK (`boto3`)** |

## 5. Recommendation & Decision
Reject MinIO. Implement a minimal `ObjectStore` Python Protocol (`put_by_sha256`, `get_stream`, `exists`, `presign_or_path`, `delete_if_unreferenced`):
- **Development / Single-User Desktop Profile:** `LocalCASStore` storing immutable files under `./data/objects/sha256/<prefix>/<hash>` (zero extra daemon, 0 MB RAM).
- **Lab Server / Multi-User Self-Hosted Profile:** `S3ObjectStore` backed by **RustFS** (single-node) or **SeaweedFS** (multi-node/high file-count) under **Apache 2.0**.
- **Cloud VPC Profile:** Native AWS S3 / GCP GCS (S3-interop) / Cloudflare R2.

## 6. Risks & Mitigations
- **Risk:** `RustFS` is newer than SeaweedFS and may have edge-case S3 API quirks.  
  **Mitigation:** Standardize on `boto3` S3 API with integration tests against both **SeaweedFS** (primary server default) and local filesystem CAS.

## 7. Consequences
- Clean Apache 2.0 licensing with zero AGPLv3 contamination.
- Seamless transition from laptop (`LocalCAS`) to institutional cluster/cloud (`S3`).
