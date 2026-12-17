#!/usr/bin/env python3
"""Atomic backup and checksum-verified restore CLI for SciPlatform SQLite DB + CAS storage."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import tarfile
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def create_backup(db_path: Path, storage_dir: Path, out_archive: Path) -> dict[str, Any]:
    """Create a transactionally consistent SQLite snapshot + CAS archive with SHA-256 manifest."""
    if not db_path.exists():
        raise FileNotFoundError(f"SQLite database not found: {db_path}")
    out_archive.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="scip_backup_") as tmp:
        stage = Path(tmp) / "bundle"
        stage.mkdir(parents=True, exist_ok=True)

        db_dest = stage / "database.sqlite"
        with sqlite3.connect(str(db_path)) as src_conn, sqlite3.connect(str(db_dest)) as dst_conn:
            src_conn.backup(dst_conn)

        cas_dest = stage / "storage"
        cas_dest.mkdir(parents=True, exist_ok=True)
        if storage_dir.exists():
            for item in sorted(storage_dir.rglob("*")):
                if item.is_file():
                    rel = item.relative_to(storage_dir)
                    target = cas_dest / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(item, target)

        files_meta: list[dict[str, Any]] = []
        for fpath in sorted(stage.rglob("*")):
            if fpath.is_file():
                rel_str = str(fpath.relative_to(stage)).replace("\\", "/")
                files_meta.append(
                    {
                        "path": rel_str,
                        "sha256": _sha256_file(fpath),
                        "byte_size": fpath.stat().st_size,
                    }
                )

        manifest = {
            "version": "1.1.0",
            "created_at": datetime.now(UTC).isoformat(),
            "file_count": len(files_meta),
            "files": files_meta,
        }
        (stage / "BACKUP_MANIFEST.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True),
            encoding="utf-8",
        )

        tmp_archive = out_archive.with_name(f".{out_archive.name}.tmp")
        with tarfile.open(tmp_archive, "w:gz") as tar:
            for item in sorted(stage.rglob("*")):
                rel_name = str(item.relative_to(stage)).replace("\\", "/")
                tar.add(item, arcname=rel_name, recursive=False)
        os.replace(tmp_archive, out_archive)
        return manifest


def restore_backup(archive_path: Path, target_dir: Path) -> dict[str, Any]:
    """Safely extract backup archive and verify every file's SHA-256 against BACKUP_MANIFEST.json."""
    if not archive_path.exists():
        raise FileNotFoundError(f"Backup archive not found: {archive_path}")
    target_dir.mkdir(parents=True, exist_ok=True)
    target_resolved = target_dir.resolve()

    with tarfile.open(archive_path, "r:gz") as tar:
        members = tar.getmembers()
        for member in members:
            member_path = (target_resolved / member.name).resolve()
            if member_path != target_resolved and target_resolved not in member_path.parents:
                raise ValueError(f"Unsafe path traversal entry in archive: {member.name}")
            if member.issym() or member.islnk():
                raise ValueError(f"Symlink/hardlink entries are forbidden in backup archive: {member.name}")
        tar.extractall(target_resolved, filter="data")

    manifest_path = target_resolved / "BACKUP_MANIFEST.json"
    if not manifest_path.exists():
        raise ValueError("Missing BACKUP_MANIFEST.json in restored archive.")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = manifest.get("files", [])
    if not isinstance(files, list):
        raise ValueError("Invalid BACKUP_MANIFEST.json format.")

    for entry in files:
        rel_path = str(entry["path"])
        expected_sha = str(entry["sha256"])
        extracted = (target_resolved / rel_path).resolve()
        if target_resolved not in extracted.parents or not extracted.is_file():
            raise ValueError(f"Missing expected restored file: {rel_path}")
        actual_sha = _sha256_file(extracted)
        if actual_sha != expected_sha:
            raise ValueError(
                f"Checksum mismatch for {rel_path}: expected {expected_sha}, got {actual_sha}"
            )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="SciPlatform atomic backup and checksum-verified restore CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_bak = sub.add_parser("backup", help="Create compressed backup bundle with SHA-256 manifest")
    p_bak.add_argument("--db-path", required=True, type=Path)
    p_bak.add_argument("--storage-dir", required=True, type=Path)
    p_bak.add_argument("--out", required=True, type=Path)

    p_res = sub.add_parser("restore", help="Extract and verify backup bundle")
    p_res.add_argument("--archive", required=True, type=Path)
    p_res.add_argument("--target-dir", required=True, type=Path)

    args = parser.parse_args()
    try:
        if args.command == "backup":
            manifest = create_backup(args.db_path, args.storage_dir, args.out)
            print(f"[BACKUP OK] {manifest['file_count']} files -> {args.out}")
            return 0
        manifest = restore_backup(args.archive, args.target_dir)
        print(f"[RESTORE OK] Verified {len(manifest['files'])} files -> {args.target_dir}")
        return 0
    except Exception as exc:
        print(f"[ERROR] {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
