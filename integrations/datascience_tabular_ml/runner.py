"""Clean-room deterministic supervised ML & permutation explainability CLI using Polars + scikit-learn."""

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
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    mean_absolute_error,
    r2_score,
    roc_auc_score,
    root_mean_squared_error,
)
from sklearn.model_selection import KFold, StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, StandardScaler


def _read_tabular(input_path: Path) -> pl.DataFrame:
    raw = input_path.read_bytes()
    name = input_path.name.lower()
    if name.endswith(".gz"):
        raw = gzip.decompress(raw)
        name = name[:-3]
    sep = "\t" if name.endswith((".tsv", ".tab")) else ","
    return pl.read_csv(io.BytesIO(raw), separator=sep, null_values=["NA", "NaN", "nan", "null", ""])


def run_tabular_ml(input_path: Path, output_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    """Fit a leak-free scikit-learn pipeline with CV and permutation feature importance."""
    target_col = str(params.get("target_col", "target"))
    task_type = str(params.get("task_type", "regression"))
    model_type = str(params.get("model_type", "linear_ridge"))
    test_size = float(params.get("test_size", 0.25))
    cv_folds = int(params.get("cv_folds", 5))
    seed = int(params.get("random_seed", 42))

    if task_type not in {"regression", "classification"}:
        raise ValueError(f"Unsupported task_type '{task_type}'.")
    if model_type not in {"linear_ridge", "random_forest"}:
        raise ValueError(f"Unsupported model_type '{model_type}'.")

    df = _read_tabular(input_path)
    if target_col not in df.columns:
        raise ValueError(f"Target column '{target_col}' not found in dataset columns: {df.columns}")

    df = df.filter(pl.col(target_col).is_not_null())
    numeric_cols = [c for c in df.columns if c != target_col and df[c].dtype.is_numeric()]
    if not numeric_cols:
        raise ValueError("No numeric feature columns found for modeling.")
    if df.height < 12:
        raise ValueError(f"Need at least 12 non-null rows for reliable train/test + CV (got {df.height}).")

    x_mat = df.select(numeric_cols).to_numpy().astype(np.float64)
    y_raw = df[target_col].to_list()

    if task_type == "regression":
        y_arr = np.asarray([float(v) for v in y_raw], dtype=np.float64)
        estimator: Any = (
            Ridge(alpha=1.0)
            if model_type == "linear_ridge"
            else RandomForestRegressor(n_estimators=60, random_state=seed, n_jobs=1)
        )
        pipe = Pipeline(
            [("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler()), ("model", estimator)]
        )
        x_train, x_test, y_train, y_test = train_test_split(x_mat, y_arr, test_size=test_size, random_state=seed)
        n_splits = max(2, min(cv_folds, len(y_train)))
        cv_scores = cross_val_score(
            pipe,
            x_train,
            y_train,
            cv=KFold(n_splits=n_splits, shuffle=True, random_state=seed),
            scoring="r2",
        )
        pipe.fit(x_train, y_train)
        preds = pipe.predict(x_test)
        test_r2 = float(r2_score(y_test, preds))
        test_rmse = float(root_mean_squared_error(y_test, preds))
        test_mae = float(mean_absolute_error(y_test, preds))
        metrics_dict: dict[str, Any] = {
            "primary_metric_name": "r2",
            "primary_metric_test": round(test_r2, 5),
            "cv_mean_score": round(float(np.mean(cv_scores)), 5),
            "cv_std_score": round(float(np.std(cv_scores)), 5),
            "test_rmse": round(test_rmse, 5),
            "test_mae": round(test_mae, 5),
        }
        perm_scoring = "r2"
    else:
        le = LabelEncoder()
        y_enc = np.asarray(le.fit_transform([str(v) for v in y_raw]), dtype=np.int64)
        n_classes = len(le.classes_)
        estimator = (
            LogisticRegression(max_iter=1000, random_state=seed)
            if model_type == "linear_ridge"
            else RandomForestClassifier(n_estimators=60, random_state=seed, n_jobs=1)
        )
        pipe = Pipeline(
            [("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler()), ("model", estimator)]
        )
        x_train, x_test, y_train, y_test = train_test_split(
            x_mat, y_enc, test_size=test_size, random_state=seed, stratify=y_enc
        )
        min_cls = int(np.min(np.bincount(y_train)))
        n_splits = max(2, min(cv_folds, min_cls))
        cv_scores = cross_val_score(
            pipe,
            x_train,
            y_train,
            cv=StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=seed),
            scoring="accuracy",
        )
        pipe.fit(x_train, y_train)
        preds = pipe.predict(x_test)
        acc = float(accuracy_score(y_test, preds))
        f1 = float(f1_score(y_test, preds, average="weighted"))
        roc_auc: float | None = None
        if n_classes == 2 and hasattr(pipe, "predict_proba"):
            probs = pipe.predict_proba(x_test)[:, 1]
            roc_auc = round(float(roc_auc_score(y_test, probs)), 5)
        metrics_dict = {
            "primary_metric_name": "accuracy",
            "primary_metric_test": round(acc, 5),
            "cv_mean_score": round(float(np.mean(cv_scores)), 5),
            "cv_std_score": round(float(np.std(cv_scores)), 5),
            "test_f1_weighted": round(f1, 5),
            "test_roc_auc": roc_auc,
            "class_count": n_classes,
        }
        perm_scoring = "accuracy"

    perm = permutation_importance(pipe, x_test, y_test, n_repeats=10, random_state=seed, scoring=perm_scoring, n_jobs=1)
    imp_rows: list[dict[str, Any]] = []
    for idx, fname in enumerate(numeric_cols):
        imp_mean = float(perm.importances_mean[idx])
        imp_std = float(perm.importances_std[idx])
        imp_rows.append(
            {
                "feature": fname,
                "importance_mean": round(imp_mean if math.isfinite(imp_mean) else 0.0, 6),
                "importance_std": round(imp_std if math.isfinite(imp_std) else 0.0, 6),
            }
        )
    imp_rows.sort(key=lambda r: abs(float(r["importance_mean"])), reverse=True)

    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "feature_importance.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["feature", "importance_mean", "importance_std"])
        writer.writeheader()
        writer.writerows(imp_rows)

    with (output_dir / "predictions.csv").open("w", encoding="utf-8", newline="") as fh:
        pwriter = csv.DictWriter(fh, fieldnames=["test_row", "y_true", "y_pred"])
        pwriter.writeheader()
        for r_i, (yt, yp) in enumerate(zip(y_test.tolist(), preds.tolist(), strict=True)):
            y_pred_val = round(float(yp), 6) if task_type == "regression" else yp
            pwriter.writerow({"test_row": r_i, "y_true": yt, "y_pred": y_pred_val})

    summary: dict[str, Any] = {
        "task_type": task_type,
        "model_type": model_type,
        "total_rows": df.height,
        "train_rows": len(y_train),
        "test_rows": len(y_test),
        "feature_count": len(numeric_cols),
        "top_feature": imp_rows[0]["feature"] if imp_rows else None,
        "random_seed": seed,
        **metrics_dict,
    }
    (output_dir / "ml_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8"
    )

    top_n = imp_rows[:15][::-1]
    plotly_spec = {
        "data": [
            {
                "type": "bar",
                "orientation": "h",
                "x": [r["importance_mean"] for r in top_n],
                "y": [r["feature"] for r in top_n],
                "name": f"Permutation Importance ({perm_scoring})",
                "marker": {"color": "#7c3aed"},
            }
        ],
        "layout": {
            "title": f"Model Feature Importance ({model_type}, {task_type}, seed={seed})",
            "xaxis": {"title": f"Mean Permutation Importance ({perm_scoring})"},
            "yaxis": {"title": "Feature"},
        },
    }
    (output_dir / "model_diagnostics.plotly.json").write_text(
        json.dumps(plotly_spec, indent=2, sort_keys=True), encoding="utf-8"
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-room Scientific Tabular ML CLI")
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    in_file = Path(cfg["inputs"]["dataset_table"])
    out_dir = Path(cfg["output_dir"])
    params = cfg.get("parameters", {})
    summary = run_tabular_ml(in_file, out_dir, params)
    print(
        f"datascience_tabular_ml completed: {summary['task_type']}/{summary['model_type']} "
        f"{summary['primary_metric_name']}={summary['primary_metric_test']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
