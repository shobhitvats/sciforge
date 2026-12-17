# Open Reference & Benchmark Datasets (Clean-Room Licensing)

**Document ID:** SCI-004  
**Date:** 2026-12-16  
**Rule:** All test fixtures and validation benchmarks must use **permissively licensed public datasets** (`CC0` / `Public Domain` / `MIT` / `BSD`). Never commit restricted commercial/proprietary datasets (e.g., CSD, DrugBank).

---

## 1. Structural Biology Reference Set (RCSB PDB — `CC0 1.0 Public Domain`)
Clean-room test suite for `compbio-struct-qc` (independent public structures covering small monomers, multimers, nucleic acids, ligands, and low-resolution edge cases):

| PDB ID | Class / Test Purpose | Format Coverage |
| :--- | :--- | :--- |
| `1CRN` | Crambin (46 aa, ultra-high 0.945 Å resolution, disulfides) | `.pdb` + `.cif` baseline sanity & Ramachandran |
| `4HHB` | Human Deoxyhemoglobin (heterotetramer, heme HETATM + Fe) | Multi-chain assembly, `include_hetatms` toggle |
| `1UBQ` | Ubiquitin (76 aa standard fold benchmark) | Secondary structure (DSSP) & SASA benchmark |
| `1BNA` | B-DNA dodecamer | Nucleic acid chain handling (non-protein edge case) |
| `3PTB` | Trypsin + Benzamidine ligand | Protein-ligand pocket / HETATM handling |
| `1TZY` | Multi-chain / alternate conformations (`altloc`) | Alternate conformation & missing-atom resilience |

## 2. Sequence & Genomics Reference Set (NCBI / EBI / `nf-core/test-datasets`)
- **FASTA Validation:** Reviewed UniProt/Swiss-Prot small FASTA set (CC-BY-4.0) + synthetic malformed FASTA edge fixtures (empty seqs, non-IUPAC chars, duplicate IDs).
- **FASTQ Validation:** Public `nf-core/test-datasets` tiny paired-end Illumina FASTQ subset (MIT license, <5 MB — ideal for CI regression tests on `14 GiB` laptop).

## 3. Biostatistics Reference Set
- **R/SciPy Standard Benchmarks:** NIST StRD statistical reference datasets (Public Domain) for numerical variance/t-test/ANOVA accuracy + synthetic controlled differential-expression matrices with known ground-truth log2FC and Benjamini-Hochberg FDR.
