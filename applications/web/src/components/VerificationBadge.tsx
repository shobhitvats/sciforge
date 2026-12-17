import React, { useState } from "react";
import { CheckCircle2, Globe2, PencilLine, ShieldCheck } from "lucide-react";

export type VerificationTier =
  | "benchmarked_l4"
  | "reference_l3"
  | "community_published"
  | "custom_draft";

interface VerificationBadgeProps {
  tier?: string;
  validationLevel?: number;
  sourceLabel?: string;
  compact?: boolean;
  interactive?: boolean;
}

const TIER_CONFIG: Record<
  VerificationTier,
  {
    label: string;
    shortLabel: string;
    cls: string;
    detail: string;
    Icon: React.ComponentType<{ className?: string }>;
  }
> = {
  benchmarked_l4: {
    label: "Benchmarked (L4)",
    shortLabel: "Benchmarked L4",
    cls: "sci-badge-verified",
    detail:
      "Validated against published scientific reference benchmarks (e.g. RCSB PDB crystals, NIST standards, RDKit panels). Executes locally with full reproducibility tracking.",
    Icon: ShieldCheck,
  },
  reference_l3: {
    label: "Reference Verified (L3)",
    shortLabel: "Reference L3",
    cls: "sci-badge-accent",
    detail:
      "Verified against deterministic ground-truth test inputs and conservation laws. Executes locally right out of the box.",
    Icon: CheckCircle2,
  },
  community_published: {
    label: "Community Published",
    shortLabel: "Published",
    cls: "sci-badge-neutral",
    detail:
      "External peer-reviewed or DOI-archived open-science workflow from nf-core, WorkflowHub, Dockstore, ELIXIR bio.tools, or Zenodo. Not locally benchmarked inside SciForge.",
    Icon: Globe2,
  },
  custom_draft: {
    label: "Custom Draft",
    shortLabel: "Custom Draft",
    cls: "sci-badge-amber",
    detail:
      "You edited steps or parameters from the verified template. Run it to inspect outputs and verify your custom protocol.",
    Icon: PencilLine,
  },
};

export function resolveVerificationTier(
  tier?: string,
  validationLevel?: number,
  isModified?: boolean
): VerificationTier {
  if (isModified || tier === "custom_draft") return "custom_draft";
  if (tier === "community_published") return "community_published";
  if (tier === "benchmarked_l4" || (validationLevel !== undefined && validationLevel >= 4)) {
    return "benchmarked_l4";
  }
  return "reference_l3";
}

export const VerificationBadge: React.FC<VerificationBadgeProps> = ({
  tier,
  validationLevel,
  sourceLabel,
  compact = false,
  interactive = true,
}) => {
  const [open, setOpen] = useState(false);
  const resolved = resolveVerificationTier(tier, validationLevel);
  const cfg = TIER_CONFIG[resolved];
  const Icon = cfg.Icon;
  const label =
    resolved === "community_published" && sourceLabel
      ? sourceLabel
      : compact
        ? cfg.shortLabel
        : cfg.label;

  if (!interactive) {
    return (
      <span
        title={cfg.detail}
        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold ${cfg.cls}`}
      >
        <Icon className="w-3 h-3 shrink-0" />
        <span>{label}</span>
      </span>
    );
  }

  return (
    <span className="relative inline-flex items-center">
      <button
        type="button"
        title={cfg.detail}
        onClick={(e) => {
          e.stopPropagation();
          setOpen((v) => !v);
        }}
        onBlur={() => setOpen(false)}
        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold cursor-help transition-opacity hover:opacity-90 ${cfg.cls}`}
      >
        <Icon className="w-3 h-3 shrink-0" />
        <span>{label}</span>
      </button>
      {open && (
        <span
          role="tooltip"
          className="absolute left-0 top-full mt-1.5 z-40 w-64 p-2.5 rounded-xl sci-elevated text-[11px] font-normal text-[var(--ink-secondary)] leading-relaxed shadow-lg"
        >
          <strong className="block text-[var(--ink-primary)] mb-0.5">{cfg.label}</strong>
          {cfg.detail}
        </span>
      )}
    </span>
  );
};
