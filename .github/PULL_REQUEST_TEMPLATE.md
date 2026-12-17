## Summary

<!-- Describe what this PR changes and why. -->

## Verification Checklist

- [ ] `uv run python scripts/check_hygiene.py` passed (`0` violations)
- [ ] `uv run ruff check packages applications integrations tests scripts` passed
- [ ] `uv run mypy packages applications integrations` passed
- [ ] `uv run pytest -v` passed
- [ ] `cd applications/web && npm run typecheck && npm test && npm run build` passed
- [ ] Zero hardcoded secrets, `.env` files, or raw Tailwind palette classes (`bg-white`, `text-slate-*`)
