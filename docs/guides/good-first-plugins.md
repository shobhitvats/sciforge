# Good First Plugin Contributions (Open Science Roadmap)

Want to contribute your domain expertise to SciForge and get credited in `CITATION.cff` / release notes? Every plugin below fits into **1 folder (`integrations/<name>/`)** using permissive Apache-2.0/MIT/BSD Python libraries and is automatically indexed into the **0-token `CapabilityGraphIndex`**.

## Scaffold Any Plugin in 5 Seconds

```bash
uv run python scripts/new_plugin.py \
  --key compbio.codon_bias \
  --name "Codon Usage & ENC Calculator" \
  --domain computational_biology \
  --formats fasta
```

This generates `plugin.yaml`, `runner.py`, and a starter `pytest` file immediately.

---

## 8 High-Impact Starter Plugins Needed Across Domains

| # | Plugin Key (`domain`) | Input -> Output | Recommended OSS Engine | Validation Target (Level 3/4) |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `compbio.codon_bias` (`computational_biology`) | `fasta` -> JSON + Plotly bar | `biopython` | Effective Number of Codons (Wright 1990) & RSCU against benchmark CDS |
| 2 | `compbio.motif_scanner` (`computational_biology`) | `fasta` -> JSON + sequence logo | `biopython` | Exact IUPAC / regex motif counts + positional distribution |
| 3 | `chem.pka_ion_states` (`computational_chemistry`) | `smiles` -> JSON + pH curves | `rdkit` + `scipy` | Henderson-Hasselbalch microspecies fraction checks |
| 4 | `chem.reaction_balance` (`computational_chemistry`) | `smiles` -> JSON stoichiometry | `rdkit` | Atom-map conservation & molecular weight delta assertions |
| 5 | `physics.curve_fit_nls` (`computational_physics`) | `csv` -> JSON + Plotly fit + residuals | `scipy.optimize.curve_fit` | NIST StRD nonlinear regression reference datasets (`Misra1a`, `Chwirut1`) |
| 6 | `materials.bandgap_dos` (`materials_science`) | `csv` -> JSON + DOS Plotly chart | `numpy` / `scipy` | Known VASP/Quantum ESPRESSO DOS Fermi-level & gap integration fixture |
| 7 | `materials.xrd_phase_match` (`materials_science`) | `cif` + `csv` -> JSON Bragg match | `gemmi` + `scipy` | Compare experimental powder 2-theta peaks against simulated CIF reflections |
| 8 | `datascience.survival_km` (`scientific_data_science`) | `csv` -> JSON + Kaplan-Meier step curve | `scipy` / `numpy` | Log-rank p-value + median survival against reference clinical cohort |

*(Open an issue using `.github/ISSUE_TEMPLATE/new_scientific_plugin.yml` to claim one and discuss reference datasets!)*
