import { describe, expect, it } from "vitest";
import { parseStructureAtoms } from "./structureParser";

describe("parseStructureAtoms", () => {
  it("extracts centered CA backbone atoms, chain, and B-factor from PDB text", () => {
    const pdb = [
      "ATOM      1  N   ALA A   1       0.000   0.000   0.000  1.00 10.00           N",
      "ATOM      2  CA  ALA A   1       1.000   2.000   3.000  1.00 12.50           C",
      "ATOM      3  CA  GLY B   2       3.000   4.000   5.000  1.00 28.50           C",
    ].join("\n");

    const atoms = parseStructureAtoms(pdb, "pdb");
    expect(atoms).toHaveLength(2);
    expect(atoms[0].chain).toBe("A");
    expect(atoms[0].bfactor).toBeCloseTo(12.5);
    expect(atoms[1].chain).toBe("B");
    expect(atoms[1].bfactor).toBeCloseTo(28.5);
    // Centered around centroid (2, 3, 4) -> (-1, -1, -1) and (1, 1, 1)
    expect(atoms[0].x).toBeCloseTo(-1.0);
    expect(atoms[1].x).toBeCloseTo(1.0);
  });

  it("extracts backbone coordinates from mmCIF _atom_site loop", () => {
    const cif = [
      "data_test",
      "loop_",
      "_atom_site.group_PDB",
      "_atom_site.label_atom_id",
      "_atom_site.auth_asym_id",
      "_atom_site.auth_seq_id",
      "_atom_site.Cartn_x",
      "_atom_site.Cartn_y",
      "_atom_site.Cartn_z",
      "_atom_site.B_iso_or_equiv",
      "ATOM CA C 10 10.0 0.0 0.0 15.0",
      "ATOM CA C 11 14.0 0.0 0.0 25.0",
    ].join("\n");

    const atoms = parseStructureAtoms(cif, "mmcif");
    expect(atoms).toHaveLength(2);
    expect(atoms[0].chain).toBe("C");
    expect(atoms[0].resSeq).toBe("10");
    expect(atoms[0].x).toBeCloseTo(-2.0);
    expect(atoms[1].x).toBeCloseTo(2.0);
  });

  it("returns empty array for empty or malformed inputs", () => {
    expect(parseStructureAtoms("", "pdb")).toEqual([]);
    expect(parseStructureAtoms("HEADER EMPTY", "pdb")).toEqual([]);
  });
});
