nextflow.enable.dsl = 2

params.sequences = ""
params.outdir = "outputs"
params.python_bin = "python3"
params.min_length = 1
params.gc_low_threshold = 20.0
params.gc_high_threshold = 80.0

process EXTRACT_SEQ_METRICS {
    publishDir "${params.outdir}", mode: 'copy'

    input:
    path seq_file

    output:
    path "sequence_metrics.csv", emit: metrics_csv

    script:
    """
    "${params.python_bin}" - << 'PYEOF'
    import csv
    import gzip
    from pathlib import Path

    seq_path = Path("${seq_file}")
    min_len = int(${params.min_length})

    raw = seq_path.read_bytes()
    if raw[:2] == b"\\x1f\\x8b":
        text = gzip.decompress(raw).decode("utf-8", errors="replace")
    else:
        text = raw.decode("utf-8", errors="replace")

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    records = []
    if lines and lines[0].startswith(">"):
        cur_id = ""
        buf = []
        for ln in lines:
            if ln.startswith(">"):
                if cur_id:
                    records.append((cur_id, "".join(buf)))
                cur_id = ln[1:].split()[0]
                buf = []
            else:
                buf.append(ln)
        if cur_id:
            records.append((cur_id, "".join(buf)))
    else:
        for i in range(0, len(lines) - 3, 4):
            if lines[i].startswith("@"):
                records.append((lines[i][1:].split()[0], lines[i + 1]))

    with Path("sequence_metrics.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["record_id", "length", "gc_pct", "n_count", "passes_min_length"])
        for rec_id, seq in records:
            s_up = seq.upper()
            length = len(s_up)
            gc = ((s_up.count("G") + s_up.count("C")) / length * 100.0) if length > 0 else 0.0
            n_cnt = s_up.count("N")
            passes = "1" if length >= min_len else "0"
            writer.writerow([rec_id, length, f"{gc:.2f}", n_cnt, passes])
    PYEOF
    """
}

process AGGREGATE_AND_PLOT {
    publishDir "${params.outdir}", mode: 'copy'

    input:
    path metrics_csv

    output:
    path "qc_summary.json"
    path "qc_plot.plotly.json"

    script:
    """
    "${params.python_bin}" - << 'PYEOF'
    import csv
    import json
    from pathlib import Path

    gc_low = float(${params.gc_low_threshold})
    gc_high = float(${params.gc_high_threshold})

    lengths = []
    gcs = []
    rec_ids = []
    passing = 0
    outliers = 0

    with Path("${metrics_csv}").open("r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            rec_ids.append(row["record_id"])
            length = int(row["length"])
            gc = float(row["gc_pct"])
            lengths.append(length)
            gcs.append(gc)
            if row["passes_min_length"] == "1":
                passing += 1
            if gc < gc_low or gc > gc_high:
                outliers += 1

    total = len(lengths)
    mean_len = round(sum(lengths) / total, 3) if total else 0.0
    mean_gc = round(sum(gcs) / total, 3) if total else 0.0

    summary = {
        "pipeline_engine": "nextflow_dsl2",
        "total_sequences": total,
        "passing_sequences": passing,
        "mean_length": mean_len,
        "mean_gc_pct": mean_gc,
        "gc_outlier_count": outliers,
    }
    Path("qc_summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")

    plotly_spec = {
        "data": [
            {
                "type": "bar",
                "name": "Sequence Length",
                "x": rec_ids,
                "y": lengths,
            },
            {
                "type": "scatter",
                "mode": "lines+markers",
                "name": "GC %",
                "x": rec_ids,
                "y": gcs,
                "yaxis": "y2",
            },
        ],
        "layout": {
            "title": "Nextflow DSL2 Sequence QC",
            "xaxis": {"title": "Record"},
            "yaxis": {"title": "Length"},
            "yaxis2": {"title": "GC %", "overlaying": "y", "side": "right"},
        },
    }
    Path("qc_plot.plotly.json").write_text(json.dumps(plotly_spec, indent=2), encoding="utf-8")
    PYEOF
    """
}

workflow {
    seq_ch = Channel.fromPath(params.sequences, checkIfExists: true)
    extracted = EXTRACT_SEQ_METRICS(seq_ch)
    AGGREGATE_AND_PLOT(extracted.metrics_csv)
}
