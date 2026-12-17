# Supported Scientific Formats & Validation Sniffers

**Document ID:** SCI-003  
**Date:** 2026-12-16

---

## 1. Phase 1 Formats (Stage 1–2 MVP)

| Format | Extensions | Domain | Primary Parser / Validator | Structural Validation Checks on Ingest |
| :--- | :--- | :--- | :--- | :--- |
| **PDB** | `.pdb`, `.ent`, `.pdb.gz` | Structural Biology | `Gemmi` / `Biotite` | Presence of `ATOM`/`HETATM` records, valid 3D float coordinates, chain/residue indexing |
| **mmCIF** | `.cif`, `.mmcif`, `.cif.gz` | Structural Biology | `Gemmi` | Valid CIF dictionary block, `_atom_site` coordinate loop integrity |
| **FASTA** | `.fa`, `.fasta`, `.fna`, `.faa` | Sequence Bio | `Biopython SeqIO` | `>` header syntax, valid IUPAC nucleotide/amino-acid alphabet check, sequence count & N50 |
| **FASTQ** | `.fq`, `.fastq`, `.fastq.gz` | Sequencing | Streaming Python / `FastQC` | 4-line record cadence (`@`, seq, `+`, qual), equal sequence & Phred quality string lengths |
| **CSV / TSV** | `.csv`, `.tsv`, `.csv.gz` | General / Stats | `Polars` | Consistent delimiter, column count parity, inferred dtype schema, missing-value profile |
| **JSON** | `.json` | Metadata / Config | `orjson` / JSON Schema | UTF-8 & valid JSON syntax |
| **SDF / MOL / SMILES** | `.sdf`, `.mol`, `.smi` | Cheminformatics *(Basic Reg in MVP; RDKit plugin Stage 5)* | Format sniffer (`V2000`/`V3000` header, `$$$$` delimiter, valid SMILES token check) | Basic syntax & molecule count; full chemical sanitization in Stage 5 RDKit plugin |

---

## 2. Phase 2 Formats (Stage 3–5 Expansion)
- **Genomics/Variant:** `BAM`/`CRAM` (via `samtools`/`pysam` index check), `VCF`/`BCF` (header + contig verification).
- **High-Throughput Tabular & Arrays:** `Parquet`, `HDF5`/`AnnData` (`.h5ad` for single-cell RNA-seq).
- **Molecular Dynamics & Physics:** `.xtc`, `.dcd`, `.trr` (via `MDAnalysis` in Stage 3–4), `.vasp`/`POSCAR`/`xyz` (Stage 5).
- **Imaging:** `OME-TIFF` metadata registration (Stage 5+).
