"""Clean-room RDKit molecular descriptor, Lipinski Ro5, QED, and Morgan Tanimoto CLI."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
from pathlib import Path
from typing import Any

from rdkit import Chem, DataStructs, RDLogger
from rdkit.Chem import QED, Crippen, Descriptors, Lipinski, rdFingerprintGenerator, rdMolDescriptors

RDLogger.DisableLog("rdApp.*")  # type: ignore[attr-defined]


def _read_molecules(input_path: Path) -> list[tuple[str, Chem.Mol]]:
    raw = input_path.read_bytes()
    name = input_path.name.lower()
    if name.endswith(".gz"):
        raw = gzip.decompress(raw)
        name = name[:-3]
    text = raw.decode("utf-8", errors="replace")

    records: list[tuple[str, Chem.Mol]] = []
    if name.endswith(".mol"):
        mol = Chem.MolFromMolBlock(text, sanitize=True)
        if mol is None:
            raise ValueError("Invalid MOL CTAB molecular structure.")
        mol_name = mol.GetProp("_Name").strip() if mol.HasProp("_Name") and mol.GetProp("_Name").strip() else "mol_1"
        records.append((mol_name, mol))
    elif name.endswith(".sdf"):
        suppl = Chem.ForwardSDMolSupplier(io.BytesIO(raw), sanitize=True)
        for idx, mol in enumerate(suppl, start=1):
            if mol is None:
                continue
            mol_name = (
                mol.GetProp("_Name").strip()
                if mol.HasProp("_Name") and mol.GetProp("_Name").strip()
                else f"sdf_{idx}"
            )
            records.append((mol_name, mol))
    else:
        for idx, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(None, 1)
            smiles = parts[0]
            mol = Chem.MolFromSmiles(smiles)
            if mol is None:
                raise ValueError(f"Invalid SMILES at line {idx}: '{smiles}'.")
            mol_name = parts[1].strip() if len(parts) > 1 and parts[1].strip() else f"mol_{idx}"
            records.append((mol_name, mol))

    if not records:
        raise ValueError("No valid molecules found in input dataset.")
    return records


def run_chem_descriptors(input_path: Path, output_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    """Compute physicochemical descriptors, Lipinski compliance, QED, and Morgan Tanimoto similarity."""
    ref_smiles = str(params.get("reference_smiles", "CC(=O)Oc1ccccc1C(=O)O")).strip()
    morgan_radius = int(params.get("morgan_radius", 2))
    max_viol = int(params.get("lipinski_max_violations", 1))

    ref_mol = Chem.MolFromSmiles(ref_smiles)
    if ref_mol is None:
        raise ValueError(f"Invalid reference_smiles parameter: '{ref_smiles}'.")

    fp_gen = rdFingerprintGenerator.GetMorganGenerator(radius=morgan_radius, fpSize=2048)
    ref_fp = fp_gen.GetFingerprint(ref_mol)

    records = _read_molecules(input_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, Any]] = []
    pass_x: list[float] = []
    pass_y: list[float] = []
    pass_txt: list[str] = []
    fail_x: list[float] = []
    fail_y: list[float] = []
    fail_txt: list[str] = []

    for mol_id, mol in records:
        canon = Chem.MolToSmiles(mol)
        formula = str(rdMolDescriptors.CalcMolFormula(mol))
        mw = round(float(Descriptors.MolWt(mol)), 4)  # type: ignore[attr-defined]
        exact_mw = round(float(rdMolDescriptors.CalcExactMolWt(mol)), 5)
        logp = round(float(Crippen.MolLogP(mol)), 4)  # type: ignore[attr-defined]
        tpsa = round(float(rdMolDescriptors.CalcTPSA(mol)), 3)
        hbd = int(Lipinski.NumHDonors(mol))  # type: ignore[attr-defined]
        hba = int(Lipinski.NumHAcceptors(mol))  # type: ignore[attr-defined]
        rot_bonds = int(Lipinski.NumRotatableBonds(mol))  # type: ignore[attr-defined]
        qed_val = round(float(QED.qed(mol)), 4)
        tanimoto = round(float(DataStructs.TanimotoSimilarity(fp_gen.GetFingerprint(mol), ref_fp)), 4)

        violations = int(mw > 500.0) + int(logp > 5.0) + int(hbd > 5) + int(hba > 10)
        lip_pass = violations <= max_viol

        row = {
            "mol_id": mol_id,
            "canonical_smiles": canon,
            "formula": formula,
            "mol_wt": mw,
            "exact_mw": exact_mw,
            "logp": logp,
            "tpsa": tpsa,
            "hbd": hbd,
            "hba": hba,
            "rotatable_bonds": rot_bonds,
            "qed": qed_val,
            "lipinski_violations": violations,
            "lipinski_pass": lip_pass,
            "tanimoto_to_ref": tanimoto,
        }
        rows.append(row)

        label = f"{mol_id} (MW={mw}, LogP={logp}, QED={qed_val}, Sim={tanimoto})"
        if lip_pass:
            pass_x.append(mw)
            pass_y.append(logp)
            pass_txt.append(label)
        else:
            fail_x.append(mw)
            fail_y.append(logp)
            fail_txt.append(label)

    fieldnames = [
        "mol_id",
        "canonical_smiles",
        "formula",
        "mol_wt",
        "exact_mw",
        "logp",
        "tpsa",
        "hbd",
        "hba",
        "rotatable_bonds",
        "qed",
        "lipinski_violations",
        "lipinski_pass",
        "tanimoto_to_ref",
    ]
    with (output_dir / "molecular_descriptors.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    lip_pass_count = sum(1 for r in rows if r["lipinski_pass"])
    summary = {
        "molecule_count": len(rows),
        "lipinski_pass_count": lip_pass_count,
        "lipinski_pass_rate_percent": round((lip_pass_count / len(rows)) * 100.0, 2),
        "mean_mol_wt": round(sum(float(r["mol_wt"]) for r in rows) / len(rows), 4),
        "mean_logp": round(sum(float(r["logp"]) for r in rows) / len(rows), 4),
        "mean_qed": round(sum(float(r["qed"]) for r in rows) / len(rows), 4),
        "max_tanimoto": round(max(float(r["tanimoto_to_ref"]) for r in rows), 4),
        "morgan_radius": morgan_radius,
    }
    (output_dir / "chem_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8"
    )

    plotly_spec = {
        "data": [
            {
                "type": "scatter",
                "mode": "markers",
                "name": "Lipinski Compliant",
                "x": pass_x,
                "y": pass_y,
                "text": pass_txt,
                "marker": {"size": 9, "color": "#059669", "opacity": 0.85},
            },
            {
                "type": "scatter",
                "mode": "markers",
                "name": "Ro5 Flagged",
                "x": fail_x,
                "y": fail_y,
                "text": fail_txt,
                "marker": {"size": 9, "color": "#dc2626", "opacity": 0.85},
            },
        ],
        "layout": {
            "title": f"Chemical Space (MW vs LogP, n={len(rows)})",
            "xaxis": {"title": "Molecular Weight (Da)"},
            "yaxis": {"title": "Crippen LogP"},
        },
    }
    (output_dir / "chem_space_plot.plotly.json").write_text(
        json.dumps(plotly_spec, indent=2, sort_keys=True), encoding="utf-8"
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-room Molecular Descriptors CLI")
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    in_file = Path(cfg["inputs"]["molecules_file"])
    out_dir = Path(cfg["output_dir"])
    params = cfg.get("parameters", {})
    summary = run_chem_descriptors(in_file, out_dir, params)
    print(f"chem_mol_descriptors completed: mols={summary['molecule_count']} mean_qed={summary['mean_qed']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
