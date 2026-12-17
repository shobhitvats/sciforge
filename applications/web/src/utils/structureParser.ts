export interface AtomPoint {
  x: number;
  y: number;
  z: number;
  chain: string;
  atomName: string;
  resSeq: string;
  bfactor: number;
}

export function parseStructureAtoms(text: string, format: string): AtomPoint[] {
  const rawAtoms: AtomPoint[] = [];
  const lines = text.split(/\r?\n/);
  const isCif = format.toLowerCase() === "mmcif" || text.includes("_atom_site.");

  if (isCif) {
    const colOrder: string[] = [];
    let inLoop = false;
    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith("#")) continue;
      if (trimmed === "loop_") {
        colOrder.length = 0;
        inLoop = true;
        continue;
      }
      if (inLoop && trimmed.startsWith("_atom_site.")) {
        colOrder.push(trimmed);
        continue;
      }
      if (inLoop && colOrder.length > 0 && (trimmed.startsWith("ATOM") || trimmed.startsWith("HETATM"))) {
        const parts = trimmed.split(/\s+/);
        const idx = (k: string) => colOrder.indexOf(k);
        const ix = idx("_atom_site.Cartn_x");
        const iy = idx("_atom_site.Cartn_y");
        const iz = idx("_atom_site.Cartn_z");
        if (ix >= 0 && iy >= 0 && iz >= 0 && parts.length > Math.max(ix, iy, iz)) {
          const iAtom = idx("_atom_site.label_atom_id");
          const iChain =
            idx("_atom_site.auth_asym_id") >= 0
              ? idx("_atom_site.auth_asym_id")
              : idx("_atom_site.label_asym_id");
          const iSeq =
            idx("_atom_site.auth_seq_id") >= 0
              ? idx("_atom_site.auth_seq_id")
              : idx("_atom_site.label_seq_id");
          const iB = idx("_atom_site.B_iso_or_equiv");
          const x = Number.parseFloat(parts[ix]);
          const y = Number.parseFloat(parts[iy]);
          const z = Number.parseFloat(parts[iz]);
          if (Number.isFinite(x) && Number.isFinite(y) && Number.isFinite(z)) {
            rawAtoms.push({
              x,
              y,
              z,
              chain: iChain >= 0 ? parts[iChain] : "A",
              atomName: iAtom >= 0 ? parts[iAtom] : "CA",
              resSeq: iSeq >= 0 ? parts[iSeq] : "0",
              bfactor: iB >= 0 && Number.isFinite(Number.parseFloat(parts[iB])) ? Number.parseFloat(parts[iB]) : 20,
            });
          }
        }
      } else if (inLoop && colOrder.length > 0 && trimmed.startsWith("_")) {
        inLoop = false;
      }
    }
  } else {
    for (const line of lines) {
      if (!(line.startsWith("ATOM  ") || line.startsWith("HETATM")) || line.length < 54) continue;
      const atomName = line.slice(12, 16).trim();
      const chain = line.slice(21, 22).trim() || "A";
      const resSeq = line.slice(22, 26).trim();
      const x = Number.parseFloat(line.slice(30, 38));
      const y = Number.parseFloat(line.slice(38, 46));
      const z = Number.parseFloat(line.slice(46, 54));
      const bParsed = line.length >= 66 ? Number.parseFloat(line.slice(60, 66)) : 20;
      if (Number.isFinite(x) && Number.isFinite(y) && Number.isFinite(z)) {
        rawAtoms.push({
          x,
          y,
          z,
          chain,
          atomName,
          resSeq,
          bfactor: Number.isFinite(bParsed) ? bParsed : 20,
        });
      }
    }
  }

  const caOnly = rawAtoms.filter((a) => a.atomName === "CA" || a.atomName === "P");
  const chosen = caOnly.length >= 2 ? caOnly : rawAtoms;
  if (chosen.length === 0) return [];

  let cx = 0;
  let cy = 0;
  let cz = 0;
  for (const a of chosen) {
    cx += a.x;
    cy += a.y;
    cz += a.z;
  }
  cx /= chosen.length;
  cy /= chosen.length;
  cz /= chosen.length;

  return chosen.map((a) => ({ ...a, x: a.x - cx, y: a.y - cy, z: a.z - cz }));
}
