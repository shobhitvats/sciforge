"""Reproducible nbformat v4 Jupyter notebook generator anchored to workflow run provenance."""

from __future__ import annotations

import json
from typing import Any


def _lines(text: str) -> list[str]:
    parts = text.splitlines(keepends=True)
    return parts if parts else [""]


def build_run_notebook_ipynb(
    *,
    run_id: str,
    project_id: str,
    project_title: str,
    plugin_key: str,
    plugin_version: str,
    adapter_key: str,
    container_digest: str,
    status: str,
    approval_status: str,
    wall_time_ms: int | None,
    params: dict[str, Any],
    inputs: list[dict[str, Any]],
    outputs: list[dict[str, Any]],
    metrics: dict[str, Any],
) -> dict[str, Any]:
    """Return a valid nbformat 4.5 Jupyter notebook dict reproducing the workflow run context."""
    input_rows = "\n".join(
        (
            f"| `{inp.get('input_name', 'input')}` | `{inp.get('filename', '')}` | "
            f"`{inp.get('format', '')}` | `{inp.get('sha256', '')}` |"
        )
        for inp in inputs
    ) or "| _none_ | — | — | — |"
    output_rows = "\n".join(
        (
            f"| `{out.get('role', 'artifact')}` | `{out.get('filename', '')}` | "
            f"`{out.get('format', '')}` | `{out.get('sha256', '')}` |"
        )
        for out in outputs
    ) or "| _none_ | — | — | — |"

    wall_label = f"{wall_time_ms} ms" if wall_time_ms is not None else "n/a"
    provenance_md = "\n".join(
        [
            f"# Reproducible Analysis Notebook — `{plugin_key}@{plugin_version}`",
            "",
            f"- **Project:** {project_title} (`{project_id}`)",
            f"- **Run ID:** `{run_id}`",
            f"- **Adapter / Runtime:** `{adapter_key}` · `{container_digest or 'local-pinned'}`",
            f"- **Run Status / Approval:** `{status}` / `{approval_status}` · Wall time: `{wall_label}`",
            "",
            "## Verified Input Artifacts",
            "| Input Key | Filename | Format | SHA-256 |",
            "|---|---|---|---|",
            input_rows,
            "",
            "## Verified Output Artifacts",
            "| Role | Filename | Format | SHA-256 |",
            "|---|---|---|---|",
            output_rows,
        ]
    )

    expected_hashes: dict[str, str] = {}
    for inp in inputs:
        fn = str(inp.get("filename", "")).strip()
        sha = str(inp.get("sha256", "")).strip()
        if fn and sha:
            expected_hashes[fn] = sha
    for out in outputs:
        fn = str(out.get("filename", "")).strip()
        sha = str(out.get("sha256", "")).strip()
        if fn and sha:
            expected_hashes[fn] = sha

    verify_code = "\n".join(
        [
            "import hashlib",
            "import json",
            "from pathlib import Path",
            "",
            f"PARAMS = {json.dumps(params, indent=2, sort_keys=True)}",
            f"EXPECTED_SHA256 = {json.dumps(expected_hashes, indent=2, sort_keys=True)}",
            f"RECORDED_METRICS = {json.dumps(metrics, indent=2, sort_keys=True)}",
            "",
            "def verify_sha256(file_path: str | Path, expected: str) -> bool:",
            "    h = hashlib.sha256(Path(file_path).read_bytes()).hexdigest()",
            "    assert h == expected, f'Checksum mismatch for {file_path}: {h} != {expected}'",
            "    return True",
            "",
            "print('Expected artifact count:', len(EXPECTED_SHA256))",
            "print('Recorded metrics:', json.dumps(RECORDED_METRICS, indent=2))",
        ]
    )

    starter_lines = [
        "# Starter exploration cell (run alongside unpacked RO-Crate files or downloaded datasets)",
    ]
    csv_files = [
        str(out["filename"])
        for out in outputs
        if out.get("format") in {"csv", "tsv"} or str(out.get("filename", "")).endswith((".csv", ".tsv"))
    ]
    if csv_files:
        starter_lines.extend(
            [
                "import polars as pl",
                f"df = pl.read_csv({csv_files[0]!r})",
                "print(df.head())",
            ]
        )
    elif plugin_key.startswith("chem."):
        starter_lines.extend(
            [
                "from rdkit import Chem",
                "print('RDKit loaded for cheminformatics reproduction; PARAMS =', PARAMS)",
            ]
        )
    elif plugin_key.startswith("compbio.structure"):
        starter_lines.extend(
            [
                "import gemmi",
                "print('Gemmi loaded for structural biology reproduction; PARAMS =', PARAMS)",
            ]
        )
    else:
        starter_lines.extend(
            [
                "print('Loaded run parameters:', PARAMS)",
            ]
        )

    return {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3.12 (SciPlatform)",
                "language": "python",
                "name": "python3",
            },
            "language_info": {
                "name": "python",
                "version": "3.12",
            },
            "sciplatform": {
                "run_id": run_id,
                "project_id": project_id,
                "plugin": f"{plugin_key}@{plugin_version}",
            },
        },
        "cells": [
            {
                "cell_type": "markdown",
                "id": "scip-provenance",
                "metadata": {},
                "source": _lines(provenance_md),
            },
            {
                "cell_type": "code",
                "id": "scip-verify",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": _lines(verify_code),
            },
            {
                "cell_type": "code",
                "id": "scip-explore",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": _lines("\n".join(starter_lines)),
            },
        ],
    }
