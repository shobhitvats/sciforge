"""Evidence-grounded AI Co-Scientist Research Planner & Sample Fixture Registry (ADR-007)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .assistant import (
    EXTERNAL_PROVIDERS,
    SUPPORTED_PROVIDERS,
    _call_openai_compatible,
    _validate_egress_and_endpoint,
)
from .graph_index import get_capability_graph
from .token_budget import (
    build_token_telemetry,
    clamp_prompt_text,
    compact_json,
    estimate_tokens,
    get_prompt_cache,
)

_PLANNER_SYSTEM_PROMPT = (
    "Scientific workflow planner. Write a concise 2-sentence executive summary of the matched plan. "
    "Cite only provided step titles and IDs; never invent citations or external tools."
)


@dataclass(slots=True)
class ResearchPlanRequest:
    goal: str
    project_title: str
    available_plugins: list[dict[str, Any]]
    project_datasets: list[dict[str, Any]]
    compute_targets: list[dict[str, Any]]
    project_allow_external_egress: bool
    preferred_adapter: str | None = None
    compute_target_id: str | None = None
    include_cleaning: bool = False
    provider: str = "local_deterministic"
    confirm_external_egress: bool = False
    ollama_url: str = "http://127.0.0.1:11434"
    external_endpoint: str | None = None
    external_api_key: str | None = None
    collab_endpoint: str | None = None
    collab_api_key: str | None = None
    collab_model: str | None = None
    model_name: str = ""


@dataclass(slots=True)
class _DomainPlaybook:
    domain_id: str
    domain_label: str
    title: str
    keywords: tuple[str, ...]
    plugin_keys: list[str]
    sample_key: str
    databases: list[dict[str, str]]
    tools: list[dict[str, str]]
    compute_profile: dict[str, Any]
    rationale: str


_PLAYBOOKS: list[_DomainPlaybook] = [
    _DomainPlaybook(
        domain_id="compbio_structure",
        domain_label="Structural Biology & Macromolecular QC",
        title="Macromolecular Structure Geometry & Quality Investigation",
        keywords=("protein", "structure", "pdb", "mmcif", "ramachandran", "backbone", "fold", "helix", "crambin"),
        plugin_keys=["compbio.structure_qc"],
        sample_key="pdb",
        databases=[
            {
                "name": "RCSB Protein Data Bank (PDB / mmCIF)",
                "role": "Experimental 3D macromolecular coordinates & crystallographic resolution",
            },
            {
                "name": "PDBe / wwPDB Validation Standards",
                "role": "Reference backbone phi/psi stereochemistry & B-factor distributions",
            },
        ],
        tools=[
            {
                "name": "gemmi (Apache-2.0 / MPL-2.0)",
                "role": "High-accuracy PDB & mmCIF parser and stereochemical geometry engine",
            },
            {
                "name": "WRROC RO-Crate 1.1 & W3C PROV-O",
                "role": "Cryptographic SHA-256 input/output provenance packaging",
            },
        ],
        compute_profile={
            "recommended_cpus": 1,
            "recommended_mem_gb": 1,
            "runtime": "CPU-first isolated subprocess or OCI container",
        },
        rationale=(
            "Inspects chain composition, backbone bond/torsion stereochemistry "
            "(Ramachandran angles), and thermal B-factors directly from coordinate files."
        ),
    ),
    _DomainPlaybook(
        domain_id="compbio_nextflow",
        domain_label="Computational Biology · Nextflow DSL2",
        title="Multi-Step Nextflow Sequence Quality & Base Composition Pipeline",
        keywords=("nextflow", "dsl2", "pipeline", "fastq", "fasta", "read", "sequencing", "sequence", "dna", "rna"),
        plugin_keys=["compbio.nf_seq_pipeline"],
        sample_key="fasta",
        databases=[
            {
                "name": "NCBI RefSeq / GenBank & ENA",
                "role": "Reference nucleotide & coding sequence FASTA repositories",
            },
            {"name": "UniProtKB / Swiss-Prot", "role": "Curated protein sequence standards"},
        ],
        tools=[
            {
                "name": "Nextflow DSL2 (25.04+)",
                "role": "Multi-process DAG orchestrator with step-level trace capture",
            },
            {
                "name": "Biopython & Plotly",
                "role": "FASTA/FASTQ parsing and length/GC distribution charting",
            },
        ],
        compute_profile={
            "recommended_cpus": 2,
            "recommended_mem_gb": 2,
            "runtime": "Nextflow DSL2 local orchestrator or institutional SLURM executor",
        },
        rationale=(
            "Executes a reproducible two-process Nextflow DSL2 pipeline "
            "(EXTRACT_SEQ_METRICS -> AGGREGATE_AND_PLOT) with process trace capture."
        ),
    ),
    _DomainPlaybook(
        domain_id="compbio_tabular",
        domain_label="Computational Biology · Differential Statistics",
        title="Biological Expression Matrix QC & Differential Statistical Analysis",
        keywords=(
            "differential",
            "expression",
            "volcano",
            "rna-seq",
            "rnaseq",
            "fdr",
            "fold change",
            "p-value",
            "biomarker",
        ),
        plugin_keys=["compbio.tabular_stats"],
        sample_key="bio_csv",
        databases=[
            {
                "name": "GEO / ArrayExpress & NIST StRD",
                "role": "Reference differential expression cohorts and numerical standards",
            },
            {
                "name": "Gene Ontology (GO) / Reactome",
                "role": "Downstream pathway annotation target for significant features",
            },
        ],
        tools=[
            {
                "name": "Polars + SciPy Stats",
                "role": "Welch's t-test, Student's t-test, Mann-Whitney U, and BH FDR control",
            },
            {
                "name": "Interactive Volcano Plotter",
                "role": "Three-trace significance chart + downloadable CSV summary",
            },
        ],
        compute_profile={
            "recommended_cpus": 1,
            "recommended_mem_gb": 2,
            "runtime": "Vectorized CPU execution (Polars + SciPy)",
        },
        rationale=(
            "Validates group prefixes, optionally cleans missing or duplicate rows into a "
            "versioned table, and runs FDR-controlled hypothesis testing."
        ),
    ),
    _DomainPlaybook(
        domain_id="chem_screening",
        domain_label="Computational Chemistry & Cheminformatics",
        title="Small-Molecule Descriptor Screening & Chemical Space Profiling",
        keywords=("molecule", "smiles", "sdf", "drug", "lipinski", "qed", "tanimoto", "ligand", "chem", "compound"),
        plugin_keys=["chem.mol_descriptors"],
        sample_key="smiles",
        databases=[
            {"name": "ChEMBL & PubChem", "role": "Bioactive small-molecule SMILES/SDF reference libraries"},
            {"name": "ZINC / DrugBank", "role": "Standard medicinal-chemistry lead-like benchmarks"},
        ],
        tools=[
            {
                "name": "RDKit (BSD-3-Clause)",
                "role": "Exact valence check, MW, cLogP, TPSA, HBD/HBA, QED, and Tanimoto similarity",
            },
            {"name": "Plotly Chemical-Space Projection", "role": "Interactive drug-likeness scatter visualization"},
        ],
        compute_profile={
            "recommended_cpus": 1,
            "recommended_mem_gb": 2,
            "runtime": "CPU-first deterministic RDKit subprocess",
        },
        rationale=(
            "Validates chemical structures, computes physicochemical & Lipinski Rule-of-5 "
            "descriptors, and ranks candidates against reference SMILES."
        ),
    ),
    _DomainPlaybook(
        domain_id="physics_ode",
        domain_label="Computational Physics · Dynamical Systems",
        title="Deterministic ODE Integration & Invariant Drift Verification",
        keywords=(
            "ode",
            "physics",
            "dynamics",
            "lorenz",
            "lotka",
            "oscillator",
            "differential equation",
            "simulation",
        ),
        plugin_keys=["physics.ode_solver"],
        sample_key="ode_json",
        databases=[
            {
                "name": "SciPlatform Physical Reference Bench",
                "role": "Analytical harmonic oscillator, Lotka-Volterra & Lorenz references",
            },
        ],
        tools=[
            {
                "name": "SciPy solve_ivp (DOP853 / RK45 / Radau)",
                "role": "Adaptive high-order ODE integration with explicit invariant drift tracking",
            },
            {"name": "Phase-Space & Time-Series Plotter", "role": "Trajectory chart with solver telemetry"},
        ],
        compute_profile={
            "recommended_cpus": 1,
            "recommended_mem_gb": 1,
            "runtime": "Double-precision CPU integration",
        },
        rationale=(
            "Integrates dynamical systems with configurable tolerances and reports numerical "
            "invariant conservation alongside trajectory figures."
        ),
    ),
    _DomainPlaybook(
        domain_id="materials_crystal",
        domain_label="Materials Science · Crystallography",
        title="Crystal Unit-Cell Geometry, Density & Simulated PXRD Analysis",
        keywords=("crystal", "cif", "lattice", "pxrd", "bragg", "material", "diffraction", "unit cell", "space group"),
        plugin_keys=["materials.crystal_qc"],
        sample_key="cif",
        databases=[
            {
                "name": "Crystallography Open Database (COD) & Materials Project",
                "role": "Open-access IUCr CIF crystal structures and lattice parameters",
            },
        ],
        tools=[
            {
                "name": "gemmi + Metric-Tensor Solver",
                "role": "Exact triclinic cell volume, density, nearest neighbors & Bragg peaks",
            },
            {"name": "Simulated PXRD Diffraction Viewer", "role": "2-theta intensity pattern & diagnostics"},
        ],
        compute_profile={
            "recommended_cpus": 1,
            "recommended_mem_gb": 1,
            "runtime": "CPU-first crystallographic calculator",
        },
        rationale=(
            "Parses IUCr CIF symmetry & fractional coordinates, validates unit-cell "
            "volume and density, and simulates powder X-ray diffraction peaks."
        ),
    ),
    _DomainPlaybook(
        domain_id="datascience_ml",
        domain_label="Scientific Data Science · Explainable ML",
        title="Reproducible Tabular Machine Learning & Feature Attribution",
        keywords=(
            "machine learning",
            "predict",
            "model",
            "random forest",
            "regression",
            "classification",
            "cross-validation",
            "ml",
        ),
        plugin_keys=["datascience.tabular_ml"],
        sample_key="ml_csv",
        databases=[
            {
                "name": "UCI ML Repository & OpenML Reference Sets",
                "role": "Standardized tabular regression and classification benchmark schemas",
            },
        ],
        tools=[
            {
                "name": "Polars + scikit-learn",
                "role": "Seed-pinned K-fold cross-validation and permutation feature importance",
            },
            {"name": "Model Diagnostics Charting", "role": "Residual / attribution plot + trained metrics"},
        ],
        compute_profile={
            "recommended_cpus": 2,
            "recommended_mem_gb": 2,
            "runtime": "CPU-first deterministic seeded ML pipeline",
        },
        rationale=(
            "Optionally normalizes tabular data into a new immutable version, runs K-fold "
            "cross-validation, and ranks predictors by permutation importance."
        ),
    ),
    _DomainPlaybook(
        domain_id="compbio_seq_qc",
        domain_label="Computational Biology · Read & Transcript QC",
        title="Rapid FASTA / FASTQ Length & Phred Quality Audit",
        keywords=("fastq", "phred", "q30", "trim", "base quality", "read qc"),
        plugin_keys=["compbio.seq_qc"],
        sample_key="fasta",
        databases=[
            {"name": "NCBI SRA & ENA", "role": "Raw FASTQ sequencing runs and reference transcripts"},
        ],
        tools=[
            {"name": "Biopython SeqIO + Plotly", "role": "Per-read length, GC%, N-count, and Phred score profiling"},
        ],
        compute_profile={
            "recommended_cpus": 1,
            "recommended_mem_gb": 1,
            "runtime": "CPU-first streaming sequence QC subprocess",
        },
        rationale="Profiles sequence length, GC%, and base quality distributions deterministically.",
    ),
    _DomainPlaybook(
        domain_id="compbio_msa_phylogeny",
        domain_label="Computational Biology · Phylogenetics",
        title="Pairwise Homology Alignment, Distance Matrix & UPGMA Tree",
        keywords=("phylogeny", "upgma", "newick", "msa", "alignment", "homolog", "evolution", "tree", "vectorbase"),
        plugin_keys=["compbio.msa_phylogeny"],
        sample_key="msa_fasta",
        databases=[
            {
                "name": "OrthoDB & VEuPathDB / VectorBase",
                "role": "Orthologous sequence groups and comparative gene trees",
            },
        ],
        tools=[
            {
                "name": "Biopython PairwiseAligner + SciPy Linkage",
                "role": "Exact alignment identity, p-distance CSV, Newick tree, and heatmap",
            },
        ],
        compute_profile={
            "recommended_cpus": 1,
            "recommended_mem_gb": 1,
            "runtime": "CPU-first pairwise distance matrix & tree constructor",
        },
        rationale=(
            "Aligns homologous sequences pairwise, builds a p-distance matrix, "
            "and exports a UPGMA Newick phylogeny."
        ),
    ),
    _DomainPlaybook(
        domain_id="compbio_vcf_qc",
        domain_label="Computational Biology · Variant Genomics (VCF)",
        title="Variant Call Spectrum, Ti/Tv Ratio & Chromosome Burden QC",
        keywords=("vcf", "variant", "snp", "indel", "titv", "ti/tv", "genomic", "mutation", "gatk", "allele"),
        plugin_keys=["compbio.variant_vcf_qc"],
        sample_key="vcf",
        databases=[
            {
                "name": "dbSNP, gnomAD & ClinVar",
                "role": "Population variant references and clinical annotation benchmarks",
            },
        ],
        tools=[
            {
                "name": "SciPlatform Clean-Room VCF 4.x Engine",
                "role": "SNP/Indel classification, Ti/Tv spectrum, and QUAL filtering",
            },
        ],
        compute_profile={
            "recommended_cpus": 1,
            "recommended_mem_gb": 1,
            "runtime": "Streaming VCF 4.x genomic QC worker",
        },
        rationale="Audits VCF calls by Phred QUAL and FILTER tags, reporting Ti/Tv ratio and chromosome distribution.",
    ),
    _DomainPlaybook(
        domain_id="compbio_enrichment_ora",
        domain_label="Computational Biology · Pathway Enrichment (ORA)",
        title="Hypergeometric Functional Pathway Over-Representation & BH FDR",
        keywords=("pathway", "enrichment", "ora", "gene ontology", "kegg", "reactome", "gsea", "hypergeometric"),
        plugin_keys=["compbio.enrichment_ora"],
        sample_key="ora_csv",
        databases=[
            {
                "name": "Gene Ontology (GO), KEGG & Reactome",
                "role": "Curated functional gene-set and signaling pathway annotations",
            },
        ],
        tools=[
            {
                "name": "SciPy Hypergeometric SF + BH-FDR",
                "role": "Exact contingency pathway enrichment and -log10(FDR) bar plot",
            },
        ],
        compute_profile={
            "recommended_cpus": 1,
            "recommended_mem_gb": 1,
            "runtime": "Vectorized CPU contingency test engine",
        },
        rationale="Tests query gene overlaps against background sets with Benjamini-Hochberg false discovery control.",
    ),
    _DomainPlaybook(
        domain_id="chem_scaffold_diversity",
        domain_label="Computational Chemistry · Scaffold Diversity",
        title="Bemis-Murcko Scaffold Extraction & SMARTS Alert Screening",
        keywords=("scaffold", "murcko", "smarts", "core", "diversity", "fsp3", "substructure", "medchem", "series"),
        plugin_keys=["chem.scaffold_analysis"],
        sample_key="smiles",
        databases=[
            {
                "name": "SureChEMBL & ChEMBL",
                "role": "Annotated medicinal-chemistry scaffolds and structural alert libraries",
            },
        ],
        tools=[
            {
                "name": "RDKit MurckoScaffold + SMARTS",
                "role": "Cyclic core extraction, generic graph frameworks, and Fsp3 scoring",
            },
        ],
        compute_profile={
            "recommended_cpus": 1,
            "recommended_mem_gb": 1,
            "runtime": "CPU-first RDKit structural decomposition",
        },
        rationale="Decomposes small molecules into Bemis-Murcko cores, ranks diversity, and screens SMARTS motifs.",
    ),
    _DomainPlaybook(
        domain_id="physics_spectral_fft",
        domain_label="Computational Physics · Spectral & Signal Processing",
        title="Time-Series FFT Power Spectrum & Savitzky-Golay Filtering",
        keywords=("fft", "fourier", "spectrum", "frequency", "harmonic", "signal", "noise", "savgol", "waveform"),
        plugin_keys=["physics.spectral_fft"],
        sample_key="signal_csv",
        databases=[
            {
                "name": "PhysioNet & NIST Time-Series Standards",
                "role": "Calibrated oscillatory and multi-tone sensor benchmarks",
            },
        ],
        tools=[
            {
                "name": "NumPy RFFT + SciPy Signal",
                "role": "Hann/Hamming windowed power spectral density, peak detection & smoothing",
            },
        ],
        compute_profile={
            "recommended_cpus": 1,
            "recommended_mem_gb": 1,
            "runtime": "Double-precision spectral FFT engine",
        },
        rationale="Transforms time-domain measurements into power spectral density and isolates dominant harmonics.",
    ),
    _DomainPlaybook(
        domain_id="physics_ising_mc",
        domain_label="Computational Physics · Statistical Mechanics",
        title="2D Ising Lattice Metropolis Monte Carlo Phase Sweep",
        keywords=(
            "ising",
            "monte carlo",
            "spin",
            "ferromagnet",
            "magnetization",
            "phase transition",
            "curie",
            "onsager",
        ),
        plugin_keys=["physics.monte_carlo_ising"],
        sample_key="ising_json",
        databases=[
            {
                "name": "NIST Statistical Mechanics Benchmarks",
                "role": "Onsager exact 2D critical temperature reference (Tc = 2.2692)",
            },
        ],
        tools=[
            {
                "name": "Metropolis Monte Carlo Lattice Engine",
                "role": "Seeded thermodynamic sweep of |M|, E, Cv, and susceptibility",
            },
        ],
        compute_profile={
            "recommended_cpus": 1,
            "recommended_mem_gb": 1,
            "runtime": "Seeded deterministic Monte Carlo lattice simulator",
        },
        rationale="Samples 2D spin configurations across temperature schedules to pinpoint critical fluctuations.",
    ),
    _DomainPlaybook(
        domain_id="materials_eos",
        domain_label="Materials Science · Equation of State Fitting",
        title="3rd-Order Birch-Murnaghan Energy-Volume EOS Fit",
        keywords=("birch", "murnaghan", "eos", "bulk modulus", "equation of state", "dft", "energy volume", "v0"),
        plugin_keys=["materials.birch_murnaghan_eos"],
        sample_key="eos_csv",
        databases=[
            {"name": "NOMAD, AFLOW & Materials Project", "role": "DFT total energy vs unit-cell volume curves"},
        ],
        tools=[
            {
                "name": "SciPy Curve Fit + BM3 Model",
                "role": "Nonlinear extraction of V0, E0, bulk modulus B0 (GPa), and B0'",
            },
        ],
        compute_profile={
            "recommended_cpus": 1,
            "recommended_mem_gb": 1,
            "runtime": "Nonlinear least-squares EOS optimizer",
        },
        rationale="Fits DFT E-V curves to the 3rd-order Birch-Murnaghan model and verifies fit RMSE.",
    ),
    _DomainPlaybook(
        domain_id="datascience_pca_kmeans",
        domain_label="Scientific Data Science · Unsupervised Clustering",
        title="Standardized PCA Projection & K-Means Cluster Discovery",
        keywords=("pca", "kmeans", "k-means", "cluster", "clustering", "dimensionality", "unsupervised", "silhouette"),
        plugin_keys=["datascience.dim_reduction"],
        sample_key="pca_csv",
        databases=[
            {"name": "OpenML & UCI Multivariate Repositories", "role": "Benchmarked multi-feature clustering cohorts"},
        ],
        tools=[
            {
                "name": "scikit-learn StandardScaler + PCA + KMeans",
                "role": "Z-score normalization, 3D PCA projection & silhouette validation",
            },
        ],
        compute_profile={
            "recommended_cpus": 1,
            "recommended_mem_gb": 2,
            "runtime": "Deterministic seeded multivariate clustering pipeline",
        },
        rationale=(
            "Standardizes multivariate numeric tables, projects principal components, "
            "and scores K-Means clusters."
        ),
    ),
]


def _pick_playbook(goal: str, project_datasets: list[dict[str, Any]]) -> _DomainPlaybook:
    low = goal.lower()
    best_pb: _DomainPlaybook | None = None
    best_score = 0
    for pb in _PLAYBOOKS:
        score = sum(2 if kw in low else 0 for kw in pb.keywords)
        if score > best_score:
            best_score = score
            best_pb = pb
    if best_pb is not None:
        return best_pb

    formats = {str(d.get("scientific_format", "")).lower() for d in project_datasets}
    if formats & {"vcf"}:
        return next(pb for pb in _PLAYBOOKS if pb.domain_id == "compbio_vcf_qc")
    if formats & {"pdb", "mmcif"}:
        return _PLAYBOOKS[0]
    if formats & {"fasta", "fastq"}:
        return _PLAYBOOKS[1]
    if formats & {"smiles", "sdf", "mol"}:
        return _PLAYBOOKS[3]
    if "cif" in formats:
        return _PLAYBOOKS[5]
    if "json" in formats:
        return _PLAYBOOKS[4]
    if formats & {"csv", "tsv"}:
        return _PLAYBOOKS[2]
    return _PLAYBOOKS[0]


def generate_research_plan(req: ResearchPlanRequest) -> dict[str, Any]:
    """Generate an executable, human-confirmable Co-Scientist research blueprint."""
    if req.provider not in SUPPORTED_PROVIDERS:
        raise ValueError(f"Unsupported AI provider '{req.provider}'.")

    if req.provider == "byok_external":
        resolved_endpoint = req.external_endpoint
        resolved_api_key = req.external_api_key
        resolved_model = req.model_name
    elif req.provider == "platform_collab_api":
        resolved_endpoint = req.collab_endpoint
        resolved_api_key = req.collab_api_key
        resolved_model = req.model_name or (req.collab_model or "")
    else:
        resolved_endpoint = req.ollama_url.rstrip("/") + "/api/chat" if req.provider == "local_ollama" else None
        resolved_api_key = None
        resolved_model = req.model_name or "qwen2.5-coder:3b"

    _validate_egress_and_endpoint(
        provider=req.provider,
        project_allow_external_egress=req.project_allow_external_egress,
        confirm_external_egress=req.confirm_external_egress,
        endpoint=resolved_endpoint,
        model_name=resolved_model,
    )

    available_formats = [
        str(d.get("scientific_format", "")).lower()
        for d in req.project_datasets
        if d.get("scientific_format")
    ]
    graph_route = get_capability_graph().route(req.goal, available_formats=available_formats, top_k=5)
    graph_stats = graph_route["graph_stats"]
    graph_matches = graph_route["matches"][:3]

    pb = _pick_playbook(req.goal, req.project_datasets)
    plugins_by_key = {str(p["key"]): p for p in req.available_plugins}
    goal_low = req.goal.lower()
    wants_clean = req.include_cleaning or any(
        tok in goal_low for tok in ("clean", "missing", "duplicate", "null", "na ", "tidy", "preprocess")
    )

    steps: list[dict[str, Any]] = []
    step_num = 1

    first_plugin = plugins_by_key.get(pb.plugin_keys[0])
    primary_formats = (
        [str(f).lower() for f in first_plugin["inputs"][0]["formats"]]
        if first_plugin and first_plugin.get("inputs")
        else []
    )
    matching_datasets = [
        d for d in req.project_datasets if str(d.get("scientific_format", "")).lower() in primary_formats
    ]

    if wants_clean and ("csv" in primary_formats or "tsv" in primary_formats):
        matched_ds = matching_datasets[0] if matching_datasets else None
        steps.append(
            {
                "step_number": step_num,
                "step_id": f"step-{step_num}-clean",
                "action_type": "dataset_clean",
                "title": "Normalize & Clean Tabular Dataset",
                "description": (
                    "Trim strings, standardize column names, impute missing numeric values with medians, "
                    "and drop duplicate rows into an immutable v+1 dataset version."
                ),
                "domain_label": pb.domain_label,
                "plugin_key": None,
                "plugin_version": None,
                "validation_level": None,
                "adapter_key": "local_polars",
                "input_name": None,
                "accepted_formats": ["csv", "tsv"],
                "sample_key": pb.sample_key,
                "matched_dataset_id": matched_ds["id"] if matched_ds else None,
                "matched_dataset_version_id": matched_ds.get("latest_version_id") if matched_ds else None,
                "matched_dataset_name": matched_ds["name"] if matched_ds else None,
                "default_parameters": {
                    "trim_strings": True,
                    "drop_duplicate_rows": True,
                    "fill_numeric_median": True,
                },
                "parameters_schema": {},
            }
        )
        step_num += 1

    for pkey in pb.plugin_keys:
        plugin = plugins_by_key.get(pkey)
        if plugin is None:
            continue
        inp_spec = plugin["inputs"][0] if plugin.get("inputs") else None
        acc_formats = [str(f).lower() for f in inp_spec["formats"]] if inp_spec else []
        matched = next(
            (d for d in req.project_datasets if str(d.get("scientific_format", "")).lower() in acc_formats),
            None,
        )
        props = plugin.get("parameters_schema", {}).get("properties", {})
        defaults = {k: v["default"] for k, v in props.items() if isinstance(v, dict) and "default" in v}

        steps.append(
            {
                "step_number": step_num,
                "step_id": f"step-{step_num}-run-{pkey.replace('.', '-')}",
                "action_type": "workflow_run",
                "title": plugin["name"],
                "description": plugin["description"],
                "domain_label": pb.domain_label,
                "plugin_key": plugin["key"],
                "plugin_version": plugin["version"],
                "validation_level": plugin["validation_level"],
                "adapter_key": req.preferred_adapter or plugin["adapter"],
                "input_name": inp_spec["name"] if inp_spec else None,
                "accepted_formats": acc_formats,
                "sample_key": pb.sample_key,
                "matched_dataset_id": matched["id"] if matched else None,
                "matched_dataset_version_id": matched.get("latest_version_id") if matched else None,
                "matched_dataset_name": matched["name"] if matched else None,
                "default_parameters": defaults,
                "parameters_schema": plugin.get("parameters_schema", {}),
            }
        )
        step_num += 1

    steps.append(
        {
            "step_number": step_num,
            "step_id": f"step-{step_num}-report",
            "action_type": "compile_report",
            "title": "Compile Evidence-Bound Scientific Report",
            "description": (
                "Assemble metrics, figures, methods, parameters, and SHA-256 provenance references "
                "into exportable HTML, PDF, DOCX, XLSX, and LaTeX artifacts."
            ),
            "domain_label": "Provenance & Reporting",
            "plugin_key": None,
            "plugin_version": None,
            "validation_level": None,
            "adapter_key": "core_reporting",
            "input_name": None,
            "accepted_formats": [],
            "sample_key": None,
            "matched_dataset_id": None,
            "matched_dataset_version_id": None,
            "matched_dataset_name": None,
            "default_parameters": {},
            "parameters_schema": {},
        }
    )
    step_num += 1

    steps.append(
        {
            "step_number": step_num,
            "step_id": f"step-{step_num}-audit",
            "action_type": "reproducibility_audit",
            "title": "Verify Reproducibility & RO-Crate Checksums",
            "description": (
                "Audit SHA-256 input/output coverage, RO-Crate archive generation, validation levels, "
                "and parameter overrides without altering any computed outputs."
            ),
            "domain_label": "Quality Assurance",
            "plugin_key": None,
            "plugin_version": None,
            "validation_level": None,
            "adapter_key": "local_deterministic",
            "input_name": None,
            "accepted_formats": [],
            "sample_key": None,
            "matched_dataset_id": None,
            "matched_dataset_version_id": None,
            "matched_dataset_name": None,
            "default_parameters": {},
            "parameters_schema": {},
        }
    )

    summary = (
        f"Prepared a {len(steps)}-step reproducible investigation plan for '{req.project_title}' "
        f"focused on {pb.domain_label}. Every computational workflow maps to a clean-room plugin "
        "with full SHA-256 dataset versioning and WRROC RO-Crate provenance."
    )
    methodology = pb.rationale
    provider_used = "local_deterministic"
    egress_occurred = False
    prompt_tokens_est = 0
    completion_tokens_est = 0
    cache_hit = False

    if req.provider in {"local_ollama", "byok_external", "platform_collab_api"}:
        compact_packet = compact_json(
            {
                "goal": req.goal.strip()[:320],
                "domain": pb.domain_label,
                "steps": [s["title"] for s in steps],
                "graph_top": [m["id"] for m in graph_matches],
            }
        )
        prompt, _ = clamp_prompt_text(compact_packet, max_tokens=450)
        prompt_tokens_est = estimate_tokens(_PLANNER_SYSTEM_PROMPT) + estimate_tokens(prompt)
        cache = get_prompt_cache()
        cache_key = cache.make_key(req.provider, resolved_model, "planner", _PLANNER_SYSTEM_PROMPT, prompt)
        cached_summary = cache.get(cache_key)
        cache_hit = cached_summary is not None

        if cached_summary is not None:
            summary = cached_summary
        else:
            assert resolved_endpoint is not None
            summary = _call_openai_compatible(
                endpoint=resolved_endpoint,
                api_key=resolved_api_key,
                model=resolved_model,
                prompt=prompt,
                system_prompt=_PLANNER_SYSTEM_PROMPT,
                max_tokens=240,
            )
            cache.set(cache_key, summary)

        completion_tokens_est = estimate_tokens(summary)
        provider_used = f"{req.provider}:{resolved_model}"
        egress_occurred = (req.provider in EXTERNAL_PROVIDERS) and (not cache_hit)

    token_telemetry = build_token_telemetry(
        ai_track=provider_used,
        prompt_tokens_est=prompt_tokens_est,
        completion_tokens_est=completion_tokens_est,
        naive_context_tokens_est=graph_stats["naive_context_tokens_est"],
        cache_hit=cache_hit,
        routing_time_ms=graph_stats["routing_time_ms"],
        graph_nodes_indexed=graph_stats["nodes"],
        graph_edges_indexed=graph_stats["edges"],
    )

    return {
        "goal": req.goal,
        "title": pb.title,
        "domain_focus": pb.domain_label,
        "summary": summary,
        "methodology_rationale": methodology,
        "provider_used": provider_used,
        "egress_occurred": egress_occurred,
        "token_telemetry": token_telemetry,
        "graph_matches": graph_matches,
        "requires_human_confirmation": True,
        "supported_execution_modes": ["step_by_step", "autonomous"],
        "recommended_sample_key": pb.sample_key,
        "databases": pb.databases,
        "tools_and_engines": pb.tools,
        "compute_infrastructure": {
            **pb.compute_profile,
            "selected_compute_target_id": req.compute_target_id,
            "registered_targets": [
                {
                    "id": ct["id"],
                    "name": ct["name"],
                    "target_type": ct["target_type"],
                    "max_cpus": ct["max_cpus"],
                    "max_mem_gb": ct["max_mem_gb"],
                }
                for ct in req.compute_targets
            ],
            "integration_note": (
                "Runs cleanly on local CPU/Nextflow by default, or routes via the Compute Target "
                "registry to Docker/Apptainer or institutional SLURM clusters without changing outputs."
            ),
        },
        "steps": steps,
    }


def build_sample_dataset(sample_key: str) -> tuple[str, bytes, str, str]:
    """Return (filename, raw_bytes, declared_format, description) for a clean-room starter dataset."""
    if sample_key == "pdb":
        cc0_crambin = Path("tests/fixtures/rcsb_cc0/1CRN.pdb")
        if cc0_crambin.is_file():
            return (
                "1CRN.pdb",
                cc0_crambin.read_bytes(),
                "pdb",
                "RCSB PDB CC0 1.0 Public Domain crystal structure of Crambin (1CRN).",
            )
        fallback_pdb = (
            b"HEADER    PLANT PROTEIN                           30-APR-81   1CRN\n"
            b"ATOM      1  N   THR A   1      17.047  14.099   3.625  1.00 13.79           N\n"
            b"ATOM      2  CA  THR A   1      16.967  12.784   4.338  1.00 10.80           C\n"
            b"ATOM      3  C   THR A   1      15.685  12.755   5.133  1.00  9.19           C\n"
            b"ATOM      4  O   THR A   1      15.268  13.825   5.594  1.00  9.85           O\n"
            b"ATOM      5  N   THR A   2      15.115  11.555   5.265  1.00  7.81           N\n"
            b"ATOM      6  CA  THR A   2      13.856  11.469   6.066  1.00  8.31           C\n"
            b"ATOM      7  C   THR A   2      14.164  10.785   7.379  1.00  5.80           C\n"
            b"END\n"
        )
        return ("crambin_sample.pdb", fallback_pdb, "pdb", "Minimal clean-room reference peptide PDB.")

    if sample_key == "fasta":
        fasta = (
            b">seq_alpha synthetic clean-room test transcript\n"
            b"ATGGCTAGCGCGTTAGCTAGCTAGGCTAGCTAGCTAGCTAGCATGC\n"
            b">seq_beta high-gc coding region\n"
            b"GGCCGGCCATGGCCAATTGGCCGGCCATGGCCTAGCTAGGCCGGCC\n"
            b">seq_gamma mediumgc control\n"
            b"ATGCGATCGATCGATCGATCGATCGATCGATCGATCGATCGATCGA\n"
        )
        return ("sample_sequences.fasta", fasta, "fasta", "Clean-room multi-record reference FASTA.")

    if sample_key == "bio_csv":
        csv_bytes = (
            b"gene,ctrl_1,ctrl_2,ctrl_3,treat_1,treat_2,treat_3\n"
            b"TP53,10.2,10.5,10.1,18.4,18.9,18.1\n"
            b"EGFR,14.1,13.9,14.2,7.2,7.5,7.0\n"
            b"GAPDH,12.0,12.1,11.9,12.2,12.0,12.1\n"
            b"MYC,8.4,8.6,8.3,15.8,16.1,15.5\n"
            b"BRCA1,9.5,9.7,9.4,9.6,9.8,9.3\n"
            b"ACTB,11.1,11.3,11.0,11.2,11.1,11.4\n"
        )
        return ("differential_cohort.csv", csv_bytes, "csv", "Clean-room two-group biological expression matrix.")

    if sample_key == "smiles":
        smi = (
            b"CC(=O)OC1=CC=CC=C1C(=O)O\taspirin\n"
            b"CC(C)CC1=CC=C(C=C1)C(C)C(=O)O\tibuprofen\n"
            b"CN1C=NC2=C1C(=O)N(C(=O)N2C)C\tcaffeine\n"
            b"CC(=O)NC1=CC=C(O)C=C1\tacetaminophen\n"
        )
        return ("reference_compounds.smi", smi, "smiles", "Clean-room small-molecule reference SMILES panel.")

    if sample_key == "ode_json":
        ode_cfg = json.dumps({"note": "SciPlatform clean-room ODE run config", "initial_state": [10.0, 5.0]}, indent=2)
        return ("ode_system_config.json", ode_cfg.encode(), "json", "Clean-room ODE solver JSON configuration.")

    if sample_key == "cif":
        cif = (
            b"data_nacl_reference\n"
            b"_cell_length_a 5.6402\n"
            b"_cell_length_b 5.6402\n"
            b"_cell_length_c 5.6402\n"
            b"_cell_angle_alpha 90\n"
            b"_cell_angle_beta 90\n"
            b"_cell_angle_gamma 90\n"
            b"_symmetry_space_group_name_H-M 'F m -3 m'\n"
            b"loop_\n"
            b"_atom_site_label\n"
            b"_atom_site_type_symbol\n"
            b"_atom_site_fract_x\n"
            b"_atom_site_fract_y\n"
            b"_atom_site_fract_z\n"
            b"_atom_site_occupancy\n"
            b"Na1 Na 0.0 0.0 0.0 1.0\n"
            b"Cl1 Cl 0.5 0.5 0.5 1.0\n"
        )
        return ("nacl_unit_cell.cif", cif, "cif", "Clean-room NaCl rock-salt IUCr CIF reference crystal.")

    if sample_key == "ml_csv":
        rows = ["f1,f2,f3,target"]
        for i in range(30):
            x1 = round(i * 0.2, 3)
            x2 = round((i % 5) * 0.5, 3)
            x3 = round(1.0 + (i % 3) * 0.3, 3)
            y = round(2.5 * x1 - 1.2 * x2 + 0.5 * x3, 3)
            rows.append(f"{x1},{x2},{x3},{y}")
        return (
            "tabular_ml_sample.csv",
            ("\n".join(rows) + "\n").encode(),
            "csv",
            "Clean-room synthetic tabular ML benchmark dataset.",
        )

    if sample_key == "msa_fasta":
        msa = (
            b">homolog_human\n"
            b"MKTIIALSYIFCLVFADYKDDDDKAVLGKDGVVVTTEN\n"
            b">homolog_mouse\n"
            b"MKTIIALSYIFCLVLADYKDDDDKAVLGKDGIVVTTEN\n"
            b">homolog_zebrafish\n"
            b"MKTLIALSYVFCLVLADYKDDDDKSVLGKNGVVVSTDN\n"
            b">outgroup_yeast\n"
            b"MKVFLVLSLLFCVVLSDYKEDDDKTVIGRNEVTVTTQN\n"
        )
        return ("homolog_family.fasta", msa, "fasta", "Clean-room 4-taxon protein homolog panel for MSA & UPGMA.")

    if sample_key == "vcf":
        vcf = (
            b"##fileformat=VCFv4.2\n"
            b"##source=SciPlatformCleanRoomFixture\n"
            b"#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
            b"chr1\t10452\trs1001\tA\tG\t95.4\tPASS\tDP=42\n"
            b"chr1\t20811\trs1002\tC\tT\t88.1\tPASS\tDP=38\n"
            b"chr2\t55120\trs1003\tG\tT\t41.0\tPASS\tDP=24\n"
            b"chr3\t99402\trs1004\tAT\tA\t63.5\tPASS\tDP=31\n"
            b"chr7\t140453\trs1005\tA\tC\t14.2\tLowQual\tDP=7\n"
            b"chr17\t43091\trs1006\tT\tC\t99.0\tPASS\tDP=61\n"
        )
        return ("sample_variants.vcf", vcf, "vcf", "Clean-room VCF 4.2 variant call QC reference fixture.")

    if sample_key == "ora_csv":
        ora = (
            b"pathway,overlap_count,pathway_size,query_size,background_size\n"
            b"DNA Damage Response,12,85,60,18000\n"
            b"Oxidative Phosphorylation,9,110,60,18000\n"
            b"Cell Cycle Checkpoints,10,95,60,18000\n"
            b"Ion Transport,3,240,60,18000\n"
            b"Ribosome Biogenesis,2,190,60,18000\n"
        )
        return ("pathway_enrichment.csv", ora, "csv", "Clean-room pathway contingency table for Hypergeometric ORA.")

    if sample_key == "signal_csv":
        import math as _math

        sig_rows = ["time_s,amplitude"]
        for i in range(128):
            t = i / 64.0
            val = _math.sin(2.0 * _math.pi * 5.0 * t) + 0.45 * _math.cos(2.0 * _math.pi * 12.0 * t)
            sig_rows.append(f"{t:.5f},{val:.6f}")
        return ("harmonic_signal.csv", ("\n".join(sig_rows) + "\n").encode(), "csv", "5 Hz + 12 Hz harmonic waveform.")

    if sample_key == "ising_json":
        ising_cfg = json.dumps(
            {
                "lattice_size": 10,
                "temperatures": [1.5, 1.9, 2.269, 2.6, 3.1],
                "sweeps": 60,
                "equilibration": 25,
                "j_coupling": 1.0,
                "h_field": 0.0,
            },
            indent=2,
        )
        return (
            "ising_lattice.json",
            ising_cfg.encode(),
            "json",
            "2D Ising Metropolis Monte Carlo temperature sweep config.",
        )

    if sample_key == "eos_csv":
        eos_rows = (
            b"volume_a3,energy_ev\n"
            b"18.0,-10.215\n"
            b"19.0,-10.482\n"
            b"20.0,-10.588\n"
            b"21.0,-10.562\n"
            b"22.0,-10.431\n"
            b"23.0,-10.228\n"
        )
        return ("si_eos_curve.csv", eos_rows, "csv", "Synthetic E-V Birch-Murnaghan curve (eV vs A^3).")

    if sample_key == "pca_csv":
        pca_rows = ["sample_id,feature_a,feature_b,feature_c,feature_d"]
        for c in range(3):
            for idx in range(6):
                base = c * 5.0
                pca_rows.append(
                    f"cohort{c}_{idx},{base + idx * 0.15:.2f},{base * 0.8 + idx * 0.1:.2f},"
                    f"{10 - base + idx * 0.2:.2f},{c * 2.1 + idx * 0.05:.2f}"
                )
        return (
            "multivariate_cohort.csv",
            ("\n".join(pca_rows) + "\n").encode(),
            "csv",
            "18-sample 3-cluster PCA fixture.",
        )

    raise ValueError(f"Unsupported sample_key '{sample_key}'.")
