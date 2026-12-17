import React, { useEffect, useMemo, useState } from "react";
import { Activity, Command, Cpu, Database, FileText, FlaskConical, FolderKanban, Moon, Search, Settings, Sparkles, Sun, X } from "lucide-react";
import type { WorkflowCatalogBlueprint } from "../../api/client";

interface CommandPaletteModalProps {
  open: boolean;
  darkMode: boolean;
  catalog: WorkflowCatalogBlueprint[];
  onClose: () => void;
  onSelectWorkflow: (blueprint: WorkflowCatalogBlueprint) => void;
  onSwitchTab: (tab: "workspace" | "datasets" | "workflows" | "runs" | "reports" | "compute" | "admin") => void;
  onSwitchViewMode: (mode: "coscientist" | "advanced") => void;
  onToggleTheme: (trigger: HTMLElement | null) => void;
}

export const CommandPaletteModal: React.FC<CommandPaletteModalProps> = ({
  open,
  darkMode,
  catalog,
  onClose,
  onSelectWorkflow,
  onSwitchTab,
  onSwitchViewMode,
  onToggleTheme,
}) => {
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!open) setQuery("");
  }, [open]);

  const matchingCatalog = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return catalog.slice(0, 8);
    return catalog
      .filter(
        (w) =>
          w.name.toLowerCase().includes(q) ||
          w.domain_label.toLowerCase().includes(q) ||
          w.category.toLowerCase().includes(q)
      )
      .slice(0, 10);
  }, [catalog, query]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-20 px-4 bg-black/50 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        className="w-full max-w-xl sci-elevated rounded-2xl p-4 space-y-3"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2 border-b border-[var(--border-subtle)] pb-2.5">
          <Search className="w-4 h-4 text-[var(--ink-muted)]" />
          <input
            autoFocus
            type="text"
            placeholder="Jump to workflow, workbench module, Co-Scientist, or theme..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="flex-1 bg-transparent text-sm text-[var(--ink-primary)] focus:outline-none"
          />
          <button type="button" onClick={onClose} className="p-1 rounded-lg sci-btn-ghost">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="space-y-1 max-h-80 overflow-y-auto">
          <div className="text-[10px] font-semibold uppercase tracking-wide text-[var(--ink-muted)] px-2 pt-1">
            Quick Actions
          </div>
          <button
            type="button"
            onClick={() => {
              onSwitchViewMode("coscientist");
              onClose();
            }}
            className="w-full text-left px-3 py-2 rounded-xl sci-btn-ghost flex items-center gap-2 text-xs"
          >
            <Sparkles className="w-3.5 h-3.5 text-[var(--accent-primary)]" />
            Open AI Co-Scientist
          </button>
          <button
            type="button"
            onClick={() => {
              onSwitchViewMode("advanced");
              onSwitchTab("workflows");
              onClose();
            }}
            className="w-full text-left px-3 py-2 rounded-xl sci-btn-ghost flex items-center gap-2 text-xs"
          >
            <Command className="w-3.5 h-3.5 text-[var(--accent-primary)]" />
            Open Workflow Studio (60 Ready + 150,000+ Global)
          </button>
          <div className="grid grid-cols-3 gap-1 px-1 py-1">
            {(
              [
                ["datasets", "Data Files", Database],
                ["runs", "Results & Runs", Activity],
                ["workspace", "Lab Notebook", FolderKanban],
                ["reports", "Reports", FileText],
                ["compute", "Compute", Cpu],
                ["admin", "Settings", Settings],
              ] as const
            ).map(([tKey, tLabel, Icon]) => (
              <button
                key={tKey}
                type="button"
                onClick={() => {
                  onSwitchViewMode("advanced");
                  onSwitchTab(tKey);
                  onClose();
                }}
                className="text-left px-2.5 py-1.5 rounded-lg sci-btn-ghost flex items-center gap-1.5 text-[11px]"
              >
                <Icon className="w-3 h-3 text-[var(--accent-primary)] shrink-0" />
                <span className="truncate">{tLabel}</span>
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={(e) => {
              onToggleTheme(e.currentTarget);
              onClose();
            }}
            className="w-full text-left px-3 py-2 rounded-xl sci-btn-ghost flex items-center gap-2 text-xs"
          >
            {darkMode ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
            Switch to {darkMode ? "Light" : "Dark"} Theme
          </button>

          <div className="text-[10px] font-semibold uppercase tracking-wide text-[var(--ink-muted)] px-2 pt-2">
            Verified Workflows ({matchingCatalog.length})
          </div>
          {matchingCatalog.map((bp) => (
            <button
              key={bp.id}
              type="button"
              onClick={() => {
                onSelectWorkflow(bp);
                onClose();
              }}
              className="w-full text-left px-3 py-2 rounded-xl sci-btn-ghost flex items-center justify-between gap-2 text-xs"
            >
              <span className="inline-flex items-center gap-2 min-w-0">
                <FlaskConical className="w-3.5 h-3.5 text-[var(--accent-primary)] shrink-0" />
                <span className="truncate font-medium">{bp.name}</span>
              </span>
              <span className="text-[10px] text-[var(--ink-muted)] shrink-0">{bp.category}</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
};
