"""Research workspace projects, knowledge items, and lineage graph endpoints."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import assert_project_role, get_current_user
from ..db import get_db
from ..models import (
    AuditLog,
    Dataset,
    OrgMembership,
    Project,
    ProjectMembership,
    Report,
    User,
    WorkflowRun,
    WorkspaceItem,
    WorkspaceLink,
)
from ..schemas import (
    BibtexImportRequest,
    ProjectCreate,
    ProjectOut,
    ProjectSettingsUpdate,
    WorkspaceItemCreate,
    WorkspaceItemUpdate,
    WorkspaceLinkCreate,
)

router = APIRouter(prefix="/api/v1/projects", tags=["Projects & Workspace"])


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Project:
    org_mem = db.scalars(select(OrgMembership).where(OrgMembership.user_id == user.id)).first()
    if org_mem is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User has no organization.")

    dup = db.scalars(
        select(Project).where(Project.org_id == org_mem.org_id, Project.slug == payload.slug)
    ).first()
    if dup is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Project slug already exists.")

    project = Project(
        org_id=org_mem.org_id,
        slug=payload.slug,
        title=payload.title,
        description=payload.description,
        allow_external_ai_egress=payload.allow_external_ai_egress,
        created_by=user.id,
    )
    db.add(project)
    db.flush()
    db.add(ProjectMembership(project_id=project.id, user_id=user.id, role="owner"))
    db.add(
        AuditLog(
            org_id=org_mem.org_id,
            actor_user_id=user.id,
            action="project.created",
            resource_type="project",
            resource_id=project.id,
            metadata_json={"slug": project.slug},
        )
    )
    db.commit()
    db.refresh(project)
    return project


@router.get("", response_model=list[ProjectOut])
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[Project]:
    stmt = (
        select(Project)
        .join(ProjectMembership, ProjectMembership.project_id == Project.id)
        .where(ProjectMembership.user_id == user.id)
        .order_by(Project.created_at.desc())
    )
    return list(db.scalars(stmt).all())


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Project:
    assert_project_role(db, project_id, user.id, "viewer")
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


@router.patch("/{project_id}/settings", response_model=ProjectOut)
def update_project_settings(
    project_id: str,
    payload: ProjectSettingsUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Project:
    assert_project_role(db, project_id, user.id, "maintainer")
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    project.allow_external_ai_egress = payload.allow_external_ai_egress
    db.add(
        AuditLog(
            org_id=project.org_id,
            actor_user_id=user.id,
            action="project.settings_updated",
            resource_type="project",
            resource_id=project.id,
            metadata_json={"allow_external_ai_egress": project.allow_external_ai_egress},
        )
    )
    db.commit()
    db.refresh(project)
    return project


@router.post("/{project_id}/items", status_code=status.HTTP_201_CREATED)
def create_workspace_item(
    project_id: str,
    payload: WorkspaceItemCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    assert_project_role(db, project_id, user.id, "researcher")
    item = WorkspaceItem(
        project_id=project_id,
        item_type=payload.item_type,
        title=payload.title,
        body_md=payload.body_md,
        status=payload.status,
        structured_meta_json=payload.structured_meta_json,
        created_by=user.id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {
        "id": item.id,
        "project_id": item.project_id,
        "item_type": item.item_type,
        "title": item.title,
        "body_md": item.body_md,
        "status": item.status,
        "structured_meta_json": item.structured_meta_json,
        "version": item.version,
        "updated_at": item.updated_at.isoformat(),
    }


@router.get("/{project_id}/items")
def list_workspace_items(
    project_id: str,
    item_type: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    assert_project_role(db, project_id, user.id, "viewer")
    stmt = select(WorkspaceItem).where(WorkspaceItem.project_id == project_id)
    if item_type:
        stmt = stmt.where(WorkspaceItem.item_type == item_type)
    items = db.scalars(stmt.order_by(WorkspaceItem.updated_at.desc())).all()
    return [
        {
            "id": i.id,
            "item_type": i.item_type,
            "title": i.title,
            "body_md": i.body_md,
            "status": i.status,
            "structured_meta_json": i.structured_meta_json,
            "version": i.version,
            "updated_at": i.updated_at.isoformat(),
        }
        for i in items
    ]


@router.patch("/{project_id}/items/{item_id}")
def update_workspace_item(
    project_id: str,
    item_id: str,
    payload: WorkspaceItemUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update status, title, or markdown body of a workspace item and increment its version."""
    assert_project_role(db, project_id, user.id, "researcher")
    item = db.get(WorkspaceItem, item_id)
    if item is None or item.project_id != project_id:
        raise HTTPException(status_code=404, detail="Workspace item not found.")
    if payload.status is not None:
        item.status = payload.status
    if payload.title is not None:
        item.title = payload.title
    if payload.body_md is not None:
        item.body_md = payload.body_md
    item.version += 1
    db.commit()
    db.refresh(item)
    return {
        "id": item.id,
        "project_id": item.project_id,
        "item_type": item.item_type,
        "title": item.title,
        "body_md": item.body_md,
        "status": item.status,
        "structured_meta_json": item.structured_meta_json,
        "version": item.version,
        "updated_at": item.updated_at.isoformat(),
    }


@router.delete("/{project_id}/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace_item(
    project_id: str,
    item_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a workspace item belonging to this project (researcher+ role)."""
    assert_project_role(db, project_id, user.id, "researcher")
    item = db.get(WorkspaceItem, item_id)
    if item is None or item.project_id != project_id:
        raise HTTPException(status_code=404, detail="Workspace item not found.")
    db.delete(item)
    db.commit()


def _parse_bibtex_entries(bibtex_text: str) -> list[dict[str, str]]:
    header_re = re.compile(r"@([A-Za-z]+)\s*\{\s*([^,\s]+)\s*,", re.MULTILINE)
    field_re = re.compile(r"([A-Za-z_][A-Za-z0-9_-]*)\s*=\s*(?:\{([^{}]*)\}|\"([^\"]*)\"|([0-9]+))")
    matches = list(header_re.finditer(bibtex_text))
    entries: list[dict[str, str]] = []
    for idx, m in enumerate(matches):
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(bibtex_text)
        body = bibtex_text[start:end]
        rec: dict[str, str] = {"entry_type": m.group(1).lower(), "cite_key": m.group(2).strip()}
        for fm in field_re.finditer(body):
            key = fm.group(1).lower()
            raw_val = fm.group(2) if fm.group(2) is not None else fm.group(3)
            if raw_val is None:
                raw_val = fm.group(4) or ""
            rec[key] = re.sub(r"\s+", " ", raw_val.strip())
        entries.append(rec)
    return entries


@router.post("/{project_id}/items/import-bibtex", status_code=status.HTTP_201_CREATED)
def import_bibtex_references(
    project_id: str,
    payload: BibtexImportRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Parse BibTeX citations offline and store them as structured literature_ref workspace items."""
    assert_project_role(db, project_id, user.id, "researcher")
    entries = _parse_bibtex_entries(payload.bibtex_text)
    if not entries:
        raise HTTPException(status_code=422, detail="No valid BibTeX @entry{key, ...} records found.")

    created: list[dict[str, Any]] = []
    for ent in entries:
        title = ent.get("title") or ent["cite_key"]
        author = ent.get("author", "")
        year = ent.get("year", "")
        doi = ent.get("doi", "")
        body_parts = [
            p
            for p in (
                f"Authors: {author}" if author else "",
                f"Year: {year}" if year else "",
                f"DOI: {doi}" if doi else "",
            )
            if p
        ]
        item = WorkspaceItem(
            project_id=project_id,
            item_type="literature_ref",
            title=title[:255],
            body_md=" | ".join(body_parts),
            status="open",
            structured_meta_json=ent,
            created_by=user.id,
        )
        db.add(item)
        db.flush()
        created.append(
            {
                "id": item.id,
                "project_id": item.project_id,
                "item_type": item.item_type,
                "title": item.title,
                "body_md": item.body_md,
                "status": item.status,
                "structured_meta_json": item.structured_meta_json,
                "version": item.version,
                "updated_at": item.updated_at.isoformat(),
            }
        )
    db.commit()
    return created


@router.post("/{project_id}/links", status_code=status.HTTP_201_CREATED)
def create_workspace_link(
    project_id: str,
    payload: WorkspaceLinkCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    assert_project_role(db, project_id, user.id, "researcher")
    link = WorkspaceLink(
        project_id=project_id,
        source_type=payload.source_type,
        source_id=payload.source_id,
        target_type=payload.target_type,
        target_id=payload.target_id,
        relation=payload.relation,
    )
    db.add(link)
    db.commit()
    db.refresh(link)
    return {
        "id": link.id,
        "source_type": link.source_type,
        "source_id": link.source_id,
        "target_type": link.target_type,
        "target_id": link.target_id,
        "relation": link.relation,
    }


@router.get("/{project_id}/graph")
def get_project_graph(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    assert_project_role(db, project_id, user.id, "viewer")
    items = db.scalars(select(WorkspaceItem).where(WorkspaceItem.project_id == project_id)).all()
    datasets = db.scalars(
        select(Dataset).where(Dataset.project_id == project_id).order_by(Dataset.created_at.desc())
    ).all()
    runs = db.scalars(
        select(WorkflowRun).where(WorkflowRun.project_id == project_id).order_by(WorkflowRun.created_at.desc())
    ).all()
    reports = db.scalars(
        select(Report).where(Report.project_id == project_id).order_by(Report.created_at.desc())
    ).all()
    links = db.scalars(select(WorkspaceLink).where(WorkspaceLink.project_id == project_id)).all()

    # Order runs & reports first and synthesize automatic Dataset -> Run -> Report lineage edges
    nodes = (
        [{"id": r.id, "kind": "workflow_run", "label": f"{r.plugin_key} [{r.status}]"} for r in runs]
        + [{"id": rp.id, "kind": "report", "label": rp.title} for rp in reports]
        + [{"id": d.id, "kind": "dataset", "label": f"{d.name} ({d.scientific_format})"} for d in datasets]
        + [{"id": i.id, "kind": i.item_type, "label": i.title} for i in items]
    )
    node_ids = {n["id"] for n in nodes}

    edges: list[dict[str, str]] = [
        {
            "id": lk.id,
            "source": lk.source_id,
            "target": lk.target_id,
            "relation": lk.relation,
        }
        for lk in links
    ]
    seen_pairs = {(e["source"], e["target"]) for e in edges}

    for run in runs:
        for inp in run.input_dataset_version_ids_json or []:
            ds_id = str(inp.get("dataset_id") or "")
            if ds_id and ds_id in node_ids and (ds_id, run.id) not in seen_pairs:
                seen_pairs.add((ds_id, run.id))
                edges.append(
                    {
                        "id": f"auto-used-{ds_id}-{run.id}",
                        "source": ds_id,
                        "target": run.id,
                        "relation": "used_input",
                    }
                )

    for rp in reports:
        rp_payload = rp.payload_json or {}
        for blk in rp_payload.get("blocks") or []:
            if not isinstance(blk, dict):
                continue
            for ref in blk.get("evidence_refs") or []:
                if not isinstance(ref, dict):
                    continue
                rid = str(ref.get("run_id") or "")
                if rid and rid in node_ids and (rid, rp.id) not in seen_pairs:
                    seen_pairs.add((rid, rp.id))
                    edges.append(
                        {
                            "id": f"auto-rep-{rid}-{rp.id}",
                            "source": rid,
                            "target": rp.id,
                            "relation": "cited_in_report",
                        }
                    )
        for mrun in rp_payload.get("methods_runs") or []:
            if not isinstance(mrun, dict):
                continue
            rid = str(mrun.get("run_id") or "")
            if rid and rid in node_ids and (rid, rp.id) not in seen_pairs:
                seen_pairs.add((rid, rp.id))
                edges.append(
                    {
                        "id": f"auto-rep-{rid}-{rp.id}",
                        "source": rid,
                        "target": rp.id,
                        "relation": "cited_in_report",
                    }
                )

    return {"nodes": nodes, "edges": edges}
