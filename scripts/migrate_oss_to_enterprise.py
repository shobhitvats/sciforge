"""Zero-loss 1-command migration CLI: OSS (SQLite + LocalCAS backup) -> Enterprise target."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sqlite3
import tarfile
import tempfile
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from applications.api.db import Base
from applications.api.models import (
    ComputeTarget,
    Dataset,
    DatasetVersion,
    ObjectBlob,
    Organization,
    OrgMembership,
    Project,
    ProjectMembership,
    ProvenanceEdge,
    ProvenanceNode,
    Report,
    RunStep,
    User,
    WorkflowDefinition,
    WorkflowRun,
    WorkspaceItem,
    WorkspaceLink,
)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def migrate_oss_workspace(
    *,
    source_sqlite_path: Path,
    source_cas_dir: Path,
    target_database_url: str,
    target_cas_dir: Path,
) -> dict[str, int]:
    """Import all OSS SQLite entities and SHA-256 verified CAS blobs into target Enterprise DB."""
    if not source_sqlite_path.is_file():
        raise FileNotFoundError(f"Source SQLite database not found: {source_sqlite_path}")
    if not source_cas_dir.exists():
        raise FileNotFoundError(f"Source CAS directory not found: {source_cas_dir}")

    target_cas_dir.mkdir(parents=True, exist_ok=True)
    target_engine = create_engine(target_database_url, future=True)
    Base.metadata.create_all(bind=target_engine)

    blobs_copied = 0
    blobs_verified = 0
    records_imported = 0

    src_conn = sqlite3.connect(str(source_sqlite_path))
    src_conn.row_factory = sqlite3.Row
    try:
        ordered_models: list[tuple[str, type[Any]]] = [
            ("users", User),
            ("organizations", Organization),
            ("org_memberships", OrgMembership),
            ("projects", Project),
            ("project_memberships", ProjectMembership),
            ("workspace_items", WorkspaceItem),
            ("workspace_links", WorkspaceLink),
            ("object_blobs", ObjectBlob),
            ("datasets", Dataset),
            ("dataset_versions", DatasetVersion),
            ("workflow_definitions", WorkflowDefinition),
            ("compute_targets", ComputeTarget),
            ("workflow_runs", WorkflowRun),
            ("run_steps", RunStep),
            ("provenance_nodes", ProvenanceNode),
            ("provenance_edges", ProvenanceEdge),
            ("reports", Report),
        ]

        # 1. Verify and copy CAS blobs first with strict SHA-256 check
        for src_blob in src_conn.execute("SELECT sha256, storage_key FROM object_blobs"):
            expected_sha = str(src_blob["sha256"])
            rel_key = str(src_blob["storage_key"])
            src_file = source_cas_dir / rel_key
            if not src_file.is_file():
                src_file = source_cas_dir / "sha256" / expected_sha[:2] / expected_sha[2:4] / expected_sha
            if not src_file.is_file():
                raise FileNotFoundError(f"Missing CAS blob {expected_sha} under {source_cas_dir}")
            actual_sha = _sha256_file(src_file)
            if actual_sha != expected_sha:
                raise ValueError(f"SHA-256 mismatch on blob {expected_sha}: got {actual_sha}")
            blobs_verified += 1
            dst_file = target_cas_dir / rel_key
            dst_file.parent.mkdir(parents=True, exist_ok=True)
            if not dst_file.exists():
                shutil.copy2(src_file, dst_file)
                blobs_copied += 1

        # 2. Import SQL entities preserving IDs & timestamps idempotently
        with Session(target_engine) as dst_db:
            for table_name, model_cls in ordered_models:
                tables_present = {
                    r[0]
                    for r in src_conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                }
                if table_name not in tables_present:
                    continue
                rows = src_conn.execute(f"SELECT * FROM {table_name}").fetchall()
                if not rows:
                    continue
                pk_col = next(iter(model_cls.__table__.primary_key.columns)).name
                existing_pks = set(dst_db.scalars(select(getattr(model_cls, pk_col))).all())
                col_names = {c.name for c in model_cls.__table__.columns}
                for row in rows:
                    row_dict = dict(row)
                    if row_dict.get(pk_col) in existing_pks:
                        continue
                    filtered = {}
                    for k, v in row_dict.items():
                        if k not in col_names:
                            continue
                        col_type = model_cls.__table__.columns[k].type
                        if type(col_type).__name__ == "JSON" and isinstance(v, str):
                            import json

                            v = json.loads(v)
                        elif type(col_type).__name__ == "Boolean" and isinstance(v, int):
                            v = bool(v)
                        elif type(col_type).__name__ == "DateTime" and isinstance(v, str):
                            from datetime import datetime

                            v = datetime.fromisoformat(v)
                        filtered[k] = v
                    dst_db.add(model_cls(**filtered))
                    records_imported += 1
            dst_db.commit()
    finally:
        src_conn.close()
        target_engine.dispose()

    return {
        "blobs_verified": blobs_verified,
        "blobs_copied": blobs_copied,
        "records_imported": records_imported,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate SciPlatform OSS workspace to Enterprise database & storage.")
    parser.add_argument("--backup-tar", type=Path, help="Optional .tar.gz produced by scripts/backup_restore.py")
    parser.add_argument("--sqlite-db", type=Path, help="Path to source OSS SQLite database")
    parser.add_argument("--source-cas", type=Path, help="Path to source OSS LocalCAS objects directory")
    parser.add_argument("--target-db-url", required=True, help="Target SQLAlchemy database URL")
    parser.add_argument("--target-cas", type=Path, required=True, help="Target CAS/storage root directory")
    args = parser.parse_args()

    if args.backup_tar:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            with tarfile.open(args.backup_tar, "r:gz") as tf:
                tf.extractall(tmp_dir, filter="data")
            stats = migrate_oss_workspace(
                source_sqlite_path=tmp_dir / "sciplatform.db",
                source_cas_dir=tmp_dir / "objects",
                target_database_url=args.target_db_url,
                target_cas_dir=args.target_cas,
            )
    else:
        if not args.sqlite_db or not args.source_cas:
            parser.error("Provide --backup-tar or both --sqlite-db and --source-cas.")
        stats = migrate_oss_workspace(
            source_sqlite_path=args.sqlite_db,
            source_cas_dir=args.source_cas,
            target_database_url=args.target_db_url,
            target_cas_dir=args.target_cas,
        )

    print(
        f"[MIGRATE PASS] verified={stats['blobs_verified']} copied_blobs={stats['blobs_copied']} "
        f"imported_records={stats['records_imported']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
