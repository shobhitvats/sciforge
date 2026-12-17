"""Clean-room 2D Ising Metropolis Monte Carlo statistical physics solver CLI."""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from pathlib import Path
from typing import Any


def _run_temperature_point(
    L: int, T: float, sweeps: int, equil: int, J: float, h_field: float, rng: random.Random
) -> dict[str, float]:
    n_spins = L * L
    grid = [[1 for _ in range(L)] for _ in range(L)]
    beta = 1.0 / T
    energies: list[float] = []
    mags: list[float] = []

    def total_energy_and_mag() -> tuple[float, float]:
        e_val = 0.0
        m_val = 0
        for r in range(L):
            row = grid[r]
            row_down = grid[(r + 1) % L]
            for c in range(L):
                s = row[c]
                m_val += s
                e_val -= J * s * (row[(c + 1) % L] + row_down[c]) + h_field * s
        return e_val, float(m_val)

    for sweep in range(sweeps + equil):
        for _ in range(n_spins):
            r = rng.randrange(L)
            c = rng.randrange(L)
            s = grid[r][c]
            nb = grid[(r - 1) % L][c] + grid[(r + 1) % L][c] + grid[r][(c - 1) % L] + grid[r][(c + 1) % L]
            dE = 2.0 * s * (J * nb + h_field)
            if dE <= 0.0 or rng.random() < math.exp(-beta * dE):
                grid[r][c] = -s
        if sweep >= equil:
            e_tot, m_tot = total_energy_and_mag()
            energies.append(e_tot)
            mags.append(abs(m_tot))

    k_samp = max(1, len(energies))
    mean_e = sum(energies) / k_samp
    mean_e2 = sum(e * e for e in energies) / k_samp
    mean_m = sum(mags) / k_samp
    mean_m2 = sum(m * m for m in mags) / k_samp
    cv = max(0.0, (mean_e2 - mean_e**2) / (n_spins * T * T))
    chi = max(0.0, (mean_m2 - mean_m**2) / (n_spins * T))
    return {
        "temperature": round(T, 4),
        "energy_per_spin": round(mean_e / n_spins, 5),
        "abs_magnetization": round(mean_m / n_spins, 5),
        "specific_heat_cv": round(cv, 5),
        "susceptibility_chi": round(chi, 5),
    }


def run_ising_mc(input_path: Path, output_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    """Simulate a 2D square-lattice Ising model across temperatures and detect Tc peaks."""
    cfg = json.loads(input_path.read_text(encoding="utf-8"))
    L = int(cfg.get("lattice_size", 12))
    if not 4 <= L <= 48:
        raise ValueError("lattice_size must be between 4 and 48 for CPU-first execution.")
    temps = [float(t) for t in cfg.get("temperatures", [1.5, 2.0, 2.269, 2.6, 3.2])]
    if not temps or any(t <= 0 for t in temps):
        raise ValueError("temperatures list must contain positive Kelvin/reduced values.")
    sweeps_override = int(params.get("sweeps_override", 0))
    sweeps = sweeps_override if sweeps_override > 0 else int(cfg.get("sweeps", 100))
    equil = int(cfg.get("equilibration", max(20, sweeps // 2)))
    j_coupling = float(cfg.get("j_coupling", 1.0))
    h_field = float(cfg.get("h_field", 0.0))
    seed = int(params.get("seed", 42))

    rng = random.Random(seed)
    rows = [_run_temperature_point(L, T, sweeps, equil, j_coupling, h_field, rng) for T in sorted(temps)]

    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "observables_vs_temp.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    peak_chi_row = max(rows, key=lambda r: r["susceptibility_chi"])
    summary = {
        "lattice_size": L,
        "temperature_points": len(rows),
        "sweeps_per_point": sweeps,
        "onsager_theoretical_tc": 2.2692,
        "peak_susceptibility_temp": peak_chi_row["temperature"],
        "peak_susceptibility_chi": peak_chi_row["susceptibility_chi"],
        "low_t_magnetization": rows[0]["abs_magnetization"],
        "high_t_magnetization": rows[-1]["abs_magnetization"],
    }
    (output_dir / "ising_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    plotly_spec = {
        "data": [
            {
                "type": "scatter",
                "mode": "lines+markers",
                "name": "|M| Magnetization per Spin",
                "x": [r["temperature"] for r in rows],
                "y": [r["abs_magnetization"] for r in rows],
                "line": {"color": "#059669", "width": 2.5},
            },
            {
                "type": "scatter",
                "mode": "lines+markers",
                "name": "Specific Heat Cv",
                "x": [r["temperature"] for r in rows],
                "y": [r["specific_heat_cv"] for r in rows],
                "line": {"color": "#d97706", "width": 2.5, "dash": "dot"},
            },
        ],
        "layout": {
            "title": f"2D Ising Phase Transition (L={L}x{L}, Peak chi T={peak_chi_row['temperature']})",
            "xaxis": {"title": "Reduced Temperature T (J/kB)"},
            "yaxis": {"title": "Observable Value"},
        },
    }
    (output_dir / "phase_transition.plotly.json").write_text(json.dumps(plotly_spec, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-room 2D Ising Monte Carlo CLI")
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    summary = run_ising_mc(Path(cfg["inputs"]["lattice_config"]), Path(cfg["output_dir"]), cfg.get("parameters", {}))
    print(
        f"physics_monte_carlo_ising completed: L={summary['lattice_size']} Tc_est={summary['peak_susceptibility_temp']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
