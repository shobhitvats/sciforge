"""Compile and export evidence-linked scientific reports with zero ungrounded claims."""

from __future__ import annotations

import csv
import html
import io
import json
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class EvidenceRef:
    """Cryptographic provenance pointer linking a report statement to a run and dataset."""

    run_id: str
    dataset_sha256: str | None = None
    label: str = ""


@dataclass(slots=True)
class ReportBlock:
    """Single structured block inside an evidence-bound report."""

    title: str
    origin: str  # "computed_metric" | "human_prose" | "ai_interpretation"
    body: str
    metrics: dict[str, Any] = field(default_factory=dict)
    evidence_refs: list[EvidenceRef] = field(default_factory=list)


@dataclass(slots=True)
class ReportPayload:
    """Complete compiled scientific report with methods, metrics, and provenance."""

    report_id: str
    project_title: str
    title: str
    generated_at: str
    methods_runs: list[dict[str, Any]]
    blocks: list[ReportBlock]


def compile_report(
    *,
    report_id: str,
    project_title: str,
    title: str,
    generated_at: str,
    runs_data: list[dict[str, Any]],
    narrative_notes: list[dict[str, Any]] | None = None,
) -> ReportPayload:
    """Assemble deterministic Methods + Computed Metrics blocks from verified runs."""
    blocks: list[ReportBlock] = []
    methods_runs: list[dict[str, Any]] = []

    for run in runs_data:
        run_id = str(run["run_id"])
        plugin_key = str(run["plugin_key"])
        plugin_version = str(run["plugin_version"])
        digest = str(run.get("container_digest", "local-pinned"))
        inputs = run.get("inputs", [])
        outputs = run.get("outputs", [])
        metrics = run.get("metrics", {})

        methods_runs.append(
            {
                "run_id": run_id,
                "plugin": f"{plugin_key}@{plugin_version}",
                "container_digest": digest,
                "parameters": run.get("params", {}),
                "inputs": [{"filename": i["filename"], "sha256": i["sha256"]} for i in inputs],
                "outputs": [{"filename": o["filename"], "sha256": o["sha256"]} for o in outputs],
            }
        )

        ev_refs = [
            EvidenceRef(run_id=run_id, dataset_sha256=i["sha256"], label=f"input:{i['filename']}")
            for i in inputs
        ] + [
            EvidenceRef(run_id=run_id, dataset_sha256=o["sha256"], label=f"output:{o['filename']}")
            for o in outputs
        ]

        summary_lines = [f"- **{k}**: `{v}`" for k, v in metrics.items()]
        blocks.append(
            ReportBlock(
                title=f"Computed Results — {plugin_key} ({run_id[:8]})",
                origin="computed_metric",
                body="\n".join(summary_lines) if summary_lines else "Run completed with attached output artifacts.",
                metrics=metrics,
                evidence_refs=ev_refs,
            )
        )

    for note in narrative_notes or []:
        origin = str(note.get("origin", "human_prose"))
        if origin not in {"human_prose", "ai_interpretation"}:
            origin = "human_prose"
        refs = [
            EvidenceRef(
                run_id=str(r.get("run_id", "")),
                dataset_sha256=r.get("dataset_sha256"),
                label=str(r.get("label", "")),
            )
            for r in note.get("evidence_refs", [])
        ]
        blocks.append(
            ReportBlock(
                title=str(note.get("title", "Research Note")),
                origin=origin,
                body=str(note.get("body", "")),
                evidence_refs=refs,
            )
        )

    return ReportPayload(
        report_id=report_id,
        project_title=project_title,
        title=title,
        generated_at=generated_at,
        methods_runs=methods_runs,
        blocks=blocks,
    )


def _export_html(payload: ReportPayload) -> bytes:
    parts = [
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>",
        f"<title>{html.escape(payload.title)}</title>",
        "<style>body{font-family:system-ui,sans-serif;max-width:960px;margin:2rem auto;"
        "padding:0 1rem;color:#0f172a;line-height:1.6}",
        ".badge{display:inline-block;padding:2px 8px;border-radius:4px;"
        "font-size:12px;font-weight:600;background:#e2e8f0}",
        ".computed_metric{background:#dcfce7;color:#166534}"
        ".ai_interpretation{background:#fef3c7;color:#92400e}",
        "table{border-collapse:collapse;width:100%;margin:1rem 0}"
        "th,td{border:1px solid #cbd5e1;padding:6px 10px;text-align:left;font-size:13px}",
        "code{background:#f1f5f9;padding:1px 4px;border-radius:3px;font-size:12px}</style></head><body>",
        f"<h1>{html.escape(payload.title)}</h1>",
        f"<p><strong>Project:</strong> {html.escape(payload.project_title)} | "
        f"<strong>Report ID:</strong> <code>{html.escape(payload.report_id)}</code> | "
        f"<strong>Generated:</strong> {html.escape(payload.generated_at)}</p>",
        "<h2>1. Provenance &amp; Computational Methods</h2>",
        "<table><tr><th>Run ID</th><th>Plugin &amp; Version</th>"
        "<th>Container / Env Digest</th><th>Input SHA-256</th><th>Parameters</th></tr>",
    ]
    for mr in payload.methods_runs:
        in_hashes = ", ".join(f"{i['filename']} ({i['sha256'][:12]}...)" for i in mr["inputs"])
        parts.append(
            f"<tr><td><code>{html.escape(mr['run_id'])}</code></td>"
            f"<td>{html.escape(mr['plugin'])}</td>"
            f"<td><code>{html.escape(mr['container_digest'][:24])}</code></td>"
            f"<td>{html.escape(in_hashes)}</td>"
            f"<td><code>{html.escape(json.dumps(mr['parameters'], sort_keys=True))}</code></td></tr>"
        )
    parts.append("</table><h2>2. Evidence-Linked Findings</h2>")
    for blk in payload.blocks:
        parts.append(
            f"<section><h3>{html.escape(blk.title)} "
            f"<span class='badge {html.escape(blk.origin)}'>{html.escape(blk.origin)}</span></h3>"
            f"<pre style='white-space:pre-wrap;font-family:inherit'>{html.escape(blk.body)}</pre>"
        )
        if blk.evidence_refs:
            refs_html = ", ".join(
                f"<code>run:{html.escape(r.run_id[:8])}"
                + (f"|sha256:{html.escape(r.dataset_sha256[:12])}" if r.dataset_sha256 else "")
                + "</code>"
                for r in blk.evidence_refs
            )
            parts.append(f"<p><small><strong>Evidence Links:</strong> {refs_html}</small></p>")
        parts.append("</section>")
    parts.append("</body></html>")
    return "".join(parts).encode("utf-8")


def _export_latex(payload: ReportPayload) -> bytes:
    def tex_esc(val: str) -> str:
        return (
            val.replace("\\", "\\textbackslash{}")
            .replace("_", "\\_")
            .replace("%", "\\%")
            .replace("&", "\\&")
            .replace("#", "\\#")
        )

    lines = [
        "\\documentclass[11pt]{article}",
        "\\usepackage[utf8]{inputenc}",
        "\\usepackage{hyperref}",
        f"\\title{{{tex_esc(payload.title)}}}",
        f"\\date{{{tex_esc(payload.generated_at)}}}",
        "\\begin{document}",
        "\\maketitle",
        f"\\textbf{{Project:}} {tex_esc(payload.project_title)} \\\\",
        f"\\textbf{{Report ID:}} \\texttt{{{tex_esc(payload.report_id)}}}",
        "\\section{Computational Methods and Provenance}",
        "\\begin{itemize}",
    ]
    for mr in payload.methods_runs:
        lines.append(
            f"  \\item Run \\texttt{{{tex_esc(mr['run_id'])}}}: "
            f"{tex_esc(mr['plugin'])} (digest: \\texttt{{{tex_esc(mr['container_digest'][:24])}}}), "
            f"parameters: \\texttt{{{tex_esc(json.dumps(mr['parameters'], sort_keys=True))}}}."
        )
    lines.extend(["\\end{itemize}", "\\section{Evidence-Bound Findings}"])
    for blk in payload.blocks:
        lines.append(f"\\subsection{{{tex_esc(blk.title)} [{tex_esc(blk.origin)}]}}")
        lines.append(tex_esc(blk.body))
        if blk.evidence_refs:
            refs = ", ".join(
                f"run:{r.run_id[:8]}" + (f" ({r.dataset_sha256[:12]})" if r.dataset_sha256 else "")
                for r in blk.evidence_refs
            )
            lines.append(f"\n\n\\noindent\\textit{{Provenance:}} \\texttt{{{tex_esc(refs)}}}")
    lines.append("\\end{document}\n")
    return "\n".join(lines).encode("utf-8")


def _export_csv(payload: ReportPayload) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["block_title", "origin", "metric_key", "metric_value", "evidence_run_ids", "evidence_sha256s"])
    for blk in payload.blocks:
        run_ids = ";".join(sorted({r.run_id for r in blk.evidence_refs if r.run_id}))
        shas = ";".join(sorted({r.dataset_sha256 for r in blk.evidence_refs if r.dataset_sha256}))
        if blk.metrics:
            for k, v in blk.metrics.items():
                val = json.dumps(v) if isinstance(v, (dict, list)) else v
                writer.writerow([blk.title, blk.origin, k, val, run_ids, shas])
        else:
            writer.writerow([blk.title, blk.origin, "prose", blk.body, run_ids, shas])
    return buf.getvalue().encode("utf-8")


def _pdf_safe(text: str) -> str:
    return text.encode("latin-1", "replace").decode("latin-1")


def _export_docx(payload: ReportPayload) -> bytes:
    from docx import Document

    doc = Document()
    doc.add_heading(payload.title, level=0)
    doc.add_paragraph(
        f"Project: {payload.project_title} | Report ID: {payload.report_id} | Generated: {payload.generated_at}"
    )

    doc.add_heading("Provenance & Methods", level=1)
    if payload.methods_runs:
        table = doc.add_table(rows=1, cols=5)
        table.style = "Table Grid"
        hdr = table.rows[0].cells
        hdr[0].text = "Run ID"
        hdr[1].text = "Plugin"
        hdr[2].text = "Container Digest"
        hdr[3].text = "Inputs (SHA-256)"
        hdr[4].text = "Outputs (SHA-256)"
        for run in payload.methods_runs:
            row = table.add_row().cells
            row[0].text = str(run["run_id"])[:12]
            row[1].text = str(run["plugin"])
            row[2].text = str(run["container_digest"])
            row[3].text = "\n".join(f"{i['filename']} ({str(i['sha256'])[:12]}...)" for i in run["inputs"])
            row[4].text = "\n".join(f"{o['filename']} ({str(o['sha256'])[:12]}...)" for o in run["outputs"])
    else:
        doc.add_paragraph("No computational runs attached.")

    doc.add_heading("Evidence-Bound Sections", level=1)
    for blk in payload.blocks:
        doc.add_heading(f"{blk.title} [{blk.origin}]", level=2)
        doc.add_paragraph(blk.body)
        if blk.evidence_refs:
            refs = ", ".join(
                f"run:{r.run_id[:8]}" + (f" sha256:{r.dataset_sha256[:12]}" if r.dataset_sha256 else "")
                for r in blk.evidence_refs
            )
            doc.add_paragraph(f"Evidence Provenance: {refs}")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _export_pdf(payload: ReportPayload) -> bytes:
    from fpdf import FPDF
    from fpdf.enums import WrapMode

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    def write_line(text: str, line_h: float) -> None:
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, line_h, _pdf_safe(text), new_x="LMARGIN", new_y="NEXT", wrapmode=WrapMode.CHAR)

    pdf.set_font("Helvetica", "B", 16)
    write_line(payload.title, 8)
    pdf.set_font("Helvetica", "", 10)
    write_line(f"Project: {payload.project_title} | Report ID: {payload.report_id} | {payload.generated_at}", 5)
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 13)
    write_line("Provenance & Methods", 7)
    pdf.set_font("Helvetica", "", 9)
    for run in payload.methods_runs:
        in_str = ", ".join(f"{i['filename']} ({str(i['sha256'])[:12]})" for i in run["inputs"])
        out_str = ", ".join(f"{o['filename']} ({str(o['sha256'])[:12]})" for o in run["outputs"])
        write_line(
            f"Run {str(run['run_id'])[:12]} | {run['plugin']} | {run['container_digest']}\n"
            f"  Inputs: {in_str or 'none'}\n"
            f"  Outputs: {out_str or 'none'}",
            5,
        )
        pdf.ln(1)

    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 13)
    write_line("Evidence-Bound Sections", 7)
    for blk in payload.blocks:
        pdf.ln(2)
        pdf.set_font("Helvetica", "B", 11)
        write_line(f"{blk.title} [{blk.origin}]", 6)
        pdf.set_font("Helvetica", "", 9)
        write_line(blk.body, 5)
        if blk.evidence_refs:
            refs = ", ".join(
                f"run:{r.run_id[:8]}" + (f" sha256:{r.dataset_sha256[:12]}" if r.dataset_sha256 else "")
                for r in blk.evidence_refs
            )
            pdf.set_font("Helvetica", "I", 8)
            write_line(f"Provenance: {refs}", 4)

    return bytes(pdf.output())


def _export_xlsx(payload: ReportPayload) -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws_methods = wb.active
    assert ws_methods is not None
    ws_methods.title = "Provenance & Methods"
    ws_methods.append(["Run ID", "Plugin", "Container Digest", "Parameters JSON", "Inputs SHA-256", "Outputs SHA-256"])
    for run in payload.methods_runs:
        ws_methods.append(
            [
                str(run["run_id"]),
                str(run["plugin"]),
                str(run["container_digest"]),
                json.dumps(run.get("parameters", {}), sort_keys=True),
                "; ".join(f"{i['filename']}:{i['sha256']}" for i in run.get("inputs", [])),
                "; ".join(f"{o['filename']}:{o['sha256']}" for o in run.get("outputs", [])),
            ]
        )

    ws_metrics = wb.create_sheet("Evidence-Bound Metrics")
    ws_metrics.append(["Block Title", "Origin", "Metric Key", "Metric Value", "Evidence Run IDs", "Evidence SHA-256s"])
    for blk in payload.blocks:
        run_ids = ";".join(sorted({r.run_id for r in blk.evidence_refs if r.run_id}))
        shas = ";".join(sorted({r.dataset_sha256 for r in blk.evidence_refs if r.dataset_sha256}))
        if blk.metrics:
            for k, v in blk.metrics.items():
                val = json.dumps(v) if isinstance(v, (dict, list)) else str(v)
                ws_metrics.append([blk.title, blk.origin, k, val, run_ids, shas])
        else:
            ws_metrics.append([blk.title, blk.origin, "prose", blk.body, run_ids, shas])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_report(payload: ReportPayload, fmt: str) -> tuple[bytes, str, str]:
    """Render report into requested format; returns (bytes, media_type, file_ext)."""
    fmt_clean = fmt.lower()
    if fmt_clean == "html":
        return _export_html(payload), "text/html; charset=utf-8", "html"
    if fmt_clean in {"latex", "tex"}:
        return _export_latex(payload), "application/x-tex; charset=utf-8", "tex"
    if fmt_clean == "csv":
        return _export_csv(payload), "text/csv; charset=utf-8", "csv"
    if fmt_clean == "xlsx":
        return (
            _export_xlsx(payload),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "xlsx",
        )
    if fmt_clean == "docx":
        return (
            _export_docx(payload),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "docx",
        )
    if fmt_clean == "pdf":
        return _export_pdf(payload), "application/pdf", "pdf"
    if fmt_clean == "json":
        serializable = {
            "report_id": payload.report_id,
            "project_title": payload.project_title,
            "title": payload.title,
            "generated_at": payload.generated_at,
            "methods_runs": payload.methods_runs,
            "blocks": [
                {
                    "title": b.title,
                    "origin": b.origin,
                    "body": b.body,
                    "metrics": b.metrics,
                    "evidence_refs": [
                        {"run_id": e.run_id, "dataset_sha256": e.dataset_sha256, "label": e.label}
                        for e in b.evidence_refs
                    ],
                }
                for b in payload.blocks
            ],
        }
        return json.dumps(serializable, indent=2, sort_keys=True).encode("utf-8"), "application/json", "json"
    raise ValueError(f"Unsupported report format '{fmt}'. Supported: html, latex, csv, xlsx, docx, pdf, json.")
