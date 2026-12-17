import React, { useMemo, useState } from "react";
import { Database, Download, Eye, FlaskConical, History, Search, Sparkles, Upload } from "lucide-react";
import type {
  ApiClient,
  DatasetItem,
  DatasetPreviewResponse,
  DatasetVersionItem,
} from "../../api/client";

interface DatasetsModuleProps {
  client: ApiClient;
  projectId: string;
  datasets: DatasetItem[];
  onRefresh: () => Promise<void>;
  onNotice: (msg: string) => void;
  onError: (msg: string) => void;
  onAnalyzeDatasetInWorkflows?: (dataset: DatasetItem) => void;
  onAnalyzeDatasetInCoScientist?: (dataset: DatasetItem) => void;
}

const SAMPLE_OPTIONS = [
  { key: "pdb", label: "Protein 3D Structure" },
  { key: "fasta", label: "DNA / RNA Sequences" },
  { key: "msa_fasta", label: "Homolog Sequence Panel" },
  { key: "vcf", label: "Genomic Variants (VCF)" },
  { key: "ora_csv", label: "Pathway Enrichment Table" },
  { key: "bio_csv", label: "Expression Matrix" },
  { key: "smiles", label: "Drug Compounds (SMILES)" },
  { key: "ode_json", label: "Kinetics Simulation Config" },
  { key: "signal_csv", label: "Time-Series Waveform" },
  { key: "ising_json", label: "Ising Lattice Config" },
  { key: "cif", label: "NaCl Crystal Cell" },
  { key: "eos_csv", label: "Crystal Energy-Volume" },
  { key: "ml_csv", label: "Regression Benchmark" },
  { key: "pca_csv", label: "Multivariate Clustering" },
];

export const DatasetsModule: React.FC<DatasetsModuleProps> = ({
  client,
  projectId,
  datasets,
  onRefresh,
  onNotice,
  onError,
  onAnalyzeDatasetInWorkflows,
  onAnalyzeDatasetInCoScientist,
}) => {
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadDesc, setUploadDesc] = useState("");
  const [uploading, setUploading] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [seedingKey, setSeedingKey] = useState<string | null>(null);
  const [cleaningId, setCleaningId] = useState<string | null>(null);
  const [inspected, setInspected] = useState<{
    dataset: DatasetItem;
    preview: DatasetPreviewResponse;
    versions: DatasetVersionItem[];
  } | null>(null);

  const filteredDatasets = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return datasets;
    return datasets.filter(
      (d) =>
        d.name.toLowerCase().includes(q) ||
        d.scientific_format.toLowerCase().includes(q) ||
        (d.description || "").toLowerCase().includes(q)
    );
  }, [datasets, searchQuery]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!uploadFile) return;
    setUploading(true);
    try {
      const res = await client.uploadDataset(projectId, uploadFile, uploadDesc);
      setUploadFile(null);
      setUploadDesc("");
      await onRefresh();
      onNotice(`Added "${res.name}" (${res.scientific_format.toUpperCase()})`);
    } catch (err) {
      onError((err as Error).message);
    } finally {
      setUploading(false);
    }
  };

  const handleSeed = async (sampleKey: string) => {
    setSeedingKey(sampleKey);
    try {
      const seeded = await client.seedSampleDataset(projectId, sampleKey);
      await onRefresh();
      onNotice(`Loaded sample "${seeded.name}"`);
    } catch (err) {
      onError((err as Error).message);
    } finally {
      setSeedingKey(null);
    }
  };

  const handleInspect = async (ds: DatasetItem) => {
    try {
      const [preview, versions] = await Promise.all([
        client.previewDataset(ds.id),
        client.listDatasetVersions(ds.id),
      ]);
      setInspected({ dataset: ds, preview, versions });
    } catch (err) {
      onError((err as Error).message);
    }
  };

  const handleClean = async (ds: DatasetItem) => {
    setCleaningId(ds.id);
    try {
      const cleaned = await client.cleanDataset(ds.id, {
        trim_strings: true,
        drop_duplicate_rows: true,
        fill_numeric_median: true,
      });
      await onRefresh();
      onNotice(`Cleaned "${cleaned.name}" -> v${cleaned.version_num} (${cleaned.rows_before} -> ${cleaned.rows_after} rows)`);
      if (inspected?.dataset.id === ds.id) await handleInspect(ds);
    } catch (err) {
      onError((err as Error).message);
    } finally {
      setCleaningId(null);
    }
  };

  return (
    <div className="h-full overflow-y-auto pr-1 space-y-4">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <form onSubmit={(e) => void handleUpload(e)} className="lg:col-span-5 p-5 rounded-2xl sci-surface space-y-3">
          <div className="flex items-center gap-2">
            <Upload className="w-4 h-4 text-[var(--accent-primary)]" />
            <h2 className="font-semibold text-base">Upload Your Data File</h2>
          </div>
          <p className="text-xs text-[var(--ink-secondary)]">
            Automatically detects format, checks file integrity, and saves immutable versions.
          </p>
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              const dropped = e.dataTransfer.files?.[0];
              if (dropped) setUploadFile(dropped);
            }}
            className={`p-3 rounded-xl border border-dashed transition-colors ${
              dragActive ? "border-[var(--accent-primary)] sci-elevated" : "border-[var(--border-subtle)] sci-subtle"
            }`}
          >
            <input
              type="file"
              onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
              className="w-full text-xs text-[var(--ink-secondary)]"
            />
            <div className="text-[11px] text-[var(--ink-muted)] mt-1">
              {uploadFile ? `Selected: ${uploadFile.name}` : "Drop any scientific file here (PDB, CIF, VCF, FASTA, SMILES, CSV, JSON)"}
            </div>
          </div>
          <input
            type="text"
            placeholder="Optional description or experiment note"
            value={uploadDesc}
            onChange={(e) => setUploadDesc(e.target.value)}
            className="w-full px-3 py-2 rounded-xl sci-input text-xs"
          />
          <button
            type="submit"
            disabled={!uploadFile || uploading}
            className="px-4 py-2 rounded-xl sci-btn-primary text-xs font-semibold disabled:opacity-50"
          >
            {uploading ? "Checking & Saving..." : "Save Data File"}
          </button>
        </form>

        <div className="lg:col-span-7 p-5 rounded-2xl sci-surface space-y-3">
          <div className="flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-[var(--accent-primary)]" />
            <h2 className="font-semibold text-base">Try Ready-Made Demo Datasets</h2>
          </div>
          <p className="text-xs text-[var(--ink-secondary)]">
            Load clean-room reference datasets across any scientific discipline in one click.
          </p>
          <div className="flex flex-wrap gap-1.5">
            {SAMPLE_OPTIONS.map((opt) => (
              <button
                key={opt.key}
                type="button"
                disabled={seedingKey !== null}
                onClick={() => void handleSeed(opt.key)}
                className="px-2.5 py-1.5 rounded-xl sci-btn-secondary text-xs font-medium"
              >
                {seedingKey === opt.key ? "Loading..." : opt.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="p-5 rounded-2xl sci-surface space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Database className="w-4 h-4 text-[var(--accent-primary)]" />
            <h3 className="font-semibold text-base">
              Project Data Files ({filteredDatasets.length}
              {filteredDatasets.length !== datasets.length ? ` of ${datasets.length}` : ""})
            </h3>
          </div>
          <div className="relative w-full sm:w-64">
            <Search className="w-3.5 h-3.5 absolute left-3 top-2.5 text-[var(--ink-muted)]" />
            <input
              type="text"
              placeholder="Filter files by name or format..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-8 pr-3 py-1.5 rounded-xl sci-input text-xs"
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="sci-table-head">
              <tr>
                <th className="py-2 px-3">File Name</th>
                <th className="py-2 px-3">Type</th>
                <th className="py-2 px-3">Version</th>
                <th className="py-2 px-3">Integrity</th>
                <th className="py-2 px-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="sci-table-body">
              {filteredDatasets.map((ds) => (
                <tr key={ds.id}>
                  <td className="py-2.5 px-3">
                    <div className="font-semibold text-[var(--ink-primary)]">{ds.name}</div>
                    {ds.description && <div className="text-[11px] text-[var(--ink-muted)]">{ds.description}</div>}
                  </td>
                  <td className="py-2.5 px-3">
                    <span className="px-2 py-0.5 rounded-full sci-badge-accent font-mono-data uppercase text-[10px]">
                      {ds.scientific_format}
                    </span>
                  </td>
                  <td className="py-2.5 px-3 font-mono-data">v{ds.latest_version_num}</td>
                  <td className="py-2.5 px-3 text-[11px] text-[var(--accent-verified)]">
                    {ds.sha256 ? "Verified" : "Pending"}
                  </td>
                  <td className="py-2.5 px-3 text-right">
                    <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                      {onAnalyzeDatasetInCoScientist && (
                        <button
                          type="button"
                          onClick={() => onAnalyzeDatasetInCoScientist(ds)}
                          className="px-2.5 py-1 rounded-lg sci-btn-secondary inline-flex items-center gap-1"
                        >
                          <Sparkles className="w-3 h-3 text-[var(--accent-primary)]" />
                          Ask Co-Scientist
                        </button>
                      )}
                      {onAnalyzeDatasetInWorkflows && (
                        <button
                          type="button"
                          onClick={() => onAnalyzeDatasetInWorkflows(ds)}
                          className="px-2.5 py-1 rounded-lg sci-btn-secondary inline-flex items-center gap-1"
                        >
                          <FlaskConical className="w-3 h-3" />
                          Run Workflow
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => void handleInspect(ds)}
                        className="px-2.5 py-1 rounded-lg sci-btn-secondary inline-flex items-center gap-1"
                      >
                        <Eye className="w-3 h-3" />
                        Preview
                      </button>
                      {(ds.scientific_format === "csv" || ds.scientific_format === "tsv") && (
                        <button
                          type="button"
                          disabled={cleaningId === ds.id}
                          onClick={() => void handleClean(ds)}
                          className="px-2.5 py-1 rounded-lg sci-btn-secondary"
                        >
                          {cleaningId === ds.id ? "Cleaning..." : "Auto-Clean Table"}
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => void client.downloadDataset(ds.id, ds.name)}
                        className="p-1.5 rounded-lg sci-btn-ghost"
                        title="Download File"
                      >
                        <Download className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
              {filteredDatasets.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-[var(--ink-muted)]">
                    {datasets.length === 0
                      ? "No files uploaded yet. Upload your file or load a demo dataset above."
                      : "No project files match that filter."}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {inspected && (
        <div className="p-5 rounded-2xl sci-elevated space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h4 className="font-semibold text-sm flex items-center gap-2">
              <History className="w-4 h-4 text-[var(--accent-primary)]" />
              {inspected.dataset.name} · Version {inspected.preview.version_num}
            </h4>
            <button
              type="button"
              onClick={() => setInspected(null)}
              className="px-2.5 py-1 rounded-lg sci-btn-ghost text-xs"
            >
              Close
            </button>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            {Object.entries(inspected.preview.summary_stats || {}).map(([k, v]) => (
              <div key={k} className="p-2.5 rounded-xl sci-subtle">
                <div className="text-[10px] uppercase tracking-wide text-[var(--ink-muted)]">{k}</div>
                <div className="text-xs font-mono-data font-semibold mt-0.5 truncate">{String(v)}</div>
              </div>
            ))}
          </div>

          <pre className="p-3 rounded-xl sci-code-block text-[11px] font-mono-data overflow-x-auto max-h-60">
            {inspected.preview.preview}
          </pre>

          <details className="text-xs">
            <summary className="cursor-pointer font-semibold text-[var(--ink-muted)]">
              Technical Details & Version Fingerprints ({inspected.versions.length})
            </summary>
            <div className="mt-2 space-y-2">
              <div className="text-[11px] font-mono-data text-[var(--ink-muted)]">
                Verified Fingerprint (SHA-256): {inspected.preview.sha256}
              </div>
              <div className="flex flex-wrap gap-2">
                {inspected.versions.map((ver) => (
                  <button
                    key={ver.id}
                    type="button"
                    onClick={() => void client.downloadDataset(inspected.dataset.id, ver.original_filename, ver.version_num)}
                    className="px-2.5 py-1 rounded-lg sci-btn-secondary text-[11px] font-mono-data"
                  >
                    v{ver.version_num} · {ver.sha256.slice(0, 8)}
                  </button>
                ))}
              </div>
            </div>
          </details>
        </div>
      )}
    </div>
  );
};
