import React, { Component, Suspense, useEffect, useState } from "react";
import {
  Activity,
  Cpu,
  Database,
  FileText,
  FlaskConical,
  FolderKanban,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  Search,
  Settings,
  SlidersHorizontal,
  Sparkles,
  Sun,
  X,
} from "lucide-react";
import {
  ApiClient,
  AuditLogItem,
  ComputeTargetItem,
  DatasetItem,
  OrgUsageResponse,
  PluginItem,
  Project,
  ReportItem,
  SystemCapabilitiesResponse,
  SystemTelemetryResponse,
  WorkflowCatalogBlueprint,
  WorkflowRunItem,
  WorkflowTemplateItem,
  WorkspaceItem,
} from "./api/client";
import { CoScientistStudio } from "./components/CoScientistStudio";
import { toggleThemeWithRadialRipple } from "./utils/themeTransition";

const CommandPaletteModal = React.lazy(() =>
  import("./components/workbench/CommandPaletteModal").then((m) => ({ default: m.CommandPaletteModal }))
);
const DatasetsModule = React.lazy(() =>
  import("./components/workbench/DatasetsModule").then((m) => ({ default: m.DatasetsModule }))
);
const RunsProvenanceModule = React.lazy(() =>
  import("./components/workbench/RunsProvenanceModule").then((m) => ({ default: m.RunsProvenanceModule }))
);
const StrategyWorkflowStudio = React.lazy(() =>
  import("./components/workbench/StrategyWorkflowStudio").then((m) => ({ default: m.StrategyWorkflowStudio }))
);
const WorkspaceKnowledgeModule = React.lazy(() =>
  import("./components/workbench/SecondaryModules").then((m) => ({ default: m.WorkspaceKnowledgeModule }))
);
const ReportsAuditModule = React.lazy(() =>
  import("./components/workbench/SecondaryModules").then((m) => ({ default: m.ReportsAuditModule }))
);
const ComputeInfraModule = React.lazy(() =>
  import("./components/workbench/SecondaryModules").then((m) => ({ default: m.ComputeInfraModule }))
);
const OrgAdminModule = React.lazy(() =>
  import("./components/workbench/SecondaryModules").then((m) => ({ default: m.OrgAdminModule }))
);

const WorkbenchFallback = (
  <div className="p-8 rounded-2xl sci-surface text-xs text-[var(--ink-muted)] animate-pulse">
    Loading workbench module...
  </div>
);

const client = new ApiClient(localStorage.getItem("sciplatform_token"));

class ErrorBoundary extends Component<{ children: React.ReactNode }, { error: Error | null }> {
  state: { error: Error | null } = { error: null };
  static getDerivedStateFromError(error: Error) {
    return { error };
  }
  render() {
    if (this.state.error) {
      return (
        <div className="p-6 max-w-xl mx-auto mt-10 rounded-2xl sci-alert-error">
          <h2 className="font-semibold text-lg">Interface Error</h2>
          <p className="text-sm mt-1">{this.state.error.message}</p>
        </div>
      );
    }
    return this.props.children;
  }
}

type TabKey = "workflows" | "datasets" | "runs" | "workspace" | "reports" | "compute" | "admin";
type ViewMode = "coscientist" | "advanced";

const WORKBENCH_NAV: Array<{
  key: TabKey;
  label: string;
  badge?: string;
  icon: React.ComponentType<{ className?: string }>;
}> = [
  { key: "workflows", label: "Workflows", badge: "150k+", icon: FlaskConical },
  { key: "datasets", label: "Data Files", icon: Database },
  { key: "runs", label: "Results & Runs", icon: Activity },
  { key: "workspace", label: "Lab Notebook", icon: FolderKanban },
  { key: "reports", label: "Reports", icon: FileText },
  { key: "compute", label: "Compute", icon: Cpu },
  { key: "admin", label: "Settings", icon: Settings },
];

function WorkbenchInner() {
  const [darkMode, setDarkMode] = useState<boolean>(() => localStorage.getItem("sciplatform_theme") === "dark");
  const [viewMode, setViewMode] = useState<ViewMode>("coscientist");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [newProjModalOpen, setNewProjModalOpen] = useState(false);
  const [newProjTitle, setNewProjTitle] = useState("");

  useEffect(() => {
    document.documentElement.classList.toggle("dark-theme", darkMode);
    document.documentElement.classList.toggle("dark", darkMode);
    document.documentElement.style.colorScheme = darkMode ? "dark" : "light";
    localStorage.setItem("sciplatform_theme", darkMode ? "dark" : "light");
  }, [darkMode]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const [capabilities, setCapabilities] = useState<SystemCapabilitiesResponse | null>(null);
  const [capabilitiesLoaded, setCapabilitiesLoaded] = useState(false);
  const [token, setToken] = useState<string | null>(() => localStorage.getItem("sciplatform_token"));
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("Research Lab");

  const [projects, setProjects] = useState<Project[]>([]);
  const [activeProject, setActiveProject] = useState<Project | null>(null);

  const [tab, setTab] = useState<TabKey>("workflows");
  const [blueprintRequest, setBlueprintRequest] = useState<{ id: string; seq: number } | null>(null);
  const [selectedWorkflowDomain, setSelectedWorkflowDomain] = useState<string | null>(null);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [coScientistInitialGoal, setCoScientistInitialGoal] = useState<string | null>(null);
  const [items, setItems] = useState<WorkspaceItem[]>([]);
  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [plugins, setPlugins] = useState<PluginItem[]>([]);
  const [catalog, setCatalog] = useState<WorkflowCatalogBlueprint[]>([]);
  const [runs, setRuns] = useState<WorkflowRunItem[]>([]);
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [templates, setTemplates] = useState<WorkflowTemplateItem[]>([]);
  const [computeTargets, setComputeTargets] = useState<ComputeTargetItem[]>([]);
  const [orgUsage, setOrgUsage] = useState<OrgUsageResponse | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [telemetry, setTelemetry] = useState<SystemTelemetryResponse | null>(null);

  const [loading, setLoading] = useState(false);
  const [noticeMsg, setNoticeMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    void client
      .getSystemCapabilities()
      .then((cap) => {
        if (!cancelled) {
          setCapabilities(cap);
          setCapabilitiesLoaded(true);
        }
      })
      .catch(() => {
        if (!cancelled) setCapabilitiesLoaded(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const authRequired = capabilities ? capabilities.auth_required : true;
  const isAuthenticated = !authRequired || Boolean(token);

  useEffect(() => {
    client.setOnUnauthorized(() => {
      if (capabilities && !capabilities.auth_required) return;
      localStorage.removeItem("sciplatform_token");
      client.setToken(null);
      setToken(null);
      setProjects([]);
      setActiveProject(null);
      setNoticeMsg(null);
      setErrorMsg("Your session expired. Sign in again to continue.");
    });
    return () => client.setOnUnauthorized(null);
  }, [capabilities?.auth_required]);

  const handleToggleTheme = (triggerEl: HTMLElement | null) => {
    const nextDark = !darkMode;
    localStorage.setItem("sciplatform_theme", nextDark ? "dark" : "light");
    toggleThemeWithRadialRipple(triggerEl, nextDark, setDarkMode);
  };

  const loadBootstrap = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [projs, plugs, cat] = await Promise.all([
        client.listProjects(),
        client.listPlugins(),
        client.listWorkflowCatalog(),
      ]);
      setProjects(projs);
      setPlugins(plugs);
      setCatalog(cat);
      if (projs.length > 0 && !activeProject) {
        setActiveProject(projs[0]);
      }
      if (authRequired && token) {
        // Silently renew session JWT so active work never hits mid-session expiry
        void client
          .refreshToken()
          .then((refreshed) => {
            localStorage.setItem("sciplatform_token", refreshed.access_token);
            client.setToken(refreshed.access_token);
          })
          .catch(() => {
            /* Ignore transient refresh failures if current token is still valid */
          });
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load workspace.");
    } finally {
      setLoading(false);
    }
  };

  const loadProjectData = async (projectId: string) => {
    setLoading(true);
    try {
      const rbacEnabled = capabilities?.features.rbac ?? true;
      const [it, ds, rn, rp, ct, ou, wfs, tel] = await Promise.all([
        client.listWorkspaceItems(projectId),
        client.listDatasets(projectId),
        client.listRuns(projectId),
        client.listReports(projectId),
        client.listComputeTargets(projectId),
        rbacEnabled ? client.getOrgUsage().catch(() => null) : Promise.resolve(null),
        client.listWorkflowTemplates(projectId),
        client.getSystemTelemetry(),
      ]);
      setItems(it);
      setDatasets(ds);
      setRuns(rn);
      setReports(rp);
      setComputeTargets(ct);
      setOrgUsage(ou);
      setTemplates(wfs);
      setTelemetry(tel);
      if (rbacEnabled && ou?.caller_org_role === "org_admin") {
        setAuditLogs(await client.listOrgAuditLogs(25).catch(() => []));
      } else {
        setAuditLogs([]);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to fetch project data.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (capabilitiesLoaded && isAuthenticated) {
      void loadBootstrap();
    }
  }, [capabilitiesLoaded, isAuthenticated]);

  useEffect(() => {
    if (capabilitiesLoaded && isAuthenticated && activeProject) {
      void loadProjectData(activeProject.id);
    }
  }, [capabilitiesLoaded, isAuthenticated, activeProject?.id]);

  const refreshActiveProject = async () => {
    if (activeProject) {
      await loadProjectData(activeProject.id);
    }
  };

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setLoading(true);
    try {
      const res =
        authMode === "register"
          ? await client.register(email, password, fullName, orgName)
          : await client.login(email, password);
      localStorage.setItem("sciplatform_token", res.access_token);
      client.setToken(res.access_token);
      setToken(res.access_token);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleDemoLogin = async () => {
    setErrorMsg(null);
    setLoading(true);
    try {
      const res = await client.loginDemo();
      localStorage.setItem("sciplatform_token", res.access_token);
      client.setToken(res.access_token);
      setToken(res.access_token);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Demo workspace sign-in unavailable.");
    } finally {
      setLoading(false);
    }
  };

  const handleLogout = () => {
    localStorage.removeItem("sciplatform_token");
    client.setToken(null);
    setToken(null);
    setProjects([]);
    setActiveProject(null);
  };

  const handleCreateQuickProject = async (title: string, slug: string): Promise<Project | null> => {
    setErrorMsg(null);
    try {
      const p = await client.createProject(title, slug, "Research Workspace");
      setProjects([p, ...projects]);
      setActiveProject(p);
      return p;
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to create project.");
      return null;
    }
  };

  const handleCreateProjectModalSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanTitle = newProjTitle.trim();
    if (!cleanTitle) return;
    const baseSlug =
      cleanTitle
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "") || "research-project";
    const uniqueSlug = `${baseSlug}-${Date.now().toString(36).slice(-4)}`;
    const created = await handleCreateQuickProject(cleanTitle, uniqueSlug);
    if (created) {
      setNewProjTitle("");
      setNewProjModalOpen(false);
      setNoticeMsg(`Created project "${created.title}"`);
    }
  };

  if (!capabilitiesLoaded && !token) {
    return (
      <div className="sci-shell flex items-center justify-center p-6">
        <div className="text-xs text-[var(--ink-muted)] animate-pulse">Initializing SciForge workspace...</div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return (
      <div className="sci-shell flex flex-col items-center justify-center p-6 relative">
        <button
          type="button"
          onClick={(e) => handleToggleTheme(e.currentTarget)}
          aria-label={darkMode ? "Switch to light mode" : "Switch to dark mode"}
          className="fixed top-4 right-4 p-2.5 rounded-xl sci-btn-secondary"
        >
          {darkMode ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
        </button>

        <div className="w-full max-w-md rounded-2xl p-8 sci-surface sci-reveal">
          <div className="flex items-center justify-between gap-2 mb-3">
            <div className="flex items-center gap-2 text-[var(--accent-primary)] font-semibold text-sm">
              <FlaskConical className="w-5 h-5" />
              <span>SciForge Studio</span>
            </div>
            <span className="text-[11px] px-2 py-0.5 rounded-full sci-badge-neutral font-mono-data">v5.2.0</span>
          </div>
          <h1 className="font-serif-display text-3xl leading-tight mb-1.5">
            {authMode === "login" ? "Welcome back to your lab" : "Create your lab workspace"}
          </h1>
          <p className="text-xs text-[var(--ink-muted)] leading-relaxed mb-6">
            AI Co-Scientist planning paired with 60 ready-to-run verified workflows and 150,000+ federated open-science pipelines across 7 registries.
          </p>
          {errorMsg && <div className="mb-4 p-3 rounded-xl text-sm sci-alert-error">{errorMsg}</div>}
          <form onSubmit={(e) => void handleAuthSubmit(e)} className="space-y-3">
            {authMode === "register" && (
              <>
                <input
                  className="w-full px-3.5 py-2.5 rounded-xl text-sm sci-input"
                  placeholder="Full Name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                />
                <input
                  className="w-full px-3.5 py-2.5 rounded-xl text-sm sci-input"
                  placeholder="Lab / Organization"
                  value={orgName}
                  onChange={(e) => setOrgName(e.target.value)}
                  required
                />
              </>
            )}
            <input
              type="email"
              className="w-full px-3.5 py-2.5 rounded-xl text-sm sci-input"
              placeholder="researcher@lab.org"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
            <input
              type="password"
              className="w-full px-3.5 py-2.5 rounded-xl text-sm sci-input"
              placeholder="Password (min 8 chars)"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
            <button type="submit" disabled={loading} className="w-full py-2.5 rounded-xl sci-btn-primary font-semibold text-sm">
              {loading ? "Signing in..." : authMode === "login" ? "Sign In" : "Create Account"}
            </button>
          </form>
          <div className="mt-3 pt-3 border-t border-[var(--border-subtle)] space-y-2.5">
            <button
              type="button"
              disabled={loading}
              onClick={() => void handleDemoLogin()}
              className="w-full py-2 rounded-xl sci-btn-secondary text-xs font-semibold inline-flex items-center justify-center gap-1.5"
            >
              <Sparkles className="w-3.5 h-3.5 text-[var(--accent-primary)]" />
              One-Click Demo Lab Workspace
            </button>
            <button
              type="button"
              onClick={() => setAuthMode(authMode === "login" ? "register" : "login")}
              className="text-xs text-[var(--accent-primary)] hover:underline block"
            >
              {authMode === "login" ? "Need a lab workspace? Register" : "Already registered? Sign in"}
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="sci-shell flex flex-col">
      {/* Sleek Single-Row Header */}
      <header className="border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] sticky top-0 z-20 shrink-0">
        <div className="max-w-full mx-auto px-4 h-14 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 shrink-0">
            <div className="w-8 h-8 rounded-xl sci-badge-accent flex items-center justify-center">
              <FlaskConical className="w-4 h-4" />
            </div>
            <div className="flex items-baseline gap-2">
              <span className="font-serif-display font-semibold text-xl tracking-tight">SciForge</span>
              <span className="hidden sm:inline-block text-[11px] px-2 py-0.5 rounded-full sci-badge-neutral font-mono-data font-medium">
                v5.2.0{capabilities?.edition === "oss" ? " · OSS" : ""}
              </span>
            </div>
          </div>

          <div className="inline-flex rounded-xl p-1 sci-subtle shrink-0" role="tablist" aria-label="Interface Mode">
            <button
              type="button"
              role="tab"
              aria-selected={viewMode === "coscientist"}
              onClick={() => setViewMode("coscientist")}
              className={`px-3 py-1 rounded-lg text-xs font-semibold inline-flex items-center gap-1.5 transition ${
                viewMode === "coscientist"
                  ? "bg-[var(--bg-surface)] text-[var(--accent-primary)] shadow-sm"
                  : "text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
              }`}
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>AI Co-Scientist</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={viewMode === "advanced"}
              onClick={() => setViewMode("advanced")}
              className={`px-3 py-1 rounded-lg text-xs font-semibold inline-flex items-center gap-1.5 transition ${
                viewMode === "advanced"
                  ? "bg-[var(--bg-surface)] text-[var(--ink-primary)] shadow-sm"
                  : "text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
              }`}
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
              <span>Advanced Workbench</span>
            </button>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => setPaletteOpen(true)}
              className="hidden lg:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl sci-btn-secondary text-xs text-[var(--ink-muted)]"
              title="Command Palette (Ctrl/Cmd + K)"
            >
              <Search className="w-3.5 h-3.5" />
              <span>Search</span>
              <kbd className="px-1.5 py-0.5 rounded sci-subtle text-[10px] font-mono-data">⌘K</kbd>
            </button>
            <select
              aria-label="Active Project"
              className="px-2.5 py-1.5 rounded-xl text-xs font-medium max-w-[175px] truncate sci-input"
              value={activeProject?.id || ""}
              onChange={(e) => {
                const found = projects.find((p) => p.id === e.target.value) || null;
                setActiveProject(found);
              }}
            >
              {projects.length === 0 && <option value="">No Projects</option>}
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.title}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={(e) => handleToggleTheme(e.currentTarget)}
              aria-label={darkMode ? "Switch to light mode" : "Switch to dark mode"}
              title={darkMode ? "Switch to light mode" : "Switch to dark mode"}
              className="p-2 rounded-xl sci-btn-secondary"
            >
              {darkMode ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
            {authRequired && (
              <button
                type="button"
                onClick={handleLogout}
                className="text-xs px-2.5 py-1.5 rounded-xl sci-btn-secondary font-medium"
              >
                Sign Out
              </button>
            )}
          </div>
        </div>
      </header>

      {/* Primary View */}
      {viewMode === "coscientist" ? (
        <CoScientistStudio
          client={client}
          activeProject={activeProject}
          datasets={datasets}
          runs={runs}
          computeTargets={computeTargets}
          catalog={catalog}
          plugins={plugins}
          capabilities={capabilities}
          initialGoal={coScientistInitialGoal}
          onInitialGoalConsumed={() => setCoScientistInitialGoal(null)}
          darkMode={darkMode}
          onRefreshProject={refreshActiveProject}
          onCreateQuickProject={handleCreateQuickProject}
          onOpenAdvancedTab={(nextTab) => {
            setViewMode("advanced");
            setTab(nextTab);
          }}
        />
      ) : (
        /* Docked Zero-Scroll Sidebar + Viewport-Locked Workbench */
        <div className="h-[calc(100dvh-57px)] w-full overflow-hidden flex flex-col md:flex-row">
          {/* Mobile Compact Horizontal Nav (<768px) */}
          <div className="md:hidden shrink-0 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 flex items-center gap-1.5 overflow-x-auto">
            {WORKBENCH_NAV.map((nav) => {
              const Icon = nav.icon;
              const active = tab === nav.key;
              return (
                <button
                  key={nav.key}
                  type="button"
                  onClick={() => setTab(nav.key)}
                  className={`shrink-0 px-2.5 py-1.5 rounded-xl text-xs font-medium inline-flex items-center gap-1.5 ${
                    active ? "sci-btn-primary" : "sci-btn-ghost"
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  <span>{nav.label}</span>
                </button>
              );
            })}
          </div>

          {/* Docked Collapsible Left Sidebar (>=768px) */}
          <aside
            className={`hidden md:flex flex-col justify-between shrink-0 h-full border-r border-[var(--border-subtle)] bg-[var(--bg-surface)] transition-all duration-200 ${
              sidebarCollapsed ? "w-14 p-2" : "w-52 p-2.5"
            }`}
          >
            <div className="space-y-1">
              <div className="flex items-center justify-between px-1.5 pb-1.5">
                {!sidebarCollapsed && (
                  <span className="text-[10px] font-semibold uppercase tracking-wide text-[var(--ink-muted)]">
                    Workbench
                  </span>
                )}
                <button
                  type="button"
                  onClick={() => setSidebarCollapsed((c) => !c)}
                  className="p-1.5 rounded-lg sci-btn-ghost ml-auto"
                  title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
                >
                  {sidebarCollapsed ? <PanelLeftOpen className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
                </button>
              </div>

              <nav className="space-y-1">
                {WORKBENCH_NAV.map((nav) => {
                  const Icon = nav.icon;
                  const active = tab === nav.key;
                  return (
                    <button
                      key={nav.key}
                      type="button"
                      onClick={() => setTab(nav.key)}
                      title={sidebarCollapsed ? nav.label : undefined}
                      className={`w-full px-2.5 py-2 rounded-xl text-xs font-medium flex items-center gap-2.5 transition-colors ${
                        active ? "sci-btn-primary" : "sci-btn-ghost"
                      } ${sidebarCollapsed ? "justify-center px-0" : "justify-between"}`}
                    >
                      <span className="inline-flex items-center gap-2.5 min-w-0">
                        <Icon className="w-4 h-4 shrink-0" />
                        {!sidebarCollapsed && <span className="truncate">{nav.label}</span>}
                      </span>
                      {!sidebarCollapsed && nav.badge && (
                        <span className="px-1.5 py-0.5 rounded-full text-[9px] font-mono-data sci-badge-neutral">
                          {nav.badge}
                        </span>
                      )}
                    </button>
                  );
                })}
              </nav>
            </div>

            <div className="pt-2 border-t border-[var(--border-subtle)]">
              <button
                type="button"
                onClick={() => setNewProjModalOpen(true)}
                title={sidebarCollapsed ? "New Project" : undefined}
                className="w-full py-2 px-2.5 rounded-xl sci-btn-secondary text-xs font-medium inline-flex items-center justify-center gap-1.5"
              >
                <Plus className="w-3.5 h-3.5 shrink-0" />
                {!sidebarCollapsed && <span>New Project</span>}
              </button>
            </div>
          </aside>

          {/* Main Workbench Content Viewport (Zero Whole-Page Scroll) */}
          <main className="flex-1 min-w-0 h-full overflow-hidden p-3 sm:p-4 flex flex-col gap-2.5">
            {noticeMsg && (
              <div className="shrink-0 p-2.5 px-3.5 rounded-xl sci-alert-success text-xs flex items-center justify-between gap-2">
                <span>{noticeMsg}</span>
                <button type="button" onClick={() => setNoticeMsg(null)} className="underline">
                  Dismiss
                </button>
              </div>
            )}
            {errorMsg && (
              <div className="shrink-0 p-2.5 px-3.5 rounded-xl sci-alert-error text-xs flex items-center justify-between gap-2">
                <span>{errorMsg}</span>
                <button type="button" onClick={() => setErrorMsg(null)} className="underline">
                  Dismiss
                </button>
              </div>
            )}

            <div className="flex-1 min-h-0 overflow-hidden">
              {!activeProject ? (
                <div className="p-8 rounded-2xl sci-surface text-center text-sm text-[var(--ink-muted)] space-y-3">
                  <div>Select or create a project to open the workbench.</div>
                  <button
                    type="button"
                    onClick={() => setNewProjModalOpen(true)}
                    className="px-4 py-2 rounded-xl sci-btn-primary text-xs font-semibold"
                  >
                    Create Your First Project
                  </button>
                </div>
              ) : (
                <Suspense fallback={WorkbenchFallback}>
                  {tab === "workflows" && (
                    <StrategyWorkflowStudio
                      client={client}
                      projectId={activeProject.id}
                      catalog={catalog}
                      plugins={plugins}
                      datasets={datasets}
                      templates={templates}
                      computeTargets={computeTargets}
                      initialBlueprintRequest={blueprintRequest}
                      initialDomainFilter={selectedWorkflowDomain}
                      onRefresh={refreshActiveProject}
                      onNotice={setNoticeMsg}
                      onError={setErrorMsg}
                      onRunLaunched={(run) => {
                        setSelectedRunId(run.id);
                        setTab("runs");
                      }}
                      onOpenInCoScientist={(goal) => {
                        setCoScientistInitialGoal(goal);
                        setViewMode("coscientist");
                      }}
                    />
                  )}
                  {tab === "datasets" && (
                    <DatasetsModule
                      client={client}
                      projectId={activeProject.id}
                      datasets={datasets}
                      onRefresh={refreshActiveProject}
                      onNotice={setNoticeMsg}
                      onError={setErrorMsg}
                      onAnalyzeDatasetInWorkflows={(ds) => {
                        const fmt = ds.scientific_format.toLowerCase();
                        const dom =
                          ["pdb", "mmcif", "fasta", "fastq", "vcf"].includes(fmt)
                            ? "computational_biology"
                            : ["smiles", "sdf", "mol"].includes(fmt)
                              ? "computational_chemistry"
                              : fmt === "cif"
                                ? "materials_science"
                                : fmt === "json"
                                  ? "computational_physics"
                                  : "all";
                        setSelectedWorkflowDomain(dom);
                        setBlueprintRequest(null);
                        setTab("workflows");
                      }}
                      onAnalyzeDatasetInCoScientist={(ds) => {
                        setCoScientistInitialGoal(
                          `Analyze uploaded ${ds.scientific_format.toUpperCase()} dataset "${ds.name}" with verification checks and generate a summary report.`
                        );
                        setViewMode("coscientist");
                      }}
                    />
                  )}
                  {tab === "runs" && (
                    <RunsProvenanceModule
                      client={client}
                      runs={runs}
                      initialRunId={selectedRunId}
                      darkMode={darkMode}
                      capabilities={capabilities}
                      onRefresh={refreshActiveProject}
                      onNotice={setNoticeMsg}
                      onError={setErrorMsg}
                    />
                  )}
                  {tab === "workspace" && (
                    <WorkspaceKnowledgeModule
                      client={client}
                      project={activeProject}
                      items={items}
                      capabilities={capabilities}
                      onRefresh={refreshActiveProject}
                      onNotice={setNoticeMsg}
                      onError={setErrorMsg}
                    />
                  )}
                  {tab === "reports" && (
                    <ReportsAuditModule
                      client={client}
                      project={activeProject}
                      runs={runs}
                      reports={reports}
                      capabilities={capabilities}
                      onRefresh={refreshActiveProject}
                      onNotice={setNoticeMsg}
                      onError={setErrorMsg}
                    />
                  )}
                  {tab === "compute" && (
                    <ComputeInfraModule
                      client={client}
                      project={activeProject}
                      targets={computeTargets}
                      capabilities={capabilities}
                      onRefresh={refreshActiveProject}
                      onNotice={setNoticeMsg}
                      onError={setErrorMsg}
                    />
                  )}
                  {tab === "admin" && (
                    <OrgAdminModule
                      client={client}
                      project={activeProject}
                      orgUsage={orgUsage}
                      auditLogs={auditLogs}
                      telemetry={telemetry}
                      capabilities={capabilities}
                      onRefresh={refreshActiveProject}
                      onNotice={setNoticeMsg}
                      onError={setErrorMsg}
                    />
                  )}
                </Suspense>
              )}
            </div>
          </main>
        </div>
      )}

      {/* Simple Project Creation Modal (Zero Slug Field) */}
      {newProjModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs"
          onClick={() => setNewProjModalOpen(false)}
        >
          <form
            onSubmit={(e) => void handleCreateProjectModalSubmit(e)}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md sci-elevated rounded-2xl p-6 space-y-4"
          >
            <div className="flex items-center justify-between">
              <h3 className="font-serif-display text-xl">New Research Project</h3>
              <button
                type="button"
                onClick={() => setNewProjModalOpen(false)}
                className="p-1 rounded-lg sci-btn-ghost"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <label className="block space-y-1.5 text-xs">
              <span className="font-medium text-[var(--ink-secondary)]">Project Name</span>
              <input
                autoFocus
                type="text"
                required
                placeholder="e.g., BRCA1 Variant & Pathway Study"
                value={newProjTitle}
                onChange={(e) => setNewProjTitle(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl sci-input text-sm"
              />
            </label>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setNewProjModalOpen(false)}
                className="px-4 py-2 rounded-xl sci-btn-secondary text-xs font-medium"
              >
                Cancel
              </button>
              <button type="submit" className="px-4 py-2 rounded-xl sci-btn-primary text-xs font-semibold">
                Create Project
              </button>
            </div>
          </form>
        </div>
      )}

      {paletteOpen && (
        <Suspense fallback={null}>
          <CommandPaletteModal
            open={paletteOpen}
            darkMode={darkMode}
            catalog={catalog}
            onClose={() => setPaletteOpen(false)}
            onSelectWorkflow={(bp) => {
              setSelectedWorkflowDomain(null);
              setBlueprintRequest((prev) => ({ id: bp.id, seq: (prev?.seq ?? 0) + 1 }));
              setViewMode("advanced");
              setTab("workflows");
            }}
            onSwitchTab={(t) => {
              setViewMode("advanced");
              setTab(t);
            }}
            onSwitchViewMode={(m) => setViewMode(m)}
            onToggleTheme={handleToggleTheme}
          />
        </Suspense>
      )}
    </div>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <WorkbenchInner />
    </ErrorBoundary>
  );
}
