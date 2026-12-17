"""v5.2.0 Open-Source No-Login Mode, Cross-Platform Path/WAL Safety, Migration & OSS Export tests."""

from __future__ import annotations

import io
import sqlite3
import zipfile
from pathlib import Path
from typing import Any

import httpx
from fastapi.testclient import TestClient

from applications.api import dependencies
from applications.api.config import get_settings
from applications.api.db import Base, get_engine, get_session_factory, init_db_session_factory, resolve_sqlite_db_path
from applications.api.main import create_app, sync_plugins_to_db
from applications.worker.worker import process_next_job
from packages.execution_sdk import format_docker_bind_path, get_adapter, resolve_python_entrypoint
from scripts.migrate_oss_to_enterprise import migrate_oss_workspace


def _boot_oss(tmp_path: Path, monkeypatch: Any) -> TestClient:
    db_url = f"sqlite:///{tmp_path / 'oss_local.db'}"
    monkeypatch.setenv("SCIPLATFORM_ENV", "dev")
    monkeypatch.setenv("SCIPLATFORM_EDITION", "oss")
    monkeypatch.setenv("SCIPLATFORM_AUTH_MODE", "local_single_user")
    monkeypatch.setenv("SCIPLATFORM_DATABASE_URL", db_url)
    monkeypatch.setenv("SCIPLATFORM_STORAGE_DIR", str(tmp_path / "objects"))
    monkeypatch.setenv("SCIPLATFORM_WORKDIR_ROOT", str(tmp_path / "workdirs"))

    get_settings.cache_clear()
    dependencies.get_object_store.cache_clear()
    dependencies.get_plugin_registry.cache_clear()
    init_db_session_factory(db_url)
    Base.metadata.create_all(bind=get_engine())
    sync_plugins_to_db()
    return TestClient(create_app())


def test_oss_no_login_end_to_end_byok_ro_crate_and_migration(tmp_path: Path, monkeypatch: Any) -> None:
    with _boot_oss(tmp_path, monkeypatch) as client:
        # 1. Public capabilities confirm passwordless OSS mode
        caps = client.get("/api/v1/system/capabilities")
        assert caps.status_code == 200
        cbody = caps.json()
        assert cbody["edition"] == "oss"
        assert cbody["auth_mode"] == "local_single_user"
        assert cbody["auth_required"] is False
        assert cbody["features"] == {
            "rbac": False,
            "quotas": False,
            "slurm": False,
            "s3": False,
            "platform_collab_api": False,
            "run_approval": False,
        }

        # 2. Enterprise endpoints are cleanly disabled/absent in OSS mode
        assert client.get("/api/v1/org/usage").status_code == 404
        assert client.post("/api/v1/auth/login", json={"email": "x@y.com", "password": "secret"}).status_code == 404

        # 3. Zero-Authorization full scientific workflow: projects -> seed 1CRN.pdb -> run -> RO-Crate verify
        projs = client.get("/api/v1/projects")
        assert projs.status_code == 200
        assert len(projs.json()) >= 1
        proj_id = projs.json()[0]["id"]

        assert (
            client.post(
                f"/api/v1/projects/{proj_id}/compute-targets",
                json={"name": "Bad SLURM", "target_type": "slurm_ssh", "config_json": {}},
            ).status_code
            == 422
        )

        # Zero-token graph routing & 3 OSS tracks only
        tracks = client.get("/api/v1/assistant/tracks")
        assert tracks.status_code == 200
        assert [t["id"] for t in tracks.json()["tracks"]] == [
            "local_deterministic",
            "local_ollama",
            "byok_external",
        ]
        assert (
            client.post(
                f"/api/v1/projects/{proj_id}/assistant/plan",
                json={
                    "goal": "Analyze protein PDB",
                    "provider": "platform_collab_api",
                    "confirm_external_egress": True,
                },
            ).status_code
            == 422
        )

        seed = client.post(
            f"/api/v1/projects/{proj_id}/assistant/seed-sample",
            json={"sample_key": "pdb"},
        )
        assert seed.status_code == 201
        dv_id = seed.json()["dataset_version_id"]

        queued = client.post(
            f"/api/v1/projects/{proj_id}/runs",
            json={
                "plugin_key": "compbio.structure_qc",
                "plugin_version": "1.0.0",
                "inputs": {"structure_file": dv_id},
                "parameters": {},
            },
        )
        assert queued.status_code == 202
        run_id = queued.json()["id"]

        # Team approval is gated to Enterprise
        assert (
            client.post(
                f"/api/v1/runs/{run_id}/approval",
                json={"approval_status": "approved", "note": "oss test"},
            ).status_code
            == 403
        )

        with get_session_factory()() as db:
            did_work = process_next_job(
                db,
                dependencies.get_object_store(),
                dependencies.get_plugin_registry(),
                workdir_root=tmp_path / "workdirs",
            )
            assert did_work is True

        detail = client.get(f"/api/v1/runs/{run_id}")
        assert detail.status_code == 200
        assert detail.json()["status"] == "succeeded"

        # Download & cryptographically verify RO-Crate + Methods/BibTeX without login
        crate_resp = client.get(f"/api/v1/runs/{run_id}/ro-crate")
        assert crate_resp.status_code == 200
        with zipfile.ZipFile(io.BytesIO(crate_resp.content)) as zf:
            assert "params.json" in zf.namelist()
            assert "SHA256SUMS" in zf.namelist()

        verify_resp = client.post(
            "/api/v1/provenance/verify-crate",
            files={"file": ("oss-crate.zip", crate_resp.content, "application/zip")},
        )
        assert verify_resp.status_code == 200
        assert verify_resp.json()["is_valid"] is True

        methods = client.get(f"/api/v1/runs/{run_id}/methods-draft")
        assert methods.status_code == 200
        assert "compbio.structure_qc" in methods.json()["methods_markdown"]

        # BYOK works in-memory without persisting API key
        assert (
            client.patch(
                f"/api/v1/projects/{proj_id}/settings",
                json={"allow_external_ai_egress": True},
            ).status_code
            == 200
        )

        class _FakeLLM:
            def raise_for_status(self) -> None:
                return None

            def json(self) -> dict[str, Any]:
                return {"choices": [{"message": {"content": "BYOK structure summary."}}]}

        monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: _FakeLLM())
        byok_secret = "test-byok-inmemory-token-001"
        audit = client.post(
            f"/api/v1/projects/{proj_id}/assistant/audit",
            json={
                "mode": "reproducibility_audit",
                "provider": "byok_external",
                "run_ids": [run_id],
                "question": "Summarize PDB QC",
                "confirm_external_egress": True,
                "external_endpoint": "https://byok.example/v1/chat/completions",
                "external_api_key": byok_secret,
                "model_name": "gpt-4o-mini",
            },
        )
        assert audit.status_code == 200
        assert byok_secret not in audit.text

        ws_export = client.get("/api/v1/system/workspace/export")
        assert ws_export.status_code == 200
        assert ws_export.json()["edition"] == "oss"

    # 4. Verify OSS SQLite WAL & Lossless Migration CLI to Enterprise target DB
    oss_db_file = tmp_path / "oss_local.db"
    with sqlite3.connect(str(oss_db_file)) as conn:
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        assert str(mode).lower() == "wal"

    ent_db_file = tmp_path / "enterprise_target.db"
    stats = migrate_oss_workspace(
        source_sqlite_path=oss_db_file,
        source_cas_dir=tmp_path / "objects",
        target_database_url=f"sqlite:///{ent_db_file}",
        target_cas_dir=tmp_path / "enterprise_objects",
    )
    assert stats["blobs_verified"] >= 3
    assert stats["blobs_copied"] == stats["blobs_verified"]
    assert stats["records_imported"] >= 10


def test_cross_platform_helpers_and_launchers() -> None:
    # Windows drive-letter SQLite URLs resolve safely without broken paths
    assert resolve_sqlite_db_path("sqlite:///C:/Users/Researcher/data/sci.db") == Path(
        "C:/Users/Researcher/data/sci.db"
    )
    assert resolve_sqlite_db_path("sqlite:///:memory:") is None

    # python and python3 resolve to active interpreter cleanly
    import sys

    assert resolve_python_entrypoint("python") == sys.executable
    assert resolve_python_entrypoint("python3") == sys.executable
    assert resolve_python_entrypoint("nextflow") == "nextflow"

    # Docker mounts always normalize with POSIX forward slashes
    posix_mount = format_docker_bind_path(Path("."))
    assert "\\" not in posix_mount

    # Core local adapters resolve cleanly via registry
    for key in ("local_subprocess", "local_container", "nextflow_local"):
        assert get_adapter(key).adapter_key == key

    # All 3-OS native launchers exist
    for rel in ("launch.sh", "launch.ps1", "launch.bat", "infrastructure/docker-compose.oss.yml"):
        assert Path(rel).is_file(), f"Missing {rel}"


def test_standalone_oss_export_passes_strict_hygiene(tmp_path: Path) -> None:
    export_script = Path("scripts/export_oss_repo.py")
    if not export_script.is_file():
        return
    from scripts.check_hygiene import check_clean_room_code, check_markdown_links, check_oss_strict
    from scripts.export_oss_repo import export_oss_tree

    out_dir = tmp_path / "oss_export"
    copied = export_oss_tree(Path("."), out_dir)
    assert copied >= 80
    assert check_clean_room_code(out_dir, include_docs=True) == []
    assert check_markdown_links(out_dir) == []
    assert check_oss_strict(out_dir) == []
    assert 'edition: str = "oss"' in (out_dir / "applications" / "api" / "config.py").read_text(encoding="utf-8")


def test_new_plugin_scaffolder_end_to_end(tmp_path: Path) -> None:
    """scripts/new_plugin.py generates a loadable, runnable Apache-2.0 plugin and test."""
    import hashlib
    import json

    from packages.execution_sdk import LocalSubprocessAdapter, PluginRegistry, RunInputFile, RunSpec
    from scripts.new_plugin import scaffold_plugin

    integrations_dir = tmp_path / "integrations"
    tests_dir = tmp_path / "tests"
    plugin_dir, test_path = scaffold_plugin(
        key="compbio.codon_bias",
        name="Codon Usage Bias",
        domain="computational_biology",
        formats=["fasta"],
        integrations_dir=integrations_dir,
        tests_dir=tests_dir,
    )
    assert (plugin_dir / "plugin.yaml").is_file()
    assert (plugin_dir / "runner.py").is_file()
    assert test_path.is_file()
    generated_test = test_path.read_text(encoding="utf-8")
    compile(generated_test, str(test_path), "exec")
    assert "param_overrides={}" in generated_test
    assert "sha256=" in generated_test

    registry = PluginRegistry(integrations_dir)
    plugin = registry.get("compbio.codon_bias", "1.0.0")
    sample = tmp_path / "sample.fasta"
    sample.write_text(">seq1\nATGGCTAGCTGA\n", encoding="utf-8")
    digest = hashlib.sha256(sample.read_bytes()).hexdigest()

    spec = RunSpec(
        run_id="test-scaffold-codon",
        plugin=plugin,
        params={"note": "ci"},
        param_overrides={},
        inputs=[
            RunInputFile(
                input_name="primary_input",
                filename=sample.name,
                sha256=digest,
                media_format="fasta",
                local_path=sample,
            )
        ],
        workdir=tmp_path / "work",
    )
    result = LocalSubprocessAdapter().execute(spec)
    assert result.succeeded is True, result.stderr
    metrics = json.loads((tmp_path / "work" / "outputs" / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["plugin_key"] == "compbio.codon_bias"
    assert metrics["line_count"] == 2
