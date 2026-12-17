import React, { useEffect, useMemo, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  Database,
  Download,
  ExternalLink,
  Globe2,
  Layers,
  Loader2,
  Play,
  Plus,
  Save,
  Search,
  SlidersHorizontal,
  Sparkles,
  Trash2,
} from "lucide-react";
import type {
  ApiClient,
  ComputeTargetItem,
  DatasetItem,
  HubWorkflowItem,
  PluginItem,
  PluginParameterProp,
  WorkflowCatalogBlueprint,
  WorkflowCatalogStep,
  WorkflowRunItem,
  WorkflowTemplateItem,
} from "../../api/client";
import { resolveVerificationTier, VerificationBadge } from "../VerificationBadge";

interface StrategyWorkflowStudioProps {
  client: ApiClient;
  projectId: string;
  catalog: WorkflowCatalogBlueprint[];
  plugins: PluginItem[];
  datasets: DatasetItem[];
  templates: WorkflowTemplateItem[];
  computeTargets: ComputeTargetItem[];
  initialBlueprintRequest?: { id: string; seq: number } | null;
  initialDomainFilter?: string | null;
  onRefresh: () => Promise<void>;
  onNotice: (msg: string) => void;
  onError: (msg: string) => void;
  onRunLaunched?: (run: WorkflowRunItem) => void;
  onOpenInCoScientist?: (goal: string) => void;
}

type SourceTab = "local" | "hub" | "saved";
type HubRegistryFilter =
  | "all"
  | "github"
  | "zenodo"
  | "nf-core"
  | "biotools"
  | "openml"
  | "dockstore"
  | "workflowhub";

const DOMAIN_FILTERS = [
  { key: "all", label: "All Domains" },
  { key: "computational_biology", label: "Biology & Genomics" },
  { key: "computational_chemistry", label: "Chemistry" },
  { key: "computational_physics", label: "Physics" },
  { key: "materials_science", label: "Materials" },
  { key: "scientific_data_science", label: "Data Science" },
];

const HUB_STARTER_TOPICS: Record<string, string[]> = {
  all: ["RNA-seq", "molecular docking", "DFT crystallography", "Monte Carlo physics", "PCA clustering"],
  computational_biology: ["RNA-seq", "variant calling", "single-cell", "phylogeny"],
  computational_chemistry: ["molecular docking", "QSAR", "cheminformatics", "RDKit"],
  computational_physics: ["Monte Carlo", "spectral FFT", "ODE simulation", "quantum"],
  materials_science: ["DFT crystal", "equation of state", "diffraction", "lattice"],
  scientific_data_science: ["PCA clustering", "random forest", "scikit-learn", "dimensionality"],
};

const friendlyToolLabel = (key: string) => {
  const map: Record<string, string> = {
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
  return map[key] || key;
};

export const StrategyWorkflowStudio: React.FC<StrategyWorkflowStudioProps> = ({
  client,
  projectId,
  catalog,
  plugins,
  datasets,
  templates,
  computeTargets,
  initialBlueprintRequest,
  initialDomainFilter,
  onRefresh,
  onNotice,
  onError,
  onRunLaunched,
  onOpenInCoScientist,
}) => {
  const [sourceTab, setSourceTab] = useState<SourceTab>("local");
  const [domainFilter, setDomainFilter] = useState("all");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [searchQuery, setSearchQuery] = useState("");

  // Federated Global Catalog State (150,000+ across 7 registries & all 5 domains)
  const [hubRegistry, setHubRegistry] = useState<HubRegistryFilter>("all");
  const [hubQuery, setHubQuery] = useState("");
  const [hubLoading, setHubLoading] = useState(false);
  const [hubLoadingMore, setHubLoadingMore] = useState(false);
  const [hubPage, setHubPage] = useState(1);
  const [hubHasMore, setHubHasMore] = useState(false);
  const [hubSourceErrors, setHubSourceErrors] = useState<Record<string, string>>({});
  const [hubCountDisplay, setHubCountDisplay] = useState("150,000+");
  const [hubItems, setHubItems] = useState<HubWorkflowItem[]>([]);
  const [activeHubItem, setActiveHubItem] = useState<HubWorkflowItem | null>(null);
  const [loadedTemplateId, setLoadedTemplateId] = useState<string | null>(null);

  // Canvas & Inspector State
  const [selectedBlueprintId, setSelectedBlueprintId] = useState<string>(() => initialBlueprintRequest?.id || "");
  const [strategyTitle, setStrategyTitle] = useState("");
  const [steps, setSteps] = useState<WorkflowCatalogStep[]>([]);
  const [isModified, setIsModified] = useState(false);
  const [selectedStepIdx, setSelectedStepIdx] = useState(0);
  const [selectedInputs, setSelectedInputs] = useState<Record<string, string>>({});
  const [selectedComputeId, setSelectedComputeId] = useState("");
  const [addPluginKey, setAddPluginKey] = useState("");
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [sweepParamKey, setSweepParamKey] = useState("");
  const [sweepValuesRaw, setSweepValuesRaw] = useState("");

  useEffect(() => {
    if (initialDomainFilter) {
      setDomainFilter(initialDomainFilter);
      setSourceTab("local");
    }
  }, [initialDomainFilter]);

  useEffect(() => {
    if (initialBlueprintRequest?.id) {
      setSourceTab("local");
      setDomainFilter("all");
      setCategoryFilter("all");
      setSearchQuery("");
      setActiveHubItem(null);
      setSelectedBlueprintId(initialBlueprintRequest.id);
    }
  }, [initialBlueprintRequest?.id, initialBlueprintRequest?.seq]);

  const availableCategories = useMemo(() => {
    const cats = new Set<string>();
    for (const c of catalog) {
      if (domainFilter === "all" || c.domain === domainFilter) cats.add(c.category);
    }
    return ["all", ...Array.from(cats)];
  }, [catalog, domainFilter]);

  useEffect(() => {
    setCategoryFilter("all");
  }, [domainFilter]);

  const filteredCatalog = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return catalog.filter((item) => {
      if (domainFilter !== "all" && item.domain !== domainFilter) return false;
      if (categoryFilter !== "all" && item.category !== categoryFilter) return false;
      if (!q) return true;
      return (
        item.name.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q) ||
        item.description.toLowerCase().includes(q) ||
        item.standard_reference.toLowerCase().includes(q)
      );
    });
  }, [catalog, domainFilter, categoryFilter, searchQuery]);

  const loadHubPage = async (targetPage: number, append: boolean) => {
    if (append) {
      setHubLoadingMore(true);
    } else {
      setHubLoading(true);
    }
    try {
      const res = await client.searchWorkflowHub({
        q: hubQuery,
        source: hubRegistry,
        domain: domainFilter,
        limit: 30,
        page: targetPage,
      });
      setHubCountDisplay(res.counts.combined_display || "150,000+");
      setHubSourceErrors(res.source_errors || {});
      setHubHasMore(Boolean(res.has_more));
      setHubPage(targetPage);
      if (append) {
        setHubItems((prev) => {
          const seen = new Set(prev.map((x) => x.id));
          const merged = [...prev];
          for (const item of res.results) {
            if (!seen.has(item.id)) {
              seen.add(item.id);
              merged.push(item);
            }
          }
          return merged;
        });
      } else {
        setHubItems(res.results);
        if (sourceTab === "hub") {
          setActiveHubItem(res.results[0] ?? null);
        }
      }
    } catch (err) {
      if (sourceTab === "hub") {
        onError((err as Error).message);
      }
    } finally {
      setHubLoading(false);
      setHubLoadingMore(false);
    }
  };

  // Fetch initial counts once cleanly, and re-query when Global Catalog filters/search update
  useEffect(() => {
    let cancelled = false;
    const delay = sourceTab === "hub" ? 260 : 50;
    const timer = window.setTimeout(async () => {
      if (sourceTab !== "hub" && hubItems.length > 0) return;
      if (cancelled) return;
      await loadHubPage(1, false);
    }, delay);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [client, sourceTab, hubQuery, hubRegistry, domainFilter]);

  const activeBlueprint = useMemo(
    () => catalog.find((c) => c.id === selectedBlueprintId) ?? filteredCatalog[0] ?? catalog[0] ?? null,
    [catalog, filteredCatalog, selectedBlueprintId]
  );

  const pluginsByKey = useMemo(() => {
    const map: Record<string, PluginItem> = {};
    for (const p of plugins) map[p.key] = p;
    return map;
  }, [plugins]);

  const loadWorkflowIntoCanvas = (wf: WorkflowCatalogBlueprint | HubWorkflowItem) => {
    setStrategyTitle(wf.name);
    setSteps(
      (wf.steps || []).map((s, idx) => ({
        ...s,
        step_number: idx + 1,
        editable_params: { ...(s.editable_params || {}) },
      }))
    );
    setIsModified(false);
    setSelectedStepIdx(0);
    setSelectedInputs({});
  };

  useEffect(() => {
    if (sourceTab === "local" && activeBlueprint) {
      setActiveHubItem(null);
      setLoadedTemplateId(null);
      loadWorkflowIntoCanvas(activeBlueprint);
    }
  }, [activeBlueprint?.id, sourceTab]);

  useEffect(() => {
    if (sourceTab === "hub" && activeHubItem) {
      setLoadedTemplateId(null);
      loadWorkflowIntoCanvas(activeHubItem);
    }
  }, [activeHubItem?.id, sourceTab]);

  const activeStep = steps[selectedStepIdx] ?? steps[0] ?? null;
  const activeStepPlugin = useMemo(() => {
    if (!activeStep) return null;
    if (activeStep.plugin_key && pluginsByKey[activeStep.plugin_key]) {
      return pluginsByKey[activeStep.plugin_key];
    }
    const key = activeHubItem?.primary_plugin_key ?? activeBlueprint?.primary_plugin_key;
    if (key && pluginsByKey[key]) return pluginsByKey[key];
    return plugins[0] ?? null;
  }, [activeStep, activeHubItem, activeBlueprint, plugins, pluginsByKey]);

  const primaryRunnableStep = useMemo(
    () => steps.find((s) => s.plugin_key && pluginsByKey[s.plugin_key]) ?? activeStep,
    [steps, pluginsByKey, activeStep]
  );

  const primaryPlugin = useMemo(() => {
    if (primaryRunnableStep?.plugin_key && pluginsByKey[primaryRunnableStep.plugin_key]) {
      return pluginsByKey[primaryRunnableStep.plugin_key];
    }
    return activeStepPlugin;
  }, [primaryRunnableStep, pluginsByKey, activeStepPlugin]);

  const matchingDatasetsForPrimary = useMemo(() => {
    if (!primaryPlugin || primaryPlugin.inputs.length === 0) return datasets;
    const formats = primaryPlugin.inputs[0].formats.map((f) => f.toLowerCase());
    return datasets.filter((d) => formats.includes(d.scientific_format.toLowerCase()));
  }, [datasets, primaryPlugin]);

  useEffect(() => {
    if (!primaryPlugin || primaryPlugin.inputs.length === 0) return;
    const inpName = primaryPlugin.inputs[0].name;
    if (selectedInputs[inpName]) return;
    const formats = primaryPlugin.inputs[0].formats.map((f) => f.toLowerCase());
    const isGenericTable = formats.some((f) => f === "csv" || f === "tsv" || f === "json");
    const sampleHint = (activeBlueprint?.sample_key || activeHubItem?.sample_key || "").split("_")[0].toLowerCase();
    const preferred = isGenericTable
      ? matchingDatasetsForPrimary.find(
          (d) => sampleHint && d.name.toLowerCase().includes(sampleHint) && d.latest_version_id
        )
      : matchingDatasetsForPrimary[0];
    if (preferred?.latest_version_id) {
      setSelectedInputs((prev) => ({
        ...prev,
        [inpName]: preferred.latest_version_id!,
      }));
    }
  }, [primaryPlugin, matchingDatasetsForPrimary, selectedInputs, activeBlueprint?.sample_key, activeHubItem?.sample_key]);

  const updateStepField = (idx: number, patch: Partial<WorkflowCatalogStep>) => {
    setIsModified(true);
    setSteps((prev) => prev.map((s, i) => (i === idx ? { ...s, ...patch } : s)));
  };

  const updateStepParam = (idx: number, key: string, value: unknown) => {
    setIsModified(true);
    setSteps((prev) =>
      prev.map((s, i) =>
        i === idx ? { ...s, editable_params: { ...(s.editable_params || {}), [key]: value } } : s
      )
    );
  };

  const moveStep = (idx: number, delta: -1 | 1) => {
    const target = idx + delta;
    if (target < 0 || target >= steps.length) return;
    setIsModified(true);
    setSteps((prev) => {
      const next = [...prev];
      const [moved] = next.splice(idx, 1);
      next.splice(target, 0, moved);
      return next.map((s, i) => ({ ...s, step_number: i + 1 }));
    });
    setSelectedStepIdx(target);
  };

  const removeStep = (idx: number) => {
    if (steps.length <= 1) return;
    setIsModified(true);
    setSteps((prev) => prev.filter((_, i) => i !== idx).map((s, i) => ({ ...s, step_number: i + 1 })));
    setSelectedStepIdx((curr) => Math.max(0, curr >= idx ? curr - 1 : curr));
  };

  const handleAddCustomStep = () => {
    const p = pluginsByKey[addPluginKey || plugins[0]?.key || ""];
    if (!p) return;
    const defaults: Record<string, unknown> = {};
    for (const [k, prop] of Object.entries(p.parameters_schema?.properties ?? {})) {
      if (prop.default !== undefined) defaults[k] = prop.default;
    }
    const nextNum = steps.length + 1;
    setIsModified(true);
    setSteps((prev) => [
      ...prev,
      {
        step_number: nextNum,
        step_id: `custom-step-${Date.now()}`,
        title: friendlyToolLabel(p.key),
        action_type: "workflow_run",
        plugin_key: p.key,
        operation: p.key.toUpperCase().replace(".", "_"),
        description: p.description,
        editable_params: defaults,
      },
    ]);
    setSelectedStepIdx(nextNum - 1);
  };

  const sweepableParams = useMemo(() => {
    const props = primaryPlugin?.parameters_schema?.properties ?? {};
    return Object.entries(props).filter(
      ([, p]) => p.type === "number" || p.type === "integer" || (p.enum && p.enum.length >= 2)
    );
  }, [primaryPlugin]);

  useEffect(() => {
    if (sweepableParams.length === 0) {
      setSweepParamKey("");
      setSweepValuesRaw("");
      return;
    }
    const [k, prop] = sweepableParams[0];
    setSweepParamKey(k);
    if (prop.enum && prop.enum.length >= 2) {
      setSweepValuesRaw(prop.enum.slice(0, 3).join(", "));
    } else {
      const defNum = typeof prop.default === "number" ? prop.default : 4;
      const v1 = prop.type === "integer" ? Math.max(prop.minimum ?? 1, Math.round(defNum * 0.75)) : Number((defNum * 0.75).toFixed(2));
      const v2 = defNum;
      const v3 = prop.type === "integer" ? Math.min(prop.maximum ?? 999999, Math.round(defNum * 1.25)) : Number((defNum * 1.25).toFixed(2));
      const uniq = Array.from(new Set([v1, v2, v3]));
      setSweepValuesRaw(uniq.length >= 2 ? uniq.join(", ") : `${defNum}, ${defNum + 1}, ${defNum + 2}`);
    }
  }, [primaryPlugin?.key, sweepableParams.length]);

  const handleRunParameterSweep = async () => {
    if (!primaryPlugin || !sweepParamKey) return;
    const prop = primaryPlugin.parameters_schema?.properties?.[sweepParamKey];
    const parsedVals = sweepValuesRaw
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean)
      .slice(0, 6)
      .map((tok) => {
        if (prop?.type === "integer") return parseInt(tok, 10);
        if (prop?.type === "number") return parseFloat(tok);
        return tok;
      })
      .filter((v) => typeof v === "string" || !Number.isNaN(v as number));
    if (parsedVals.length < 2) {
      onError("Provide at least 2 valid comma-separated parameter values for a sweep.");
      return;
    }
    const sampleKey = sourceTab === "hub" ? activeHubItem?.sample_key : activeBlueprint?.sample_key;
    setBusyAction("sweep");
    try {
      let inpMap: Record<string, string> = {};
      for (const spec of primaryPlugin.inputs) {
        if (selectedInputs[spec.name]) inpMap[spec.name] = selectedInputs[spec.name];
      }
      if (Object.keys(inpMap).length === 0 && sampleKey && primaryPlugin.inputs[0]) {
        const seeded = await client.seedSampleDataset(projectId, sampleKey);
        inpMap = { [primaryPlugin.inputs[0].name]: seeded.dataset_version_id };
        setSelectedInputs(inpMap);
      }
      const defaults: Record<string, unknown> = {};
      for (const [k, p] of Object.entries(primaryPlugin.parameters_schema?.properties ?? {})) {
        if (p.default !== undefined) defaults[k] = p.default;
      }
      const baseParams = { ...defaults, ...(primaryRunnableStep?.editable_params || {}) };
      const sweepRes = await client.createRunSweep(projectId, {
        plugin_key: primaryPlugin.key,
        plugin_version: primaryPlugin.version,
        inputs: inpMap,
        base_parameters: baseParams,
        sweep_param: sweepParamKey,
        sweep_values: parsedVals,
        compute_target_id: selectedComputeId || undefined,
      });
      await onRefresh();
      onNotice(`Queued ${sweepRes.runs.length}-run parameter sweep on "${sweepParamKey}"`);
      if (sweepRes.runs[0]) onRunLaunched?.(sweepRes.runs[0]);
    } catch (err) {
      onError((err as Error).message);
    } finally {
      setBusyAction(null);
    }
  };

  const handleRunWithSampleOrCurrent = async (forceSample: boolean) => {
    if (!primaryPlugin) return;
    const defaultSampleKey = sourceTab === "hub" ? activeHubItem?.sample_key : activeBlueprint?.sample_key;
    const runnableSteps =
      sourceTab !== "hub"
        ? steps.filter((s) => s.plugin_key && pluginsByKey[s.plugin_key])
        : primaryRunnableStep
          ? [primaryRunnableStep]
          : [];
    if (runnableSteps.length === 0) return;

    setBusyAction("run");
    try {
      const launched: WorkflowRunItem[] = [];
      for (const stepItem of runnableSteps) {
        const targetPlug = (stepItem.plugin_key && pluginsByKey[stepItem.plugin_key]) || primaryPlugin;
        let inpMap: Record<string, string> = {};
        if (!forceSample) {
          for (const spec of targetPlug.inputs) {
            if (selectedInputs[spec.name]) inpMap[spec.name] = selectedInputs[spec.name];
          }
        }
        if ((forceSample || Object.keys(inpMap).length === 0) && targetPlug.inputs[0]) {
          const fallbackForFormat: Record<string, string> = {
            fasta: "fasta",
            fastq: "fasta",
            pdb: "pdb",
            mmcif: "pdb",
            vcf: "vcf",
            smiles: "smiles",
            sdf: "smiles",
            mol: "smiles",
            cif: "cif",
            json: targetPlug.key.includes("ising") ? "ising_json" : "ode_json",
            csv: targetPlug.key.includes("birch")
              ? "eos_csv"
              : targetPlug.key.includes("ora")
                ? "ora_csv"
                : targetPlug.key.includes("fft")
                  ? "signal_csv"
                  : targetPlug.key.includes("dim_reduction")
                    ? "pca_csv"
                    : targetPlug.key.includes("tabular_ml")
                      ? "ml_csv"
                      : "bio_csv",
          };
          const inferredSample =
            stepItem === primaryRunnableStep && defaultSampleKey
              ? defaultSampleKey
              : fallbackForFormat[targetPlug.inputs[0].formats[0]?.toLowerCase() || "csv"] || defaultSampleKey || "bio_csv";
          const seeded = await client.seedSampleDataset(projectId, inferredSample);
          inpMap = { [targetPlug.inputs[0].name]: seeded.dataset_version_id };
          if (stepItem === primaryRunnableStep) setSelectedInputs(inpMap);
        }
        const defaults: Record<string, unknown> = {};
        for (const [k, prop] of Object.entries(targetPlug.parameters_schema?.properties ?? {})) {
          if (prop.default !== undefined) defaults[k] = prop.default;
        }
        const paramsToUse = { ...defaults, ...(stepItem.editable_params || {}) };
        const run = await client.createRun(
          projectId,
          targetPlug.key,
          targetPlug.version,
          inpMap,
          paramsToUse,
          selectedComputeId || undefined
        );
        launched.push(run);
      }
      await onRefresh();
      onNotice(
        launched.length > 1
          ? `Started ${launched.length}-step workflow "${strategyTitle}"`
          : `Started workflow "${strategyTitle}"`
      );
      if (launched[0]) onRunLaunched?.(launched[0]);
    } catch (err) {
      onError((err as Error).message);
    } finally {
      setBusyAction(null);
    }
  };

  const handleSaveOrImport = async () => {
    if (sourceTab === "hub" && activeHubItem) {
      setBusyAction("save");
      try {
        const imported = await client.importHubWorkflow(projectId, {
          name: strategyTitle.trim() || activeHubItem.name,
          source: activeHubItem.source,
          source_id: activeHubItem.id,
          source_url: activeHubItem.url,
          descriptor_type: activeHubItem.descriptor_types?.[0] || "WORKFLOW",
          description: activeHubItem.description,
          mapped_plugin_key: activeHubItem.primary_plugin_key,
          steps_json: steps,
        });
        await onRefresh();
        handleLoadSavedTemplate(imported);
        setSourceTab("saved");
        onNotice(`Saved "${imported.name}" to My Saved workflows`);
      } catch (err) {
        onError((err as Error).message);
      } finally {
        setBusyAction(null);
      }
      return;
    }

    if (!primaryPlugin) return;
    setBusyAction("save");
    try {
      const mergedParams: Record<string, unknown> = {};
      for (const [k, prop] of Object.entries(primaryPlugin.parameters_schema?.properties ?? {})) {
        if (prop.default !== undefined) mergedParams[k] = prop.default;
      }
      Object.assign(mergedParams, primaryRunnableStep?.editable_params || {});
      const saved = await client.createWorkflowTemplate(
        projectId,
        strategyTitle.trim() || activeBlueprint?.name || friendlyToolLabel(primaryPlugin.key),
        primaryPlugin.key,
        primaryPlugin.version,
        mergedParams,
        steps
      );
      await onRefresh();
      setLoadedTemplateId(saved.id);
      onNotice(`Saved "${saved.name}" (v${saved.version_num})`);
    } catch (err) {
      onError((err as Error).message);
    } finally {
      setBusyAction(null);
    }
  };

  const handleLoadSavedTemplate = (tpl: WorkflowTemplateItem) => {
    setActiveHubItem(null);
    setLoadedTemplateId(tpl.id);
    setStrategyTitle(tpl.name);
    if (tpl.steps && tpl.steps.length > 0) {
      setSteps(tpl.steps.map((s, idx) => ({ ...s, step_number: idx + 1 })));
    } else {
      const plugin = pluginsByKey[tpl.plugin_key];
      setSteps([
        {
          step_number: 1,
          step_id: `tpl-${tpl.id}`,
          title: friendlyToolLabel(tpl.plugin_key),
          action_type: "workflow_run",
          plugin_key: tpl.plugin_key,
          operation: tpl.engine.toUpperCase(),
          description: plugin?.description ?? "Saved custom workflow parameters.",
          editable_params: { ...(tpl.default_params || {}) },
        },
      ]);
    }
    setIsModified(false);
    setSelectedStepIdx(0);
  };

  const handleExportActiveWorkflow = () => {
    if (loadedTemplateId) {
      void client.downloadBlob(
        `/api/v1/workflows/${loadedTemplateId}/export?format=yaml`,
        `workflow-${loadedTemplateId.slice(0, 8)}.yaml`
      );
      return;
    }
    const slug = (strategyTitle || "workflow").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    const lines = [
      `name: "${strategyTitle.replace(/"/g, '\\"')}"`,
      `source: "${activeHubItem?.source ?? "sciplatform_verified"}"`,
      `verification_tier: "${activeTier}"`,
      ...(activeHubItem?.doi ? [`doi: "${activeHubItem.doi}"`] : []),
      ...(activeHubItem?.url ? [`url: "${activeHubItem.url}"`] : []),
      "steps:",
      ...steps.flatMap((st) => [
        `  - step_number: ${st.step_number}`,
        `    title: "${st.title.replace(/"/g, '\\"')}"`,
        `    operation: "${st.operation}"`,
        ...(st.plugin_key ? [`    plugin_key: "${st.plugin_key}"`] : []),
      ]),
    ];
    const blob = new Blob([lines.join("\n") + "\n"], { type: "text/yaml" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${slug || "workflow"}.yaml`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const activeTier = useMemo(() => {
    if (activeHubItem) {
      return resolveVerificationTier(activeHubItem.verification_tier || "community_published", activeHubItem.validation_level, isModified);
    }
    return resolveVerificationTier(undefined, activeBlueprint?.validation_level, isModified);
  }, [activeHubItem, activeBlueprint, isModified]);

  const renderParamInput = (key: string, prop: PluginParameterProp, val: unknown, stepIdx: number) => {
    if (prop.type === "boolean") {
      return (
        <label className="flex items-center justify-between gap-3 py-1 text-xs cursor-pointer">
          <span className="font-medium text-[var(--ink-primary)]">{prop.title || key}</span>
          <input
            type="checkbox"
            checked={Boolean(val)}
            onChange={(e) => updateStepParam(stepIdx, key, e.target.checked)}
            className="h-4 w-4 accent-[var(--accent-primary)]"
          />
        </label>
      );
    }
    if (prop.enum && prop.enum.length > 0) {
      return (
        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--ink-primary)]">{prop.title || key}</span>
          <select
            className="w-full px-2.5 py-1.5 rounded-lg sci-input text-xs"
            value={String(val ?? prop.default ?? prop.enum[0])}
            onChange={(e) => updateStepParam(stepIdx, key, e.target.value)}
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
      <label className="block space-y-1 text-xs">
        <span className="font-medium text-[var(--ink-primary)]">{prop.title || key}</span>
        <input
          type={isNum ? "number" : "text"}
          step={prop.type === "integer" ? 1 : "any"}
          min={prop.minimum}
          max={prop.maximum}
          className="w-full px-2.5 py-1.5 rounded-lg sci-input text-xs font-mono-data"
          value={val === undefined || val === null ? "" : String(val)}
          onChange={(e) => {
            const raw = e.target.value;
            if (!isNum) {
              updateStepParam(stepIdx, key, raw);
            } else {
              const parsed = prop.type === "integer" ? parseInt(raw, 10) : parseFloat(raw);
              updateStepParam(stepIdx, key, Number.isNaN(parsed) ? 0 : parsed);
            }
          }}
        />
      </label>
    );
  };

  const starterTopics = HUB_STARTER_TOPICS[domainFilter] || HUB_STARTER_TOPICS.all;

  return (
    <div className="h-full flex flex-col overflow-hidden gap-2.5">
      {/* Unified Domain + Source Control Bar */}
      <div className="shrink-0 px-3.5 py-2.5 rounded-2xl sci-surface flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl p-0.5 sci-subtle">
            <button
              type="button"
              onClick={() => setSourceTab("local")}
              className={`px-3 py-1 rounded-lg text-xs font-semibold inline-flex items-center gap-1.5 ${
                sourceTab === "local" ? "sci-btn-primary" : "sci-btn-ghost"
              }`}
            >
              <Layers className="w-3.5 h-3.5" />
              Ready to Run ({catalog.length})
            </button>
            <button
              type="button"
              onClick={() => setSourceTab("hub")}
              className={`px-3 py-1 rounded-lg text-xs font-semibold inline-flex items-center gap-1.5 ${
                sourceTab === "hub" ? "sci-btn-primary" : "sci-btn-ghost"
              }`}
            >
              <Globe2 className="w-3.5 h-3.5" />
              Global Catalog ({hubCountDisplay})
            </button>
            <button
              type="button"
              onClick={() => setSourceTab("saved")}
              className={`px-3 py-1 rounded-lg text-xs font-semibold inline-flex items-center gap-1.5 ${
                sourceTab === "saved" ? "sci-btn-primary" : "sci-btn-ghost"
              }`}
            >
              My Saved ({templates.length})
            </button>
          </div>

          {sourceTab !== "saved" && (
            <div className="flex flex-wrap items-center gap-1 pl-1 border-l border-[var(--border-subtle)]">
              {DOMAIN_FILTERS.map((df) => (
                <button
                  key={df.key}
                  type="button"
                  onClick={() => setDomainFilter(df.key)}
                  className={`px-2 py-1 rounded-lg text-[11px] font-medium transition-colors ${
                    domainFilter === df.key ? "sci-badge-accent font-semibold" : "sci-btn-ghost"
                  }`}
                >
                  {df.label}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {sourceTab === "hub" && activeHubItem?.url && (
            <a
              href={activeHubItem.url}
              target="_blank"
              rel="noreferrer"
              className="px-3 py-1.5 rounded-xl text-xs font-medium sci-btn-secondary inline-flex items-center gap-1.5"
            >
              <ExternalLink className="w-3.5 h-3.5" />
              Official Source
            </a>
          )}
          <button
            type="button"
            onClick={handleExportActiveWorkflow}
            className="px-3 py-1.5 rounded-xl text-xs font-medium sci-btn-secondary inline-flex items-center gap-1.5"
          >
            <Download className="w-3.5 h-3.5" />
            Export YAML
          </button>
          {onOpenInCoScientist && (
            <button
              type="button"
              onClick={() =>
                onOpenInCoScientist(
                  `Design and execute "${strategyTitle}": ${activeStep?.description || activeBlueprint?.description || activeHubItem?.description || "Run reproducible scientific analysis with verification report."}`
                )
              }
              className="px-3 py-1.5 rounded-xl text-xs font-medium sci-btn-secondary inline-flex items-center gap-1.5"
            >
              <Sparkles className="w-3.5 h-3.5 text-[var(--accent-primary)]" />
              Ask Co-Scientist
            </button>
          )}
          <button
            type="button"
            onClick={() => void handleSaveOrImport()}
            disabled={busyAction !== null}
            className="px-3 py-1.5 rounded-xl text-xs font-medium sci-btn-secondary inline-flex items-center gap-1.5"
          >
            <Save className="w-3.5 h-3.5" />
            {sourceTab === "hub"
              ? busyAction === "save"
                ? "Saving..."
                : "Save to My Workflows"
              : busyAction === "save"
                ? "Saving..."
                : "Save Copy"}
          </button>
          {sourceTab === "hub" ? (
            <button
              type="button"
              onClick={() => void handleRunWithSampleOrCurrent(true)}
              disabled={busyAction !== null || !primaryPlugin}
              className="px-3.5 py-1.5 rounded-xl text-xs font-semibold sci-btn-primary inline-flex items-center gap-1.5"
            >
              <Play className="w-3.5 h-3.5" />
              {busyAction === "run" ? "Starting..." : "Run Prototype Locally"}
            </button>
          ) : (
            <>
              <button
                type="button"
                onClick={() => void handleRunWithSampleOrCurrent(true)}
                disabled={busyAction !== null || !primaryPlugin}
                className="px-3 py-1.5 rounded-xl text-xs font-medium sci-btn-secondary inline-flex items-center gap-1.5"
              >
                <Sparkles className="w-3.5 h-3.5" />
                Run with Sample
              </button>
              <button
                type="button"
                onClick={() => void handleRunWithSampleOrCurrent(false)}
                disabled={busyAction !== null || !primaryPlugin}
                className="px-3.5 py-1.5 rounded-xl text-xs font-semibold sci-btn-primary inline-flex items-center gap-1.5"
              >
                <Play className="w-3.5 h-3.5" />
                {busyAction === "run" ? "Starting..." : "Run Now"}
              </button>
            </>
          )}
        </div>
      </div>

      {/* Unified Precision Hairline 3-Pane Studio */}
      <div className="flex-1 min-h-0 sci-surface rounded-2xl overflow-hidden grid grid-cols-1 md:grid-cols-12 divide-y md:divide-y-0 md:divide-x divide-[var(--border-subtle)]">
        {/* Left Pane: Searchable Workflow Index */}
        <aside className="md:col-span-4 h-full flex flex-col overflow-hidden sci-pane">
          <div className="p-3 sci-pane-header space-y-2 shrink-0">
            <div className="relative">
              <Search className="w-3.5 h-3.5 absolute left-3 top-2.5 text-[var(--ink-muted)]" />
              <input
                type="text"
                placeholder={
                  sourceTab === "hub"
                    ? "Search 150,000+ workflows..."
                    : "Filter 60 ready-to-run workflows..."
                }
                value={sourceTab === "hub" ? hubQuery : searchQuery}
                onChange={(e) => (sourceTab === "hub" ? setHubQuery(e.target.value) : setSearchQuery(e.target.value))}
                className="w-full pl-8 pr-3 py-1.5 rounded-xl sci-input text-xs"
              />
            </div>

            {sourceTab === "local" && (
              <select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg sci-input text-[11px]"
              >
                {availableCategories.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat === "all" ? "All Sub-Disciplines" : cat}
                  </option>
                ))}
              </select>
            )}

            {sourceTab === "hub" && (
              <>
                <div className="flex flex-wrap gap-1">
                  {(
                    [
                      ["all", "All Registries"],
                      ["github", "GitHub Science"],
                      ["zenodo", "Zenodo (5 Domains)"],
                      ["nf-core", "nf-core"],
                      ["biotools", "bio.tools"],
                      ["openml", "OpenML"],
                      ["dockstore", "Dockstore"],
                      ["workflowhub", "WorkflowHub"],
                    ] as const
                  ).map(([key, label]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setHubRegistry(key)}
                      className={`px-2 py-0.5 rounded-md text-[10px] font-medium ${
                        hubRegistry === key ? "sci-btn-primary" : "sci-btn-ghost"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <div className="flex flex-wrap gap-1">
                  {starterTopics.map((topic) => (
                    <button
                      key={topic}
                      type="button"
                      onClick={() => setHubQuery(topic)}
                      className="px-2 py-0.5 rounded-full text-[10px] sci-badge-neutral hover:border-[var(--accent-primary)]"
                    >
                      {topic}
                    </button>
                  ))}
                </div>
                {Object.keys(hubSourceErrors).length > 0 && (
                  <div className="px-2 py-1 rounded-lg sci-subtle flex items-center justify-between gap-2 text-[10px] text-[var(--ink-muted)]">
                    <span className="truncate">Some registries slow — showing live + cached matches</span>
                    <button
                      type="button"
                      onClick={() => void loadHubPage(1, false)}
                      className="text-[var(--accent-primary)] font-semibold shrink-0 hover:underline"
                    >
                      Retry Live
                    </button>
                  </div>
                )}
              </>
            )}
          </div>

          <div className="flex-1 min-h-0 overflow-y-auto divide-y divide-[var(--border-subtle)]">
            {sourceTab === "local" &&
              filteredCatalog.map((item) => {
                const isSelected = activeBlueprint?.id === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setSelectedBlueprintId(item.id)}
                    className={`w-full text-left p-3 transition-colors space-y-1.5 ${
                      isSelected ? "sci-elevated" : "hover:bg-[var(--bg-subtle)]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-medium text-[var(--accent-primary)] truncate">
                        {item.category}
                      </span>
                      <VerificationBadge validationLevel={item.validation_level} compact interactive={false} />
                    </div>
                    <div className="text-xs font-semibold text-[var(--ink-primary)] leading-snug">{item.name}</div>
                    <div className="text-[11px] text-[var(--ink-muted)] line-clamp-2">{item.description}</div>
                  </button>
                );
              })}

            {sourceTab === "hub" && (
              <>
                {hubLoading && (
                  <div className="py-8 text-center text-xs text-[var(--ink-muted)] flex items-center justify-center gap-2">
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Searching global registries...
                  </div>
                )}
                {!hubLoading &&
                  hubItems.map((item) => {
                    const selected = activeHubItem?.id === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => setActiveHubItem(item)}
                        className={`w-full text-left p-3 transition-colors space-y-1.5 ${
                          selected ? "sci-elevated" : "hover:bg-[var(--bg-subtle)]"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[11px] font-medium text-[var(--accent-primary)] truncate">
                            {item.domain_label}
                          </span>
                          <VerificationBadge
                            tier={item.verification_tier || "community_published"}
                            sourceLabel={item.source_label}
                            compact
                            interactive={false}
                          />
                        </div>
                        <div className="text-xs font-semibold text-[var(--ink-primary)] leading-snug">
                          {item.name}
                        </div>
                        <div className="text-[11px] text-[var(--ink-muted)] line-clamp-2">{item.description}</div>
                      </button>
                    );
                  })}
                {!hubLoading && hubItems.length === 0 && (
                  <div className="p-6 text-center text-xs text-[var(--ink-muted)]">
                    Try another topic or select All Registries.
                  </div>
                )}
                {!hubLoading && hubItems.length > 0 && (
                  <div className="p-3 space-y-2 text-center">
                    <div className="text-[11px] text-[var(--ink-muted)]">
                      Showing {hubItems.length} workflows · Page {hubPage}
                    </div>
                    {hubHasMore && (
                      <button
                        type="button"
                        disabled={hubLoadingMore}
                        onClick={() => void loadHubPage(hubPage + 1, true)}
                        className="w-full py-1.5 px-3 rounded-xl sci-btn-secondary text-xs font-medium inline-flex items-center justify-center gap-1.5 disabled:opacity-50"
                      >
                        {hubLoadingMore && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                        {hubLoadingMore ? "Loading Page..." : "Load More Workflows"}
                      </button>
                    )}
                  </div>
                )}
              </>
            )}

            {sourceTab === "saved" && (
              <>
                {templates.map((tpl) => (
                  <div
                    key={tpl.id}
                    className="p-3 flex items-center justify-between gap-2 text-xs hover:bg-[var(--bg-subtle)]"
                  >
                    <button
                      type="button"
                      onClick={() => handleLoadSavedTemplate(tpl)}
                      className="text-left flex-1 min-w-0 space-y-0.5"
                    >
                      <div className="font-semibold truncate">{tpl.name}</div>
                      <div className="text-[11px] text-[var(--ink-muted)]">
                        {tpl.hub_source ? `Imported from ${tpl.hub_source}` : friendlyToolLabel(tpl.plugin_key)} · v
                        {tpl.version_num}
                      </div>
                    </button>
                    <button
                      type="button"
                      title="Export Workflow Definition"
                      onClick={() =>
                        void client.downloadBlob(
                          `/api/v1/workflows/${tpl.id}/export?format=yaml`,
                          `workflow-${tpl.id.slice(0, 8)}.yaml`
                        )
                      }
                      className="p-1.5 rounded-lg sci-btn-ghost"
                    >
                      <Download className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      title="Delete"
                      onClick={() =>
                        void client
                          .deleteWorkflowTemplate(projectId, tpl.id)
                          .then(() => onRefresh())
                          .catch((e: Error) => onError(e.message))
                      }
                      className="p-1.5 rounded-lg sci-btn-ghost text-[var(--accent-danger)]"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
                {templates.length === 0 && (
                  <div className="p-6 text-center text-xs text-[var(--ink-muted)]">
                    No saved workflows yet. Select any workflow and click Save Copy or Save to My Workflows.
                  </div>
                )}
              </>
            )}
          </div>
        </aside>

        {/* Center Pane: Connected Logical Protocol Canvas */}
        <section className="md:col-span-5 h-full flex flex-col overflow-hidden sci-pane">
          <div className="p-3.5 sci-pane-header shrink-0 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <VerificationBadge
                tier={activeTier}
                validationLevel={activeBlueprint?.validation_level}
                sourceLabel={activeHubItem?.source_label}
              />
              {activeHubItem?.doi && (
                <a
                  href={`https://doi.org/${activeHubItem.doi}`}
                  target="_blank"
                  rel="noreferrer"
                  className="text-[10px] font-mono-data px-2 py-0.5 rounded-full sci-badge-neutral hover:border-[var(--accent-primary)] inline-flex items-center gap-1"
                >
                  DOI: {activeHubItem.doi}
                </a>
              )}
            </div>
            <input
              type="text"
              value={strategyTitle}
              onChange={(e) => {
                setStrategyTitle(e.target.value);
                setIsModified(true);
              }}
              className="w-full px-3 py-1.5 rounded-xl sci-input text-sm font-semibold"
              placeholder="Workflow Name"
            />
          </div>

          <div className="flex-1 min-h-0 overflow-y-auto p-3.5 space-y-2.5">
            {/* Input Node */}
            {primaryPlugin && primaryPlugin.inputs.length > 0 && sourceTab !== "hub" && (
              <div className="p-2.5 rounded-xl sci-subtle flex items-center justify-between gap-2 text-xs">
                <span className="inline-flex items-center gap-1.5 font-medium text-[var(--ink-secondary)]">
                  <Database className="w-3.5 h-3.5 text-[var(--accent-primary)] shrink-0" />
                  Input Data:
                </span>
                <span className="font-mono-data text-[11px] text-[var(--ink-primary)] truncate">
                  {selectedInputs[primaryPlugin.inputs[0].name]
                    ? matchingDatasetsForPrimary.find(
                        (d) => d.latest_version_id === selectedInputs[primaryPlugin.inputs[0].name]
                      )?.name || "Attached Dataset"
                    : "Auto-load Verified Demo Sample"}
                </span>
              </div>
            )}

            {/* Connected Spine Protocol Stages */}
            <div className="sci-spine space-y-2.5">
              {steps.map((st, idx) => {
                const selected = idx === selectedStepIdx;
                return (
                  <div
                    key={st.step_id}
                    onClick={() => setSelectedStepIdx(idx)}
                    className={`relative p-3 rounded-xl border transition-all cursor-pointer space-y-1.5 ${
                      selected
                        ? "sci-elevated border-[var(--accent-primary)]"
                        : "sci-subtle hover:border-[var(--border-strong)]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0 flex-1">
                        <span className="w-6 h-6 rounded-full sci-badge-accent flex items-center justify-center text-xs font-mono-data font-bold shrink-0">
                          {idx + 1}
                        </span>
                        <input
                          type="text"
                          value={st.title}
                          onClick={(e) => e.stopPropagation()}
                          onChange={(e) => updateStepField(idx, { title: e.target.value })}
                          className="w-full bg-transparent font-semibold text-xs text-[var(--ink-primary)] focus:outline-none border-b border-transparent focus:border-[var(--accent-primary)]"
                        />
                      </div>
                      <div className="flex items-center gap-0.5 shrink-0">
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            moveStep(idx, -1);
                          }}
                          disabled={idx === 0}
                          className="p-1 rounded sci-btn-ghost disabled:opacity-30"
                          title="Move Up"
                        >
                          <ArrowUp className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            moveStep(idx, 1);
                          }}
                          disabled={idx === steps.length - 1}
                          className="p-1 rounded sci-btn-ghost disabled:opacity-30"
                          title="Move Down"
                        >
                          <ArrowDown className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            removeStep(idx);
                          }}
                          disabled={steps.length <= 1}
                          className="p-1 rounded sci-btn-ghost text-[var(--accent-danger)] disabled:opacity-30"
                          title="Remove Step"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                    <p className="text-[11px] text-[var(--ink-secondary)] leading-relaxed pl-8">{st.description}</p>
                  </div>
                );
              })}
            </div>

            {activeHubItem && activeHubItem.included_modules && activeHubItem.included_modules.length > 0 && (
              <div className="p-3 rounded-xl sci-subtle space-y-1.5">
                <div className="text-[11px] font-semibold text-[var(--ink-primary)]">
                  Included Pipeline Modules ({activeHubItem.included_modules.length})
                </div>
                <div className="flex flex-wrap gap-1">
                  {activeHubItem.included_modules.map((mod) => (
                    <span key={mod} className="px-2 py-0.5 rounded-md sci-badge-neutral text-[10px] font-mono-data">
                      {mod}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="shrink-0 p-3 border-t border-[var(--border-subtle)] flex items-center gap-2">
            <select
              value={addPluginKey || plugins[0]?.key || ""}
              onChange={(e) => setAddPluginKey(e.target.value)}
              className="flex-1 px-2.5 py-1.5 rounded-xl sci-input text-xs"
            >
              {plugins.map((p) => (
                <option key={p.key} value={p.key}>
                  {friendlyToolLabel(p.key)}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={handleAddCustomStep}
              className="px-3 py-1.5 rounded-xl sci-btn-secondary text-xs font-medium inline-flex items-center gap-1 shrink-0"
            >
              <Plus className="w-3.5 h-3.5" />
              Add Step
            </button>
          </div>
        </section>

        {/* Right Pane: Parameters & Publication Provenance Inspector */}
        <aside className="md:col-span-3 h-full overflow-y-auto p-3.5 flex flex-col gap-3 sci-pane">
          <h3 className="font-semibold text-sm">
            {sourceTab === "hub" ? "Publication & Provenance" : "Settings & Data"}
          </h3>

          {sourceTab === "hub" && activeHubItem ? (
            <div className="space-y-3 text-xs">
              <p className="text-[var(--ink-secondary)] leading-relaxed">{activeHubItem.description}</p>
              {activeHubItem.authors && activeHubItem.authors.length > 0 && (
                <div>
                  <div className="text-[11px] font-semibold text-[var(--ink-muted)]">Authors / Maintainer</div>
                  <div className="text-[var(--ink-primary)]">{activeHubItem.authors.join(", ")}</div>
                </div>
              )}
              {activeHubItem.license && (
                <div>
                  <div className="text-[11px] font-semibold text-[var(--ink-muted)]">License</div>
                  <div>{activeHubItem.license}</div>
                </div>
              )}
              {activeHubItem.nextflow_cmd && (
                <div className="p-2.5 rounded-xl sci-subtle space-y-1">
                  <div className="font-semibold text-[var(--accent-primary)]">Community Nextflow CLI</div>
                  <code className="block text-[10px] font-mono-data break-all text-[var(--ink-secondary)]">
                    {activeHubItem.nextflow_cmd}
                  </code>
                </div>
              )}
              <div className="space-y-1">
                <div className="text-[11px] font-semibold text-[var(--ink-muted)]">Sources & Archives</div>
                <div className="flex flex-wrap gap-1">
                  {activeHubItem.recommended_databases.map((db) => (
                    <span key={db} className="px-2 py-0.5 rounded-md sci-badge-neutral text-[11px]">
                      {db}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <>
              {primaryPlugin && primaryPlugin.inputs.length > 0 && (
                <div className="space-y-1.5">
                  {primaryPlugin.inputs.map((inp) => {
                    const candidates = datasets.filter((d) =>
                      inp.formats.map((f) => f.toLowerCase()).includes(d.scientific_format.toLowerCase())
                    );
                    return (
                      <label key={inp.name} className="block space-y-1 text-xs">
                        <span className="text-[11px] font-medium text-[var(--ink-secondary)]">
                          Choose File ({inp.formats.join(", ")})
                        </span>
                        <select
                          className="w-full px-2.5 py-1.5 rounded-lg sci-input text-xs"
                          value={selectedInputs[inp.name] ?? ""}
                          onChange={(e) =>
                            setSelectedInputs((prev) => ({ ...prev, [inp.name]: e.target.value }))
                          }
                        >
                          <option value="">Auto-load verified demo sample</option>
                          {candidates.map((d) =>
                            d.latest_version_id ? (
                              <option key={d.id} value={d.latest_version_id}>
                                {d.name} (v{d.latest_version_num})
                              </option>
                            ) : null
                          )}
                        </select>
                      </label>
                    );
                  })}
                </div>
              )}

              {computeTargets.length > 0 && (
                <label className="block space-y-1 text-xs">
                  <span className="font-medium text-[var(--ink-secondary)]">Where to Run</span>
                  <select
                    className="w-full px-2.5 py-1.5 rounded-lg sci-input text-xs"
                    value={selectedComputeId}
                    onChange={(e) => setSelectedComputeId(e.target.value)}
                  >
                    <option value="">This Computer (Default)</option>
                    {computeTargets.map((ct) => (
                      <option key={ct.id} value={ct.id}>
                        {ct.name} ({ct.max_cpus} CPU)
                      </option>
                    ))}
                  </select>
                </label>
              )}

              {activeStep && activeStepPlugin?.parameters_schema?.properties && (
                <div className="space-y-2.5 pt-2 border-t border-[var(--border-subtle)]">
                  <div className="text-xs font-semibold">Step {activeStep.step_number} Parameters</div>
                  {Object.entries(activeStepPlugin.parameters_schema.properties).map(([key, prop]) => (
                    <div key={key} className="space-y-0.5">
                      {renderParamInput(
                        key,
                        prop,
                        activeStep.editable_params?.[key] ?? prop.default,
                        selectedStepIdx
                      )}
                      {prop.description && (
                        <p className="text-[10px] text-[var(--ink-muted)] leading-snug">{prop.description}</p>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {sweepableParams.length > 0 && (
                <details className="pt-2 border-t border-[var(--border-subtle)] text-xs space-y-2">
                  <summary className="cursor-pointer font-semibold inline-flex items-center gap-1.5 text-[var(--accent-primary)]">
                    <SlidersHorizontal className="w-3.5 h-3.5" />
                    Parameter Sweep (Multi-Run)
                  </summary>
                  <div className="mt-2 p-2.5 rounded-xl sci-subtle space-y-2">
                    <label className="block space-y-1">
                      <span className="text-[11px] font-medium text-[var(--ink-secondary)]">Sweep Parameter</span>
                      <select
                        value={sweepParamKey}
                        onChange={(e) => setSweepParamKey(e.target.value)}
                        className="w-full px-2 py-1 rounded-lg sci-input text-xs"
                      >
                        {sweepableParams.map(([k, p]) => (
                          <option key={k} value={k}>
                            {p.title || k}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="block space-y-1">
                      <span className="text-[11px] font-medium text-[var(--ink-secondary)]">
                        Values (comma-separated, 2–6 runs)
                      </span>
                      <input
                        type="text"
                        value={sweepValuesRaw}
                        onChange={(e) => setSweepValuesRaw(e.target.value)}
                        placeholder="e.g., 3, 4, 5"
                        className="w-full px-2 py-1 rounded-lg sci-input text-xs font-mono-data"
                      />
                    </label>
                    <button
                      type="button"
                      disabled={busyAction !== null}
                      onClick={() => void handleRunParameterSweep()}
                      className="w-full py-1.5 px-3 rounded-xl sci-btn-secondary text-xs font-semibold inline-flex items-center justify-center gap-1.5"
                    >
                      <Play className="w-3 h-3" />
                      {busyAction === "sweep" ? "Launching Sweep..." : "Run Sweep"}
                    </button>
                  </div>
                </details>
              )}
            </>
          )}

          {primaryPlugin && (
            <details className="mt-auto pt-2 border-t border-[var(--border-subtle)] text-[11px] text-[var(--ink-muted)]">
              <summary className="cursor-pointer font-medium">Technical Details</summary>
              <div className="mt-1.5 space-y-0.5 font-mono-data text-[10px]">
                <div>Engine: {primaryPlugin.key}</div>
                <div>Version: {primaryPlugin.version}</div>
                <div>Adapter: {primaryPlugin.adapter}</div>
                <div>Validation: Level {primaryPlugin.validation_level}</div>
                <div>License: {primaryPlugin.license}</div>
              </div>
            </details>
          )}
        </aside>
      </div>
    </div>
  );
};
