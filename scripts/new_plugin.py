"""Scaffold a clean-room Apache-2.0 SciPlatform plugin + starter pytest in 1 command."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

VALID_DOMAINS = (
    "computational_biology",
    "computational_chemistry",
    "computational_physics",
    "materials_science",
    "scientific_data_science",
)

PLUGIN_YAML_TMPL = """metadata:
  key: {key}
  version: 1.0.0
  name: "{name}"
  domain: {domain}
  license: Apache-2.0
  description: "Clean-room {domain_label} plugin for {fmt_upper} datasets."
  validation:
    level: 2
    reference_dataset_ids: []

runtime:
  adapter: local_subprocess
  image: local/python3.12
  entrypoint: ["python", "runner.py"]
  resources:
    default_cpus: 1
    default_memory_mb: 512

inputs:
  - name: primary_input
    label: Input File ({fmt_upper})
    formats: [{formats_yaml}]
    required: true

outputs:
  - name: metrics
    filename: metrics.json
    format: json
    role: metrics

parameters_schema:
  type: object
  properties:
    note:
      type: string
      title: Analysis Label
      default: "standard"
"""

RUNNER_PY_TMPL = '''"""Clean-room plugin runner for {key}."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="{name}")
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    out_dir = Path(cfg["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    input_path = Path(cfg["inputs"]["primary_input"])
    raw_text = input_path.read_text(encoding="utf-8", errors="ignore")

    metrics = {{
        "plugin_key": "{key}",
        "input_filename": input_path.name,
        "line_count": len(raw_text.splitlines()),
        "byte_size": len(raw_text.encode("utf-8")),
    }}
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(f"[OK] {{metrics['plugin_key']}}: lines={{metrics['line_count']}}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

TEST_PY_TMPL = '''"""Unit test for scaffolded plugin {key}."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from packages.execution_sdk import LocalSubprocessAdapter, PluginRegistry, RunInputFile, RunSpec


def test_{slug}_runs(tmp_path: Path) -> None:
    registry = PluginRegistry(Path("{integrations_rel}"))
    plugin = registry.get("{key}", "1.0.0")
    sample = tmp_path / "sample.{primary_fmt}"
    sample.write_text("col1,col2\\n1,2\\n", encoding="utf-8")
    digest = hashlib.sha256(sample.read_bytes()).hexdigest()

    spec = RunSpec(
        run_id="test-{slug}",
        plugin=plugin,
        params={{"note": "test"}},
        param_overrides={{}},
        inputs=[
            RunInputFile(
                input_name="primary_input",
                filename=sample.name,
                sha256=digest,
                media_format="{primary_fmt}",
                local_path=sample,
            )
        ],
        workdir=tmp_path / "work",
    )
    result = LocalSubprocessAdapter().execute(spec)
    assert result.succeeded is True, result.stderr
    metrics = json.loads((tmp_path / "work" / "outputs" / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["plugin_key"] == "{key}"
    assert metrics["line_count"] >= 1
'''


def scaffold_plugin(
    *,
    key: str,
    name: str,
    domain: str,
    formats: list[str],
    integrations_dir: Path,
    tests_dir: Path,
) -> tuple[Path, Path]:
    if domain not in VALID_DOMAINS:
        raise ValueError(f"Domain must be one of {VALID_DOMAINS}")
    if not re.fullmatch(r"[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*", key):
        raise ValueError("Plugin key must look like '<domain_prefix>.<snake_name>', e.g. 'compbio.blast_summary'")
    clean_fmts = [f.strip().lower().lstrip(".") for f in formats if f.strip()]
    if not clean_fmts:
        raise ValueError("At least one input format (e.g. csv, pdb, fasta, smiles, cif) is required.")

    slug = key.replace(".", "_")
    plugin_dir = integrations_dir / slug
    plugin_dir.mkdir(parents=True, exist_ok=True)
    tests_dir.mkdir(parents=True, exist_ok=True)

    formats_yaml = ", ".join(f'"{f}"' for f in clean_fmts)
    yaml_text = PLUGIN_YAML_TMPL.format(
        key=key,
        name=name.replace('"', '\\"'),
        domain=domain,
        domain_label=domain.replace("_", " ").title(),
        fmt_upper="/".join(f.upper() for f in clean_fmts),
        formats_yaml=formats_yaml,
    )
    (plugin_dir / "plugin.yaml").write_text(yaml_text, encoding="utf-8")
    (plugin_dir / "runner.py").write_text(RUNNER_PY_TMPL.format(key=key, name=name), encoding="utf-8")

    test_path = tests_dir / f"test_plugin_{slug}.py"
    rel_int = integrations_dir.as_posix()
    test_path.write_text(
        TEST_PY_TMPL.format(key=key, slug=slug, primary_fmt=clean_fmts[0], integrations_rel=rel_int),
        encoding="utf-8",
    )
    return plugin_dir, test_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Scaffold a new SciPlatform scientific plugin + test.")
    parser.add_argument("--key", required=True, help="Plugin key, e.g. compbio.codon_bias")
    parser.add_argument("--name", required=True, help="Human-readable plugin title")
    parser.add_argument("--domain", required=True, choices=VALID_DOMAINS, help="Scientific domain")
    parser.add_argument("--formats", default="csv", help="Comma-separated input formats (e.g. fasta,csv)")
    parser.add_argument("--output-dir", type=Path, default=Path("integrations"), help="Integrations directory")
    parser.add_argument("--tests-dir", type=Path, default=Path("tests"), help="Tests output directory")
    args = parser.parse_args()

    p_dir, t_path = scaffold_plugin(
        key=args.key,
        name=args.name,
        domain=args.domain,
        formats=args.formats.split(","),
        integrations_dir=args.output_dir,
        tests_dir=args.tests_dir,
    )
    print(f"[SCAFFOLD OK] Created {p_dir}/(plugin.yaml, runner.py) and {t_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
