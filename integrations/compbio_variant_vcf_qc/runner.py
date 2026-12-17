"""Clean-room VCF variant quality control, Ti/Tv ratio, and chromosome distribution CLI."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from collections import Counter
from pathlib import Path
from typing import Any

_TRANSITIONS = {("A", "G"), ("G", "A"), ("C", "T"), ("T", "C")}


def run_vcf_qc(input_path: Path, output_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    """Evaluate SNP/Indel counts, Ti/Tv ratio, QUAL stats, and chromosome burden from VCF."""
    min_qual = float(params.get("min_qual", 20.0))
    pass_only = bool(params.get("pass_filter_only", False))

    raw = input_path.read_bytes()
    is_gz = input_path.name.lower().endswith(".gz")
    text = (gzip.decompress(raw) if is_gz else raw).decode("utf-8", errors="replace")

    rows: list[dict[str, Any]] = []
    chrom_counts: Counter[str] = Counter()
    snps = 0
    indels = 0
    transitions = 0
    transversions = 0
    retained = 0
    quals: list[float] = []

    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        cols = line.split("\t")
        if len(cols) < 8:
            continue
        chrom, pos_s, vid, ref, alt_col, qual_s, flt = cols[:7]
        qual_val = float(qual_s) if qual_s not in {".", ""} else 0.0
        if pass_only and flt not in {"PASS", "."}:
            continue
        if qual_val < min_qual:
            continue

        alt = alt_col.split(",")[0]
        is_snp = len(ref) == 1 and len(alt) == 1 and ref.upper() in "ACGT" and alt.upper() in "ACGT"
        vtype = "SNP" if is_snp else "INDEL"
        ti_tv_class = "-"
        if is_snp:
            snps += 1
            pair = (ref.upper(), alt.upper())
            if pair in _TRANSITIONS:
                transitions += 1
                ti_tv_class = "Ti"
            elif ref.upper() != alt.upper():
                transversions += 1
                ti_tv_class = "Tv"
        else:
            indels += 1

        retained += 1
        chrom_counts[chrom] += 1
        quals.append(qual_val)
        rows.append(
            {
                "chrom": chrom,
                "pos": pos_s,
                "id": vid,
                "ref": ref,
                "alt": alt,
                "qual": qual_val,
                "filter": flt,
                "variant_type": vtype,
                "ti_tv_class": ti_tv_class,
            }
        )

    if retained == 0:
        raise ValueError("Zero VCF variants passed the specified min_qual / filter thresholds.")

    ti_tv_ratio = round(transitions / transversions, 4) if transversions > 0 else None
    output_dir.mkdir(parents=True, exist_ok=True)

    with (output_dir / "variant_metrics.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["chrom", "pos", "id", "ref", "alt", "qual", "filter", "variant_type", "ti_tv_class"],
        )
        writer.writeheader()
        writer.writerows(rows)

    summary: dict[str, Any] = {
        "retained_variants": retained,
        "snp_count": snps,
        "indel_count": indels,
        "transitions": transitions,
        "transversions": transversions,
        "ti_tv_ratio": ti_tv_ratio,
        "mean_qual": round(sum(quals) / len(quals), 2),
        "chromosomes_affected": len(chrom_counts),
        "chromosome_counts": dict(chrom_counts),
    }
    (output_dir / "vcf_qc_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    chrom_names = list(chrom_counts.keys())
    plotly_spec = {
        "data": [
            {
                "type": "bar",
                "name": "Variants",
                "x": chrom_names,
                "y": [chrom_counts[c] for c in chrom_names],
                "marker": {"color": "#0e7490"},
            }
        ],
        "layout": {
            "title": f"Variant Burden by Chromosome (n={retained}, Ti/Tv={ti_tv_ratio or 'N/A'})",
            "xaxis": {"title": "Chromosome"},
            "yaxis": {"title": "Retained Variant Count"},
        },
    }
    (output_dir / "chrom_burden.plotly.json").write_text(json.dumps(plotly_spec, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-room VCF QC CLI")
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    summary = run_vcf_qc(Path(cfg["inputs"]["variants_vcf"]), Path(cfg["output_dir"]), cfg.get("parameters", {}))
    print(f"compbio_variant_vcf_qc completed: variants={summary['retained_variants']} titv={summary['ti_tv_ratio']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
