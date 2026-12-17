"""Clean-room IP, permissive license (Python + npm), and OSS boundary hygiene check."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCAN_DIRS = ["applications", "packages", "integrations", "tests", "scripts"]
FORBIDDEN_TERMS = ["molbridge", "noncovalent-atlas"]
FORBIDDEN_LICENSES_RE = re.compile(
    r"\b(agpl(?:-[0-9.]+)?|gnu\s+affero|gpl-[23]\.0(?:-only|-or-later)?)\b",
    re.IGNORECASE,
)
FORBIDDEN_PY_LICENSES_RE = re.compile(r"\b(agpl(?:-[0-9.]+)?|gnu\s+affero)\b", re.IGNORECASE)

OSS_FORBIDDEN_PATHS = [
    ".env",
    "docs/company",
    "docs/product",
    "docs/research",
    "docs/commercial",
    "docs/MASTER_PROJECT_BRIEF.md",
    "docs/PROJECT_STATE.md",
    "packages/core_storage/s3_store.py",
    "packages/execution_sdk/enterprise_adapters.py",
    "applications/api/quotas.py",
    "applications/api/routers/auth.py",
    "applications/api/routers/collaboration.py",
    "applications/api/routers/admin.py",
    "infrastructure/docker-compose.pilot.yml",
]


def check_clean_room_code(root: Path = ROOT, include_docs: bool = False) -> list[str]:
    """Ensure zero forbidden academic/legacy references exist in code, tests, or (in OSS mode) docs."""
    violations: list[str] = []
    self_path = Path(__file__).resolve()
    target_hygiene = (root / "scripts" / "check_hygiene.py").resolve()
    scan_dirs = [*SCAN_DIRS, "docs"] if include_docs else SCAN_DIRS
    for rel_dir in scan_dirs:
        base = root / rel_dir
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file() or path.resolve() in {self_path, target_hygiene}:
                continue
            if any(part in {"node_modules", ".venv", "__pycache__", "dist", "data"} for part in path.parts):
                continue
            if path.suffix not in {".py", ".ts", ".tsx", ".yaml", ".yml", ".nf", ".sql", ".json", ".md"}:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore").lower()
            for term in FORBIDDEN_TERMS:
                if term in text:
                    violations.append(f"Forbidden clean-room term '{term}' found in {path.relative_to(root)}")
    return violations


def check_licenses() -> list[str]:
    """Verify no AGPLv3 dependencies exist in the Python environment."""
    violations: list[str] = []
    proc = subprocess.run(
        [sys.executable, "-m", "piplicenses", "--format=json"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return [f"pip-licenses failed: {proc.stderr.strip()}"]
    packages = json.loads(proc.stdout)
    for pkg in packages:
        lic_head = str(pkg.get("License", "")).splitlines()[0] if pkg.get("License") else ""
        name = str(pkg.get("Name", ""))
        if FORBIDDEN_PY_LICENSES_RE.search(lic_head):
            violations.append(f"Blocked AGPL Python dependency: {name} ({lic_head})")
    return violations


def check_npm_licenses(root: Path = ROOT) -> list[str]:
    """Verify no GPL/AGPL runtime dependencies exist in applications/web/package-lock.json."""
    violations: list[str] = []
    lock_path = root / "applications" / "web" / "package-lock.json"
    if not lock_path.is_file():
        return violations
    data = json.loads(lock_path.read_text(encoding="utf-8"))
    packages = data.get("packages") or {}
    for pkg_path, meta in packages.items():
        if not isinstance(meta, dict) or meta.get("dev"):
            continue
        lic = str(meta.get("license") or "")
        if FORBIDDEN_LICENSES_RE.search(lic):
            violations.append(f"Blocked runtime npm license in {pkg_path or 'root'}: {lic}")
    return violations


def check_markdown_links(root: Path = ROOT) -> list[str]:
    """Verify every relative Markdown [label](path) and <img src="path"> target resolves cleanly."""
    violations: list[str] = []
    md_link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    img_src_re = re.compile(r'<img[^>]+src="([^"]+)"')
    for md_path in sorted(root.rglob("*.md")):
        if any(part in {"node_modules", ".venv", "__pycache__", "dist", ".git", "data"} for part in md_path.parts):
            continue
        text = md_path.read_text(encoding="utf-8", errors="ignore")
        # Strip fenced code blocks before scanning links
        text_no_code = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
        for regex in (md_link_re, img_src_re):
            for match in regex.finditer(text_no_code):
                href = match.group(1).split("#")[0].strip()
                if not href or href.startswith(("http://", "https://", "mailto:")):
                    continue
                target = (md_path.parent / href).resolve()
                if not target.exists():
                    violations.append(f"Broken relative link in {md_path.relative_to(root)} -> {href}")
    return violations


def check_oss_strict(root: Path = ROOT) -> list[str]:
    """Verify standalone OSS tree contains zero enterprise modules, internal strategy docs, secrets, or local paths."""
    violations: list[str] = []
    for rel in OSS_FORBIDDEN_PATHS:
        if (root / rel).exists():
            violations.append(f"OSS export must not contain '{rel}'")

    # Scan for accidental personal workstation paths, keys, or template placeholders
    secret_re = re.compile(r"(/home/[a-z0-9_-]+/|sk-[a-zA-Z0-9_-]{20,}|<repo-url>)")
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in {"node_modules", ".venv", "__pycache__", "dist", ".git", "data"} for part in path.parts):
            continue
        if path.suffix not in {".py", ".ts", ".tsx", ".yaml", ".yml", ".md", ".sh", ".ps1", ".env", ".example"}:
            continue
        if path.name in {"check_hygiene.py", "export_oss_repo.py"}:
            continue
        content = path.read_text(encoding="utf-8", errors="ignore")
        m = secret_re.search(content)
        if m:
            violations.append(f"Potential local path, placeholder, or key '{m.group(0)}' in {path.relative_to(root)}")

    violations.extend(check_markdown_links(root))
    return violations


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-room, license, and Open-Source hygiene scanner.")
    parser.add_argument("--root", type=Path, default=ROOT, help="Repository root to inspect.")
    parser.add_argument("--oss-strict", action="store_true", help="Enforce standalone OSS public-repo checks.")
    parser.add_argument("--skip-pip-licenses", action="store_true", help="Skip Python runtime pip-licenses invocation.")
    args = parser.parse_args()

    errors = check_clean_room_code(args.root, include_docs=args.oss_strict) + check_npm_licenses(args.root)
    if not args.skip_pip_licenses:
        errors.extend(check_licenses())
    if args.oss_strict:
        errors.extend(check_oss_strict(args.root))

    if errors:
        for err in errors:
            print(f"[HYGIENE FAIL] {err}", file=sys.stderr)
        return 1
    mode_label = "OSS-strict + clean-room + licenses" if args.oss_strict else "clean-room + Python/npm licenses"
    print(f"[HYGIENE PASS] {mode_label} check succeeded (0 violations).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
