"""Clean-room pairwise sequence alignment, distance matrix, and UPGMA tree builder."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
from pathlib import Path
from typing import Any

import numpy as np
from Bio import Align, SeqIO
from scipy.cluster.hierarchy import linkage, to_tree


def _load_sequences(path: Path) -> list[tuple[str, str]]:
    raw = path.read_bytes()
    text = gzip.decompress(raw).decode("utf-8", errors="replace") if path.name.lower().endswith(".gz") else raw.decode(
        "utf-8", errors="replace"
    )
    records = [(rec.id, str(rec.seq).upper()) for rec in SeqIO.parse(io.StringIO(text), "fasta") if len(rec.seq) > 0]
    if len(records) < 3:
        raise ValueError("Phylogenetic distance analysis requires at least 3 FASTA sequences.")
    return records


def _to_newick(node: Any, labels: list[str]) -> str:
    if node.is_leaf():
        return str(labels[int(node.id)])
    left_branch = max(0.0, (node.dist - node.left.dist) / 2.0)
    right_branch = max(0.0, (node.dist - node.right.dist) / 2.0)
    return f"({_to_newick(node.left, labels)}:{left_branch:.5f},{_to_newick(node.right, labels)}:{right_branch:.5f})"


def run_msa_phylogeny(input_path: Path, output_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    """Compute pairwise alignment identities, evolutionary distances, and Newick UPGMA tree."""
    mode = str(params.get("mode", "global"))
    match_score = float(params.get("match_score", 2.0))
    mismatch_score = float(params.get("mismatch_score", -1.0))
    method = str(params.get("clustering_method", "average"))

    records = _load_sequences(input_path)
    labels = [r[0] for r in records]
    seqs = [r[1] for r in records]
    n = len(records)

    aligner = Align.PairwiseAligner()
    aligner.mode = mode
    aligner.match_score = match_score
    aligner.mismatch_score = mismatch_score
    aligner.open_gap_score = -2.0
    aligner.extend_gap_score = -0.5

    id_mat = np.ones((n, n), dtype=float)
    dist_mat = np.zeros((n, n), dtype=float)
    condensed_dists: list[float] = []

    for i in range(n):
        for j in range(i + 1, n):
            aln = next(iter(aligner.align(seqs[i], seqs[j])))
            aligned_a, aligned_b = aln[0], aln[1]
            span = max(1, len(aligned_a))
            matches = sum(1 for a, b in zip(aligned_a, aligned_b, strict=False) if a == b and a != "-")
            identity = matches / span
            p_dist = max(0.0, 1.0 - identity)
            id_mat[i, j] = id_mat[j, i] = round(identity * 100.0, 3)
            dist_mat[i, j] = dist_mat[j, i] = round(p_dist, 5)
            condensed_dists.append(p_dist)

    Z = linkage(np.asarray(condensed_dists, dtype=float), method=method)
    root = to_tree(Z, rd=False)
    newick = f"{_to_newick(root, labels)};"

    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "distance_matrix.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["sequence_id", *labels])
        for idx, lab in enumerate(labels):
            writer.writerow([lab, *[f"{dist_mat[idx, j]:.5f}" for j in range(n)]])

    upper_vals = [float(id_mat[i, j]) for i in range(n) for j in range(i + 1, n)]
    summary: dict[str, Any] = {
        "sequence_count": n,
        "alignment_mode": mode,
        "clustering_method": method,
        "mean_pairwise_identity_pct": round(sum(upper_vals) / max(1, len(upper_vals)), 3),
        "min_pairwise_identity_pct": round(min(upper_vals), 3),
        "max_pairwise_identity_pct": round(max(upper_vals), 3),
        "newick_tree": newick,
    }
    (output_dir / "phylogeny_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    plotly_spec = {
        "data": [
            {
                "type": "heatmap",
                "z": id_mat.tolist(),
                "x": labels,
                "y": labels,
                "colorscale": "Viridis",
                "colorbar": {"title": "% Identity"},
            }
        ],
        "layout": {
            "title": f"Pairwise Sequence Identity Matrix (n={n}, {method})",
            "xaxis": {"title": "Sequence"},
            "yaxis": {"title": "Sequence", "autorange": "reversed"},
        },
    }
    (output_dir / "identity_heatmap.plotly.json").write_text(json.dumps(plotly_spec, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-room MSA & Phylogeny CLI")
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    summary = run_msa_phylogeny(
        Path(cfg["inputs"]["sequences_fasta"]), Path(cfg["output_dir"]), cfg.get("parameters", {})
    )
    print(f"compbio_msa_phylogeny completed: seqs={summary['sequence_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
