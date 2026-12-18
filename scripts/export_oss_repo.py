"""Export a clean, standalone Apache-2.0 Open-Source repository tree from SciForge."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPO_URL = "https://github.com/shobhitvats/sciforge"

# Directories and files excluded from the public Apache-2.0 Open-Source repository
EXCLUDE_REL_PATHS = {
    ".env",
    "AGENTS.md",
    "docs/company",
    "docs/product",
    "docs/research",
    "docs/commercial",
    "docs/MASTER_PROJECT_BRIEF.md",
    "docs/PROJECT_STATE.md",
    "docs/operations/development-plan.md",
    "docs/operations/pilot-deployment-guide.md",
    "docs/operations/pilot-metrics-template.md",
    "docs/operations/release-history.md",
    "docs/operations/risk-register.md",
    "docs/operations/security-checklist.md",
    "docs/operations/task-board.md",
    "scripts/check_waitlist.py",
    "scripts/sync_waitlist_excel.py",
    "applications/marketing",
    "assets/demo/sciforge-linkedin-demo.mp4",
    "assets/demo/sciforge-linkedin-hero.png",
    "assets/demo/sciforge-ai-coscientist-photo.png",
    "docs/operations/testing-strategy.md",
    "docs/decisions/architecture-decision-records/ADR-001",
    "docs/decisions/architecture-decision-records/ADR-002",
    "packages/core_storage/s3_store.py",
    "packages/execution_sdk/enterprise_adapters.py",
    "applications/api/quotas.py",
    "applications/api/routers/auth.py",
    "applications/api/routers/collaboration.py",
    "applications/api/routers/admin.py",
    "infrastructure/docker-compose.pilot.yml",
    "planning",
    "prototypes",
    "research",
    # Enterprise-only test suites referencing deleted JWT/SLURM/S3/OrgQuota routers
    "tests/test_adapters_and_reporting.py",
    "tests/test_end_to_end_workbench.py",
    "tests/test_stage3_pilot_features.py",
    "tests/test_stage4_commercial_and_security.py",
    "tests/test_stage5_multidisciplinary_and_v1.py",
    "tests/test_v1_1_observability_cleaning_notebook_nf.py",
    "tests/test_v2_0_final_production_hardening.py",
    "tests/test_v2_1_coscientist_planner.py",
    "tests/test_v3_0_modular_workflows_and_engines.py",
    "tests/test_v4_1_auth_and_resilient_hub.py",
    "tests/test_v5_0_moat_sweep_methods_verifier.py",
    "tests/test_v5_1_zero_token_graph_and_ai_tracks.py",
}

EXCLUDE_NAMES = {
    ".git",
    ".venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "data",
    "dist",
    ".gitkeep",
}


def _should_skip(rel_path: Path) -> bool:
    posix = rel_path.as_posix()
    if any(part in EXCLUDE_NAMES for part in rel_path.parts):
        return True
    for ex in EXCLUDE_REL_PATHS:
        if posix == ex or posix.startswith(ex + "/") or posix.startswith(ex + "-"):
            return True
    return False


def _sanitize_exported_markdown(dest_root: Path, repo_url: str) -> None:
    """Ensure exported Markdown files have zero broken links to excluded enterprise/internal docs."""
    md_link_re = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
    for md_path in sorted(dest_root.rglob("*.md")):
        if any(part in {"node_modules", ".venv", "dist"} for part in md_path.parts):
            continue
        txt = md_path.read_text(encoding="utf-8", errors="ignore")
        if repo_url != DEFAULT_REPO_URL:
            txt = txt.replace(DEFAULT_REPO_URL, repo_url.rstrip("/"))

        def _fix_link(m: re.Match[str], current_md: Path = md_path) -> str:
            label, target_raw = m.group(1), m.group(2)
            href = target_raw.split("#")[0].strip()
            if not href or href.startswith(("http://", "https://", "mailto:")):
                return m.group(0)
            resolved = (current_md.parent / href).resolve()
            if resolved.exists():
                return m.group(0)
            return f"`{label}`"

        txt = md_link_re.sub(_fix_link, txt)
        md_path.write_text(txt, encoding="utf-8")


def export_oss_tree(source_root: Path, dest_root: Path, *, repo_url: str = DEFAULT_REPO_URL) -> int:
    """Copy clean OSS subset into dest_root and configure OSS no-login runtime defaults."""
    if dest_root.exists():
        shutil.rmtree(dest_root)
    dest_root.mkdir(parents=True, exist_ok=True)

    copied = 0
    for src in sorted(source_root.rglob("*")):
        rel = src.relative_to(source_root)
        if _should_skip(rel):
            continue
        dst = dest_root / rel
        if src.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied += 1

    # Default exported public repo directly to OSS no-login single-user mode
    cfg_path = dest_root / "applications" / "api" / "config.py"
    if cfg_path.is_file():
        cfg_txt = cfg_path.read_text(encoding="utf-8")
        cfg_txt = cfg_txt.replace('edition: str = "enterprise"', 'edition: str = "oss"')
        cfg_txt = cfg_txt.replace('auth_mode: str = "jwt_rbac"', 'auth_mode: str = "local_single_user"')
        cfg_path.write_text(cfg_txt, encoding="utf-8")

    # Replace CITATION.cff URL if customized
    cff_path = dest_root / "CITATION.cff"
    if cff_path.is_file() and repo_url != DEFAULT_REPO_URL:
        cff_path.write_text(
            cff_path.read_text(encoding="utf-8").replace(DEFAULT_REPO_URL, repo_url.rstrip("/")),
            encoding="utf-8",
        )

    _sanitize_exported_markdown(dest_root, repo_url=repo_url)

    # Strip Enterprise compose check from OSS CI workflow
    ci_path = dest_root / ".github" / "workflows" / "ci.yml"
    if ci_path.is_file():
        ci_lines = [
            line
            for line in ci_path.read_text(encoding="utf-8").splitlines()
            if "docker-compose.pilot.yml" not in line
        ]
        ci_path.write_text("\n".join(ci_lines) + "\n", encoding="utf-8")

    return copied


def main() -> int:
    parser = argparse.ArgumentParser(description="Export standalone Apache-2.0 SciForge OSS repository.")
    parser.add_argument("--out", type=Path, required=True, help="Target output directory for clean OSS export")
    parser.add_argument("--repo-url", default=DEFAULT_REPO_URL, help="Public GitHub repository URL for OSS docs")
    parser.add_argument("--verify", action="store_true", help="Run check_hygiene.py --oss-strict on exported tree")
    args = parser.parse_args()

    count = export_oss_tree(ROOT, args.out.resolve(), repo_url=args.repo_url)
    print(f"[EXPORT PASS] Copied {count} OSS files to {args.out.resolve()}")
    if args.verify:
        proc = subprocess.run(
            [
                sys.executable,
                str(args.out.resolve() / "scripts" / "check_hygiene.py"),
                "--root",
                str(args.out.resolve()),
                "--oss-strict",
                "--skip-pip-licenses",
            ],
            check=False,
        )
        return proc.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
