# Changelog

All notable changes to this project (strategy, architecture, scientific validation, and software releases) are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [5.2.0] - 2026-12-17

### Added — Open-Core Dual-Edition Separation, 3-OS Cross-Platform Launchers & GitHub Readiness (`ADR-009`)
- **Open-Source No-Login Mode & Dual-Edition Seams (`applications/api/edition.py`, `auth.py`, `config.py`, `dependencies.py`, `main.py`, `App.tsx`, `SecondaryModules.tsx`, `RunsProvenanceModule.tsx`):**
  - Added `SCIPLATFORM_EDITION=oss|enterprise`, `SCIPLATFORM_AUTH_MODE=local_single_user|jwt_rbac`, public `GET /api/v1/system/capabilities`, `GET /api/v1/system/workspace/export`, and idempotent `ensure_local_single_user_workspace()`. In `oss` mode, SciPlatform boots directly into `CoScientistStudio` with zero login wall and zero broken enterprise calls, cleanly isolating `auth.py`, `collaboration.py`, `admin.py`, `quotas.py`, `s3_store.py`, `enterprise_adapters.py` (`SlurmSshAdapter`), `POST /runs/{id}/approval`, and `platform_collab_api`.
  - Added extension seams (`register_adapter`, `register_storage_backend`, `SCIPLATFORM_EXTRA_PLUGINS_DIR`) and capability-gated Upgrade info cards preserving 100% single-user scientific integrity in OSS.
- **Cross-Platform Linux / macOS / Windows Support (`db.py`, `adapters.py`, `worker.py`, `pyproject.toml`, `.gitattributes`, `launch.sh`, `launch.ps1`, `launch.bat`, `infrastructure/docker-compose.oss.yml`):**
  - Fixed Windows SQLite drive-letter URL parsing via `make_url` + enabled `PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000; PRAGMA synchronous=NORMAL;`; moved `psycopg[binary]` to optional `[postgres]` extra; resolved `python`/`python3` entrypoints; POSIX-normalized Docker mounts; added Windows `NextflowAdapter` WSL2/Docker guidance; added worker `SIGBREAK`; added single-port `SCIPLATFORM_SERVE_WEB_DIST=true` static SPA serving on `:8000`; and created native 1-command launchers (`launch.sh`, `launch.ps1`, `launch.bat`, `Dockerfile.oss`, `docker-compose.oss.yml`).
- **Standalone Apache-2.0 OSS Exporter, Lossless Migration CLI, Hygiene v2 & 3-OS CI (`scripts/export_oss_repo.py`, `scripts/migrate_oss_to_enterprise.py`, `scripts/check_hygiene.py`, `.github/workflows/ci.yml`):**
  - Built deterministic OSS exporter (`--verify`), 1-command SQLite/LocalCAS -> Enterprise migration CLI with SHA-256 verification, npm license + `--oss-strict` public-leak scanner in `check_hygiene.py`, and 3-OS GitHub Actions matrix (`ubuntu-latest`, `macos-latest`, `windows-latest`).
- **GitHub Traction & Portfolio Suite:** Added `LICENSE` (Apache-2.0), `NOTICE`, `CITATION.cff` (`repository-code`), `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, GitHub issue/PR templates, `assets/demo/architecture-overview.svg`, `assets/demo/sciplatform-demo.gif`, 4 Getting Started guides (`linux-macos`, `windows-wsl2`, `docker-quickstart`, `byok-and-ollama-ai`), `plugin-authoring.md`, `rocrate-verification.md`, `docs/portfolio/architecture-and-benchmarks.md`, `docs/commercial/enterprise-roadmap-and-conversion.md`, and flagship `README.md`.
- **Public Launch Hardening, `SciForge` Brand, Pre-Built Releases & Contributor Kit (`check_hygiene.py`, `export_oss_repo.py`, `.github/workflows/release.yml`, `scripts/new_plugin.py`, `docs/guides/good-first-plugins.md`, `docs/commercial/linkedin-launch-kit.md`):**
  - Executed Class C Founder GitHub launch approval: adopted **`SciForge`** (`https://github.com/shobhitvats/sciforge`, Apache-2.0, `Copyright 2026 Shobhit Vats` in `NOTICE`/`CITATION.cff`), rebranded public UI headers, SVGs, walkthrough media (`assets/demo/sciforge-demo.gif`, `assets/demo/sciforge-linkedin-demo.mp4`), CI/Release workflows (`sciforge-*-oss-with-ui.tar.gz`/`.zip`), and private backup repo (`github.com/shobhitvats/sciforge-enterprise`).
  - Eliminated all placeholder repository URLs across `README.md`, `CITATION.cff`, `linux-macos.md`, and `windows-wsl2.md`; added `check_markdown_links()` enforcement in `scripts/check_hygiene.py --oss-strict` and `_sanitize_exported_markdown()` in `scripts/export_oss_repo.py` so exported OSS trees contain zero broken relative links.
  - Added `.github/workflows/release.yml` packaging cross-platform `.tar.gz` and `.zip` GitHub Release archives with pre-compiled `applications/web/dist/` and `SHA256SUMS.txt` (enabling zero-Node.js installation via `./launch.sh` / `.\launch.ps1`).
  - Added 1-command plugin scaffolder `scripts/new_plugin.py` (generates `plugin.yaml`, `runner.py`, and starter `pytest` tested end-to-end in `tests/test_v5_2_oss_no_login_cross_platform.py`), `docs/guides/good-first-plugins.md` (8 contributor-ready scientific plugin specs across 5 domains), `assets/demo/sciplatform-linkedin-demo.mp4` (excluded from lightweight OSS export), and private `docs/commercial/linkedin-launch-kit.md`.

## [5.1.0] - 2026-12-17

### Added & Optimized — Zero-Token Capability Graph, Dual AI Tracks & Full-Stack Speed (`ADR-008`)
- **Graphify-Inspired Zero-Token Scientific Capability Graph (`packages/core_ai/graph_index.py`, `GET /api/v1/assistant/graph-route`):**
  - Pre-warmed in-memory capability graph (**123 nodes, 392 typed edges, 106 routable capabilities, 1,350 terms**) built in **90.13 ms**; routes natural-language scientific goals across all 5 domains with 1-hop `format -> plugin -> workflow` boosting in **0.054 ms average** at **0 LLM tokens** (saving **39,670** naive catalog tokens per turn).
- **Dual AI Tracks & Hard Token Minimization (`packages/core_ai/token_budget.py`, `assistant.py`, `planner.py`, `config.py`, `quotas.py`):**
  - Supports 4 explicit tracks via `GET /api/v1/assistant/tracks` and UI selectors in `CoScientistStudio.tsx` & `SecondaryModules.tsx`: `local_deterministic` (`0` tokens / `$0.00`, default), `local_ollama` (`$0` cloud, `num_predict <= 280`), `byok_external` (in-memory caller key, `$0` platform cost, egress-locked), and `platform_collab_api` (server env `SCIPLATFORM_COLLAB_AI_*` with per-org monthly token quota enforcement `HTTP 429` & egress-locked).
  - Enforced `compact_json` minified context packets, deterministic prompt truncation (`<= 550` input tokens / `<= 280` output tokens), thread-safe 256-entry LRU + TTL prompt cache (`0` billed tokens on repeats), and live `token_telemetry` badges in Co-Scientist & Reports.
- **Full-Stack Computational Complexity & Bundle Optimization (`datasets.py`, `assistant.py`, `main.py`, `App.tsx`, `vite.config.ts`):**
  - Eliminated SQL `N+1` `DatasetVersion` / `Dataset` query loops using single batched `IN (...)` lookups (`O(1)` DB roundtrips).
  - Added `SelectiveGZipMiddleware` (skipping `/logs/stream` SSE while compressing `/api/v1/workflows/catalog` by **83.0%**: `82,835 B -> 14,066 B`).
  - Split Workbench modules (`StrategyWorkflowStudio`, `DatasetsModule`, `RunsProvenanceModule`, `SecondaryModules`, `CommandPaletteModal`) via `React.lazy` + manual vendor chunks (`vendor-react`, `vendor-icons`, `plotly`), shrinking initial entry JS (`index-*.js`) by **29.1%** (`406.16 kB -> 288.13 kB`; gzip `114.97 kB -> 87.88 kB`), and added inline SVG favicon in `index.html` for `0` 404 console errors.
- Verified with `check_hygiene.py` (`0` violations), `ruff` (`0`), `mypy` (`0`), `29/29 pytest`, `12/12 vitest` + Vite build, `0` hardcoded surface/text colors, and live Chrome DevTools MCP QA (`0` console errors, `0` HTTP `>= 400`).

## [5.0.0] - 2026-12-17

### Added — Painkiller Moat & Commercial GTM Architecture
- **Competitive Moat, Painkiller Dependency, Pricing & GTM Playbook (`docs/company/competitive-moat-and-gtm-playbook.md`):**
  - Benchmarked 2026 competitors (`Seqera`, `LatchBio`, `Code Ocean`, `Pluto Bio`, `Benchling AI`, `FutureHouse Robin`, `Stanford Biomni`, `Rowan`) and codified SciPlatform's **5-Layer Defensible Moat**: zero-markup BYO-compute, SHA-256 cryptographic RO-Crate accountability, air-gapped/local-first AI Co-Scientist privacy (`ADR-007`), honest 6-level validation transparency, and 5-domain cross-disciplinary lineage.
  - Defined India PPP + Global USD packaging (`Community ₹0/$0`, `Research Lab ₹1.2L/$3.6k`, `CRO Growth ₹3.6L/$9.6k`, `Enterprise ₹6L–₹15L/$18k–$48k+`, plus capped `<=25%` onboarding packages), B2B outreach templates (Class C gated), and 90-day / 18-month commercial scorecards.
- **Parameter Sweep Engine & Multi-Run Sensitivity Leaderboard (`applications/api/routers/runs.py`, `StrategyWorkflowStudio.tsx`, `RunsProvenanceModule.tsx`):**
  - Added `POST /api/v1/projects/{id}/runs/sweep` (2–6 synchronized parameter sweeps with quota checks) + safe CSV/JSON sample binding, multi-step workflow chaining, and an interactive **Multi-Run Leaderboard + Plotly sensitivity curve**.
- **Publication-Ready Methods & BibTeX Draft + Cryptographic RO-Crate Integrity Verifier (`runs.py`, `packages/core_provenance/rocrate.py`, `ProvenanceGraphCanvas.tsx`, `SecondaryModules.tsx`, `projects.py`):**
  - Added `GET /api/v1/runs/{id}/methods-draft` generating Nature/ACS-style **Markdown & LaTeX Methods** plus real software **BibTeX** bound to SHA-256 dataset checksums and container digests.
  - Upgraded WRROC archives so `params.json` itself is SHA-256 verified inside `SHA256SUMS` & `@graph`, exposed `POST /api/v1/provenance/verify-crate`, and built a 1-click **Cryptographic RO-Crate Integrity Verifier** card in `Reports`.
  - Upgraded `GET /api/v1/projects/{id}/graph` with automatic `Dataset -> Run -> Report` lineage edges and built `<ProvenanceGraphCanvas />` interactive SVG Lineage DAG in `Lab Notebook`.
- Verified with `check_hygiene.py` (`0` violations), `ruff` (`0`), `mypy` (`0`), `27/27 pytest`, `11/11 vitest` + Vite production build (`406.16 kB`), `0` hardcoded Tailwind color classes, and live Browser QA (`0` console errors, `0` HTTP `>= 400` failures, PCA & Birch-Murnaghan sweeps + Methods/BibTeX + connected SVG Lineage DAG verified).

## [4.1.0] - 2026-12-17

### Fixed & Upgraded
- **Authentication Session Resilience & One-Click Demo Workspace (`applications/api/config.py`, `applications/api/routers/auth.py`, `applications/web/src/api/client.ts`, `App.tsx`):**
  - Extended default JWT expiration from `120` minutes to `7` days (`10080` minutes) and added `POST /api/v1/auth/refresh` (silently renews active session JWT on boot) plus `POST /api/v1/auth/demo` (`dev` mode idempotent provisioning of Demo Lab & Demo Discovery Project).
  - Wired global `onUnauthorized` 401 interception across `ApiClient` (`request`, `removeProjectMember`, `downloadBlob`) so expired/invalid tokens automatically reset to the Sign-In view with `"Your session expired. Sign in again to continue."` instead of trapping users in an empty workspace.
- **7-Registry Paginated & Offline-Resilient 150,000+ Global Catalog (`packages/execution_sdk/federated_hub.py`, `applications/api/routers/workflows.py`, `StrategyWorkflowStudio.tsx`):**
  - Added **GitHub Science** (`topic:`-scoped repositories across Biology, Chemistry, Physics, Materials, Data Science) and **OpenML** (`17,000+` ML flows) alongside **Zenodo CERN**, **nf-core**, **ELIXIR bio.tools**, **Dockstore**, and **WorkflowHub**, plus `page` pagination (`Load More Workflows`), atomic disk stale-while-revalidate caching (`data/hub_cache.json`), and a 30-entry canonical open-science fallback ensuring every domain renders rich workflows even during upstream rate limits or outages.
  - Fixed domain-aware plugin/sample inference so Global Catalog **`Run Prototype Locally`** executes cleanly across Materials (`materials.crystal_qc` / `birch_murnaghan_eos`), Chemistry (`chem.scaffold_analysis` / `mol_descriptors`), Physics, Data Science, and Biology.
- **Complete Workbench UX & Command Palette Parity (`RunsProvenanceModule.tsx`, `DatasetsModule.tsx`, `SecondaryModules.tsx`, `CoScientistStudio.tsx`, `CommandPaletteModal.tsx`):**
  - Added 2.5s auto-polling of queued/running analyses + structured Run Comparison table (`RunsProvenanceModule`), dataset filter + drag-drop + workflow/Co-Scientist quick jumps (`DatasetsModule`), **Project Knowledge Graph** & **Lab Discussions** (`Lab Notebook`), **SLURM SSH** fields (`Compute`), **Collaborators & RBAC** panel (`Settings`), **Save Plan as Workflow** (`CoScientistStudio`), and fixed `Search ⌘K` workflow selection sync in `StrategyWorkflowStudio`.
- Verified with `check_hygiene.py` (`0` violations), `ruff` (`0`), `mypy` (`0`), `26/26 pytest`, `10/10 vitest` + Vite production build (`390.93 kB`), `0` hardcoded Tailwind color classes, and live Browser QA (`0` console errors, `0` failed requests, Materials/Chemistry prototype runs & `⌘K` selection verified).

## [4.0.0] - 2026-12-17

### Added & Elevated
- **True 5-Domain 130,000+ Global Catalog (`packages/execution_sdk/federated_hub.py`, `applications/api/routers/workflows.py`):**
  - Added live **Zenodo CERN Open-Science Software** search (`98,000+` DOI records with creators, licenses, and domain-scoped queries across Computational Chemistry, Physics, Materials Science, Data Science, and Biology) alongside `nf-core`, `WorkflowHub`, `Dockstore`, and `ELIXIR bio.tools`.
  - Replaced alphabetical `nf-core` module step lists with logical scientific execution stages (`Input Validation & Quality Control`, `Sequence Alignment, Mapping or Assembly`, `Quantification, Variant Calling & Metrics`, `Quality Aggregation & Provenance Summary`) and a dedicated `included_modules` array.
- **Honest Verification Ladder & Hairline Precision Studio (`applications/web/src/`):**
  - Created `VerificationBadge.tsx` distinguishing **Benchmarked (Level 4)**, **Reference Verified (Level 3)**, **Community Published**, and live **Custom Draft** (triggered automatically whenever steps or parameters are modified).
  - Upgraded `StrategyWorkflowStudio.tsx` and `App.tsx` with a unified 5-domain bar across **`Ready to Run (60)` | `Global Catalog (130,000+)` | `My Saved`**, a hairline 3-pane studio frame (`h-[calc(100dvh-57px)]`), DOI links, and publication provenance inspector.
  - Upgraded `CoScientistStudio.tsx` with a 5-domain interactive starter bar (15 starting investigations spanning all 5 disciplines) and connected `.sci-spine` protocol steps.
- Verified with `check_hygiene.py` (`0` violations), `ruff`, `mypy`, `24/24 pytest`, `9/9 vitest` + Vite build (`370.07 kB`), and `0` hardcoded Tailwind color classes.

## [3.1.0] - 2026-12-17

### Added & Redesigned
- **60 Verified Instant Workflows + Live Federated 35,800+ Workflow Hub (`packages/execution_sdk/`):**
  - Expanded `UNIVERSAL_WORKFLOW_CATALOG` from 16 to **60** schema-validated editable workflows across Computational Biology (24), Computational Chemistry (10), Computational Physics (10), Materials Science (8), and Scientific Data Science (8), with `category` filtering on `GET /api/v1/workflows/catalog`.
  - Built concurrent federated client (`federated_hub.py`) exposing `GET /api/v1/workflows/hub/search` and `POST /api/v1/projects/{id}/workflows/import-hub` across **nf-core** (166+ DSL2 pipelines), **WorkflowHub.eu** (GA4GH TRS v2), **Dockstore** (GA4GH TRS v2), and **ELIXIR bio.tools** (35,592+ curated tools).
- **Docked Zero-Scroll Collapsible Sidebar & Calm Scientist UX (`applications/web/src/`):**
  - Locked `Advanced Workbench` to a viewport-height shell (`h-[calc(100vh-3.5rem)]`) with a collapsible docked sidebar (`md:w-52` / `w-14`) and independent scrollable studio panes so the main browser page never scrolls excessively.
  - Upgraded `StrategyWorkflowStudio` with **`Instant (60)` | `Global Hub (35,800+)` | `My Saved`** source tabs, human-friendly parameter labels, 1-click **Try with Sample**, **Import & Customize**, and `<details>Technical Details</details>` drawers across Workbench modules.
  - Streamlined `CoScientistStudio` into a calm centered research composer with inline file attach, 6 starting cards, recent results strip, and 1-click **Try with Demo Data & Run** inside the 2-column Dossier.
- Verified with `check_hygiene.py` (`0` violations), `ruff`, `mypy`, `24/24 pytest` (including 60-workflow schema audit & hub roundtrip), `9/9 vitest` + Vite production build (`361.32 kB`), and `0` hardcoded Tailwind color classes.

## [3.0.0] - 2026-12-17

### Added & Upgraded
- **16 Clean-Room Scientific Engines (`integrations/`, `packages/core_formats/`):**
  - Added `.vcf`/`.vcf.gz` format detection & validation (`packages/core_formats/validators.py`).
  - Added 8 new clean-room Level 3 reference-verified engines: `compbio.msa_phylogeny` (pairwise alignment + UPGMA Newick), `compbio.variant_vcf_qc` (VCF 4.x SNP/Indel + Ti/Tv ratio), `compbio.enrichment_ora` (Hypergeometric ORA + BH FDR), `chem.scaffold_analysis` (Bemis-Murcko scaffolds + SMARTS alerts), `physics.spectral_fft` (FFT PSD + Savitzky-Golay), `physics.monte_carlo_ising` (2D Metropolis Ising phase sweep), `materials.birch_murnaghan_eos` (BM3 E-V bulk modulus fit), and `datascience.dim_reduction` (StandardScaler + PCA + K-Means silhouette).
- **ToolUniverse & VectorBase-Inspired Universal Workflow Studio (`packages/execution_sdk/catalog.py`, `applications/api/routers/workflows.py`):**
  - Added 16 universally accepted editable workflow blueprints via `GET /api/v1/workflows/catalog` (filterable by `domain` and `search`), multi-step `steps_json` strategy persistence, and YAML/JSON export.
- **Modular Workbench, 2-Column AI Co-Scientist Dossier & Radial Theme Ripple (`applications/web/src/`):**
  - Implemented `toggleThemeWithRadialRipple` (`document.startViewTransition`) so darkness or light radiates smoothly outward from the clicked Moon/Sun icon.
  - Modularized Advanced Workbench into `StrategyWorkflowStudio` (3-panel Catalog + Editable Multi-Step Strategy Canvas + Parameter Inspector), `DatasetsModule`, `RunsProvenanceModule`, `WorkspaceKnowledgeModule`, `ComputeInfraModule`, `ReportsAuditModule`, `OrgAdminModule`, and `⌘K CommandPaletteModal`.
  - Upgraded `CoScientistStudio` with 16 domain playbooks, 14 sample fixtures, Verified Standard quick-load strip, editable/reorderable/addable steps, and sticky confirmation rail.
- Verified with `check_hygiene.py` (`0` violations), `ruff`, `mypy`, `23/23 pytest`, `8/8 vitest` + Vite production build (`355.56 kB`), and zero hardcoded color classes.

## [2.1.0] - 2026-12-17

### Added & Redesigned
- **Upfront AI Co-Scientist Studio (`packages/core_ai/planner.py`, `applications/web/src/components/CoScientistStudio.tsx`):**
  - Added `POST /api/v1/projects/{id}/assistant/plan` generating human-reviewable scientific research blueprints detailing planned workflow steps, auto-matched datasets, reference databases/standards, validated open-source engines, and BYO-compute targets.
  - Added `POST /api/v1/projects/{id}/assistant/seed-sample` to attach clean-room verified starter datasets (including real CC0 `1CRN.pdb`) directly during planning.
  - Built live step orchestrator supporting **Step-by-Step (Human-in-the-loop)** confirmation and **Autonomous (Auto Mode)** end-to-end execution with inline 3D/Plotly visualizations and RO-Crate/Report exports.
- **Editorial Scientific Design Overhaul (`applications/web/`):**
  - Introduced the calm **Alabaster Lab Journal** (light) and **Observatory Slate** (dark) palette (`#F7F8FA` / `#0F5C6E` oceanic teal), `'Newsreader'` display serif, `'Plus Jakarta Sans'` UI sans, `'JetBrains Mono'` tabular font, and a clean top-bar mode switcher (`AI Co-Scientist` | `Advanced Workbench`) keeping every technical tab one click away.

## [2.0.0] - 2026-12-17

### Added & Completed (Zero-Stub Production Release)
- **Clean-Room S3 Object Storage (`packages/core_storage/s3_store.py`):** Replaced placeholder stubs with full AWS Signature Version 4 (`SigV4`) S3-compatible client over `httpx` (SeaweedFS / RustFS / Cloudflare R2 / AWS S3), SHA-256 read verification, deduplication, and `SCIPLATFORM_STORAGE_BACKEND=local_cas|s3` dependency injection.
- **Production Guardrails, Readiness & Worker Crash Recovery:** Added `SCIPLATFORM_ENV=production` fail-closed JWT secret length/default guard in `applications/api/main.py`, `GET /ready` probe, signal-safe worker loop (`SIGTERM`/`SIGINT`) with stale-lock recovery (`reclaim_stale_jobs` in `applications/worker/worker.py`), `Dockerfile.api` `HEALTHCHECK`, and `nginx.pilot.conf` gzip + security headers.
- **Offline Cryptographic RO-Crate Verifier & CRUD Symmetry:** Added `ROCrateVerificationResult` / `verify_workflow_run_rocrate_zip` (`packages/core_provenance/rocrate.py`), standalone `scripts/verify_rocrate.py` CLI, and `DELETE` endpoints for workspace items, workflow templates, and compute targets.
- **Workbench UI Parity & `ApiClient` Test Suite (`applications/web/`):** Exposed **Preview & History**, **Download**, **Cancel**, **PROV-O**, **Pipeline Steps & Logs**, report **Preview Evidence**, item/template/target **Delete**, and **DPDP Data Export**, backed by `client.test.ts` + `structureParser.test.ts`.
- Verified with zero `NotImplementedError` stubs, `check_hygiene.py` (`0` violations), `ruff`, `mypy`, `8/8` Level-4 benchmarks (`157` cases), `19/19 pytest`, `6/6 vitest` + split Vite build, Alembic roundtrip, `docker compose config`, and live Uvicorn HTTP smoke test.

## [1.1.0] - 2026-12-17

### Added & Hardened
- **Observability & Operations (`v1.1.0`):**
  - Added `X-Request-ID` correlation middleware, cumulative latency & counter tracking, Prometheus exposition endpoint (`GET /metrics`), authenticated `GET /api/v1/system/telemetry`, and a System Telemetry panel in the **Team & Org Admin** UI tab.
  - Created `scripts/backup_restore.py` using SQLite's online `backup()` API + gzipped CAS bundle with per-file SHA-256 verification (`BACKUP_MANIFEST.json`) and fail-closed restore checks.
- **Registered Multi-Step Nextflow DSL2 Pipeline (`integrations/compbio_nf_seq_pipeline/`):**
  - Added `compbio.nf_seq_pipeline@1.1.0` (`adapter: nextflow_local`, Validation Level 3) running two chained DSL2 processes (`EXTRACT_SEQ_METRICS` -> `AGGREGATE_AND_PLOT`) with duration-aware `trace.txt` parsing into `RunStep` records.
- **Versioned Data Cleaning & Reproducible Jupyter `.ipynb` Export:**
  - Added `POST /api/v1/datasets/{dataset_id}/clean` (`polars` CSV/TSV cleaner creating incremented `DatasetVersion` records with explicit provenance metadata; rejects non-tabular formats with `HTTP 422`).
  - Added `packages/core_reporting/notebook.py` (`build_run_notebook_ipynb`) and `GET /api/v1/runs/{run_id}/notebook` exporting valid `nbformat` v4.5 `.ipynb` notebooks with verified SHA-256 checks and starter exploration cells.
- **Frontend Testing, Code Splitting & CI:**
  - Extracted `applications/web/src/utils/structureParser.ts` with `vitest` tests (`3/3`), lazy-loaded `PlotlyChart` with `vite.config.ts` `manualChunks`, added **Clean (v+1)** and **Export .ipynb** UI buttons, and expanded `.github/workflows/ci.yml` to run Alembic roundtrip, `npm test`, and `docker compose config -q`.
  - Verified full suite (`check_hygiene.py`, `ruff`, `mypy`, `8/8` benchmark suites / `157` cases, `16/16 pytest`, `3/3 vitest`, split Vite build, Alembic roundtrip, `docker compose config`, live Uvicorn check).

## [1.0.0] - 2026-12-17

### Added
- **Stage 5 — Full Multidisciplinary Product Release (`v1.0.0`):**
  - Added 4 clean-room scientific domain plugins (`chem.mol_descriptors`, `physics.ode_solver`, `materials.crystal_qc`, `datascience.tabular_ml`) alongside the 3 CompBio plugins (`compbio.seq_qc`, `compbio.structure_qc`, `compbio.tabular_stats`) for 7 total Level-4 benchmarked plugins across 5 disciplines.
  - Added RDKit SMILES/SDF/MOL valence validation and IUCr crystal `.cif` format detection in `packages/core_formats/validators.py`.
  - Added Excel `XLSX` multi-sheet report export (`openpyxl`), offline BibTeX import (`POST /api/v1/projects/{id}/items/import-bibtex`), `PATCH /{id}/items/{item_id}`, reusable saved workflow templates (`applications/api/routers/workflows.py` + YAML/JSON export), domain-aware AI audit facts, and Workbench Domain Filter + Templates + BibTeX UI controls.
  - Published [docs/operations/validation-reports/v1.0.0.md](docs/operations/validation-reports/v1.0.0.md) (8 benchmark suites, 157/157 cases passing); verified `check_hygiene.py`, `ruff`, `mypy`, `15/15 pytest`, Alembic `base<->head` roundtrip, live Uvicorn HTTP smoke test, and Vite TS build.

## [0.4.0] - 2026-12-17

### Added & Hardened
- **Stage 4 — Commercial v1 Readiness (`0.4.0`):**
  - Hardened fail-closed project & organization RBAC (`assert_project_role`, `assert_org_role`), fixed `PATCH /api/v1/projects/{id}/settings` role guard (`maintainer+`), and added `/api/v1/projects/{id}/members` CRUD + anchored discussions (`/api/v1/projects/{id}/comments`) and `POST /api/v1/runs/{id}/approval`.
  - Created Alembic migration `0003_stage4_commercial` (`organizations.monthly_run_quota` + `comments` table), enforced deduplicated CAS storage & monthly run quotas (`HTTP 429`), and implemented `GET /api/v1/org/usage`, `PATCH /api/v1/org/quota`, and `GET /api/v1/org/audit-logs`.
  - Added per-IP sliding-window rate limiting on `/api/v1/auth/login` & `/api/v1/auth/register`, HTTP security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`), and `docs/operations/security-checklist.md`.
  - Upgraded Workbench UI (`applications/web/`) with **Team & Org Admin** tab (collaborator RBAC table, metered storage/run bars, plan tier control, audit log viewer), inline run approval selector, and anchored run comments.
  - Verified full suite (`check_hygiene.py`, `ruff`, `mypy`, `14/14 pytest`, Alembic `0001`–`0003` roundtrip, `npm run typecheck && npm run build`).

## [0.3.0-rc1] - 2026-12-17

### Added
- **Stage 3 — Pilot-Ready Release (`0.3.0-rc1`):**
  - Added 7 official CC0 1.0 Public Domain RCSB crystal fixtures (`1CRN.pdb`, `1CRN.cif.gz`, `4HHB.cif.gz`, `1UBQ.cif.gz`, `1BNA.cif.gz`, `3PTB.cif.gz`, `1TZY.cif.gz` + SHA-256 `MANIFEST.json`) and benchmarked `compbio.structure_qc` (`7/7`, max dihedral delta `0.0` deg) in [docs/operations/validation-reports/v0.3.0-rc1.md](docs/operations/validation-reports/v0.3.0-rc1.md).
  - Implemented optional provider-agnostic grounded AI assistant (`packages/core_ai/`, `ADR-007`): `$0` offline `local_deterministic` reproducibility/results audit plus optional `local_ollama` and consent-locked `byok_external` (`PATCH /api/v1/projects/{id}/settings` + per-query confirmation).
  - Added Alembic `0002_stage3_pilot` migration (`workflow_runs.compute_target_id` and `plugin_reviews` table), worker `ComputeTarget` config wiring, `POST/GET /api/v1/plugins/{key}/reviews`, and Workspace Knowledge Graph + Compute + AI Audit Workbench UI tabs.
  - Added self-hosted 4-service Docker pilot bundle (`infrastructure/docker-compose.pilot.yml`, `Dockerfile.api`, `Dockerfile.web`, `nginx.pilot.conf`) and pilot operational guides (`pilot-deployment-guide.md`, `pilot-metrics-template.md`).

## [0.2.0-beta] - 2026-12-16

### Added
- **Stage 2 — Computational Biology Edition (`0.2.0-beta`):**
  - Clean-room `compbio.tabular_stats` plugin (`integrations/compbio_tabular_stats/`) implementing Welch's t-test, Student's t-test, Mann-Whitney U, Benjamini-Hochberg FDR, NaN/zero-variance guards, CSV summary, and 3-trace Plotly volcano output.
  - Completed `DOCX` (`python-docx`) and `PDF` (`fpdf2`) evidence-bound report exporters (`packages/core_reporting/compiler.py`, `GET /api/v1/reports/{id}/export?format=docx|pdf`).
  - Added `SlurmSshAdapter` (`packages/execution_sdk/adapters.py`), BYO-compute endpoints (`POST/GET /api/v1/projects/{id}/compute-targets` rejecting inline secrets with HTTP 422), and `GET /api/v1/runs/{id}/artifacts`.
  - Upgraded React Workbench UI (`applications/web/`) with `PlotlyChart` (`plotly.js-basic-dist-min`), clean-room 3D Canvas `StructureViewer` (PDB & mmCIF), `enum`/`string` parameter controls, run artifact inspector, and `DOCX`/`PDF` downloads.
  - Built Level 3–4 scientific benchmark harness (`scripts/run_benchmarks.py`) covering 65 reference/synthetic cases (`25` sequence, `20` structure vs 4-atom NumPy dihedrals, `20` statistical incl. NIST StRD `NumAcc1`), publishing [docs/operations/validation-reports/v0.2.0-beta.md](docs/operations/validation-reports/v0.2.0-beta.md) and promoting all 3 plugins to Validation Level 4.
  - Verified full suite (`check_hygiene.py`, `ruff`, `mypy`, `9/9 pytest` incl. Nextflow DSL2 pipeline test, `alembic upgrade head`, `npm run typecheck && npm run build`).

## [0.1.0-alpha] - 2026-12-16

### Added
- **Clean-Room Stage 1 Core Platform Prototype (`v0.1.0-alpha`):**
  - Pinned Python `3.12` via `uv` (`pyproject.toml`, `.python-version`), TypeScript + React 19 + Vite frontend (`applications/web/`), Docker dev compose (`infrastructure/docker-compose.dev.yml`), CI workflow (`.github/workflows/ci.yml`), and clean-room + AGPL dependency scanner (`scripts/check_hygiene.py`).
  - Core shared libraries (`packages/`): `core_storage` (`LocalCASStore` + `S3CompatibleStore`), `core_formats` (PDB, mmCIF, FASTA, FASTQ, CSV, TSV, JSON, SDF/MOL/SMILES + `.gz` sniffers/validators), `core_provenance` (W3C PROV-O JSON-LD + WRROC v0.5 `.zip` bundle builder), `core_reporting` (evidence-bound HTML, LaTeX, CSV compiler), and `execution_sdk` (`plugin.yaml` manifest loader, `LocalSubprocessAdapter`, `DockerAdapter`, `NextflowAdapter`).
  - Two original clean-room computational biology plugins (`integrations/compbio_seq_qc`, `integrations/compbio_struct_qc`) using Biopython and `gemmi` (validation level: unit + synthetic-fixture integration tested).
  - FastAPI backend (`applications/api/`), Alembic `0001_initial_schema` migration, and DB-backed polling worker (`applications/worker/worker.py`).
  - Verified test & static check suite: `check_hygiene.py`, `ruff check`, `mypy`, `pytest` (3/3 including end-to-end workbench & double-run determinism), `alembic upgrade head`, and `npm run typecheck && npm run build`.

## [0.0.1-stage0] - 2026-12-16

### Added
- **Founding Governance & Project Memory System:**
  - Saved `docs/MASTER_PROJECT_BRIEF.md` with binding Founder Addendum (`2026-12-16`) establishing strict clean-room exclusion of `MolBridge-NonCovalent-Atlas`.
  - Created `AGENTS.md`, `README.md`, `docs/PROJECT_STATE.md`, and directory scaffolding across `docs/`, `research/`, `planning/`, `prototypes/`, `applications/`, `packages/`, `integrations/`, `tests/`, and `infrastructure/`.
- **Architecture Decision Records (`ADR-000` through `ADR-007`):**
  - `ADR-001`: Clean-room commercial scope excluding MolBridge.
  - `ADR-002`: Initial product wedge (Project-Centric Reproducible Computational Biology Workbench & BYO-Compute Provenance Control Plane).
  - `ADR-003`: Lean hardware-aware tech stack (React+Vite, FastAPI Python 3.12, PostgreSQL 16 + PG queue).
  - `ADR-004`: Nextflow + Containerized Execution Adapter vs custom workflow engine.
  - `ADR-005`: Content-addressed local FS + SeaweedFS/RustFS/S3 vs archived/AGPLv3 MinIO.
  - `ADR-006`: Workflow Run RO-Crate (WRROC) + W3C PROV-O native provenance schema.
  - `ADR-007`: Provider-agnostic, optional, evidence-grounded AI assistant.
- **Stage 0 Strategic Discovery & 17 Required Deliverables:**
  - Complete WP-001 to WP-007 audits: local hardware/tooling audit, 20-competitor primary-source landscape, bottom-up TAM/SAM/SOM market sizing, 10 customer segments + 4 interview guides, 4-discipline workflow audit, PRD, RICE/MoSCoW prioritization, system/DB/API/workflow/plugin/security/deployment architectures, 6-level scientific validation framework, 36-month financial model, commercialization plan, verified AIC-SEED IISER Pune proposal & grant strategy (noting SISFS closure May 31, 2026 and NIDHI-PRAYAS pure-software exclusion), incorporation/DPIIT/DPDP/IP risk assessment, 18-month roadmap, MVP specification, and Stage 1–2 engineering backlog.
