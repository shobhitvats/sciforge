"""Evidence-bound scientific report compiler (HTML, LaTeX, JSON, CSV, DOCX, PDF, XLSX, ipynb)."""

from .compiler import EvidenceRef, ReportBlock, ReportPayload, compile_report, export_report
from .notebook import build_run_notebook_ipynb

__all__ = [
    "EvidenceRef",
    "ReportBlock",
    "ReportPayload",
    "build_run_notebook_ipynb",
    "compile_report",
    "export_report",
]
