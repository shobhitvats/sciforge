# Cryptographic WRROC 1.1 & W3C PROV-O Verification Guide

Every completed SciForge run automatically produces an immutable **Workflow Run RO-Crate (`repro-package-<run>.zip`)** sealed inside the local content-addressed SHA-256 object store.

## What Is Sealed Inside Every Reproducibility Package?

- `ro-crate-metadata.json` — Standards-aligned JSON-LD manifest describing inputs, outputs, container/Python runtime digest, parameters (`params.json`), wall time, and exit status.
- `prov-o.jsonld` — W3C PROV-O lineage graph (`Entity`, `Activity`, `wasGeneratedBy`, `used`).
- `params.json` — Canonical JSON parameters used for execution.
- `metrics.json` & output artifacts — Exact computed scientific results and interactive Plotly JSON figures.
- `SHA256SUMS` — Deterministic SHA-256 digest table covering every file in the archive (including `params.json`).

## Verify Any `.zip` Archive Offline

### CLI Verification
```bash
uv run python scripts/verify_rocrate.py repro-package-abcd1234.zip
```

### Workbench Verification UI
1. Open **Advanced Workbench -> Reports**.
2. Click **Verify RO-Crate (.zip)** in the **Cryptographic RO-Crate Integrity Verifier** card.
3. Upload any `.zip` archive exported from a collaborator or supplemental publication packet — SciForge independently recomputes every SHA-256 checksum and reports tampering or exact verification immediately.
