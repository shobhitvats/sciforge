# Docker Quick Start (Linux, macOS & Windows)

Run SciForge in an isolated single-container stack with **Python 3.12 + OpenJDK 17 + Nextflow + built React UI + SQLite WAL + LocalCAS** persisted on a Docker volume.

## Start the Open-Source Stack

```bash
docker compose -f infrastructure/docker-compose.oss.yml up --build
```

Open **`http://127.0.0.1:8000`** in your browser — no login required.

## Back Up & Verify Your Workspace Data

Export a checksummed atomic snapshot (`database + CAS objects`) anytime using:

```bash
uv run python scripts/backup_restore.py backup \
  --db-path ./data/sciplatform.db \
  --storage-dir ./data/objects \
  --out ./sciplatform-backup.tar.gz
```

Every WRROC `.zip` bundle exported from the UI can also be verified independently:

```bash
uv run python scripts/verify_rocrate.py repro-package-1234abcd.zip
```
