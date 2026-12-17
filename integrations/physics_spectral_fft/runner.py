"""Clean-room FFT Power Spectral Density, harmonic peak detection, and Savitzky-Golay denoising CLI."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import find_peaks, savgol_filter


def run_spectral_fft(input_path: Path, output_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    """Compute real FFT power spectrum, dominant frequency peaks, and Savitzky-Golay filter."""
    window_type = str(params.get("window", "hann"))
    savgol_win = int(params.get("savgol_window", 9))
    detrend = bool(params.get("detrend_mean", True))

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
        raise ValueError("Signal table requires at least two numeric columns (time, amplitude).")

    times: list[float] = []
    values: list[float] = []
    for row in reader:
        if len(row) < 2:
            continue
        try:
            times.append(float(row[0]))
            values.append(float(row[1]))
        except ValueError:
            continue

    n = len(values)
    if n < 16:
        raise ValueError("Signal FFT analysis requires at least 16 uniform time-series samples.")

    t_arr = np.asarray(times, dtype=float)
    y_arr = np.asarray(values, dtype=float)
    if detrend:
        y_centered = y_arr - float(np.mean(y_arr))
    else:
        y_centered = y_arr.copy()

    dt = float(np.median(np.diff(t_arr)))
    if dt <= 0:
        raise ValueError("Time column must be strictly increasing.")

    if window_type == "hann":
        win = np.hanning(n)
    elif window_type == "hamming":
        win = np.hamming(n)
    else:
        win = np.ones(n, dtype=float)

    freqs = np.fft.rfftfreq(n, d=dt)
    fft_vals = np.fft.rfft(y_centered * win)
    psd = (np.abs(fft_vals) ** 2) / max(1.0, float(np.sum(win**2)))

    odd_win = savgol_win if savgol_win % 2 == 1 else savgol_win + 1
    odd_win = min(odd_win, n if n % 2 == 1 else n - 1)
    odd_win = max(5, odd_win)
    filtered = savgol_filter(y_arr, window_length=odd_win, polyorder=2)

    peaks, _ = find_peaks(psd[1:], height=float(np.max(psd[1:]) * 0.08) if len(psd) > 1 else 0.0)
    peak_indices = sorted((int(idx + 1) for idx in peaks), key=lambda idx: float(psd[idx]), reverse=True)
    dominant_freq = float(freqs[peak_indices[0]]) if peak_indices else float(freqs[int(np.argmax(psd[1:]) + 1)])
    dominant_power = float(psd[peak_indices[0]]) if peak_indices else float(np.max(psd[1:]))

    total_power = float(np.sum(psd[1:])) or 1e-12
    probs = np.clip(psd[1:] / total_power, 1e-12, 1.0)
    spectral_entropy = float(-np.sum(probs * np.log2(probs)) / max(1.0, math.log2(max(2, len(probs)))))

    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "power_spectrum.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["frequency_hz", "power_spectral_density"])
        for f_val, p_val in zip(freqs, psd, strict=False):
            writer.writerow([f"{float(f_val):.6f}", f"{float(p_val):.6e}"])

    summary = {
        "sample_count": n,
        "sampling_rate_hz": round(1.0 / dt, 4),
        "window_function": window_type,
        "dominant_frequency_hz": round(dominant_freq, 5),
        "dominant_power": round(dominant_power, 6),
        "spectral_entropy_norm": round(spectral_entropy, 4),
        "harmonic_peak_count": len(peak_indices),
        "top_frequencies_hz": [round(float(freqs[i]), 5) for i in peak_indices[:5]],
        "savgol_window_used": odd_win,
        "residual_noise_std": round(float(np.std(y_arr - filtered)), 5),
    }
    (output_dir / "spectral_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    plotly_spec = {
        "data": [
            {
                "type": "scatter",
                "mode": "lines",
                "name": "Power Spectral Density",
                "x": [round(float(x), 5) for x in freqs[1:]],
                "y": [round(float(p), 6) for p in psd[1:]],
                "line": {"color": "#2563eb", "width": 2},
            }
        ],
        "layout": {
            "title": f"FFT Power Spectrum (Peak = {dominant_freq:.3f} Hz, Window = {window_type})",
            "xaxis": {"title": "Frequency (Hz)"},
            "yaxis": {"title": "Power Spectral Density"},
        },
    }
    (output_dir / "spectrum_plot.plotly.json").write_text(json.dumps(plotly_spec, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-room Spectral FFT CLI")
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    summary = run_spectral_fft(Path(cfg["inputs"]["signal_table"]), Path(cfg["output_dir"]), cfg.get("parameters", {}))
    print(f"physics_spectral_fft completed: peak_hz={summary['dominant_frequency_hz']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
