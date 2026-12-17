"""Transactional Postgres/SQLite job queue worker executing scientific plugins & storing WRROC provenance."""

from __future__ import annotations

import json
import shutil
import signal
import socket
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.orm import Session

from applications.api.config import get_settings
from applications.api.db import get_session_factory
from applications.api.dependencies import get_object_store
from applications.api.models import (
    ComputeTarget,
    Dataset,
    DatasetVersion,
    JobQueue,
    ObjectBlob,
    Project,
    ProvenanceEdge,
    ProvenanceNode,
    RunStep,
    User,
    WorkflowRun,
)
from packages.core_provenance import build_prov_graph, build_workflow_run_rocrate_zip
from packages.core_provenance.rocrate import ROCrateArtifact, ROCrateInput
from packages.core_storage import ObjectStore
from packages.execution_sdk import PluginRegistry, RunInputFile, RunSpec, get_adapter

logger = structlog.get_logger(__name__)


def _claim_next_job(db: Session, worker_id: str) -> JobQueue | None:
    stmt = (
        select(JobQueue)
        .where(JobQueue.status == "pending")
        .order_by(JobQueue.scheduled_at.asc())
        .limit(1)
    )
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    job = db.scalars(stmt).first()
    if job is None:
        return None
    job.status = "locked"
    job.locked_by = worker_id
    job.locked_at = datetime.now(UTC)
    job.attempts += 1
    db.commit()
    db.refresh(job)
    return job


def reclaim_stale_jobs(db: Session, lock_timeout_seconds: int = 1800) -> int:
    """Requeue or fail abandoned worker locks whose heartbeat/timeout has expired."""
    cutoff = datetime.now(UTC) - timedelta(seconds=lock_timeout_seconds)
    locked_jobs = db.scalars(select(JobQueue).where(JobQueue.status == "locked")).all()
    recovered = 0
    for job in locked_jobs:
        if job.locked_at is None:
            continue
        locked_at = job.locked_at if job.locked_at.tzinfo is not None else job.locked_at.replace(tzinfo=UTC)
        if locked_at >= cutoff:
            continue
        run = db.get(WorkflowRun, job.run_id)
        if job.attempts < job.max_attempts:
            job.status = "pending"
            job.locked_by = None
            job.locked_at = None
            if run is not None and run.status == "running":
                run.status = "queued"
        else:
            job.status = "failed"
            if run is not None and run.status in {"queued", "running"}:
                run.status = "failed"
                run.completed_at = datetime.now(UTC)
                run.error_summary = "Worker lock expired after max attempts."
        recovered += 1
    if recovered:
        db.commit()
        logger.warning("worker.reclaimed_stale_jobs", count=recovered)
    return recovered


def process_next_job(
    db: Session,
    store: ObjectStore,
    registry: PluginRegistry,
    workdir_root: Path | None = None,
    worker_id: str | None = None,
) -> bool:
    """Claim and execute one pending job synchronously. Returns True if a job was processed."""
    wid = worker_id or f"worker-{socket.gethostname()}"
    job = _claim_next_job(db, wid)
    if job is None:
        return False

    run = db.get(WorkflowRun, job.run_id)
    if run is None or run.status == "canceled":
        job.status = "done"
        db.commit()
        return True

    run.status = "running"
    run.started_at = datetime.now(UTC)
    db.commit()

    base_work = (workdir_root or get_settings().workdir_root).resolve()
    run_workdir = base_work / f"run-{run.id}"
    in_stage_dir = run_workdir / "staged_inputs"
    in_stage_dir.mkdir(parents=True, exist_ok=True)

    try:
        plugin = registry.get(run.plugin_key, run.plugin_version)
        staged_inputs: list[RunInputFile] = []
        crate_inputs: list[ROCrateArtifact] = []
        for idx, inp in enumerate(run.input_dataset_version_ids_json):
            dest = in_stage_dir / f"{idx}_{inp['filename']}"
            store.copy_to_path(inp["sha256"], dest)
            raw_in = store.get_bytes(inp["sha256"])
            staged_inputs.append(
                RunInputFile(
                    input_name=inp["input_name"],
                    filename=inp["filename"],
                    sha256=inp["sha256"],
                    media_format=inp.get("format", "unknown"),
                    local_path=dest,
                )
            )
            crate_inputs.append(
                ROCrateArtifact(
                    filename=inp["filename"],
                    sha256=inp["sha256"],
                    byte_size=len(raw_in),
                    media_format=inp.get("format", "unknown"),
                    role="input",
                    content_bytes=raw_in,
                )
            )

        compute_cfg: dict[str, Any] = {}
        if run.compute_target_id:
            ct = db.get(ComputeTarget, run.compute_target_id)
            if ct is not None:
                compute_cfg = dict(ct.config_json)

        spec = RunSpec(
            run_id=run.id,
            plugin=plugin,
            params=run.params_json,
            param_overrides=run.param_overrides_json,
            inputs=staged_inputs,
            workdir=run_workdir,
            compute_config=compute_cfg,
        )
        adapter = get_adapter(run.adapter_key)
        result = adapter.execute(spec)

        for st in result.steps:
            db.add(
                RunStep(
                    run_id=run.id,
                    step_name=st.step_name,
                    status=st.status,
                    exit_code=st.exit_code,
                    duration_ms=st.duration_ms,
                )
            )

        out_dv_ids: list[str] = []
        out_prov_items: list[dict[str, Any]] = []
        crate_outputs: list[ROCrateArtifact] = []
        extracted_metrics: dict[str, Any] = {}

        for art in result.outputs:
            raw_bytes = art.path.read_bytes()
            stored = store.put_bytes(raw_bytes)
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
                project_id=run.project_id,
                name=f"{run.plugin_key}:{run.id[:8]}:{art.filename}",
                scientific_format=art.media_format,
                description=f"Generated by {run.plugin_key}@{run.plugin_version} (run {run.id})",
                latest_version_num=1,
                created_by=run.created_by,
            )
            db.add(ds)
            db.flush()

            dv = DatasetVersion(
                dataset_id=ds.id,
                version_num=1,
                blob_sha256=stored.sha256,
                original_filename=art.filename,
                validation_status="valid",
                summary_stats_json={"role": art.role, "run_id": run.id},
                created_by=run.created_by,
            )
            db.add(dv)
            db.flush()
            out_dv_ids.append(dv.id)

            out_prov_items.append(
                {
                    "filename": art.filename,
                    "sha256": stored.sha256,
                    "format": art.media_format,
                }
            )
            crate_outputs.append(
                ROCrateArtifact(
                    filename=art.filename,
                    sha256=stored.sha256,
                    byte_size=len(raw_bytes),
                    media_format=art.media_format,
                    role="output",
                    content_bytes=raw_bytes,
                )
            )
            if art.role == "metrics" and art.media_format == "json":
                try:
                    parsed = json.loads(raw_bytes.decode("utf-8"))
                    if isinstance(parsed, dict):
                        extracted_metrics.update(parsed)
                except Exception:
                    pass

        run.completed_at = datetime.now(UTC)
        run.wall_time_ms = result.wall_time_ms
        run.exit_code = result.exit_code
        run.stdout_text = result.stdout
        run.stderr_text = result.stderr
        run.container_digest = result.container_digest
        run.output_dataset_version_ids_json = out_dv_ids
        run.metrics_json = extracted_metrics
        run.status = "succeeded" if result.succeeded else "failed"
        run.error_summary = result.error_message

        creator = db.get(User, run.created_by)
        proj = db.get(Project, run.project_id)

        prov_graph = build_prov_graph(
            run_id=run.id,
            project_id=run.project_id,
            plugin_key=run.plugin_key,
            plugin_version=run.plugin_version,
            actor_email=creator.email if creator else "unknown@local",
            started_at=run.started_at.isoformat() if run.started_at else None,
            completed_at=run.completed_at.isoformat() if run.completed_at else None,
            params=run.params_json,
            inputs=run.input_dataset_version_ids_json,
            outputs=out_prov_items,
            parent_run_id=run.parent_run_id,
        )
        for n in prov_graph.nodes:
            db.add(
                ProvenanceNode(
                    project_id=run.project_id,
                    run_id=run.id,
                    prov_uri=str(n["id"]),
                    prov_class=str(n["type"]),
                    attributes_json={k: v for k, v in n.items() if k not in {"id", "type"}},
                )
            )
        for e in prov_graph.edges:
            db.add(
                ProvenanceEdge(
                    project_id=run.project_id,
                    run_id=run.id,
                    subject_uri=str(e["subject"]),
                    predicate=str(e["predicate"]),
                    object_uri=str(e["object"]),
                )
            )

        crate_zip = build_workflow_run_rocrate_zip(
            ROCrateInput(
                run_id=run.id,
                project_title=proj.title if proj else run.project_id,
                plugin_key=run.plugin_key,
                plugin_name=plugin.name,
                plugin_version=run.plugin_version,
                container_digest=run.container_digest,
                actor_name=creator.full_name if creator else "Researcher",
                actor_email=creator.email if creator else "researcher@local",
                started_at=run.started_at.isoformat() if run.started_at else "",
                completed_at=run.completed_at.isoformat() if run.completed_at else "",
                status=run.status,
                params=run.params_json,
                param_overrides=run.param_overrides_json,
                inputs=crate_inputs,
                outputs=crate_outputs,
                stdout_text=run.stdout_text,
                stderr_text=run.stderr_text,
            ),
            mode="full",
        )
        crate_blob = store.put_bytes(crate_zip)
        if db.get(ObjectBlob, crate_blob.sha256) is None:
            db.add(
                ObjectBlob(
                    sha256=crate_blob.sha256,
                    byte_size=crate_blob.byte_size,
                    storage_backend=crate_blob.storage_backend,
                    storage_key=crate_blob.storage_key,
                    ref_count=1,
                )
            )
        run.ro_crate_blob_sha256 = crate_blob.sha256
        job.status = "done"
        db.commit()
        logger.info("worker.run_finished", run_id=run.id, status=run.status, wall_ms=run.wall_time_ms)
        return True
    except Exception as exc:
        run.status = "failed"
        run.completed_at = datetime.now(UTC)
        run.error_summary = str(exc)
        job.status = "failed"
        db.commit()
        logger.exception("worker.run_failed", run_id=run.id)
        return True
    finally:
        shutil.rmtree(run_workdir, ignore_errors=True)


def run_worker_loop(poll_interval_seconds: float = 1.0, lock_timeout_seconds: int = 1800) -> None:
    """Signal-safe worker loop with startup/periodic stale-lock crash recovery."""
    settings = get_settings()
    store = get_object_store()
    registry = PluginRegistry(settings.integrations_dir)
    factory = get_session_factory()

    stop_event = threading.Event()

    def _handle_stop(signum: int, _frame: Any) -> None:
        logger.info("worker.shutdown_requested", signal=signum)
        stop_event.set()

    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM, _handle_stop)
        signal.signal(signal.SIGINT, _handle_stop)
        if hasattr(signal, "SIGBREAK"):
            signal.signal(signal.SIGBREAK, _handle_stop)

    logger.info("worker.started", poll_interval=poll_interval_seconds)
    with factory() as db:
        reclaim_stale_jobs(db, lock_timeout_seconds=lock_timeout_seconds)

    cycles = 0
    while not stop_event.is_set():
        with factory() as db:
            if cycles > 0 and cycles % 60 == 0:
                reclaim_stale_jobs(db, lock_timeout_seconds=lock_timeout_seconds)
            did_work = process_next_job(db, store, registry, workdir_root=settings.workdir_root)
        cycles += 1
        if not did_work:
            stop_event.wait(poll_interval_seconds)
    logger.info("worker.stopped")


if __name__ == "__main__":
    run_worker_loop()
