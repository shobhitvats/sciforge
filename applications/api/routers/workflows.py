"""Saved reusable workflow template definitions and portable JSON/YAML export."""

from __future__ import annotations

import json
from typing import Any

import jsonschema
import yaml
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.execution_sdk import PluginRegistry, list_universal_workflows, search_federated_workflows

from ..auth import assert_project_role, get_current_user
from ..db import get_db
from ..dependencies import get_plugin_registry
from ..models import User, WorkflowDefinition
from ..schemas import HubWorkflowImportRequest, WorkflowTemplateCreate

router = APIRouter(tags=["Workflow Templates"])


def _serialize_workflow_template(w: WorkflowDefinition) -> dict[str, Any]:
    raw_params = dict(w.default_params_json or {})
    steps = raw_params.pop("_steps", None)
    hub_source = raw_params.pop("_hub_source", None)
    hub_url = raw_params.pop("_hub_url", None)
    descriptor_type = raw_params.pop("_descriptor_type", None)
    return {
        "id": w.id,
        "project_id": w.project_id,
        "name": w.name,
        "engine": w.engine,
        "plugin_key": w.plugin_key,
        "plugin_version": w.plugin_version,
        "default_params": raw_params,
        "steps": steps if isinstance(steps, list) else [],
        "hub_source": hub_source,
        "hub_url": hub_url,
        "descriptor_type": descriptor_type,
        "version_num": w.version_num,
        "created_at": w.created_at.isoformat(),
    }


@router.get("/api/v1/workflows/hub/search")
def search_global_workflow_hub(
    q: str = Query(default=""),
    source: str = Query(
        default="all",
        pattern="^(all|local|github|nf-core|workflowhub|dockstore|biotools|openml|zenodo)$",
    ),
    domain: str = Query(default="all"),
    limit: int = Query(default=30, ge=1, le=60),
    page: int = Query(default=1, ge=1, le=50),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Federated search across 60 built-in ready workflows + 150,000+ global open-science workflows."""
    _ = user
    return search_federated_workflows(query=q, source=source, domain=domain, limit=limit, page=page)


@router.post("/api/v1/projects/{project_id}/workflows/import-hub", status_code=status.HTTP_201_CREATED)
def import_hub_workflow(
    project_id: str,
    payload: HubWorkflowImportRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    registry: PluginRegistry = Depends(get_plugin_registry),
) -> dict[str, Any]:
    """Import an external workflow from nf-core, WorkflowHub, Dockstore, or bio.tools into editable project tools."""
    assert_project_role(db, project_id, user.id, "researcher")
    target_key = payload.mapped_plugin_key or "compbio.nf_seq_pipeline"
    try:
        plugin = registry.get(target_key)
    except KeyError:
        plugin = registry.get("compbio.nf_seq_pipeline")

    effective_params, _ = registry.resolve_and_validate_params(plugin, {})
    stored_params: dict[str, Any] = dict(effective_params)
    if payload.steps_json:
        stored_params["_steps"] = payload.steps_json
    stored_params["_hub_source"] = payload.source
    stored_params["_hub_url"] = payload.source_url
    stored_params["_descriptor_type"] = payload.descriptor_type

    existing = db.scalars(
        select(WorkflowDefinition).where(
            WorkflowDefinition.project_id == project_id,
            WorkflowDefinition.name == payload.name,
        )
    ).all()
    next_ver = max((w.version_num for w in existing), default=0) + 1

    wf = WorkflowDefinition(
        project_id=project_id,
        name=payload.name,
        engine=plugin.adapter,
        plugin_key=plugin.key,
        plugin_version=plugin.version,
        default_params_json=stored_params,
        version_num=next_ver,
    )
    db.add(wf)
    db.commit()
    db.refresh(wf)
    return _serialize_workflow_template(wf)


@router.get("/api/v1/workflows/catalog")
def get_universal_workflow_catalog(
    domain: str | None = Query(default=None),
    search: str | None = Query(default=None),
    category: str | None = Query(default=None),
    user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """List verified, universally accepted multi-step editable workflow blueprints across all domains."""
    _ = user
    return list_universal_workflows(domain=domain, search=search, category=category)


@router.post("/api/v1/projects/{project_id}/workflows", status_code=status.HTTP_201_CREATED)
def create_workflow_template(
    project_id: str,
    payload: WorkflowTemplateCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    registry: PluginRegistry = Depends(get_plugin_registry),
) -> dict[str, Any]:
    """Save a validated, versioned workflow parameter template for project reuse."""
    assert_project_role(db, project_id, user.id, "researcher")
    try:
        plugin = registry.get(payload.plugin_key, payload.plugin_version)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        effective_params, _ = registry.resolve_and_validate_params(plugin, payload.default_params_json)
    except jsonschema.ValidationError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid template parameters: {exc.message}") from exc

    existing = db.scalars(
        select(WorkflowDefinition).where(
            WorkflowDefinition.project_id == project_id,
            WorkflowDefinition.name == payload.name,
        )
    ).all()
    next_ver = max((w.version_num for w in existing), default=0) + 1

    stored_params = dict(effective_params)
    if payload.steps_json:
        stored_params["_steps"] = payload.steps_json

    wf = WorkflowDefinition(
        project_id=project_id,
        name=payload.name,
        engine=plugin.adapter,
        plugin_key=plugin.key,
        plugin_version=plugin.version,
        default_params_json=stored_params,
        version_num=next_ver,
    )
    db.add(wf)
    db.commit()
    db.refresh(wf)
    return _serialize_workflow_template(wf)


@router.get("/api/v1/projects/{project_id}/workflows")
def list_workflow_templates(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List saved reusable workflow templates in a project."""
    assert_project_role(db, project_id, user.id, "viewer")
    rows = db.scalars(
        select(WorkflowDefinition)
        .where(WorkflowDefinition.project_id == project_id)
        .order_by(WorkflowDefinition.created_at.desc())
    ).all()
    return [_serialize_workflow_template(w) for w in rows]


@router.get("/api/v1/workflows/{workflow_id}/export")
def export_workflow_template(
    workflow_id: str,
    format: str = Query(default="yaml", pattern="^(yaml|json)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Export a saved workflow template definition in portable YAML or JSON format."""
    wf = db.get(WorkflowDefinition, workflow_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="Workflow template not found.")
    assert_project_role(db, wf.project_id, user.id, "viewer")

    raw_params = dict(wf.default_params_json or {})
    steps = raw_params.pop("_steps", None)
    hub_source = raw_params.pop("_hub_source", None)
    hub_url = raw_params.pop("_hub_url", None)
    descriptor_type = raw_params.pop("_descriptor_type", None)
    doc: dict[str, Any] = {
        "apiVersion": "sciplatform.io/v1alpha1",
        "kind": "WorkflowTemplate",
        "metadata": {
            "id": wf.id,
            "name": wf.name,
            "version_num": wf.version_num,
        },
        "spec": {
            "engine": wf.engine,
            "plugin_key": wf.plugin_key,
            "plugin_version": wf.plugin_version,
            "parameters": raw_params,
        },
    }
    if hub_source:
        doc["metadata"]["hub_source"] = hub_source
        doc["metadata"]["hub_url"] = hub_url
        doc["metadata"]["descriptor_type"] = descriptor_type
    if isinstance(steps, list) and steps:
        doc["spec"]["steps"] = steps
    if format == "json":
        return Response(
            content=json.dumps(doc, indent=2, sort_keys=True).encode("utf-8"),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="workflow-{wf.id[:8]}.json"'},
        )
    return Response(
        content=yaml.safe_dump(doc, sort_keys=False).encode("utf-8"),
        media_type="application/x-yaml",
        headers={"Content-Disposition": f'attachment; filename="workflow-{wf.id[:8]}.yaml"'},
    )


@router.delete("/api/v1/projects/{project_id}/workflows/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workflow_template(
    project_id: str,
    workflow_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a saved workflow template belonging to this project (researcher+ role)."""
    assert_project_role(db, project_id, user.id, "researcher")
    wf = db.get(WorkflowDefinition, workflow_id)
    if wf is None or wf.project_id != project_id:
        raise HTTPException(status_code=404, detail="Workflow template not found.")
    db.delete(wf)
    db.commit()
