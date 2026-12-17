import React, { useEffect, useMemo, useRef, useState } from "react";
import { RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import { AtomPoint, parseStructureAtoms } from "../utils/structureParser";

interface StructureViewerProps {
  structureText: string;
  format: string;
  filename: string;
  darkMode?: boolean;
}

const CHAIN_COLORS = ["#2563eb", "#059669", "#d97706", "#dc2626", "#7c3aed", "#0891b2"];

export const StructureViewer: React.FC<StructureViewerProps> = ({
  structureText,
  format,
  filename,
  darkMode = false,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [rotY, setRotY] = useState(0.5);
  const [rotX, setRotX] = useState(0.25);
  const [zoom, setZoom] = useState(1.0);
  const [colorMode, setColorMode] = useState<"chain" | "bfactor">("chain");
  const dragRef = useRef<{ active: boolean; x: number; y: number }>({ active: false, x: 0, y: 0 });

  const atoms = useMemo(() => parseStructureAtoms(structureText, format), [structureText, format]);
  const chains = useMemo(() => Array.from(new Set(atoms.map((a) => a.chain))), [atoms]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const width = canvas.width;
    const height = canvas.height;
    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = darkMode ? "#0b1118" : "#f5f7fa";
    ctx.fillRect(0, 0, width, height);

    if (atoms.length === 0) {
      ctx.fillStyle = darkMode ? "#8fa3b8" : "#546476";
      ctx.font = "12px sans-serif";
      ctx.fillText("No backbone coordinates found to render.", 20, height / 2);
      return;
    }

    const maxExtent = Math.max(
      1,
      ...atoms.map((a) => Math.hypot(a.x, a.y, a.z))
    );
    const scale = ((Math.min(width, height) * 0.38) / maxExtent) * zoom;

    const cosY = Math.cos(rotY);
    const sinY = Math.sin(rotY);
    const cosX = Math.cos(rotX);
    const sinX = Math.sin(rotX);

    const minB = Math.min(...atoms.map((a) => a.bfactor));
    const maxB = Math.max(...atoms.map((a) => a.bfactor), minB + 1);

    const projected = atoms.map((atom, idx) => {
      const x1 = atom.x * cosY + atom.z * sinY;
      const z1 = -atom.x * sinY + atom.z * cosY;
      const y2 = atom.y * cosX - z1 * sinX;
      const z2 = atom.y * sinX + z1 * cosX;
      return {
        idx,
        atom,
        sx: width / 2 + x1 * scale,
        sy: height / 2 - y2 * scale,
        depth: z2,
      };
    });

    const colorFor = (a: AtomPoint): string => {
      if (colorMode === "chain") {
        const ci = Math.max(0, chains.indexOf(a.chain));
        return CHAIN_COLORS[ci % CHAIN_COLORS.length];
      }
      const norm = Math.min(1, Math.max(0, (a.bfactor - minB) / (maxB - minB)));
      const r = Math.round(37 + norm * 200);
      const g = Math.round(99 + (1 - Math.abs(norm - 0.5) * 2) * 80);
      const b = Math.round(235 - norm * 190);
      return `rgb(${r}, ${g}, ${b})`;
    };

    ctx.lineWidth = 2;
    for (let i = 1; i < projected.length; i++) {
      const prev = projected[i - 1];
      const curr = projected[i];
      if (prev.atom.chain !== curr.atom.chain) continue;
      const dist = Math.hypot(
        curr.atom.x - prev.atom.x,
        curr.atom.y - prev.atom.y,
        curr.atom.z - prev.atom.z
      );
      if (dist <= 8.0) {
        ctx.strokeStyle = colorFor(curr.atom);
        ctx.beginPath();
        ctx.moveTo(prev.sx, prev.sy);
        ctx.lineTo(curr.sx, curr.sy);
        ctx.stroke();
      }
    }

    const sorted = [...projected].sort((a, b) => a.depth - b.depth);
    for (const pt of sorted) {
      ctx.fillStyle = colorFor(pt.atom);
      ctx.beginPath();
      ctx.arc(pt.sx, pt.sy, 3.2, 0, Math.PI * 2);
      ctx.fill();
    }
  }, [atoms, chains, rotX, rotY, zoom, colorMode, darkMode]);

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="text-[var(--ink-muted)]">
          3D Backbone ({filename} · {atoms.length} nodes · chains: {chains.join(", ") || "none"})
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setColorMode(colorMode === "chain" ? "bfactor" : "chain")}
            className="px-2.5 py-1 rounded-lg sci-btn-secondary text-xs"
          >
            Color: {colorMode === "chain" ? "Chain" : "B-factor"}
          </button>
          <button
            type="button"
            aria-label="Zoom In"
            onClick={() => setZoom((z) => Math.min(3.5, z * 1.2))}
            className="p-1.5 rounded-lg sci-btn-secondary"
          >
            <ZoomIn className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            aria-label="Zoom Out"
            onClick={() => setZoom((z) => Math.max(0.4, z / 1.2))}
            className="p-1.5 rounded-lg sci-btn-secondary"
          >
            <ZoomOut className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            aria-label="Reset View"
            onClick={() => {
              setRotX(0.25);
              setRotY(0.5);
              setZoom(1.0);
            }}
            className="p-1.5 rounded-lg sci-btn-secondary"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      <canvas
        ref={canvasRef}
        width={560}
        height={300}
        onMouseDown={(e) => {
          dragRef.current = { active: true, x: e.clientX, y: e.clientY };
        }}
        onMouseMove={(e) => {
          if (!dragRef.current.active) return;
          const dx = e.clientX - dragRef.current.x;
          const dy = e.clientY - dragRef.current.y;
          dragRef.current = { active: true, x: e.clientX, y: e.clientY };
          setRotY((r) => r + dx * 0.01);
          setRotX((r) => r + dy * 0.01);
        }}
        onMouseUp={() => {
          dragRef.current.active = false;
        }}
        onMouseLeave={() => {
          dragRef.current.active = false;
        }}
        className="w-full rounded-xl border border-[var(--border-subtle)] cursor-grab active:cursor-grabbing"
      />
    </div>
  );
};
