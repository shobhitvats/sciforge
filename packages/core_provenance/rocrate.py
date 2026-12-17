"""Workflow Run RO-Crate (WRROC) JSON-LD metadata and ZIP archive packager."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class ROCrateArtifact:
    """File entry bundled or referenced inside a Workflow Run RO-Crate."""

    filename: str
    sha256: str
    byte_size: int
    media_format: str
    role: str  # "input" | "output"
    content_bytes: bytes | None = None


@dataclass(slots=True)
class ROCrateInput:
    """All metadata required to emit a standards-compliant Workflow Run RO-Crate."""

    run_id: str
    project_title: str
    plugin_key: str
    plugin_name: str
    plugin_version: str
    container_digest: str
    actor_name: str
    actor_email: str
    started_at: str
    completed_at: str
    status: str
    params: dict[str, Any]
    param_overrides: dict[str, Any]
    inputs: list[ROCrateArtifact] = field(default_factory=list)
    outputs: list[ROCrateArtifact] = field(default_factory=list)
    stdout_text: str = ""
    stderr_text: str = ""


def _serialized_params_bytes(crate: ROCrateInput) -> tuple[bytes, str]:
    params_payload = {
        "plugin_key": crate.plugin_key,
        "plugin_version": crate.plugin_version,
        "container_digest": crate.container_digest,
        "parameters": crate.params,
        "parameter_overrides": crate.param_overrides,
    }
    raw = json.dumps(params_payload, indent=2, sort_keys=True).encode("utf-8")
    return raw, hashlib.sha256(raw).hexdigest()


def build_rocrate_metadata(crate: ROCrateInput) -> dict[str, Any]:
    """Generate RO-Crate 1.1 / Workflow Run RO-Crate (WRROC) JSON-LD manifest."""
    _, params_sha = _serialized_params_bytes(crate)
    graph: list[dict[str, Any]] = [
        {
            "@id": "ro-crate-metadata.json",
            "@type": "CreativeWork",
            "conformsTo": {"@id": "https://w3id.org/ro/crate/1.1"},
            "about": {"@id": "./"},
        },
        {
            "@id": "./",
            "@type": "Dataset",
            "name": f"Workflow Run {crate.run_id} ({crate.plugin_name})",
            "description": f"Reproducible run executed inside SciPlatform project '{crate.project_title}'",
            "conformsTo": [
                {"@id": "https://w3id.org/ro/wfrun/process/0.1"},
                {"@id": "https://w3id.org/ro/wfrun/workflow/0.1"},
            ],
            "hasPart": [
                {"@id": "params.json"},
                {"@id": "SHA256SUMS"},
                {"@id": "logs/stdout.txt"},
                {"@id": "logs/stderr.txt"},
                *[{"@id": f"inputs/{art.filename}"} for art in crate.inputs],
                *[{"@id": f"outputs/{art.filename}"} for art in crate.outputs],
            ],
            "mentions": [{"@id": f"#run-{crate.run_id}"}],
        },
        {
            "@id": f"#agent-{crate.actor_email}",
            "@type": "Person",
            "name": crate.actor_name,
            "email": crate.actor_email,
        },
        {
            "@id": f"#software-{crate.plugin_key}-{crate.plugin_version}",
            "@type": ["SoftwareApplication", "ComputationalWorkflow"],
            "name": crate.plugin_name,
            "identifier": crate.plugin_key,
            "softwareVersion": crate.plugin_version,
            "containerImageDigest": crate.container_digest,
        },
        {
            "@id": f"#run-{crate.run_id}",
            "@type": "CreateAction",
            "name": f"{crate.plugin_key}@{crate.plugin_version}",
            "actionStatus": (
                "http://schema.org/CompletedActionStatus"
                if crate.status == "succeeded"
                else "http://schema.org/FailedActionStatus"
            ),
            "startTime": crate.started_at,
            "endTime": crate.completed_at,
            "agent": {"@id": f"#agent-{crate.actor_email}"},
            "instrument": {"@id": f"#software-{crate.plugin_key}-{crate.plugin_version}"},
            "object": [
                {"@id": "params.json"},
                *[{"@id": f"inputs/{art.filename}"} for art in crate.inputs],
            ],
            "result": [{"@id": f"outputs/{art.filename}"} for art in crate.outputs],
        },
        {
            "@id": "params.json",
            "@type": "File",
            "name": "Effective workflow parameters & explicit overrides",
            "encodingFormat": "application/json",
            "sha256": params_sha,
        },
        {
            "@id": "SHA256SUMS",
            "@type": "File",
            "name": "SHA-256 cryptographic checksums",
            "encodingFormat": "text/plain",
        },
        {"@id": "logs/stdout.txt", "@type": "File", "encodingFormat": "text/plain"},
        {"@id": "logs/stderr.txt", "@type": "File", "encodingFormat": "text/plain"},
    ]

    for prefix, items in (("inputs", crate.inputs), ("outputs", crate.outputs)):
        for art in items:
            graph.append(
                {
                    "@id": f"{prefix}/{art.filename}",
                    "@type": "File",
                    "name": art.filename,
                    "contentSize": art.byte_size,
                    "encodingFormat": art.media_format,
                    "sha256": art.sha256,
                }
            )

    return {
        "@context": [
            "https://w3id.org/ro/crate/1.1/context",
            {"containerImageDigest": "https://schema.org/softwareVersion"},
        ],
        "@graph": graph,
    }


def build_workflow_run_rocrate_zip(crate: ROCrateInput, mode: str = "full") -> bytes:
    """Package Workflow Run RO-Crate into a deterministic in-memory ZIP archive."""
    metadata = build_rocrate_metadata(crate)
    params_bytes, params_sha = _serialized_params_bytes(crate)
    checksum_lines = [f"{params_sha}  params.json"] + [
        f"{art.sha256}  inputs/{art.filename}" for art in crate.inputs
    ] + [
        f"{art.sha256}  outputs/{art.filename}" for art in crate.outputs
    ]

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("ro-crate-metadata.json", json.dumps(metadata, indent=2, sort_keys=True))
        zf.writestr("params.json", params_bytes)
        zf.writestr("SHA256SUMS", "\n".join(checksum_lines) + ("\n" if checksum_lines else ""))
        zf.writestr("logs/stdout.txt", crate.stdout_text)
        zf.writestr("logs/stderr.txt", crate.stderr_text)
        if mode == "full":
            for prefix, items in (("inputs", crate.inputs), ("outputs", crate.outputs)):
                for art in items:
                    if art.content_bytes is not None:
                        zf.writestr(f"{prefix}/{art.filename}", art.content_bytes)
    return buf.getvalue()


@dataclass(slots=True)
class ROCrateVerificationResult:
    """Result of offline cryptographic & structural WRROC ZIP verification."""

    is_valid: bool
    run_id: str | None
    verified_files: int
    errors: list[str]


def verify_workflow_run_rocrate_zip(zip_bytes: bytes) -> ROCrateVerificationResult:
    """Verify RO-Crate 1.1 / WRROC structure and SHA256SUMS + @graph file digests."""
    errors: list[str] = []
    run_id: str | None = None
    verified_files = 0

    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes), mode="r")
    except zipfile.BadZipFile as exc:
        return ROCrateVerificationResult(is_valid=False, run_id=None, verified_files=0, errors=[f"Bad ZIP: {exc}"])

    with zf:
        names = set(zf.namelist())
        for req in ("ro-crate-metadata.json", "params.json", "SHA256SUMS"):
            if req not in names:
                errors.append(f"Missing required archive entry: {req}")
        if errors:
            return ROCrateVerificationResult(is_valid=False, run_id=None, verified_files=0, errors=errors)

        try:
            meta = json.loads(zf.read("ro-crate-metadata.json").decode("utf-8"))
        except Exception as exc:
            errors.append(f"Invalid ro-crate-metadata.json: {exc}")
            meta = {}

        graph = meta.get("@graph", []) if isinstance(meta, dict) else []
        if not isinstance(graph, list):
            errors.append("RO-Crate @graph is not a list.")
            graph = []

        nodes_by_id = {
            str(node.get("@id")): node for node in graph if isinstance(node, dict) and node.get("@id")
        }
        if "ro-crate-metadata.json" not in nodes_by_id:
            errors.append("Missing ro-crate-metadata.json descriptor node in @graph.")
        if "./" not in nodes_by_id:
            errors.append("Missing root dataset './' node in @graph.")

        for nid, node in nodes_by_id.items():
            if nid.startswith("#run-") and node.get("@type") == "CreateAction":
                run_id = nid.removeprefix("#run-")
                break
        if run_id is None:
            errors.append("Missing CreateAction '#run-*' provenance node in @graph.")

        try:
            json.loads(zf.read("params.json").decode("utf-8"))
        except Exception as exc:
            errors.append(f"Invalid params.json: {exc}")

        sums_raw = zf.read("SHA256SUMS").decode("utf-8", errors="replace").splitlines()
        for line in sums_raw:
            stripped = line.strip()
            if not stripped:
                continue
            parts = stripped.split(maxsplit=1)
            if len(parts) != 2:
                errors.append(f"Malformed SHA256SUMS line: {stripped}")
                continue
            expected_sha, rel_path = parts[0].lower(), parts[1].strip()
            graph_node = nodes_by_id.get(rel_path)
            if graph_node is None:
                errors.append(f"SHA256SUMS entry '{rel_path}' missing from RO-Crate @graph.")
            elif str(graph_node.get("sha256", "")).lower() != expected_sha:
                errors.append(
                    f"Metadata digest mismatch for '{rel_path}': "
                    f"graph={graph_node.get('sha256')} vs SHA256SUMS={expected_sha}"
                )

            if rel_path in names:
                actual_sha = hashlib.sha256(zf.read(rel_path)).hexdigest().lower()
                if actual_sha != expected_sha:
                    errors.append(
                        f"Checksum mismatch for '{rel_path}': expected {expected_sha}, got {actual_sha}"
                    )
                else:
                    verified_files += 1

    return ROCrateVerificationResult(
        is_valid=len(errors) == 0,
        run_id=run_id,
        verified_files=verified_files,
        errors=errors,
    )
