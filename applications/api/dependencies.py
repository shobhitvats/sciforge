"""Shared singletons (ObjectStore, PluginRegistry) and extension seams (ADR-009)."""

from __future__ import annotations

import os
from collections.abc import Callable
from functools import lru_cache
from typing import cast

from packages.core_storage import LocalCASStore, ObjectStore
from packages.execution_sdk import PluginRegistry

from .config import Settings, get_settings
from .edition import effective_edition

_STORAGE_REGISTRY: dict[str, Callable[[Settings], ObjectStore]] = {}


def register_storage_backend(name: str, factory: Callable[[Settings], ObjectStore]) -> None:
    """Register an ObjectStore backend factory cleanly outside core."""
    _STORAGE_REGISTRY[name.lower()] = factory


@lru_cache(maxsize=1)
def get_object_store() -> ObjectStore:
    settings = get_settings()
    backend = settings.storage_backend.lower()
    if backend == "s3":
        if effective_edition(settings) == "oss":
            raise RuntimeError("S3ObjectStore is an Enterprise feature; OSS edition uses local_cas storage.")
        custom = _STORAGE_REGISTRY.get("s3")
        if custom is not None:
            return custom(settings)
        from packages.core_storage.s3_store import S3ObjectStore

        return cast(
            ObjectStore,
            S3ObjectStore(
                endpoint_url=settings.s3_endpoint_url,
                bucket=settings.s3_bucket,
                access_key_id=settings.s3_access_key_id,
                secret_access_key=settings.s3_secret_access_key,
                region=settings.s3_region,
                prefix=settings.s3_prefix,
            ),
        )
    if backend in _STORAGE_REGISTRY:
        return _STORAGE_REGISTRY[backend](settings)
    return LocalCASStore(settings.storage_dir)


@lru_cache(maxsize=1)
def get_plugin_registry() -> PluginRegistry:
    settings = get_settings()
    extra_raw = settings.extra_plugins_dir.strip()
    extra_dirs = [p for p in extra_raw.split(os.pathsep) if p.strip()] if extra_raw else []
    return PluginRegistry(settings.integrations_dir, extra_dirs=extra_dirs)
