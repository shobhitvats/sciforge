"""Phase 1 scientific format sniffers and structural validators (clean-room)."""

from __future__ import annotations

import gzip
import io
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import gemmi
import polars as pl
from Bio import SeqIO
from rdkit import Chem, RDLogger
from rdkit.Chem import Descriptors

RDLogger.DisableLog("rdApp.*")  # type: ignore[attr-defined]

PDB_EXTS = {".pdb", ".ent"}
MMCIF_EXTS = {".cif", ".mmcif"}
FASTA_EXTS = {".fa", ".fasta", ".fna", ".faa"}
FASTQ_EXTS = {".fq", ".fastq"}
CSV_EXTS = {".csv"}
TSV_EXTS = {".tsv", ".tab"}
JSON_EXTS = {".json"}
SDF_EXTS = {".sdf"}
MOL_EXTS = {".mol"}
SMILES_EXTS = {".smi", ".smiles"}
VCF_EXTS = {".vcf"}


@dataclass(slots=True)
class FormatValidationResult:
    """Structured outcome of format detection and scientific file integrity checks."""

    detected_format: str
    is_valid: bool
    errors: list[str] = field(default_factory=list)
    summary_stats: dict[str, Any] = field(default_factory=dict)
    preview_text: str = ""


def _strip_gz(filename: str) -> tuple[str, bool]:
    lower = filename.lower()
    if lower.endswith(".gz"):
        return lower[:-3], True
    return lower, False


def _decode_bytes(raw: bytes, is_gz: bool) -> str:
    payload = gzip.decompress(raw) if is_gz else raw
    return payload.decode("utf-8", errors="replace")


def _validate_structure(text: str, fmt: str) -> FormatValidationResult:
    try:
        if fmt == "mmcif":
            doc = gemmi.cif.read_string(text)
            if len(doc) == 0:
                return FormatValidationResult(fmt, False, ["Empty mmCIF document."])
            st = gemmi.make_structure_from_block(doc[0])
        else:
            st = gemmi.read_pdb_string(text)
        if len(st) == 0:
            return FormatValidationResult(fmt, False, [f"No coordinate models found in {fmt.upper()} file."])
        model = st[0]
        chains = [ch.name for ch in model]
        atom_count = sum(len(res) for ch in model for res in ch)
        res_count = sum(len(ch) for ch in model)
        if atom_count == 0:
            return FormatValidationResult(fmt, False, [f"Zero ATOM/HETATM records parsed in {fmt.upper()}."])
        preview = "\n".join(text.splitlines()[:20])
        return FormatValidationResult(
            detected_format=fmt,
            is_valid=True,
            summary_stats={
                "models": len(st),
                "chains": chains,
                "chain_count": len(chains),
                "residue_count": res_count,
                "atom_count": atom_count,
                "resolution": st.resolution if st.resolution > 0 else None,
            },
            preview_text=preview,
        )
    except Exception as exc:
        return FormatValidationResult(fmt, False, [f"Failed to parse {fmt.upper()}: {exc}"])


def _validate_fasta(text: str) -> FormatValidationResult:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines or not lines[0].startswith(">"):
        return FormatValidationResult("fasta", False, ["FASTA must start with '>' header line."])
    records = list(SeqIO.parse(io.StringIO(text), "fasta"))
    if not records:
        return FormatValidationResult("fasta", False, ["No valid FASTA sequences parsed."])
    empty = [r.id for r in records if len(r.seq) == 0]
    if empty:
        return FormatValidationResult("fasta", False, [f"Empty sequence(s) for ID(s): {', '.join(empty[:5])}"])
    lengths = sorted((len(r.seq) for r in records), reverse=True)
    total_len = sum(lengths)
    half = total_len / 2.0
    running = 0
    n50 = lengths[0]
    for ln in lengths:
        running += ln
        if running >= half:
            n50 = ln
            break
    preview = "\n".join(text.splitlines()[:16])
    return FormatValidationResult(
        detected_format="fasta",
        is_valid=True,
        summary_stats={
            "sequence_count": len(records),
            "total_residues_or_bp": total_len,
            "min_length": lengths[-1],
            "max_length": lengths[0],
            "n50": n50,
        },
        preview_text=preview,
    )


def _validate_fastq(text: str) -> FormatValidationResult:
    lines = [ln.rstrip("\r\n") for ln in text.splitlines() if ln.strip()]
    if not lines:
        return FormatValidationResult("fastq", False, ["Empty FASTQ file."])
    if len(lines) % 4 != 0:
        return FormatValidationResult("fastq", False, [f"FASTQ line count ({len(lines)}) is not divisible by 4."])
    read_count = len(lines) // 4
    total_bp = 0
    phred_sum = 0
    for idx in range(read_count):
        hdr, seq, plus, qual = lines[idx * 4 : (idx + 1) * 4]
        if not hdr.startswith("@"):
            return FormatValidationResult("fastq", False, [f"Record {idx + 1}: missing '@' header."])
        if not plus.startswith("+"):
            return FormatValidationResult("fastq", False, [f"Record {idx + 1}: missing '+' separator."])
        if len(seq) == 0 or len(seq) != len(qual):
            return FormatValidationResult(
                "fastq", False, [f"Record {idx + 1}: sequence length ({len(seq)}) != quality length ({len(qual)})."]
            )
        total_bp += len(seq)
        phred_sum += sum(ord(ch) - 33 for ch in qual)
    mean_phred = round(phred_sum / max(total_bp, 1), 2)
    preview = "\n".join(lines[:16])
    return FormatValidationResult(
        detected_format="fastq",
        is_valid=True,
        summary_stats={
            "read_count": read_count,
            "total_bases": total_bp,
            "mean_phred": mean_phred,
        },
        preview_text=preview,
    )


def _validate_tabular(raw: bytes, is_gz: bool, fmt: str) -> FormatValidationResult:
    sep = "\t" if fmt == "tsv" else ","
    try:
        payload = gzip.decompress(raw) if is_gz else raw
        df = pl.read_csv(io.BytesIO(payload), separator=sep)
        if df.width == 0:
            return FormatValidationResult(fmt, False, [f"Zero columns detected in {fmt.upper()}."])
        preview = "\n".join(_decode_bytes(raw, is_gz).splitlines()[:15])
        return FormatValidationResult(
            detected_format=fmt,
            is_valid=True,
            summary_stats={
                "rows": df.height,
                "columns": df.width,
                "column_names": df.columns[:50],
                "dtypes": {col: str(dt) for col, dt in zip(df.columns[:50], df.dtypes[:50], strict=False)},
            },
            preview_text=preview,
        )
    except Exception as exc:
        return FormatValidationResult(fmt, False, [f"Failed to parse {fmt.upper()}: {exc}"])


def _validate_json(text: str) -> FormatValidationResult:
    try:
        parsed = json.loads(text)
        kind = type(parsed).__name__
        size = len(parsed) if isinstance(parsed, (dict, list)) else 1
        preview = "\n".join(text.splitlines()[:20])
        return FormatValidationResult(
            detected_format="json",
            is_valid=True,
            summary_stats={"root_type": kind, "top_level_items": size},
            preview_text=preview,
        )
    except Exception as exc:
        return FormatValidationResult("json", False, [f"Invalid JSON: {exc}"])


def _validate_small_cif(text: str) -> FormatValidationResult:
    try:
        doc = gemmi.cif.read_string(text)
        if len(doc) == 0:
            return FormatValidationResult("cif", False, ["Empty CIF document."])
        block = doc[0]
        small = gemmi.make_small_structure_from_block(block)
        cell_a = block.find_value("_cell_length_a")
        cell_b = block.find_value("_cell_length_b")
        cell_c = block.find_value("_cell_length_c")
        if not (cell_a and cell_b and cell_c) and not small.sites:
            return FormatValidationResult("cif", False, ["CIF missing unit cell parameters and atomic sites."])
        space_group = small.spacegroup_hm or (block.find_value("_symmetry_space_group_name_H-M") or "P1").strip("'\"")
        preview = "\n".join(text.splitlines()[:25])
        return FormatValidationResult(
            detected_format="cif",
            is_valid=True,
            summary_stats={
                "cell_a": round(small.cell.a, 4),
                "cell_b": round(small.cell.b, 4),
                "cell_c": round(small.cell.c, 4),
                "alpha": round(small.cell.alpha, 3),
                "beta": round(small.cell.beta, 3),
                "gamma": round(small.cell.gamma, 3),
                "space_group": space_group,
                "site_count": len(small.sites),
            },
            preview_text=preview,
        )
    except Exception as exc:
        return FormatValidationResult("cif", False, [f"Failed to parse IUCr CIF: {exc}"])


def _validate_chem_text(text: str, fmt: str) -> FormatValidationResult:
    stripped = text.strip()
    if not stripped:
        return FormatValidationResult(fmt, False, [f"Empty {fmt.upper()} file."])
    mols: list[Chem.Mol] = []
    if fmt == "mol":
        if "M  END" not in text:
            return FormatValidationResult(fmt, False, ["MOL missing CTAB 'M  END' terminator."])
        mol = Chem.MolFromMolBlock(text, sanitize=True)
        if mol is None:
            return FormatValidationResult(fmt, False, ["Invalid MOL CTAB molecular graph."])
        mols = [mol]
    elif fmt == "sdf":
        if "M  END" not in text:
            return FormatValidationResult(fmt, False, ["SDF missing CTAB 'M  END' terminator."])
        suppl = Chem.ForwardSDMolSupplier(io.BytesIO(text.encode("utf-8")), sanitize=True)
        bad_records = 0
        for mol in suppl:
            if mol is None:
                bad_records += 1
            else:
                mols.append(mol)
        if not mols:
            return FormatValidationResult(fmt, False, ["No valid molecules parsed in SDF file."])
        if bad_records:
            return FormatValidationResult(fmt, False, [f"SDF contains {bad_records} invalid CTAB record(s)."])
    else:
        lines = [ln.strip() for ln in stripped.splitlines() if ln.strip() and not ln.startswith("#")]
        if not lines:
            return FormatValidationResult("smiles", False, ["No SMILES entries found."])
        for idx, line in enumerate(lines, start=1):
            tok = line.split()[0]
            mol = Chem.MolFromSmiles(tok)
            if mol is None:
                return FormatValidationResult("smiles", False, [f"Line {idx}: invalid SMILES '{tok}'."])
            mols.append(mol)

    mws = [float(Descriptors.MolWt(m)) for m in mols]  # type: ignore[attr-defined]
    mean_mw = round(sum(mws) / len(mws), 3) if mws else 0.0
    stats_key = "molecule_count" if fmt in {"sdf", "mol"} else "entry_count"
    return FormatValidationResult(
        fmt,
        True,
        summary_stats={stats_key: len(mols), "mean_mw": mean_mw},
        preview_text="\n".join(stripped.splitlines()[:15]),
    )


def _validate_vcf(text: str) -> FormatValidationResult:
    stripped = text.strip()
    if not stripped:
        return FormatValidationResult("vcf", False, ["Empty VCF file."])
    has_chrom_header = False
    sample_count = 0
    variant_count = 0
    quals: list[float] = []
    pass_count = 0
    chroms: set[str] = set()
    for line in stripped.splitlines():
        if not line:
            continue
        if line.startswith("##"):
            continue
        if line.startswith("#CHROM"):
            cols = line.split("\t")
            if len(cols) < 8:
                return FormatValidationResult("vcf", False, ["Invalid VCF #CHROM header (expected >= 8 columns)."])
            has_chrom_header = True
            if len(cols) > 9:
                sample_count = len(cols) - 9
            continue
        if line.startswith("#"):
            continue
        cols = line.split("\t")
        if len(cols) < 8:
            return FormatValidationResult("vcf", False, [f"Malformed VCF variant row (only {len(cols)} columns)."])
        variant_count += 1
        chroms.add(cols[0])
        if cols[5] not in {".", ""}:
            try:
                quals.append(float(cols[5]))
            except ValueError:
                pass
        if cols[6] in {"PASS", "."}:
            pass_count += 1

    if not has_chrom_header:
        return FormatValidationResult(
            "vcf",
            False,
            ["VCF missing required '#CHROM\\tPOS\\tID\\tREF\\tALT\\tQUAL\\tFILTER\\tINFO' header."],
        )
    if variant_count == 0:
        return FormatValidationResult("vcf", False, ["VCF contains header but zero variant records."])
    mean_qual = round(sum(quals) / len(quals), 2) if quals else None
    return FormatValidationResult(
        detected_format="vcf",
        is_valid=True,
        summary_stats={
            "variant_count": variant_count,
            "chromosome_count": len(chroms),
            "sample_count": sample_count,
            "pass_or_unfiltered_count": pass_count,
            "mean_qual": mean_qual,
        },
        preview_text="\n".join(stripped.splitlines()[:25]),
    )


def detect_and_validate(
    filename: str, raw_bytes: bytes, declared_format: str | None = None
) -> FormatValidationResult:
    """Detect Phase 1+ scientific format from filename/content and validate integrity."""
    base_name, is_gz = _strip_gz(filename)
    ext = Path(base_name).suffix.lower()

    fmt = declared_format.lower() if declared_format else None
    if fmt is None:
        if ext in PDB_EXTS:
            fmt = "pdb"
        elif ext in MMCIF_EXTS:
            fmt = "mmcif"
        elif ext in FASTA_EXTS:
            fmt = "fasta"
        elif ext in FASTQ_EXTS:
            fmt = "fastq"
        elif ext in CSV_EXTS:
            fmt = "csv"
        elif ext in TSV_EXTS:
            fmt = "tsv"
        elif ext in JSON_EXTS:
            fmt = "json"
        elif ext in SDF_EXTS:
            fmt = "sdf"
        elif ext in MOL_EXTS:
            fmt = "mol"
        elif ext in SMILES_EXTS:
            fmt = "smiles"
        elif ext in VCF_EXTS:
            fmt = "vcf"
        else:
            fmt = "unknown"

    if fmt in {"csv", "tsv"}:
        return _validate_tabular(raw_bytes, is_gz, fmt)

    try:
        text = _decode_bytes(raw_bytes, is_gz)
    except Exception as exc:
        return FormatValidationResult(fmt, False, [f"Failed to decompress/decode file: {exc}"])

    if fmt == "mmcif" and declared_format is None:
        if "_cell_length_a" in text and "_atom_site.Cartn_x" not in text:
            fmt = "cif"

    if fmt == "cif":
        return _validate_small_cif(text)
    if fmt in {"pdb", "mmcif"}:
        return _validate_structure(text, fmt)
    if fmt == "fasta":
        return _validate_fasta(text)
    if fmt == "fastq":
        return _validate_fastq(text)
    if fmt == "json":
        return _validate_json(text)
    if fmt in {"sdf", "mol", "smiles"}:
        return _validate_chem_text(text, fmt)
    if fmt == "vcf":
        return _validate_vcf(text)

    return FormatValidationResult(
        detected_format="unknown",
        is_valid=False,
        errors=[f"Unsupported or unrecognized scientific format for '{filename}'."],
    )
