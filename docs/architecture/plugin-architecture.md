# Domain Plugin Architecture (`plugin.yaml` SDK)

**Document ID:** ARC-005  
**Date:** 2026-12-16  
**Design Goal:** Allow the domain-independent core to host clean-room Computational Biology plugins in Stage 2, and later Chemistry, Physics, Materials Science, and Data Science plugins without modifying core control-plane code.

---

## 1. Plugin Contract Principles
1. **Declarative Manifest First:** Every tool or pipeline registers via a versioned `plugin.yaml` file validated at startup against a strict JSON Schema.
2. **Typed Data Flow:** Inputs and outputs declare scientific formats (`pdb`, `mmcif`, `fastq`, `csv`, etc.) so the UI prevents incompatible dataset wiring before execution.
3. **Immutable Image Pinning:** Production plugins must reference an OCI image by **immutable digest** (`@sha256:...`), never floating `:latest` tags.
4. **Honest Validation Metadata:** Every plugin displays its verified Validation Level (`1` to `6`) and reference test fixture path.

---

## 2. Example `plugin.yaml` Specification (Clean-Room Structural QC)

```yaml
apiVersion: sciplatform.io/v1alpha1
kind: ScientificPlugin
metadata:
  key: compbio.structure_qc
  version: 0.1.0
  name: Macromolecular Structure Quality & Geometry Inspector
  domain: computational_biology
  license: Apache-2.0
  authors:
    - SciPlatform Core Team
  validation:
    level: 3 # 1=Implemented, 2=UnitTested, 3=RefTested, 4=Benchmarked, 5=Reviewed, 6=Validated
    reference_dataset_ids: ["rcsb:1CRN", "rcsb:4HHB"]
    benchmark_report_path: "tests/validation/compbio_structure_qc_v0.1.0.md"

runtime:
  adapter: local_container # or nextflow_local
  image: "ghcr.io/sciplatform/compbio-struct-qc@sha256:0000000000000000"
  entrypoint: ["python", "-m", "compbio_struct_qc.cli"]
  resources:
    default_cpus: 2
    default_memory_mb: 1024
    requires_gpu: false
    network_access: none

inputs:
  - name: structure_file
    label: Protein Structure (PDB or mmCIF)
    formats: ["pdb", "mmcif"]
    required: true
    multiple: false

parameters_schema:
  type: object
  properties:
    include_hetatms:
      type: boolean
      title: Include Ligands & Heteroatoms
      default: true
      description: "Whether to include HETATM records in residue completeness and clash summaries."
    exclude_waters:
      type: boolean
      title: Exclude Solvent Waters (HOH)
      default: true
    sasa_probe_radius_a:
      type: number
      title: Solvent Probe Radius (Angstrom)
      default: 1.4
      minimum: 0.5
      maximum: 3.0

outputs:
  - name: qc_summary
    format: json
    role: metrics
  - name: residue_metrics
    format: csv
    role: table
  - name: ramachandran_plot
    format: plotly_json
    role: visualization

visualizations:
  - type: molstar_3d
    source_input: structure_file
    overlay_table: residue_metrics
  - type: plotly
    source_output: ramachandran_plot
```

---

## 3. Plugin Lifecycle & Sandboxing
- **Discovery:** Built-in plugins live in `integrations/<plugin_dir>/plugin.yaml`; organization-custom plugins register via API (Stage 4) after schema + license validation.
- **UI Auto-Generation:** React frontend renders Guided Form controls directly from `parameters_schema` (using JSON Schema -> React Form), plus a synchronized YAML/JSON raw editor tab for power users.
- **Sandboxing:** Plugins run with `--network=none` (no arbitrary internet exfiltration during scientific compute), read-only input mounts, and strict memory/CPU cgroup caps.
