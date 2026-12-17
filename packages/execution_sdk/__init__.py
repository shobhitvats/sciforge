"""Plugin manifest registry and ExecutionAdapter implementations."""

from __future__ import annotations

from typing import Any

from .adapters import (
    ExecutionAdapter,
    LocalContainerAdapter,
    LocalSubprocessAdapter,
    NextflowAdapter,
    format_docker_bind_path,
    get_adapter,
    register_adapter,
    resolve_python_entrypoint,
)
from .catalog import UNIVERSAL_WORKFLOW_CATALOG, WorkflowCatalogEntry, list_universal_workflows
from .federated_hub import clear_federated_cache, list_curated_reference_workflows, search_federated_workflows
from .models import ExecutionResult, PluginManifest, RunInputFile, RunSpec, StepTrace
from .registry import PluginRegistry

SlurmSshAdapter: Any = None
try:  # Optional Enterprise adapter module (excluded in standalone Apache-2.0 OSS export)
    from .enterprise_adapters import SlurmSshAdapter as _EnterpriseSlurmSshAdapter

    SlurmSshAdapter = _EnterpriseSlurmSshAdapter
except ImportError:
    pass

__all__ = [
    "UNIVERSAL_WORKFLOW_CATALOG",
    "ExecutionAdapter",
    "ExecutionResult",
    "LocalContainerAdapter",
    "LocalSubprocessAdapter",
    "NextflowAdapter",
    "PluginManifest",
    "PluginRegistry",
    "RunInputFile",
    "RunSpec",
    "SlurmSshAdapter",
    "StepTrace",
    "WorkflowCatalogEntry",
    "clear_federated_cache",
    "format_docker_bind_path",
    "get_adapter",
    "list_curated_reference_workflows",
    "list_universal_workflows",
    "register_adapter",
    "resolve_python_entrypoint",
    "search_federated_workflows",
]
