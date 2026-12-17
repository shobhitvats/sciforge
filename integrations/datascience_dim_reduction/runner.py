"""Clean-room StandardScaler, PCA projection, K-Means clustering, and silhouette score CLI."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
from pathlib import Path
from typing import Any

import polars as pl
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler


def run_dim_reduction(input_path: Path, output_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    """Run standardization, 2D+ PCA projection, and K-Means clustering with silhouette quality."""
    n_clusters = int(params.get("n_clusters", 3))
    standardize = bool(params.get("standardize", True))
    seed = int(params.get("random_seed", 42))

    raw = input_path.read_bytes()
    name = input_path.name.lower()
    if name.endswith(".gz"):
        raw = gzip.decompress(raw)
        name = name[:-3]
    text = raw.decode("utf-8", errors="replace")
    delim = "\t" if name.endswith((".tsv", ".tab")) else ","
    df = pl.read_csv(io.StringIO(text), separator=delim)

    numeric_cols = [col for col, dtype in zip(df.columns, df.dtypes, strict=False) if dtype.is_numeric()]
    if len(numeric_cols) < 2:
        raise ValueError("PCA/K-Means clustering requires at least 2 numeric columns.")

    label_cols = [c for c in df.columns if c not in numeric_cols]
    clean_df = df.select(label_cols[:1] + numeric_cols).drop_nulls(subset=numeric_cols)
    if clean_df.height < max(6, n_clusters + 2):
        min_rows = max(6, n_clusters + 2)
        raise ValueError(f"Need at least {min_rows} complete numeric rows for PCA + {n_clusters} clusters.")

    X = clean_df.select(numeric_cols).to_numpy().astype(float)
    X_proc = StandardScaler().fit_transform(X) if standardize else X

    n_comp = min(3, X_proc.shape[1], X_proc.shape[0])
    pca = PCA(n_components=n_comp, random_state=seed)
    coords = pca.fit_transform(X_proc)

    kmeans = KMeans(n_clusters=n_clusters, n_init="auto", random_state=seed)
    labels = kmeans.fit_predict(X_proc)
    sil = float(silhouette_score(X_proc, labels)) if len(set(labels.tolist())) > 1 else 0.0

    sample_ids = (
        [str(v) for v in clean_df.get_column(label_cols[0]).to_list()]
        if label_cols
        else [f"row_{i+1}" for i in range(clean_df.height)]
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for idx in range(clean_df.height):
        rows.append(
            {
                "sample_id": sample_ids[idx],
                "cluster": int(labels[idx]),
                "pc1": round(float(coords[idx, 0]), 5),
                "pc2": round(float(coords[idx, 1]), 5) if n_comp >= 2 else 0.0,
                "pc3": round(float(coords[idx, 2]), 5) if n_comp >= 3 else 0.0,
            }
        )

    with (output_dir / "pca_projection.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    var_ratios = [round(float(v), 5) for v in pca.explained_variance_ratio_]
    cum_var_2d = round(sum(var_ratios[:2]), 4)
    summary = {
        "row_count": int(clean_df.height),
        "feature_count": len(numeric_cols),
        "features": numeric_cols,
        "n_clusters": n_clusters,
        "silhouette_score": round(sil, 4),
        "pc1_explained_variance": var_ratios[0],
        "pc2_explained_variance": var_ratios[1] if len(var_ratios) > 1 else 0.0,
        "cumulative_2d_variance": cum_var_2d,
        "inertia": round(float(kmeans.inertia_), 4),
    }
    (output_dir / "pca_cluster_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    palette = ["#0e7490", "#059669", "#d97706", "#7c3aed", "#dc2626", "#2563eb", "#db2777", "#65a30d"]
    traces = []
    for c_idx in range(n_clusters):
        members = [r for r in rows if r["cluster"] == c_idx]
        traces.append(
            {
                "type": "scatter",
                "mode": "markers",
                "name": f"Cluster {c_idx}",
                "x": [m["pc1"] for m in members],
                "y": [m["pc2"] for m in members],
                "text": [m["sample_id"] for m in members],
                "marker": {"size": 9, "color": palette[c_idx % len(palette)], "opacity": 0.88},
            }
        )

    plotly_spec = {
        "data": traces,
        "layout": {
            "title": (
                f"PCA Projection & K-Means (k={n_clusters}, Silhouette={sil:.3f}, "
                f"Var={cum_var_2d * 100:.1f}%)"
            ),
            "xaxis": {"title": f"PC1 ({var_ratios[0]*100:.1f}% var)"},
            "yaxis": {"title": f"PC2 ({(var_ratios[1] if len(var_ratios) > 1 else 0)*100:.1f}% var)"},
        },
    }
    (output_dir / "pca_clusters.plotly.json").write_text(json.dumps(plotly_spec, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-room PCA & K-Means Clustering CLI")
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    summary = run_dim_reduction(
        Path(cfg["inputs"]["matrix_table"]), Path(cfg["output_dir"]), cfg.get("parameters", {})
    )
    print(f"datascience_dim_reduction completed: k={summary['n_clusters']} sil={summary['silhouette_score']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
