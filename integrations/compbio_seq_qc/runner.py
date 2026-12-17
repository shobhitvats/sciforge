"""Clean-room FASTA / FASTQ sequence quality control CLI."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
from pathlib import Path
from typing import Any

from Bio import SeqIO


def _open_text(path: Path) -> io.StringIO:
    raw = path.read_bytes()
    if path.name.lower().endswith(".gz"):
        raw = gzip.decompress(raw)
    return io.StringIO(raw.decode("utf-8", errors="replace"))


def _detect_seq_format(path: Path) -> str:
    name = path.name.lower()
    if name.endswith(".gz"):
        name = name[:-3]
    if name.endswith((".fq", ".fastq")):
        return "fastq"
    return "fasta"


def run_seq_qc(input_path: Path, output_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    min_length = int(params.get("min_length", 20))
    min_mean_phred = float(params.get("min_mean_phred", 20.0))
    fmt = _detect_seq_format(input_path)

    output_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    lengths: list[int] = []
    gc_values: list[float] = []
    phred_values: list[float] = []
    passed_count = 0

    for rec in SeqIO.parse(_open_text(input_path), fmt):
        seq_str = str(rec.seq).upper()
        seq_len = len(seq_str)
        gc_count = seq_str.count("G") + seq_str.count("C")
        n_count = seq_str.count("N")
        gc_pct = round((gc_count / seq_len) * 100.0, 2) if seq_len > 0 else 0.0

        mean_phred: float | None = None
        if fmt == "fastq":
            quals = rec.letter_annotations.get("phred_quality", [])
            mean_phred = round(sum(quals) / len(quals), 2) if quals else 0.0
            phred_values.append(mean_phred)

        passes_len = seq_len >= min_length
        passes_phred = True if mean_phred is None else (mean_phred >= min_mean_phred)
        passed = passes_len and passes_phred
        if passed:
            passed_count += 1

        lengths.append(seq_len)
        gc_values.append(gc_pct)
        rows.append(
            {
                "sequence_id": rec.id,
                "length": seq_len,
                "gc_percent": gc_pct,
                "n_count": n_count,
                "mean_phred": mean_phred if mean_phred is not None else "",
                "passed_qc": passed,
            }
        )

    total_records = len(rows)
    sorted_lens = sorted(lengths, reverse=True)
    total_bases = sum(sorted_lens)
    half = total_bases / 2.0
    acc = 0
    n50 = 0
    for ln in sorted_lens:
        acc += ln
        if acc >= half:
            n50 = ln
            break

    summary: dict[str, Any] = {
        "format": fmt,
        "total_records": total_records,
        "passed_qc_records": passed_count,
        "pass_rate_percent": round((passed_count / total_records) * 100.0, 2) if total_records else 0.0,
        "total_residues_or_bases": total_bases,
        "min_length_observed": min(lengths) if lengths else 0,
        "max_length_observed": max(lengths) if lengths else 0,
        "mean_length": round(total_bases / total_records, 2) if total_records else 0.0,
        "n50": n50,
        "mean_gc_percent": round(sum(gc_values) / total_records, 2) if total_records else 0.0,
        "mean_phred": round(sum(phred_values) / len(phred_values), 2) if phred_values else None,
        "parameters": {"min_length": min_length, "min_mean_phred": min_mean_phred},
    }

    (output_dir / "qc_summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")

    with (output_dir / "sequence_metrics.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["sequence_id", "length", "gc_percent", "n_count", "mean_phred", "passed_qc"],
        )
        writer.writeheader()
        writer.writerows(rows)

    plotly_spec = {
        "data": [
            {
                "type": "histogram",
                "x": lengths,
                "name": "Sequence Length",
                "marker": {"color": "#2563eb"},
            }
        ],
        "layout": {
            "title": f"Sequence Length Distribution ({fmt.upper()}, n={total_records})",
            "xaxis": {"title": "Length (bp / residues)"},
            "yaxis": {"title": "Count"},
        },
    }
    (output_dir / "qc_plot.plotly.json").write_text(json.dumps(plotly_spec, indent=2, sort_keys=True), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-room Sequence QC plugin")
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    input_file = Path(cfg["inputs"]["sequence_file"])
    out_dir = Path(cfg["output_dir"])
    params = cfg.get("parameters", {})
    summary = run_seq_qc(input_file, out_dir, params)
    print(f"seq_qc completed: records={summary['total_records']} passed={summary['passed_qc_records']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
