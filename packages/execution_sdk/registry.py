"""Declarative plugin.yaml discovery and parameter JSON Schema validation."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from .models import PluginInputSpec, PluginManifest, PluginOutputSpec


class PluginRegistry:
    """Loads, validates, and indexes versioned scientific plugins from disk."""

    def __init__(self, integrations_dir: Path | str, extra_dirs: Sequence[Path | str] | None = None) -> None:
        self.integrations_dir = Path(integrations_dir).resolve()
        self.extra_dirs = [Path(d).resolve() for d in (extra_dirs or []) if str(d).strip()]
        self._plugins: dict[tuple[str, str], PluginManifest] = {}
        self.reload()

    def reload(self) -> None:
        self._plugins.clear()
        for root_dir in [self.integrations_dir, *self.extra_dirs]:
            if not root_dir.exists():
                continue
            for manifest_path in sorted(root_dir.glob("*/plugin.yaml")):
                data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
                manifest = self._parse_manifest(data, manifest_path.parent)
                self._plugins[(manifest.key, manifest.version)] = manifest

    def _parse_manifest(self, data: dict[str, Any], plugin_dir: Path) -> PluginManifest:
        meta = data["metadata"]
        runtime = data["runtime"]
        val = meta.get("validation", {})
        res = runtime.get("resources", {})
        inputs = [
            PluginInputSpec(
                name=inp["name"],
                label=inp.get("label", inp["name"]),
                formats=[f.lower() for f in inp["formats"]],
                required=bool(inp.get("required", True)),
                multiple=bool(inp.get("multiple", False)),
            )
            for inp in data.get("inputs", [])
        ]
        outputs = [
            PluginOutputSpec(
                name=out["name"],
                filename=out["filename"],
                format=out["format"].lower(),
                role=out.get("role", "artifact"),
            )
            for out in data.get("outputs", [])
        ]
        return PluginManifest(
            key=meta["key"],
            version=str(meta["version"]),
            name=meta["name"],
            description=meta.get("description", ""),
            domain=meta["domain"],
            license_spdx=meta.get("license", "Apache-2.0"),
            validation_level=int(val.get("level", 1)),
            reference_dataset_ids=[str(x) for x in val.get("reference_dataset_ids", [])],
            adapter=runtime.get("adapter", "local_subprocess"),
            image=runtime.get("image", "local/python3.12"),
            entrypoint=[str(x) for x in runtime["entrypoint"]],
            default_cpus=int(res.get("default_cpus", 1)),
            default_memory_mb=int(res.get("default_memory_mb", 1024)),
            inputs=inputs,
            outputs=outputs,
            parameters_schema=data.get("parameters_schema", {"type": "object", "properties": {}}),
            plugin_dir=plugin_dir,
            raw_manifest=data,
        )

    def list_plugins(self, domain: str | None = None) -> list[PluginManifest]:
        items = list(self._plugins.values())
        if domain:
            items = [p for p in items if p.domain == domain]
        return sorted(items, key=lambda p: (p.domain, p.key, p.version))

    def get(self, key: str, version: str | None = None) -> PluginManifest:
        if version:
            if (key, version) not in self._plugins:
                raise KeyError(f"Plugin '{key}@{version}' not found.")
            return self._plugins[(key, version)]
        matches = [p for (k, _), p in self._plugins.items() if k == key]
        if not matches:
            raise KeyError(f"Plugin '{key}' not found.")
        return sorted(matches, key=lambda p: p.version)[-1]

    def resolve_and_validate_params(
        self, plugin: PluginManifest, raw_params: dict[str, Any]
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Merge plugin schema defaults with user overrides and validate via JSON Schema."""
        props = plugin.parameters_schema.get("properties", {})
        defaults = {k: v["default"] for k, v in props.items() if "default" in v}
        effective = {**defaults, **raw_params}
        jsonschema.validate(instance=effective, schema=plugin.parameters_schema)
        overrides = {
            k: v for k, v in effective.items() if k not in defaults or defaults[k] != v
        }
        return effective, overrides
