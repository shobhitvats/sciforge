"""Evidence-bound scientific reporting and multi-format export endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core_reporting import ReportBlock, ReportPayload, compile_report, export_report
from packages.core_reporting.compiler import EvidenceRef

from ..auth import assert_project_role, get_current_user
from ..db import get_db
from ..models import Dataset, DatasetVersion, Project, Report, User, WorkflowRun
from ..schemas import ReportCreateRequest

router = APIRouter(tags=["Reports"])


@router.post("/api/v1/projects/{project_id}/reports", status_code=status.HTTP_201_CREATED)
def create_report(
    project_id: str,
    payload: ReportCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    assert_project_role(db, project_id, user.id, "researcher")
    proj = db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=404, detail="Project not found.")

    runs_data: list[dict[str, Any]] = []
    for rid in payload.run_ids:
        run = db.get(WorkflowRun, rid)
        if run is None or run.project_id != project_id:
            raise HTTPException(status_code=404, detail=f"Run '{rid}' not found in project.")
        outputs_info: list[dict[str, Any]] = []
        for dv_id in run.output_dataset_version_ids_json:
            dv = db.get(DatasetVersion, dv_id)
            if dv:
                ds = db.get(Dataset, dv.dataset_id)
                outputs_info.append(
                    {
                        "filename": dv.original_filename,
                        "sha256": dv.blob_sha256,
                        "format": ds.scientific_format if ds else "unknown",
                    }
                )
        runs_data.append(
            {
                "run_id": run.id,
                "plugin_key": run.plugin_key,
                "plugin_version": run.plugin_version,
                "container_digest": run.container_digest,
                "params": run.params_json,
                "inputs": run.input_dataset_version_ids_json,
                "outputs": outputs_info,
                "metrics": run.metrics_json,
            }
        )

    rep = Report(project_id=project_id, title=payload.title, payload_json={}, created_by=user.id)
    db.add(rep)
    db.flush()

    compiled = compile_report(
        report_id=rep.id,
        project_title=proj.title,
        title=payload.title,
        generated_at=datetime.now(UTC).isoformat(),
        runs_data=runs_data,
        narrative_notes=payload.narrative_notes,
    )
    rep.payload_json = {
        "report_id": compiled.report_id,
        "project_title": compiled.project_title,
        "title": compiled.title,
        "generated_at": compiled.generated_at,
        "methods_runs": compiled.methods_runs,
        "blocks": [
            {
                "title": b.title,
                "origin": b.origin,
                "body": b.body,
                "metrics": b.metrics,
                "evidence_refs": [
                    {"run_id": e.run_id, "dataset_sha256": e.dataset_sha256, "label": e.label}
                    for e in b.evidence_refs
                ],
            }
            for b in compiled.blocks
        ],
    }
    db.commit()
    db.refresh(rep)
    return {"id": rep.id, "project_id": rep.project_id, **rep.payload_json}


@router.get("/api/v1/projects/{project_id}/reports")
def list_reports(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    assert_project_role(db, project_id, user.id, "viewer")
    reps = db.scalars(
        select(Report).where(Report.project_id == project_id).order_by(Report.created_at.desc())
    ).all()
    return [
        {"id": r.id, "title": r.title, "created_at": r.created_at.isoformat(), **r.payload_json}
        for r in reps
    ]


@router.get("/api/v1/reports/{report_id}/export")
def export_report_endpoint(
    report_id: str,
    format: str = Query(default="html", pattern="^(html|latex|tex|csv|json|docx|pdf|xlsx)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    rep = db.get(Report, report_id)
    if rep is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    assert_project_role(db, rep.project_id, user.id, "viewer")

    raw = rep.payload_json
    payload = ReportPayload(
        report_id=str(raw.get("report_id", rep.id)),
        project_title=str(raw.get("project_title", "")),
        title=str(raw.get("title", rep.title)),
        generated_at=str(raw.get("generated_at", rep.created_at.isoformat())),
        methods_runs=list(raw.get("methods_runs", [])),
        blocks=[
            ReportBlock(
                title=b["title"],
                origin=b["origin"],
                body=b["body"],
                metrics=b.get("metrics", {}),
                evidence_refs=[
                    EvidenceRef(
                        run_id=e["run_id"],
                        dataset_sha256=e.get("dataset_sha256"),
                        label=e.get("label", ""),
                    )
                    for e in b.get("evidence_refs", [])
                ],
            )
            for b in raw.get("blocks", [])
        ],
    )
    content, media_type, ext = export_report(payload, format)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="report-{rep.id[:8]}.{ext}"'},
    )
