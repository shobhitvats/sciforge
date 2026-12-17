import React, { useEffect, useMemo, useState } from "react";
import {
  Activity,
  Award,
  BookOpen,
  CheckCircle2,
  Copy,
  Download,
  FileCode2,
  GitCompare,
  PackageCheck,
  RefreshCw,
  XCircle,
} from "lucide-react";
import type {
  ApiClient,
  RunArtifactsResponse,
  RunMethodsDraftResponse,
  SystemCapabilitiesResponse,
  WorkflowRunItem,
} from "../../api/client";
import { StructureViewer } from "../StructureViewer";

const PlotlyChart = React.lazy(() =>
  import("../PlotlyChart").then((m) => ({ default: m.PlotlyChart }))
);

const FRIENDLY_RUN_LABELS: Record<string, string> = {
  "compbio.nf_seq_pipeline": "Sequence Quality & GC Pipeline",
  "compbio.seq_qc": "Fast Sequence & Read QC",
  "compbio.msa_phylogeny": "Sequence Alignment & Phylogeny",
  "compbio.variant_vcf_qc": "Variant Call (VCF) Audit",
  "compbio.enrichment_ora": "Pathway Enrichment (ORA)",
  "compbio.structure_qc": "3D Protein Structure Audit",
  "compbio.tabular_stats": "Differential Cohort Statistics",
  "chem.mol_descriptors": "ADME & Drug-Likeness Scorer",
  "chem.scaffold_analysis": "Scaffold Diversity & Alerts",
  "physics.ode_solver": "Differential Kinetics Simulator",
  "physics.spectral_fft": "Spectral FFT Signal Analyzer",
  "physics.monte_carlo_ising": "Ising Spin Monte Carlo",
  "materials.crystal_qc": "Crystal Symmetry & PXRD",
  "materials.birch_murnaghan_eos": "Birch-Murnaghan EOS Fitter",
  "datascience.tabular_ml": "Cross-Validated Tabular ML",
  "datascience.dim_reduction": "PCA & K-Means Clustering",
};

interface RunsProvenanceModuleProps {
  client: ApiClient;
  runs: WorkflowRunItem[];
  initialRunId?: string | null;
  darkMode: boolean;
  capabilities?: SystemCapabilitiesResponse | null;
  onRefresh: () => Promise<void>;
  onNotice: (msg: string) => void;
  onError: (msg: string) => void;
}

export const RunsProvenanceModule: React.FC<RunsProvenanceModuleProps> = ({
  client,
  runs,
  initialRunId,
  darkMode,
  capabilities = null,
  onRefresh,
  onNotice,
  onError,
}) => {
  const showApproval = capabilities?.features.run_approval ?? true;
  const [selectedRunDetail, setSelectedRunDetail] = useState<WorkflowRunItem | null>(null);
  const [artifacts, setArtifacts] = useState<RunArtifactsResponse | null>(null);
  const [compareA, setCompareA] = useState("");
  const [compareB, setCompareB] = useState("");
  const [compareResult, setCompareResult] = useState<Record<string, unknown> | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [methodsDraft, setMethodsDraft] = useState<RunMethodsDraftResponse | null>(null);
  const [methodsTab, setMethodsTab] = useState<"markdown" | "latex" | "bibtex">("markdown");
  const [copiedNotice, setCopiedNotice] = useState<string | null>(null);

  const inspectRun = async (runId: string) => {
    setMethodsDraft(null);
    try {
      const [detail, art] = await Promise.all([
        client.getRunDetail(runId),
        client.getRunArtifacts(runId).catch(() => null),
      ]);
      setSelectedRunDetail(detail);
      setArtifacts(art);
    } catch (err) {
      onError((err as Error).message);
    }
  };

  const handleLoadMethodsDraft = async (runId: string) => {
    try {
      const draft = await client.getRunMethodsDraft(runId);
      setMethodsDraft(draft);
      setCopiedNotice(null);
    } catch (err) {
      onError((err as Error).message);
    }
  };

  const handleCopyMethodsText = async (label: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedNotice(`Copied ${label}`);
      window.setTimeout(() => setCopiedNotice(null), 2000);
    } catch {
      onNotice(`Ready to copy ${label} from box below`);
    }
  };

  const leaderboardData = useMemo(() => {
    const succeeded = runs.filter((r) => r.status === "succeeded");
    if (succeeded.length < 2) return null;
    const targetPlugin =
      selectedRunDetail && selectedRunDetail.status === "succeeded"
        ? selectedRunDetail.plugin_key
        : succeeded[0].plugin_key;
    const groupRuns = succeeded.filter((r) => r.plugin_key === targetPlugin).slice(0, 8);
    if (groupRuns.length < 2) return null;

    const metricKeys: string[] = [];
    for (const r of groupRuns) {
      for (const [k, v] of Object.entries(r.metrics || {})) {
        if (typeof v === "number" && !metricKeys.includes(k) && metricKeys.length < 4) {
          metricKeys.push(k);
        }
      }
    }

    const sweepParam = String(groupRuns[0].param_overrides?._sweep_param || "");
    const primaryMetric = metricKeys[0] || null;
    const sensitivityFigure =
      sweepParam && primaryMetric
        ? {
            data: [
              {
                x: groupRuns
                  .map((r) => r.param_overrides?._sweep_value ?? r.params?.[sweepParam])
                  .slice()
                  .reverse(),
                y: groupRuns
                  .map((r) => (r.metrics?.[primaryMetric] as number | undefined) ?? null)
                  .slice()
                  .reverse(),
                type: "scatter",
                mode: "lines+markers",
                name: primaryMetric,
              },
            ],
            layout: {
              title: `${FRIENDLY_RUN_LABELS[targetPlugin] || targetPlugin}: ${primaryMetric} vs ${sweepParam}`,
              xaxis: { title: sweepParam },
              yaxis: { title: primaryMetric },
              height: 240,
            },
          }
        : null;

    return { targetPlugin, groupRuns, metricKeys, sensitivityFigure };
  }, [runs, selectedRunDetail]);

  useEffect(() => {
    if (initialRunId) {
      void inspectRun(initialRunId);
    } else if (!selectedRunDetail && runs.length > 0) {
      void inspectRun(runs[0].id);
    }
  }, [initialRunId, runs.length]);

  const hasActiveRuns = runs.some((r) => r.status === "queued" || r.status === "running");

  useEffect(() => {
    if (!hasActiveRuns) return;
    const timer = window.setInterval(() => {
      void onRefresh();
      if (selectedRunDetail && (selectedRunDetail.status === "queued" || selectedRunDetail.status === "running")) {
        void inspectRun(selectedRunDetail.id);
      }
    }, 2500);
    return () => window.clearInterval(timer);
  }, [hasActiveRuns, selectedRunDetail?.id, selectedRunDetail?.status]);

  const handleRetry = async (runId: string) => {
    try {
      const retried = await client.retryRun(runId);
      await onRefresh();
      onNotice(`Restarted analysis (${retried.id.slice(0, 8)})`);
    } catch (err) {
      onError((err as Error).message);
    }
  };

  const handleCancel = async (runId: string) => {
    try {
      await client.cancelRun(runId);
      await onRefresh();
      onNotice("Cancelled running analysis");
    } catch (err) {
      onError((err as Error).message);
    }
  };

  const handleApproval = async (runId: string, statusVal: string) => {
    try {
      const updated = await client.setRunApproval(runId, statusVal, "Verified in Results Studio");
      setSelectedRunDetail(updated);
      await onRefresh();
      onNotice(`Marked analysis as ${statusVal}`);
    } catch (err) {
      onError((err as Error).message);
    }
  };

  const handleCompare = async () => {
    if (!compareA || !compareB || compareA === compareB) return;
    try {
      const diff = await client.compareRuns(compareA, compareB);
      setCompareResult(diff);
    } catch (err) {
      onError((err as Error).message);
    }
  };

  const statusBadge = (statusStr: string) => {
    if (statusStr === "succeeded") return "sci-badge-verified";
    if (statusStr === "failed" || statusStr === "cancelled") return "sci-badge-danger";
    if (statusStr === "running") return "sci-badge-accent";
    return "sci-badge-amber";
  };

  return (
    <div className="h-full overflow-y-auto pr-1 space-y-4">
      <div className="p-5 rounded-2xl sci-surface space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-[var(--accent-primary)]" />
            <h2 className="font-semibold text-base">Analysis Results & Reproducibility ({runs.length})</h2>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <button
              type="button"
              onClick={() => {
                setRefreshing(true);
                void onRefresh()
                  .then(() => {
                    if (selectedRunDetail) return inspectRun(selectedRunDetail.id);
                  })
                  .finally(() => setRefreshing(false));
              }}
              className="px-2.5 py-1 rounded-lg sci-btn-secondary inline-flex items-center gap-1"
              title="Refresh runs"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${refreshing || hasActiveRuns ? "animate-spin" : ""}`} />
              Refresh
            </button>
            <select
              value={compareA}
              onChange={(e) => setCompareA(e.target.value)}
              className="px-2 py-1 rounded-lg sci-input text-xs"
            >
              <option value="">Compare First Run...</option>
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.plugin_key} ({r.id.slice(0, 6)})
                </option>
              ))}
            </select>
            <select
              value={compareB}
              onChange={(e) => setCompareB(e.target.value)}
              className="px-2 py-1 rounded-lg sci-input text-xs"
            >
              <option value="">Compare Second Run...</option>
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.plugin_key} ({r.id.slice(0, 6)})
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => void handleCompare()}
              disabled={!compareA || !compareB || compareA === compareB}
              className="px-2.5 py-1 rounded-lg sci-btn-secondary inline-flex items-center gap-1 disabled:opacity-40"
            >
              <GitCompare className="w-3.5 h-3.5" />
              Compare
            </button>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="sci-table-head">
              <tr>
                <th className="py-2 px-3">Workflow Analysis</th>
                <th className="py-2 px-3">Status</th>
                <th className="py-2 px-3">Duration</th>
                <th className="py-2 px-3">Package Status</th>
                <th className="py-2 px-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="sci-table-body">
              {runs.map((r) => (
                <tr key={r.id}>
                  <td className="py-2.5 px-3">
                    <div className="font-semibold text-[var(--ink-primary)]">
                      {FRIENDLY_RUN_LABELS[r.plugin_key] || r.plugin_key}
                    </div>
                    <div className="text-[11px] text-[var(--ink-muted)] font-mono-data">
                      {r.plugin_key} · #{r.id.slice(0, 6)} · v{r.plugin_version}
                    </div>
                  </td>
                  <td className="py-2.5 px-3">
                    <span className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${statusBadge(r.status)}`}>
                      {r.status}
                    </span>
                  </td>
                  <td className="py-2.5 px-3 font-mono-data">
                    {r.wall_time_ms !== null ? `${r.wall_time_ms} ms` : "—"}
                  </td>
                  <td className="py-2.5 px-3 text-[11px] text-[var(--ink-secondary)]">
                    {r.ro_crate_blob_sha256 ? "Package Ready" : "Pending"}
                  </td>
                  <td className="py-2.5 px-3 text-right">
                    <div className="inline-flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => void inspectRun(r.id)}
                        className="px-2.5 py-1 rounded-lg sci-btn-secondary font-medium"
                      >
                        View Charts & Results
                      </button>
                      {(r.status === "queued" || r.status === "running") && (
                        <button
                          type="button"
                          onClick={() => void handleCancel(r.id)}
                          className="p-1.5 rounded-lg sci-btn-ghost text-[var(--accent-danger)]"
                          title="Cancel"
                        >
                          <XCircle className="w-3.5 h-3.5" />
                        </button>
                      )}
                      {r.status === "failed" && (
                        <button
                          type="button"
                          onClick={() => void handleRetry(r.id)}
                          className="p-1.5 rounded-lg sci-btn-ghost"
                          title="Retry"
                        >
                          <RefreshCw className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
              {runs.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-[var(--ink-muted)]">
                    No results recorded yet. Launch any workflow from Workflows or AI Co-Scientist.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {leaderboardData && (
        <div className="p-4 rounded-2xl sci-surface space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Award className="w-4 h-4 text-[var(--accent-verified)]" />
              <h3 className="font-semibold text-sm">
                Multi-Run Leaderboard ({FRIENDLY_RUN_LABELS[leaderboardData.targetPlugin] || leaderboardData.targetPlugin})
              </h3>
            </div>
            <span className="text-[11px] text-[var(--ink-muted)]">
              Comparing {leaderboardData.groupRuns.length} completed runs
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="sci-table-head">
                <tr>
                  <th className="py-1.5 px-2.5">Run</th>
                  <th className="py-1.5 px-2.5">Parameter Setting</th>
                  {leaderboardData.metricKeys.map((mk) => (
                    <th key={mk} className="py-1.5 px-2.5">
                      {mk}
                    </th>
                  ))}
                  <th className="py-1.5 px-2.5">Time</th>
                </tr>
              </thead>
              <tbody className="sci-table-body font-mono-data">
                {leaderboardData.groupRuns.map((gr) => {
                  const sweepKey = String(gr.param_overrides?._sweep_param || "");
                  const sweepVal = gr.param_overrides?._sweep_value;
                  return (
                    <tr
                      key={gr.id}
                      onClick={() => void inspectRun(gr.id)}
                      className="cursor-pointer hover:bg-[var(--bg-subtle)]"
                    >
                      <td className="py-1.5 px-2.5 font-semibold text-[var(--accent-primary)]">#{gr.id.slice(0, 6)}</td>
                      <td className="py-1.5 px-2.5">
                        {sweepKey ? `${sweepKey}=${JSON.stringify(sweepVal)}` : "default"}
                      </td>
                      {leaderboardData.metricKeys.map((mk) => (
                        <td key={mk} className="py-1.5 px-2.5">
                          {typeof gr.metrics?.[mk] === "number" ? Number(gr.metrics[mk]).toFixed(4) : "—"}
                        </td>
                      ))}
                      <td className="py-1.5 px-2.5 text-[var(--ink-muted)]">{gr.wall_time_ms ?? 0} ms</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {leaderboardData.sensitivityFigure && (
            <React.Suspense
              fallback={<div className="text-xs text-[var(--ink-muted)]">Loading sensitivity plot...</div>}
            >
              <PlotlyChart figure={leaderboardData.sensitivityFigure} darkMode={darkMode} />
            </React.Suspense>
          )}
        </div>
      )}

      {compareResult && (
        <div className="p-4 rounded-2xl sci-elevated space-y-3">
          <div className="flex items-center justify-between">
            <h4 className="font-semibold text-sm">Side-by-Side Parameter & Result Diff</h4>
            <button type="button" onClick={() => setCompareResult(null)} className="text-xs px-2 py-1 rounded sci-btn-ghost">
              Close
            </button>
          </div>
          {(() => {
            const metricDiffs = (compareResult.metrics_diff || {}) as Record<string, { run_a?: unknown; run_b?: unknown }>;
            const paramDiffs = (compareResult.param_diffs || {}) as Record<string, { run_a?: unknown; run_b?: unknown }>;
            const rows = [
              ...Object.entries(paramDiffs).map(([k, v]) => ({ kind: "Parameter", key: k, a: v.run_a, b: v.run_b })),
              ...Object.entries(metricDiffs).map(([k, v]) => ({ kind: "Metric", key: k, a: v.run_a, b: v.run_b })),
            ];
            return rows.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="sci-table-head">
                    <tr>
                      <th className="py-1.5 px-2.5">Type</th>
                      <th className="py-1.5 px-2.5">Field</th>
                      <th className="py-1.5 px-2.5">First Run</th>
                      <th className="py-1.5 px-2.5">Second Run</th>
                    </tr>
                  </thead>
                  <tbody className="sci-table-body font-mono-data">
                    {rows.map((row) => (
                      <tr key={`${row.kind}-${row.key}`}>
                        <td className="py-1.5 px-2.5 text-[var(--ink-muted)]">{row.kind}</td>
                        <td className="py-1.5 px-2.5 font-semibold">{row.key}</td>
                        <td className="py-1.5 px-2.5">{JSON.stringify(row.a)}</td>
                        <td className="py-1.5 px-2.5">{JSON.stringify(row.b)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="text-xs text-[var(--ink-muted)]">No differing parameters or metrics recorded between these runs.</div>
            );
          })()}
          <details className="text-xs">
            <summary className="cursor-pointer font-medium text-[var(--ink-muted)]">Raw Comparison JSON</summary>
            <pre className="mt-2 p-3 rounded-xl sci-code-block text-[11px] font-mono-data overflow-x-auto max-h-56">
              {JSON.stringify(compareResult, null, 2)}
            </pre>
          </details>
        </div>
      )}

      {selectedRunDetail && (
        <div className="p-5 rounded-2xl sci-elevated space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <h3 className="font-semibold text-base">{selectedRunDetail.plugin_key}</h3>
                <span className={`px-2 py-0.5 rounded-full text-[11px] ${statusBadge(selectedRunDetail.status)}`}>
                  {selectedRunDetail.status}
                </span>
                {showApproval && selectedRunDetail.approval_status && (
                  <span className="px-2 py-0.5 rounded-full text-[11px] sci-badge-neutral">
                    Review: {selectedRunDetail.approval_status}
                  </span>
                )}
              </div>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {selectedRunDetail.status === "succeeded" && (
                <button
                  type="button"
                  onClick={() => void handleLoadMethodsDraft(selectedRunDetail.id)}
                  className="px-2.5 py-1.5 rounded-xl sci-btn-secondary text-xs inline-flex items-center gap-1"
                >
                  <BookOpen className="w-3.5 h-3.5 text-[var(--accent-primary)]" />
                  Methods &amp; BibTeX
                </button>
              )}
              <button
                type="button"
                onClick={() => void client.downloadRunNotebook(selectedRunDetail.id)}
                className="px-2.5 py-1.5 rounded-xl sci-btn-secondary text-xs inline-flex items-center gap-1"
              >
                <FileCode2 className="w-3.5 h-3.5" />
                Jupyter Notebook
              </button>
              <button
                type="button"
                onClick={() => void client.downloadRunProvenance(selectedRunDetail.id)}
                className="px-2.5 py-1.5 rounded-xl sci-btn-secondary text-xs inline-flex items-center gap-1"
              >
                <PackageCheck className="w-3.5 h-3.5" />
                Provenance Record
              </button>
              {selectedRunDetail.ro_crate_blob_sha256 && (
                <button
                  type="button"
                  onClick={() =>
                    void client.downloadBlob(
                      `/api/v1/runs/${selectedRunDetail.id}/ro-crate`,
                      `repro-package-${selectedRunDetail.id.slice(0, 8)}.zip`
                    )
                  }
                  className="px-2.5 py-1.5 rounded-xl sci-btn-primary text-xs inline-flex items-center gap-1"
                >
                  <Download className="w-3.5 h-3.5" />
                  Reproducibility Package
                </button>
              )}
              {showApproval && selectedRunDetail.status === "succeeded" && (
                <button
                  type="button"
                  onClick={() => void handleApproval(selectedRunDetail.id, "approved")}
                  className="px-2.5 py-1.5 rounded-xl sci-btn-secondary text-xs inline-flex items-center gap-1"
                >
                  <CheckCircle2 className="w-3.5 h-3.5 text-[var(--accent-verified)]" />
                  Approve
                </button>
              )}
            </div>
          </div>

          {selectedRunDetail.error_summary && (
            <div className="p-3 rounded-xl sci-alert-error text-xs">{selectedRunDetail.error_summary}</div>
          )}

          {methodsDraft && (
            <div className="p-4 rounded-xl sci-subtle space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  {(
                    [
                      ["markdown", "Journal Methods (Markdown)"],
                      ["latex", "LaTeX"],
                      ["bibtex", "BibTeX Citations"],
                    ] as const
                  ).map(([tKey, tLabel]) => (
                    <button
                      key={tKey}
                      type="button"
                      onClick={() => setMethodsTab(tKey)}
                      className={`px-2.5 py-1 rounded-lg text-xs font-medium ${
                        methodsTab === tKey ? "sci-btn-primary" : "sci-btn-ghost"
                      }`}
                    >
                      {tLabel}
                    </button>
                  ))}
                </div>
                <div className="flex items-center gap-2">
                  {copiedNotice && <span className="text-[11px] text-[var(--accent-verified)]">{copiedNotice}</span>}
                  <button
                    type="button"
                    onClick={() =>
                      void handleCopyMethodsText(
                        methodsTab,
                        methodsTab === "markdown"
                          ? methodsDraft.methods_markdown
                          : methodsTab === "latex"
                            ? methodsDraft.methods_latex
                            : methodsDraft.bibtex
                      )
                    }
                    className="px-2.5 py-1 rounded-lg sci-btn-secondary text-xs inline-flex items-center gap-1"
                  >
                    <Copy className="w-3 h-3" />
                    Copy
                  </button>
                </div>
              </div>
              <pre className="p-3 rounded-xl sci-code-block text-[11px] font-mono-data whitespace-pre-wrap overflow-x-auto max-h-56">
                {methodsTab === "markdown"
                  ? methodsDraft.methods_markdown
                  : methodsTab === "latex"
                    ? methodsDraft.methods_latex
                    : methodsDraft.bibtex}
              </pre>
            </div>
          )}

          {Object.keys(selectedRunDetail.metrics || {}).length > 0 && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {Object.entries(selectedRunDetail.metrics).map(([k, v]) => (
                <div key={k} className="p-3 rounded-xl sci-subtle">
                  <div className="text-[10px] uppercase tracking-wide text-[var(--ink-muted)] truncate">{k}</div>
                  <div className="text-xs font-mono-data font-semibold mt-0.5 truncate">
                    {typeof v === "object" ? JSON.stringify(v) : String(v)}
                  </div>
                </div>
              ))}
            </div>
          )}

          {artifacts && (
            <div className="space-y-4">
              {artifacts.inputs
                .filter((inp) => inp.structure_text)
                .map((inp) => (
                  <div key={inp.filename} className="space-y-1">
                    <div className="text-xs font-semibold">3D Structure Preview ({inp.filename})</div>
                    <StructureViewer
                      structureText={inp.structure_text!}
                      format={inp.format}
                      filename={inp.filename}
                      darkMode={darkMode}
                    />
                  </div>
                ))}

              {artifacts.outputs.map((out) => (
                <div key={out.dataset_version_id} className="p-4 rounded-xl sci-subtle space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="text-xs font-semibold font-mono-data">
                      {out.filename}
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        void client.downloadBlob(
                          `/api/v1/artifacts/${out.dataset_version_id}/download`,
                          out.filename
                        )
                      }
                      className="px-2.5 py-1 rounded-lg sci-btn-secondary text-xs inline-flex items-center gap-1"
                    >
                      <Download className="w-3 h-3" />
                      Download
                    </button>
                  </div>

                  {out.plotly_spec && (
                    <React.Suspense
                      fallback={<div className="text-xs text-[var(--ink-muted)]">Loading interactive chart...</div>}
                    >
                      <PlotlyChart figure={out.plotly_spec} darkMode={darkMode} />
                    </React.Suspense>
                  )}

                  {out.table_preview && (
                    <div className="overflow-x-auto max-h-64">
                      <table className="w-full text-[11px] text-left">
                        <thead className="sci-table-head">
                          <tr>
                            {out.table_preview.headers.map((h) => (
                              <th key={h} className="py-1.5 px-2">
                                {h}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody className="sci-table-body font-mono-data">
                          {out.table_preview.rows.slice(0, 12).map((row, ri) => (
                            <tr key={ri}>
                              {row.map((cell, ci) => (
                                <td key={ci} className="py-1 px-2">
                                  {cell}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          <details className="text-xs">
            <summary className="cursor-pointer font-semibold text-[var(--ink-muted)]">
              Technical Details, Step Traces & Logs
            </summary>
            <div className="mt-2 space-y-2">
              <div className="text-[11px] font-mono-data text-[var(--ink-muted)]">
                Run ID: {selectedRunDetail.id} · Container Digest: {selectedRunDetail.container_digest}
              </div>
              {selectedRunDetail.steps && selectedRunDetail.steps.length > 0 && (
                <div className="grid gap-1.5 sm:grid-cols-2">
                  {selectedRunDetail.steps.map((st) => (
                    <div key={st.id} className="p-2 rounded-xl sci-subtle flex items-center justify-between text-[11px]">
                      <span className="font-mono-data">{st.step_name}</span>
                      <span className="text-[var(--ink-muted)]">
                        {st.status} · {st.duration_ms} ms
                      </span>
                    </div>
                  ))}
                </div>
              )}
              {(selectedRunDetail.stdout || selectedRunDetail.stderr) && (
                <pre className="p-3 rounded-xl sci-code-block text-[11px] font-mono-data overflow-x-auto max-h-48">
                  {selectedRunDetail.stdout || ""}
                  {selectedRunDetail.stderr ? `\n--- STDERR ---\n${selectedRunDetail.stderr}` : ""}
                </pre>
              )}
            </div>
          </details>
        </div>
      )}
    </div>
  );
};
