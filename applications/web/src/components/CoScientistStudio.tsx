import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Database,
  ExternalLink,
  FileText,
  Globe2,
  Loader2,
  Paperclip,
  PauseCircle,
  Play,
  Plus,
  RotateCcw,
  Save,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import {
  ApiClient,
  AiTrackId,
  AiTracksResponse,
  AssistantAuditResponse,
  ComputeTargetItem,
  DatasetItem,
  HubWorkflowItem,
  PluginItem,
  Project,
  ResearchPlanResponse,
  ResearchPlanStep,
  RunArtifactsResponse,
  SystemCapabilitiesResponse,
  WorkflowCatalogBlueprint,
  WorkflowRunItem,
} from "../api/client";
import { StructureViewer } from "./StructureViewer";
import { resolveVerificationTier, VerificationBadge } from "./VerificationBadge";

const PlotlyChart = React.lazy(() =>
  import("./PlotlyChart").then((m) => ({ default: m.PlotlyChart }))
);

interface CoScientistStudioProps {
  client: ApiClient;
  activeProject: Project | null;
  datasets: DatasetItem[];
  runs?: WorkflowRunItem[];
  computeTargets: ComputeTargetItem[];
  catalog?: WorkflowCatalogBlueprint[];
  plugins?: PluginItem[];
  capabilities?: SystemCapabilitiesResponse | null;
  initialGoal?: string | null;
  onInitialGoalConsumed?: () => void;
  darkMode: boolean;
  onRefreshProject: () => Promise<void>;
  onCreateQuickProject: (title: string, slug: string) => Promise<Project | null>;
  onOpenAdvancedTab: (tab: "datasets" | "workflows" | "runs" | "reports" | "compute" | "admin") => void;
}

type ExecutionMode = "step_by_step" | "autonomous";
type StepExecStatus = "pending" | "running" | "waiting_confirmation" | "succeeded" | "failed";

interface StepExecutionState {
  status: StepExecStatus;
  note?: string;
  run?: WorkflowRunItem;
  artifacts?: RunArtifactsResponse;
  reportId?: string;
  audit?: AssistantAuditResponse;
}

const DOMAIN_STARTER_TABS = [
  {
    id: "biology",
    label: "Biology & Genomics",
    domainKey: "computational_biology",
    cards: [
      {
        title: "Analyze 3D Protein Geometry",
        outcome: "Ramachandran angles, chain composition & thermal flexibility",
        goal: "Inspect the 3D backbone geometry, Ramachandran distribution, and residue B-factors of our protein PDB structure and compile a reproducible quality report.",
      },
      {
        title: "Audit Genetic Variants (VCF)",
        outcome: "SNP/Indel spectrum, Ti/Tv ratio & chromosomal burden",
        goal: "Audit genomic VCF variant calls for SNP/Indel spectra, Transition/Transversion Ti/Tv ratio, Phred QUAL filtering, and chromosome burden.",
      },
      {
        title: "Find Enriched Pathways (ORA)",
        outcome: "Hypergeometric p-values & multiple-testing FDR dotplot",
        goal: "Run hypergeometric functional pathway over-representation analysis with Benjamini-Hochberg FDR correction on our gene enrichment table.",
      },
    ],
  },
  {
    id: "chemistry",
    label: "Chemistry",
    domainKey: "computational_chemistry",
    cards: [
      {
        title: "Screen Drug-Likeness & ADME",
        outcome: "Lipinski Rule-of-5, QED score & Tanimoto chemical similarity",
        goal: "Screen small-molecule compounds with RDKit for Lipinski drug-likeness, QED score, TPSA, and chemical similarity, then produce a summary report.",
      },
      {
        title: "Map Murcko Scaffolds & Alerts",
        outcome: "Core cyclic ring diversity, Fsp3 saturation & SMARTS filters",
        goal: "Extract Bemis-Murcko scaffolds, generic cyclic frameworks, Fsp3 saturation, and SMARTS motif alerts across small molecules.",
      },
      {
        title: "Strict Lead Optimization Filter",
        outcome: "Zero-violation drug leads with pharmacophore fingerprints",
        goal: "Rank small molecule SMILES compounds for oral bioavailability and scaffold novelty with zero Lipinski violations.",
      },
    ],
  },
  {
    id: "physics",
    label: "Physics",
    domainKey: "computational_physics",
    cards: [
      {
        title: "Solve Reaction Kinetics & ODEs",
        outcome: "Adaptive DOP853/RK45 trajectories & conserved invariants",
        goal: "Integrate coupled dynamical systems ODE equations for oscillatory reaction kinetics with conservation tracking and phase-plane plots.",
      },
      {
        title: "Analyze Time-Series FFT Spectrum",
        outcome: "Dominant harmonic peaks, spectral entropy & noise denoising",
        goal: "Compute Hann-windowed FFT power spectral density, dominant harmonic frequencies, and Savitzky-Golay denoising on our time-series trace.",
      },
      {
        title: "Simulate 2D Ising Phase Sweep",
        outcome: "Magnetization |M|, specific heat Cv & Curie transition",
        goal: "Simulate a 2D ferromagnetic Ising lattice via Metropolis Monte Carlo across temperatures to identify magnetization and specific heat peaks.",
      },
    ],
  },
  {
    id: "materials",
    label: "Materials",
    domainKey: "materials_science",
    cards: [
      {
        title: "Audit Crystal Symmetry & PXRD",
        outcome: "Unit-cell volume, crystal density & Cu-Kalpha diffraction peaks",
        goal: "Analyze our CIF crystal unit-cell symmetry, volume, density, and simulated powder X-ray diffraction peaks with verifiable provenance.",
      },
      {
        title: "Fit Birch-Murnaghan EOS (DFT)",
        outcome: "Equilibrium cell volume V0, minimum E0 & bulk modulus B0 (GPa)",
        goal: "Fit our DFT energy-volume curve to a 3rd-order Birch-Murnaghan equation of state to extract V0, E0, and bulk modulus B0 in GPa.",
      },
      {
        title: "High-Angle Mo-Kalpha Crystal QC",
        outcome: "Short-wavelength Bragg indexing & lattice density check",
        goal: "Validate inorganic crystal CIF geometry and compute Bragg reflections and unit-cell density.",
      },
    ],
  },
  {
    id: "datascience",
    label: "Data Science",
    domainKey: "scientific_data_science",
    cards: [
      {
        title: "Train Cross-Validated ML Model",
        outcome: "Seeded K-Fold R2/F1 accuracy & permutation feature importance",
        goal: "Clean missing values in our tabular dataset, train a seeded cross-validated machine learning model with feature importance, and audit reproducibility.",
      },
      {
        title: "Discover PCA & K-Means Clusters",
        outcome: "Standardized 2D/3D PCA projection & silhouette separation score",
        goal: "Standardize multivariate numeric features, project 2D/3D PCA coordinates, and validate K-Means cluster separation via silhouette score.",
      },
      {
        title: "Compare Experimental Cohorts",
        outcome: "Welch/Mann-Whitney testing with FDR volcano plot",
        goal: "Clean our biological expression CSV matrix, perform FDR-controlled differential statistical testing with a volcano plot, and generate a methods report.",
      },
    ],
  },
];

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export const CoScientistStudio: React.FC<CoScientistStudioProps> = ({
  client,
  activeProject,
  datasets,
  runs = [],
  computeTargets,
  plugins = [],
  capabilities = null,
  initialGoal,
  onInitialGoalConsumed,
  darkMode,
  onRefreshProject,
  onCreateQuickProject,
  onOpenAdvancedTab,
}) => {
  const [quickProjectTitle, setQuickProjectTitle] = useState("My Research Investigation");
  const [goalText, setGoalText] = useState("");
  const [activeStarterDomain, setActiveStarterDomain] = useState("biology");
  const [attachedFileName, setAttachedFileName] = useState<string | null>(null);
  const [planning, setPlanning] = useState(false);
  const [seedingKey, setSeedingKey] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [savingTemplate, setSavingTemplate] = useState(false);
  const [savedTemplateNotice, setSavedTemplateNotice] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [plan, setPlan] = useState<ResearchPlanResponse | null>(null);
  const [planEdited, setPlanEdited] = useState(false);
  const [execMode, setExecMode] = useState<ExecutionMode>("step_by_step");
  const execModeRef = useRef<ExecutionMode>("step_by_step");
  const [selectedComputeId, setSelectedComputeId] = useState<string>("");
  const [stepBindings, setStepBindings] = useState<Record<string, string>>({});
  const [stepParams, setStepParams] = useState<Record<string, Record<string, unknown>>>({});
  const [openParamsStepId, setOpenParamsStepId] = useState<string | null>(null);
  const [showUnderHood, setShowUnderHood] = useState(false);
  const [addPluginKey, setAddPluginKey] = useState("");
  const [relatedHubItems, setRelatedHubItems] = useState<HubWorkflowItem[]>([]);

  const [aiTrack, setAiTrack] = useState<AiTrackId>("local_deterministic");
  const [showAiTrackPanel, setShowAiTrackPanel] = useState(false);
  const [aiTracksMeta, setAiTracksMeta] = useState<AiTracksResponse | null>(null);
  const [ollamaUrl, setOllamaUrl] = useState("http://127.0.0.1:11434");
  const [byokEndpoint, setByokEndpoint] = useState("https://api.openai.com/v1/chat/completions");
  const [byokModel, setByokModel] = useState("gpt-4o-mini");
  const [byokApiKey, setByokApiKey] = useState("");
  const [confirmExternalEgress, setConfirmExternalEgress] = useState(false);

  const [executing, setExecuting] = useState(false);
  const [hasStarted, setHasStarted] = useState(false);
  const [stepStates, setStepStates] = useState<Record<string, StepExecutionState>>({});
  const [currentStepIdx, setCurrentStepIdx] = useState<number>(0);

  const producedRunIdsRef = useRef<string[]>([]);
  const cleanedVersionOverrideRef = useRef<Record<string, string>>({});

  useEffect(() => {
    if (!showAiTrackPanel || aiTracksMeta) return;
    let cancelled = false;
    void client
      .getAssistantTracks()
      .then((res) => {
        if (!cancelled) setAiTracksMeta(res);
      })
      .catch(() => {
        /* graceful offline/test fallback */
      });
    return () => {
      cancelled = true;
    };
  }, [client, showAiTrackPanel, aiTracksMeta]);

  useEffect(() => {
    if (initialGoal && activeProject) {
      setGoalText(initialGoal);
      onInitialGoalConsumed?.();
      void draftPlanFromGoal(initialGoal);
    }
  }, [initialGoal, activeProject?.id]);

  const pluginsByKey = useMemo(() => {
    const map: Record<string, PluginItem> = {};
    for (const p of plugins) map[p.key] = p;
    return map;
  }, [plugins]);

  const recentSucceededRuns = useMemo(
    () => runs.filter((r) => r.status === "succeeded").slice(0, 3),
    [runs]
  );

  // Fetch related community pipelines across Zenodo / nf-core / WorkflowHub / bio.tools
  useEffect(() => {
    if (!plan) {
      setRelatedHubItems([]);
      return;
    }
    let cancelled = false;
    const starterTab = DOMAIN_STARTER_TABS.find((t) =>
      plan.domain_focus.toLowerCase().includes(t.id === "datascience" ? "data science" : t.id)
    );
    void client
      .searchWorkflowHub({
        q: plan.title.split(" ").slice(0, 3).join(" "),
        source: "all",
        domain: starterTab?.domainKey || "all",
        limit: 5,
      })
      .then((res) => {
        if (!cancelled) {
          setRelatedHubItems(res.results.filter((r) => r.source !== "local").slice(0, 4));
        }
      })
      .catch(() => {
        if (!cancelled) setRelatedHubItems([]);
      });
    return () => {
      cancelled = true;
    };
  }, [client, plan?.title, plan?.domain_focus]);

  const switchMode = (mode: ExecutionMode) => {
    execModeRef.current = mode;
    setExecMode(mode);
  };

  const compatibleDatasetsFor = (formats: string[]) => {
    if (!formats.length) return datasets;
    const set = new Set(formats.map((f) => f.toLowerCase()));
    return datasets.filter((d) => set.has(d.scientific_format.toLowerCase()));
  };

  const hydratePlanState = (generated: ResearchPlanResponse) => {
    const initialBindings: Record<string, string> = {};
    const initialParams: Record<string, Record<string, unknown>> = {};
    const initialStates: Record<string, StepExecutionState> = {};
    for (const st of generated.steps) {
      if (st.matched_dataset_id) {
        initialBindings[st.step_id] = st.matched_dataset_id;
      } else if (st.accepted_formats.length > 0) {
        const matched = datasets.find((d) =>
          st.accepted_formats.includes(d.scientific_format.toLowerCase())
        );
        if (matched) initialBindings[st.step_id] = matched.id;
      }
      initialParams[st.step_id] = { ...st.default_parameters };
      initialStates[st.step_id] = { status: "pending" };
    }
    setPlan(generated);
    setPlanEdited(false);
    setStepBindings(initialBindings);
    setStepParams(initialParams);
    setStepStates(initialStates);
    setHasStarted(false);
    setCurrentStepIdx(0);
    producedRunIdsRef.current = [];
    cleanedVersionOverrideRef.current = {};
  };

  const buildTrackPayload = () => {
    if (aiTrack === "local_ollama") {
      return {
        provider: aiTrack,
        ollama_url: ollamaUrl.trim() || "http://127.0.0.1:11434",
        model_name: byokModel.trim() || "qwen2.5-coder:3b",
      };
    }
    if (aiTrack === "byok_external") {
      return {
        provider: aiTrack,
        confirm_external_egress: confirmExternalEgress,
        external_endpoint: byokEndpoint.trim(),
        external_api_key: byokApiKey.trim(),
        model_name: byokModel.trim(),
      };
    }
    if (aiTrack === "platform_collab_api") {
      return {
        provider: aiTrack,
        confirm_external_egress: confirmExternalEgress,
      };
    }
    return { provider: "local_deterministic" as AiTrackId };
  };

  const draftPlanFromGoal = async (rawGoal: string) => {
    if (!activeProject || !rawGoal.trim()) return;
    setErrorMsg(null);
    setPlanning(true);
    try {
      const generated = await client.generateResearchPlan(activeProject.id, {
        goal: rawGoal.trim(),
        compute_target_id: selectedComputeId || null,
        ...buildTrackPayload(),
      });
      hydratePlanState(generated);
      if (aiTrack === "platform_collab_api") {
        setAiTracksMeta(null);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not prepare research plan.");
    } finally {
      setPlanning(false);
    }
  };

  const handleUploadInline = async (e: React.ChangeEvent<HTMLInputElement>, bindStepId?: string) => {
    const file = e.target.files?.[0];
    if (!file || !activeProject) return;
    setErrorMsg(null);
    setUploading(true);
    try {
      const up = await client.uploadDataset(activeProject.id, file, `Uploaded in Co-Scientist: ${file.name}`);
      setAttachedFileName(up.name);
      await onRefreshProject();
      if (bindStepId) {
        setStepBindings((prev) => ({ ...prev, [bindStepId]: up.dataset_id }));
      } else if (plan) {
        setStepBindings((prev) => {
          const next = { ...prev };
          for (const st of plan.steps) {
            if (!next[st.step_id] && st.accepted_formats.includes(up.scientific_format.toLowerCase())) {
              next[st.step_id] = up.dataset_id;
            }
          }
          return next;
        });
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not read or upload that file.");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleSeedSampleAndBind = async (sampleKey: string): Promise<Record<string, string> | null> => {
    if (!activeProject || !plan) return null;
    setErrorMsg(null);
    setSeedingKey(sampleKey);
    try {
      const res = await client.seedSampleDataset(activeProject.id, sampleKey);
      await onRefreshProject();
      const updatedBindings = { ...stepBindings };
      for (const st of plan.steps) {
        if (!updatedBindings[st.step_id] && st.accepted_formats.includes(res.scientific_format.toLowerCase())) {
          updatedBindings[st.step_id] = res.dataset_id;
        }
      }
      setStepBindings(updatedBindings);
      return updatedBindings;
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load demo dataset.");
      return null;
    } finally {
      setSeedingKey(null);
    }
  };

  const movePlanStep = (idx: number, delta: -1 | 1) => {
    if (!plan || executing) return;
    const target = idx + delta;
    if (target < 0 || target >= plan.steps.length) return;
    const nextSteps = [...plan.steps];
    const [moved] = nextSteps.splice(idx, 1);
    nextSteps.splice(target, 0, moved);
    setPlanEdited(true);
    setPlan({ ...plan, steps: nextSteps.map((s, i) => ({ ...s, step_number: i + 1 })) });
  };

  const removePlanStep = (idx: number) => {
    if (!plan || executing || plan.steps.length <= 1) return;
    setPlanEdited(true);
    setPlan({
      ...plan,
      steps: plan.steps.filter((_, i) => i !== idx).map((s, i) => ({ ...s, step_number: i + 1 })),
    });
  };

  const addToolStepToPlan = () => {
    if (!plan || executing) return;
    const key = addPluginKey || plugins[0]?.key || "";
    const plugin = pluginsByKey[key];
    if (!plugin) return;
    const stepId = `custom-${plugin.key.replace(".", "-")}-${Date.now()}`;
    const defaults: Record<string, unknown> = {};
    for (const [k, prop] of Object.entries(plugin.parameters_schema?.properties ?? {})) {
      if (prop.default !== undefined) defaults[k] = prop.default;
    }
    const accFormats = plugin.inputs[0]?.formats.map((f) => f.toLowerCase()) ?? [];
    const matched = datasets.find((d) => accFormats.includes(d.scientific_format.toLowerCase()));
    const newStep: ResearchPlanStep = {
      step_number: plan.steps.length + 1,
      step_id: stepId,
      action_type: "workflow_run",
      title: plugin.name,
      description: plugin.description,
      domain_label: plugin.domain,
      plugin_key: plugin.key,
      plugin_version: plugin.version,
      validation_level: plugin.validation_level,
      adapter_key: plugin.adapter,
      input_name: plugin.inputs[0]?.name ?? null,
      accepted_formats: accFormats,
      sample_key: null,
      matched_dataset_id: matched?.id ?? null,
      matched_dataset_version_id: matched?.latest_version_id ?? null,
      matched_dataset_name: matched?.name ?? null,
      default_parameters: defaults,
      parameters_schema: plugin.parameters_schema,
    };
    setPlanEdited(true);
    setPlan({ ...plan, steps: [...plan.steps, newStep] });
    setStepParams((prev) => ({ ...prev, [stepId]: defaults }));
    setStepStates((prev) => ({ ...prev, [stepId]: { status: "pending" } }));
    if (matched) setStepBindings((prev) => ({ ...prev, [stepId]: matched.id }));
  };

  const missingInputSteps = useMemo(() => {
    if (!plan) return [];
    return plan.steps.filter(
      (st) =>
        (st.action_type === "workflow_run" || st.action_type === "dataset_clean") &&
        !stepBindings[st.step_id]
    );
  }, [plan, stepBindings]);

  const completedStepsCount = useMemo(() => {
    if (!plan) return 0;
    return plan.steps.filter((s) => stepStates[s.step_id]?.status === "succeeded").length;
  }, [plan, stepStates]);

  const executeSingleStep = async (
    step: ResearchPlanStep,
    bindingsOverride?: Record<string, string>
  ): Promise<boolean> => {
    if (!activeProject) return false;
    const activeBindings = bindingsOverride ?? stepBindings;
    setStepStates((prev) => ({
      ...prev,
      [step.step_id]: { status: "running", note: "Running analysis..." },
    }));

    try {
      if (step.action_type === "dataset_clean") {
        const dsId = activeBindings[step.step_id];
        if (!dsId) throw new Error("Attach a table file before cleaning.");
        const cleaned = await client.cleanDataset(dsId, {
          trim_strings: Boolean(stepParams[step.step_id]?.trim_strings ?? true),
          drop_duplicate_rows: Boolean(stepParams[step.step_id]?.drop_duplicate_rows ?? true),
          fill_numeric_median: Boolean(stepParams[step.step_id]?.fill_numeric_median ?? true),
        });
        cleanedVersionOverrideRef.current[dsId] = cleaned.dataset_version_id;
        await onRefreshProject();
        setStepStates((prev) => ({
          ...prev,
          [step.step_id]: {
            status: "succeeded",
            note: `Cleaned table (version ${cleaned.version_num}, ${cleaned.rows_after} rows).`,
          },
        }));
        return true;
      }

      if (step.action_type === "workflow_run") {
        if (!step.plugin_key || !step.input_name) throw new Error("Missing analysis engine.");
        const dsId = activeBindings[step.step_id];
        const dsObj = datasets.find((d) => d.id === dsId);
        let versionId =
          cleanedVersionOverrideRef.current[dsId] ||
          dsObj?.latest_version_id ||
          step.matched_dataset_version_id;

        if (!versionId && dsId) {
          const freshDatasets = await client.listDatasets(activeProject.id);
          versionId = freshDatasets.find((d) => d.id === dsId)?.latest_version_id ?? null;
        }
        if (!versionId) throw new Error("Please attach a file or click Try with Demo Data.");

        const queued = await client.createRun(
          activeProject.id,
          step.plugin_key,
          step.plugin_version || "",
          { [step.input_name]: versionId },
          stepParams[step.step_id] || step.default_parameters,
          selectedComputeId || undefined
        );

        let latestRun = queued;
        const deadline = Date.now() + 90_000;
        while (Date.now() < deadline && (latestRun.status === "queued" || latestRun.status === "running")) {
          await sleep(900);
          latestRun = await client.getRunDetail(queued.id);
        }

        if (latestRun.status !== "succeeded") {
          throw new Error(latestRun.error_summary || `Step finished with status '${latestRun.status}'.`);
        }

        const artifacts = await client.getRunArtifacts(latestRun.id);
        producedRunIdsRef.current = [...producedRunIdsRef.current, latestRun.id];
        await onRefreshProject();
        setStepStates((prev) => ({
          ...prev,
          [step.step_id]: {
            status: "succeeded",
            note: `Finished in ${latestRun.wall_time_ms ?? 0} ms.`,
            run: latestRun,
            artifacts,
          },
        }));
        return true;
      }

      if (step.action_type === "compile_report") {
        const runIds = producedRunIdsRef.current;
        if (!runIds.length) throw new Error("No completed steps available to include in report.");
        const report = await client.createReport(
          activeProject.id,
          `${plan?.title || "Research Report"}`,
          runIds,
          [{ title: "Research Question", body: plan?.goal || goalText }]
        );
        await onRefreshProject();
        setStepStates((prev) => ({
          ...prev,
          [step.step_id]: {
            status: "succeeded",
            note: "Report ready to download (PDF, Word, HTML, Excel).",
            reportId: report.id,
          },
        }));
        return true;
      }

      const trackArgs = buildTrackPayload();
      const audit = await client.runAssistantAudit(activeProject.id, {
        mode: "reproducibility_audit",
        ...trackArgs,
        run_ids: producedRunIdsRef.current,
        question: "Verify data integrity and reproducibility.",
      });
      setStepStates((prev) => ({
        ...prev,
        [step.step_id]: {
          status: "succeeded",
          note: `Reproducibility verified (${audit.evidence_refs.length} linked results).`,
          audit,
        },
      }));
      return true;
    } catch (err) {
      setStepStates((prev) => ({
        ...prev,
        [step.step_id]: {
          status: "failed",
          note: err instanceof Error ? err.message : "Step failed.",
        },
      }));
      return false;
    }
  };

  const runFromIndex = async (startIdx: number, bindingsOverride?: Record<string, string>) => {
    if (!plan) return;
    setErrorMsg(null);
    setHasStarted(true);
    setExecuting(true);
    try {
      let idx = startIdx;
      while (idx < plan.steps.length) {
        setCurrentStepIdx(idx);
        const step = plan.steps[idx];
        const ok = await executeSingleStep(step, bindingsOverride);
        if (!ok) break;
        idx += 1;
        setCurrentStepIdx(idx);
        if (idx < plan.steps.length && execModeRef.current === "step_by_step") {
          const nextStep = plan.steps[idx];
          setStepStates((prev) => ({
            ...prev,
            [nextStep.step_id]: {
              status: "waiting_confirmation",
              note: "Ready when you are — review the results above, then click Continue.",
            },
          }));
          break;
        }
      }
    } finally {
      setExecuting(false);
    }
  };

  const handleTryDemoAndRun = async () => {
    if (!plan) return;
    const bindings = await handleSeedSampleAndBind(plan.recommended_sample_key);
    if (bindings) {
      await runFromIndex(0, bindings);
    }
  };

  const handleSavePlanAsWorkflow = async () => {
    if (!activeProject || !plan) return;
    const runStep = plan.steps.find((s) => s.action_type === "workflow_run" && s.plugin_key);
    if (!runStep?.plugin_key) return;
    setSavingTemplate(true);
    setSavedTemplateNotice(null);
    setErrorMsg(null);
    try {
      const stepsPayload = plan.steps.map((s) => ({
        step_number: s.step_number,
        step_id: s.step_id,
        title: s.title,
        action_type: s.action_type,
        plugin_key: s.plugin_key,
        operation: s.action_type.toUpperCase(),
        description: s.description,
        editable_params: stepParams[s.step_id] || s.default_parameters || {},
      }));
      const saved = await client.createWorkflowTemplate(
        activeProject.id,
        plan.title,
        runStep.plugin_key,
        runStep.plugin_version || "1.0.0",
        stepParams[runStep.step_id] || runStep.default_parameters || {},
        stepsPayload
      );
      await onRefreshProject();
      setSavedTemplateNotice(`Saved "${saved.name}" (v${saved.version_num}) to My Saved workflows.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not save workflow template.");
    } finally {
      setSavingTemplate(false);
    }
  };

  const activeStarterTab =
    DOMAIN_STARTER_TABS.find((t) => t.id === activeStarterDomain) || DOMAIN_STARTER_TABS[0];

  const primaryValidationLevel = useMemo(() => {
    if (!plan) return 3;
    const runStep = plan.steps.find((s) => s.validation_level);
    return runStep?.validation_level || 3;
  }, [plan]);

  if (!activeProject) {
    return (
      <div className="max-w-2xl mx-auto my-12 p-8 rounded-2xl sci-surface sci-hero-backdrop sci-reveal space-y-5">
        <div className="inline-flex items-center gap-2 text-xs font-semibold px-3 py-1 rounded-full sci-badge-accent">
          <Sparkles className="w-3.5 h-3.5" />
          <span>AI Co-Scientist</span>
        </div>
        <h1 className="font-serif-display text-3xl leading-tight">Start a new scientific investigation</h1>
        <p className="text-sm text-[var(--ink-secondary)] leading-relaxed">
          Ask any research question across Biology, Chemistry, Physics, Materials Science, or Data Science. We turn it
          into clear steps you can inspect, edit, and run reproducibly.
        </p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const slug =
              (quickProjectTitle.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") ||
                "investigation") +
              `-${Date.now().toString(36).slice(-4)}`;
            void onCreateQuickProject(quickProjectTitle.trim() || "My Research Investigation", slug);
          }}
          className="flex flex-wrap gap-3 pt-1"
        >
          <input
            className="flex-1 min-w-[240px] px-4 py-2.5 rounded-xl sci-input text-sm"
            value={quickProjectTitle}
            onChange={(e) => setQuickProjectTitle(e.target.value)}
            placeholder="Name your investigation"
            required
          />
          <button type="submit" className="px-5 py-2.5 rounded-xl sci-btn-primary text-sm font-semibold">
            Begin Investigation
          </button>
        </form>
      </div>
    );
  }

  /* ------------------------------------------------------------------------ */
  /* Calm Centered Research Partner Landing View (All 5 Domains Front & Center)*/
  /* ------------------------------------------------------------------------ */
  if (!plan) {
    return (
      <div className="w-full max-w-4xl mx-auto px-4 sm:px-6 py-8 sm:py-10 space-y-6">
        <section className="p-6 sm:p-8 rounded-2xl sci-surface sci-hero-backdrop sci-reveal space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1 rounded-full sci-badge-accent">
              <Sparkles className="w-3.5 h-3.5" />
              AI Co-Scientist · {activeProject.title}
            </span>
            {datasets.length > 0 && (
              <button
                type="button"
                onClick={() => onOpenAdvancedTab("datasets")}
                className="text-xs px-3 py-1 rounded-full sci-badge-verified font-medium"
              >
                {datasets.length} data file{datasets.length === 1 ? "" : "s"} in project
              </button>
            )}
          </div>

          <div className="space-y-1.5">
            <h1 className="font-serif-display text-3xl sm:text-4xl leading-tight">
              What scientific question are you investigating?
            </h1>
            <p className="text-sm text-[var(--ink-secondary)] leading-relaxed max-w-[64ch]">
              Describe your experiment in plain language or attach a file. We build a verified step-by-step protocol and
              never execute anything without your approval.
            </p>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void draftPlanFromGoal(goalText);
            }}
            className="space-y-3"
          >
            <textarea
              rows={3}
              className="w-full p-4 rounded-xl sci-input text-sm leading-relaxed"
              value={goalText}
              onChange={(e) => setGoalText(e.target.value)}
              placeholder="e.g., Fit our DFT crystal volume-energy curve to Birch-Murnaghan EOS, or audit VCF variants and enriched pathways..."
              required
            />
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <label className="px-3.5 py-2 rounded-xl sci-btn-secondary text-xs font-medium cursor-pointer inline-flex items-center gap-1.5">
                  <Upload className="w-3.5 h-3.5" />
                  {uploading ? "Uploading File..." : "Attach Data File (Optional)"}
                  <input type="file" className="hidden" onChange={(e) => void handleUploadInline(e)} />
                </label>
                <button
                  type="button"
                  onClick={() => setShowAiTrackPanel((v) => !v)}
                  className="px-3 py-2 rounded-xl sci-btn-secondary text-xs font-medium inline-flex items-center gap-1.5"
                >
                  <SlidersHorizontal className="w-3.5 h-3.5 text-[var(--accent-primary)]" />
                  <span>
                    AI Track:{" "}
                    {aiTrack === "local_deterministic"
                      ? "0-Token Local ($0)"
                      : aiTrack === "local_ollama"
                        ? "Local Ollama"
                        : aiTrack === "byok_external"
                          ? "BYOK Key"
                          : "Collab API"}
                  </span>
                </button>
                {attachedFileName && (
                  <span className="px-2.5 py-1 rounded-full sci-badge-verified text-xs inline-flex items-center gap-1">
                    <Paperclip className="w-3 h-3" />
                    {attachedFileName}
                  </span>
                )}
              </div>
              <button
                type="submit"
                disabled={planning || !goalText.trim()}
                className="px-5 py-2.5 rounded-xl sci-btn-primary text-sm font-semibold inline-flex items-center gap-2 disabled:opacity-50"
              >
                {planning ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
                {planning ? "Preparing Plan..." : "Design Research Plan"}
              </button>
            </div>

            {showAiTrackPanel && (
              <div className="p-4 rounded-xl sci-subtle space-y-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-semibold text-[var(--ink-primary)]">
                    Dual AI Track & Token Efficiency Router
                  </div>
                  {aiTracksMeta && (
                    <span className="font-mono-data text-[11px] text-[var(--ink-muted)]">
                      Graph: {aiTracksMeta.capability_graph.nodes} nodes ·{" "}
                      {aiTracksMeta.capability_graph.edges} edges · Cache hits: {aiTracksMeta.prompt_cache.hits}
                    </span>
                  )}
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
                  {[
                    {
                      id: "local_deterministic" as AiTrackId,
                      title: "Zero-Token Local",
                      sub: "0 tokens · $0.00 · Graph Route",
                      enabled: true,
                    },
                    {
                      id: "local_ollama" as AiTrackId,
                      title: "Local Ollama",
                      sub: "<550 in / 280 out · $0 cloud",
                      enabled: true,
                    },
                    {
                      id: "byok_external" as AiTrackId,
                      title: "Bring Your Own Key",
                      sub: "In-memory key · $0 platform bill",
                      enabled: true,
                    },
                    {
                      id: "platform_collab_api" as AiTrackId,
                      title: "Platform Collab API",
                      sub: aiTracksMeta?.collab_track.configured
                        ? `${aiTracksMeta.collab_track.remaining_tokens.toLocaleString()} tokens left`
                        : "Server key not configured",
                      enabled: capabilities ? capabilities.features.platform_collab_api : true,
                    },
                  ]
                    .filter((opt) => opt.enabled)
                    .map((opt) => (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => setAiTrack(opt.id)}
                        className={`p-2.5 rounded-xl text-left transition ${
                          aiTrack === opt.id ? "sci-btn-primary" : "sci-btn-secondary"
                        }`}
                      >
                        <div className="font-semibold text-xs">{opt.title}</div>
                        <div className="text-[11px] opacity-80">{opt.sub}</div>
                      </button>
                    ))}
                </div>

                {aiTrack === "local_ollama" && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    <input
                      value={ollamaUrl}
                      onChange={(e) => setOllamaUrl(e.target.value)}
                      placeholder="http://127.0.0.1:11434"
                      className="px-3 py-1.5 rounded-lg sci-input text-xs font-mono-data"
                    />
                    <input
                      value={byokModel}
                      onChange={(e) => setByokModel(e.target.value)}
                      placeholder="qwen2.5-coder:3b"
                      className="px-3 py-1.5 rounded-lg sci-input text-xs font-mono-data"
                    />
                  </div>
                )}

                {aiTrack === "byok_external" && (
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                    <input
                      value={byokEndpoint}
                      onChange={(e) => setByokEndpoint(e.target.value)}
                      placeholder="https://api.openai.com/v1/chat/completions"
                      className="px-3 py-1.5 rounded-lg sci-input text-xs font-mono-data"
                    />
                    <input
                      value={byokModel}
                      onChange={(e) => setByokModel(e.target.value)}
                      placeholder="gpt-4o-mini"
                      className="px-3 py-1.5 rounded-lg sci-input text-xs font-mono-data"
                    />
                    <input
                      type="password"
                      autoComplete="off"
                      value={byokApiKey}
                      onChange={(e) => setByokApiKey(e.target.value)}
                      placeholder="Paste API key (memory-only)"
                      className="px-3 py-1.5 rounded-lg sci-input text-xs font-mono-data"
                    />
                  </div>
                )}

                {(aiTrack === "byok_external" || aiTrack === "platform_collab_api") && (
                  <label className="flex items-center gap-2 text-[11px] text-[var(--ink-secondary)]">
                    <input
                      type="checkbox"
                      checked={confirmExternalEgress}
                      onChange={(e) => setConfirmExternalEgress(e.target.checked)}
                    />
                    <span>
                      Confirm compact minified context egress (&lt;=550 tokens; requires Settings -&gt; External AI Allowed).
                    </span>
                  </label>
                )}
              </div>
            )}
          </form>
        </section>

        {errorMsg && <div className="p-3.5 rounded-xl sci-alert-error text-xs font-medium">{errorMsg}</div>}

        {/* Interactive 5-Domain Starting Explorer */}
        <section className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              {DOMAIN_STARTER_TABS.map((dt) => (
                <button
                  key={dt.id}
                  type="button"
                  onClick={() => setActiveStarterDomain(dt.id)}
                  className={`px-3 py-1 rounded-xl text-xs font-medium transition-colors ${
                    activeStarterDomain === dt.id ? "sci-btn-primary" : "sci-btn-secondary"
                  }`}
                >
                  {dt.label}
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={() => onOpenAdvancedTab("workflows")}
              className="text-xs font-semibold text-[var(--accent-primary)] inline-flex items-center gap-1 hover:underline"
            >
              <span>Explore 60 Ready + 130,000+ Global Workflows</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {activeStarterTab.cards.map((card) => (
              <button
                key={card.title}
                type="button"
                disabled={planning}
                onClick={() => {
                  setGoalText(card.goal);
                  void draftPlanFromGoal(card.goal);
                }}
                className="text-left p-4 rounded-2xl sci-surface hover:border-[var(--accent-primary)] transition-all space-y-1.5"
              >
                <div className="text-xs font-medium text-[var(--accent-primary)]">{activeStarterTab.label}</div>
                <div className="text-sm font-semibold text-[var(--ink-primary)]">{card.title}</div>
                <p className="text-xs text-[var(--ink-muted)] leading-snug">{card.outcome}</p>
              </button>
            ))}
          </div>
        </section>

        {recentSucceededRuns.length > 0 && (
          <section className="p-4 rounded-2xl sci-surface flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-xs">
              <Activity className="w-4 h-4 text-[var(--accent-verified)]" />
              <span className="font-semibold">{recentSucceededRuns.length} completed result(s)</span>
              <span className="text-[var(--ink-muted)]">in this investigation.</span>
            </div>
            <button
              type="button"
              onClick={() => onOpenAdvancedTab("runs")}
              className="px-3 py-1.5 rounded-xl sci-btn-secondary text-xs font-medium"
            >
              Open Charts & Reports
            </button>
          </section>
        )}
      </div>
    );
  }

  /* ------------------------------------------------------------------------ */
  /* Focused 2-Column Research Dossier View (Active Plan)                     */
  /* ------------------------------------------------------------------------ */
  const dossierTier = resolveVerificationTier(undefined, primaryValidationLevel, planEdited);

  return (
    <div className="w-full min-w-0 max-w-6xl mx-auto px-4 sm:px-6 py-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={() => {
            setPlan(null);
            setErrorMsg(null);
          }}
          className="px-3 py-1.5 rounded-xl sci-btn-secondary text-xs font-medium inline-flex items-center gap-1.5"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Ask a New Question
        </button>
        <div className="flex flex-wrap items-center gap-2">
          <VerificationBadge tier={dossierTier} validationLevel={primaryValidationLevel} />
          <span className="text-xs px-2.5 py-0.5 rounded-full sci-badge-neutral font-medium">{plan.domain_focus}</span>
          {plan.token_telemetry && (
            <span
              className="text-[11px] px-2.5 py-0.5 rounded-full sci-badge-verified font-mono-data"
              title={`Saved ${plan.token_telemetry.tokens_saved_vs_naive.toLocaleString()} tokens vs naive ${plan.token_telemetry.naive_context_tokens_est.toLocaleString()}-token catalog stuffing`}
            >
              {plan.token_telemetry.total_tokens_est} tok · {plan.token_telemetry.savings_pct}% saved ·{" "}
              {plan.token_telemetry.routing_time_ms}ms Graph
              {plan.token_telemetry.cache_hit ? " · Cache Hit" : ""}
            </span>
          )}
        </div>
      </div>

      {errorMsg && <div className="p-3.5 rounded-xl sci-alert-error text-xs font-medium">{errorMsg}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start sci-reveal">
        {/* Left Main Column: Clean Connected Protocol & Results */}
        <div className="lg:col-span-8 space-y-4">
          <div className="p-6 rounded-2xl sci-surface space-y-2.5">
            <h1 className="font-serif-display text-2xl sm:text-3xl leading-snug">{plan.title}</h1>
            <p className="text-sm text-[var(--ink-secondary)] leading-relaxed">{plan.summary}</p>
            <button
              type="button"
              onClick={() => setShowUnderHood((v) => !v)}
              className="text-xs font-medium text-[var(--accent-primary)] inline-flex items-center gap-1 pt-1"
            >
              {showUnderHood ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
              Under the Hood: Reference Databases, Engines & Compute
            </button>
            {showUnderHood && (
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2 text-xs">
                <div className="p-3 rounded-xl sci-subtle space-y-1">
                  <div className="font-semibold text-[var(--ink-muted)] text-[11px]">Databases</div>
                  {plan.databases.map((db) => (
                    <div key={db.name} className="font-medium">
                      {db.name}
                    </div>
                  ))}
                </div>
                <div className="p-3 rounded-xl sci-subtle space-y-1">
                  <div className="font-semibold text-[var(--ink-muted)] text-[11px]">Engines</div>
                  {plan.tools_and_engines.map((t) => (
                    <div key={t.name} className="font-medium">
                      {t.name}
                    </div>
                  ))}
                </div>
                <div className="p-3 rounded-xl sci-subtle space-y-1.5">
                  <div className="font-semibold text-[var(--ink-muted)] text-[11px]">Compute</div>
                  <div className="font-medium">
                    {plan.compute_infrastructure.recommended_cpus} CPU ·{" "}
                    {plan.compute_infrastructure.recommended_mem_gb} GB RAM
                  </div>
                  {computeTargets.length > 0 && (
                    <select
                      className="w-full px-2 py-1 rounded-lg sci-input text-[11px]"
                      value={selectedComputeId}
                      onChange={(e) => setSelectedComputeId(e.target.value)}
                    >
                      <option value="">This Computer (Default)</option>
                      {computeTargets.map((ct) => (
                        <option key={ct.id} value={ct.id}>
                          {ct.name}
                        </option>
                      ))}
                    </select>
                  )}
                </div>
              </div>
            )}
          </div>

          <div className="sci-spine space-y-3">
            {plan.steps.map((step, idx) => {
              const stState = stepStates[step.step_id] || { status: "pending" };
              const compatDatasets = compatibleDatasetsFor(step.accepted_formats);
              const schemaProps = Object.entries(step.parameters_schema?.properties ?? {});
              const showParams = openParamsStepId === step.step_id;

              return (
                <div key={step.step_id} className="relative p-5 rounded-2xl sci-surface space-y-3">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="flex items-center gap-2.5 min-w-0 flex-1">
                      <span
                        className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-mono-data font-bold shrink-0 ${
                          stState.status === "succeeded"
                            ? "sci-badge-verified"
                            : stState.status === "running"
                              ? "sci-badge-accent"
                              : stState.status === "failed"
                                ? "sci-badge-danger"
                                : "sci-badge-neutral"
                        }`}
                      >
                        {stState.status === "running" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : idx + 1}
                      </span>
                      <div className="font-semibold text-sm text-[var(--ink-primary)]">{step.title}</div>
                    </div>

                    <div className="flex items-center gap-1 shrink-0">
                      {!hasStarted && (
                        <>
                          <button
                            type="button"
                            onClick={() => movePlanStep(idx, -1)}
                            disabled={idx === 0}
                            className="p-1.5 rounded-lg sci-btn-ghost disabled:opacity-30"
                            title="Move up"
                          >
                            <ArrowUp className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => movePlanStep(idx, 1)}
                            disabled={idx === plan.steps.length - 1}
                            className="p-1.5 rounded-lg sci-btn-ghost disabled:opacity-30"
                            title="Move down"
                          >
                            <ArrowDown className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => removePlanStep(idx)}
                            disabled={plan.steps.length <= 1}
                            className="p-1.5 rounded-lg sci-btn-ghost text-[var(--accent-danger)] disabled:opacity-30"
                            title="Remove step"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </>
                      )}
                      {schemaProps.length > 0 && (
                        <button
                          type="button"
                          onClick={() => setOpenParamsStepId(showParams ? null : step.step_id)}
                          className="px-2.5 py-1 rounded-lg sci-btn-secondary text-xs inline-flex items-center gap-1"
                        >
                          <SlidersHorizontal className="w-3 h-3" />
                          Tune Settings
                        </button>
                      )}
                    </div>
                  </div>

                  <p className="text-xs text-[var(--ink-secondary)] leading-relaxed">{step.description}</p>

                  {(step.action_type === "workflow_run" || step.action_type === "dataset_clean") && (
                    <div className="p-3 rounded-xl sci-subtle flex flex-wrap items-center justify-between gap-2 text-xs">
                      <div className="flex items-center gap-2 flex-1 min-w-[200px]">
                        <Database className="w-3.5 h-3.5 text-[var(--accent-primary)] shrink-0" />
                        <select
                          className="flex-1 px-2.5 py-1.5 rounded-lg sci-input text-xs"
                          value={stepBindings[step.step_id] || ""}
                          onChange={(e) =>
                            setStepBindings((prev) => ({ ...prev, [step.step_id]: e.target.value }))
                          }
                          disabled={executing}
                        >
                          <option value="">Attach {step.accepted_formats.join(" / ").toUpperCase()} file...</option>
                          {compatDatasets.map((d) => (
                            <option key={d.id} value={d.id}>
                              {d.name} (v{d.latest_version_num})
                            </option>
                          ))}
                        </select>
                      </div>
                      <label className="px-2.5 py-1.5 rounded-lg sci-btn-secondary text-xs cursor-pointer inline-flex items-center gap-1">
                        <Upload className="w-3 h-3" />
                        {uploading ? "Uploading..." : "Upload File"}
                        <input
                          type="file"
                          className="hidden"
                          onChange={(e) => void handleUploadInline(e, step.step_id)}
                        />
                      </label>
                    </div>
                  )}

                  {showParams && schemaProps.length > 0 && (
                    <div className="p-3 rounded-xl sci-subtle grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                      {schemaProps.map(([pKey, prop]) => {
                        const currentVal = stepParams[step.step_id]?.[pKey] ?? prop.default;
                        if (prop.type === "boolean") {
                          return (
                            <label key={pKey} className="flex items-center gap-2">
                              <input
                                type="checkbox"
                                checked={Boolean(currentVal)}
                                onChange={(e) => {
                                  setPlanEdited(true);
                                  setStepParams((prev) => ({
                                    ...prev,
                                    [step.step_id]: { ...(prev[step.step_id] || {}), [pKey]: e.target.checked },
                                  }));
                                }}
                              />
                              <span>{prop.title || pKey}</span>
                            </label>
                          );
                        }
                        if (prop.enum && prop.enum.length > 0) {
                          return (
                            <label key={pKey} className="block space-y-1">
                              <span className="font-medium">{prop.title || pKey}</span>
                              <select
                                className="w-full px-2.5 py-1 rounded-lg sci-input text-xs"
                                value={String(currentVal ?? prop.enum[0])}
                                onChange={(e) => {
                                  setPlanEdited(true);
                                  setStepParams((prev) => ({
                                    ...prev,
                                    [step.step_id]: { ...(prev[step.step_id] || {}), [pKey]: e.target.value },
                                  }));
                                }}
                              >
                                {prop.enum.map((opt) => (
                                  <option key={opt} value={opt}>
                                    {opt}
                                  </option>
                                ))}
                              </select>
                            </label>
                          );
                        }
                        const isNum = prop.type === "number" || prop.type === "integer";
                        return (
                          <label key={pKey} className="block space-y-1">
                            <span className="font-medium">{prop.title || pKey}</span>
                            <input
                              type={isNum ? "number" : "text"}
                              step={prop.type === "integer" ? 1 : "any"}
                              className="w-full px-2.5 py-1 rounded-lg sci-input text-xs font-mono-data"
                              value={currentVal === undefined || currentVal === null ? "" : String(currentVal)}
                              onChange={(e) => {
                                const raw = e.target.value;
                                const nextVal = isNum
                                  ? prop.type === "integer"
                                    ? parseInt(raw, 10) || 0
                                    : parseFloat(raw) || 0
                                  : raw;
                                setPlanEdited(true);
                                setStepParams((prev) => ({
                                  ...prev,
                                  [step.step_id]: { ...(prev[step.step_id] || {}), [pKey]: nextVal },
                                }));
                              }}
                            />
                          </label>
                        );
                      })}
                    </div>
                  )}

                  {stState.note && (
                    <div
                      className={`p-3 rounded-xl text-xs ${
                        stState.status === "failed"
                          ? "sci-alert-error"
                          : stState.status === "succeeded"
                            ? "sci-alert-success"
                            : "sci-subtle"
                      }`}
                    >
                      {stState.note}
                    </div>
                  )}

                  {stState.status === "waiting_confirmation" && !executing && (
                    <button
                      type="button"
                      onClick={() => void runFromIndex(idx)}
                      className="px-4 py-1.5 rounded-xl sci-btn-primary text-xs font-semibold inline-flex items-center gap-1.5"
                    >
                      <Play className="w-3.5 h-3.5" />
                      Approve & Run Step {idx + 1}
                    </button>
                  )}

                  {stState.run && (
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                      {Object.entries(stState.run.metrics || {}).slice(0, 8).map(([mk, mv]) => (
                        <div key={mk} className="p-2.5 rounded-xl sci-subtle">
                          <div className="text-[10px] uppercase text-[var(--ink-muted)] truncate">{mk}</div>
                          <div className="text-xs font-mono-data font-semibold truncate">
                            {typeof mv === "object" ? JSON.stringify(mv) : String(mv)}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {stState.artifacts && (
                    <div className="space-y-3">
                      {stState.artifacts.inputs
                        .filter((inp) => inp.structure_text)
                        .map((inp) => (
                          <StructureViewer
                            key={inp.filename}
                            structureText={inp.structure_text!}
                            format={inp.format}
                            filename={inp.filename}
                            darkMode={darkMode}
                          />
                        ))}
                      {stState.artifacts.outputs
                        .filter((out) => out.plotly_spec)
                        .map((out) => (
                          <React.Suspense
                            key={out.dataset_version_id}
                            fallback={<div className="text-xs text-[var(--ink-muted)]">Loading chart...</div>}
                          >
                            <PlotlyChart figure={out.plotly_spec!} darkMode={darkMode} />
                          </React.Suspense>
                        ))}
                    </div>
                  )}

                  {stState.reportId && (
                    <div className="flex flex-wrap gap-2">
                      {(["pdf", "docx", "html", "latex"] as const).map((fmt) => (
                        <button
                          key={fmt}
                          type="button"
                          onClick={() =>
                            void client.downloadBlob(
                              `/api/v1/reports/${stState.reportId}/export?format=${fmt}`,
                              `dossier-report.${fmt === "latex" ? "tex" : fmt}`
                            )
                          }
                          className="px-2.5 py-1 rounded-lg sci-btn-secondary text-xs uppercase font-medium inline-flex items-center gap-1"
                        >
                          <FileText className="w-3 h-3" />
                          Download {fmt}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {!hasStarted && plugins.length > 0 && (
            <div className="p-4 rounded-2xl sci-surface flex flex-wrap items-center gap-2">
              <select
                value={addPluginKey || plugins[0]?.key || ""}
                onChange={(e) => setAddPluginKey(e.target.value)}
                className="flex-1 min-w-[200px] px-3 py-1.5 rounded-xl sci-input text-xs"
              >
                {plugins.map((p) => (
                  <option key={p.key} value={p.key}>
                    {p.name}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={addToolStepToPlan}
                className="px-3.5 py-1.5 rounded-xl sci-btn-secondary text-xs font-medium inline-flex items-center gap-1.5"
              >
                <Plus className="w-3.5 h-3.5" />
                Add Step
              </button>
            </div>
          )}

          {/* Related Published Pipelines Across All 5 Domains */}
          {relatedHubItems.length > 0 && (
            <div className="p-4 rounded-2xl sci-surface space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 text-xs font-semibold">
                  <Globe2 className="w-4 h-4 text-[var(--accent-primary)]" />
                  <span>Related Published Workflows (DOIs & Registries)</span>
                </div>
                <button
                  type="button"
                  onClick={() => onOpenAdvancedTab("workflows")}
                  className="text-xs text-[var(--accent-primary)] hover:underline"
                >
                  Explore All 130,000+
                </button>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {relatedHubItems.map((hub) => (
                  <a
                    key={hub.id}
                    href={hub.url || "#"}
                    target="_blank"
                    rel="noreferrer"
                    className="p-2.5 rounded-xl sci-subtle hover:border-[var(--accent-primary)] flex items-start justify-between gap-2 text-xs"
                  >
                    <div className="min-w-0">
                      <div className="font-semibold truncate">{hub.name}</div>
                      <div className="text-[10px] text-[var(--ink-muted)] truncate">
                        {hub.source_label}
                        {hub.doi ? ` · DOI ${hub.doi}` : ""}
                      </div>
                    </div>
                    <ExternalLink className="w-3.5 h-3.5 shrink-0 text-[var(--ink-muted)]" />
                  </a>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right Sticky Co-Pilot Launch Rail */}
        <aside className="lg:col-span-4 lg:sticky lg:top-20 space-y-4">
          <div className="p-5 rounded-2xl sci-elevated space-y-4">
            <div className="flex items-center justify-between gap-2">
              <h3 className="font-semibold text-sm flex items-center gap-1.5">
                <ShieldCheck className="w-4 h-4 text-[var(--accent-verified)]" />
                Ready to Run
              </h3>
              <span className="text-[11px] font-mono-data text-[var(--ink-muted)]">
                {completedStepsCount}/{plan.steps.length} complete
              </span>
            </div>

            <div className="h-2 rounded-full sci-subtle overflow-hidden">
              <div
                className="h-full transition-all duration-300"
                style={{
                  width: `${Math.round((completedStepsCount / Math.max(1, plan.steps.length)) * 100)}%`,
                  backgroundColor: "var(--accent-verified)",
                }}
              />
            </div>

            <div className="space-y-1.5">
              <div className="text-[11px] font-semibold text-[var(--ink-muted)]">Execution Pace</div>
              <div className="grid grid-cols-2 gap-1.5 p-1 rounded-xl sci-subtle">
                <button
                  type="button"
                  onClick={() => switchMode("step_by_step")}
                  className={`px-2.5 py-1.5 rounded-lg text-xs font-medium inline-flex items-center justify-center gap-1 ${
                    execMode === "step_by_step" ? "sci-btn-primary" : "sci-btn-ghost"
                  }`}
                >
                  <PauseCircle className="w-3.5 h-3.5" />
                  Ask Each Step
                </button>
                <button
                  type="button"
                  onClick={() => switchMode("autonomous")}
                  className={`px-2.5 py-1.5 rounded-lg text-xs font-medium inline-flex items-center justify-center gap-1 ${
                    execMode === "autonomous" ? "sci-btn-primary" : "sci-btn-ghost"
                  }`}
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  Auto Mode
                </button>
              </div>
            </div>

            <div className="space-y-2 pt-1">
              {!hasStarted ? (
                missingInputSteps.length > 0 ? (
                  <>
                    <button
                      type="button"
                      disabled={executing || seedingKey !== null}
                      onClick={() => void handleTryDemoAndRun()}
                      className="w-full py-2.5 px-4 rounded-xl sci-btn-primary text-sm font-semibold inline-flex items-center justify-center gap-2 disabled:opacity-50"
                    >
                      <Play className="w-4 h-4" />
                      {seedingKey ? "Loading Demo & Starting..." : "Try with Demo Data & Run"}
                    </button>
                    <label className="w-full py-2 px-3 rounded-xl sci-btn-secondary text-xs font-medium cursor-pointer inline-flex items-center justify-center gap-1.5">
                      <Upload className="w-3.5 h-3.5" />
                      {uploading ? "Uploading..." : "Upload My Own File Instead"}
                      <input type="file" className="hidden" onChange={(e) => void handleUploadInline(e)} />
                    </label>
                  </>
                ) : (
                  <button
                    type="button"
                    disabled={executing}
                    onClick={() => void runFromIndex(0)}
                    className="w-full py-2.5 px-4 rounded-xl sci-btn-primary text-sm font-semibold inline-flex items-center justify-center gap-2 disabled:opacity-50"
                  >
                    <Play className="w-4 h-4" />
                    {execMode === "autonomous" ? "Run Research Plan" : "Run Step 1"}
                  </button>
                )
              ) : (
                <div className="flex gap-2">
                  {currentStepIdx < plan.steps.length && (
                    <button
                      type="button"
                      disabled={executing}
                      onClick={() => void runFromIndex(currentStepIdx)}
                      className="flex-1 py-2 px-3 rounded-xl sci-btn-primary text-xs font-semibold inline-flex items-center justify-center gap-1.5"
                    >
                      {executing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
                      {executing ? "Running..." : `Continue Step ${currentStepIdx + 1}`}
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={executing}
                    onClick={() => hydratePlanState(plan)}
                    className="py-2 px-3 rounded-xl sci-btn-secondary text-xs font-medium inline-flex items-center gap-1"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                    Reset
                  </button>
                </div>
              )}

              <button
                type="button"
                disabled={savingTemplate}
                onClick={() => void handleSavePlanAsWorkflow()}
                className="w-full py-2 px-3 rounded-xl sci-btn-secondary text-xs font-medium inline-flex items-center justify-center gap-1.5 disabled:opacity-50"
              >
                <Save className="w-3.5 h-3.5" />
                {savingTemplate ? "Saving Workflow..." : "Save Plan as Workflow"}
              </button>

              <button
                type="button"
                onClick={() => onOpenAdvancedTab("runs")}
                className="w-full py-2 px-3 rounded-xl sci-btn-secondary text-xs font-medium inline-flex items-center justify-center gap-1.5"
              >
                <CheckCircle2 className="w-3.5 h-3.5" />
                Open All Results & Charts
              </button>

              {savedTemplateNotice && (
                <div className="p-2.5 rounded-xl sci-alert-success text-[11px]">{savedTemplateNotice}</div>
              )}
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
};
