"""Clean-room numerical ODE solver CLI with invariant drift checks using SciPy solve_ivp."""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
from scipy.integrate import solve_ivp


def _build_system(
    system_type: str,
    cfg: dict[str, Any],
) -> tuple[list[float], list[str], Callable[[float, np.ndarray], list[float]]]:
    sys_params = dict(cfg.get("params", {}))
    if system_type == "damped_harmonic_oscillator":
        y0 = [float(x) for x in cfg.get("y0", [1.0, 0.0])]
        omega = float(sys_params.get("omega", 2.0))
        zeta = float(sys_params.get("zeta", 0.05))
        if len(y0) != 2:
            raise ValueError("damped_harmonic_oscillator expects y0=[x0, v0].")

        def rhs(_t: float, y: np.ndarray) -> list[float]:
            return [float(y[1]), -2.0 * zeta * omega * float(y[1]) - (omega**2) * float(y[0])]

        return y0, ["position_x", "velocity_v"], rhs

    if system_type == "lotka_volterra":
        y0 = [float(x) for x in cfg.get("y0", [10.0, 5.0])]
        alpha = float(sys_params.get("alpha", 1.1))
        beta = float(sys_params.get("beta", 0.4))
        gamma = float(sys_params.get("gamma", 0.4))
        delta = float(sys_params.get("delta", 0.1))
        if len(y0) != 2:
            raise ValueError("lotka_volterra expects y0=[prey0, predator0].")

        def rhs(_t: float, y: np.ndarray) -> list[float]:
            u, v = float(y[0]), float(y[1])
            return [alpha * u - beta * u * v, delta * u * v - gamma * v]

        return y0, ["prey_u", "predator_v"], rhs

    if system_type == "lorenz_attractor":
        y0 = [float(x) for x in cfg.get("y0", [1.0, 1.0, 1.0])]
        sigma = float(sys_params.get("sigma", 10.0))
        rho = float(sys_params.get("rho", 28.0))
        beta = float(sys_params.get("beta", 8.0 / 3.0))
        if len(y0) != 3:
            raise ValueError("lorenz_attractor expects y0=[x0, y0, z0].")

        def rhs(_t: float, y: np.ndarray) -> list[float]:
            x, yy, z = float(y[0]), float(y[1]), float(y[2])
            return [sigma * (yy - x), x * (rho - z) - yy, x * yy - beta * z]

        return y0, ["x", "y", "z"], rhs

    if system_type == "michaelis_menten":
        y0 = [float(x) for x in cfg.get("y0", [10.0, 1.0, 0.0, 0.0])]  # [S, E, ES, P]
        k1 = float(sys_params.get("k1", 1.0))
        kr = float(sys_params.get("k_rev", 0.2))
        kcat = float(sys_params.get("k_cat", 0.5))
        if len(y0) != 4:
            raise ValueError("michaelis_menten expects y0=[S0, E0, ES0, P0].")

        def rhs(_t: float, y: np.ndarray) -> list[float]:
            s_val, e_val, es_val, _p_val = float(y[0]), float(y[1]), float(y[2]), float(y[3])
            v_bind = k1 * e_val * s_val - kr * es_val
            v_cat = kcat * es_val
            return [-v_bind, -v_bind + v_cat, v_bind - v_cat, v_cat]

        return y0, ["substrate_S", "enzyme_E", "complex_ES", "product_P"], rhs

    raise ValueError(f"Unsupported system_type '{system_type}'.")


def _compute_invariant_drift(
    system_type: str,
    cfg: dict[str, Any],
    ys: np.ndarray,
) -> tuple[float | None, dict[str, Any]]:
    sys_params = dict(cfg.get("params", {}))
    if system_type == "lotka_volterra":
        alpha = float(sys_params.get("alpha", 1.1))
        beta = float(sys_params.get("beta", 0.4))
        gamma = float(sys_params.get("gamma", 0.4))
        delta = float(sys_params.get("delta", 0.1))
        u = np.clip(ys[0], 1e-12, None)
        v = np.clip(ys[1], 1e-12, None)
        ham = delta * u - gamma * np.log(u) + beta * v - alpha * np.log(v)
        drift = float(np.max(np.abs(ham - ham[0])))
        return round(drift, 10), {"invariant_name": "lotka_volterra_hamiltonian"}

    if system_type == "michaelis_menten":
        enz_total = ys[1] + ys[2]
        drift = float(np.max(np.abs(enz_total - enz_total[0])))
        return round(drift, 12), {"invariant_name": "total_enzyme_mass_conservation"}

    if system_type == "damped_harmonic_oscillator":
        omega = float(sys_params.get("omega", 2.0))
        zeta = float(sys_params.get("zeta", 0.05))
        energy = 0.5 * (ys[1] ** 2 + (omega * ys[0]) ** 2)
        extra: dict[str, Any] = {
            "energy_initial": round(float(energy[0]), 8),
            "energy_final": round(float(energy[-1]), 8),
        }
        if abs(zeta) <= 1e-12:
            drift = float(np.max(np.abs(energy - energy[0])))
            extra["invariant_name"] = "harmonic_energy_conservation"
            return round(drift, 10), extra
        return None, extra

    return None, {}


def run_ode_solver(input_path: Path, output_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    """Integrate dynamical system from JSON initial-condition specification and emit phase plot."""
    cfg = json.loads(input_path.read_text(encoding="utf-8"))
    system_type = str(params.get("system_type") or cfg.get("system_type") or "damped_harmonic_oscillator")
    method = str(params.get("solver_method", "DOP853"))
    raw_t_end = params["t_end"] if params.get("t_end") is not None else cfg.get("t_end", 10.0)
    t_end = float(raw_t_end)
    num_points = int(params.get("num_points", 200))
    rtol = float(params.get("rtol", 1e-8))
    atol = float(params.get("atol", 1e-10))

    y0, state_names, rhs = _build_system(system_type, cfg)
    t_eval = np.linspace(0.0, t_end, num_points)
    sol = solve_ivp(rhs, (0.0, t_end), y0, method=method, t_eval=t_eval, rtol=rtol, atol=atol)
    if not sol.success:
        raise RuntimeError(f"ODE solver failed: {sol.message}")

    output_dir.mkdir(parents=True, exist_ok=True)
    fieldnames = ["t", *state_names]
    rows: list[dict[str, float]] = []
    for idx in range(len(sol.t)):
        row: dict[str, float] = {"t": round(float(sol.t[idx]), 8)}
        for s_idx, sname in enumerate(state_names):
            row[sname] = round(float(sol.y[s_idx, idx]), 8)
        rows.append(row)

    with (output_dir / "trajectory.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    drift, extra = _compute_invariant_drift(system_type, cfg, sol.y)
    final_state = {sname: round(float(sol.y[i, -1]), 8) for i, sname in enumerate(state_names)}
    summary: dict[str, Any] = {
        "system_type": system_type,
        "solver_method": method,
        "t_end": t_end,
        "num_points": len(sol.t),
        "nfev": int(sol.nfev),
        "max_invariant_drift": drift,
        "final_state": final_state,
        **extra,
    }
    (output_dir / "physics_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8"
    )

    traces = [
        {
            "type": "scatter",
            "mode": "lines",
            "name": sname,
            "x": [round(float(t), 6) for t in sol.t],
            "y": [round(float(v), 6) for v in sol.y[i]],
        }
        for i, sname in enumerate(state_names)
    ]
    if system_type == "damped_harmonic_oscillator" and math.isfinite(float(sol.y[0, -1])):
        plot_title = f"Damped Harmonic Oscillator ({method}, t=[0, {t_end}])"
    else:
        plot_title = f"{system_type.replace('_', ' ').title()} Trajectory ({method})"

    plotly_spec = {
        "data": traces,
        "layout": {
            "title": plot_title,
            "xaxis": {"title": "Time (t)"},
            "yaxis": {"title": "State Magnitude"},
        },
    }
    (output_dir / "phase_trajectory.plotly.json").write_text(
        json.dumps(plotly_spec, indent=2, sort_keys=True), encoding="utf-8"
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-room Physics ODE Integrator CLI")
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    in_file = Path(cfg["inputs"]["config_file"])
    out_dir = Path(cfg["output_dir"])
    params = cfg.get("parameters", {})
    summary = run_ode_solver(in_file, out_dir, params)
    print(f"physics_ode_solver completed: system={summary['system_type']} nfev={summary['nfev']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
