#!/usr/bin/env python3
"""Offline cryptographic verifier for Workflow Run RO-Crate (.zip) provenance bundles."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from packages.core_provenance import verify_workflow_run_rocrate_zip  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify a Workflow Run RO-Crate ZIP bundle offline.")
    parser.add_argument("crate_zip", type=Path, help="Path to ro-crate-<run>.zip archive")
    args = parser.parse_args()

    if not args.crate_zip.is_file():
        print(f"[RO-CRATE INVALID] File not found: {args.crate_zip}")
        return 1

    res = verify_workflow_run_rocrate_zip(args.crate_zip.read_bytes())
    if not res.is_valid:
        for err in res.errors:
            print(f"[RO-CRATE INVALID] {err}")
        return 1

    print(f"[RO-CRATE VERIFIED] run_id={res.run_id} verified_files={res.verified_files}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
