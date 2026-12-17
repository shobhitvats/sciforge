"""Clean-room two-group differential statistics & volcano visualization CLI using Polars + SciPy."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
from scipy import stats


def _read_tabular(input_path: Path) -> pl.DataFrame:
    raw = input_path.read_bytes()
    name = input_path.name.lower()
    if name.endswith(".gz"):
        raw = gzip.decompress(raw)
        name = name[:-3]
    sep = "\t" if name.endswith((".tsv", ".tab")) else ","
    return pl.read_csv(io.BytesIO(raw), separator=sep, null_values=["NA", "NaN", "nan", "null", ""])


def _clean_finite(values: list[Any]) -> np.ndarray:
    nums: list[float] = []
    for val in values:
        if val is None:
            continue
        try:
            fval = float(val)
        except (TypeError, ValueError):
            continue
        if math.isfinite(fval):
            nums.append(fval)
    return np.asarray(nums, dtype=np.float64)


def _compute_pvalue(arr_a: np.ndarray, arr_b: np.ndarray, method: str) -> tuple[float, float]:
    if np.all(arr_a == arr_a[0]) and np.all(arr_b == arr_b[0]) and arr_a[0] == arr_b[0]:
        return 0.0, 1.0

    if method == "student_t":
        res = stats.ttest_ind(arr_b, arr_a, equal_var=True)
        stat_val = float(res.statistic)
        pval = float(res.pvalue)
    elif method == "mann_whitney_u":
        res = stats.mannwhitneyu(arr_b, arr_a, alternative="two-sided", method="auto")
        stat_val = float(res.statistic)
        pval = float(res.pvalue)
    else:
        res = stats.ttest_ind(arr_b, arr_a, equal_var=False)
        stat_val = float(res.statistic)
        pval = float(res.pvalue)

    if not math.isfinite(pval):
        pval = 1.0
    if not math.isfinite(stat_val):
        stat_val = 0.0
    return stat_val, min(max(pval, 0.0), 1.0)


def _build_volcano_plot(
    rows: list[dict[str, Any]],
    fdr_alpha: float,
    min_abs_log2fc: float,
    method: str,
) -> dict[str, Any]:
    groups: dict[str, tuple[list[float], list[float], list[str]]] = {
        "up": ([], [], []),
        "down": ([], [], []),
        "ns": ([], [], []),
    }
    for row in rows:
        reg = row["regulation"]
        padj = max(float(row["padj"]), 1e-300)
        neg_log10_p = round(-math.log10(padj), 6)
        xs, ys, txt = groups[reg]
        xs.append(float(row["log2_fc"]))
        ys.append(neg_log10_p)
        txt.append(f"{row['feature']} (log2FC={row['log2_fc']}, padj={row['padj']:.3e})")

    traces = [
        {
            "type": "scatter",
            "mode": "markers",
            "name": "Up-regulated",
            "x": groups["up"][0],
            "y": groups["up"][1],
            "text": groups["up"][2],
            "marker": {"size": 7, "color": "#dc2626", "opacity": 0.85},
        },
        {
            "type": "scatter",
            "mode": "markers",
            "name": "Down-regulated",
            "x": groups["down"][0],
            "y": groups["down"][1],
            "text": groups["down"][2],
            "marker": {"size": 7, "color": "#2563eb", "opacity": 0.85},
        },
        {
            "type": "scatter",
            "mode": "markers",
            "name": "Not significant",
            "x": groups["ns"][0],
            "y": groups["ns"][1],
            "text": groups["ns"][2],
            "marker": {"size": 5, "color": "#94a3b8", "opacity": 0.6},
        },
    ]
    y_thresh = round(-math.log10(max(fdr_alpha, 1e-12)), 4)
    return {
        "data": traces,
        "layout": {
            "title": f"Differential Volcano Plot ({method}, n={len(rows)})",
            "xaxis": {"title": "log2 Fold Change (Group B / Group A)"},
            "yaxis": {"title": "-log10(Benjamini-Hochberg FDR)"},
            "shapes": [
                {
                    "type": "line",
                    "xref": "paper",
                    "x0": 0,
                    "x1": 1,
                    "y0": y_thresh,
                    "y1": y_thresh,
                    "line": {"color": "#64748b", "width": 1, "dash": "dash"},
                },
                {
                    "type": "line",
                    "yref": "paper",
                    "y0": 0,
                    "y1": 1,
                    "x0": min_abs_log2fc,
                    "x1": min_abs_log2fc,
                    "line": {"color": "#64748b", "width": 1, "dash": "dot"},
                },
                {
                    "type": "line",
                    "yref": "paper",
                    "y0": 0,
                    "y1": 1,
                    "x0": -min_abs_log2fc,
                    "x1": -min_abs_log2fc,
                    "line": {"color": "#64748b", "width": 1, "dash": "dot"},
                },
            ],
        },
    }


def run_tabular_stats(input_path: Path, output_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    """Run two-group differential statistical testing and write CSV, summary JSON, and volcano spec."""
    feature_col = str(params.get("feature_col", "feature"))
    prefix_a = str(params.get("group_a_prefix", "ctrl_"))
    prefix_b = str(params.get("group_b_prefix", "treat_"))
    method = str(params.get("test_method", "welch_t"))
    data_is_log2 = bool(params.get("data_is_log2", False))
    pseudocount = float(params.get("pseudocount", 1e-6))
    fdr_alpha = float(params.get("fdr_alpha", 0.05))
    min_abs_log2fc = float(params.get("min_abs_log2fc", 1.0))

    if method not in {"welch_t", "student_t", "mann_whitney_u"}:
        raise ValueError(f"Unsupported test_method '{method}'.")

    df = _read_tabular(input_path)
    if feature_col not in df.columns:
        if "feature_col" not in params and len(df.columns) >= 3:
            feature_col = df.columns[0]
        else:
            raise ValueError(f"Feature column '{feature_col}' not found in dataset columns: {df.columns}")

    cols_a = [c for c in df.columns if c.startswith(prefix_a) and c != feature_col]
    cols_b = [c for c in df.columns if c.startswith(prefix_b) and c != feature_col]
    if len(cols_a) < 2 or len(cols_b) < 2:
        raise ValueError(
            f"Need >=2 replicates per group; found {len(cols_a)} for '{prefix_a}' and {len(cols_b)} for '{prefix_b}'."
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    raw_rows: list[dict[str, Any]] = []
    skipped_rows = 0

    for row_idx, row in enumerate(df.iter_rows(named=True)):
        feat_val = row.get(feature_col)
        feature_id = str(feat_val) if feat_val is not None and str(feat_val).strip() else f"row_{row_idx + 1}"
        arr_a = _clean_finite([row[c] for c in cols_a])
        arr_b = _clean_finite([row[c] for c in cols_b])
        if len(arr_a) < 2 or len(arr_b) < 2:
            skipped_rows += 1
            continue

        mean_a = float(np.mean(arr_a))
        mean_b = float(np.mean(arr_b))
        sd_a = float(np.std(arr_a, ddof=1))
        sd_b = float(np.std(arr_b, ddof=1))

        if data_is_log2:
            log2_fc = mean_b - mean_a
        else:
            num = mean_b + pseudocount
            den = mean_a + pseudocount
            log2_fc = math.log2(num / den) if num > 0 and den > 0 else 0.0

        stat_val, pval = _compute_pvalue(arr_a, arr_b, method)
        raw_rows.append(
            {
                "feature": feature_id,
                "n_a": len(arr_a),
                "n_b": len(arr_b),
                "mean_a": round(mean_a, 8),
                "sd_a": round(sd_a, 8),
                "mean_b": round(mean_b, 8),
                "sd_b": round(sd_b, 8),
                "log2_fc": round(log2_fc, 8),
                "statistic": round(stat_val, 8),
                "pvalue": pval,
            }
        )

    if raw_rows:
        pvals = np.asarray([r["pvalue"] for r in raw_rows], dtype=np.float64)
        padj_arr = stats.false_discovery_control(pvals, method="bh")
    else:
        padj_arr = np.asarray([], dtype=np.float64)

    up_count = 0
    down_count = 0
    for idx, row in enumerate(raw_rows):
        padj = float(padj_arr[idx])
        if not math.isfinite(padj):
            padj = 1.0
        row["padj"] = padj
        if padj <= fdr_alpha and float(row["log2_fc"]) >= min_abs_log2fc:
            row["regulation"] = "up"
            up_count += 1
        elif padj <= fdr_alpha and float(row["log2_fc"]) <= -min_abs_log2fc:
            row["regulation"] = "down"
            down_count += 1
        else:
            row["regulation"] = "ns"

    fieldnames = [
        "feature",
        "n_a",
        "n_b",
        "mean_a",
        "sd_a",
        "mean_b",
        "sd_b",
        "log2_fc",
        "statistic",
        "pvalue",
        "padj",
        "regulation",
    ]
    with (output_dir / "differential_results.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(raw_rows)

    mean_abs_fc = (
        round(sum(abs(float(r["log2_fc"])) for r in raw_rows) / len(raw_rows), 6) if raw_rows else 0.0
    )
    summary = {
        "features_tested": len(raw_rows),
        "skipped_rows": skipped_rows,
        "group_a_replicates": len(cols_a),
        "group_b_replicates": len(cols_b),
        "significant_count": up_count + down_count,
        "up_regulated": up_count,
        "down_regulated": down_count,
        "test_method": method,
        "fdr_alpha": fdr_alpha,
        "min_abs_log2fc": min_abs_log2fc,
        "mean_abs_log2fc": mean_abs_fc,
    }
    (output_dir / "stats_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8"
    )
    volcano = _build_volcano_plot(raw_rows, fdr_alpha=fdr_alpha, min_abs_log2fc=min_abs_log2fc, method=method)
    (output_dir / "volcano_plot.plotly.json").write_text(
        json.dumps(volcano, indent=2, sort_keys=True), encoding="utf-8"
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-room Tabular Differential Statistics plugin")
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    input_file = Path(cfg["inputs"]["data_table"])
    out_dir = Path(cfg["output_dir"])
    params = cfg.get("parameters", {})
    summary = run_tabular_stats(input_file, out_dir, params)
    print(
        f"tabular_stats completed: tested={summary['features_tested']} "
        f"sig={summary['significant_count']} (up={summary['up_regulated']}, down={summary['down_regulated']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
