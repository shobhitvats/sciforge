# Getting Started on Linux & macOS

Run the Open-Source edition of SciForge in under 3 minutes with **no login required**, SQLite WAL storage, and Local CAS provenance.

## Prerequisites

- **Python 3.12** managed automatically via [`uv`](https://docs.astral.sh/uv/)
- *(Optional)* **Node.js 20+** if modifying the React frontend (or building `applications/web/dist` the first time from a fresh git clone)
- *(Optional)* **Java 17 + Nextflow** or **Docker** if running `compbio.nf_seq_pipeline` / container sandboxes

Install `uv`:
```bash
# Linux or macOS
curl -LsSf https://astral.sh/uv/install.sh | sh
# or macOS Homebrew:
brew install uv
```

## 1-Command Launch

### Option A — Pre-Built Release Archive (Zero Node.js Needed)
Download `sciforge-<version>-oss-with-ui.tar.gz` from [GitHub Releases](https://github.com/shobhitvats/sciforge/releases), extract it, and run `./launch.sh`.

### Option B — From Git Clone (`uv` + Node.js 20+ for first UI build)
```bash
git clone https://github.com/shobhitvats/sciforge.git
cd sciforge
./launch.sh
```

`launch.sh`:
1. Syncs the pinned Python 3.12 scientific environment (`biopython`, `gemmi`, `polars`, `scipy`, `rdkit`, `scikit-learn`).
2. Builds the static UI into `applications/web/dist/` once if needed.
3. Initializes local SQLite (`WAL` mode) via `alembic upgrade head`.
4. Starts the background worker and API + UI server on **`http://127.0.0.1:8000`** with `SCIPLATFORM_EDITION=oss` and `SCIPLATFORM_AUTH_MODE=local_single_user`.

## macOS Apple Silicon (`arm64`) Notes

All 16 built-in Python scientific packages resolve native `macosx_arm64` wheels cleanly via `uv` without Rosetta 2. If running x86_64 Docker bioinformatics images inside Docker Desktop, enable Rosetta 2 emulation in Docker Desktop settings.
