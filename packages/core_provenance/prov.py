"""W3C PROV-O JSON-LD provenance graph generator."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class ProvenanceGraph:
    """In-memory representation of a W3C PROV-O graph."""

    nodes: list[dict[str, Any]]
    edges: list[dict[str, Any]]

    def to_jsonld(self) -> dict[str, Any]:
        """Serialize as W3C PROV-O compatible JSON-LD."""
        return {
            "@context": {
                "prov": "http://www.w3.org/ns/prov#",
                "xsd": "http://www.w3.org/2001/XMLSchema#",
                "sci": "https://sciplatform.io/ns/prov#",
            },
            "nodes": self.nodes,
            "edges": self.edges,
        }


def build_prov_graph(
    *,
    run_id: str,
    project_id: str,
    plugin_key: str,
    plugin_version: str,
    actor_email: str,
    started_at: str | None,
    completed_at: str | None,
    params: dict[str, Any],
    inputs: list[dict[str, Any]],
    outputs: list[dict[str, Any]],
    parent_run_id: str | None = None,
) -> ProvenanceGraph:
    """Construct W3C PROV-O Entity/Activity/Agent nodes and derivation edges."""
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []

    activity_id = f"urn:sciplatform:run:{run_id}"
    agent_user_id = f"urn:sciplatform:user:{actor_email}"
    agent_sw_id = f"urn:sciplatform:plugin:{plugin_key}@{plugin_version}"
    params_entity_id = f"urn:sciplatform:params:{run_id}"

    nodes.append(
        {
            "id": activity_id,
            "type": "prov:Activity",
            "project_id": project_id,
            "startedAtTime": started_at,
            "endedAtTime": completed_at,
        }
    )
    nodes.append({"id": agent_user_id, "type": "prov:Agent", "role": "researcher", "email": actor_email})
    nodes.append(
        {
            "id": agent_sw_id,
            "type": "prov:SoftwareAgent",
            "plugin_key": plugin_key,
            "version": plugin_version,
        }
    )
    nodes.append({"id": params_entity_id, "type": "prov:Entity", "role": "parameters", "value": params})

    edges.append({"subject": activity_id, "predicate": "prov:wasAssociatedWith", "object": agent_user_id})
    edges.append({"subject": activity_id, "predicate": "prov:wasAssociatedWith", "object": agent_sw_id})
    edges.append({"subject": activity_id, "predicate": "prov:used", "object": params_entity_id})

    if parent_run_id:
        edges.append(
            {
                "subject": activity_id,
                "predicate": "prov:wasInformedBy",
                "object": f"urn:sciplatform:run:{parent_run_id}",
            }
        )

    for item in inputs:
        eid = f"urn:sciplatform:sha256:{item['sha256']}"
        nodes.append(
            {
                "id": eid,
                "type": "prov:Entity",
                "role": "input_dataset",
                "filename": item["filename"],
                "sha256": item["sha256"],
                "format": item.get("format", "unknown"),
            }
        )
        edges.append({"subject": activity_id, "predicate": "prov:used", "object": eid})

    for item in outputs:
        oid = f"urn:sciplatform:sha256:{item['sha256']}"
        nodes.append(
            {
                "id": oid,
                "type": "prov:Entity",
                "role": "output_artifact",
                "filename": item["filename"],
                "sha256": item["sha256"],
                "format": item.get("format", "unknown"),
            }
        )
        edges.append({"subject": oid, "predicate": "prov:wasGeneratedBy", "object": activity_id})
        for inp in inputs:
            edges.append(
                {
                    "subject": oid,
                    "predicate": "prov:wasDerivedFrom",
                    "object": f"urn:sciplatform:sha256:{inp['sha256']}",
                }
            )

    return ProvenanceGraph(nodes=nodes, edges=edges)
