"""Unit tests for Content-Addressed Storage and Phase 1 Scientific Format Validators."""

from __future__ import annotations

import io
from pathlib import Path

from packages.core_formats import detect_and_validate
from packages.core_storage import LocalCASStore

SAMPLE_PDB = b"""HEADER    TEST PEPTIDE
ATOM      1  N   ALA A   1      11.104  13.207   9.947  1.00 20.00           N
ATOM      2  CA  ALA A   1      12.560  13.207   9.947  1.00 20.00           C
ATOM      3  C   ALA A   1      13.060  14.640   9.947  1.00 20.00           C
ATOM      4  O   ALA A   1      12.300  15.610   9.947  1.00 20.00           O
ATOM      5  N   GLY A   2      14.370  14.760   9.947  1.00 18.00           N
ATOM      6  CA  GLY A   2      15.020  16.060   9.947  1.00 18.00           C
ATOM      7  C   GLY A   2      16.520  15.900   9.947  1.00 18.00           C
ATOM      8  O   GLY A   2      17.010  14.770   9.947  1.00 18.00           O
END
"""

SAMPLE_MMCIF = b"""data_test
_entry.id TEST
loop_
_atom_site.group_PDB
_atom_site.id
_atom_site.type_symbol
_atom_site.label_atom_id
_atom_site.label_alt_id
_atom_site.label_comp_id
_atom_site.label_asym_id
_atom_site.label_entity_id
_atom_site.label_seq_id
_atom_site.pdbx_PDB_ins_code
_atom_site.Cartn_x
_atom_site.Cartn_y
_atom_site.Cartn_z
_atom_site.occupancy
_atom_site.B_iso_or_equiv
_atom_site.auth_seq_id
_atom_site.auth_asym_id
_atom_site.pdbx_PDB_model_num
ATOM 1 N N . ALA A 1 1 ? 11.104 13.207 9.947 1.00 20.00 1 A 1
ATOM 2 C CA . ALA A 1 1 ? 12.560 13.207 9.947 1.00 20.00 1 A 1
ATOM 3 C C . ALA A 1 1 ? 13.060 14.640 9.947 1.00 20.00 1 A 1
"""


def test_local_cas_deduplication_and_streaming(tmp_path: Path) -> None:
    store = LocalCASStore(tmp_path / "cas")
    b1 = store.put_stream(io.BytesIO(b"scientific-payload-v1"))
    b2 = store.put_bytes(b"scientific-payload-v1")
    assert b1.sha256 == b2.sha256
    assert b1.byte_size == 21
    assert store.exists(b1.sha256)
    assert store.get_bytes(b1.sha256) == b"scientific-payload-v1"


def test_phase1_format_validators() -> None:
    res_pdb = detect_and_validate("test.pdb", SAMPLE_PDB)
    assert res_pdb.is_valid and res_pdb.detected_format == "pdb"
    assert res_pdb.summary_stats["atom_count"] == 8

    res_cif = detect_and_validate("test.cif", SAMPLE_MMCIF)
    assert res_cif.is_valid and res_cif.detected_format == "mmcif"
    assert res_cif.summary_stats["atom_count"] == 3

    res_fa = detect_and_validate("seqs.fasta", b">s1\nATGCATGCATGC\n>s2\nGGGGCCCC\n")
    assert res_fa.is_valid and res_fa.summary_stats["sequence_count"] == 2

    res_fq = detect_and_validate("reads.fastq", b"@r1\nATGC\n+\nIIII\n")
    assert res_fq.is_valid and res_fq.summary_stats["read_count"] == 1

    res_bad_fq = detect_and_validate("bad.fastq", b"@r1\nATGC\n+\nII\n")
    assert not res_bad_fq.is_valid

    res_csv = detect_and_validate("counts.csv", b"gene,log2fc,padj\nTP53,2.5,0.001\n")
    assert res_csv.is_valid and res_csv.summary_stats["rows"] == 1

    res_smi = detect_and_validate("ligands.smi", b"CCO ethanol\n")
    assert res_smi.is_valid
