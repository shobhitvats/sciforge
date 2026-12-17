"""Clean-room Hypergeometric Over-Representation Analysis (ORA) and BH-FDR CLI."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import math
from pathlib import Path
from typing import Any

from scipy.stats import hypergeom


def _benjamini_hochberg(p_values: list[float]) -> list[float]:
    n = len(p_values)
    if n == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda item: item[1])
    q_values = [1.0] * n
    prev = 1.0
    for rank_idx in range(n - 1, -1, -1):
        orig_idx, pval = indexed[rank_idx]
        rank = rank_idx + 1
        bh = min(prev, (pval * n) / rank)
        q_values[orig_idx] = min(1.0, bh)
        prev = q_values[orig_idx]
    return q_values


def _parse_rows(input_path: Path) -> list[dict[str, Any]]:
    raw = input_path.read_bytes()
    name = input_path.name.lower()
    if name.endswith(".gz"):
        raw = gzip.decompress(raw)
        name = name[:-3]
    text = raw.decode("utf-8", errors="replace")
    delim = "\t" if name.endswith((".tsv", ".tab")) else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    rows = [dict(row) for row in reader if row]
    if not rows:
        raise ValueError("Enrichment input table is empty.")

    fieldnames = set(rows[0].keys())
    if {"pathway", "overlap_count", "pathway_size", "query_size", "background_size"}.issubset(fieldnames):
        parsed = []
        for r in rows:
            parsed.append(
                {
                    "pathway": str(r["pathway"]).strip(),
                    "overlap": int(float(r["overlap_count"])),
                    "pathway_size": int(float(r["pathway_size"])),
                    "query_size": int(float(r["query_size"])),
                    "background_size": int(float(r["background_size"])),
                }
            )
        return parsed

    if {"pathway", "gene", "in_query"}.issubset(fieldnames):
        all_genes: set[str] = set()
        query_genes: set[str] = set()
        pathway_genes: dict[str, set[str]] = {}
        for r in rows:
            gene = str(r["gene"]).strip()
            pathway = str(r["pathway"]).strip()
            in_q = str(r["in_query"]).strip().lower() in {"1", "true", "yes", "y"}
            all_genes.add(gene)
            if in_q:
                query_genes.add(gene)
            pathway_genes.setdefault(pathway, set()).add(gene)
        bg = max(1, len(all_genes))
        q_sz = len(query_genes)
        return [
            {
                "pathway": pw,
                "overlap": len(genes & query_genes),
                "pathway_size": len(genes),
                "query_size": q_sz,
                "background_size": bg,
            }
            for pw, genes in pathway_genes.items()
        ]

    raise ValueError(
        "CSV/TSV must have either (pathway, overlap_count, pathway_size, query_size, background_size) "
        "or (pathway, gene, in_query) columns."
    )


def run_ora(input_path: Path, output_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    """Run Hypergeometric Over-Representation Analysis with Benjamini-Hochberg FDR control."""
    alpha = float(params.get("fdr_alpha", 0.05))
    min_overlap = int(params.get("min_overlap", 2))

    records = [r for r in _parse_rows(input_path) if r["overlap"] >= min_overlap]
    if not records:
        raise ValueError(f"No pathways satisfy min_overlap >= {min_overlap}.")

    p_values: list[float] = []
    fold_enrichments: list[float] = []
    for rec in records:
        k = rec["overlap"]
        M = rec["background_size"]
        n = rec["pathway_size"]
        N = rec["query_size"]
        if M <= 0 or n <= 0 or N <= 0 or k > n or k > N or n > M or N > M:
            raise ValueError(f"Invalid contingency counts for pathway '{rec['pathway']}'.")
        pval = float(hypergeom.sf(k - 1, M, n, N))
        expected = (n * N) / M
        fe = k / expected if expected > 0 else 0.0
        p_values.append(pval)
        fold_enrichments.append(fe)

    q_values = _benjamini_hochberg(p_values)
    results: list[dict[str, Any]] = []
    for rec, pval, qval, fe in zip(records, p_values, q_values, fold_enrichments, strict=False):
        results.append(
            {
                "pathway": rec["pathway"],
                "overlap": rec["overlap"],
                "pathway_size": rec["pathway_size"],
                "query_size": rec["query_size"],
                "background_size": rec["background_size"],
                "fold_enrichment": round(fe, 4),
                "p_value": round(pval, 8),
                "fdr_q_value": round(qval, 8),
                "neg_log10_fdr": round(-math.log10(max(qval, 1e-12)), 4),
                "significant": qval <= alpha,
            }
        )
    results.sort(key=lambda item: (item["fdr_q_value"], item["p_value"]))

    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "enriched_pathways.csv").open("w", newline="", encoding="utf-8") as handle:
        fieldnames = list(results[0].keys())
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)

    sig_count = sum(1 for item in results if item["significant"])
    top = results[0]
    summary = {
        "tested_pathways": len(results),
        "significant_pathways": sig_count,
        "fdr_alpha": alpha,
        "top_pathway": top["pathway"],
        "top_fdr_q_value": top["fdr_q_value"],
        "top_fold_enrichment": top["fold_enrichment"],
    }
    (output_dir / "ora_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    top_slice = list(reversed(results[:15]))
    plotly_spec = {
        "data": [
            {
                "type": "bar",
                "orientation": "h",
                "x": [item["neg_log10_fdr"] for item in top_slice],
                "y": [item["pathway"] for item in top_slice],
                "marker": {"color": ["#059669" if item["significant"] else "#64748b" for item in top_slice]},
            }
        ],
        "layout": {
            "title": f"Pathway Over-Representation (-log10 FDR, sig={sig_count}/{len(results)})",
            "xaxis": {"title": "-log10(BH FDR)"},
            "yaxis": {"title": "Pathway"},
            "margin": {"l": 200},
        },
    }
    (output_dir / "enrichment_dotplot.plotly.json").write_text(json.dumps(plotly_spec, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-room Pathway Enrichment ORA CLI")
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    summary = run_ora(Path(cfg["inputs"]["enrichment_table"]), Path(cfg["output_dir"]), cfg.get("parameters", {}))
    print(f"compbio_enrichment_ora completed: sig={summary['significant_pathways']}/{summary['tested_pathways']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
