import React, { useEffect, useState } from "react";
import {
  Bot,
  Cpu,
  Download,
  FileText,
  FolderKanban,
  Lock,
  MessageSquare,
  Network,
  Plus,
  ShieldCheck,
  Trash2,
  Unlock,
  Users,
} from "lucide-react";
import type {
  AiTrackId,
  ApiClient,
  AssistantAuditResponse,
  AuditLogItem,
  CommentItem,
  ComputeTargetItem,
  OrgUsageResponse,
  Project,
  ProjectGraphResponse,
  ProjectMemberItem,
  ReportItem,
  ROCrateVerifyResponse,
  SystemCapabilitiesResponse,
  SystemTelemetryResponse,
  WorkflowRunItem,
  WorkspaceItem,
} from "../../api/client";
import { ProvenanceGraphCanvas } from "./ProvenanceGraphCanvas";

interface BaseModuleProps {
  client: ApiClient;
  project: Project;
  capabilities?: SystemCapabilitiesResponse | null;
  onRefresh: () => Promise<void>;
  onNotice: (msg: string) => void;
  onError: (msg: string) => void;
}

export const WorkspaceKnowledgeModule: React.FC<BaseModuleProps & { items: WorkspaceItem[] }> = ({
  client,
  project,
  items,
  capabilities = null,
  onRefresh,
  onNotice,
  onError,
}) => {
  const rbacEnabled = capabilities?.features.rbac ?? true;
  const [itemType, setItemType] = useState("hypothesis");
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [bibtex, setBibtex] = useState("");
  const [graph, setGraph] = useState<ProjectGraphResponse | null>(null);
  const [comments, setComments] = useState<CommentItem[]>([]);
  const [commentText, setCommentText] = useState("");

  useEffect(() => {
    let cancelled = false;
    void Promise.all([
      client.getProjectGraph(project.id).catch(() => null),
      rbacEnabled ? client.listComments(project.id).catch(() => []) : Promise.resolve([]),
    ]).then(([g, cmts]) => {
      if (!cancelled) {
        setGraph(g);
        setComments(cmts);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [client, project.id, items.length, rbacEnabled]);

  const handlePostComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!commentText.trim()) return;
    try {
      const c = await client.createComment(project.id, "project", project.id, commentText.trim());
      setComments((prev) => [c, ...prev]);
      setCommentText("");
      onNotice("Posted discussion note");
    } catch (err) {
      onError((err as Error).message);
    }
  };

  const handleAddItem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    try {
      await client.createWorkspaceItem(project.id, itemType, title.trim(), body);
      setTitle("");
      setBody("");
      await onRefresh();
      onNotice("Saved to Lab Notebook");
    } catch (err) {
      onError((err as Error).message);
    }
  };

  const handleImportBibtex = async () => {
    if (!bibtex.trim()) return;
    try {
      const imported = await client.importBibtex(project.id, bibtex);
      setBibtex("");
      await onRefresh();
      onNotice(`Added ${imported.length} citation(s)`);
    } catch (err) {
      onError((err as Error).message);
    }
  };

  return (
    <div className="h-full overflow-y-auto pr-1 space-y-4">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <form onSubmit={(e) => void handleAddItem(e)} className="lg:col-span-7 p-5 rounded-2xl sci-surface space-y-3">
          <div className="flex items-center gap-2">
            <FolderKanban className="w-4 h-4 text-[var(--accent-primary)]" />
            <h2 className="font-semibold text-base">Lab Notebook & Hypotheses</h2>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <select
              value={itemType}
              onChange={(e) => setItemType(e.target.value)}
              className="px-3 py-2 rounded-xl sci-input text-xs"
            >
              <option value="hypothesis">Hypothesis</option>
              <option value="objective">Objective</option>
              <option value="task">Task</option>
              <option value="note">Observation Note</option>
              <option value="literature">Paper Reference</option>
            </select>
            <input
              type="text"
              placeholder="Title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="sm:col-span-2 px-3 py-2 rounded-xl sci-input text-xs"
            />
          </div>
          <textarea
            rows={3}
            placeholder="Write your scientific hypothesis, protocol note, or observation..."
            value={body}
            onChange={(e) => setBody(e.target.value)}
            className="w-full px-3 py-2 rounded-xl sci-input text-xs"
          />
          <button type="submit" className="px-4 py-2 rounded-xl sci-btn-primary text-xs font-semibold">
            Save Entry
          </button>
        </form>

        <div className="lg:col-span-5 p-5 rounded-2xl sci-surface space-y-3">
          <h3 className="font-semibold text-base">Import Literature Citations (BibTeX)</h3>
          <textarea
            rows={4}
            placeholder="Paste BibTeX citations here..."
            value={bibtex}
            onChange={(e) => setBibtex(e.target.value)}
            className="w-full px-3 py-2 rounded-xl sci-input text-xs font-mono-data"
          />
          <button
            type="button"
            onClick={() => void handleImportBibtex()}
            className="px-4 py-2 rounded-xl sci-btn-secondary text-xs font-medium"
          >
            Attach Citations
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {items.map((item) => (
          <div key={item.id} className="p-4 rounded-2xl sci-surface space-y-2">
            <div className="flex items-start justify-between gap-2">
              <div>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase sci-badge-accent">
                  {item.item_type}
                </span>
                <h4 className="font-semibold text-sm mt-1">{item.title}</h4>
              </div>
              <div className="flex items-center gap-1">
                <select
                  value={item.status}
                  onChange={(e) =>
                    void client
                      .updateWorkspaceItem(project.id, item.id, { status: e.target.value })
                      .then(() => onRefresh())
                      .catch((err: Error) => onError(err.message))
                  }
                  className="px-2 py-1 rounded-lg sci-input text-[11px]"
                >
                  <option value="open">Open</option>
                  <option value="in_progress">In Progress</option>
                  <option value="done">Done</option>
                  <option value="archived">Archived</option>
                </select>
                <button
                  type="button"
                  onClick={() =>
                    void client
                      .deleteWorkspaceItem(project.id, item.id)
                      .then(() => onRefresh())
                      .catch((err: Error) => onError(err.message))
                  }
                  className="p-1.5 rounded-lg sci-btn-ghost text-[var(--accent-danger)]"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
            {item.body_md && (
              <p className="text-xs text-[var(--ink-secondary)] whitespace-pre-wrap">{item.body_md}</p>
            )}
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-5 p-5 rounded-2xl sci-surface space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Network className="w-4 h-4 text-[var(--accent-primary)]" />
              <h3 className="font-semibold text-sm">Project Knowledge Graph</h3>
            </div>
            {graph && (
              <span className="text-[11px] font-mono-data text-[var(--ink-muted)]">
                {graph.nodes.length} nodes · {graph.edges.length} links
              </span>
            )}
          </div>
          <ProvenanceGraphCanvas graph={graph} />
        </div>

        <div className="lg:col-span-7 p-5 rounded-2xl sci-surface space-y-3">
          <div className="flex items-center gap-2">
            <MessageSquare className="w-4 h-4 text-[var(--accent-primary)]" />
            <h3 className="font-semibold text-sm">
              {rbacEnabled ? `Lab Discussions (${comments.length})` : "Team Discussions (Enterprise Edition)"}
            </h3>
          </div>
          {rbacEnabled ? (
            <>
              <form onSubmit={(e) => void handlePostComment(e)} className="flex gap-2">
                <input
                  type="text"
                  placeholder="Post a scientific observation or team note..."
                  value={commentText}
                  onChange={(e) => setCommentText(e.target.value)}
                  className="flex-1 px-3 py-1.5 rounded-xl sci-input text-xs"
                />
                <button type="submit" className="px-3.5 py-1.5 rounded-xl sci-btn-secondary text-xs font-medium">
                  Post Note
                </button>
              </form>
              <div className="space-y-2 max-h-48 overflow-y-auto text-xs">
                {comments.map((cm) => (
                  <div key={cm.id} className="p-2.5 rounded-xl sci-subtle space-y-0.5">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="font-semibold">{cm.author_name || cm.author_email}</span>
                      <span className="text-[var(--ink-muted)]">{cm.created_at.slice(0, 10)}</span>
                    </div>
                    <p className="text-[var(--ink-secondary)]">{cm.body_md}</p>
                  </div>
                ))}
                {comments.length === 0 && (
                  <div className="text-[var(--ink-muted)]">No team notes posted yet.</div>
                )}
              </div>
            </>
          ) : (
            <div className="p-3.5 rounded-xl sci-subtle text-xs text-[var(--ink-secondary)] space-y-1">
              <div className="font-semibold text-[var(--ink-primary)]">Solo Open-Source Workspace Active</div>
              <p>
                Your Hypotheses, Objectives, Literature BibTeX entries, and Project Knowledge Graph run locally
                with zero login required. Multi-user Lab Discussions &amp; RBAC are included in SciForge Enterprise.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export const ComputeInfraModule: React.FC<BaseModuleProps & { targets: ComputeTargetItem[] }> = ({
  client,
  project,
  targets,
  capabilities = null,
  onRefresh,
  onNotice,
  onError,
}) => {
  const slurmEnabled = capabilities?.features.slurm ?? true;
  const [name, setName] = useState("Lab Workstation");
  const [targetType, setTargetType] = useState("local_docker");
  const [maxCpus, setMaxCpus] = useState(8);
  const [maxMemGb, setMaxMemGb] = useState(14);
  const [slurmHost, setSlurmHost] = useState("hpc.iiserpune.ac.in");
  const [slurmPartition, setSlurmPartition] = useState("compute");
  const [slurmAccount, setSlurmAccount] = useState("");
  const [containerRuntime, setContainerRuntime] = useState("apptainer");

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const config =
        targetType === "slurm_ssh"
          ? {
              host: slurmHost.trim(),
              partition: slurmPartition.trim() || "compute",
              account: slurmAccount.trim(),
              container_runtime: containerRuntime,
            }
          : {};
      await client.createComputeTarget(project.id, name, targetType, config, maxCpus, maxMemGb);
      await onRefresh();
      onNotice(`Connected "${name}"`);
    } catch (err) {
      onError((err as Error).message);
    }
  };

  return (
    <div className="h-full overflow-y-auto pr-1 space-y-4">
      <form onSubmit={(e) => void handleAdd(e)} className="p-5 rounded-2xl sci-surface space-y-3">
        <div className="flex items-center gap-2">
          <Cpu className="w-4 h-4 text-[var(--accent-primary)]" />
          <h2 className="font-semibold text-base">Connect Compute Machines</h2>
        </div>
        <p className="text-xs text-[var(--ink-secondary)]">
          Run analyses locally on your machine or connect lab servers and university clusters.
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="sm:col-span-2 px-3 py-2 rounded-xl sci-input text-xs"
            placeholder="Machine or Cluster Name"
          />
          <select
            value={targetType}
            onChange={(e) => setTargetType(e.target.value)}
            className="px-3 py-2 rounded-xl sci-input text-xs"
          >
            <option value="local_subprocess">This Computer</option>
            <option value="local_docker">Container Sandbox</option>
            <option value="nextflow_local">Nextflow Runner</option>
            {slurmEnabled && <option value="slurm_ssh">University SLURM Cluster</option>}
          </select>
          <div className="flex items-center gap-2">
            <input
              type="number"
              min={1}
              value={maxCpus}
              onChange={(e) => setMaxCpus(Number(e.target.value))}
              className="w-20 px-2 py-2 rounded-xl sci-input text-xs font-mono-data"
              title="CPUs"
            />
            <input
              type="number"
              min={1}
              value={maxMemGb}
              onChange={(e) => setMaxMemGb(Number(e.target.value))}
              className="w-20 px-2 py-2 rounded-xl sci-input text-xs font-mono-data"
              title="Memory GB"
            />
          </div>
        </div>
        {targetType === "slurm_ssh" && (
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-2 pt-1">
            <input
              value={slurmHost}
              onChange={(e) => setSlurmHost(e.target.value)}
              placeholder="Login Host (e.g., hpc.inst.edu)"
              className="px-3 py-1.5 rounded-xl sci-input text-xs"
            />
            <input
              value={slurmPartition}
              onChange={(e) => setSlurmPartition(e.target.value)}
              placeholder="SLURM Partition (e.g., gpu)"
              className="px-3 py-1.5 rounded-xl sci-input text-xs"
            />
            <input
              value={slurmAccount}
              onChange={(e) => setSlurmAccount(e.target.value)}
              placeholder="Allocation Account (optional)"
              className="px-3 py-1.5 rounded-xl sci-input text-xs"
            />
            <select
              value={containerRuntime}
              onChange={(e) => setContainerRuntime(e.target.value)}
              className="px-3 py-1.5 rounded-xl sci-input text-xs"
            >
              <option value="apptainer">Apptainer / Singularity</option>
              <option value="docker">Docker</option>
              <option value="conda">Conda / Mamba</option>
            </select>
          </div>
        )}
        {!slurmEnabled && (
          <div className="p-3 rounded-xl sci-subtle text-[11px] text-[var(--ink-secondary)]">
            <span className="font-semibold text-[var(--ink-primary)]">Enterprise HPC &amp; S3 Note:</span> Multi-node
            SLURM SSH arrays, S3/SeaweedFS object storage, and parallel worker fleets are available in SciForge Enterprise.
          </div>
        )}
        <button
          type="submit"
          className="px-4 py-2 rounded-xl sci-btn-primary text-xs font-semibold inline-flex items-center gap-1.5"
        >
          <Plus className="w-3.5 h-3.5" />
          Add Compute Target
        </button>
      </form>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {targets.map((ct) => (
          <div key={ct.id} className="p-4 rounded-2xl sci-surface flex items-center justify-between gap-2">
            <div>
              <div className="font-semibold text-sm">{ct.name}</div>
              <div className="text-xs text-[var(--ink-muted)]">
                {ct.target_type} · {ct.max_cpus} CPUs · {ct.max_mem_gb} GB RAM
              </div>
            </div>
            <button
              type="button"
              onClick={() =>
                void client
                  .deleteComputeTarget(project.id, ct.id)
                  .then(() => onRefresh())
                  .catch((err: Error) => onError(err.message))
              }
              className="p-2 rounded-lg sci-btn-ghost text-[var(--accent-danger)]"
            >
              <Trash2 className="w-4 h-4" />
            </button>
          </div>
        ))}
      </div>
    </div>
  );
};

export const ReportsAuditModule: React.FC<
  BaseModuleProps & { runs: WorkflowRunItem[]; reports: ReportItem[] }
> = ({ client, project, runs, reports, capabilities = null, onRefresh, onNotice, onError }) => {
  const collabEnabled = capabilities?.features.platform_collab_api ?? true;
  const [reportTitle, setReportTitle] = useState("Research Findings Report");
  const [selectedRunIds, setSelectedRunIds] = useState<string[]>([]);
  const [expandedReportId, setExpandedReportId] = useState<string | null>(null);
  const [auditQuestion, setAuditQuestion] = useState("Check my results for completeness and reproducibility.");
  const [auditTrack, setAuditTrack] = useState<AiTrackId>("local_deterministic");
  const [auditConfirmEgress, setAuditConfirmEgress] = useState(false);
  const [auditModelName, setAuditModelName] = useState("");
  const [auditEndpoint, setAuditEndpoint] = useState("https://api.openai.com/v1/chat/completions");
  const [auditApiKey, setAuditApiKey] = useState("");
  const [auditResult, setAuditResult] = useState<AssistantAuditResponse | null>(null);
  const [verifyFile, setVerifyFile] = useState<File | null>(null);
  const [verifyingCrate, setVerifyingCrate] = useState(false);
  const [verifyResult, setVerifyResult] = useState<ROCrateVerifyResponse | null>(null);

  const handleVerifyCrate = async (fileToCheck: File) => {
    setVerifyFile(fileToCheck);
    setVerifyingCrate(true);
    try {
      setVerifyResult(await client.verifyROCrateZip(fileToCheck));
    } catch (err) {
      onError((err as Error).message);
    } finally {
      setVerifyingCrate(false);
    }
  };

  const handleCompile = async () => {
    try {
      const effectiveIds =
        selectedRunIds.length > 0 ? selectedRunIds : runs.filter((r) => r.status === "succeeded").map((r) => r.id);
      const rp = await client.createReport(project.id, reportTitle, effectiveIds, []);
      await onRefresh();
      onNotice(`Generated report "${rp.title}" (${effectiveIds.length} run${effectiveIds.length === 1 ? "" : "s"})`);
    } catch (err) {
      onError((err as Error).message);
    }
  };

  const handleAudit = async () => {
    try {
      const res = await client.runAssistantAudit(project.id, {
        mode: "reproducibility_audit",
        provider: auditTrack,
        run_ids: selectedRunIds.length > 0 ? selectedRunIds : runs.slice(0, 5).map((r) => r.id),
        question: auditQuestion,
        confirm_external_egress: auditConfirmEgress,
        model_name: auditModelName.trim() || undefined,
        external_endpoint: auditTrack === "byok_external" ? auditEndpoint.trim() : undefined,
        external_api_key: auditTrack === "byok_external" ? auditApiKey.trim() : undefined,
      });
      setAuditResult(res);
    } catch (err) {
      onError((err as Error).message);
    }
  };

  return (
    <div className="h-full overflow-y-auto pr-1 space-y-4">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-6 p-5 rounded-2xl sci-surface space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <FileText className="w-4 h-4 text-[var(--accent-primary)]" />
              <h2 className="font-semibold text-base">Generate Scientific Report</h2>
            </div>
            <button
              type="button"
              onClick={() => setSelectedRunIds(runs.filter((r) => r.status === "succeeded").map((r) => r.id))}
              className="text-[11px] text-[var(--accent-primary)] hover:underline"
            >
              Select All Succeeded
            </button>
          </div>
          <input
            value={reportTitle}
            onChange={(e) => setReportTitle(e.target.value)}
            className="w-full px-3 py-2 rounded-xl sci-input text-xs"
          />
          <div className="space-y-1 max-h-36 overflow-y-auto">
            {runs
              .filter((r) => r.status === "succeeded")
              .map((r) => (
                <label key={r.id} className="flex items-center gap-2 text-xs">
                  <input
                    type="checkbox"
                    checked={selectedRunIds.includes(r.id)}
                    onChange={(e) =>
                      setSelectedRunIds(
                        e.target.checked ? [...selectedRunIds, r.id] : selectedRunIds.filter((x) => x !== r.id)
                      )
                    }
                  />
                  <span>
                    {r.plugin_key} ({r.id.slice(0, 6)})
                  </span>
                </label>
              ))}
          </div>
          <button
            type="button"
            onClick={() => void handleCompile()}
            className="px-4 py-2 rounded-xl sci-btn-primary text-xs font-semibold"
          >
            Generate Report
          </button>
        </div>

        <div className="lg:col-span-6 p-5 rounded-2xl sci-surface space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Bot className="w-4 h-4 text-[var(--accent-primary)]" />
              <h2 className="font-semibold text-base">Quality & Reproducibility Check</h2>
            </div>
            <select
              value={auditTrack}
              onChange={(e) => setAuditTrack(e.target.value as AiTrackId)}
              aria-label="Audit AI Track"
              className="px-2.5 py-1 rounded-lg sci-input text-[11px]"
            >
              <option value="local_deterministic">Zero-Token Local ($0)</option>
              <option value="local_ollama">Local Ollama</option>
              <option value="byok_external">BYOK Key</option>
              {collabEnabled && <option value="platform_collab_api">Platform Collab API</option>}
            </select>
          </div>
          <input
            value={auditQuestion}
            onChange={(e) => setAuditQuestion(e.target.value)}
            className="w-full px-3 py-2 rounded-xl sci-input text-xs"
          />
          {auditTrack === "byok_external" && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <input
                value={auditEndpoint}
                onChange={(e) => setAuditEndpoint(e.target.value)}
                placeholder="OpenAI-compat URL"
                className="px-2.5 py-1.5 rounded-lg sci-input text-[11px] font-mono-data"
              />
              <input
                value={auditModelName}
                onChange={(e) => setAuditModelName(e.target.value)}
                placeholder="Model (e.g. gpt-4o-mini)"
                className="px-2.5 py-1.5 rounded-lg sci-input text-[11px] font-mono-data"
              />
              <input
                type="password"
                autoComplete="off"
                value={auditApiKey}
                onChange={(e) => setAuditApiKey(e.target.value)}
                placeholder="BYOK API key (memory)"
                className="px-2.5 py-1.5 rounded-lg sci-input text-[11px] font-mono-data"
              />
            </div>
          )}
          {(auditTrack === "byok_external" || auditTrack === "platform_collab_api") && (
            <label className="flex items-center gap-2 text-[11px] text-[var(--ink-secondary)]">
              <input
                type="checkbox"
                checked={auditConfirmEgress}
                onChange={(e) => setAuditConfirmEgress(e.target.checked)}
              />
              <span>Confirm compact egress (&lt;=550 tokens; requires project AI egress unlocked).</span>
            </label>
          )}
          <button
            type="button"
            onClick={() => void handleAudit()}
            className="px-4 py-2 rounded-xl sci-btn-secondary text-xs font-semibold"
          >
            Run Verification Check
          </button>
          {auditResult && (
            <div className="p-3 rounded-xl sci-subtle space-y-2 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-[var(--accent-verified)]">
                  Verified Facts: {auditResult.computed_facts.length}
                </span>
                {auditResult.token_telemetry && (
                  <span className="text-[11px] px-2 py-0.5 rounded-full sci-badge-neutral font-mono-data">
                    {auditResult.token_telemetry.total_tokens_est} tok ·{" "}
                    {auditResult.token_telemetry.savings_pct}% saved
                    {auditResult.token_telemetry.cache_hit ? " · Cache Hit" : ""}
                  </span>
                )}
              </div>
              <p className="text-[var(--ink-secondary)] whitespace-pre-wrap">{auditResult.interpretation_md}</p>
            </div>
          )}
        </div>
      </div>

      <div className="p-5 rounded-2xl sci-surface space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-[var(--accent-verified)]" />
            <h3 className="font-semibold text-sm">Cryptographic RO-Crate Integrity Verifier</h3>
          </div>
          <span className="text-[11px] text-[var(--ink-muted)]">
            Independently verify any `.zip` Reproducibility Package against SHA256SUMS
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <label className="px-3.5 py-2 rounded-xl sci-btn-secondary text-xs font-medium cursor-pointer inline-flex items-center gap-2">
            <ShieldCheck className="w-3.5 h-3.5 text-[var(--accent-primary)]" />
            {verifyingCrate ? "Verifying Checksums..." : verifyFile ? `Checked: ${verifyFile.name}` : "Verify RO-Crate (.zip)"}
            <input
              type="file"
              accept=".zip"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) void handleVerifyCrate(f);
                e.target.value = "";
              }}
            />
          </label>
          {verifyResult && (
            <div
              className={`flex-1 min-w-[260px] p-3 rounded-xl text-xs ${
                verifyResult.is_valid ? "sci-alert-success" : "sci-alert-error"
              }`}
            >
              <div className="font-semibold">{verifyResult.certificate_summary}</div>
              {verifyResult.errors.length > 0 && (
                <div className="mt-1 font-mono-data text-[11px]">{verifyResult.errors.join("; ")}</div>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="space-y-3">
        {reports.map((rp) => (
          <div key={rp.id} className="p-5 rounded-2xl sci-surface space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-semibold text-sm">{rp.title}</div>
              <div className="flex flex-wrap gap-1.5">
                {rp.blocks && rp.blocks.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setExpandedReportId(expandedReportId === rp.id ? null : rp.id)}
                    className="text-xs px-2.5 py-1 rounded-lg sci-btn-secondary font-medium"
                  >
                    {expandedReportId === rp.id ? "Hide Details" : "Preview Report"}
                  </button>
                )}
                {(["pdf", "docx", "html", "xlsx", "latex", "csv", "json"] as const).map((fmt) => (
                  <button
                    key={fmt}
                    type="button"
                    onClick={() =>
                      void client.downloadBlob(
                        `/api/v1/reports/${rp.id}/export?format=${fmt}`,
                        `report-${rp.id.slice(0, 8)}.${fmt === "latex" ? "tex" : fmt}`
                      )
                    }
                    className="text-xs px-2.5 py-1 rounded-lg sci-btn-secondary uppercase font-medium"
                  >
                    {fmt}
                  </button>
                ))}
              </div>
            </div>
            {expandedReportId === rp.id && rp.blocks && (
              <div className="space-y-2 pt-3 border-t border-[var(--border-subtle)] text-xs">
                {rp.blocks.map((blk, bi) => (
                  <div key={bi} className="p-3 rounded-xl sci-subtle space-y-1">
                    <div className="font-semibold">{blk.title}</div>
                    <p className="text-[var(--ink-secondary)] whitespace-pre-wrap">{blk.body}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
};

export const OrgAdminModule: React.FC<{
  client: ApiClient;
  project: Project;
  orgUsage: OrgUsageResponse | null;
  auditLogs: AuditLogItem[];
  telemetry: SystemTelemetryResponse | null;
  capabilities?: SystemCapabilitiesResponse | null;
  onRefresh: () => Promise<void>;
  onNotice: (msg: string) => void;
  onError: (msg: string) => void;
}> = ({ client, project, orgUsage, auditLogs, telemetry, capabilities = null, onRefresh, onNotice, onError }) => {
  const rbacEnabled = capabilities?.features.rbac ?? true;
  const [members, setMembers] = useState<ProjectMemberItem[]>([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("researcher");

  const reloadMembers = async () => {
    if (!rbacEnabled) return;
    try {
      setMembers(await client.listProjectMembers(project.id));
    } catch {
      /* ignore */
    }
  };

  useEffect(() => {
    if (rbacEnabled) {
      void reloadMembers();
    }
  }, [client, project.id, rbacEnabled]);

  const handleAddMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inviteEmail.trim()) return;
    try {
      await client.addProjectMember(project.id, inviteEmail.trim(), inviteRole);
      setInviteEmail("");
      await reloadMembers();
      onNotice(`Added collaborator as ${inviteRole}`);
    } catch (err) {
      onError((err as Error).message);
    }
  };

  const handleToggleEgress = async () => {
    try {
      await client.updateProjectSettings(project.id, !project.allow_external_ai_egress);
      await onRefresh();
      onNotice(
        `External AI sharing ${!project.allow_external_ai_egress ? "enabled" : "kept private (local only)"}`
      );
    } catch (err) {
      onError((err as Error).message);
    }
  };

  return (
    <div className="h-full overflow-y-auto pr-1 space-y-4">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="p-4 rounded-2xl sci-surface space-y-1">
          <div className="text-xs text-[var(--ink-muted)] flex items-center gap-1.5">
            <ShieldCheck className="w-4 h-4 text-[var(--accent-primary)]" />
            {rbacEnabled ? "Workspace Plan & Usage" : "Local Open-Source Edition"}
          </div>
          <div className="font-semibold text-base">
            {rbacEnabled ? (orgUsage?.org_name ?? "Workspace") : "Local Researcher Workspace"}
          </div>
          <div className="text-xs text-[var(--ink-secondary)]">
            {rbacEnabled
              ? `${orgUsage?.monthly_runs_used ?? 0} of ${orgUsage?.monthly_run_quota ?? 100} monthly runs used`
              : "Unlimited local runs & CAS objects · Apache-2.0 Core"}
          </div>
        </div>

        <div className="p-4 rounded-2xl sci-surface space-y-2">
          <div className="text-xs text-[var(--ink-muted)] flex items-center gap-1.5">
            {project.allow_external_ai_egress ? <Unlock className="w-4 h-4" /> : <Lock className="w-4 h-4" />}
            Data Privacy Lock
          </div>
          <button
            type="button"
            onClick={() => void handleToggleEgress()}
            className="px-3 py-1.5 rounded-xl sci-btn-secondary text-xs font-medium"
          >
            {project.allow_external_ai_egress ? "External AI Allowed (Click to Lock)" : "Local Privacy Enforced"}
          </button>
        </div>

        <div className="p-4 rounded-2xl sci-surface space-y-2">
          <div className="text-xs text-[var(--ink-muted)]">Workspace Export</div>
          <button
            type="button"
            onClick={() =>
              void (rbacEnabled ? client.exportMyAccountData() : client.exportLocalWorkspaceData())
            }
            className="px-3 py-1.5 rounded-xl sci-btn-secondary text-xs font-medium inline-flex items-center gap-1.5"
          >
            <Download className="w-3.5 h-3.5" />
            Download My Data
          </button>
          <details className="text-[11px] text-[var(--ink-muted)]">
            <summary className="cursor-pointer">Technical Details</summary>
            <div className="mt-1 font-mono-data">
              Platform v{telemetry?.version ?? "5.2.0"} · Stored Objects: {telemetry?.cas_objects_total ?? 0}
            </div>
          </details>
        </div>
      </div>

      {!rbacEnabled && (
        <div className="p-5 rounded-2xl sci-surface space-y-2">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-[var(--accent-verified)]" />
            <h3 className="font-semibold text-sm">Team, Cluster &amp; Compliance Edition</h3>
          </div>
          <p className="text-xs text-[var(--ink-secondary)] leading-relaxed">
            Running single-user Open-Source mode (no login, SQLite WAL, LocalCAS, BYOK/Ollama AI). When your lab
            needs multi-user RBAC &amp; SSO, distributed SLURM/AWS sweep fan-out, S3/SeaweedFS storage, 21 CFR Part 11
            run approvals, or metered team AI, migrate losslessly into SciForge Enterprise with 1 command preserving
            100% of SHA-256 provenance checksums.
          </p>
        </div>
      )}

      {rbacEnabled && (
        <>
          <div className="p-5 rounded-2xl sci-surface space-y-3">
        <div className="flex items-center gap-2">
          <Users className="w-4 h-4 text-[var(--accent-primary)]" />
          <h3 className="font-semibold text-sm">Project Collaborators & RBAC ({members.length})</h3>
        </div>
        <form onSubmit={(e) => void handleAddMember(e)} className="flex flex-wrap gap-2">
          <input
            type="email"
            placeholder="colleague@lab.org (registered user email)"
            value={inviteEmail}
            onChange={(e) => setInviteEmail(e.target.value)}
            className="flex-1 min-w-[220px] px-3 py-1.5 rounded-xl sci-input text-xs"
          />
          <select
            value={inviteRole}
            onChange={(e) => setInviteRole(e.target.value)}
            className="px-3 py-1.5 rounded-xl sci-input text-xs"
          >
            <option value="viewer">Viewer</option>
            <option value="researcher">Researcher</option>
            <option value="maintainer">Maintainer</option>
            <option value="owner">Owner</option>
          </select>
          <button type="submit" className="px-3.5 py-1.5 rounded-xl sci-btn-secondary text-xs font-medium">
            Add Collaborator
          </button>
        </form>
        <div className="divide-y divide-[var(--border-subtle)] text-xs">
          {members.map((m) => (
            <div key={m.id} className="py-2 flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="font-semibold">{m.full_name || m.email}</span>
                <span className="text-[var(--ink-muted)] ml-2">{m.email}</span>
              </div>
              <div className="flex items-center gap-1.5">
                <select
                  value={m.role}
                  onChange={(e) =>
                    void client
                      .updateProjectMemberRole(project.id, m.id, e.target.value)
                      .then(() => reloadMembers())
                      .then(() => onNotice("Updated collaborator role"))
                      .catch((err: Error) => onError(err.message))
                  }
                  className="px-2 py-1 rounded-lg sci-input text-[11px]"
                >
                  <option value="viewer">Viewer</option>
                  <option value="researcher">Researcher</option>
                  <option value="maintainer">Maintainer</option>
                  <option value="owner">Owner</option>
                </select>
                <button
                  type="button"
                  onClick={() =>
                    void client
                      .removeProjectMember(project.id, m.id)
                      .then(() => reloadMembers())
                      .then(() => onNotice("Removed collaborator"))
                      .catch((err: Error) => onError(err.message))
                  }
                  className="p-1 rounded sci-btn-ghost text-[var(--accent-danger)]"
                  title="Remove member"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="p-5 rounded-2xl sci-surface space-y-3">
        <h3 className="font-semibold text-sm">Activity Log ({auditLogs.length})</h3>
        <div className="overflow-x-auto max-h-72">
          <table className="w-full text-xs text-left">
            <thead className="sci-table-head">
              <tr>
                <th className="py-2 px-3">Event</th>
                <th className="py-2 px-3">Item</th>
                <th className="py-2 px-3">Time</th>
              </tr>
            </thead>
            <tbody className="sci-table-body font-mono-data">
              {auditLogs.map((log) => (
                <tr key={log.id}>
                  <td className="py-2 px-3">{log.action}</td>
                  <td className="py-2 px-3 text-[var(--ink-muted)]">
                    {log.resource_type}:{log.resource_id.slice(0, 8)}
                  </td>
                  <td className="py-2 px-3 text-[var(--ink-muted)]">{log.created_at}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
        </>
      )}
    </div>
  );
};
