"""Clean-room IUCr CIF crystallographic geometry, density, and Bragg PXRD simulator."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
from pathlib import Path
from typing import Any

import gemmi
import numpy as np

AVOGADRO = 6.02214076e23


def _metric_tensor(a: float, b: float, c: float, alpha_deg: float, beta_deg: float, gamma_deg: float) -> np.ndarray:
    ca = math.cos(math.radians(alpha_deg))
    cb = math.cos(math.radians(beta_deg))
    cg = math.cos(math.radians(gamma_deg))
    return np.asarray(
        [
            [a * a, a * b * cg, a * c * cb],
            [a * b * cg, b * b, b * c * ca],
            [a * c * cb, b * c * ca, c * c],
        ],
        dtype=np.float64,
    )


def run_crystal_qc(input_path: Path, output_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    """Compute unit-cell volume, crystallographic density, nearest neighbor, and PXRD reflections."""
    wavelength = float(params.get("wavelength_angstrom", 1.5406))
    two_theta_min = float(params.get("two_theta_min", 10.0))
    two_theta_max = float(params.get("two_theta_max", 80.0))
    max_hkl = int(params.get("max_hkl_index", 4))

    raw = input_path.read_bytes()
    if input_path.name.lower().endswith(".gz"):
        raw = gzip.decompress(raw)
    text = raw.decode("utf-8", errors="replace")

    doc = gemmi.cif.read_string(text)
    if len(doc) == 0:
        raise ValueError("Empty CIF document.")
    block = doc[0]
    small = gemmi.make_small_structure_from_block(block)
    cell = small.cell
    if cell.a <= 0 or cell.b <= 0 or cell.c <= 0:
        raise ValueError("Invalid unit cell dimensions in CIF.")

    metric_g = _metric_tensor(cell.a, cell.b, cell.c, cell.alpha, cell.beta, cell.gamma)
    det_g = float(np.linalg.det(metric_g))
    if det_g <= 0:
        raise ValueError("Degenerate triclinic unit cell metric tensor.")
    volume_a3 = math.sqrt(det_g)
    metric_star = np.linalg.inv(metric_g)

    expanded_sites = small.get_all_unit_cell_sites()
    total_mass_amu = sum(float(s.occ) * float(s.element.weight) for s in expanded_sites)
    density_g_cm3 = (total_mass_amu / (AVOGADRO * volume_a3 * 1e-24)) if volume_a3 > 0 else 0.0

    # Nearest interatomic distance under minimum-image periodic boundary conditions
    min_dist: float | None = None
    if len(expanded_sites) >= 2:
        fracts = np.asarray([s.fract.tolist() for s in expanded_sites], dtype=np.float64)
        for i in range(len(fracts)):
            for j in range(i + 1, len(fracts)):
                df = fracts[j] - fracts[i]
                df = df - np.round(df)
                d2 = float(df @ metric_g @ df)
                if d2 > 1e-8:
                    d_val = math.sqrt(d2)
                    if min_dist is None or d_val < min_dist:
                        min_dist = d_val

    # Vectorized Bragg reflection & kinematic structure-factor simulation
    site_fracts = (
        np.asarray([s.fract.tolist() for s in expanded_sites], dtype=np.float64)
        if expanded_sites
        else np.zeros((0, 3))
    )
    site_weights = (
        np.asarray([float(s.occ) * max(float(s.element.atomic_number), 1.0) for s in expanded_sites], dtype=np.float64)
        if expanded_sites
        else np.zeros((0,), dtype=np.float64)
    )

    merged_peaks: dict[float, dict[str, Any]] = {}
    rng = range(-max_hkl, max_hkl + 1)
    for h in rng:
        for k in rng:
            for l_idx in rng:
                if h == 0 and k == 0 and l_idx == 0:
                    continue
                h_vec = np.asarray([h, k, l_idx], dtype=np.float64)
                inv_d2 = float(h_vec @ metric_star @ h_vec)
                if inv_d2 <= 0:
                    continue
                d_hkl = 1.0 / math.sqrt(inv_d2)
                sin_theta = wavelength / (2.0 * d_hkl)
                if sin_theta <= 0.0 or sin_theta >= 1.0:
                    continue
                theta_rad = math.asin(sin_theta)
                two_theta = math.degrees(2.0 * theta_rad)
                if two_theta < two_theta_min or two_theta > two_theta_max:
                    continue

                if len(site_fracts) > 0:
                    phases = 2.0 * math.pi * (site_fracts @ h_vec)
                    re_f = float(np.sum(site_weights * np.cos(phases)))
                    im_f = float(np.sum(site_weights * np.sin(phases)))
                    f2 = re_f * re_f + im_f * im_f
                else:
                    f2 = 1.0

                cos_t = math.cos(theta_rad)
                cos_2t = math.cos(2.0 * theta_rad)
                lorentz_pol = (1.0 + cos_2t * cos_2t) / max((sin_theta * sin_theta * cos_t), 1e-8)
                raw_int = f2 * lorentz_pol

                key_2t = round(two_theta, 3)
                if key_2t not in merged_peaks:
                    merged_peaks[key_2t] = {
                        "hkl": f"{h},{k},{l_idx}",
                        "two_theta_deg": round(two_theta, 4),
                        "d_spacing_angstrom": round(d_hkl, 5),
                        "multiplicity": 1,
                        "raw_intensity": raw_int,
                    }
                else:
                    merged_peaks[key_2t]["multiplicity"] += 1
                    merged_peaks[key_2t]["raw_intensity"] += raw_int

    peaks = sorted(merged_peaks.values(), key=lambda p: p["two_theta_deg"])
    significant = [p for p in peaks if p["raw_intensity"] > 1e-4]
    max_int = max((p["raw_intensity"] for p in significant), default=1.0)
    for p in significant:
        p["rel_intensity"] = round((p["raw_intensity"] / max_int) * 100.0, 2)
        p["raw_intensity"] = round(p["raw_intensity"], 4)

    output_dir.mkdir(parents=True, exist_ok=True)
    fieldnames = ["hkl", "two_theta_deg", "d_spacing_angstrom", "multiplicity", "rel_intensity", "raw_intensity"]
    with (output_dir / "pxrd_peaks.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(significant)

    space_group = small.spacegroup_hm or (block.find_value("_symmetry_space_group_name_H-M") or "P1").strip("'\"")
    summary = {
        "cell_a": round(cell.a, 5),
        "cell_b": round(cell.b, 5),
        "cell_c": round(cell.c, 5),
        "alpha_deg": round(cell.alpha, 3),
        "beta_deg": round(cell.beta, 3),
        "gamma_deg": round(cell.gamma, 3),
        "space_group": space_group,
        "unit_cell_volume_a3": round(volume_a3, 5),
        "density_g_cm3": round(density_g_cm3, 4),
        "asymmetric_site_count": len(small.sites),
        "unit_cell_atom_count": len(expanded_sites),
        "min_interatomic_dist_angstrom": round(min_dist, 4) if min_dist is not None else None,
        "pxrd_peak_count": len(significant),
        "strongest_peak_two_theta": max(significant, key=lambda p: p["rel_intensity"])["two_theta_deg"]
        if significant
        else None,
    }
    (output_dir / "crystal_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8"
    )

    plotly_spec = {
        "data": [
            {
                "type": "bar",
                "x": [p["two_theta_deg"] for p in significant],
                "y": [p["rel_intensity"] for p in significant],
                "text": [f"hkl=({p['hkl']}) d={p['d_spacing_angstrom']} A" for p in significant],
                "name": "Bragg Reflections",
                "marker": {"color": "#0891b2"},
            }
        ],
        "layout": {
            "title": f"Simulated PXRD Pattern ({space_group}, lambda={wavelength} A)",
            "xaxis": {"title": "2-Theta (degrees)", "range": [two_theta_min, two_theta_max]},
            "yaxis": {"title": "Relative Intensity (%)", "range": [0, 105]},
        },
    }
    (output_dir / "pxrd_pattern.plotly.json").write_text(
        json.dumps(plotly_spec, indent=2, sort_keys=True), encoding="utf-8"
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-room Crystal QC & PXRD CLI")
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    in_file = Path(cfg["inputs"]["crystal_file"])
    out_dir = Path(cfg["output_dir"])
    params = cfg.get("parameters", {})
    summary = run_crystal_qc(in_file, out_dir, params)
    print(
        f"materials_crystal_qc completed: V={summary['unit_cell_volume_a3']} A^3 "
        f"rho={summary['density_g_cm3']} g/cm3 peaks={summary['pxrd_peak_count']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
