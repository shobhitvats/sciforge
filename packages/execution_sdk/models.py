"""Typed models for scientific plugins, run specs, and execution traces."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class PluginInputSpec:
    name: str
    label: str
    formats: list[str]
    required: bool = True
    multiple: bool = False


@dataclass(slots=True)
class PluginOutputSpec:
    name: str
    filename: str
    format: str
    role: str  # "metrics" | "table" | "visualization" | "artifact"


@dataclass(slots=True)
class PluginManifest:
    key: str
    version: str
    name: str
    description: str
    domain: str
    license_spdx: str
    validation_level: int
    reference_dataset_ids: list[str]
    adapter: str
    image: str
    entrypoint: list[str]
    default_cpus: int
    default_memory_mb: int
    inputs: list[PluginInputSpec]
    outputs: list[PluginOutputSpec]
    parameters_schema: dict[str, Any]
    plugin_dir: Path
    raw_manifest: dict[str, Any]


@dataclass(slots=True)
class RunInputFile:
    input_name: str
    filename: str
    sha256: str
    media_format: str
    local_path: Path


@dataclass(slots=True)
class RunSpec:
    run_id: str
    plugin: PluginManifest
    params: dict[str, Any]
    param_overrides: dict[str, Any]
    inputs: list[RunInputFile]
    workdir: Path
    timeout_seconds: int = 300
    compute_config: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class StepTrace:
    step_name: str
    status: str
    exit_code: int
    duration_ms: int
    peak_rss_mb: float | None = None
    container_digest: str | None = None


@dataclass(slots=True)
class OutputArtifact:
    filename: str
    path: Path
    media_format: str
    role: str


@dataclass(slots=True)
class ExecutionResult:
    succeeded: bool
    exit_code: int
    stdout: str
    stderr: str
    wall_time_ms: int
    container_digest: str
    steps: list[StepTrace] = field(default_factory=list)
    outputs: list[OutputArtifact] = field(default_factory=list)
    error_message: str | None = None
