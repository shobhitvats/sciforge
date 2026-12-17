export interface AuthTokenResponse {
  access_token: string;
  user_id: string;
  email: string;
  full_name: string;
}

export interface Project {
  id: string;
  org_id: string;
  slug: string;
  title: string;
  description: string;
  allow_external_ai_egress: boolean;
  created_at: string;
}

export interface WorkspaceItem {
  id: string;
  item_type: string;
  title: string;
  body_md: string;
  status: string;
  version: number;
  updated_at: string;
}

export interface DatasetItem {
  id: string;
  name: string;
  scientific_format: string;
  description: string;
  latest_version_num: number;
  latest_version_id: string | null;
  sha256: string | null;
  summary_stats: Record<string, unknown>;
  created_at: string;
}

export interface PluginInputSpec {
  name: string;
  label: string;
  formats: string[];
  required: boolean;
}

export interface PluginParameterProp {
  type: string;
  title?: string;
  description?: string;
  default?: unknown;
  minimum?: number;
  maximum?: number;
  enum?: string[];
}

export interface PluginItem {
  key: string;
  version: string;
  name: string;
  description: string;
  domain: string;
  license: string;
  validation_level: number;
  adapter: string;
  inputs: PluginInputSpec[];
  parameters_schema: {
    properties?: Record<string, PluginParameterProp>;
  };
}

export interface RunStepItem {
  id: string;
  step_name: string;
  status: string;
  exit_code: number;
  duration_ms: number;
}

export interface WorkflowRunItem {
  id: string;
  project_id: string;
  parent_run_id: string | null;
  plugin_key: string;
  plugin_version: string;
  adapter_key: string;
  status: string;
  approval_status?: string;
  params: Record<string, unknown>;
  param_overrides: Record<string, unknown>;
  metrics: Record<string, unknown>;
  container_digest: string;
  wall_time_ms: number | null;
  exit_code: number | null;
  error_summary: string | null;
  ro_crate_blob_sha256: string | null;
  created_at: string;
  stdout?: string;
  stderr?: string;
  steps?: RunStepItem[];
}

export interface DatasetPreviewResponse {
  dataset_id: string;
  name: string;
  scientific_format: string;
  version_num: number;
  sha256: string;
  summary_stats: Record<string, unknown>;
  preview: string;
}

export interface DatasetVersionItem {
  id: string;
  version_num: number;
  original_filename: string;
  sha256: string;
  validation_status: string;
  summary_stats: Record<string, unknown>;
  created_at: string;
}

export interface RunArtifactsResponse {
  run_id: string;
  plugin_key: string;
  inputs: Array<{
    input_name: string | null;
    dataset_version_id: string | null;
    filename: string;
    format: string;
    sha256: string;
    structure_text: string | null;
  }>;
  outputs: Array<{
    dataset_version_id: string;
    filename: string;
    format: string;
    sha256: string;
    role_hint: string;
    plotly_spec: { data: Record<string, unknown>[]; layout?: Record<string, unknown> } | null;
    table_preview: { headers: string[]; rows: string[][] } | null;
  }>;
}

export interface ComputeTargetItem {
  id: string;
  org_id: string;
  name: string;
  target_type: string;
  config_json: Record<string, unknown>;
  max_cpus: number;
  max_mem_gb: number;
  created_at: string;
}

export interface ProjectGraphResponse {
  nodes: Array<{ id: string; kind: string; label: string }>;
  edges: Array<{ id: string; source: string; target: string; relation: string }>;
}

export type AiTrackId = "local_deterministic" | "local_ollama" | "byok_external" | "platform_collab_api";

export interface TokenTelemetry {
  ai_track: string;
  prompt_tokens_est: number;
  completion_tokens_est: number;
  total_tokens_est: number;
  naive_context_tokens_est: number;
  tokens_saved_vs_naive: number;
  savings_pct: number;
  estimated_cost_usd: number;
  cache_hit: boolean;
  routing_time_ms: number;
  graph_nodes_indexed: number;
  graph_edges_indexed: number;
}

export interface AiTrackSummary {
  id: AiTrackId;
  label: string;
  tokens_per_query: number | string;
  platform_cost_usd: number | string;
  egress: boolean;
  configured: boolean;
  description: string;
}

export interface AiTracksResponse {
  default_track: AiTrackId;
  tracks: AiTrackSummary[];
  collab_track: {
    configured: boolean;
    model: string;
    monthly_tokens_used: number;
    monthly_token_quota: number;
    remaining_tokens: number;
  };
  capability_graph: {
    nodes: number;
    edges: number;
    routable_capabilities: number;
    unique_index_terms: number;
    naive_context_tokens_est: number;
  };
  prompt_cache: {
    entries: number;
    maxsize: number;
    hits: number;
    misses: number;
  };
}

export interface GraphRouteMatch {
  id: string;
  kind: string;
  title: string;
  domain: string;
  domain_label: string;
  plugin_key: string | null;
  sample_key: string | null;
  formats: string[];
  validation_level: number;
  source: string;
  score: number;
  matched_terms: string[];
  summary: string;
}

export interface GraphRouteResponse {
  query: string;
  matches: GraphRouteMatch[];
  graph_stats: {
    nodes: number;
    edges: number;
    routing_time_ms: number;
    candidates_evaluated: number;
    naive_context_tokens_est: number;
    prompt_tokens_used: number;
    tokens_saved_vs_naive: number;
    savings_pct: number;
  };
}

export interface AssistantAuditResponse {
  provider_used: string;
  mode: string;
  origin: string;
  computed_facts: string[];
  findings: Array<{ severity: string; check: string; detail: string }>;
  interpretation_md: string;
  evidence_refs: Array<{ run_id: string; dataset_sha256: string | null; label: string }>;
  egress_occurred: boolean;
  token_telemetry?: TokenTelemetry;
}

export interface ProjectMemberItem {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: string;
}

export interface CommentItem {
  id: string;
  project_id: string;
  target_type: string;
  target_id: string;
  body_md: string;
  author_id: string;
  author_name: string;
  author_email: string;
  created_at: string;
}

export interface OrgUsageResponse {
  org_id: string;
  org_name: string;
  org_slug: string;
  caller_org_role: string;
  plan_tier: string;
  project_count: number;
  member_count: number;
  storage_used_bytes: number;
  storage_quota_bytes: number;
  monthly_runs_used: number;
  monthly_run_quota: number;
}

export interface AuditLogItem {
  id: string;
  action: string;
  actor_user_id: string | null;
  resource_type: string;
  resource_id: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface WorkflowCatalogStep {
  step_number: number;
  step_id: string;
  title: string;
  action_type: string;
  plugin_key: string | null;
  operation: string;
  description: string;
  editable_params: Record<string, unknown>;
}

export interface WorkflowCatalogBlueprint {
  id: string;
  name: string;
  domain: string;
  domain_label: string;
  category: string;
  verification_status: string;
  validation_level: number;
  standard_reference: string;
  description: string;
  primary_plugin_key: string;
  sample_key: string;
  accepted_formats: string[];
  recommended_databases: string[];
  default_params: Record<string, unknown>;
  steps: WorkflowCatalogStep[];
}

export interface HubWorkflowItem extends WorkflowCatalogBlueprint {
  source: string;
  source_label: string;
  verification_tier?: "benchmarked_l4" | "reference_l3" | "community_published" | "custom_draft" | string;
  execution_mode: "instant_local" | "nextflow_community" | "external_trs";
  url: string;
  doi?: string;
  authors?: string[];
  license?: string;
  included_modules?: string[];
  descriptor_types: string[];
  nextflow_cmd: string;
  stars: number;
  version: string;
}

export interface HubSearchResponse {
  query: string;
  source: string;
  domain?: string;
  page?: number;
  limit?: number;
  has_more?: boolean;
  registry_status?: Record<string, string>;
  counts: {
    local_instant: number;
    nf_core: number;
    biotools_total: number;
    biotools_matched?: number;
    zenodo_total?: number;
    zenodo_matched?: number;
    github_total?: number;
    openml_total?: number;
    workflowhub_trs: string;
    dockstore_trs: string;
    combined_display: string;
  };
  source_errors: Record<string, string>;
  results: HubWorkflowItem[];
}

export interface WorkflowTemplateItem {
  id: string;
  project_id: string;
  name: string;
  engine: string;
  plugin_key: string;
  plugin_version: string;
  default_params: Record<string, unknown>;
  steps?: WorkflowCatalogStep[];
  hub_source?: string | null;
  hub_url?: string | null;
  descriptor_type?: string | null;
  version_num: number;
  created_at: string;
}

export interface ReportItem {
  id: string;
  title: string;
  created_at: string;
  blocks?: Array<{
    title: string;
    origin: string;
    body: string;
    evidence_refs: Array<{ run_id: string; dataset_sha256?: string }>;
  }>;
}

export interface DatasetCleanResponse {
  dataset_id: string;
  dataset_version_id: string;
  version_num: number;
  name: string;
  scientific_format: string;
  sha256: string;
  byte_size: number;
  rows_before: number;
  rows_after: number;
  operations_applied: string[];
}

export interface SystemTelemetryResponse {
  version: string;
  http_requests_total: number;
  runs_by_status: Record<string, number>;
  datasets_total: number;
  cas_objects_total: number;
  cas_bytes_total: number;
}

export interface SystemCapabilitiesResponse {
  edition: "oss" | "enterprise" | string;
  version: string;
  auth_mode: "local_single_user" | "jwt_rbac" | string;
  auth_required: boolean;
  features: {
    rbac: boolean;
    quotas: boolean;
    slurm: boolean;
    s3: boolean;
    platform_collab_api: boolean;
    run_approval: boolean;
  };
}

export interface RunSweepResponse {
  sweep_group_id: string;
  sweep_param: string;
  runs: WorkflowRunItem[];
}

export interface RunMethodsDraftResponse {
  run_id: string;
  plugin_key: string;
  validation_level: number;
  ro_crate_sha256: string | null;
  methods_markdown: string;
  methods_latex: string;
  bibtex: string;
}

export interface ROCrateVerifyResponse {
  is_valid: boolean;
  run_id: string | null;
  verified_files: number;
  errors: string[];
  certificate_summary: string;
}

export interface ResearchPlanStep {
  step_number: number;
  step_id: string;
  action_type: "dataset_clean" | "workflow_run" | "compile_report" | "reproducibility_audit";
  title: string;
  description: string;
  domain_label: string;
  plugin_key: string | null;
  plugin_version: string | null;
  validation_level: number | null;
  adapter_key: string;
  input_name: string | null;
  accepted_formats: string[];
  sample_key: string | null;
  matched_dataset_id: string | null;
  matched_dataset_version_id: string | null;
  matched_dataset_name: string | null;
  default_parameters: Record<string, unknown>;
  parameters_schema: {
    properties?: Record<string, PluginParameterProp>;
  };
}

export interface ResearchPlanResponse {
  goal: string;
  title: string;
  domain_focus: string;
  summary: string;
  methodology_rationale: string;
  provider_used: string;
  egress_occurred: boolean;
  token_telemetry?: TokenTelemetry;
  graph_matches?: GraphRouteMatch[];
  requires_human_confirmation: boolean;
  supported_execution_modes: string[];
  recommended_sample_key: string;
  databases: Array<{ name: string; role: string }>;
  tools_and_engines: Array<{ name: string; role: string }>;
  compute_infrastructure: {
    recommended_cpus: number;
    recommended_mem_gb: number;
    runtime: string;
    selected_compute_target_id: string | null;
    registered_targets: Array<{
      id: string;
      name: string;
      target_type: string;
      max_cpus: number;
      max_mem_gb: number;
    }>;
    integration_note: string;
  };
  steps: ResearchPlanStep[];
}

export interface SeedSampleResponse {
  dataset_id: string;
  dataset_version_id: string;
  version_num: number;
  name: string;
  scientific_format: string;
  sha256: string;
  byte_size: number;
}

export class ApiClient {
  private token: string | null;
  private onUnauthorized: (() => void) | null = null;

  constructor(token: string | null = null) {
    this.token = token;
  }

  setToken(token: string | null): void {
    this.token = token;
  }

  setOnUnauthorized(cb: (() => void) | null): void {
    this.onUnauthorized = cb;
  }

  private handleStatusAuth(statusCode: number, path: string): void {
    const isAuthAttempt = path === "/api/v1/auth/login" || path === "/api/v1/auth/register";
    if (statusCode === 401 && !isAuthAttempt) {
      this.token = null;
      this.onUnauthorized?.();
    }
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    if (this.token) {
      headers.set("Authorization", `Bearer ${this.token}`);
    }
    if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    const res = await fetch(path, { ...init, headers });
    if (!res.ok) {
      this.handleStatusAuth(res.status, path);
      const text = await res.text();
      let msg = `HTTP ${res.status}`;
      try {
        const parsed = JSON.parse(text) as { detail?: string; title?: string };
        msg = parsed.detail || parsed.title || msg;
      } catch {
        if (text) msg = text;
      }
      throw new Error(msg);
    }
    if (res.status === 204) {
      return undefined as T;
    }
    return (await res.json()) as T;
  }

  async register(email: string, password: string, full_name: string, org_name: string): Promise<AuthTokenResponse> {
    return this.request<AuthTokenResponse>("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, full_name, org_name }),
    });
  }

  async login(email: string, password: string): Promise<AuthTokenResponse> {
    return this.request<AuthTokenResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  }

  async refreshToken(): Promise<AuthTokenResponse> {
    return this.request<AuthTokenResponse>("/api/v1/auth/refresh", { method: "POST" });
  }

  async loginDemo(): Promise<AuthTokenResponse> {
    return this.request<AuthTokenResponse>("/api/v1/auth/demo", { method: "POST" });
  }

  async listProjects(): Promise<Project[]> {
    return this.request<Project[]>("/api/v1/projects");
  }

  async createProject(title: string, slug: string, description: string): Promise<Project> {
    return this.request<Project>("/api/v1/projects", {
      method: "POST",
      body: JSON.stringify({ title, slug, description }),
    });
  }

  async listWorkspaceItems(projectId: string): Promise<WorkspaceItem[]> {
    return this.request<WorkspaceItem[]>(`/api/v1/projects/${projectId}/items`);
  }

  async createWorkspaceItem(
    projectId: string,
    item_type: string,
    title: string,
    body_md: string
  ): Promise<WorkspaceItem> {
    return this.request<WorkspaceItem>(`/api/v1/projects/${projectId}/items`, {
      method: "POST",
      body: JSON.stringify({ item_type, title, body_md }),
    });
  }

  async listDatasets(projectId: string): Promise<DatasetItem[]> {
    return this.request<DatasetItem[]>(`/api/v1/projects/${projectId}/datasets`);
  }

  async uploadDataset(
    projectId: string,
    file: File,
    description: string
  ): Promise<{ dataset_id: string; dataset_version_id: string; name: string; scientific_format: string }> {
    const form = new FormData();
    form.append("file", file);
    form.append("description", description);
    return this.request<{ dataset_id: string; dataset_version_id: string; name: string; scientific_format: string }>(
      `/api/v1/projects/${projectId}/datasets`,
      {
        method: "POST",
        body: form,
      }
    );
  }

  async listPlugins(): Promise<PluginItem[]> {
    return this.request<PluginItem[]>("/api/v1/plugins");
  }

  async listRuns(projectId: string): Promise<WorkflowRunItem[]> {
    return this.request<WorkflowRunItem[]>(`/api/v1/projects/${projectId}/runs`);
  }

  async createRun(
    projectId: string,
    plugin_key: string,
    plugin_version: string,
    inputs: Record<string, string>,
    parameters: Record<string, unknown>,
    compute_target_id?: string
  ): Promise<WorkflowRunItem> {
    return this.request<WorkflowRunItem>(`/api/v1/projects/${projectId}/runs`, {
      method: "POST",
      body: JSON.stringify({
        plugin_key,
        plugin_version,
        inputs,
        parameters,
        compute_target_id: compute_target_id || null,
      }),
    });
  }

  async retryRun(runId: string): Promise<WorkflowRunItem> {
    return this.request<WorkflowRunItem>(`/api/v1/runs/${runId}/retry`, { method: "POST" });
  }

  async cancelRun(runId: string): Promise<WorkflowRunItem> {
    return this.request<WorkflowRunItem>(`/api/v1/runs/${runId}/cancel`, { method: "POST" });
  }

  async compareRuns(runA: string, runB: string): Promise<Record<string, unknown>> {
    return this.request<Record<string, unknown>>(`/api/v1/runs/compare?run_a=${runA}&run_b=${runB}`);
  }

  async getRunArtifacts(runId: string): Promise<RunArtifactsResponse> {
    return this.request<RunArtifactsResponse>(`/api/v1/runs/${runId}/artifacts`);
  }

  async listComputeTargets(projectId: string): Promise<ComputeTargetItem[]> {
    return this.request<ComputeTargetItem[]>(`/api/v1/projects/${projectId}/compute-targets`);
  }

  async createComputeTarget(
    projectId: string,
    name: string,
    target_type: string,
    config_json: Record<string, unknown>,
    max_cpus: number,
    max_mem_gb: number
  ): Promise<ComputeTargetItem> {
    return this.request<ComputeTargetItem>(`/api/v1/projects/${projectId}/compute-targets`, {
      method: "POST",
      body: JSON.stringify({ name, target_type, config_json, max_cpus, max_mem_gb }),
    });
  }

  async getProjectGraph(projectId: string): Promise<ProjectGraphResponse> {
    return this.request<ProjectGraphResponse>(`/api/v1/projects/${projectId}/graph`);
  }

  async createWorkspaceLink(
    projectId: string,
    source_type: string,
    source_id: string,
    target_type: string,
    target_id: string,
    relation: string
  ): Promise<void> {
    await this.request(`/api/v1/projects/${projectId}/links`, {
      method: "POST",
      body: JSON.stringify({ source_type, source_id, target_type, target_id, relation }),
    });
  }

  async updateProjectSettings(projectId: string, allow_external_ai_egress: boolean): Promise<Project> {
    return this.request<Project>(`/api/v1/projects/${projectId}/settings`, {
      method: "PATCH",
      body: JSON.stringify({ allow_external_ai_egress }),
    });
  }

  async runAssistantAudit(
    projectId: string,
    payload: {
      mode: string;
      provider: AiTrackId | string;
      run_ids: string[];
      question: string;
      confirm_external_egress?: boolean;
      model_name?: string;
      ollama_url?: string;
      external_endpoint?: string;
      external_api_key?: string;
    }
  ): Promise<AssistantAuditResponse> {
    return this.request<AssistantAuditResponse>(`/api/v1/projects/${projectId}/assistant/audit`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async getAssistantTracks(): Promise<AiTracksResponse> {
    return this.request<AiTracksResponse>("/api/v1/assistant/tracks");
  }

  async routeCapabilityGraph(q: string, formats: string[] = [], topK: number = 5): Promise<GraphRouteResponse> {
    const sp = new URLSearchParams();
    if (q.trim()) sp.set("q", q.trim());
    if (formats.length) sp.set("formats", formats.join(","));
    if (topK !== 5) sp.set("top_k", String(topK));
    const qs = sp.toString() ? `?${sp.toString()}` : "";
    return this.request<GraphRouteResponse>(`/api/v1/assistant/graph-route${qs}`);
  }

  async listProjectMembers(projectId: string): Promise<ProjectMemberItem[]> {
    return this.request<ProjectMemberItem[]>(`/api/v1/projects/${projectId}/members`);
  }

  async addProjectMember(projectId: string, email: string, role: string): Promise<ProjectMemberItem> {
    return this.request<ProjectMemberItem>(`/api/v1/projects/${projectId}/members`, {
      method: "POST",
      body: JSON.stringify({ email, role }),
    });
  }

  async updateProjectMemberRole(projectId: string, memberId: string, role: string): Promise<ProjectMemberItem> {
    return this.request<ProjectMemberItem>(`/api/v1/projects/${projectId}/members/${memberId}`, {
      method: "PATCH",
      body: JSON.stringify({ role }),
    });
  }

  async removeProjectMember(projectId: string, memberId: string): Promise<void> {
    const path = `/api/v1/projects/${projectId}/members/${memberId}`;
    const headers = new Headers();
    if (this.token) headers.set("Authorization", `Bearer ${this.token}`);
    const res = await fetch(path, { method: "DELETE", headers });
    if (!res.ok) {
      this.handleStatusAuth(res.status, path);
      throw new Error(`HTTP ${res.status}`);
    }
  }

  async listComments(projectId: string, target_type?: string, target_id?: string): Promise<CommentItem[]> {
    const qs = new URLSearchParams();
    if (target_type) qs.set("target_type", target_type);
    if (target_id) qs.set("target_id", target_id);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<CommentItem[]>(`/api/v1/projects/${projectId}/comments${suffix}`);
  }

  async createComment(
    projectId: string,
    target_type: string,
    target_id: string,
    body_md: string
  ): Promise<CommentItem> {
    return this.request<CommentItem>(`/api/v1/projects/${projectId}/comments`, {
      method: "POST",
      body: JSON.stringify({ target_type, target_id, body_md }),
    });
  }

  async setRunApproval(runId: string, approval_status: string, note: string = ""): Promise<WorkflowRunItem> {
    return this.request<WorkflowRunItem>(`/api/v1/runs/${runId}/approval`, {
      method: "POST",
      body: JSON.stringify({ approval_status, note }),
    });
  }

  async getOrgUsage(): Promise<OrgUsageResponse> {
    return this.request<OrgUsageResponse>("/api/v1/org/usage");
  }

  async updateOrgQuota(
    plan_tier: string,
    storage_quota_bytes: number,
    monthly_run_quota: number
  ): Promise<OrgUsageResponse> {
    return this.request<OrgUsageResponse>("/api/v1/org/quota", {
      method: "PATCH",
      body: JSON.stringify({ plan_tier, storage_quota_bytes, monthly_run_quota }),
    });
  }

  async listOrgAuditLogs(limit: number = 30): Promise<AuditLogItem[]> {
    return this.request<AuditLogItem[]>(`/api/v1/org/audit-logs?limit=${limit}`);
  }

  async updateWorkspaceItem(
    projectId: string,
    itemId: string,
    patch: { status?: string; title?: string; body_md?: string }
  ): Promise<WorkspaceItem> {
    return this.request<WorkspaceItem>(`/api/v1/projects/${projectId}/items/${itemId}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    });
  }

  async importBibtex(projectId: string, bibtex_text: string): Promise<WorkspaceItem[]> {
    return this.request<WorkspaceItem[]>(`/api/v1/projects/${projectId}/items/import-bibtex`, {
      method: "POST",
      body: JSON.stringify({ bibtex_text }),
    });
  }

  async listWorkflowCatalog(
    domain?: string,
    search?: string,
    category?: string
  ): Promise<WorkflowCatalogBlueprint[]> {
    const q = new URLSearchParams();
    if (domain && domain !== "all") q.set("domain", domain);
    if (category && category !== "all") q.set("category", category);
    if (search && search.trim()) q.set("search", search.trim());
    const qs = q.toString() ? `?${q.toString()}` : "";
    return this.request<WorkflowCatalogBlueprint[]>(`/api/v1/workflows/catalog${qs}`);
  }

  async searchWorkflowHub(params: {
    q?: string;
    source?: string;
    domain?: string;
    limit?: number;
    page?: number;
  } = {}): Promise<HubSearchResponse> {
    const sp = new URLSearchParams();
    if (params.q && params.q.trim()) sp.set("q", params.q.trim());
    if (params.source && params.source !== "all") sp.set("source", params.source);
    if (params.domain && params.domain !== "all") sp.set("domain", params.domain);
    if (params.limit) sp.set("limit", String(params.limit));
    if (params.page && params.page > 1) sp.set("page", String(params.page));
    const qs = sp.toString() ? `?${sp.toString()}` : "";
    return this.request<HubSearchResponse>(`/api/v1/workflows/hub/search${qs}`);
  }

  async importHubWorkflow(
    projectId: string,
    payload: {
      name: string;
      source: string;
      source_id: string;
      source_url?: string;
      descriptor_type?: string;
      description?: string;
      mapped_plugin_key?: string | null;
      steps_json: WorkflowCatalogStep[];
    }
  ): Promise<WorkflowTemplateItem> {
    return this.request<WorkflowTemplateItem>(`/api/v1/projects/${projectId}/workflows/import-hub`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async listWorkflowTemplates(projectId: string): Promise<WorkflowTemplateItem[]> {
    return this.request<WorkflowTemplateItem[]>(`/api/v1/projects/${projectId}/workflows`);
  }

  async createWorkflowTemplate(
    projectId: string,
    name: string,
    plugin_key: string,
    plugin_version: string,
    default_params_json: Record<string, unknown>,
    steps_json?: WorkflowCatalogStep[]
  ): Promise<WorkflowTemplateItem> {
    return this.request<WorkflowTemplateItem>(`/api/v1/projects/${projectId}/workflows`, {
      method: "POST",
      body: JSON.stringify({ name, plugin_key, plugin_version, default_params_json, steps_json }),
    });
  }

  async listReports(projectId: string): Promise<ReportItem[]> {
    return this.request<ReportItem[]>(`/api/v1/projects/${projectId}/reports`);
  }

  async createReport(
    projectId: string,
    title: string,
    run_ids: string[],
    narrative_notes: Array<Record<string, unknown>> = []
  ): Promise<ReportItem> {
    return this.request<ReportItem>(`/api/v1/projects/${projectId}/reports`, {
      method: "POST",
      body: JSON.stringify({ title, run_ids, narrative_notes }),
    });
  }

  async cleanDataset(
    datasetId: string,
    options: {
      drop_null_rows?: boolean;
      fill_numeric_median?: boolean;
      drop_duplicate_rows?: boolean;
      trim_strings?: boolean;
      standardize_columns?: boolean;
    } = {}
  ): Promise<DatasetCleanResponse> {
    return this.request<DatasetCleanResponse>(`/api/v1/datasets/${datasetId}/clean`, {
      method: "POST",
      body: JSON.stringify(options),
    });
  }

  async getSystemTelemetry(): Promise<SystemTelemetryResponse> {
    return this.request<SystemTelemetryResponse>("/api/v1/system/telemetry");
  }

  async getSystemCapabilities(): Promise<SystemCapabilitiesResponse> {
    return this.request<SystemCapabilitiesResponse>("/api/v1/system/capabilities");
  }

  async exportLocalWorkspaceData(): Promise<void> {
    await this.downloadBlob("/api/v1/system/workspace/export", "sciplatform-workspace-export.json");
  }

  async downloadRunNotebook(runId: string): Promise<void> {
    await this.downloadBlob(`/api/v1/runs/${runId}/notebook`, `run-${runId.slice(0, 8)}.ipynb`);
  }

  async downloadRunProvenance(runId: string): Promise<void> {
    await this.downloadBlob(`/api/v1/runs/${runId}/provenance`, `prov-${runId.slice(0, 8)}.jsonld`);
  }

  async previewDataset(datasetId: string, versionNum?: number): Promise<DatasetPreviewResponse> {
    const q = versionNum !== undefined ? `?version_num=${versionNum}` : "";
    return this.request<DatasetPreviewResponse>(`/api/v1/datasets/${datasetId}/preview${q}`);
  }

  async listDatasetVersions(datasetId: string): Promise<DatasetVersionItem[]> {
    return this.request<DatasetVersionItem[]>(`/api/v1/datasets/${datasetId}/versions`);
  }

  async downloadDataset(datasetId: string, filename: string, versionNum?: number): Promise<void> {
    const q = versionNum !== undefined ? `?version_num=${versionNum}` : "";
    await this.downloadBlob(`/api/v1/datasets/${datasetId}/download${q}`, filename);
  }

  async getRunDetail(runId: string): Promise<WorkflowRunItem> {
    return this.request<WorkflowRunItem>(`/api/v1/runs/${runId}`);
  }

  async deleteWorkspaceItem(projectId: string, itemId: string): Promise<void> {
    await this.request<void>(`/api/v1/projects/${projectId}/items/${itemId}`, { method: "DELETE" });
  }

  async deleteComputeTarget(projectId: string, targetId: string): Promise<void> {
    await this.request<void>(`/api/v1/projects/${projectId}/compute-targets/${targetId}`, {
      method: "DELETE",
    });
  }

  async deleteWorkflowTemplate(projectId: string, workflowId: string): Promise<void> {
    await this.request<void>(`/api/v1/projects/${projectId}/workflows/${workflowId}`, {
      method: "DELETE",
    });
  }

  async exportMyAccountData(): Promise<void> {
    await this.downloadBlob("/api/v1/auth/me/export", "sciplatform-account-export.json");
  }

  async generateResearchPlan(
    projectId: string,
    payload: {
      goal: string;
      include_cleaning?: boolean;
      compute_target_id?: string | null;
      provider?: AiTrackId;
      confirm_external_egress?: boolean;
      model_name?: string;
      ollama_url?: string;
      external_endpoint?: string;
      external_api_key?: string;
    }
  ): Promise<ResearchPlanResponse> {
    return this.request<ResearchPlanResponse>(`/api/v1/projects/${projectId}/assistant/plan`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async seedSampleDataset(projectId: string, sampleKey: string): Promise<SeedSampleResponse> {
    return this.request<SeedSampleResponse>(`/api/v1/projects/${projectId}/assistant/seed-sample`, {
      method: "POST",
      body: JSON.stringify({ sample_key: sampleKey }),
    });
  }

  async createRunSweep(
    projectId: string,
    payload: {
      plugin_key: string;
      plugin_version: string;
      inputs: Record<string, string>;
      base_parameters: Record<string, unknown>;
      sweep_param: string;
      sweep_values: unknown[];
      compute_target_id?: string | null;
    }
  ): Promise<RunSweepResponse> {
    return this.request<RunSweepResponse>(`/api/v1/projects/${projectId}/runs/sweep`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async getRunMethodsDraft(runId: string): Promise<RunMethodsDraftResponse> {
    return this.request<RunMethodsDraftResponse>(`/api/v1/runs/${runId}/methods-draft`);
  }

  async verifyROCrateZip(file: File): Promise<ROCrateVerifyResponse> {
    const form = new FormData();
    form.append("file", file);
    return this.request<ROCrateVerifyResponse>("/api/v1/provenance/verify-crate", {
      method: "POST",
      body: form,
    });
  }

  async downloadBlob(path: string, filename: string): Promise<void> {
    const headers = new Headers();
    if (this.token) headers.set("Authorization", `Bearer ${this.token}`);
    const res = await fetch(path, { headers });
    if (!res.ok) {
      this.handleStatusAuth(res.status, path);
      throw new Error(`Download failed: HTTP ${res.status}`);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  }
}
