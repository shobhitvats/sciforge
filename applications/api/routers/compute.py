"""BYO-Compute target configuration endpoints (local, Docker, Nextflow, SLURM SSH)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import assert_project_role, get_current_user
from ..db import get_db
from ..edition import effective_edition
from ..models import ComputeTarget, Project, User
from ..schemas import ComputeTargetCreate

router = APIRouter(tags=["Compute Targets"])

_FORBIDDEN_CONFIG_KEYS = ("private_key", "password", "passphrase", "secret")


def _validate_safe_config(cfg: dict[str, Any]) -> None:
    for key in cfg:
        lower = str(key).lower()
        if any(bad in lower for bad in _FORBIDDEN_CONFIG_KEYS):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Credential field '{key}' must not be stored in compute target config; use ssh_key_path.",
            )


@router.post("/api/v1/projects/{project_id}/compute-targets", status_code=status.HTTP_201_CREATED)
def create_compute_target(
    project_id: str,
    payload: ComputeTargetCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Register a BYO-compute execution target for the project's organization."""
    assert_project_role(db, project_id, user.id, "researcher")
    if effective_edition() == "oss" and payload.target_type == "slurm_ssh":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Institutional SLURM SSH targets require SciPlatform Enterprise; "
                "OSS supports local/container/Nextflow."
            ),
        )
    proj = db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    _validate_safe_config(payload.config_json)

    target = ComputeTarget(
        org_id=proj.org_id,
        name=payload.name,
        target_type=payload.target_type,
        config_json=payload.config_json,
        max_cpus=payload.max_cpus,
        max_mem_gb=payload.max_mem_gb,
    )
    db.add(target)
    db.commit()
    db.refresh(target)
    return {
        "id": target.id,
        "org_id": target.org_id,
        "name": target.name,
        "target_type": target.target_type,
        "config_json": target.config_json,
        "max_cpus": target.max_cpus,
        "max_mem_gb": target.max_mem_gb,
        "created_at": target.created_at.isoformat(),
    }


@router.get("/api/v1/projects/{project_id}/compute-targets")
def list_compute_targets(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List BYO-compute targets available to the project's organization."""
    assert_project_role(db, project_id, user.id, "viewer")
    proj = db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    rows = db.scalars(
        select(ComputeTarget)
        .where(ComputeTarget.org_id == proj.org_id)
        .order_by(ComputeTarget.created_at.desc())
    ).all()
    return [
        {
            "id": r.id,
            "org_id": r.org_id,
            "name": r.name,
            "target_type": r.target_type,
            "config_json": r.config_json,
            "max_cpus": r.max_cpus,
            "max_mem_gb": r.max_mem_gb,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.delete("/api/v1/projects/{project_id}/compute-targets/{target_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_compute_target(
    project_id: str,
    target_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a BYO-compute execution target in the project's organization (maintainer+ role)."""
    assert_project_role(db, project_id, user.id, "maintainer")
    proj = db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    target = db.get(ComputeTarget, target_id)
    if target is None or target.org_id != proj.org_id:
        raise HTTPException(status_code=404, detail="Compute target not found.")
    db.delete(target)
    db.commit()
