"""Level 3-4 scientific reference and multi-case validation tests for all 3 CompBio plugins."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from integrations.compbio_tabular_stats.runner import run_tabular_stats
from scripts.run_benchmarks import run_all_benchmarks


def test_all_compbio_plugins_pass_level4_benchmark_suite() -> None:
    results = run_all_benchmarks(report_path=None)
    assert len(results) == 8
    for res in results:
        min_cases = 7 if "RCSB" in res.plugin_key else 20
        assert res.cases_total >= min_cases
        assert res.cases_passed == res.cases_total, (
            f"Suite {res.plugin_key} failed {res.cases_total - res.cases_passed} cases"
        )


def test_tabular_stats_tsv_and_volcano_artifact(tmp_path: Path) -> None:
    tsv = (
        "gene\tctrl_1\tctrl_2\tctrl_3\ttreat_1\ttreat_2\ttreat_3\n"
        "BRCA1\t10.0\t10.2\t9.8\t40.0\t41.0\t39.0\n"
        "MYC\t80.0\t81.0\t79.0\t20.0\t19.5\t20.5\n"
        "GAPDH\t50.0\t50.2\t49.8\t50.1\t49.9\t50.0\n"
    )
    in_path = tmp_path / "expr.tsv"
    out_dir = tmp_path / "out"
    in_path.write_text(tsv, encoding="utf-8")

    summary = run_tabular_stats(in_path, out_dir, {"feature_col": "gene", "test_method": "student_t"})
    assert summary["features_tested"] == 3
    assert summary["up_regulated"] == 1
    assert summary["down_regulated"] == 1

    with (out_dir / "differential_results.csv").open("r", encoding="utf-8") as fh:
        rows = {r["feature"]: r for r in csv.DictReader(fh)}
    assert rows["BRCA1"]["regulation"] == "up"
    assert rows["MYC"]["regulation"] == "down"
    assert rows["GAPDH"]["regulation"] == "ns"

    volcano = json.loads((out_dir / "volcano_plot.plotly.json").read_text(encoding="utf-8"))
    assert len(volcano["data"]) == 3
    assert volcano["layout"]["xaxis"]["title"].startswith("log2")
