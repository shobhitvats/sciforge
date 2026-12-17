"""Clean-room PDB / mmCIF macromolecular structure quality & Ramachandran CLI using Gemmi."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
from pathlib import Path
from typing import Any

import gemmi


def _load_structure(path: Path) -> gemmi.Structure:
    raw = path.read_bytes()
    name = path.name.lower()
    if name.endswith(".gz"):
        raw = gzip.decompress(raw)
        name = name[:-3]
    text = raw.decode("utf-8", errors="replace")
    if name.endswith((".cif", ".mmcif")):
        doc = gemmi.cif.read_string(text)
        st = gemmi.make_structure_from_block(doc[0])
    else:
        st = gemmi.read_pdb_string(text)
    st.setup_entities()
    return st


def run_structure_qc(input_path: Path, output_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    include_hetatms = bool(params.get("include_hetatms", True))
    exclude_waters = bool(params.get("exclude_waters", True))

    st = _load_structure(input_path)
    if len(st) == 0:
        raise ValueError("Structure file contains no coordinate models.")
    model = st[0]
    output_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, Any]] = []
    phi_vals: list[float] = []
    psi_vals: list[float] = []
    labels: list[str] = []
    all_bfactors: list[float] = []
    polymer_res_count = 0
    hetatm_count = 0
    water_count = 0
    atom_count = 0

    for chain in model:
        polymer = chain.get_polymer()
        polymer_angles: dict[tuple[int | None, str], tuple[float | None, float | None]] = {}
        for pidx, pres in enumerate(polymer):
            prev_res = polymer[pidx - 1] if pidx > 0 else None
            next_res = polymer[pidx + 1] if pidx + 1 < len(polymer) else None
            if prev_res is not None and next_res is not None:
                phi_rad, psi_rad = gemmi.calculate_phi_psi(prev_res, pres, next_res)
                if not math.isnan(phi_rad) and not math.isnan(psi_rad):
                    polymer_angles[(pres.seqid.num, str(pres.seqid.icode))] = (
                        round(math.degrees(phi_rad), 2),
                        round(math.degrees(psi_rad), 2),
                    )

        for res in chain:
            is_water = res.is_water()
            if is_water:
                water_count += 1
                if exclude_waters:
                    continue
            is_het = res.het_flag == "H" and not is_water
            if is_het:
                hetatm_count += 1
                if not include_hetatms:
                    continue
            if res.het_flag == "A":
                polymer_res_count += 1

            atom_bfactors = [atom.b_iso for atom in res]
            atom_count += len(res)
            mean_b = round(sum(atom_bfactors) / len(atom_bfactors), 2) if atom_bfactors else 0.0
            all_bfactors.extend(atom_bfactors)

            phi_deg, psi_deg = polymer_angles.get((res.seqid.num, str(res.seqid.icode)), (None, None))
            if phi_deg is not None and psi_deg is not None and res.het_flag == "A":
                phi_vals.append(phi_deg)
                psi_vals.append(psi_deg)
                labels.append(f"{chain.name}:{res.name}{res.seqid.num}")

            rows.append(
                {
                    "chain": chain.name,
                    "res_seq": res.seqid.num,
                    "res_name": res.name,
                    "het_flag": res.het_flag,
                    "atom_count": len(res),
                    "mean_b_factor": mean_b,
                    "phi_deg": phi_deg if phi_deg is not None else "",
                    "psi_deg": psi_deg if psi_deg is not None else "",
                }
            )

    summary: dict[str, Any] = {
        "structure_name": st.name or input_path.stem,
        "models": len(st),
        "chain_count": len(model),
        "chains": [ch.name for ch in model],
        "polymer_residue_count": polymer_res_count,
        "hetatm_residue_count": hetatm_count,
        "water_residue_count": water_count,
        "analyzed_atom_count": atom_count,
        "ramachandran_residue_count": len(phi_vals),
        "mean_b_factor": round(sum(all_bfactors) / len(all_bfactors), 2) if all_bfactors else 0.0,
        "resolution_angstrom": st.resolution if st.resolution > 0 else None,
        "parameters": {"include_hetatms": include_hetatms, "exclude_waters": exclude_waters},
    }

    (output_dir / "qc_summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")

    with (output_dir / "residue_metrics.csv").open("w", newline="", encoding="utf-8") as fh:
        fields = [
            "chain",
            "res_seq",
            "res_name",
            "het_flag",
            "atom_count",
            "mean_b_factor",
            "phi_deg",
            "psi_deg",
        ]
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    plotly_spec = {
        "data": [
            {
                "type": "scatter",
                "mode": "markers",
                "x": phi_vals,
                "y": psi_vals,
                "text": labels,
                "name": "Residues",
                "marker": {"size": 6, "color": "#0284c7", "opacity": 0.75},
            }
        ],
        "layout": {
            "title": f"Ramachandran Plot ({summary['structure_name']}, n={len(phi_vals)})",
            "xaxis": {"title": "Phi (deg)", "range": [-180, 180]},
            "yaxis": {"title": "Psi (deg)", "range": [-180, 180]},
        },
    }
    (output_dir / "ramachandran_plot.plotly.json").write_text(
        json.dumps(plotly_spec, indent=2, sort_keys=True), encoding="utf-8"
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-room Structure QC plugin")
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    input_file = Path(cfg["inputs"]["structure_file"])
    out_dir = Path(cfg["output_dir"])
    params = cfg.get("parameters", {})
    summary = run_structure_qc(input_file, out_dir, params)
    print(
        f"structure_qc completed: chains={summary['chain_count']} "
        f"polymer_res={summary['polymer_residue_count']} atoms={summary['analyzed_atom_count']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
