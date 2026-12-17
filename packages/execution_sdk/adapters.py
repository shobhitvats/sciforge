"""Pluggable workflow execution adapters (Local Subprocess, Docker Container, Nextflow)."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from .models import ExecutionResult, OutputArtifact, RunSpec, StepTrace


def resolve_python_entrypoint(binary: str) -> str:
    """Resolve 'python' or 'python3' reliably across Linux, macOS, and Windows."""
    if binary in {"python", "python3"}:
        return sys.executable
    return binary


def format_docker_bind_path(path: Path) -> str:
    """Normalize host bind-mount path cleanly for Docker Desktop / Linux / macOS."""
    return path.resolve().as_posix()


class ExecutionAdapter(Protocol):
    """Unified execution interface decoupling the control plane from compute backends."""

    adapter_key: str

    def execute(self, run_spec: RunSpec) -> ExecutionResult:
        """Execute run_spec in an isolated workdir and return collected outputs & telemetry."""


def _collect_declared_outputs(run_spec: RunSpec, out_dir: Path) -> tuple[list[OutputArtifact], list[str]]:
    collected: list[OutputArtifact] = []
    missing: list[str] = []
    for spec in run_spec.plugin.outputs:
        candidate = out_dir / spec.filename
        if candidate.exists() and candidate.is_file():
            collected.append(
                OutputArtifact(
                    filename=spec.filename,
                    path=candidate,
                    media_format=spec.format,
                    role=spec.role,
                )
            )
        else:
            missing.append(spec.filename)
    return collected, missing


class LocalSubprocessAdapter:
    """Runs pinned Python 3.12 plugin CLI inside an isolated run workdir (zero Docker requirement)."""

    adapter_key = "local_subprocess"

    def execute(self, run_spec: RunSpec) -> ExecutionResult:
        t0 = time.monotonic()
        workdir = run_spec.workdir
        out_dir = workdir / "outputs"
        out_dir.mkdir(parents=True, exist_ok=True)

        params_file = workdir / "params.json"
        inputs_manifest = {
            inp.input_name: str(inp.local_path) for inp in run_spec.inputs
        }
        payload = {"parameters": run_spec.params, "inputs": inputs_manifest, "output_dir": str(out_dir)}
        params_file.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

        cmd = [
            resolve_python_entrypoint(run_spec.plugin.entrypoint[0]),
            *run_spec.plugin.entrypoint[1:],
            "--config",
            str(params_file),
        ]

        env_cwd = str(run_spec.plugin.plugin_dir)
        proc = subprocess.run(
            cmd,
            cwd=env_cwd,
            capture_output=True,
            text=True,
            timeout=run_spec.timeout_seconds,
            check=False,
        )
        wall_ms = int((time.monotonic() - t0) * 1000)

        outputs, missing = _collect_declared_outputs(run_spec, out_dir)
        succeeded = proc.returncode == 0 and not missing
        err = None
        if proc.returncode != 0:
            err = f"Process exited with code {proc.returncode}"
        elif missing:
            err = f"Missing expected output artifacts: {', '.join(missing)}"

        return ExecutionResult(
            succeeded=succeeded,
            exit_code=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
            wall_time_ms=wall_ms,
            container_digest=f"python-{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}-pinned",
            steps=[
                StepTrace(
                    step_name=run_spec.plugin.key,
                    status="succeeded" if succeeded else "failed",
                    exit_code=proc.returncode,
                    duration_ms=wall_ms,
                )
            ],
            outputs=outputs,
            error_message=err,
        )


class LocalContainerAdapter:
    """Runs pinned OCI Docker container with strict --network=none and cgroup limits."""

    adapter_key = "local_container"

    def execute(self, run_spec: RunSpec) -> ExecutionResult:
        if not shutil.which("docker"):
            raise RuntimeError("Docker CLI is not available on this host.")
        t0 = time.monotonic()
        workdir = run_spec.workdir
        in_dir = workdir / "inputs"
        out_dir = workdir / "outputs"
        in_dir.mkdir(parents=True, exist_ok=True)
        out_dir.mkdir(parents=True, exist_ok=True)

        params_file = workdir / "params.json"
        inputs_manifest = {
            inp.input_name: f"/work/inputs/{inp.local_path.name}" for inp in run_spec.inputs
        }
        for inp in run_spec.inputs:
            target = in_dir / inp.local_path.name
            if inp.local_path.resolve() != target.resolve():
                shutil.copyfile(inp.local_path, target)

        payload = {"parameters": run_spec.params, "inputs": inputs_manifest, "output_dir": "/work/outputs"}
        params_file.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

        cmd = [
            "docker",
            "run",
            "--rm",
            "--network=none",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            f"--cpus={run_spec.plugin.default_cpus}",
            f"--memory={run_spec.plugin.default_memory_mb}m",
            "-v",
            f"{format_docker_bind_path(in_dir)}:/work/inputs:ro",
            "-v",
            f"{format_docker_bind_path(params_file)}:/work/params.json:ro",
            "-v",
            f"{format_docker_bind_path(out_dir)}:/work/outputs:rw",
            run_spec.plugin.image,
            *run_spec.plugin.entrypoint,
            "--config",
            "/work/params.json",
        ]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=run_spec.timeout_seconds,
            check=False,
        )
        wall_ms = int((time.monotonic() - t0) * 1000)
        outputs, missing = _collect_declared_outputs(run_spec, out_dir)
        succeeded = proc.returncode == 0 and not missing
        return ExecutionResult(
            succeeded=succeeded,
            exit_code=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
            wall_time_ms=wall_ms,
            container_digest=run_spec.plugin.image,
            steps=[
                StepTrace(
                    step_name=run_spec.plugin.key,
                    status="succeeded" if succeeded else "failed",
                    exit_code=proc.returncode,
                    duration_ms=wall_ms,
                    container_digest=run_spec.plugin.image,
                )
            ],
            outputs=outputs,
            error_message=None if succeeded else (f"Exit {proc.returncode}; missing={missing}"),
        )


class NextflowAdapter:
    """Executes Nextflow DSL2 pipelines with trace capture and -resume support."""

    adapter_key = "nextflow_local"

    def execute(self, run_spec: RunSpec, resume: bool = False) -> ExecutionResult:
        nf_bin = shutil.which("nextflow")
        if not nf_bin:
            if platform.system() == "Windows":
                raise RuntimeError(
                    "Nextflow requires Linux/macOS, WSL2, or Docker Desktop on Windows. "
                    "Use 'docker compose -f infrastructure/docker-compose.oss.yml up' or run the pure-Python "
                    "'compbio.seq_qc' workflow locally (see docs/getting-started/windows-wsl2.md)."
                )
            raise RuntimeError("Nextflow binary not found on PATH.")
        t0 = time.monotonic()
        workdir = run_spec.workdir
        out_dir = workdir / "outputs"
        out_dir.mkdir(parents=True, exist_ok=True)
        pipeline_path = run_spec.plugin.plugin_dir / "main.nf"
        if not pipeline_path.exists():
            raise FileNotFoundError(f"Nextflow entrypoint not found: {pipeline_path}")

        params_file = workdir / "nf_params.json"
        nf_params = {
            **run_spec.params,
            **{inp.input_name: str(inp.local_path) for inp in run_spec.inputs},
            "outdir": str(out_dir),
            "python_bin": sys.executable,
        }
        params_file.write_text(json.dumps(nf_params, indent=2, sort_keys=True), encoding="utf-8")

        trace_file = workdir / "trace.txt"
        cmd = [
            nf_bin,
            "run",
            str(pipeline_path),
            "-params-file",
            str(params_file),
            "-with-trace",
            str(trace_file),
        ]
        if resume:
            cmd.append("-resume")

        nf_env = {
            **os.environ,
            "NXF_ANSI_LOG": "false",
            "NXF_DISABLE_CHECK_LATEST": "true",
        }
        proc = subprocess.run(
            cmd,
            cwd=str(workdir),
            env=nf_env,
            capture_output=True,
            text=True,
            timeout=run_spec.timeout_seconds,
            check=False,
        )
        wall_ms = int((time.monotonic() - t0) * 1000)
        steps = self._parse_trace(trace_file)
        outputs, missing = _collect_declared_outputs(run_spec, out_dir)
        succeeded = proc.returncode == 0 and not missing
        return ExecutionResult(
            succeeded=succeeded,
            exit_code=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
            wall_time_ms=wall_ms,
            container_digest=run_spec.plugin.image,
            steps=steps or [
                StepTrace(
                    step_name=run_spec.plugin.key,
                    status="succeeded" if succeeded else "failed",
                    exit_code=proc.returncode,
                    duration_ms=wall_ms,
                )
            ],
            outputs=outputs,
            error_message=None if succeeded else f"Nextflow exit {proc.returncode}; missing={missing}",
        )

    @staticmethod
    def _parse_duration_ms(raw_dur: str) -> int:
        raw = raw_dur.strip().lower()
        if not raw or raw == "-":
            return 0
        total_ms = 0.0
        matched = False
        for val_str, unit in re.findall(r"(\d+(?:\.\d+)?)\s*(ms|s|m|h)", raw):
            matched = True
            val = float(val_str)
            if unit == "ms":
                total_ms += val
            elif unit == "s":
                total_ms += val * 1000.0
            elif unit == "m":
                total_ms += val * 60_000.0
            elif unit == "h":
                total_ms += val * 3_600_000.0
        if not matched and raw.replace(".", "", 1).isdigit():
            return int(float(raw))
        return int(round(total_ms))

    @classmethod
    def _parse_trace(cls, trace_file: Path) -> list[StepTrace]:
        if not trace_file.exists():
            return []
        lines = trace_file.read_text(encoding="utf-8", errors="ignore").splitlines()
        if len(lines) < 2:
            return []
        headers = lines[0].split("\t")
        idx = {name: i for i, name in enumerate(headers)}
        steps: list[StepTrace] = []
        for row in lines[1:]:
            cols = row.split("\t")
            if len(cols) < len(headers):
                continue
            name = cols[idx.get("name", 0)] if "name" in idx else "step"
            status_raw = cols[idx.get("status", 0)].lower() if "status" in idx else "completed"
            exit_val = int(cols[idx["exit"]]) if "exit" in idx and cols[idx["exit"]].isdigit() else 0
            dur_col = idx["realtime"] if "realtime" in idx else idx.get("duration")
            dur_ms = cls._parse_duration_ms(cols[dur_col]) if dur_col is not None else 0
            steps.append(
                StepTrace(
                    step_name=name,
                    status="succeeded" if status_raw in {"completed", "cached"} and exit_val == 0 else "failed",
                    exit_code=exit_val,
                    duration_ms=dur_ms,
                )
            )
        return steps


_ADAPTER_REGISTRY: dict[str, Callable[[], ExecutionAdapter]] = {
    "local_subprocess": LocalSubprocessAdapter,
    "local_container": LocalContainerAdapter,
    "nextflow_local": NextflowAdapter,
}


def register_adapter(adapter_key: str, factory: Callable[[], ExecutionAdapter]) -> None:
    """Register an ExecutionAdapter factory dynamically (extension seam for OSS/Enterprise)."""
    _ADAPTER_REGISTRY[adapter_key] = factory


def get_adapter(adapter_key: str) -> ExecutionAdapter:
    """Resolve ExecutionAdapter by key."""
    factory = _ADAPTER_REGISTRY.get(adapter_key)
    if factory is None:
        raise ValueError(f"Unsupported execution adapter: {adapter_key}")
    return factory()
