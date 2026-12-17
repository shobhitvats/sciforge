# Architecture & Empirical Benchmarks Case Study

SciPlatform was architected from first principles as a **local-first, clean-room scientific operating plane** solving three persistent failures in computational science: infrastructure fragmentation, irreproducible scripts, and prohibitive LLM/cloud lock-in.

## 1. System Topology & Clean Extension Seams (`ADR-003`, `ADR-009`)

```
[ React 19 + Vite UI ]  <-- HTTP + GZip (-83% JSON) -->  [ FastAPI Control Plane ]
         |                                                         |
   Capabilities Hook                                     SQLite WAL / Postgres
  (auth_required, rbac,                                 + LocalCAS / S3 ObjectStore
   slurm, collab_ai)                                               |
                                                          [ JobQueue Worker ]
                                                                   |
                          +--------------------+-------------------+
                          |                    |                   |
                 LocalSubprocess        LocalContainer         Nextflow DSL2
                 (Python 3.12)       (Docker --network=none)   (+ Enterprise SLURM)
```

- **Open-Core Seam Design:** Five explicit injection seams (`AuthProvider`, `QuotaGuard`, `StorageRegistry`, `AdapterRegistry`, `AiTrackRegistry`) cleanly separate the standalone **Apache-2.0 Open-Source Core** (`local_single_user`, SQLite WAL, `LocalCASStore`, local/container/Nextflow, BYOK/Ollama) from **SciPlatform Enterprise** (RBAC, SSO, SLURM arrays, S3, quotas, 21 CFR Part 11 approvals) with 100% database schema parity.

## 2. Measured Performance & Engineering Benchmarks (`v5.2.0`)

| Subsystem | Metric | Measured Result | Engineering Mechanism |
| :--- | :--- | :--- | :--- |
| **Zero-Token AI Routing** | Catalog context avoided | **39,670 tokens saved / query (`100%`)** | In-memory `CapabilityGraphIndex` (**123 nodes, 392 edges, 1,350 terms**) |
| **Graph Routing Latency** | Avg / Max across 5 domains | **`0.054 ms` avg / `0.066 ms` max** | `O(q + k)` inverted postings + 1-hop `format -> plugin -> workflow` boost |
| **External LLM Budget** | Prompt & cache efficiency | **`~98–100%` token reduction** | `compact_json`, `<=550` in / `<=280` out caps, 256-entry SHA-256 LRU cache |
| **Backend Query Complexity** | `list_datasets`, `plan`, `audit` | **`O(1)` SQL batch roundtrips** | Replaced `N+1` `DatasetVersion`/`Dataset` loops with batched `IN (...)` |
| **HTTP Payload Compression** | `/api/v1/workflows/catalog` | **`-83.0%` (`82,835 B -> 14,066 B`)** | SSE-safe `SelectiveGZipMiddleware` |
| **Frontend Entry Bundle** | `index-*.js` gzipped | **`-23.6%` gzip (`114.97 -> 87.88 kB`)** | `React.lazy` Workbench tabs + Vite manual vendor chunking (`29.1%` raw reduction) |
| **Scientific Accuracy** | 8 Level-4 Reference Suites | **`157 / 157` cases pass** | Independent checks against RCSB CC0 crystals, NIST `NumAcc1`, RDKit & SciPy |

## 3. Verification Rigor

- Zero AGPL/GPL dependencies enforced automatically via `scripts/check_hygiene.py` across both Python (`pip-licenses`) and npm (`package-lock.json`).
- Standalone Apache-2.0 repository export verified programmatically (`scripts/export_oss_repo.py --verify`), guaranteeing clean separation and reproducible builds across Linux, macOS, and Windows.
