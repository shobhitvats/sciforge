# Getting Started on Windows (Native PowerShell, WSL2 & Docker Desktop)

SciForge runs **natively on Windows 10/11** for single-user research with zero login walls, SQLite WAL + Windows drive-letter path support, and `LocalCASStore`.

## Option 1 — Native Windows Double-Click / PowerShell (Zero Docker Required)

### Prerequisites
1. Install [`uv`](https://docs.astral.sh/uv/):
   ```powershell
   winget install --id=astral-sh.uv -e
   ```
2. **UI Bundle:** Either download the pre-built `sciforge-<version>-oss-with-ui.zip` from [GitHub Releases](https://github.com/shobhitvats/sciforge/releases) (zero Node.js required!), **or** install Node.js 20 LTS (`winget install OpenJS.NodeJS.LTS`) if cloning from source (`git clone https://github.com/shobhitvats/sciforge.git`).

### Launch
Double-click **`launch.bat`** in File Explorer, or run in PowerShell:
```powershell
.\launch.ps1
```
Then open **`http://127.0.0.1:8000`**.

### What Works Natively on Windows
- **15 pure-Python clean-room scientific engines** across Computational Biology (`seq_qc`, `structure_qc`, `tabular_stats`, `msa_phylogeny`, `variant_vcf_qc`, `enrichment_ora`), Chemistry (`mol_descriptors`, `scaffold_analysis`), Physics (`ode_solver`, `spectral_fft`, `monte_carlo_ising`), Materials (`crystal_qc`, `birch_murnaghan_eos`), and Data Science (`tabular_ml`, `dim_reduction`).
- **AI Co-Scientist** (`0-token` Capability Graph router, local Ollama for Windows, or BYOK external LLM).
- **Multi-Run Parameter Sweeps**, 7 report formats (`HTML`, `PDF`, `DOCX`, `XLSX`, `LaTeX`, `CSV`, `JSON`), `.ipynb` export, Journal Methods/BibTeX drafts, and full WRROC RO-Crate packaging & verification.

---

## Option 2 — Running Nextflow DSL2 & Linux Containers on Windows

Nextflow (`compbio.nf_seq_pipeline` and community `nf-core` pipelines) uses POSIX bash processes and does not run directly inside Windows `cmd.exe`/PowerShell. Choose either:

1. **Docker Desktop (Recommended for 1-Command Parity):**
   ```powershell
   docker compose -f infrastructure/docker-compose.oss.yml up --build
   ```
   The OSS container includes Python 3.12, OpenJDK 17, Nextflow, and built static assets on `http://127.0.0.1:8000`.
2. **WSL2 (Ubuntu 24.04):**
   ```powershell
   wsl --install -d Ubuntu-24.04
   ```
   Inside WSL2, clone SciForge under `$HOME/sciforge` (avoid `/mnt/c/` for 5–10x faster CAS & database I/O) and run `./launch.sh`.
