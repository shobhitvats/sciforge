"""Clean-room Bemis-Murcko scaffold diversity, Fsp3, and SMARTS motif analyzer."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
from collections import Counter
from pathlib import Path
from typing import Any

from rdkit import Chem, RDLogger
from rdkit.Chem import rdMolDescriptors
from rdkit.Chem.Scaffolds import MurckoScaffold

RDLogger.DisableLog("rdApp.*")  # type: ignore[attr-defined]


def _load_mols(input_path: Path) -> list[tuple[str, Chem.Mol]]:
    raw = input_path.read_bytes()
    name = input_path.name.lower()
    if name.endswith(".gz"):
        raw = gzip.decompress(raw)
        name = name[:-3]
    text = raw.decode("utf-8", errors="replace")

    records: list[tuple[str, Chem.Mol]] = []
    if name.endswith(".mol"):
        mol = Chem.MolFromMolBlock(text, sanitize=True)
        if mol is not None:
            records.append(("mol_1", mol))
    elif name.endswith(".sdf"):
        for idx, mol in enumerate(Chem.ForwardSDMolSupplier(io.BytesIO(raw), sanitize=True), start=1):
            if mol is not None:
                mname = (
                    mol.GetProp("_Name").strip()
                    if mol.HasProp("_Name") and mol.GetProp("_Name").strip()
                    else f"sdf_{idx}"
                )
                records.append((mname, mol))
    else:
        for idx, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(None, 1)
            mol = Chem.MolFromSmiles(parts[0])
            if mol is None:
                raise ValueError(f"Invalid SMILES at line {idx}: '{parts[0]}'.")
            mname = parts[1].strip() if len(parts) > 1 and parts[1].strip() else f"mol_{idx}"
            records.append((mname, mol))

    if not records:
        raise ValueError("No valid molecules found for scaffold analysis.")
    return records


def run_scaffold_analysis(input_path: Path, output_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    """Compute Murcko scaffolds, generic frameworks, Fsp3, ring counts, and SMARTS hits."""
    smarts_query = str(params.get("smarts_alert", "[NX3][CX3]=[OX1]")).strip()
    include_generic = bool(params.get("include_generic_framework", True))

    pattern = Chem.MolFromSmarts(smarts_query) if smarts_query else None
    if smarts_query and pattern is None:
        raise ValueError(f"Invalid SMARTS query: '{smarts_query}'.")

    mols = _load_mols(input_path)
    rows: list[dict[str, Any]] = []
    scaffold_counts: Counter[str] = Counter()
    fsp3_vals: list[float] = []
    smarts_hits = 0

    for name, mol in mols:
        scaff = MurckoScaffold.GetScaffoldForMol(mol)
        scaff_smiles = Chem.MolToSmiles(scaff) if scaff.GetNumAtoms() > 0 else "ACYCLIC"
        generic_smiles = ""
        if include_generic:
            if scaff.GetNumAtoms() > 0:
                gen = MurckoScaffold.MakeScaffoldGeneric(scaff)
                generic_smiles = Chem.MolToSmiles(gen)
            else:
                generic_smiles = "ACYCLIC"
        ring_count = int(rdMolDescriptors.CalcNumRings(mol))
        fsp3 = round(float(rdMolDescriptors.CalcFractionCSP3(mol)), 4)
        matched = bool(pattern is not None and mol.HasSubstructMatch(pattern))
        if matched:
            smarts_hits += 1
        scaffold_counts[scaff_smiles] += 1
        fsp3_vals.append(fsp3)
        rows.append(
            {
                "compound_id": name,
                "canonical_smiles": Chem.MolToSmiles(mol),
                "murcko_scaffold": scaff_smiles,
                "generic_framework": generic_smiles,
                "ring_count": ring_count,
                "fraction_csp3": fsp3,
                "smarts_matched": matched,
            }
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "murcko_scaffolds.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    unique_scaffolds = len(scaffold_counts)
    diversity_ratio = round(unique_scaffolds / len(rows), 4)
    summary = {
        "molecule_count": len(rows),
        "unique_murcko_scaffolds": unique_scaffolds,
        "scaffold_diversity_ratio": diversity_ratio,
        "mean_fsp3": round(sum(fsp3_vals) / len(fsp3_vals), 4),
        "smarts_query": smarts_query,
        "smarts_match_count": smarts_hits,
    }
    (output_dir / "scaffold_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    top_scaffs = scaffold_counts.most_common(12)
    plotly_spec = {
        "data": [
            {
                "type": "bar",
                "x": [item[0] for item in top_scaffs],
                "y": [item[1] for item in top_scaffs],
                "marker": {"color": "#7c3aed"},
            }
        ],
        "layout": {
            "title": f"Top Bemis-Murcko Scaffolds (Unique={unique_scaffolds}/{len(rows)})",
            "xaxis": {"title": "Murcko Core SMILES"},
            "yaxis": {"title": "Compound Count"},
        },
    }
    (output_dir / "scaffold_frequency.plotly.json").write_text(json.dumps(plotly_spec, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-room Murcko Scaffold Analyzer CLI")
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    summary = run_scaffold_analysis(
        Path(cfg["inputs"]["molecules_file"]), Path(cfg["output_dir"]), cfg.get("parameters", {})
    )
    print(
        f"chem_scaffold_analysis completed: scaffolds={summary['unique_murcko_scaffolds']}/{summary['molecule_count']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
