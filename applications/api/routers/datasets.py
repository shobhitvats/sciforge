"""Content-addressed dataset registration, format validation, versioning, and download."""

from __future__ import annotations

import hashlib
import io
import json
import re
from typing import Any

import polars as pl
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core_formats import detect_and_validate
from packages.core_storage import ObjectStore

from ..auth import assert_project_role, get_current_user
from ..db import get_db
from ..dependencies import get_object_store
from ..edition import enforce_storage_quota
from ..models import Dataset, DatasetVersion, ObjectBlob, User
from ..schemas import DatasetCleanRequest

router = APIRouter(tags=["Datasets"])


@router.post("/api/v1/projects/{project_id}/datasets", status_code=status.HTTP_201_CREATED)
async def upload_dataset(
    project_id: str,
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
    description: str = Form(default=""),
    declared_format: str | None = Form(default=None),
    metadata_json: str = Form(default="{}"),
    dataset_id: str | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: ObjectStore = Depends(get_object_store),
) -> dict[str, Any]:
    assert_project_role(db, project_id, user.id, "researcher")
    raw = await file.read()
    filename = file.filename or "dataset.bin"
    try:
        user_meta = json.loads(metadata_json) if metadata_json else {}
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid metadata_json: {exc}") from exc

    val = detect_and_validate(filename, raw, declared_format=declared_format)
    if not val.is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="; ".join(val.errors),
        )

    raw_sha = hashlib.sha256(raw).hexdigest()
    existing_blob = db.get(ObjectBlob, raw_sha)
    if existing_blob is None:
        enforce_storage_quota(db, project_id, len(raw))

    stored = store.put_bytes(raw)
    blob = db.get(ObjectBlob, stored.sha256)
    if blob is None:
        blob = ObjectBlob(
            sha256=stored.sha256,
            byte_size=stored.byte_size,
            storage_backend=stored.storage_backend,
            storage_key=stored.storage_key,
            ref_count=1,
        )
        db.add(blob)
    else:
        blob.ref_count += 1
    db.flush()

    if dataset_id:
        ds = db.get(Dataset, dataset_id)
        if ds is None or ds.project_id != project_id:
            raise HTTPException(status_code=404, detail="Target dataset not found in project.")
        ds.latest_version_num += 1
        ver_num = ds.latest_version_num
    else:
        ds = Dataset(
            project_id=project_id,
            name=name or filename,
            scientific_format=val.detected_format,
            description=description,
            latest_version_num=1,
            created_by=user.id,
        )
        db.add(ds)
        db.flush()
        ver_num = 1

    dv = DatasetVersion(
        dataset_id=ds.id,
        version_num=ver_num,
        blob_sha256=stored.sha256,
        original_filename=filename,
        validation_status="valid",
        validation_report_json={"errors": val.errors, "preview": val.preview_text},
        summary_stats_json=val.summary_stats,
        user_metadata_json=user_meta,
        created_by=user.id,
    )
    db.add(dv)
    db.commit()
    db.refresh(dv)

    return {
        "dataset_id": ds.id,
        "dataset_version_id": dv.id,
        "version_num": dv.version_num,
        "name": ds.name,
        "scientific_format": ds.scientific_format,
        "sha256": dv.blob_sha256,
        "byte_size": stored.byte_size,
        "validation_status": dv.validation_status,
        "summary_stats": dv.summary_stats_json,
    }


@router.get("/api/v1/projects/{project_id}/datasets")
def list_datasets(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    assert_project_role(db, project_id, user.id, "viewer")
    datasets = db.scalars(
        select(Dataset).where(Dataset.project_id == project_id).order_by(Dataset.created_at.desc())
    ).all()
    ds_ids = [ds.id for ds in datasets]
    versions_by_key: dict[tuple[str, int], DatasetVersion] = {}
    if ds_ids:
        all_vers = db.scalars(select(DatasetVersion).where(DatasetVersion.dataset_id.in_(ds_ids))).all()
        versions_by_key = {(v.dataset_id, v.version_num): v for v in all_vers}

    out: list[dict[str, Any]] = []
    for ds in datasets:
        latest_ver = versions_by_key.get((ds.id, ds.latest_version_num))
        out.append(
            {
                "id": ds.id,
                "name": ds.name,
                "scientific_format": ds.scientific_format,
                "description": ds.description,
                "latest_version_num": ds.latest_version_num,
                "latest_version_id": latest_ver.id if latest_ver else None,
                "sha256": latest_ver.blob_sha256 if latest_ver else None,
                "summary_stats": latest_ver.summary_stats_json if latest_ver else {},
                "created_at": ds.created_at.isoformat(),
            }
        )
    return out


@router.get("/api/v1/datasets/{dataset_id}/versions")
def list_dataset_versions(
    dataset_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    ds = db.get(Dataset, dataset_id)
    if ds is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    assert_project_role(db, ds.project_id, user.id, "viewer")
    versions = db.scalars(
        select(DatasetVersion)
        .where(DatasetVersion.dataset_id == dataset_id)
        .order_by(DatasetVersion.version_num.desc())
    ).all()
    return [
        {
            "id": v.id,
            "version_num": v.version_num,
            "original_filename": v.original_filename,
            "sha256": v.blob_sha256,
            "validation_status": v.validation_status,
            "summary_stats": v.summary_stats_json,
            "created_at": v.created_at.isoformat(),
        }
        for v in versions
    ]


@router.get("/api/v1/datasets/{dataset_id}/preview")
def preview_dataset(
    dataset_id: str,
    version_num: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ds = db.get(Dataset, dataset_id)
    if ds is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    assert_project_role(db, ds.project_id, user.id, "viewer")
    target_ver = version_num or ds.latest_version_num
    dv = db.scalars(
        select(DatasetVersion).where(DatasetVersion.dataset_id == dataset_id, DatasetVersion.version_num == target_ver)
    ).first()
    if dv is None:
        raise HTTPException(status_code=404, detail="Dataset version not found.")
    return {
        "dataset_id": ds.id,
        "name": ds.name,
        "scientific_format": ds.scientific_format,
        "version_num": dv.version_num,
        "sha256": dv.blob_sha256,
        "summary_stats": dv.summary_stats_json,
        "preview": dv.validation_report_json.get("preview", ""),
    }


@router.get("/api/v1/datasets/{dataset_id}/download")
def download_dataset(
    dataset_id: str,
    version_num: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: ObjectStore = Depends(get_object_store),
) -> StreamingResponse:
    ds = db.get(Dataset, dataset_id)
    if ds is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    assert_project_role(db, ds.project_id, user.id, "viewer")
    target_ver = version_num or ds.latest_version_num
    dv = db.scalars(
        select(DatasetVersion).where(DatasetVersion.dataset_id == dataset_id, DatasetVersion.version_num == target_ver)
    ).first()
    if dv is None:
        raise HTTPException(status_code=404, detail="Dataset version not found.")
    return StreamingResponse(
        store.iter_chunks(dv.blob_sha256),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{dv.original_filename}"',
            "Content-Digest": f"sha-256=:{dv.blob_sha256}:",
        },
    )


def _clean_tabular_bytes(raw: bytes, fmt: str, payload: DatasetCleanRequest) -> tuple[bytes, dict[str, Any]]:
    sep = "\t" if fmt == "tsv" else ","
    df = pl.read_csv(
        io.BytesIO(raw),
        separator=sep,
        infer_schema_length=1000,
        null_values=["NA", "na", "null", "NULL", ""],
    )
    rows_before, cols_before = df.shape
    operations: list[str] = []

    if payload.standardize_columns:
        seen: dict[str, int] = {}
        new_names: list[str] = []
        for col in df.columns:
            norm = re.sub(r"[^a-z0-9]+", "_", col.strip().lower()).strip("_") or "col"
            cnt = seen.get(norm, 0)
            seen[norm] = cnt + 1
            new_names.append(norm if cnt == 0 else f"{norm}_{cnt + 1}")
        df = df.rename(dict(zip(df.columns, new_names, strict=True)))
        operations.append("standardize_columns")

    if payload.trim_strings:
        str_cols = [c for c in df.columns if df.schema[c] in (pl.String, pl.Utf8)]
        if str_cols:
            df = df.with_columns([pl.col(c).str.strip_chars().alias(c) for c in str_cols])
        operations.append("trim_strings")

    if payload.fill_numeric_median:
        num_exprs: list[pl.Expr] = []
        for c in df.columns:
            if df.schema[c].is_numeric():
                med = df[c].median()
                if med is not None and not isinstance(med, str):
                    num_exprs.append(pl.col(c).fill_null(med))
        if num_exprs:
            df = df.with_columns(num_exprs)
        operations.append("fill_numeric_median")

    if payload.drop_null_rows:
        df = df.drop_nulls()
        operations.append("drop_null_rows")

    if payload.drop_duplicate_rows:
        df = df.unique(maintain_order=True)
        operations.append("drop_duplicate_rows")

    rows_after, cols_after = df.shape
    out_buf = io.BytesIO()
    df.write_csv(out_buf, separator=sep)
    meta: dict[str, Any] = {
        "rows_before": rows_before,
        "rows_after": rows_after,
        "cols_before": cols_before,
        "cols_after": cols_after,
        "cleaning_operations": operations,
    }
    return out_buf.getvalue(), meta


@router.post("/api/v1/datasets/{dataset_id}/clean", status_code=status.HTTP_201_CREATED)
def clean_dataset(
    dataset_id: str,
    payload: DatasetCleanRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: ObjectStore = Depends(get_object_store),
) -> dict[str, Any]:
    """Create a deterministic cleaned DatasetVersion (v+1) for CSV/TSV datasets."""
    ds = db.get(Dataset, dataset_id)
    if ds is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    assert_project_role(db, ds.project_id, user.id, "researcher")

    fmt = ds.scientific_format.lower()
    if fmt not in {"csv", "tsv"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Data cleaning supports CSV/TSV datasets only; got '{ds.scientific_format}'.",
        )

    target_ver = payload.source_version_num or ds.latest_version_num
    src_dv = db.scalars(
        select(DatasetVersion).where(
            DatasetVersion.dataset_id == dataset_id,
            DatasetVersion.version_num == target_ver,
        )
    ).first()
    if src_dv is None:
        raise HTTPException(status_code=404, detail="Source dataset version not found.")

    raw = store.get_bytes(src_dv.blob_sha256)
    try:
        cleaned_bytes, clean_meta = _clean_tabular_bytes(raw, fmt, payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Failed to clean tabular dataset: {exc}") from exc

    cleaned_filename = src_dv.original_filename
    val = detect_and_validate(cleaned_filename, cleaned_bytes, declared_format=fmt)
    if not val.is_valid:
        raise HTTPException(status_code=422, detail="; ".join(val.errors))

    new_sha = hashlib.sha256(cleaned_bytes).hexdigest()
    existing_blob = db.get(ObjectBlob, new_sha)
    if existing_blob is None:
        enforce_storage_quota(db, ds.project_id, len(cleaned_bytes))

    stored = store.put_bytes(cleaned_bytes)
    blob = db.get(ObjectBlob, stored.sha256)
    if blob is None:
        db.add(
            ObjectBlob(
                sha256=stored.sha256,
                byte_size=stored.byte_size,
                storage_backend=stored.storage_backend,
                storage_key=stored.storage_key,
                ref_count=1,
            )
        )
    else:
        blob.ref_count += 1
    db.flush()

    ds.latest_version_num += 1
    clean_meta["cleaned_from_version"] = src_dv.version_num
    new_dv = DatasetVersion(
        dataset_id=ds.id,
        version_num=ds.latest_version_num,
        blob_sha256=stored.sha256,
        original_filename=cleaned_filename,
        validation_status="valid",
        validation_report_json={"errors": val.errors, "preview": val.preview_text},
        summary_stats_json=val.summary_stats,
        user_metadata_json=clean_meta,
        created_by=user.id,
    )
    db.add(new_dv)
    db.commit()
    db.refresh(new_dv)

    return {
        "dataset_id": ds.id,
        "dataset_version_id": new_dv.id,
        "version_num": new_dv.version_num,
        "name": ds.name,
        "scientific_format": ds.scientific_format,
        "sha256": new_dv.blob_sha256,
        "byte_size": stored.byte_size,
        "rows_before": clean_meta["rows_before"],
        "rows_after": clean_meta["rows_after"],
        "operations_applied": clean_meta["cleaning_operations"],
        "summary_stats": new_dv.summary_stats_json,
    }
