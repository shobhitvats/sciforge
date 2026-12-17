"""Clean-room 3rd-order Birch-Murnaghan Equation of State Energy-Volume curve fitter CLI."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import curve_fit

_EV_A3_TO_GPA = 160.2176634


def _birch_murnaghan(V: Any, E0: float, V0: float, B0_ev_a3: float, Bp: float) -> Any:
    eta = (V0 / V) ** (2.0 / 3.0)
    term = eta - 1.0
    return E0 + (9.0 * V0 * B0_ev_a3 / 16.0) * ((term**3) * Bp + (term**2) * (6.0 - 4.0 * eta))


def run_eos_fit(input_path: Path, output_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    """Fit 3rd-order Birch-Murnaghan EOS to V (A^3) vs E (eV) data."""
    bp_init = float(params.get("initial_b0_prime", 4.0))
    grid_pts = int(params.get("pressure_grid_points", 60))

    raw = input_path.read_bytes()
    name = input_path.name.lower()
    if name.endswith(".gz"):
        raw = gzip.decompress(raw)
        name = name[:-3]
    text = raw.decode("utf-8", errors="replace")
    delim = "\t" if name.endswith((".tsv", ".tab")) else ","
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    header = next(reader, None)
    if header is None or len(header) < 2:
        raise ValueError("E-V dataset requires at least two numeric columns (volume_a3, energy_ev).")

    vols: list[float] = []
    energies: list[float] = []
    for row in reader:
        if len(row) < 2:
            continue
        try:
            v = float(row[0])
            e = float(row[1])
        except ValueError:
            continue
        if v <= 0:
            raise ValueError("Cell volume values must be strictly positive (A^3).")
        vols.append(v)
        energies.append(e)

    if len(vols) < 5:
        raise ValueError("3rd-order Birch-Murnaghan fitting requires at least 5 E-V points.")

    v_arr = np.asarray(vols, dtype=float)
    e_arr = np.asarray(energies, dtype=float)
    min_idx = int(np.argmin(e_arr))
    p0 = [float(e_arr[min_idx]), float(v_arr[min_idx]), 0.6, bp_init]

    popt, _ = curve_fit(_birch_murnaghan, v_arr, e_arr, p0=p0, maxfev=15000)
    e0_fit, v0_fit, b0_ev_a3, bp_fit = [float(x) for x in popt]
    b0_gpa = b0_ev_a3 * _EV_A3_TO_GPA

    e_pred = _birch_murnaghan(v_arr, e0_fit, v0_fit, b0_ev_a3, bp_fit)
    ss_res = float(np.sum((e_arr - e_pred) ** 2))
    ss_tot = float(np.sum((e_arr - np.mean(e_arr)) ** 2)) or 1e-12
    r2 = 1.0 - (ss_res / ss_tot)
    rmse_mev = float(np.sqrt(np.mean((e_arr - e_pred) ** 2)) * 1000.0)

    v_grid = np.linspace(float(np.min(v_arr)), float(np.max(v_arr)), grid_pts)
    e_grid = _birch_murnaghan(v_grid, e0_fit, v0_fit, b0_ev_a3, bp_fit)

    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "eos_fitted_curve.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["volume_a3", "fitted_energy_ev"])
        for vg, eg in zip(v_grid, e_grid, strict=False):
            writer.writerow([f"{float(vg):.5f}", f"{float(eg):.6f}"])

    summary = {
        "input_points": len(vols),
        "equilibrium_volume_v0_a3": round(v0_fit, 5),
        "minimum_energy_e0_ev": round(e0_fit, 6),
        "bulk_modulus_b0_gpa": round(b0_gpa, 3),
        "b0_prime": round(bp_fit, 4),
        "r_squared": round(r2, 6),
        "rmse_mev": round(rmse_mev, 4),
    }
    (output_dir / "eos_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    plotly_spec = {
        "data": [
            {
                "type": "scatter",
                "mode": "markers",
                "name": "Observed DFT E-V",
                "x": [round(float(x), 4) for x in v_arr],
                "y": [round(float(y), 5) for y in e_arr],
                "marker": {"size": 9, "color": "#d97706"},
            },
            {
                "type": "scatter",
                "mode": "lines",
                "name": f"BM3 Fit (B0={b0_gpa:.1f} GPa)",
                "x": [round(float(x), 4) for x in v_grid],
                "y": [round(float(y), 5) for y in e_grid],
                "line": {"color": "#0e7490", "width": 2.5},
            },
        ],
        "layout": {
            "title": f"Birch-Murnaghan EOS (V0={v0_fit:.2f} A^3, B0={b0_gpa:.2f} GPa)",
            "xaxis": {"title": "Cell Volume (A^3)"},
            "yaxis": {"title": "Total Energy (eV)"},
        },
    }
    (output_dir / "eos_ev_curve.plotly.json").write_text(json.dumps(plotly_spec, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-room Birch-Murnaghan EOS CLI")
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    summary = run_eos_fit(Path(cfg["inputs"]["ev_curve"]), Path(cfg["output_dir"]), cfg.get("parameters", {}))
    print(
        f"materials_birch_murnaghan_eos completed: V0={summary['equilibrium_volume_v0_a3']} "
        f"B0={summary['bulk_modulus_b0_gpa']} GPa"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
