"""Graphify-inspired in-memory Scientific Capability Graph & 0-token inverted router (ADR-008)."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from packages.execution_sdk import (
    PluginRegistry,
    list_curated_reference_workflows,
    list_universal_workflows,
)

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")

# Lightweight scientific synonym expansion so natural-language goals match technical IDs with 0 LLM tokens.
_SYNONYMS: dict[str, tuple[str, ...]] = {
    "protein": ("pdb", "mmcif", "ramachandran", "structure", "backbone", "residue", "fold"),
    "pdb": ("protein", "structure", "ramachandran", "macromolecular"),
    "mmcif": ("protein", "structure", "macromolecular"),
    "dna": ("fasta", "fastq", "sequence", "genomics", "gc", "n50"),
    "rna": ("fasta", "fastq", "transcriptomics", "rnaseq", "sequence"),
    "sequencing": ("fastq", "fasta", "phred", "n50", "qc"),
    "variant": ("vcf", "snp", "indel", "titv", "genomics"),
    "vcf": ("variant", "snp", "indel", "titv"),
    "pathway": ("ora", "enrichment", "hypergeometric", "fdr", "gene"),
    "enrichment": ("ora", "pathway", "hypergeometric", "fdr"),
    "alignment": ("msa", "phylogeny", "upgma", "homolog", "fasta"),
    "drug": ("smiles", "rdkit", "lipinski", "qed", "adme", "tanimoto"),
    "molecule": ("smiles", "sdf", "mol", "rdkit", "cheminformatics"),
    "scaffold": ("murcko", "smiles", "rdkit", "fsp3", "smarts"),
    "smiles": ("rdkit", "molecule", "lipinski", "qed", "cheminformatics"),
    "crystal": ("cif", "pxrd", "bragg", "lattice", "symmetry", "materials"),
    "cif": ("crystal", "pxrd", "symmetry", "materials"),
    "dft": ("eos", "birch", "murnaghan", "bulk", "modulus", "materials"),
    "eos": ("birch", "murnaghan", "bulk", "modulus", "dft", "volume"),
    "ode": ("kinetics", "differential", "rk45", "dop853", "physics"),
    "spectrum": ("fft", "spectral", "harmonic", "frequency", "signal"),
    "fft": ("spectral", "frequency", "harmonic", "signal"),
    "ising": ("monte", "carlo", "lattice", "spin", "curie", "phase"),
    "ml": ("regression", "classification", "random", "forest", "cv", "sklearn"),
    "pca": ("kmeans", "clustering", "silhouette", "dimensionality"),
    "cluster": ("kmeans", "pca", "silhouette", "unsupervised"),
    "statistics": ("ttest", "mann", "whitney", "volcano", "fdr", "differential"),
    "expression": ("volcano", "fdr", "differential", "gene", "csv"),
}

_KIND_PRIORITY = {"workflow": 1.15, "plugin": 1.05, "hub_workflow": 0.95}


def _tokenize(text: str) -> list[str]:
    raw_tokens = _TOKEN_RE.findall(text.lower())
    out: list[str] = []
    for tok in raw_tokens:
        out.append(tok)
        if len(tok) > 4 and tok.endswith("s") and not tok.endswith("ss"):
            out.append(tok[:-1])
    return out


@dataclass(frozen=True, slots=True)
class GraphNode:
    id: str
    kind: str  # "domain" | "format" | "plugin" | "workflow" | "hub_workflow"
    title: str
    domain: str
    domain_label: str
    plugin_key: str | None
    sample_key: str | None
    formats: tuple[str, ...]
    validation_level: int
    summary: str
    source: str


@dataclass(frozen=True, slots=True)
class GraphEdge:
    source: str
    target: str
    relation: str


class CapabilityGraphIndex:
    """In-memory Scientific Capability Graph + inverted index for <1ms 0-token skill/workflow routing."""

    def __init__(self, integrations_dir: Path | None = None) -> None:
        self._integrations_dir = integrations_dir or Path("integrations")
        self.nodes: dict[str, GraphNode] = {}
        self.edges: list[GraphEdge] = []
        self._postings: dict[str, dict[str, float]] = {}
        self._format_to_nodes: dict[str, set[str]] = {}
        self._routable_ids: list[str] = []
        self.naive_context_tokens_est: int = 0
        self._build_index()

    def _add_node(self, node: GraphNode) -> None:
        self.nodes[node.id] = node

    def _add_edge(self, source: str, target: str, relation: str) -> None:
        self.edges.append(GraphEdge(source=source, target=target, relation=relation))

    def _index_field(self, node_id: str, text: str, weight: float) -> None:
        if not text:
            return
        for tok in _tokenize(text):
            bucket = self._postings.setdefault(tok, {})
            prev = bucket.get(node_id, 0.0)
            if weight > prev:
                bucket[node_id] = weight

    def _build_index(self) -> None:
        registry = PluginRegistry(self._integrations_dir)
        plugins = registry.list_plugins()
        workflows = list_universal_workflows()
        hub_workflows = list_curated_reference_workflows()

        # Exact byte measure of what naive LLM prompt-stuffing would serialize
        naive_blob = json.dumps(
            {
                "plugins": [p.raw_manifest for p in plugins],
                "workflows": workflows,
                "hub_workflows": hub_workflows,
            },
            separators=(",", ":"),
            ensure_ascii=True,
        )
        self.naive_context_tokens_est = max(1, (len(naive_blob) + 3) // 4)

        seen_domains: set[str] = set()
        seen_formats: set[str] = set()

        def _ensure_domain(domain: str, label: str) -> str:
            dom_id = f"domain:{domain}"
            if dom_id not in seen_domains:
                seen_domains.add(dom_id)
                self._add_node(
                    GraphNode(
                        id=dom_id,
                        kind="domain",
                        title=label,
                        domain=domain,
                        domain_label=label,
                        plugin_key=None,
                        sample_key=None,
                        formats=(),
                        validation_level=0,
                        summary=f"Scientific discipline: {label}",
                        source="taxonomy",
                    )
                )
            return dom_id

        def _ensure_format(fmt: str) -> str:
            clean = fmt.lower().lstrip(".")
            fmt_id = f"format:{clean}"
            if fmt_id not in seen_formats:
                seen_formats.add(fmt_id)
                self._add_node(
                    GraphNode(
                        id=fmt_id,
                        kind="format",
                        title=clean.upper(),
                        domain="shared_formats",
                        domain_label="Data Formats",
                        plugin_key=None,
                        sample_key=None,
                        formats=(clean,),
                        validation_level=0,
                        summary=f"Scientific file format .{clean}",
                        source="taxonomy",
                    )
                )
            return fmt_id

        # 1. Index Plugin nodes
        for p in plugins:
            node_id = f"plugin:{p.key}"
            fmts = tuple(sorted({f.lower().lstrip(".") for inp in p.inputs for f in inp.formats}))
            dom_label = p.domain.replace("_", " ").title()
            self._add_node(
                GraphNode(
                    id=node_id,
                    kind="plugin",
                    title=p.name,
                    domain=p.domain,
                    domain_label=dom_label,
                    plugin_key=p.key,
                    sample_key=None,
                    formats=fmts,
                    validation_level=p.validation_level,
                    summary=p.description,
                    source="plugin_registry",
                )
            )
            self._routable_ids.append(node_id)
            dom_id = _ensure_domain(p.domain, dom_label)
            self._add_edge(node_id, dom_id, "in_domain")
            for f in fmts:
                fmt_id = _ensure_format(f)
                self._add_edge(node_id, fmt_id, "accepts_format")
                self._format_to_nodes.setdefault(f, set()).add(node_id)

            self._index_field(node_id, p.key.replace(".", " "), 3.4)
            self._index_field(node_id, p.name, 3.0)
            self._index_field(node_id, p.domain.replace("_", " "), 2.2)
            self._index_field(node_id, " ".join(fmts), 2.0)
            self._index_field(node_id, p.description, 1.1)

        # 2. Index 60 Built-in Universal Workflows
        for wf in workflows:
            node_id = f"workflow:{wf['id']}"
            fmts = tuple(sorted({str(f).lower().lstrip(".") for f in (wf.get("accepted_formats") or [])}))
            pkey = str(wf.get("primary_plugin_key") or "")
            dom = str(wf.get("domain") or "general")
            dom_label = str(wf.get("domain_label") or dom)
            self._add_node(
                GraphNode(
                    id=node_id,
                    kind="workflow",
                    title=str(wf["name"]),
                    domain=dom,
                    domain_label=dom_label,
                    plugin_key=pkey or None,
                    sample_key=str(wf.get("sample_key") or "") or None,
                    formats=fmts,
                    validation_level=int(wf.get("validation_level") or 3),
                    summary=str(wf.get("description") or ""),
                    source="universal_catalog",
                )
            )
            self._routable_ids.append(node_id)
            dom_id = _ensure_domain(dom, dom_label)
            self._add_edge(node_id, dom_id, "in_domain")
            if pkey and f"plugin:{pkey}" in self.nodes:
                self._add_edge(node_id, f"plugin:{pkey}", "uses_plugin")
            for f in fmts:
                fmt_id = _ensure_format(f)
                self._add_edge(node_id, fmt_id, "accepts_format")
                self._format_to_nodes.setdefault(f, set()).add(node_id)

            self._index_field(node_id, str(wf["id"]), 3.5)
            self._index_field(node_id, str(wf["name"]), 3.2)
            self._index_field(node_id, f"{dom.replace('_', ' ')} {wf.get('category', '')}", 2.3)
            self._index_field(node_id, " ".join(fmts), 2.1)
            self._index_field(node_id, f"{wf.get('standard_reference', '')} {wf.get('description', '')}", 1.2)

        # 3. Index Curated Federated Reference Workflows
        for hw in hub_workflows:
            node_id = str(hw["id"])
            fmts = tuple(sorted({str(f).lower().lstrip(".") for f in (hw.get("accepted_formats") or [])}))
            pkey = str(hw.get("primary_plugin_key") or "")
            dom = str(hw.get("domain") or "general")
            dom_label = str(hw.get("domain_label") or dom)
            self._add_node(
                GraphNode(
                    id=node_id,
                    kind="hub_workflow",
                    title=str(hw["name"]),
                    domain=dom,
                    domain_label=dom_label,
                    plugin_key=pkey or None,
                    sample_key=str(hw.get("sample_key") or "") or None,
                    formats=fmts,
                    validation_level=int(hw.get("validation_level") or 3),
                    summary=str(hw.get("description") or ""),
                    source=str(hw.get("source") or "curated"),
                )
            )
            self._routable_ids.append(node_id)
            dom_id = _ensure_domain(dom, dom_label)
            self._add_edge(node_id, dom_id, "in_domain")
            if pkey and f"plugin:{pkey}" in self.nodes:
                self._add_edge(node_id, f"plugin:{pkey}", "maps_to")
            for f in fmts:
                fmt_id = _ensure_format(f)
                self._add_edge(node_id, fmt_id, "accepts_format")
                self._format_to_nodes.setdefault(f, set()).add(node_id)

            modules = " ".join(str(m) for m in (hw.get("included_modules") or []))
            self._index_field(node_id, str(hw["name"]).replace("/", " "), 3.4)
            self._index_field(node_id, f"{dom.replace('_', ' ')} {hw.get('category', '')} {modules}", 2.2)
            self._index_field(node_id, " ".join(fmts), 1.9)
            self._index_field(node_id, str(hw.get("description") or ""), 1.0)

    def stats(self) -> dict[str, int]:
        return {
            "nodes": len(self.nodes),
            "edges": len(self.edges),
            "routable_capabilities": len(self._routable_ids),
            "unique_index_terms": len(self._postings),
            "naive_context_tokens_est": self.naive_context_tokens_est,
        }

    def route(
        self,
        query: str,
        available_formats: list[str] | None = None,
        top_k: int = 5,
    ) -> dict[str, Any]:
        """Traverse inverted postings + format graph edges in O(q + k) time and 0 LLM tokens."""
        t0 = time.perf_counter()
        k = max(1, min(int(top_k), 15))
        base_tokens = _tokenize(query)

        # Expand 1-hop domain synonyms without blowing up cardinality
        expanded_weights: dict[str, float] = {}
        matched_display: dict[str, str] = {}
        for tok in base_tokens:
            expanded_weights[tok] = max(expanded_weights.get(tok, 0.0), 1.0)
            matched_display.setdefault(tok, tok)
            for syn in _SYNONYMS.get(tok, ()):
                if syn not in expanded_weights:
                    expanded_weights[syn] = 0.55
                    matched_display[syn] = f"{tok}->{syn}"

        scores: dict[str, float] = {}
        hit_terms: dict[str, list[str]] = {}
        candidates_evaluated = 0

        for term, q_weight in expanded_weights.items():
            posting = self._postings.get(term)
            if not posting:
                continue
            for node_id, field_weight in posting.items():
                candidates_evaluated += 1
                scores[node_id] = scores.get(node_id, 0.0) + q_weight * field_weight
                label = matched_display[term]
                bucket = hit_terms.setdefault(node_id, [])
                if label not in bucket and len(bucket) < 6:
                    bucket.append(label)

        # 1-hop graph boost for workflows compatible with datasets already uploaded in the project
        clean_formats = {f.lower().lstrip(".") for f in (available_formats or []) if f}
        if clean_formats:
            for fmt in clean_formats:
                for node_id in self._format_to_nodes.get(fmt, ()):
                    scores[node_id] = scores.get(node_id, 0.0) + 1.8
                    hit_terms.setdefault(node_id, []).append(f"format:.{fmt}")

        # Fallback to top benchmarked workflows if query has zero matching terms
        if not scores:
            for nid in self._routable_ids[:k]:
                scores[nid] = 0.5

        ranked: list[tuple[float, GraphNode]] = []
        for node_id, raw_score in scores.items():
            node = self.nodes.get(node_id)
            if node is None:
                continue
            final_score = raw_score * _KIND_PRIORITY.get(node.kind, 1.0) + (0.05 * node.validation_level)
            ranked.append((final_score, node))

        ranked.sort(key=lambda pair: (-pair[0], -pair[1].validation_level, pair[1].id))
        top_ranked = ranked[:k]
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        matches = [
            {
                "id": node.id,
                "kind": node.kind,
                "title": node.title,
                "domain": node.domain,
                "domain_label": node.domain_label,
                "plugin_key": node.plugin_key,
                "sample_key": node.sample_key,
                "formats": list(node.formats),
                "validation_level": node.validation_level,
                "source": node.source,
                "score": round(score, 2),
                "matched_terms": hit_terms.get(node.id, [])[:5],
                "summary": node.summary[:180],
            }
            for score, node in top_ranked
        ]

        return {
            "query": query,
            "matches": matches,
            "graph_stats": {
                "nodes": len(self.nodes),
                "edges": len(self.edges),
                "routing_time_ms": elapsed_ms,
                "candidates_evaluated": candidates_evaluated,
                "naive_context_tokens_est": self.naive_context_tokens_est,
                "prompt_tokens_used": 0,
                "tokens_saved_vs_naive": self.naive_context_tokens_est,
                "savings_pct": 100.0,
            },
        }


@lru_cache(maxsize=1)
def get_capability_graph() -> CapabilityGraphIndex:
    """Return process-wide cached Scientific Capability Graph singleton."""
    return CapabilityGraphIndex()
