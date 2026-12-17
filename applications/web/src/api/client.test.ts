import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiClient } from "./client";

describe("ApiClient", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("attaches bearer Authorization header and parses JSON response", async () => {
    const mockFetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ version: "2.0.0", http_requests_total: 12 }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );
    vi.stubGlobal("fetch", mockFetch);

    const client = new ApiClient("jwt-test-token");
    const telemetry = await client.getSystemTelemetry();

    expect(telemetry.version).toBe("2.0.0");
    expect(telemetry.http_requests_total).toBe(12);
    const [, init] = mockFetch.mock.calls[0] as [string, RequestInit];
    const hdrs = new Headers(init.headers);
    expect(hdrs.get("Authorization")).toBe("Bearer jwt-test-token");
  });

  it("extracts RFC 9457 ProblemDetails detail message on HTTP error", async () => {
    const mockFetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ title: "Quota Exceeded", detail: "Monthly quota exceeded." }), {
        status: 429,
        headers: { "Content-Type": "application/problem+json" },
      })
    );
    vi.stubGlobal("fetch", mockFetch);

    const client = new ApiClient("jwt-test-token");
    await expect(client.cleanDataset("ds-1", { drop_null_rows: true })).rejects.toThrow("Monthly quota exceeded.");
  });

  it("handles 204 No Content cleanly on delete methods and forwards query params", async () => {
    const mockFetch = vi
      .fn()
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            dataset_id: "ds-1",
            name: "sample.csv",
            scientific_format: "csv",
            version_num: 2,
            sha256: "abc",
            summary_stats: {},
            preview: "a,b\n1,2",
          }),
          { status: 200 }
        )
      );
    vi.stubGlobal("fetch", mockFetch);

    const client = new ApiClient("jwt-test-token");
    await client.deleteWorkspaceItem("proj-1", "item-9");
    const preview = await client.previewDataset("ds-1", 2);

    expect(mockFetch.mock.calls[0][0]).toBe("/api/v1/projects/proj-1/items/item-9");
    expect(mockFetch.mock.calls[1][0]).toBe("/api/v1/datasets/ds-1/preview?version_num=2");
    expect(preview.version_num).toBe(2);
  });

  it("calls Co-Scientist plan and seed-sample endpoints cleanly", async () => {
    const mockFetch = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            goal: "Inspect PDB structure",
            title: "Structure QC",
            domain_focus: "Structural Biology",
            summary: "Prepared plan",
            methodology_rationale: "Uses gemmi",
            provider_used: "local_deterministic",
            egress_occurred: false,
            requires_human_confirmation: true,
            supported_execution_modes: ["step_by_step", "autonomous"],
            recommended_sample_key: "pdb",
            databases: [],
            tools_and_engines: [],
            compute_infrastructure: {
              recommended_cpus: 1,
              recommended_mem_gb: 1,
              runtime: "local",
              selected_compute_target_id: null,
              registered_targets: [],
              integration_note: "ok",
            },
            steps: [],
          }),
          { status: 200 }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            dataset_id: "ds-pdb",
            dataset_version_id: "dv-pdb",
            version_num: 1,
            name: "1CRN.pdb",
            scientific_format: "pdb",
            sha256: "deadbeef",
            byte_size: 123,
          }),
          { status: 201 }
        )
      );
    vi.stubGlobal("fetch", mockFetch);

    const client = new ApiClient("jwt-test-token");
    const plan = await client.generateResearchPlan("proj-1", { goal: "Inspect PDB structure" });
    const sample = await client.seedSampleDataset("proj-1", "pdb");

    expect(plan.requires_human_confirmation).toBe(true);
    expect(sample.scientific_format).toBe("pdb");
  });

  it("queries universal workflow catalog and saves multi-step templates", async () => {
    const mockFetch = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify([
            {
              id: "wf-variant-vcf-gatk-qc",
              name: "Genomic Variant Call QC",
              domain: "computational_biology",
              domain_label: "Computational Biology",
              category: "Genomics",
              verification_status: "reference_verified",
              validation_level: 3,
              standard_reference: "VCF 4.x",
              description: "Ti/Tv & QUAL audit",
              primary_plugin_key: "compbio.variant_vcf_qc",
              sample_key: "vcf",
              accepted_formats: ["vcf"],
              recommended_databases: ["dbSNP"],
              default_params: { min_qual: 20 },
              steps: [],
            },
          ]),
          { status: 200 }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: "tpl-1",
            project_id: "proj-1",
            name: "Custom Multi-Step VCF",
            engine: "local_subprocess",
            plugin_key: "compbio.variant_vcf_qc",
            plugin_version: "1.0.0",
            default_params: { min_qual: 30 },
            steps: [],
            version_num: 1,
            created_at: "2026-12-17T00:00:00Z",
          }),
          { status: 201 }
        )
      );
    vi.stubGlobal("fetch", mockFetch);

    const client = new ApiClient("jwt-test-token");
    const cat = await client.listWorkflowCatalog("computational_biology", "Ti/Tv");
    expect(cat).toHaveLength(1);
    expect(mockFetch.mock.calls[0][0]).toBe(
      "/api/v1/workflows/catalog?domain=computational_biology&search=Ti%2FTv"
    );

    const tpl = await client.createWorkflowTemplate(
      "proj-1",
      "Custom Multi-Step VCF",
      "compbio.variant_vcf_qc",
      "1.0.0",
      { min_qual: 30 },
      [
        {
          step_number: 1,
          step_id: "s1",
          title: "VCF QC",
          action_type: "workflow_run",
          plugin_key: "compbio.variant_vcf_qc",
          operation: "VCF_QC",
          description: "Run VCF QC",
          editable_params: { min_qual: 30 },
        },
      ]
    );
    expect(tpl.id).toBe("tpl-1");
  });

  it("searches federated 35k+ workflow hub and imports community workflows", async () => {
    const mockFetch = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            query: "rnaseq",
            source: "all",
            counts: {
              local_instant: 60,
              nf_core: 166,
              biotools_total: 35592,
              workflowhub_trs: "live_ga4gh_trs_v2",
              dockstore_trs: "live_ga4gh_trs_v2",
              combined_display: "35,818+",
            },
            source_errors: {},
            results: [],
          }),
          { status: 200 }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: "tpl-hub-1",
            project_id: "proj-1",
            name: "nf-core/rnaseq",
            engine: "nextflow_local",
            plugin_key: "compbio.nf_seq_pipeline",
            plugin_version: "1.1.0",
            default_params: {},
            steps: [],
            hub_source: "nf-core",
            version_num: 1,
            created_at: "2026-12-17T00:00:00Z",
          }),
          { status: 201 }
        )
      );
    vi.stubGlobal("fetch", mockFetch);

    const client = new ApiClient("jwt-test-token");
    const hub = await client.searchWorkflowHub({ q: "rnaseq", source: "nf-core", limit: 15, page: 2 });
    expect(hub.counts.biotools_total).toBe(35592);
    expect(mockFetch.mock.calls[0][0]).toBe("/api/v1/workflows/hub/search?q=rnaseq&source=nf-core&limit=15&page=2");

    const imported = await client.importHubWorkflow("proj-1", {
      name: "nf-core/rnaseq",
      source: "nf-core",
      source_id: "nfcore:rnaseq",
      source_url: "https://nf-co.re/rnaseq",
      descriptor_type: "NEXTFLOW",
      steps_json: [],
    });
    expect(imported.hub_source).toBe("nf-core");
  });

  it("triggers onUnauthorized callback on 401 except for auth login/register", async () => {
    const mockFetch = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Invalid email or password." }), { status: 401 })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Invalid or expired token." }), { status: 401 })
      );
    vi.stubGlobal("fetch", mockFetch);

    const onUnauthorized = vi.fn();
    const client = new ApiClient("stale-token");
    client.setOnUnauthorized(onUnauthorized);

    await expect(client.login("a@b.com", "wrong")).rejects.toThrow("Invalid email or password.");
    expect(onUnauthorized).not.toHaveBeenCalled();

    await expect(client.listProjects()).rejects.toThrow("Invalid or expired token.");
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
  });

  it("calls parameter sweep, journal methods draft, and RO-Crate verifier endpoints", async () => {
    const mockFetch = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ sweep_group_id: "swp1", sweep_param: "n_clusters", runs: [] }), { status: 202 })
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            run_id: "run-1",
            plugin_key: "datascience.dim_reduction",
            validation_level: 3,
            ro_crate_sha256: "abc",
            methods_markdown: "### Methods",
            methods_latex: "\\subsection*{Methods}",
            bibtex: "@software{sciplatform2026}",
          }),
          { status: 200 }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            is_valid: true,
            run_id: "run-1",
            verified_files: 6,
            errors: [],
            certificate_summary: "Verified",
          }),
          { status: 200 }
        )
      );
    vi.stubGlobal("fetch", mockFetch);

    const client = new ApiClient("jwt-test-token");
    const sweep = await client.createRunSweep("proj-1", {
      plugin_key: "datascience.dim_reduction",
      plugin_version: "1.0.0",
      inputs: { table: "dv-1" },
      base_parameters: {},
      sweep_param: "n_clusters",
      sweep_values: [2, 3, 4],
    });
    expect(sweep.sweep_group_id).toBe("swp1");

    const draft = await client.getRunMethodsDraft("run-1");
    expect(draft.bibtex).toContain("@software{sciplatform2026}");

    const crateFile = new File(["zip"], "crate.zip", { type: "application/zip" });
    const verified = await client.verifyROCrateZip(crateFile);
    expect(verified.is_valid).toBe(true);
    expect(mockFetch.mock.calls[2][0]).toBe("/api/v1/provenance/verify-crate");
  });

  it("queries v5.1 Dual AI Tracks and 0-token Capability Graph route endpoints", async () => {
    const mockFetch = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            default_track: "local_deterministic",
            tracks: [{ id: "local_deterministic", label: "Zero-Token", configured: true, egress: false, platform_cost_usd: 0, tokens_per_query: 0, description: "offline" }],
            collab_track: { configured: false, model: "", monthly_tokens_used: 0, monthly_token_quota: 100000, remaining_tokens: 100000 },
            capability_graph: { nodes: 112, edges: 220, routable_capabilities: 96, unique_index_terms: 410, naive_context_tokens_est: 21000 },
            prompt_cache: { entries: 0, maxsize: 256, hits: 0, misses: 0 },
          }),
          { status: 200 }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            query: "Ramachandran",
            matches: [],
            graph_stats: {
              nodes: 112,
              edges: 220,
              routing_time_ms: 0.4,
              candidates_evaluated: 12,
              naive_context_tokens_est: 21000,
              prompt_tokens_used: 0,
              tokens_saved_vs_naive: 21000,
              savings_pct: 100.0,
            },
          }),
          { status: 200 }
        )
      );
    vi.stubGlobal("fetch", mockFetch);

    const client = new ApiClient("jwt-test-token");
    const tracks = await client.getAssistantTracks();
    expect(tracks.default_track).toBe("local_deterministic");
    expect(tracks.capability_graph.nodes).toBe(112);

    const routed = await client.routeCapabilityGraph("Ramachandran", ["pdb"], 3);
    expect(mockFetch.mock.calls[1][0]).toBe("/api/v1/assistant/graph-route?q=Ramachandran&formats=pdb&top_k=3");
    expect(routed.graph_stats.prompt_tokens_used).toBe(0);
    expect(routed.graph_stats.savings_pct).toBe(100.0);
  });

  it("reads v5.2 system capabilities for passwordless OSS vs Enterprise mode", async () => {
    const mockFetch = vi.fn().mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          edition: "oss",
          version: "5.2.0",
          auth_mode: "local_single_user",
          auth_required: false,
          features: {
            rbac: false,
            quotas: false,
            slurm: false,
            s3: false,
            platform_collab_api: false,
            run_approval: false,
          },
        }),
        { status: 200 }
      )
    );
    vi.stubGlobal("fetch", mockFetch);

    const client = new ApiClient(null);
    const caps = await client.getSystemCapabilities();
    expect(caps.edition).toBe("oss");
    expect(caps.auth_required).toBe(false);
    expect(caps.features.slurm).toBe(false);
  });
});
