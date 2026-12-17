"""Federated 5-domain workflow hub (GitHub Science, Zenodo, nf-core, bio.tools, OpenML, Dockstore, WorkflowHub)."""

from __future__ import annotations

import html
import json
import os
import re
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

import httpx

from .catalog import list_universal_workflows

_CACHE_LOCK = threading.Lock()
_TTL_CACHE: dict[str, tuple[float, Any]] = {}
_CACHE_TTL_SECONDS = 600.0
_DISK_CACHE_STALE_SECONDS = 86400.0
_DISK_CACHE_MAX_ENTRIES = 120
_HEADERS = {"Accept": "application/json", "User-Agent": "SciPlatform/4.1 (Reproducible Research Hub)"}

_DOMAIN_LABELS = {
    "computational_biology": "Computational Biology",
    "computational_chemistry": "Computational Chemistry",
    "computational_physics": "Computational Physics",
    "materials_science": "Materials Science",
    "scientific_data_science": "Scientific Data Science",
}

_ZENODO_DOMAIN_HINTS = {
    "computational_chemistry": "(cheminformatics OR molecular docking OR QSAR OR RDKit)",
    "computational_physics": "(monte carlo OR ODE simulation OR spectral FFT physics)",
    "materials_science": "(DFT OR crystallography OR equation of state OR materials science)",
    "scientific_data_science": "(PCA clustering OR scikit-learn workflow OR scientific data)",
    "computational_biology": "(bioinformatics workflow OR genomics pipeline OR structural biology)",
    "all": "(scientific workflow OR computational chemistry OR materials DFT OR bioinformatics)",
}

_GITHUB_DOMAIN_QUERIES = {
    "computational_biology": "topic:bioinformatics OR topic:nextflow OR topic:snakemake-workflow",
    "computational_chemistry": "topic:cheminformatics OR topic:rdkit OR topic:computational-chemistry",
    "computational_physics": "topic:computational-physics OR topic:molecular-dynamics OR topic:quantum-computing",
    "materials_science": "topic:materials-science OR topic:dft OR topic:crystallography",
    "scientific_data_science": "topic:scientific-computing OR topic:scikit-learn OR topic:data-science-workflow",
    "all": (
        "topic:bioinformatics OR topic:cheminformatics OR topic:materials-science "
        "OR topic:computational-physics OR topic:scientific-computing"
    ),
}

_CURATED_REFERENCE_WORKFLOWS: list[dict[str, Any]] = [
    # --- Computational Biology ---
    {
        "id": "curated:nf-core-rnaseq",
        "name": "nf-core/rnaseq",
        "source": "nf-core",
        "source_label": "nf-core DSL2",
        "domain": "computational_biology",
        "domain_label": "Computational Biology",
        "category": "Transcriptomics & RNA-seq",
        "description": (
            "Community Nextflow RNA sequencing pipeline performing FastQC, adapter trimming, "
            "STAR/Salmon alignment, and MultiQC reporting."
        ),
        "url": "https://nf-co.re/rnaseq",
        "authors": ["nf-core community"],
        "license": "MIT",
        "included_modules": ["fastqc", "trimgalore", "star_align", "salmon_quant", "multiqc"],
        "descriptor_types": ["NEXTFLOW"],
        "nextflow_cmd": "nextflow run nf-core/rnaseq -profile test,docker",
        "stars": 1100,
    },
    {
        "id": "curated:nf-core-sarek",
        "name": "nf-core/sarek",
        "source": "nf-core",
        "source_label": "nf-core DSL2",
        "domain": "computational_biology",
        "domain_label": "Computational Biology",
        "category": "Genomics & Variant Calling",
        "description": (
            "Germline and somatic variant calling workflow supporting BWA-MEM2 alignment, GATK "
            "HaplotypeCaller, Mutect2, Strelka2, and VEP annotation."
        ),
        "url": "https://nf-co.re/sarek",
        "authors": ["nf-core community"],
        "license": "MIT",
        "included_modules": ["bwa_mem2", "gatk4_haplotypecaller", "bcftools_stats", "multiqc"],
        "descriptor_types": ["NEXTFLOW"],
        "nextflow_cmd": "nextflow run nf-core/sarek -profile test,docker",
        "stars": 590,
    },
    {
        "id": "curated:nf-core-scrnaseq",
        "name": "nf-core/scrnaseq",
        "source": "nf-core",
        "source_label": "nf-core DSL2",
        "domain": "computational_biology",
        "domain_label": "Computational Biology",
        "category": "Single-Cell Genomics",
        "description": (
            "Single-cell RNA-seq alignment and count-matrix quantification pipeline supporting Cell "
            "Ranger, STARsolo, and Alevin."
        ),
        "url": "https://nf-co.re/scrnaseq",
        "authors": ["nf-core community"],
        "license": "MIT",
        "included_modules": ["starsolo", "alevin", "cellranger", "multiqc"],
        "descriptor_types": ["NEXTFLOW"],
        "nextflow_cmd": "nextflow run nf-core/scrnaseq -profile test,docker",
        "stars": 280,
    },
    {
        "id": "curated:nf-core-proteinfold",
        "name": "nf-core/proteinfold",
        "source": "nf-core",
        "source_label": "nf-core DSL2",
        "domain": "computational_biology",
        "domain_label": "Computational Biology",
        "category": "Structural Biology",
        "description": (
            "Automated protein 3D structure prediction and Foldseek/pLDDT quality evaluation workflow "
            "for AlphaFold2 and ESMFold."
        ),
        "url": "https://nf-co.re/proteinfold",
        "authors": ["nf-core community"],
        "license": "MIT",
        "included_modules": ["alphafold2", "esmfold", "foldseek", "multiqc"],
        "descriptor_types": ["NEXTFLOW"],
        "nextflow_cmd": "nextflow run nf-core/proteinfold -profile test,docker",
        "stars": 195,
    },
    {
        "id": "curated:snakemake-grenepipe",
        "name": "moiexpositoalonsolab/grenepipe",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "computational_biology",
        "domain_label": "Computational Biology",
        "category": "Snakemake Variant Pipeline",
        "description": (
            "Snakemake workflow for end-to-end NGS trimming, read mapping, duplicate marking, and "
            "variant calling across large cohorts."
        ),
        "url": "https://github.com/moiexpositoalonsolab/grenepipe",
        "authors": ["Moi Exposito-Alonso Lab"],
        "license": "GPL-3.0",
        "included_modules": ["fastp", "bwa", "samtools", "bcftools", "freebayes"],
        "descriptor_types": ["SNAKEMAKE"],
        "nextflow_cmd": "",
        "stars": 160,
    },
    {
        "id": "curated:scanpy-singlecell",
        "name": "scverse/scanpy",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "computational_biology",
        "domain_label": "Computational Biology",
        "category": "Single-Cell Trajectory & QC",
        "description": (
            "Scalable single-cell gene expression analysis in Python covering normalization, HVG "
            "selection, UMAP, Leiden clustering, and differential ranking."
        ),
        "url": "https://github.com/scverse/scanpy",
        "authors": ["scverse"],
        "license": "BSD-3-Clause",
        "included_modules": ["anndata", "leidenalg", "umap", "differential-expression"],
        "descriptor_types": ["PYTHON"],
        "nextflow_cmd": "",
        "stars": 2300,
    },
    # --- Computational Chemistry ---
    {
        "id": "curated:rdkit-cheminformatics",
        "name": "rdkit/rdkit",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "computational_chemistry",
        "domain_label": "Computational Chemistry",
        "category": "Cheminformatics Engine",
        "description": (
            "Open-source cheminformatics toolkit for 2D/3D molecular descriptors, Morgan fingerprints, "
            "SMARTS substructure matching, and conformer generation."
        ),
        "url": "https://github.com/rdkit/rdkit",
        "authors": ["RDKit Community"],
        "license": "BSD-3-Clause",
        "included_modules": ["Chem.MolFromSmiles", "MorganFingerprint", "MurckoScaffold", "QED"],
        "descriptor_types": ["PYTHON / C++"],
        "nextflow_cmd": "",
        "stars": 2900,
    },
    {
        "id": "curated:openbabel-toolkit",
        "name": "openbabel/openbabel",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "computational_chemistry",
        "domain_label": "Computational Chemistry",
        "category": "Chemical Format Conversion",
        "description": (
            "Chemical toolbox supporting interconversion of over 110 molecular file formats (SDF, MOL2, "
            "SMILES, PDB), force-field minimization, and rotor search."
        ),
        "url": "https://github.com/openbabel/openbabel",
        "authors": ["Open Babel Team"],
        "license": "GPL-2.0",
        "included_modules": ["obabel", "obminimize", "mmff94", "conformer-search"],
        "descriptor_types": ["C++ / CLI"],
        "nextflow_cmd": "",
        "stars": 1900,
    },
    {
        "id": "curated:autodock-vina",
        "name": "ccsb-scripps/AutoDock-Vina",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "computational_chemistry",
        "domain_label": "Computational Chemistry",
        "category": "Molecular Docking",
        "description": (
            "Structure-based protein-ligand molecular docking and virtual screening engine with rigid "
            "and flexible side-chain scoring."
        ),
        "url": "https://github.com/ccsb-scripps/AutoDock-Vina",
        "authors": ["CCSB Scripps"],
        "license": "Apache-2.0",
        "included_modules": ["vina-scoring", "pdbqt-prep", "exhaustiveness-search"],
        "descriptor_types": ["C++ / PYTHON"],
        "nextflow_cmd": "",
        "stars": 1200,
    },
    {
        "id": "curated:deepchem-qsar",
        "name": "deepchem/deepchem",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "computational_chemistry",
        "domain_label": "Computational Chemistry",
        "category": "QSAR & Molecular ML",
        "description": (
            "Deep learning library for molecular property prediction, MoleculeNet benchmarks, graph "
            "convolutions, and ADME modeling."
        ),
        "url": "https://github.com/deepchem/deepchem",
        "authors": ["DeepChem"],
        "license": "MIT",
        "included_modules": ["GraphConvModel", "AttentiveFP", "ScaffoldSplitter", "MoleculeNet"],
        "descriptor_types": ["PYTHON"],
        "nextflow_cmd": "",
        "stars": 5900,
    },
    {
        "id": "curated:tdc-therapeutics",
        "name": "mims-harvard/TDC",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "computational_chemistry",
        "domain_label": "Computational Chemistry",
        "category": "ADME & Lead Benchmarking",
        "description": (
            "Therapeutics Data Commons benchmark suite and scaffold-split evaluation framework for "
            "ADME, toxicity, and drug-target affinity."
        ),
        "url": "https://github.com/mims-harvard/TDC",
        "authors": ["MIMS Harvard"],
        "license": "MIT",
        "included_modules": ["ADME", "Tox", "HTS", "OracleScorer"],
        "descriptor_types": ["PYTHON"],
        "nextflow_cmd": "",
        "stars": 2300,
    },
    {
        "id": "curated:openmm-md",
        "name": "openmm/openmm",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "computational_chemistry",
        "domain_label": "Computational Chemistry",
        "category": "Molecular Dynamics Force Fields",
        "description": (
            "High-performance toolkit for biomolecular and small-molecule molecular dynamics simulation "
            "with AMBER, CHARMM, and custom potentials."
        ),
        "url": "https://github.com/openmm/openmm",
        "authors": ["OpenMM Team"],
        "license": "MIT",
        "included_modules": ["LangevinIntegrator", "PME", "ForceField", "PDBReporter"],
        "descriptor_types": ["PYTHON / CUDA"],
        "nextflow_cmd": "",
        "stars": 2000,
    },
    # --- Computational Physics ---
    {
        "id": "curated:gromacs-md",
        "name": "gromacs/gromacs",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "computational_physics",
        "domain_label": "Computational Physics",
        "category": "Statistical Mechanics & MD",
        "description": (
            "High-throughput classical molecular dynamics package for Newton's equations of motion "
            "across millions of particles."
        ),
        "url": "https://www.gromacs.org/",
        "authors": ["GROMACS Consortium"],
        "license": "LGPL-2.1",
        "included_modules": ["gmx pdb2gmx", "gmx grompp", "gmx mdrun", "gmx energy"],
        "descriptor_types": ["C++ / MPI"],
        "nextflow_cmd": "",
        "stars": 1100,
    },
    {
        "id": "curated:lammps-sim",
        "name": "lammps/lammps",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "computational_physics",
        "domain_label": "Computational Physics",
        "category": "Particle & Continuum Simulation",
        "description": (
            "Large-scale Atomic/Molecular Massively Parallel Simulator supporting classical potentials, "
            "coarse-grained systems, and ML interatomic potentials."
        ),
        "url": "https://github.com/lammps/lammps",
        "authors": ["Sandia / LAMMPS"],
        "license": "GPL-2.0",
        "included_modules": ["pair_style eam", "fix npt", "compute msd", "thermo"],
        "descriptor_types": ["C++ / MPI"],
        "nextflow_cmd": "",
        "stars": 2400,
    },
    {
        "id": "curated:openmc-montecarlo",
        "name": "openmc-dev/openmc",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "computational_physics",
        "domain_label": "Computational Physics",
        "category": "Monte Carlo Particle Transport",
        "description": (
            "Community-developed Monte Carlo neutron and photon transport simulation code with Python "
            "constructive solid geometry API."
        ),
        "url": "https://github.com/openmc-dev/openmc",
        "authors": ["OpenMC Developers"],
        "license": "MIT",
        "included_modules": ["openmc.Geometry", "openmc.Settings", "Tallies", "Depletion"],
        "descriptor_types": ["PYTHON / C++"],
        "nextflow_cmd": "",
        "stars": 950,
    },
    {
        "id": "curated:fenicsx-fem",
        "name": "FEniCS/dolfinx",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "computational_physics",
        "domain_label": "Computational Physics",
        "category": "Partial Differential Equations (FEM)",
        "description": (
            "Next-generation finite element problem solving environment for solving PDEs in fluid, "
            "thermal, and structural mechanics."
        ),
        "url": "https://github.com/FEniCS/dolfinx",
        "authors": ["FEniCS Project"],
        "license": "LGPL-3.0",
        "included_modules": ["dolfinx.fem", "ufl", "basix", "petsc4py"],
        "descriptor_types": ["PYTHON / C++"],
        "nextflow_cmd": "",
        "stars": 1200,
    },
    {
        "id": "curated:qutip-quantum",
        "name": "qutip/qutip",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "computational_physics",
        "domain_label": "Computational Physics",
        "category": "Open Quantum Systems",
        "description": (
            "Quantum Toolbox in Python for simulating Lindblad master equations, Floquet dynamics, and "
            "quantum Monte Carlo trajectories."
        ),
        "url": "https://github.com/qutip/qutip",
        "authors": ["QuTiP Collaboration"],
        "license": "BSD-3-Clause",
        "included_modules": ["mesolve", "mcsolve", "sesolve", "wigner"],
        "descriptor_types": ["PYTHON"],
        "nextflow_cmd": "",
        "stars": 2000,
    },
    {
        "id": "curated:scipy-spectral-ode",
        "name": "scipy/scipy",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "computational_physics",
        "domain_label": "Computational Physics",
        "category": "Numerical Solvers & Spectral FFT",
        "description": (
            "Reference algorithms for adaptive ODE integration (RK45/DOP853/BDF), discrete Fourier "
            "transforms, optimization, and signal filtering."
        ),
        "url": "https://github.com/scipy/scipy",
        "authors": ["SciPy Community"],
        "license": "BSD-3-Clause",
        "included_modules": ["integrate.solve_ivp", "fft.rfft", "signal.savgol_filter", "optimize.curve_fit"],
        "descriptor_types": ["PYTHON"],
        "nextflow_cmd": "",
        "stars": 13600,
    },
    # --- Materials Science ---
    {
        "id": "curated:pymatgen-materials",
        "name": "materialsproject/pymatgen",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "materials_science",
        "domain_label": "Materials Science",
        "category": "Crystal Structure & Phase Stability",
        "description": (
            "Python Materials Genomics library for CIF/POSCAR parsing, symmetry analysis, XRD pattern "
            "simulation, and Birch-Murnaghan EOS fitting."
        ),
        "url": "https://github.com/materialsproject/pymatgen",
        "authors": ["Materials Project"],
        "license": "MIT",
        "included_modules": ["Structure", "SpacegroupAnalyzer", "XRDCalculator", "BirchMurnaghan"],
        "descriptor_types": ["PYTHON"],
        "nextflow_cmd": "",
        "stars": 2200,
    },
    {
        "id": "curated:ase-atoms",
        "name": "ase/ase",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "materials_science",
        "domain_label": "Materials Science",
        "category": "Atomistic Simulation Workflow",
        "description": (
            "Atomic Simulation Environment providing unified Python workflows for geometry "
            "optimization, EOS fitting, phonons, and DFT calculators."
        ),
        "url": "https://gitlab.com/ase/ase",
        "authors": ["ASE Developers"],
        "license": "LGPL-2.1",
        "included_modules": ["ase.Atoms", "EquationOfState", "BFGS", "Phonons"],
        "descriptor_types": ["PYTHON"],
        "nextflow_cmd": "",
        "stars": 950,
    },
    {
        "id": "curated:quantum-espresso",
        "name": "QEF/q-e",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "materials_science",
        "domain_label": "Materials Science",
        "category": "Plane-Wave DFT",
        "description": (
            "Integrated suite of open-source computer codes for electronic-structure calculations and "
            "materials modeling using plane waves and pseudopotentials."
        ),
        "url": "https://github.com/QEF/q-e",
        "authors": ["Quantum ESPRESSO Foundation"],
        "license": "GPL-2.0",
        "included_modules": ["pw.x", "ph.x", "dos.x", "bands.x"],
        "descriptor_types": ["FORTRAN / MPI"],
        "nextflow_cmd": "",
        "stars": 1400,
    },
    {
        "id": "curated:aiida-core",
        "name": "aiidateam/aiida-core",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "materials_science",
        "domain_label": "Materials Science",
        "category": "Reproducible Materials Provenance",
        "description": (
            "Workflow manager and provenance-graph engine designed for high-throughput computational "
            "materials science on HPC clusters."
        ),
        "url": "https://github.com/aiidateam/aiida-core",
        "authors": ["AiiDA Team"],
        "license": "MIT",
        "included_modules": ["WorkChain", "CalcJob", "ProvenanceGraph", "verdi"],
        "descriptor_types": ["PYTHON"],
        "nextflow_cmd": "",
        "stars": 720,
    },
    {
        "id": "curated:atomate2-dft",
        "name": "materialsproject/atomate2",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "materials_science",
        "domain_label": "Materials Science",
        "category": "High-Throughput DFT Flows",
        "description": (
            "Reusable computational materials workflows built with jobflow for electronic "
            "bandstructures, elastic tensors, and EOS convergence."
        ),
        "url": "https://github.com/materialsproject/atomate2",
        "authors": ["Materials Project"],
        "license": "BSD-3-Clause",
        "included_modules": ["DoubleRelaxMaker", "BandStructureMaker", "BulkModulusFlow"],
        "descriptor_types": ["PYTHON"],
        "nextflow_cmd": "",
        "stars": 380,
    },
    {
        "id": "curated:phonopy-lattice",
        "name": "phonopy/phonopy",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "materials_science",
        "domain_label": "Materials Science",
        "category": "Lattice Dynamics & Phonons",
        "description": (
            "Open-source package for phonon calculations at harmonic and quasi-harmonic levels, thermal "
            "expansion, and Helmholtz free energy."
        ),
        "url": "https://github.com/phonopy/phonopy",
        "authors": ["Phonopy Project"],
        "license": "BSD-3-Clause",
        "included_modules": ["phonopy-qha", "band-structure", "thermal-properties"],
        "descriptor_types": ["PYTHON"],
        "nextflow_cmd": "",
        "stars": 880,
    },
    # --- Scientific Data Science ---
    {
        "id": "curated:sklearn-pipeline",
        "name": "scikit-learn/scikit-learn",
        "source": "openml",
        "source_label": "OpenML / Scikit-Learn",
        "domain": "scientific_data_science",
        "domain_label": "Scientific Data Science",
        "category": "Cross-Validated ML Pipelines",
        "description": (
            "Composable scientific machine learning pipelines with leakage-free cross-validation, "
            "PCA/UMAP decomposition, and ensemble estimators."
        ),
        "url": "https://github.com/scikit-learn/scikit-learn",
        "authors": ["scikit-learn Developers"],
        "license": "BSD-3-Clause",
        "included_modules": ["Pipeline", "CrossValidate", "RandomForestRegressor", "PCA"],
        "descriptor_types": ["PYTHON / OPENML"],
        "nextflow_cmd": "",
        "stars": 62000,
    },
    {
        "id": "curated:statsmodels-stats",
        "name": "statsmodels/statsmodels",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "scientific_data_science",
        "domain_label": "Scientific Data Science",
        "category": "Statistical Modeling & FDR",
        "description": (
            "Statistical estimation, hypothesis tests, Benjamini-Hochberg FDR multiple-testing "
            "correction, mixed models, and time-series diagnostics."
        ),
        "url": "https://github.com/statsmodels/statsmodels",
        "authors": ["statsmodels Developers"],
        "license": "BSD-3-Clause",
        "included_modules": ["multipletests", "OLS", "MixedLM", "ttest_ind"],
        "descriptor_types": ["PYTHON"],
        "nextflow_cmd": "",
        "stars": 10600,
    },
    {
        "id": "curated:xgboost-tabular",
        "name": "dmlc/xgboost",
        "source": "openml",
        "source_label": "OpenML / DMLC",
        "domain": "scientific_data_science",
        "domain_label": "Scientific Data Science",
        "category": "Gradient Boosted Trees",
        "description": (
            "Regularized gradient boosting framework optimized for reproducible tabular regression, "
            "classification, and feature importance attribution."
        ),
        "url": "https://github.com/dmlc/xgboost",
        "authors": ["DMLC"],
        "license": "Apache-2.0",
        "included_modules": ["XGBClassifier", "XGBRegressor", "early_stopping", "gain_importance"],
        "descriptor_types": ["OPENML / PYTHON"],
        "nextflow_cmd": "",
        "stars": 26900,
    },
    {
        "id": "curated:pyg-graph-ml",
        "name": "pyg-team/pytorch_geometric",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "scientific_data_science",
        "domain_label": "Scientific Data Science",
        "category": "Graph Neural Networks",
        "description": (
            "Geometric deep learning extension library for PyTorch covering molecular graphs, crystal "
            "networks, and irregular point clouds."
        ),
        "url": "https://github.com/pyg-team/pytorch_geometric",
        "authors": ["PyG Team"],
        "license": "MIT",
        "included_modules": ["MessagePassing", "GCNConv", "SchNet", "DataLoader"],
        "descriptor_types": ["PYTHON"],
        "nextflow_cmd": "",
        "stars": 22500,
    },
    {
        "id": "curated:umap-embedding",
        "name": "lmcinnes/umap",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "scientific_data_science",
        "domain_label": "Scientific Data Science",
        "category": "Manifold Learning & Clustering",
        "description": (
            "Uniform Manifold Approximation and Projection for high-dimensional omics, spectroscopic, "
            "and chemical embedding visualization."
        ),
        "url": "https://github.com/lmcinnes/umap",
        "authors": ["Leland McInnes"],
        "license": "BSD-3-Clause",
        "included_modules": ["UMAP", "spectral_layout", "trustworthiness"],
        "descriptor_types": ["PYTHON"],
        "nextflow_cmd": "",
        "stars": 6800,
    },
    {
        "id": "curated:shap-explainability",
        "name": "shap/shap",
        "source": "github",
        "source_label": "GitHub Science",
        "domain": "scientific_data_science",
        "domain_label": "Scientific Data Science",
        "category": "Explainable ML Attribution",
        "description": (
            "Game-theoretic Shapley additive explanations for transparent feature attribution across "
            "scientific machine learning models."
        ),
        "url": "https://github.com/shap/shap",
        "authors": ["SHAP Contributors"],
        "license": "MIT",
        "included_modules": ["TreeExplainer", "PermutationExplainer", "summary_plot"],
        "descriptor_types": ["PYTHON"],
        "nextflow_cmd": "",
        "stars": 24000,
    },
]


def _disk_cache_path() -> Path:
    return Path(os.environ.get("SCIPLATFORM_HUB_CACHE_PATH", "data/hub_cache.json"))


def _disk_cache_get(key: str) -> Any | None:
    path = _disk_cache_path()
    try:
        if not path.is_file():
            return None
        with _CACHE_LOCK:
            raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return None
        entry = raw.get(key)
        if not isinstance(entry, dict):
            return None
        saved_at = float(entry.get("saved_at") or 0.0)
        if time.time() - saved_at > _DISK_CACHE_STALE_SECONDS:
            return None
        return entry.get("payload")
    except Exception:
        return None


def _disk_cache_set(key: str, payload: Any) -> None:
    path = _disk_cache_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with _CACHE_LOCK:
            data: dict[str, Any] = {}
            if path.is_file():
                try:
                    loaded = json.loads(path.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        data = loaded
                except Exception:
                    data = {}
            data[key] = {"saved_at": time.time(), "payload": payload}
            if len(data) > _DISK_CACHE_MAX_ENTRIES:
                sorted_keys = sorted(
                    data.keys(),
                    key=lambda k: float((data.get(k) or {}).get("saved_at") or 0.0),
                    reverse=True,
                )
                data = {k: data[k] for k in sorted_keys[:_DISK_CACHE_MAX_ENTRIES]}
            fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".hub_cache_", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump(data, fh)
                os.replace(tmp_name, path)
            except Exception:
                if os.path.exists(tmp_name):
                    os.unlink(tmp_name)
                raise
    except Exception:
        pass


def _cache_get(key: str) -> Any | None:
    now = time.monotonic()
    with _CACHE_LOCK:
        item = _TTL_CACHE.get(key)
        if item is None:
            return None
        ts, payload = item
        if now - ts > _CACHE_TTL_SECONDS:
            del _TTL_CACHE[key]
            return None
        return payload


def _cache_set(key: str, payload: Any) -> Any:
    with _CACHE_LOCK:
        _TTL_CACHE[key] = (time.monotonic(), payload)
    return payload


def clear_federated_cache() -> None:
    """Clear in-memory federated registry cache (mainly for deterministic tests)."""
    with _CACHE_LOCK:
        _TTL_CACHE.clear()


def _clean_description(raw: Any, fallback: str, max_len: int = 260) -> str:
    """Strip HTML tags, entities, and markdown badges from upstream registry README excerpts."""
    text = html.unescape(str(raw or "")).replace("\xa0", " ").strip()
    if not text:
        return fallback
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"#+\s*", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return fallback
    return text[: max_len - 3] + "..." if len(text) > max_len else text


def _infer_plugin_mapping(text: str) -> tuple[str, str, list[str]]:
    low = text.lower()
    if any(
        k in low
        for k in (
            "materials_science",
            "birch",
            "murnaghan",
            "equation of state",
            "bulk modulus",
            "dft",
            "espresso",
            "atomate",
        )
    ):
        return ("materials.birch_murnaghan_eos", "eos_csv", ["csv", "tsv"])
    if any(k in low for k in ("cif", "xrd", "diffraction", "lattice", "materials", "pymatgen", "phonopy", "ase.")):
        return ("materials.crystal_qc", "cif", ["cif"])
    if any(k in low for k in ("scaffold", "murcko", "smarts", "medchem")):
        return ("chem.scaffold_analysis", "smiles", ["smiles", "sdf", "mol"])
    if any(
        k in low
        for k in (
            "computational_chemistry",
            "molecule",
            "chem",
            "smiles",
            "ligand",
            "docking",
            "drug",
            "qsar",
            "adme",
            "rdkit",
            "openbabel",
            "deepchem",
        )
    ):
        return ("chem.mol_descriptors", "smiles", ["smiles", "sdf", "mol"])
    if any(k in low for k in ("fft", "fourier", "spectral", "spectroscopy", "signal")):
        return ("physics.spectral_fft", "signal_csv", ["csv", "tsv"])
    if any(k in low for k in ("ising", "monte carlo", "statistical mechanics", "openmc", "gromacs", "lammps")):
        return ("physics.monte_carlo_ising", "ising_json", ["json"])
    if any(
        k in low
        for k in ("computational_physics", "ode", "kinetics", "dynamical", "simulation", "solver", "fenics", "qutip")
    ):
        return ("physics.ode_solver", "ode_json", ["json"])
    if any(k in low for k in ("pca", "cluster", "kmeans", "umap", "dimensionality")):
        return ("datascience.dim_reduction", "pca_csv", ["csv", "tsv"])
    if any(
        k in low
        for k in (
            "scientific_data_science",
            "machine learning",
            "classification",
            "regression",
            "random forest",
            "scikit",
            "xgboost",
            "openml",
            "shap",
            "statsmodels",
        )
    ):
        return ("datascience.tabular_ml", "ml_csv", ["csv", "tsv"])
    if any(k in low for k in ("vcf", "variant", "snp", "somatic", "gatk", "clair", "exome", "sarek")):
        return ("compbio.variant_vcf_qc", "vcf", ["vcf"])
    if any(k in low for k in ("phylo", "msa", "align", "ortholog", "tree", "homolog", "upgma")):
        return ("compbio.msa_phylogeny", "msa_fasta", ["fasta"])
    if any(k in low for k in ("pathway", "enrichment", "ontology", "kegg", "reactome", "gsea")):
        return ("compbio.enrichment_ora", "ora_csv", ["csv", "tsv"])
    if any(
        k in low
        for k in (
            "protein",
            "pdb",
            "mmcif",
            "alphafold",
            "foldseek",
            "ramachandran",
            "biomolecular",
            "structural biology",
        )
    ):
        return ("compbio.structure_qc", "pdb", ["pdb", "mmcif"])
    if any(k in low for k in ("differential", "deseq", "expression", "rnaseq", "proteomic", "metabolom", "scanpy")):
        return ("compbio.tabular_stats", "bio_csv", ["csv", "tsv"])
    return ("compbio.nf_seq_pipeline", "fasta", ["fasta", "fastq"])


def _build_nfcore_logical_stages(
    name: str, full_name: str, tag_name: str, desc: str, modules: list[str]
) -> list[dict[str, Any]]:
    """Group alphabetical nf-core modules into logical scientific execution stages."""
    stage_defs: list[tuple[str, str, tuple[str, ...]]] = [
        (
            "Input Validation & Quality Control",
            "QC",
            ("fastqc", "nanoplot", "falco", "cat", "trimgalore", "fastp", "cutadapt", "bbduk", "seqtk"),
        ),
        (
            "Sequence Alignment, Mapping or Assembly",
            "ALIGN_MAP",
            ("star", "bowtie", "bwa", "minimap", "hisat", "salmon", "kallisto", "spades", "flye", "megahit", "rsem"),
        ),
        (
            "Quantification, Variant Calling & Metrics",
            "QUANT_CALL",
            (
                "bcftools",
                "gatk",
                "clair",
                "deepvariant",
                "samtools",
                "bedtools",
                "deseq",
                "featurecounts",
                "subread",
                "htseq",
                "picard",
                "qualimap",
                "stringtie",
                "freebayes",
            ),
        ),
        (
            "Quality Aggregation & Provenance Summary",
            "MULTIQC_REPORT",
            ("multiqc",),
        ),
    ]

    steps: list[dict[str, Any]] = []
    for title, op, tokens in stage_defs:
        hits = [m for m in modules if any(tok in m.lower() for tok in tokens)]
        if hits:
            step_num = len(steps) + 1
            preview = ", ".join(hits[:5]) + ("..." if len(hits) > 5 else "")
            steps.append(
                {
                    "step_number": step_num,
                    "step_id": f"nfcore-{name}-stage-{step_num}",
                    "title": title,
                    "action_type": "workflow_run",
                    "plugin_key": None,
                    "operation": op,
                    "description": f"Uses {full_name} ({tag_name}) modules: {preview}.",
                    "editable_params": {},
                }
            )

    if not steps:
        steps = [
            {
                "step_number": 1,
                "step_id": f"nfcore-{name}-1",
                "title": f"Execute {full_name} Pipeline",
                "action_type": "workflow_run",
                "plugin_key": None,
                "operation": full_name,
                "description": desc,
                "editable_params": {},
            },
            {
                "step_number": 2,
                "step_id": f"nfcore-{name}-2",
                "title": "Collect QC Summary & Provenance",
                "action_type": "reproducibility_audit",
                "plugin_key": None,
                "operation": "PROVENANCE_AUDIT",
                "description": f"Package outputs and parameters for {full_name} ({tag_name}).",
                "editable_params": {},
            },
        ]
    return steps


def _fetch_nfcore_catalog(query: str, domain: str, page: int, limit: int) -> tuple[int, list[dict[str, Any]]]:
    if domain not in {"all", "computational_biology"}:
        return (166, [])
    cached = _cache_get("nfcore:pipelines")
    if cached is None:
        resp = httpx.get(
            "https://raw.githubusercontent.com/nf-core/website/main/public/pipelines.json",
            timeout=5.0,
            follow_redirects=True,
            headers=_HEADERS,
        )
        resp.raise_for_status()
        payload = resp.json()
        raw_list = payload.get("remote_workflows", []) if isinstance(payload, dict) else []
        cached = _cache_set("nfcore:pipelines", raw_list)
        _disk_cache_set("nfcore:pipelines", raw_list)

    q = query.strip().lower()
    filtered_items: list[dict[str, Any]] = []
    for item in cached:
        name = str(item.get("name", ""))
        full_name = str(item.get("full_name", f"nf-core/{name}"))
        desc = _clean_description(item.get("description"), f"Community pipeline {full_name}.")
        topics = [str(t) for t in (item.get("topics") or [])]
        haystack = f"{name} {full_name} {desc} {' '.join(topics)}".lower()
        if q and q not in haystack:
            continue
        filtered_items.append(item)

    start = max(0, (page - 1) * limit)
    sliced = filtered_items[start : start + limit]
    matched: list[dict[str, Any]] = []
    for item in sliced:
        name = str(item.get("name", ""))
        full_name = str(item.get("full_name", f"nf-core/{name}"))
        desc = _clean_description(item.get("description"), f"Community pipeline {full_name}.")
        topics = [str(t) for t in (item.get("topics") or [])]
        haystack = f"{name} {full_name} {desc} {' '.join(topics)}".lower()

        releases = item.get("releases") or []
        fallback_rel: dict[str, Any] = releases[0] if releases else {}
        latest_rel: dict[str, Any] = next((r for r in releases if r.get("tag_name") != "dev"), fallback_rel)
        tag_name = str(latest_rel.get("tag_name") or "latest")
        comps = latest_rel.get("components") or {}
        modules = [str(m) for m in (comps.get("modules") or [])]
        steps = _build_nfcore_logical_stages(name, full_name, tag_name, desc, modules)

        plugin_key, sample_key, formats = _infer_plugin_mapping(haystack)
        matched.append(
            {
                "id": f"nfcore:{name}",
                "name": full_name,
                "source": "nf-core",
                "source_label": "nf-core DSL2",
                "domain": "computational_biology",
                "domain_label": "Computational Biology",
                "category": (topics[0].replace("-", " ").title() if topics else "Nextflow DSL2 Pipeline"),
                "description": desc,
                "verification_status": "community_verified",
                "verification_tier": "community_published",
                "validation_level": 4,
                "execution_mode": "nextflow_community",
                "url": f"https://nf-co.re/{name}/{tag_name}",
                "doi": "",
                "authors": ["nf-core community"],
                "license": "MIT",
                "included_modules": modules[:18],
                "descriptor_types": ["NEXTFLOW"],
                "nextflow_cmd": f"nextflow run {full_name} -r {tag_name} -profile test,docker",
                "stars": int(item.get("stargazers_count") or 0),
                "version": tag_name,
                "primary_plugin_key": plugin_key,
                "sample_key": sample_key,
                "accepted_formats": formats,
                "recommended_databases": ["nf-core Official", "AWS iGenomes", "NCBI"],
                "default_params": {},
                "steps": steps,
            }
        )

    return (len(cached), matched)


def _fetch_trs_registry(
    source: str,
    base_url: str,
    source_label: str,
    query: str,
    domain: str,
    page: int,
    limit: int,
) -> list[dict[str, Any]]:
    if domain not in {"all", "computational_biology"}:
        return []
    q_clean = query.strip()
    cache_key = f"{source}:{q_clean}:{page}:{limit}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return list(cached)

    offset = max(0, (page - 1) * limit)
    qs = f"limit={limit}&offset={offset}" if offset > 0 else f"limit={limit}"
    if q_clean:
        qs += f"&description={quote_plus(q_clean)}"
    resp = httpx.get(f"{base_url}?{qs}", timeout=5.0, follow_redirects=True, headers=_HEADERS)
    resp.raise_for_status()
    rows = resp.json()
    if not isinstance(rows, list):
        return []

    out: list[dict[str, Any]] = []
    for item in rows[:limit]:
        tid = str(item.get("id") or "")
        name = str(item.get("name") or tid)
        desc = _clean_description(item.get("description"), f"{source_label} registered workflow.")
        org = str(item.get("organization") or source_label)
        versions = item.get("versions") or []
        latest_ver = versions[-1] if versions else {}
        ver_name = str(latest_ver.get("name") or "latest")
        desc_types = [str(d) for d in (latest_ver.get("descriptor_type") or [])] or ["WORKFLOW"]
        item_url = str(item.get("url") or base_url)
        plugin_key, sample_key, formats = _infer_plugin_mapping(f"{name} {desc}")

        out.append(
            {
                "id": f"{source}:{tid}",
                "name": name,
                "source": source,
                "source_label": source_label,
                "domain": "computational_biology",
                "domain_label": org,
                "category": f"{'/'.join(desc_types)} Standard",
                "description": desc,
                "verification_status": "ga4gh_trs_registered",
                "verification_tier": "community_published",
                "validation_level": 3,
                "execution_mode": "external_trs",
                "url": item_url,
                "doi": "",
                "authors": [org],
                "license": "Open Science",
                "included_modules": [],
                "descriptor_types": desc_types,
                "nextflow_cmd": "",
                "stars": 0,
                "version": ver_name,
                "primary_plugin_key": plugin_key,
                "sample_key": sample_key,
                "accepted_formats": formats,
                "recommended_databases": [source_label, org],
                "default_params": {},
                "steps": [
                    {
                        "step_number": 1,
                        "step_id": f"{source}-{tid[:12]}-{len(out)}-1",
                        "title": f"Execute {name} ({'/'.join(desc_types)})",
                        "action_type": "workflow_run",
                        "plugin_key": None,
                        "operation": desc_types[0],
                        "description": desc,
                        "editable_params": {},
                    },
                    {
                        "step_number": 2,
                        "step_id": f"{source}-{tid[:12]}-{len(out)}-2",
                        "title": "Package RO-Crate & Provenance",
                        "action_type": "reproducibility_audit",
                        "plugin_key": None,
                        "operation": "PROVENANCE_AUDIT",
                        "description": f"Imported from {source_label} (v{ver_name}).",
                        "editable_params": {},
                    },
                ],
            }
        )

    _cache_set(cache_key, out)
    _disk_cache_set(cache_key, out)
    return out


def _fetch_biotools(query: str, domain: str, page: int, limit: int) -> tuple[int, list[dict[str, Any]]]:
    if domain not in {"all", "computational_biology"}:
        return (35592, [])
    q_clean = query.strip()
    cache_key = f"biotools:{q_clean}:{page}:{limit}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached  # type: ignore[no-any-return]

    url = f"https://bio.tools/api/tool/?format=json&page={page}"
    if q_clean:
        url += f"&q={quote_plus(q_clean)}"
    resp = httpx.get(url, timeout=5.0, follow_redirects=True, headers=_HEADERS)
    resp.raise_for_status()
    payload = resp.json()
    total_count = int(payload.get("count") or 35592)
    items = payload.get("list") or []

    out: list[dict[str, Any]] = []
    for item in items[:limit]:
        bt_id = str(item.get("biotoolsID") or "")
        name = str(item.get("name") or bt_id)
        desc = _clean_description(item.get("description"), f"Curated tool '{name}' in ELIXIR bio.tools.")
        topics = [str(t.get("term")) for t in (item.get("topic") or []) if isinstance(t, dict) and t.get("term")]
        funcs = item.get("function") or []
        steps: list[dict[str, Any]] = []
        for idx, fn in enumerate(funcs[:4], start=1):
            if not isinstance(fn, dict):
                continue
            ops = [str(o.get("term")) for o in (fn.get("operation") or []) if isinstance(o, dict) and o.get("term")]
            op_label = ", ".join(ops) if ops else f"Operation {idx}"
            note = _clean_description(fn.get("note") or desc, f"Perform {op_label} with {name}.", max_len=220)
            steps.append(
                {
                    "step_number": idx,
                    "step_id": f"biotools-{bt_id}-{idx}",
                    "title": op_label,
                    "action_type": "workflow_run",
                    "plugin_key": None,
                    "operation": op_label.upper().replace(" ", "_"),
                    "description": note,
                    "editable_params": {},
                }
            )
        if not steps:
            steps.append(
                {
                    "step_number": 1,
                    "step_id": f"biotools-{bt_id}-1",
                    "title": f"Run {name} Analysis",
                    "action_type": "workflow_run",
                    "plugin_key": None,
                    "operation": "BIOTOOLS_OP",
                    "description": desc,
                    "editable_params": {},
                }
            )

        plugin_key, sample_key, formats = _infer_plugin_mapping(f"{name} {desc} {' '.join(topics)}")
        homepage = str(item.get("homepage") or f"https://bio.tools/{bt_id}")
        out.append(
            {
                "id": f"biotools:{bt_id}",
                "name": name,
                "source": "biotools",
                "source_label": "ELIXIR bio.tools",
                "domain": "computational_biology",
                "domain_label": topics[0] if topics else "Life Sciences",
                "category": topics[1] if len(topics) > 1 else (topics[0] if topics else "Curated Tool"),
                "description": desc,
                "verification_status": "elixir_curated",
                "verification_tier": "community_published",
                "validation_level": 3,
                "execution_mode": "external_trs",
                "url": homepage,
                "doi": "",
                "authors": ["ELIXIR Registry"],
                "license": "Open Source",
                "included_modules": [s["title"] for s in steps],
                "descriptor_types": ["ELIXIR"],
                "nextflow_cmd": "",
                "stars": 0,
                "version": "registry",
                "primary_plugin_key": plugin_key,
                "sample_key": sample_key,
                "accepted_formats": formats,
                "recommended_databases": ["ELIXIR bio.tools", *topics[:2]],
                "default_params": {},
                "steps": steps,
            }
        )

    res = (total_count, out)
    _cache_set(cache_key, res)
    _disk_cache_set(cache_key, {"total": total_count, "items": out})
    return res


def _fetch_zenodo_software(query: str, domain: str, page: int, limit: int) -> tuple[int, list[dict[str, Any]]]:
    """Search Zenodo CERN open-science software/workflow records across ALL 5 domains."""
    q_clean = query.strip()
    dom_hint = _ZENODO_DOMAIN_HINTS.get(domain, _ZENODO_DOMAIN_HINTS["all"])
    effective_q = f"({q_clean}) AND {dom_hint}" if (q_clean and domain != "all") else (q_clean or dom_hint)
    cache_key = f"zenodo:{domain}:{q_clean}:{page}:{limit}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached  # type: ignore[no-any-return]

    url = f"https://zenodo.org/api/records?type=software&size={limit}&page={page}&q={quote_plus(effective_q)}"
    resp = httpx.get(url, timeout=8.0, follow_redirects=True, headers=_HEADERS)
    resp.raise_for_status()
    payload = resp.json()
    hits_obj = payload.get("hits") or {}
    if "hits" not in hits_obj and "list" in payload:
        return (98000, [])
    total_count = int(hits_obj.get("total") or 98000)
    rows = hits_obj.get("hits") or []

    out: list[dict[str, Any]] = []
    for hit in rows[:limit]:
        rec_id = str(hit.get("id") or "")
        meta = hit.get("metadata") or {}
        links = hit.get("links") or {}
        title = str(meta.get("title") or f"Zenodo Record {rec_id}")
        desc = _clean_description(meta.get("description"), "DOI-archived open-science software workflow on Zenodo.")
        doi = str(meta.get("doi") or hit.get("doi") or "")
        ver = str(meta.get("version") or "latest")
        lic_obj = meta.get("license") or {}
        license_id = str(lic_obj.get("id") if isinstance(lic_obj, dict) else lic_obj or "Open Science")
        creators = [str(c.get("name")) for c in (meta.get("creators") or []) if isinstance(c, dict) and c.get("name")][
            :3
        ]
        keywords = [str(k) for k in (meta.get("keywords") or [])][:6]
        record_url = str(links.get("self_html") or links.get("doi") or f"https://zenodo.org/records/{rec_id}")

        mapped_domain = domain if domain in _DOMAIN_LABELS else "all"
        plugin_key, sample_key, formats = _infer_plugin_mapping(f"{title} {desc} {' '.join(keywords)} {mapped_domain}")
        domain_label = _DOMAIN_LABELS.get(mapped_domain, "Cross-Disciplinary Science")

        out.append(
            {
                "id": f"zenodo:{rec_id}",
                "name": title,
                "source": "zenodo",
                "source_label": "Zenodo Open Science",
                "domain": mapped_domain if mapped_domain != "all" else "scientific_data_science",
                "domain_label": domain_label,
                "category": keywords[0] if keywords else "DOI Software Release",
                "description": desc,
                "verification_status": "doi_published",
                "verification_tier": "community_published",
                "validation_level": 3,
                "execution_mode": "external_trs",
                "url": record_url,
                "doi": doi,
                "authors": creators or ["Zenodo Contributors"],
                "license": license_id,
                "included_modules": keywords,
                "descriptor_types": ["DOI / SOFTWARE"],
                "nextflow_cmd": "",
                "stars": 0,
                "version": ver,
                "primary_plugin_key": plugin_key,
                "sample_key": sample_key,
                "accepted_formats": formats,
                "recommended_databases": ["Zenodo CERN Archive", *(keywords[:2] if keywords else ["Open Science"])],
                "default_params": {},
                "steps": [
                    {
                        "step_number": 1,
                        "step_id": f"zenodo-{rec_id}-1",
                        "title": f"Configure {title[:60]}",
                        "action_type": "workflow_run",
                        "plugin_key": None,
                        "operation": "ZENODO_WORKFLOW",
                        "description": desc,
                        "editable_params": {},
                    },
                    {
                        "step_number": 2,
                        "step_id": f"zenodo-{rec_id}-2",
                        "title": "Verify Citation DOI & Provenance",
                        "action_type": "reproducibility_audit",
                        "plugin_key": None,
                        "operation": "PROVENANCE_AUDIT",
                        "description": f"Archived on Zenodo CERN ({f'DOI: {doi}' if doi else record_url}).",
                        "editable_params": {},
                    },
                ],
            }
        )

    res = (total_count, out)
    _cache_set(cache_key, res)
    _disk_cache_set(cache_key, {"total": total_count, "items": out})
    return res


def _fetch_github_science(query: str, domain: str, page: int, limit: int) -> tuple[int, list[dict[str, Any]]]:
    """Query GitHub scientific topic repositories across all 5 research domains."""
    q_clean = query.strip()
    topic_expr = _GITHUB_DOMAIN_QUERIES.get(domain, _GITHUB_DOMAIN_QUERIES["all"])
    effective_q = f"{q_clean} ({topic_expr})" if q_clean else topic_expr
    cache_key = f"github:{domain}:{q_clean}:{page}:{limit}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached  # type: ignore[no-any-return]

    url = (
        f"https://api.github.com/search/repositories"
        f"?q={quote_plus(effective_q)}&sort=stars&order=desc&per_page={limit}&page={page}"
    )
    resp = httpx.get(url, timeout=5.0, follow_redirects=True, headers=_HEADERS)
    resp.raise_for_status()
    payload = resp.json()
    if not isinstance(payload, dict) or "items" not in payload:
        return (12000, [])
    total_count = int(payload.get("total_count") or 12000)
    rows = payload.get("items") or []

    out: list[dict[str, Any]] = []
    for repo in rows[:limit]:
        if not isinstance(repo, dict):
            continue
        full_name = str(repo.get("full_name") or repo.get("name") or "")
        if not full_name:
            continue
        desc = _clean_description(repo.get("description"), f"Open-science workflow repository {full_name}.")
        topics = [str(t) for t in (repo.get("topics") or [])][:6]
        owner = str((repo.get("owner") or {}).get("login") or full_name.split("/")[0])
        lic = str(((repo.get("license") or {}).get("spdx_id")) or "Open Source")
        if lic == "NOASSERTION":
            lic = "Open Source"
        stars = int(repo.get("stargazers_count") or 0)
        repo_url = str(repo.get("html_url") or f"https://github.com/{full_name}")
        lang = str(repo.get("language") or "Python").upper()
        mapped_domain = domain if domain in _DOMAIN_LABELS else "scientific_data_science"
        plugin_key, sample_key, formats = _infer_plugin_mapping(
            f"{full_name} {desc} {' '.join(topics)} {mapped_domain}"
        )
        domain_label = _DOMAIN_LABELS.get(mapped_domain, "Scientific Software")

        out.append(
            {
                "id": f"github:{full_name}",
                "name": full_name,
                "source": "github",
                "source_label": "GitHub Science",
                "domain": mapped_domain,
                "domain_label": domain_label,
                "category": (topics[0].replace("-", " ").title() if topics else f"{lang} Workflow"),
                "description": desc,
                "verification_status": "open_source_repository",
                "verification_tier": "community_published",
                "validation_level": 3,
                "execution_mode": "external_trs",
                "url": repo_url,
                "doi": "",
                "authors": [owner],
                "license": lic,
                "included_modules": topics or [lang.lower()],
                "descriptor_types": [lang, "GITHUB"],
                "nextflow_cmd": f"nextflow run {full_name}" if "nextflow" in topics else "",
                "stars": stars,
                "version": str(repo.get("default_branch") or "main"),
                "primary_plugin_key": plugin_key,
                "sample_key": sample_key,
                "accepted_formats": formats,
                "recommended_databases": ["GitHub Open Science", *(topics[:2] if topics else [lang])],
                "default_params": {},
                "steps": [
                    {
                        "step_number": 1,
                        "step_id": f"gh-{full_name.replace('/', '-')[:30]}-1",
                        "title": f"Inspect & Run {full_name.split('/')[-1]}",
                        "action_type": "workflow_run",
                        "plugin_key": None,
                        "operation": "GITHUB_SCI_WORKFLOW",
                        "description": desc,
                        "editable_params": {},
                    },
                    {
                        "step_number": 2,
                        "step_id": f"gh-{full_name.replace('/', '-')[:30]}-2",
                        "title": "Record Repository & Checksum Provenance",
                        "action_type": "reproducibility_audit",
                        "plugin_key": None,
                        "operation": "PROVENANCE_AUDIT",
                        "description": f"Source repository: {repo_url} ({stars:,} stars, {lic}).",
                        "editable_params": {},
                    },
                ],
            }
        )

    res = (total_count, out)
    _cache_set(cache_key, res)
    _disk_cache_set(cache_key, {"total": total_count, "items": out})
    return res


def _fetch_openml_flows(query: str, domain: str, page: int, limit: int) -> tuple[int, list[dict[str, Any]]]:
    """Query OpenML public reproducible machine learning flows (17,000+ flows)."""
    if domain not in {"all", "scientific_data_science"}:
        return (17000, [])
    q_clean = query.strip().lower()
    cache_key = f"openml:{q_clean}:{page}:{limit}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached  # type: ignore[no-any-return]

    fetch_limit = limit if not q_clean else min(60, limit * 3)
    offset = max(0, (page - 1) * limit)
    url = f"https://www.openml.org/api/v1/json/flow/list/limit/{fetch_limit}/offset/{offset}"
    resp = httpx.get(url, timeout=5.0, follow_redirects=True, headers=_HEADERS)
    resp.raise_for_status()
    payload = resp.json()
    flows_wrap = payload.get("flows") if isinstance(payload, dict) else None
    if not isinstance(flows_wrap, dict):
        return (17000, [])
    rows = flows_wrap.get("flow") or []

    out: list[dict[str, Any]] = []
    for flow in rows:
        if not isinstance(flow, dict):
            continue
        fid = str(flow.get("id") or "")
        name = str(flow.get("name") or flow.get("full_name") or f"OpenML Flow {fid}")
        full_name = str(flow.get("full_name") or name)
        if q_clean and q_clean not in full_name.lower() and q_clean not in name.lower():
            continue
        ver = str(flow.get("version") or "1")
        short_name = name.split(".")[-1] if "." in name else name
        desc = (
            f"Reproducible OpenML computational flow '{full_name}' (v{ver}) "
            "tracked with standardized parameter provenance."
        )
        plugin_key, sample_key, formats = _infer_plugin_mapping(f"machine learning {full_name}")
        flow_url = f"https://www.openml.org/f/{fid}" if fid else "https://www.openml.org/search?type=flow"

        out.append(
            {
                "id": f"openml:{fid or len(out)}",
                "name": full_name[:85],
                "source": "openml",
                "source_label": "OpenML Flow",
                "domain": "scientific_data_science",
                "domain_label": "Scientific Data Science",
                "category": "Reproducible ML Flow",
                "description": desc,
                "verification_status": "openml_archived",
                "verification_tier": "community_published",
                "validation_level": 3,
                "execution_mode": "external_trs",
                "url": flow_url,
                "doi": "",
                "authors": ["OpenML Community"],
                "license": "BSD-3-Clause",
                "included_modules": [short_name],
                "descriptor_types": ["OPENML"],
                "nextflow_cmd": "",
                "stars": 0,
                "version": ver,
                "primary_plugin_key": plugin_key,
                "sample_key": sample_key,
                "accepted_formats": formats,
                "recommended_databases": ["OpenML Registry", "scikit-learn"],
                "default_params": {},
                "steps": [
                    {
                        "step_number": 1,
                        "step_id": f"openml-{fid}-1",
                        "title": f"Configure {short_name} Estimator",
                        "action_type": "workflow_run",
                        "plugin_key": None,
                        "operation": "OPENML_FLOW",
                        "description": desc,
                        "editable_params": {},
                    },
                    {
                        "step_number": 2,
                        "step_id": f"openml-{fid}-2",
                        "title": "Run Cross-Validation & Provenance Check",
                        "action_type": "reproducibility_audit",
                        "plugin_key": None,
                        "operation": "PROVENANCE_AUDIT",
                        "description": f"OpenML archived flow URI: {flow_url}.",
                        "editable_params": {},
                    },
                ],
            }
        )
        if len(out) >= limit:
            break

    res = (17000, out)
    _cache_set(cache_key, res)
    _disk_cache_set(cache_key, {"total": 17000, "items": out})
    return res


def _materialize_curated_item(entry: dict[str, Any]) -> dict[str, Any]:
    name = str(entry["name"])
    desc = str(entry["description"])
    domain = str(entry["domain"])
    modules = list(entry.get("included_modules") or [])
    plugin_key, sample_key, formats = _infer_plugin_mapping(f"{name} {desc} {' '.join(modules)} {domain}")
    short_id = re.sub(r"[^a-zA-Z0-9_-]", "-", str(entry["id"]))[:28]
    return {
        "id": entry["id"],
        "name": name,
        "source": entry["source"],
        "source_label": entry["source_label"],
        "domain": domain,
        "domain_label": entry["domain_label"],
        "category": entry["category"],
        "description": desc,
        "verification_status": "community_curated",
        "verification_tier": "community_published",
        "validation_level": 4 if entry["source"] == "nf-core" else 3,
        "execution_mode": "nextflow_community" if entry["source"] == "nf-core" else "external_trs",
        "url": entry["url"],
        "doi": "",
        "authors": list(entry.get("authors") or ["Open Science Consortium"]),
        "license": str(entry.get("license") or "Open Source"),
        "included_modules": modules,
        "descriptor_types": list(entry.get("descriptor_types") or ["WORKFLOW"]),
        "nextflow_cmd": str(entry.get("nextflow_cmd") or ""),
        "stars": int(entry.get("stars") or 0),
        "version": "reference",
        "primary_plugin_key": plugin_key,
        "sample_key": sample_key,
        "accepted_formats": formats,
        "recommended_databases": [entry["source_label"], *modules[:2]],
        "default_params": {},
        "steps": [
            {
                "step_number": 1,
                "step_id": f"{short_id}-1",
                "title": f"Configure {name}",
                "action_type": "workflow_run",
                "plugin_key": None,
                "operation": "COMMUNITY_WORKFLOW",
                "description": desc,
                "editable_params": {},
            },
            {
                "step_number": 2,
                "step_id": f"{short_id}-2",
                "title": "Validate Reference Outputs & Provenance",
                "action_type": "reproducibility_audit",
                "plugin_key": None,
                "operation": "PROVENANCE_AUDIT",
                "description": (
                    f"Published upstream reference ({entry['url']}). "
                    "Use Run Prototype Locally to test on clean-room SciPlatform engine."
                ),
                "editable_params": {},
            },
        ],
    }


def list_curated_reference_workflows() -> list[dict[str, Any]]:
    """Return all normalized curated global reference workflows across the 5 scientific domains."""
    return [_materialize_curated_item(entry) for entry in _CURATED_REFERENCE_WORKFLOWS]


def _curated_fallback_items(query: str, source: str, domain: str, page: int, limit: int) -> list[dict[str, Any]]:
    q = query.strip().lower()
    src = source.strip().lower()
    dom = domain.strip().lower()
    matches: list[dict[str, Any]] = []
    for entry in _CURATED_REFERENCE_WORKFLOWS:
        if dom != "all" and entry["domain"] != dom:
            continue
        if src not in {"all", "zenodo", "biotools", "workflowhub", "dockstore"} and entry["source"] != src:
            continue
        haystack = " ".join(
            [
                str(entry["name"]),
                str(entry["category"]),
                str(entry["description"]),
                " ".join(entry.get("included_modules") or []),
            ]
        ).lower()
        if q and q not in haystack:
            continue
        matches.append(_materialize_curated_item(entry))
    # Broaden to domain matches if tight query misses so users never hit an empty wall
    if not matches and q:
        for entry in _CURATED_REFERENCE_WORKFLOWS:
            if dom != "all" and entry["domain"] != dom:
                continue
            matches.append(_materialize_curated_item(entry))
    start = max(0, (page - 1) * limit)
    return matches[start : start + limit]


def _local_to_hub_items(query: str, domain: str, limit: int) -> list[dict[str, Any]]:
    local_rows = list_universal_workflows(domain=domain, search=query)
    out: list[dict[str, Any]] = []
    for item in local_rows[:limit]:
        lvl = int(item.get("validation_level") or 3)
        out.append(
            {
                **item,
                "source": "local",
                "source_label": "Built-In Verified",
                "verification_tier": "benchmarked_l4" if lvl >= 4 else "reference_l3",
                "execution_mode": "instant_local",
                "url": "",
                "doi": "",
                "authors": ["SciPlatform Clean-Room Suite"],
                "license": "Apache-2.0",
                "included_modules": [],
                "descriptor_types": ["SCIPLATFORM"],
                "nextflow_cmd": "",
                "stars": 0,
                "version": "5.2.0",
            }
        )
    return out


def search_federated_workflows(
    query: str = "",
    source: str = "all",
    domain: str = "all",
    limit: int = 30,
    page: int = 1,
    allow_network: bool = True,
) -> dict[str, Any]:
    """Search 60 ready workflows + 150,000+ federated global workflows across 7 registries & all 5 domains."""
    src = (source or "all").strip().lower()
    dom = (domain or "all").strip().lower()
    capped = max(1, min(int(limit), 60))
    page_num = max(1, int(page))
    local_total = len(list_universal_workflows())

    local_items = _local_to_hub_items(query, dom, capped) if src in {"all", "local"} and page_num == 1 else []

    nf_count = 166
    biotools_count = 35592
    zenodo_count = 98000
    github_count = 14127
    openml_count = 17000

    nf_items: list[dict[str, Any]] = []
    wh_items: list[dict[str, Any]] = []
    ds_items: list[dict[str, Any]] = []
    bt_items: list[dict[str, Any]] = []
    zen_items: list[dict[str, Any]] = []
    gh_items: list[dict[str, Any]] = []
    oml_items: list[dict[str, Any]] = []
    errors: dict[str, str] = {}
    registry_status: dict[str, str] = {}

    if allow_network and src != "local":
        per_src_limit = capped if src != "all" else max(4, min(8, capped // 4))
        with ThreadPoolExecutor(max_workers=7) as pool:
            f_gh = (
                pool.submit(_fetch_github_science, query, dom, page_num, per_src_limit)
                if src in {"all", "github"}
                else None
            )
            f_nf = (
                pool.submit(_fetch_nfcore_catalog, query, dom, page_num, per_src_limit)
                if src in {"all", "nf-core"}
                else None
            )
            f_zen = (
                pool.submit(_fetch_zenodo_software, query, dom, page_num, per_src_limit)
                if src in {"all", "zenodo"}
                else None
            )
            f_bt = (
                pool.submit(_fetch_biotools, query, dom, page_num, per_src_limit)
                if src in {"all", "biotools"}
                else None
            )
            f_oml = (
                pool.submit(_fetch_openml_flows, query, dom, page_num, per_src_limit)
                if src in {"all", "openml"}
                else None
            )
            f_wh = (
                pool.submit(
                    _fetch_trs_registry,
                    "workflowhub",
                    "https://workflowhub.eu/ga4gh/trs/v2/tools",
                    "WorkflowHub.eu",
                    query,
                    dom,
                    page_num,
                    per_src_limit,
                )
                if src in {"all", "workflowhub"}
                else None
            )
            f_ds = (
                pool.submit(
                    _fetch_trs_registry,
                    "dockstore",
                    "https://dockstore.org/api/ga4gh/trs/v2/tools",
                    "Dockstore",
                    query,
                    dom,
                    page_num,
                    per_src_limit,
                )
                if src in {"all", "dockstore"}
                else None
            )

            q_clean = query.strip()
            if f_gh is not None:
                try:
                    github_count, gh_items = f_gh.result(timeout=6.0)
                    registry_status["github"] = "live"
                except Exception as exc:
                    disk = _disk_cache_get(f"github:{dom}:{q_clean}:{page_num}:{per_src_limit}")
                    if isinstance(disk, dict) and disk.get("items"):
                        github_count = int(disk.get("total") or github_count)
                        gh_items = list(disk["items"])
                        registry_status["github"] = "cached"
                    else:
                        errors["github"] = str(exc)
                        registry_status["github"] = "error"

            if f_nf is not None:
                try:
                    nf_count, nf_items = f_nf.result(timeout=6.0)
                    registry_status["nf-core"] = "live"
                except Exception as exc:
                    errors["nf-core"] = str(exc)
                    registry_status["nf-core"] = "error"

            if f_zen is not None:
                try:
                    zenodo_count, zen_items = f_zen.result(timeout=9.0)
                    registry_status["zenodo"] = "live"
                except Exception as exc:
                    disk = _disk_cache_get(f"zenodo:{dom}:{q_clean}:{page_num}:{per_src_limit}")
                    if isinstance(disk, dict) and disk.get("items"):
                        zenodo_count = int(disk.get("total") or zenodo_count)
                        zen_items = list(disk["items"])
                        registry_status["zenodo"] = "cached"
                    else:
                        errors["zenodo"] = str(exc)
                        registry_status["zenodo"] = "error"

            if f_bt is not None:
                try:
                    biotools_count, bt_items = f_bt.result(timeout=6.0)
                    registry_status["biotools"] = "live"
                except Exception as exc:
                    disk = _disk_cache_get(f"biotools:{q_clean}:{page_num}:{per_src_limit}")
                    if isinstance(disk, dict) and disk.get("items"):
                        biotools_count = int(disk.get("total") or biotools_count)
                        bt_items = list(disk["items"])
                        registry_status["biotools"] = "cached"
                    else:
                        errors["biotools"] = str(exc)
                        registry_status["biotools"] = "error"

            if f_oml is not None:
                try:
                    openml_count, oml_items = f_oml.result(timeout=6.0)
                    registry_status["openml"] = "live"
                except Exception as exc:
                    disk = _disk_cache_get(f"openml:{q_clean.lower()}:{page_num}:{per_src_limit}")
                    if isinstance(disk, dict) and disk.get("items"):
                        openml_count = int(disk.get("total") or openml_count)
                        oml_items = list(disk["items"])
                        registry_status["openml"] = "cached"
                    else:
                        errors["openml"] = str(exc)
                        registry_status["openml"] = "error"

            if f_wh is not None:
                try:
                    wh_items = f_wh.result(timeout=6.0)
                    registry_status["workflowhub"] = "live"
                except Exception as exc:
                    disk = _disk_cache_get(f"workflowhub:{q_clean}:{page_num}:{per_src_limit}")
                    if isinstance(disk, list) and disk:
                        wh_items = list(disk)
                        registry_status["workflowhub"] = "cached"
                    else:
                        errors["workflowhub"] = str(exc)
                        registry_status["workflowhub"] = "error"

            if f_ds is not None:
                try:
                    ds_items = f_ds.result(timeout=6.0)
                    registry_status["dockstore"] = "live"
                except Exception as exc:
                    disk = _disk_cache_get(f"dockstore:{q_clean}:{page_num}:{per_src_limit}")
                    if isinstance(disk, list) and disk:
                        ds_items = list(disk)
                        registry_status["dockstore"] = "cached"
                    else:
                        errors["dockstore"] = str(exc)
                        registry_status["dockstore"] = "error"

    if src == "local":
        combined = local_items[:capped]
    elif src == "github":
        combined = gh_items[:capped]
    elif src == "nf-core":
        combined = nf_items[:capped]
    elif src == "workflowhub":
        combined = wh_items[:capped]
    elif src == "dockstore":
        combined = ds_items[:capped]
    elif src == "biotools":
        combined = bt_items[:capped]
    elif src == "zenodo":
        combined = zen_items[:capped]
    elif src == "openml":
        combined = oml_items[:capped]
    else:
        # Round-robin interleave across active registries so every domain gets balanced diversity
        pools = [nf_items, gh_items, zen_items, ds_items, oml_items, bt_items, wh_items]
        interleaved: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        max_len = max((len(p) for p in pools), default=0)
        for i in range(max_len):
            for p in pools:
                if i < len(p) and p[i]["id"] not in seen_ids:
                    seen_ids.add(p[i]["id"])
                    interleaved.append(p[i])
        if len(interleaved) < 4:
            for item in _curated_fallback_items(query, src, dom, page_num, 6):
                if item["id"] not in seen_ids:
                    seen_ids.add(item["id"])
                    interleaved.append(item)
            registry_status["curated_reference"] = "fallback"
        for item in local_items[:4]:
            if item["id"] not in seen_ids:
                seen_ids.add(item["id"])
                interleaved.append(item)
        combined = interleaved[:capped]

    # Curated reference fallback when single registry / offline mode yields too few external items
    if src != "local" and len(combined) < 4:
        seen = {item["id"] for item in combined}
        for item in _curated_fallback_items(query, src, dom, page_num, max(4, capped - len(combined))):
            if item["id"] not in seen:
                seen.add(item["id"])
                combined.append(item)
        combined = combined[:capped]
        registry_status["curated_reference"] = "fallback"

    has_more = (
        src != "local" and len(combined) > 0 and (len(combined) >= min(capped, 6) or (page_num == 1 and src == "all"))
    )

    biotools_index = biotools_count if not query.strip() else max(35592, biotools_count)
    zenodo_index = zenodo_count if not query.strip() else max(98000, zenodo_count)
    github_index = github_count if not query.strip() else max(14127, github_count)
    openml_index = openml_count if not query.strip() else max(17000, openml_count)

    return {
        "query": query,
        "source": src,
        "domain": dom,
        "page": page_num,
        "limit": capped,
        "has_more": has_more,
        "registry_status": registry_status,
        "counts": {
            "local_instant": local_total,
            "nf_core": nf_count,
            "biotools_total": biotools_index,
            "biotools_matched": biotools_count,
            "zenodo_total": zenodo_index,
            "zenodo_matched": zenodo_count,
            "github_total": github_index,
            "openml_total": openml_index,
            "workflowhub_trs": "live_ga4gh_trs_v2",
            "dockstore_trs": "live_ga4gh_trs_v2",
            "combined_display": "150,000+",
        },
        "source_errors": errors,
        "results": combined,
    }
