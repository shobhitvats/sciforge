"""Evidence-grounded optional AI reproducibility audit & interpretation endpoint (ADR-007)."""

from __future__ import annotations

import hashlib
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core_ai import (
    AssistantRequest,
    EgressBlockedError,
    ResearchPlanRequest,
    build_sample_dataset,
    generate_research_plan,
    get_capability_graph,
    get_prompt_cache,
    run_grounded_assistant,
)
from packages.core_formats import detect_and_validate
from packages.core_storage import ObjectStore
from packages.execution_sdk import PluginRegistry

from ..auth import assert_project_role, get_current_user
from ..config import Settings, get_settings
from ..db import get_db
from ..dependencies import get_object_store, get_plugin_registry
from ..edition import (
    effective_edition,
    enforce_storage_quota,
    safe_org_monthly_ai_tokens_used,
    safe_resolve_primary_org,
)
from ..models import (
    AuditLog,
    ComputeTarget,
    Dataset,
    DatasetVersion,
    ObjectBlob,
    Project,
    User,
    WorkflowRun,
)
from ..schemas import AssistantQueryRequest, CoScientistPlanRequest, SeedSampleDatasetRequest

router = APIRouter(tags=["AI Scientific Assistant"])


def _resolve_collab_track(
    db: Session,
    org_id: str,
    requested_provider: str,
    settings: Settings,
) -> tuple[str | None, str | None, str | None]:
    if requested_provider != "platform_collab_api":
        return None, None, None
    if effective_edition(settings) == "oss":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Platform AI Collaboration API is an Enterprise feature. "
                "In the Open-Source edition, use Local Zero-Token, Local Ollama, or Bring Your Own API Key (BYOK)."
            ),
        )
    if not settings.collab_ai_endpoint.strip() or not settings.collab_ai_api_key.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Platform AI Collaboration track is not configured on this server. "
                "Use Local Zero-Token, Ollama, or Bring Your Own API Key (BYOK)."
            ),
        )
    used = safe_org_monthly_ai_tokens_used(db, org_id)
    if used >= settings.collab_ai_monthly_token_quota:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Organization monthly AI Collaboration token quota exceeded "
                f"({used} >= {settings.collab_ai_monthly_token_quota}). "
                "Switch to Local Zero-Token, Ollama, or Bring Your Own API Key (BYOK)."
            ),
        )
    return settings.collab_ai_endpoint.strip(), settings.collab_ai_api_key.strip(), settings.collab_ai_model.strip()


@router.get("/api/v1/assistant/tracks")
def get_ai_tracks_and_budget(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return available Dual AI Tracks, graph-routing index telemetry, and org collab token budget."""
    settings = get_settings()
    edition = effective_edition(settings)
    collab_configured = (
        edition == "enterprise"
        and bool(settings.collab_ai_endpoint.strip() and settings.collab_ai_api_key.strip())
    )
    primary_org_id = safe_resolve_primary_org(db, user.id)
    tokens_used = safe_org_monthly_ai_tokens_used(db, primary_org_id) if primary_org_id else 0
    quota = settings.collab_ai_monthly_token_quota
    graph_stats = get_capability_graph().stats()
    cache_stats = get_prompt_cache().stats()

    tracks = [
        {
            "id": "local_deterministic",
            "label": "Local Zero-Token Engine",
            "tokens_per_query": 0,
            "platform_cost_usd": 0.0,
            "egress": False,
            "configured": True,
            "description": "Graphify capability routing + deterministic scientific auditing (0 LLM tokens).",
        },
        {
            "id": "local_ollama",
            "label": "Local Ollama (Private LLM)",
            "tokens_per_query": "compact <= 550 in / 280 out",
            "platform_cost_usd": 0.0,
            "egress": False,
            "configured": True,
            "description": "Runs compact prompts against your local Ollama instance with $0 cloud API cost.",
        },
        {
            "id": "byok_external",
            "label": "Bring Your Own API Key (BYOK)",
            "tokens_per_query": "compact <= 550 in / 280 out",
            "platform_cost_usd": 0.0,
            "egress": True,
            "configured": True,
            "description": "User-supplied API key used strictly in-memory (never persisted; $0 platform bill).",
        },
    ]
    if edition == "enterprise":
        tracks.append(
            {
                "id": "platform_collab_api",
                "label": "Platform AI Collaboration API",
                "tokens_per_query": "compact <= 550 in / 280 out",
                "platform_cost_usd": "bounded by monthly org token quota",
                "egress": True,
                "configured": collab_configured,
                "description": "Managed server API track metered per organization with LRU prompt caching.",
            }
        )

    return {
        "edition": edition,
        "default_track": "local_deterministic",
        "tracks": tracks,
        "collab_track": {
            "configured": collab_configured,
            "model": settings.collab_ai_model if collab_configured else "",
            "monthly_tokens_used": tokens_used,
            "monthly_token_quota": quota,
            "remaining_tokens": max(0, quota - tokens_used),
        },
        "capability_graph": graph_stats,
        "prompt_cache": cache_stats,
    }


@router.get("/api/v1/assistant/graph-route")
def route_scientific_capabilities_zero_token(
    q: str = Query(default="", max_length=500),
    formats: str = Query(default="", max_length=200),
    top_k: int = Query(default=5, ge=1, le=15),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Zero-token sub-millisecond Scientific Capability Graph search across plugins & workflows."""
    _ = user
    fmt_list = [f.strip().lower() for f in formats.split(",") if f.strip()]
    return get_capability_graph().route(q, available_formats=fmt_list, top_k=top_k)


@router.post("/api/v1/projects/{project_id}/assistant/audit")
def audit_project_runs(
    project_id: str,
    payload: AssistantQueryRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    registry: PluginRegistry = Depends(get_plugin_registry),
) -> dict[str, Any]:
    """Run deterministic offline reproducibility audit or optional provider synthesis with strict egress controls."""
    assert_project_role(db, project_id, user.id, "viewer")
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")

    settings = get_settings()
    collab_endpoint, collab_api_key, collab_model = _resolve_collab_track(
        db, project.org_id, payload.provider, settings
    )

    if payload.run_ids:
        fetched_runs = db.scalars(
            select(WorkflowRun).where(WorkflowRun.project_id == project_id, WorkflowRun.id.in_(payload.run_ids))
        ).all()
        runs_by_id = {r.id: r for r in fetched_runs}
        runs: list[WorkflowRun] = []
        for rid in payload.run_ids:
            run = runs_by_id.get(rid)
            if run is None:
                raise HTTPException(status_code=404, detail=f"Run '{rid}' not found in project.")
            runs.append(run)
    else:
        runs = list(
            db.scalars(
                select(WorkflowRun)
                .where(WorkflowRun.project_id == project_id)
                .order_by(WorkflowRun.created_at.desc())
                .limit(10)
            ).all()
        )

    all_out_dv_ids = [dv_id for run in runs for dv_id in (run.output_dataset_version_ids_json or [])]
    dv_by_id: dict[str, DatasetVersion] = {}
    ds_by_id: dict[str, Dataset] = {}
    if all_out_dv_ids:
        dvs = db.scalars(select(DatasetVersion).where(DatasetVersion.id.in_(all_out_dv_ids))).all()
        dv_by_id = {dv.id: dv for dv in dvs}
        ds_ids = list({dv.dataset_id for dv in dvs})
        if ds_ids:
            ds_rows = db.scalars(select(Dataset).where(Dataset.id.in_(ds_ids))).all()
            ds_by_id = {ds.id: ds for ds in ds_rows}

    runs_context: list[dict[str, Any]] = []
    for run in runs:
        outputs_info: list[dict[str, Any]] = []
        for dv_id in run.output_dataset_version_ids_json:
            dv = dv_by_id.get(dv_id)
            if dv is not None:
                ds = ds_by_id.get(dv.dataset_id)
                outputs_info.append(
                    {
                        "filename": dv.original_filename,
                        "sha256": dv.blob_sha256,
                        "format": ds.scientific_format if ds else "unknown",
                    }
                )
        vlevel = 1
        try:
            vlevel = registry.get(run.plugin_key, run.plugin_version).validation_level
        except KeyError:
            pass
        runs_context.append(
            {
                "run_id": run.id,
                "plugin_key": run.plugin_key,
                "plugin_version": run.plugin_version,
                "status": run.status,
                "validation_level": vlevel,
                "container_digest": run.container_digest,
                "ro_crate_blob_sha256": run.ro_crate_blob_sha256,
                "inputs": run.input_dataset_version_ids_json,
                "outputs": outputs_info,
                "metrics": run.metrics_json,
                "param_overrides": run.param_overrides_json,
            }
        )

    req = AssistantRequest(
        mode=payload.mode,
        provider=payload.provider,
        question=payload.question,
        runs_data=runs_context,
        project_title=project.title,
        project_allow_external_egress=project.allow_external_ai_egress,
        confirm_external_egress=payload.confirm_external_egress,
        ollama_url=payload.ollama_url,
        external_endpoint=payload.external_endpoint,
        external_api_key=payload.external_api_key,
        collab_endpoint=collab_endpoint,
        collab_api_key=collab_api_key,
        collab_model=collab_model,
        model_name=payload.model_name,
    )

    try:
        resp = run_grounded_assistant(req)
    except EgressBlockedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"AI provider error: {exc}") from exc

    db.add(
        AuditLog(
            org_id=project.org_id,
            actor_user_id=user.id,
            action="assistant.queried",
            resource_type="project",
            resource_id=project.id,
            metadata_json={
                "ai_track": payload.provider,
                "provider_used": resp.provider_used,
                "mode": resp.mode,
                "egress_occurred": resp.egress_occurred,
                "run_count": len(runs_context),
                "tokens_used": int(resp.token_telemetry.get("total_tokens_est", 0)),
                "cache_hit": bool(resp.token_telemetry.get("cache_hit", False)),
            },
        )
    )
    db.commit()

    return {
        "provider_used": resp.provider_used,
        "mode": resp.mode,
        "origin": resp.origin,
        "computed_facts": resp.computed_facts,
        "findings": resp.findings,
        "interpretation_md": resp.interpretation_md,
        "evidence_refs": resp.evidence_refs,
        "egress_occurred": resp.egress_occurred,
        "token_telemetry": resp.token_telemetry,
    }


@router.post("/api/v1/projects/{project_id}/assistant/plan")
def plan_research_workflow(
    project_id: str,
    payload: CoScientistPlanRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    registry: PluginRegistry = Depends(get_plugin_registry),
) -> dict[str, Any]:
    """Generate a structured, human-confirmable Co-Scientist blueprint from plain-language goals."""
    assert_project_role(db, project_id, user.id, "viewer")
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")

    settings = get_settings()
    collab_endpoint, collab_api_key, collab_model = _resolve_collab_track(
        db, project.org_id, payload.provider, settings
    )

    datasets = db.scalars(
        select(Dataset).where(Dataset.project_id == project_id).order_by(Dataset.created_at.desc())
    ).all()
    ds_ids = [ds.id for ds in datasets]
    versions_by_key: dict[tuple[str, int], DatasetVersion] = {}
    if ds_ids:
        all_vers = db.scalars(select(DatasetVersion).where(DatasetVersion.dataset_id.in_(ds_ids))).all()
        versions_by_key = {(v.dataset_id, v.version_num): v for v in all_vers}

    ds_payload: list[dict[str, Any]] = []
    for ds in datasets:
        latest_ver = versions_by_key.get((ds.id, ds.latest_version_num))
        ds_payload.append(
            {
                "id": ds.id,
                "name": ds.name,
                "scientific_format": ds.scientific_format,
                "latest_version_num": ds.latest_version_num,
                "latest_version_id": latest_ver.id if latest_ver else None,
            }
        )

    targets = db.scalars(select(ComputeTarget).where(ComputeTarget.org_id == project.org_id)).all()
    ct_payload = [
        {
            "id": ct.id,
            "name": ct.name,
            "target_type": ct.target_type,
            "max_cpus": ct.max_cpus,
            "max_mem_gb": ct.max_mem_gb,
        }
        for ct in targets
    ]
    plugins_payload = [
        {
            "key": p.key,
            "version": p.version,
            "name": p.name,
            "description": p.description,
            "domain": p.domain,
            "validation_level": p.validation_level,
            "adapter": p.adapter,
            "inputs": [{"name": i.name, "formats": i.formats} for i in p.inputs],
            "parameters_schema": p.parameters_schema,
        }
        for p in registry.list_plugins()
    ]

    req = ResearchPlanRequest(
        goal=payload.goal,
        project_title=project.title,
        available_plugins=plugins_payload,
        project_datasets=ds_payload,
        compute_targets=ct_payload,
        project_allow_external_egress=project.allow_external_ai_egress,
        preferred_adapter=payload.preferred_adapter,
        compute_target_id=payload.compute_target_id,
        include_cleaning=payload.include_cleaning,
        provider=payload.provider,
        confirm_external_egress=payload.confirm_external_egress,
        ollama_url=payload.ollama_url,
        external_endpoint=payload.external_endpoint,
        external_api_key=payload.external_api_key,
        collab_endpoint=collab_endpoint,
        collab_api_key=collab_api_key,
        collab_model=collab_model,
        model_name=payload.model_name,
    )

    try:
        plan = generate_research_plan(req)
    except EgressBlockedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"AI planner error: {exc}") from exc

    telemetry = plan.get("token_telemetry") or {}
    db.add(
        AuditLog(
            org_id=project.org_id,
            actor_user_id=user.id,
            action="assistant.plan_generated",
            resource_type="project",
            resource_id=project.id,
            metadata_json={
                "ai_track": payload.provider,
                "domain_focus": plan["domain_focus"],
                "step_count": len(plan["steps"]),
                "tokens_used": int(telemetry.get("total_tokens_est", 0)),
                "cache_hit": bool(telemetry.get("cache_hit", False)),
            },
        )
    )
    db.commit()
    return plan


@router.post("/api/v1/projects/{project_id}/assistant/seed-sample", status_code=status.HTTP_201_CREATED)
def seed_sample_dataset(
    project_id: str,
    payload: SeedSampleDatasetRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: ObjectStore = Depends(get_object_store),
) -> dict[str, Any]:
    """Register a clean-room starter reference dataset directly into the project CAS store."""
    assert_project_role(db, project_id, user.id, "researcher")
    filename, raw, declared_format, desc = build_sample_dataset(payload.sample_key)
    val = detect_and_validate(filename, raw, declared_format=declared_format)
    if not val.is_valid:
        raise HTTPException(status_code=422, detail="; ".join(val.errors))

    raw_sha = hashlib.sha256(raw).hexdigest()
    existing_blob = db.get(ObjectBlob, raw_sha)
    if existing_blob is None:
        enforce_storage_quota(db, project_id, len(raw))

    stored = store.put_bytes(raw)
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

    ds = Dataset(
        project_id=project_id,
        name=filename,
        scientific_format=val.detected_format,
        description=desc,
        latest_version_num=1,
        created_by=user.id,
    )
    db.add(ds)
    db.flush()

    dv = DatasetVersion(
        dataset_id=ds.id,
        version_num=1,
        blob_sha256=stored.sha256,
        original_filename=filename,
        validation_status="valid",
        validation_report_json={"errors": val.errors, "preview": val.preview_text},
        summary_stats_json=val.summary_stats,
        user_metadata_json={"source": "co_scientist_starter_sample", "sample_key": payload.sample_key},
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
    }
