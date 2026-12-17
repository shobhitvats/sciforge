"""Workflow execution, SSE log streaming, run comparison, W3C PROV-O, and RO-Crate endpoints."""

from __future__ import annotations

import csv
import gzip
import io
import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import jsonschema
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core_provenance import build_prov_graph, build_workflow_run_rocrate_zip, verify_workflow_run_rocrate_zip
from packages.core_provenance.rocrate import ROCrateArtifact, ROCrateInput
from packages.core_reporting import build_run_notebook_ipynb
from packages.core_storage import ObjectStore
from packages.execution_sdk import PluginManifest, PluginRegistry

from ..auth import assert_project_role, get_current_user
from ..db import get_db
from ..dependencies import get_object_store, get_plugin_registry
from ..edition import effective_edition, enforce_run_quota
from ..models import (
    AuditLog,
    ComputeTarget,
    Dataset,
    DatasetVersion,
    JobQueue,
    Project,
    ProvenanceEdge,
    ProvenanceNode,
    RunStep,
    User,
    WorkflowRun,
)
from ..schemas import RunApprovalRequest, RunCreateRequest, RunSweepRequest

router = APIRouter(tags=["Workflow Runs & Provenance"])


def _serialize_run(run: WorkflowRun, steps: list[RunStep] | None = None) -> dict[str, Any]:
    return {
        "id": run.id,
        "project_id": run.project_id,
        "parent_run_id": run.parent_run_id,
        "plugin_key": run.plugin_key,
        "plugin_version": run.plugin_version,
        "adapter_key": run.adapter_key,
        "compute_target_id": run.compute_target_id,
        "status": run.status,
        "approval_status": run.approval_status,
        "params": run.params_json,
        "param_overrides": run.param_overrides_json,
        "inputs": run.input_dataset_version_ids_json,
        "output_dataset_version_ids": run.output_dataset_version_ids_json,
        "metrics": run.metrics_json,
        "container_digest": run.container_digest,
        "wall_time_ms": run.wall_time_ms,
        "exit_code": run.exit_code,
        "error_summary": run.error_summary,
        "ro_crate_blob_sha256": run.ro_crate_blob_sha256,
        "created_at": run.created_at.isoformat(),
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "steps": [
            {
                "id": s.id,
                "step_name": s.step_name,
                "status": s.status,
                "exit_code": s.exit_code,
                "duration_ms": s.duration_ms,
            }
            for s in (steps or [])
        ],
    }


def _resolve_inputs_and_target(
    db: Session,
    project_id: str,
    plugin: PluginManifest,
    inputs_map: dict[str, str],
    compute_target_id: str | None,
    requested_adapter: str | None,
) -> tuple[list[dict[str, Any]], str | None, str]:
    resolved_inputs: list[dict[str, Any]] = []
    for req_inp in plugin.inputs:
        dv_id = inputs_map.get(req_inp.name)
        if not dv_id:
            if req_inp.required:
                raise HTTPException(status_code=422, detail=f"Missing required input '{req_inp.name}'.")
            continue
        dv = db.get(DatasetVersion, dv_id)
        if dv is None:
            raise HTTPException(status_code=404, detail=f"DatasetVersion '{dv_id}' not found.")
        ds = db.get(Dataset, dv.dataset_id)
        if ds is None or ds.project_id != project_id:
            raise HTTPException(status_code=403, detail="Input dataset does not belong to this project.")
        if ds.scientific_format.lower() not in req_inp.formats:
            raise HTTPException(
                status_code=422,
                detail=f"Input '{req_inp.name}' expects {req_inp.formats}, got '{ds.scientific_format}'.",
            )
        resolved_inputs.append(
            {
                "input_name": req_inp.name,
                "dataset_id": ds.id,
                "dataset_version_id": dv.id,
                "filename": dv.original_filename,
                "sha256": dv.blob_sha256,
                "format": ds.scientific_format,
            }
        )

    target_id: str | None = None
    inferred_adapter = requested_adapter
    if compute_target_id:
        proj = db.get(Project, project_id)
        ct = db.get(ComputeTarget, compute_target_id)
        if proj is None or ct is None or ct.org_id != proj.org_id:
            raise HTTPException(status_code=404, detail="Compute target not found in project organization.")
        target_id = ct.id
        if not inferred_adapter:
            inferred_adapter = ct.target_type

    return resolved_inputs, target_id, (inferred_adapter or plugin.adapter)


@router.post("/api/v1/projects/{project_id}/runs", status_code=status.HTTP_202_ACCEPTED)
def create_run(
    project_id: str,
    payload: RunCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    registry: PluginRegistry = Depends(get_plugin_registry),
) -> dict[str, Any]:
    assert_project_role(db, project_id, user.id, "researcher")
    enforce_run_quota(db, project_id, additional_runs=1)

    try:
        plugin = registry.get(payload.plugin_key, payload.plugin_version)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        effective_params, overrides = registry.resolve_and_validate_params(plugin, payload.parameters)
    except jsonschema.ValidationError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid parameters: {exc.message}") from exc

    resolved_inputs, target_id, adapter_key = _resolve_inputs_and_target(
        db,
        project_id,
        plugin,
        payload.inputs,
        payload.compute_target_id,
        payload.adapter_key,
    )
    run = WorkflowRun(
        project_id=project_id,
        plugin_key=plugin.key,
        plugin_version=plugin.version,
        adapter_key=adapter_key,
        compute_target_id=target_id,
        status="queued",
        params_json=effective_params,
        param_overrides_json=overrides,
        input_dataset_version_ids_json=resolved_inputs,
        container_digest=plugin.image,
        created_by=user.id,
    )
    db.add(run)
    db.flush()
    db.add(JobQueue(run_id=run.id, status="pending"))
    db.commit()
    db.refresh(run)
    return _serialize_run(run)


@router.post("/api/v1/projects/{project_id}/runs/sweep", status_code=status.HTTP_202_ACCEPTED)
def create_run_sweep(
    project_id: str,
    payload: RunSweepRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    registry: PluginRegistry = Depends(get_plugin_registry),
) -> dict[str, Any]:
    """Queue N synchronized parameter-sweep workflow runs against the same validated dataset."""
    assert_project_role(db, project_id, user.id, "researcher")
    enforce_run_quota(db, project_id, additional_runs=len(payload.sweep_values))

    try:
        plugin = registry.get(payload.plugin_key, payload.plugin_version)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    resolved_inputs, target_id, adapter_key = _resolve_inputs_and_target(
        db,
        project_id,
        plugin,
        payload.inputs,
        payload.compute_target_id,
        payload.adapter_key,
    )

    sweep_group_id = uuid.uuid4().hex[:12]
    created_runs: list[WorkflowRun] = []
    for val in payload.sweep_values:
        candidate_params = {**payload.base_parameters, payload.sweep_param: val}
        try:
            effective_params, overrides = registry.resolve_and_validate_params(plugin, candidate_params)
        except jsonschema.ValidationError as exc:
            raise HTTPException(status_code=422, detail=f"Invalid sweep value '{val}': {exc.message}") from exc

        run = WorkflowRun(
            project_id=project_id,
            plugin_key=plugin.key,
            plugin_version=plugin.version,
            adapter_key=adapter_key,
            compute_target_id=target_id,
            status="queued",
            params_json=effective_params,
            param_overrides_json={
                **overrides,
                "_sweep_group_id": sweep_group_id,
                "_sweep_param": payload.sweep_param,
                "_sweep_value": val,
            },
            input_dataset_version_ids_json=resolved_inputs,
            container_digest=plugin.image,
            created_by=user.id,
        )
        db.add(run)
        db.flush()
        db.add(JobQueue(run_id=run.id, status="pending"))
        created_runs.append(run)

    db.commit()
    for run in created_runs:
        db.refresh(run)

    return {
        "sweep_group_id": sweep_group_id,
        "sweep_param": payload.sweep_param,
        "runs": [_serialize_run(r) for r in created_runs],
    }


@router.post("/api/v1/runs/{run_id}/approval")
def set_run_approval(
    run_id: str,
    payload: RunApprovalRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Review and approve/reject a completed or queued workflow run (Enterprise maintainer+ only)."""
    if effective_edition() == "oss":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Team run approval workflows require SciPlatform Enterprise.",
        )
    run = db.get(WorkflowRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    assert_project_role(db, run.project_id, user.id, "maintainer")

    prev = run.approval_status
    run.approval_status = payload.approval_status
    proj = db.get(Project, run.project_id)
    if proj is not None:
        db.add(
            AuditLog(
                org_id=proj.org_id,
                actor_user_id=user.id,
                action="run.approval_updated",
                resource_type="workflow_run",
                resource_id=run.id,
                metadata_json={
                    "previous_status": prev,
                    "approval_status": payload.approval_status,
                    "note": payload.note,
                },
            )
        )
    db.commit()
    db.refresh(run)
    return _serialize_run(run)


@router.get("/api/v1/projects/{project_id}/runs")
def list_project_runs(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    assert_project_role(db, project_id, user.id, "viewer")
    runs = db.scalars(
        select(WorkflowRun).where(WorkflowRun.project_id == project_id).order_by(WorkflowRun.created_at.desc())
    ).all()
    return [_serialize_run(r) for r in runs]


@router.get("/api/v1/runs/compare")
def compare_runs(
    run_a: str = Query(...),
    run_b: str = Query(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ra = db.get(WorkflowRun, run_a)
    rb = db.get(WorkflowRun, run_b)
    if ra is None or rb is None:
        raise HTTPException(status_code=404, detail="One or both runs not found.")
    assert_project_role(db, ra.project_id, user.id, "viewer")
    assert_project_role(db, rb.project_id, user.id, "viewer")

    all_pkeys = sorted(set(ra.params_json) | set(rb.params_json))
    param_diff = {
        k: {"run_a": ra.params_json.get(k), "run_b": rb.params_json.get(k)}
        for k in all_pkeys
        if ra.params_json.get(k) != rb.params_json.get(k)
    }

    all_mkeys = sorted(set(ra.metrics_json) | set(rb.metrics_json))
    metric_diff: dict[str, dict[str, Any]] = {}
    for k in all_mkeys:
        va = ra.metrics_json.get(k)
        vb = rb.metrics_json.get(k)
        delta = None
        if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
            delta = round(float(vb) - float(va), 4)
        metric_diff[k] = {"run_a": va, "run_b": vb, "delta": delta}

    return {
        "run_a": {"id": ra.id, "plugin": f"{ra.plugin_key}@{ra.plugin_version}", "status": ra.status},
        "run_b": {"id": rb.id, "plugin": f"{rb.plugin_key}@{rb.plugin_version}", "status": rb.status},
        "parameter_diff": param_diff,
        "metric_diff": metric_diff,
    }


@router.get("/api/v1/runs/{run_id}")
def get_run(
    run_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    run = db.get(WorkflowRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    assert_project_role(db, run.project_id, user.id, "viewer")
    steps = list(db.scalars(select(RunStep).where(RunStep.run_id == run_id)).all())
    data = _serialize_run(run, steps)
    data["stdout"] = run.stdout_text
    data["stderr"] = run.stderr_text
    return data


@router.get("/api/v1/runs/{run_id}/logs/stream")
def stream_run_logs(
    run_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    run = db.get(WorkflowRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    assert_project_role(db, run.project_id, user.id, "viewer")

    def event_stream() -> Iterator[str]:
        payload = json.dumps(
            {"status": run.status, "stdout": run.stdout_text, "stderr": run.stderr_text}
        )
        yield f"event: log\ndata: {payload}\n\n"
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/api/v1/runs/{run_id}/cancel")
def cancel_run(
    run_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    run = db.get(WorkflowRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    assert_project_role(db, run.project_id, user.id, "researcher")
    if run.status in {"succeeded", "failed", "canceled"}:
        return _serialize_run(run)
    run.status = "canceled"
    run.completed_at = datetime.now(UTC)
    run.error_summary = "Canceled by user."
    jq = db.scalars(select(JobQueue).where(JobQueue.run_id == run.id)).first()
    if jq is not None and jq.status in {"pending", "locked"}:
        jq.status = "done"
    db.commit()
    db.refresh(run)
    return _serialize_run(run)


@router.post("/api/v1/runs/{run_id}/retry", status_code=status.HTTP_202_ACCEPTED)
def retry_run(
    run_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    parent = db.get(WorkflowRun, run_id)
    if parent is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    assert_project_role(db, parent.project_id, user.id, "researcher")

    child = WorkflowRun(
        project_id=parent.project_id,
        workflow_def_id=parent.workflow_def_id,
        parent_run_id=parent.id,
        plugin_key=parent.plugin_key,
        plugin_version=parent.plugin_version,
        adapter_key=parent.adapter_key,
        status="queued",
        params_json=parent.params_json,
        param_overrides_json=parent.param_overrides_json,
        input_dataset_version_ids_json=parent.input_dataset_version_ids_json,
        container_digest=parent.container_digest,
        created_by=user.id,
    )
    db.add(child)
    db.flush()
    db.add(JobQueue(run_id=child.id, status="pending"))
    db.commit()
    db.refresh(child)
    return _serialize_run(child)


@router.get("/api/v1/runs/{run_id}/provenance")
def get_run_provenance(
    run_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    run = db.get(WorkflowRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    assert_project_role(db, run.project_id, user.id, "viewer")

    nodes = db.scalars(select(ProvenanceNode).where(ProvenanceNode.run_id == run_id)).all()
    edges = db.scalars(select(ProvenanceEdge).where(ProvenanceEdge.run_id == run_id)).all()
    if nodes:
        return {
            "@context": {
                "prov": "http://www.w3.org/ns/prov#",
                "sci": "https://sciplatform.io/ns/prov#",
            },
            "nodes": [{"id": n.prov_uri, "type": n.prov_class, **n.attributes_json} for n in nodes],
            "edges": [
                {"subject": e.subject_uri, "predicate": e.predicate, "object": e.object_uri}
                for e in edges
            ],
        }
    creator = db.get(User, run.created_by)
    graph = build_prov_graph(
        run_id=run.id,
        project_id=run.project_id,
        plugin_key=run.plugin_key,
        plugin_version=run.plugin_version,
        actor_email=creator.email if creator else "unknown@local",
        started_at=run.started_at.isoformat() if run.started_at else None,
        completed_at=run.completed_at.isoformat() if run.completed_at else None,
        params=run.params_json,
        inputs=run.input_dataset_version_ids_json,
        outputs=[],
        parent_run_id=run.parent_run_id,
    )
    return graph.to_jsonld()


@router.get("/api/v1/runs/{run_id}/ro-crate")
def download_run_rocrate(
    run_id: str,
    mode: str = Query(default="full", pattern="^(metadata|full)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: ObjectStore = Depends(get_object_store),
    registry: PluginRegistry = Depends(get_plugin_registry),
) -> Response:
    run = db.get(WorkflowRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    assert_project_role(db, run.project_id, user.id, "viewer")

    if mode == "full" and run.ro_crate_blob_sha256 and store.exists(run.ro_crate_blob_sha256):
        zip_bytes = store.get_bytes(run.ro_crate_blob_sha256)
    else:
        proj = db.get(Project, run.project_id)
        creator = db.get(User, run.created_by)
        plugin_name = run.plugin_key
        try:
            plugin_name = registry.get(run.plugin_key, run.plugin_version).name
        except KeyError:
            pass

        in_arts = [
            ROCrateArtifact(
                filename=inp["filename"],
                sha256=inp["sha256"],
                byte_size=len(store.get_bytes(inp["sha256"])) if mode == "full" and store.exists(inp["sha256"]) else 0,
                media_format=inp.get("format", "unknown"),
                role="input",
                content_bytes=(
                    store.get_bytes(inp["sha256"]) if mode == "full" and store.exists(inp["sha256"]) else None
                ),
            )
            for inp in run.input_dataset_version_ids_json
        ]
        out_arts: list[ROCrateArtifact] = []
        for dv_id in run.output_dataset_version_ids_json:
            dv = db.get(DatasetVersion, dv_id)
            if dv is None:
                continue
            ds = db.get(Dataset, dv.dataset_id)
            raw = store.get_bytes(dv.blob_sha256) if mode == "full" and store.exists(dv.blob_sha256) else None
            out_arts.append(
                ROCrateArtifact(
                    filename=dv.original_filename,
                    sha256=dv.blob_sha256,
                    byte_size=len(raw) if raw is not None else 0,
                    media_format=ds.scientific_format if ds else "unknown",
                    role="output",
                    content_bytes=raw,
                )
            )
        crate = ROCrateInput(
            run_id=run.id,
            project_title=proj.title if proj else run.project_id,
            plugin_key=run.plugin_key,
            plugin_name=plugin_name,
            plugin_version=run.plugin_version,
            container_digest=run.container_digest or "local-pinned",
            actor_name=creator.full_name if creator else "Researcher",
            actor_email=creator.email if creator else "researcher@local",
            started_at=run.started_at.isoformat() if run.started_at else run.created_at.isoformat(),
            completed_at=run.completed_at.isoformat() if run.completed_at else run.created_at.isoformat(),
            status=run.status,
            params=run.params_json,
            param_overrides=run.param_overrides_json,
            inputs=in_arts,
            outputs=out_arts,
            stdout_text=run.stdout_text,
            stderr_text=run.stderr_text,
        )
        zip_bytes = build_workflow_run_rocrate_zip(crate, mode=mode)

    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="ro-crate-{run.id[:8]}.zip"'},
    )


@router.get("/api/v1/runs/{run_id}/artifacts")
def get_run_artifacts(
    run_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: ObjectStore = Depends(get_object_store),
) -> dict[str, Any]:
    """Return structured Plotly specs, CSV table previews, and PDB/mmCIF coordinate payloads for a run."""
    run = db.get(WorkflowRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    assert_project_role(db, run.project_id, user.id, "viewer")

    inputs_out: list[dict[str, Any]] = []
    for inp in run.input_dataset_version_ids_json:
        sha = str(inp.get("sha256", ""))
        fmt = str(inp.get("format", "unknown")).lower()
        filename = str(inp.get("filename", "input"))
        structure_text: str | None = None
        if fmt in {"pdb", "mmcif"} and sha and store.exists(sha):
            raw = store.get_bytes(sha)
            if len(raw) <= 2_000_000:
                if filename.lower().endswith(".gz"):
                    raw = gzip.decompress(raw)
                structure_text = raw.decode("utf-8", errors="replace")
        inputs_out.append(
            {
                "input_name": inp.get("input_name"),
                "dataset_version_id": inp.get("dataset_version_id"),
                "filename": filename,
                "format": fmt,
                "sha256": sha,
                "structure_text": structure_text,
            }
        )

    outputs_out: list[dict[str, Any]] = []
    for dv_id in run.output_dataset_version_ids_json:
        dv = db.get(DatasetVersion, dv_id)
        if dv is None:
            continue
        ds = db.get(Dataset, dv.dataset_id)
        fmt = (ds.scientific_format if ds else "unknown").lower()
        role_hint = str(dv.summary_stats_json.get("role", "artifact"))
        plotly_spec: dict[str, Any] | None = None
        table_preview: dict[str, Any] | None = None

        if store.exists(dv.blob_sha256):
            raw = store.get_bytes(dv.blob_sha256)
            if dv.original_filename.endswith(".plotly.json") and len(raw) <= 2_000_000:
                try:
                    parsed = json.loads(raw.decode("utf-8"))
                    if isinstance(parsed, dict) and "data" in parsed:
                        plotly_spec = parsed
                except json.JSONDecodeError:
                    plotly_spec = None
            elif fmt == "csv" or dv.original_filename.endswith(".csv"):
                text = raw[:512_000].decode("utf-8", errors="replace")
                reader = csv.reader(io.StringIO(text))
                headers = next(reader, [])
                rows = [row for _, row in zip(range(50), reader, strict=False)]
                table_preview = {"headers": headers, "rows": rows}

        outputs_out.append(
            {
                "dataset_version_id": dv.id,
                "filename": dv.original_filename,
                "format": fmt,
                "sha256": dv.blob_sha256,
                "role_hint": role_hint,
                "plotly_spec": plotly_spec,
                "table_preview": table_preview,
            }
        )

    return {"run_id": run.id, "plugin_key": run.plugin_key, "inputs": inputs_out, "outputs": outputs_out}


@router.get("/api/v1/runs/{run_id}/notebook")
def export_run_notebook(
    run_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Export a reproducible nbformat v4 Jupyter notebook bound to run provenance and SHA-256s."""
    run = db.get(WorkflowRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    assert_project_role(db, run.project_id, user.id, "viewer")

    proj = db.get(Project, run.project_id)
    outputs_meta: list[dict[str, Any]] = []
    for dv_id in run.output_dataset_version_ids_json:
        dv = db.get(DatasetVersion, dv_id)
        if dv is None:
            continue
        ds = db.get(Dataset, dv.dataset_id)
        outputs_meta.append(
            {
                "filename": dv.original_filename,
                "sha256": dv.blob_sha256,
                "format": ds.scientific_format if ds else "unknown",
                "role": dv.summary_stats_json.get("role", "artifact"),
            }
        )

    nb = build_run_notebook_ipynb(
        run_id=run.id,
        project_id=run.project_id,
        project_title=proj.title if proj else run.project_id,
        plugin_key=run.plugin_key,
        plugin_version=run.plugin_version,
        adapter_key=run.adapter_key,
        container_digest=run.container_digest,
        status=run.status,
        approval_status=run.approval_status,
        wall_time_ms=run.wall_time_ms,
        params=run.params_json,
        inputs=run.input_dataset_version_ids_json,
        outputs=outputs_meta,
        metrics=run.metrics_json,
    )
    return Response(
        content=json.dumps(nb, indent=2),
        media_type="application/x-ipynb+json",
        headers={"Content-Disposition": f'attachment; filename="run-{run.id[:8]}.ipynb"'},
    )


def _domain_bibtex_entries(plugin_key: str) -> str:
    entries = [
        "@software{sciplatform2026,\n"
        "  title = {SciPlatform: Project-Centric Reproducible Scientific Computing Workbench},\n"
        "  year = {2026},\n"
        "  note = {Workflow Run RO-Crate 1.1 and W3C PROV-O provenance engine}\n"
        "}"
    ]
    if plugin_key.startswith("compbio."):
        entries.append(
            "@article{cock2009biopython,\n"
            "  author = {Cock, Peter J. A. and Antao, Tiago and Chang, Jeffery T. and others},\n"
            "  title = {Biopython: freely available Python tools for computational molecular "
            "biology and bioinformatics},\n"
            "  journal = {Bioinformatics},\n"
            "  year = {2009},\n"
            "  volume = {25},\n"
            "  pages = {1422--1423}\n"
            "}"
        )
    if "nf_seq_pipeline" in plugin_key:
        entries.append(
            "@article{ditommaso2017nextflow,\n"
            "  author = {Di Tommaso, Paolo and Chatzou, Maria and Floden, Evan W. and "
            "Barja, Pablo Prieto and Palumbo, Emilio and Notredame, Cedric},\n"
            "  title = {Nextflow enables reproducible computational workflows},\n"
            "  journal = {Nature Biotechnology},\n"
            "  year = {2017},\n"
            "  volume = {35},\n"
            "  pages = {316--319}\n"
            "}"
        )
    if plugin_key.startswith("chem."):
        entries.append(
            "@software{landrum2024rdkit,\n"
            "  author = {Landrum, Greg},\n"
            "  title = {RDKit: Open-source cheminformatics},\n"
            "  url = {https://www.rdkit.org},\n"
            "  year = {2024}\n"
            "}"
        )
    if plugin_key.startswith("physics.") or plugin_key.startswith("materials."):
        entries.append(
            "@article{virtanen2020scipy,\n"
            "  author = {Virtanen, Pauli and Gommers, Ralf and Oliphant, Travis E. and others},\n"
            "  title = {SciPy 1.0: fundamental algorithms for scientific computing in Python},\n"
            "  journal = {Nature Methods},\n"
            "  year = {2020},\n"
            "  volume = {17},\n"
            "  pages = {261--272}\n"
            "}"
        )
    if plugin_key.startswith("datascience."):
        entries.append(
            "@article{pedregosa2011scikitlearn,\n"
            "  author = {Pedregosa, Fabian and Varoquaux, Gael and Gramfort, Alexandre and others},\n"
            "  title = {Scikit-learn: Machine Learning in Python},\n"
            "  journal = {Journal of Machine Learning Research},\n"
            "  year = {2011},\n"
            "  volume = {12},\n"
            "  pages = {2825--2830}\n"
            "}"
        )
    return "\n\n".join(entries)


@router.get("/api/v1/runs/{run_id}/methods-draft")
def get_run_methods_draft(
    run_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    registry: PluginRegistry = Depends(get_plugin_registry),
) -> dict[str, Any]:
    """Generate publication-ready Methods prose (Markdown & LaTeX) plus verified BibTeX citations."""
    run = db.get(WorkflowRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    assert_project_role(db, run.project_id, user.id, "viewer")

    plugin_name = run.plugin_key
    vlevel = 3
    try:
        manifest = registry.get(run.plugin_key, run.plugin_version)
        plugin_name = manifest.name
        vlevel = manifest.validation_level
    except KeyError:
        pass

    inputs_desc = (
        "; ".join(
            f"`{inp.get('filename')}` (`{str(inp.get('format', '')).upper()}`, "
            f"SHA-256 `{str(inp.get('sha256', ''))[:16]}...`)"
            for inp in (run.input_dataset_version_ids_json or [])
        )
        or "validated reference fixture"
    )
    clean_params = {k: v for k, v in (run.params_json or {}).items() if not str(k).startswith("_")}
    params_str = ", ".join(f"{k}={json.dumps(v)}" for k, v in sorted(clean_params.items())) or "default settings"
    metrics_items = [
        f"{k}: {v}"
        for k, v in list((run.metrics_json or {}).items())[:8]
        if not isinstance(v, (dict, list))
    ]
    metrics_str = "; ".join(metrics_items) or "completed execution metrics recorded in provenance archive"
    rocrate_note = (
        f"sealed as a Workflow Run RO-Crate 1.1 archive (SHA-256 `{run.ro_crate_blob_sha256}`)"
        if run.ro_crate_blob_sha256
        else "recorded with full parameter and checksum lineage"
    )

    methods_md = (
        f"### Computational Methods & Reproducibility\n\n"
        f"Analysis was performed using the **{plugin_name}** workflow engine "
        f"(`{run.plugin_key}` v{run.plugin_version}, Validation Level {vlevel}, adapter `{run.adapter_key}`, "
        f"container digest `{run.container_digest}`) inside SciPlatform. "
        f"Input data ({inputs_desc}) were checksum-verified prior to execution with parameters `{params_str}`. "
        f"Execution completed with status `{run.status}` in {run.wall_time_ms or 0} ms, yielding key summary outputs: "
        f"{metrics_str}. Complete execution artifacts, logs, and W3C PROV-O lineage were {rocrate_note}."
    )

    safe_tex = lambda val: str(val).replace("_", "\\_").replace("%", "\\%")  # noqa: E731
    methods_latex = (
        "\\subsection*{Computational Methods and Reproducibility}\n"
        f"Calculations were executed with \\textbf{{{safe_tex(plugin_name)}}} "
        f"(\\texttt{{{safe_tex(run.plugin_key)}}} v{safe_tex(run.plugin_version)}, Validation Level {vlevel}) "
        f"using adapter \\texttt{{{safe_tex(run.adapter_key)}}}. "
        f"Input files ({safe_tex(inputs_desc.replace('`', ''))}) were validated via SHA-256 checksums and processed "
        f"with configuration \\texttt{{{safe_tex(params_str)}}}. Run status was \\texttt{{{safe_tex(run.status)}}} "
        f"({run.wall_time_ms or 0} ms), producing summary metrics: {safe_tex(metrics_str)}. "
        f"All inputs, software versions, logs, and outputs were packaged in a Workflow Run RO-Crate 1.1 archive "
        f"(SHA-256 \\texttt{{{safe_tex(run.ro_crate_blob_sha256 or 'pending')}}}) with W3C PROV-O provenance."
    )

    return {
        "run_id": run.id,
        "plugin_key": run.plugin_key,
        "validation_level": vlevel,
        "ro_crate_sha256": run.ro_crate_blob_sha256,
        "methods_markdown": methods_md,
        "methods_latex": methods_latex,
        "bibtex": _domain_bibtex_entries(run.plugin_key),
    }


@router.post("/api/v1/provenance/verify-crate")
async def verify_uploaded_rocrate(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Independently verify any Workflow Run RO-Crate .zip archive against embedded SHA256SUMS and JSON-LD."""
    _ = user
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=422, detail="Uploaded RO-Crate archive is empty.")
    if len(raw) > 50 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="RO-Crate archive exceeds 50 MB verifier limit.")

    result = verify_workflow_run_rocrate_zip(raw)
    summary = (
        f"Cryptographically verified RO-Crate for run '{result.run_id}' ({result.verified_files} checksummed files)."
        if result.is_valid
        else f"Integrity verification failed ({len(result.errors)} error(s) detected)."
    )
    return {
        "is_valid": result.is_valid,
        "run_id": result.run_id,
        "verified_files": result.verified_files,
        "errors": result.errors,
        "certificate_summary": summary,
    }
