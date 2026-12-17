# SciForge

**Local-First Reproducible Computational Science & Cryptographic RO-Crate Provenance Workbench**

[![Live Website](https://img.shields.io/badge/Website-sciforge.workers.dev-0b5e6f.svg)](https://sciforge.shobhitvats1122.workers.dev)
[![CI](https://github.com/shobhitvats/sciforge/actions/workflows/ci.yml/badge.svg)](https://github.com/shobhitvats/sciforge/actions/workflows/ci.yml)
[![Release: v5.2.0](https://img.shields.io/badge/Release-v5.2.0-047857.svg)](https://github.com/shobhitvats/sciforge/releases/tag/v5.2.0)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB.svg)](pyproject.toml)
[![Benchmarks: 157/157 L4](https://img.shields.io/badge/Benchmarks-157%2F157%20Level%204-10b981.svg)](docs/portfolio/architecture-and-benchmarks.md)
[![OS: Linux | macOS | Windows](https://img.shields.io/badge/OS-Linux%20%7C%20macOS%20%7C%20Windows-0ea5e9.svg)](docs/getting-started/linux-macos.md)

**[Live Website](https://sciforge.shobhitvats1122.workers.dev)** · **[Enterprise Early Access](https://sciforge.shobhitvats1122.workers.dev/#early-access)** · **[Pre-Built Releases](https://github.com/shobhitvats/sciforge/releases/tag/v5.2.0)** · **[Benchmarks](docs/portfolio/architecture-and-benchmarks.md)** · **[Good First Plugins](docs/guides/good-first-plugins.md)**

SciForge is a clean-room, **zero-login**, cross-platform scientific workbench spanning **Computational Biology, Chemistry, Physics, Materials Science, and Data Science**. Ask a research question in plain language or run curated workflows locally—every analysis automatically records SHA-256 dataset checksums, parameter overrides, interactive visualizations, journal-ready Methods/BibTeX drafts, and verifiable **Workflow Run RO-Crate (`WRROC 1.1` + `W3C PROV-O`)** archives.

<p align="center">
  <img src="assets/demo/sciforge-hero.png" alt="SciForge AI Co-Scientist — Live 1CRN.pdb 3D Structure & Ramachandran Execution" width="100%" />
</p>

<details>
<summary>Watch 4-Screen Real UI Walkthrough (Co-Scientist Home · Live 1CRN Run · Modular Studio · WRROC Provenance)</summary>
<p align="center">
  <img src="assets/demo/sciforge-demo.gif" alt="SciForge 4-Screen Real UI Walkthrough" width="100%" />
</p>
</details>

<p align="center">
  <img src="assets/demo/architecture-overview.svg" alt="SciForge Architecture Overview" width="100%" />
</p>

---

## Why SciForge?

| Capability | Ad-Hoc Scripts / Notebooks | Cloud SaaS Platforms (`Seqera`, `Code Ocean`) | **SciForge Open Core (Apache-2.0)** |
| :--- | :---: | :---: | :---: |
| **Zero Login Local Execution** | Yes | No (Cloud Account) | **Yes (`Linux`, `macOS`, `Windows`)** |
| **5 Domains · 16 Engines · 60 Ready Workflows** | Manual Glue | Narrow / Cloud-Locked | **Built-In + 150,000+ Federated Hub** |
| **AI Routing Infrastructure Token Cost** | High (LLM Stuffing) | Proprietary SaaS | **`0` Tokens (`0.054 ms` Graph Router) + BYOK/Ollama** |
| **Cryptographic RO-Crate + Params Sealing** | Manual | Partial / Proprietary | **Automatic (`SHA256SUMS` + Offline Verifier)** |
| **Parameter Sweeps + Journal Methods/BibTeX** | Manual | Enterprise Tiers | **Built-In (Leaderboard + LaTeX + `.ipynb`)** |

---

## 3-OS Quick Start (No Login Required)

### Linux & macOS
```bash
git clone https://github.com/shobhitvats/sciforge.git
cd sciforge
./launch.sh
```
> **No Node.js installed?** Download the pre-built `sciforge-*-oss-with-ui.tar.gz` (Linux/macOS) or `.zip` (Windows) archive from **GitHub Releases** — the React UI bundle (`applications/web/dist/`) is pre-compiled inside.

Open **`http://127.0.0.1:8000`**. See [Linux & macOS Guide](docs/getting-started/linux-macos.md).

### Windows 10/11 (PowerShell / Double-Click)
1. Install `uv`: `winget install --id=astral-sh.uv -e`
2. Double-click **`launch.bat`** (or run `.\launch.ps1`) and open **`http://127.0.0.1:8000`**.
3. For Nextflow DSL2 pipelines on Windows, use **Docker Desktop** (`docker-compose.oss.yml`) or **WSL2** — see [Windows & WSL2 Guide](docs/getting-started/windows-wsl2.md).

### Universal Docker Compose (Linux, macOS & Windows)
```bash
docker compose -f infrastructure/docker-compose.oss.yml up --build
```
Includes Python 3.12, OpenJDK 17, Nextflow DSL2, built React UI, SQLite WAL, and LocalCAS persistence on **`http://127.0.0.1:8000`**. See [Docker Quick Start](docs/getting-started/docker-quickstart.md).

---

## Core Scientific Capabilities (`v5.2.0`)

- **16 Clean-Room Verified Engines across 5 Disciplines:**
  - *Computational Biology:* Sequence & Read QC (FASTA/FASTQ), Nextflow DSL2 Sequence QC, MSA & UPGMA Phylogeny, Variant Call (VCF) Audit & Ti/Tv, Hypergeometric Pathway Enrichment (ORA + BH FDR), 3D Macromolecular Structure QC (PDB/mmCIF via Gemmi), Differential Cohort Statistics (Welch/Mann-Whitney + Volcano).
  - *Computational Chemistry:* RDKit ADME / Lipinski Drug-Likeness & Tanimoto Similarity, Bemis-Murcko Scaffold Diversity & SMARTS Alerts.
  - *Computational Physics:* Adaptive SciPy ODE Integrator (DOP853/RK45), Spectral FFT + Savitzky-Golay Filtering, 2D Ising Metropolis Monte Carlo.
  - *Materials Science:* Crystal Symmetry, Density & Simulated PXRD (CIF), 3rd-Order Birch-Murnaghan EOS Fitter.
  - *Scientific Data Science:* Cross-Validated Tabular ML + Permutation Importance, Standardized 3D PCA & K-Means Clustering.
- **60 Ready-to-Run Workflows + 150,000+ Federated Open-Science Hub:** Searches `nf-core`, `WorkflowHub.eu`, `Dockstore`, `ELIXIR bio.tools`, `Zenodo CERN`, `OpenML`, and `GitHub Science` with disk caching and 1-click **Run Prototype Locally**.
- **AI Co-Scientist & Dual Privacy-First Tracks:** Uses `CapabilityGraphIndex` (**123 nodes, 392 edges, `0.054 ms` average, `0` LLM tokens**, avoiding **39,670** catalog tokens per turn), **Local Zero-Token Engine** (default `$0.00`), **Local Ollama**, or in-memory **BYOK (`byok_external`)** with strict fail-closed egress locks. See [AI & BYOK Guide](docs/getting-started/byok-and-ollama-ai.md).
- **Publication & Reproducibility:** Multi-run parameter sweeps with Plotly sensitivity curves, 7-format reports (`HTML`, `PDF`, `DOCX`, `XLSX`, `LaTeX`, `CSV`, `JSON`), `.ipynb` Jupyter export, Nature/ACS Methods + BibTeX generator, interactive SVG Lineage DAG, and 1-click cryptographic RO-Crate integrity verification.

---

## Open-Source Core vs. Enterprise Edition

SciForge follows a transparent **Open-Core** model with a 1-command lossless migration CLI (`scripts/migrate_oss_to_enterprise.py`):

| Feature Area | SciForge Open Core (`Apache-2.0`) | SciForge Enterprise (`Commercial`) |
| :--- | :--- | :--- |
| Solo Research Workspace, 16 Engines, 60+ Workflows | **Full (Zero Login)** | Full + Team Collaboration |
| AI Co-Scientist (`0`-Token Graph, Ollama, BYOK) | **Included** | Included + Metered Team AI (`platform_collab_api`) & Shared Cache |
| Local Subprocess, OCI Docker & Nextflow Execution | **Included** | Included + **SLURM HPC Arrays & Distributed `SKIP LOCKED` Fleets** |
| Storage & Persistence | SQLite WAL + `LocalCASStore` | PostgreSQL 16 + **SigV4 S3 / SeaweedFS / RustFS Multipart** |
| Team Identity, Approvals & Regulatory Compliance | Solo Local Only | **RBAC, SAML/OIDC SSO, CRO Client Portals, 21 CFR Part 11, WORM SIEM Audit** |

> **Running a multi-user lab, CRO, or institutional HPC cluster?** [Request Enterprise Batch 1 Early Access](https://sciforge.shobhitvats1122.workers.dev/#early-access) or review the full comparison at [sciforge.shobhitvats1122.workers.dev](https://sciforge.shobhitvats1122.workers.dev/#compare).

---

## Architecture, Extending & Citations

- **Add a Custom Plugin in 15 Minutes:** Run `uv run python scripts/new_plugin.py --key compbio.my_tool --name "My Tool" --domain computational_biology --formats csv,json` (see [Plugin Authoring Guide](docs/guides/plugin-authoring.md), or mount external tools via `SCIPLATFORM_EXTRA_PLUGINS_DIR`).
- **Good First Plugin Contributions:** Browse 8 ready-to-claim scientific plugin specs across Biology, Chemistry, Physics, Materials, and Data Science in [Good First Plugin Ideas](docs/guides/good-first-plugins.md).
- **Engineering Benchmarks & Case Study:** [Architecture & Benchmarks](docs/portfolio/architecture-and-benchmarks.md)
- **RO-Crate Tamper Verification:** [RO-Crate Verification Guide](docs/guides/rocrate-verification.md)
- **Contributing & Security:** [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)
- **Clean-Room & Attribution:** 100% original Apache-2.0 implementation (`tests/fixtures/rcsb_cc0` under RCSB CC0 1.0). Cite via [`CITATION.cff`](CITATION.cff) or GitHub's *Cite this repository* button.
