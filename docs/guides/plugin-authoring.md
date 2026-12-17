# Authoring a New Scientific Plugin (`integrations/`)

SciForge discovers scientific engines declaratively via `integrations/<plugin_folder>/plugin.yaml` and automatically indexes them into both the Workflow Studio UI and the **0-token `CapabilityGraphIndex`**.

## 1. Create Plugin Directory

```
integrations/
  physics_harmonic_fit/
    plugin.yaml
    runner.py
```

## 2. Declare `plugin.yaml`

```yaml
metadata:
  key: physics.harmonic_fit
  version: 1.0.0
  name: Damped Harmonic Oscillator Curve Fit
  domain: computational_physics
  license: Apache-2.0
  description: Fit damped sinusoid decay parameters from CSV telemetry via SciPy curve_fit.
  validation:
    level: 3
    reference_dataset_ids:
      - harmonic_reference_csv

runtime:
  adapter: local_subprocess
  image: local/python3.12
  entrypoint: ["python", "runner.py"]
  resources:
    default_cpus: 1
    default_memory_mb: 512

inputs:
  - name: timeseries_csv
    label: Time-Series CSV (t, y)
    formats: ["csv"]
    required: true

outputs:
  - name: fit_metrics
    filename: metrics.json
    format: json
    role: metrics
  - name: fit_plot
    filename: fit_curve.plotly.json
    format: json
    role: plot

parameters_schema:
  type: object
  properties:
    damping_guess:
      type: number
      title: Initial Damping Guess
      default: 0.1
      minimum: 0.0
```

> **Cross-Platform Tip:** Use `["python", "runner.py"]` cleanly — `LocalSubprocessAdapter` resolves `"python"` and `"python3"` automatically to the active Python 3.12 `sys.executable` on Linux, macOS, and Windows.

## 3. Register Custom Plugins Outside the Core Repo

Point `SCIPLATFORM_EXTRA_PLUGINS_DIR=/path/to/my_plugins` before launching `./launch.sh` or `.\launch.ps1` to load private or experimental community plugins without editing core repository files.

## 4. Validate Before Submitting a PR

1. Add unit + reference benchmark checks verifying outputs against known analytic or published values (follow `docs/science/validation-framework.md`).
2. Confirm clean-room & permissive licensing:
   `uv run python scripts/check_hygiene.py && uv run pytest -v`
