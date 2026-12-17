# Contributing to SciForge

Thank you for helping make reproducible computational science accessible and trustworthy.

## Clean-Room & Permissive License Policy

1. All contributions to SciForge Core are licensed under **Apache-2.0**.
2. Do not introduce AGPLv3/GPLv3 dependencies into Python (`pyproject.toml`) or frontend (`applications/web/package.json`) runtime bundles.
3. Never commit API keys, `.env` files, or proprietary/unpublished institutional datasets.
4. Every new scientific plugin (`integrations/<name>/plugin.yaml`) **must** document an honest validation level (`1`–`4`) and ship reproducible unit + reference benchmark tests. You can scaffold one in 5 seconds via `uv run python scripts/new_plugin.py` — see [Good First Plugin Ideas](docs/guides/good-first-plugins.md).

## Development Setup

```bash
uv sync --python 3.12
uv run alembic upgrade head
uv run python scripts/check_hygiene.py
uv run ruff check packages applications integrations tests scripts
uv run mypy packages applications integrations
uv run pytest -v

cd applications/web
npm install
npm run typecheck
npm test
npm run build
```

## Running the Live Dev Stack

- Terminal 1 (Backend, OSS no-login mode):
  `SCIPLATFORM_EDITION=oss SCIPLATFORM_AUTH_MODE=local_single_user uv run uvicorn applications.api.main:app --reload --port 8000`
- Terminal 2 (Worker):
  `uv run python -m applications.worker.worker`
- Terminal 3 (Frontend HMR):
  `cd applications/web && VITE_API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev`

## Pull Request Checklist

- [ ] Added or updated unit/integration tests covering the change.
- [ ] Passed `scripts/check_hygiene.py`, `ruff`, `mypy`, `pytest`, `tsc`, and `vitest`.
- [ ] Used semantic CSS variables (`sci-*` / `var(--...)`) in `applications/web/src/` so light and dark themes stay consistent.
- [ ] Updated relevant guides or `CHANGELOG.md`.
