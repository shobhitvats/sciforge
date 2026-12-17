"""Scientific application/plugin registry endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.execution_sdk import PluginRegistry

from ..auth import get_current_user
from ..db import get_db
from ..dependencies import get_plugin_registry
from ..models import PluginReview, User
from ..schemas import PluginReviewCreate

router = APIRouter(prefix="/api/v1/plugins", tags=["Plugins"])


@router.get("")
def list_plugins(
    domain: str | None = None,
    registry: PluginRegistry = Depends(get_plugin_registry),
) -> list[dict[str, Any]]:
    plugins = registry.list_plugins(domain=domain)
    return [
        {
            "key": p.key,
            "version": p.version,
            "name": p.name,
            "description": p.description,
            "domain": p.domain,
            "license": p.license_spdx,
            "validation_level": p.validation_level,
            "reference_dataset_ids": p.reference_dataset_ids,
            "adapter": p.adapter,
            "inputs": [
                {"name": i.name, "label": i.label, "formats": i.formats, "required": i.required}
                for i in p.inputs
            ],
            "outputs": [
                {"name": o.name, "filename": o.filename, "format": o.format, "role": o.role}
                for o in p.outputs
            ],
            "parameters_schema": p.parameters_schema,
        }
        for p in plugins
    ]


@router.post("/{plugin_key}/reviews", status_code=status.HTTP_201_CREATED)
def record_plugin_review(
    plugin_key: str,
    payload: PluginReviewCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    registry: PluginRegistry = Depends(get_plugin_registry),
) -> dict[str, Any]:
    """Record a signed Level 5 domain-scientist review without mutating unreviewed manifests."""
    try:
        registry.get(plugin_key, payload.plugin_version)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    rev = PluginReview(
        plugin_key=plugin_key,
        plugin_version=payload.plugin_version,
        reviewer_name=payload.reviewer_name,
        reviewer_affiliation=payload.reviewer_affiliation,
        reviewer_orcid=payload.reviewer_orcid,
        decision=payload.decision,
        recommended_level=payload.recommended_level,
        notes_md=payload.notes_md,
        evidence_report_sha256=payload.evidence_report_sha256,
        recorded_by=user.id,
    )
    db.add(rev)
    db.commit()
    db.refresh(rev)
    return {
        "id": rev.id,
        "plugin_key": rev.plugin_key,
        "plugin_version": rev.plugin_version,
        "reviewer_name": rev.reviewer_name,
        "reviewer_affiliation": rev.reviewer_affiliation,
        "reviewer_orcid": rev.reviewer_orcid,
        "decision": rev.decision,
        "recommended_level": rev.recommended_level,
        "notes_md": rev.notes_md,
        "evidence_report_sha256": rev.evidence_report_sha256,
        "created_at": rev.created_at.isoformat(),
    }


@router.get("/{plugin_key}/reviews")
def list_plugin_reviews(
    plugin_key: str,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List external domain-scientist peer review records for a scientific plugin."""
    rows = db.scalars(
        select(PluginReview).where(PluginReview.plugin_key == plugin_key).order_by(PluginReview.created_at.desc())
    ).all()
    return [
        {
            "id": r.id,
            "plugin_key": r.plugin_key,
            "plugin_version": r.plugin_version,
            "reviewer_name": r.reviewer_name,
            "reviewer_affiliation": r.reviewer_affiliation,
            "reviewer_orcid": r.reviewer_orcid,
            "decision": r.decision,
            "recommended_level": r.recommended_level,
            "notes_md": r.notes_md,
            "evidence_report_sha256": r.evidence_report_sha256,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/{plugin_key}/{version}")
def get_plugin(
    plugin_key: str,
    version: str,
    registry: PluginRegistry = Depends(get_plugin_registry),
) -> dict[str, Any]:
    try:
        p = registry.get(plugin_key, version)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "key": p.key,
        "version": p.version,
        "name": p.name,
        "description": p.description,
        "domain": p.domain,
        "license": p.license_spdx,
        "validation_level": p.validation_level,
        "reference_dataset_ids": p.reference_dataset_ids,
        "adapter": p.adapter,
        "image": p.image,
        "inputs": [
            {"name": i.name, "label": i.label, "formats": i.formats, "required": i.required}
            for i in p.inputs
        ],
        "outputs": [
            {"name": o.name, "filename": o.filename, "format": o.format, "role": o.role}
            for o in p.outputs
        ],
        "parameters_schema": p.parameters_schema,
        "raw_manifest": p.raw_manifest,
    }
