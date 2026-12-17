"""Pydantic v2 API request and response contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=200)
    org_name: str = Field(default="Default Lab", min_length=2, max_length=200)


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    email: str
    full_name: str


class ProjectCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    slug: str = Field(..., min_length=2, max_length=120, pattern=r"^[a-z0-9-]+$")
    description: str = ""
    allow_external_ai_egress: bool = False


class ProjectOut(BaseModel):
    id: str
    org_id: str
    slug: str
    title: str
    description: str
    allow_external_ai_egress: bool
    created_at: datetime


class WorkspaceItemCreate(BaseModel):
    item_type: str = Field(..., pattern=r"^(objective|hypothesis|task|milestone|note|meeting|literature_ref)$")
    title: str = Field(..., min_length=1, max_length=255)
    body_md: str = ""
    status: str = "open"
    structured_meta_json: dict[str, Any] = Field(default_factory=dict)


class WorkspaceLinkCreate(BaseModel):
    source_type: str
    source_id: str
    target_type: str
    target_id: str
    relation: str = Field(default="relates_to", max_length=64)


class RunCreateRequest(BaseModel):
    plugin_key: str
    plugin_version: str | None = None
    adapter_key: str | None = None
    compute_target_id: str | None = None
    inputs: dict[str, str]  # input_name -> dataset_version_id
    parameters: dict[str, Any] = Field(default_factory=dict)


class ReportCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    run_ids: list[str] = Field(..., min_length=1)
    narrative_notes: list[dict[str, Any]] = Field(default_factory=list)


class ComputeTargetCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    target_type: str = Field(..., pattern="^(local_subprocess|local_container|nextflow_local|slurm_ssh)$")
    config_json: dict[str, Any] = Field(default_factory=dict)
    max_cpus: int = Field(default=4, ge=1, le=512)
    max_mem_gb: int = Field(default=8, ge=1, le=4096)


class ProjectSettingsUpdate(BaseModel):
    allow_external_ai_egress: bool


class AssistantQueryRequest(BaseModel):
    mode: str = Field(default="reproducibility_audit", pattern="^(reproducibility_audit|results_interpretation)$")
    provider: str = Field(
        default="local_deterministic",
        pattern="^(local_deterministic|local_ollama|byok_external|platform_collab_api)$",
    )
    run_ids: list[str] = Field(default_factory=list)
    question: str = Field(default="", max_length=2000)
    confirm_external_egress: bool = False
    model_name: str = Field(default="", max_length=120)
    ollama_url: str = Field(default="http://127.0.0.1:11434", max_length=255)
    external_endpoint: str | None = Field(default=None, max_length=500)
    external_api_key: str | None = Field(default=None, max_length=500)


class PluginReviewCreate(BaseModel):
    plugin_version: str = Field(..., min_length=1, max_length=40)
    reviewer_name: str = Field(..., min_length=2, max_length=200)
    reviewer_affiliation: str = Field(..., min_length=2, max_length=200)
    reviewer_orcid: str = Field(default="", max_length=64)
    decision: str = Field(..., pattern="^(approved|changes_requested)$")
    recommended_level: int = Field(default=5, ge=1, le=6)
    notes_md: str = Field(default="", max_length=4000)
    evidence_report_sha256: str = Field(default="", max_length=64)


class ProjectMemberAdd(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    role: str = Field(default="researcher", pattern="^(viewer|researcher|maintainer|owner)$")


class ProjectMemberUpdate(BaseModel):
    role: str = Field(..., pattern="^(viewer|researcher|maintainer|owner)$")


class CommentCreate(BaseModel):
    target_type: str = Field(..., pattern="^(project|dataset|workflow_run|report|workspace_item)$")
    target_id: str = Field(..., min_length=1, max_length=64)
    body_md: str = Field(..., min_length=1, max_length=4000)


class RunApprovalRequest(BaseModel):
    approval_status: str = Field(..., pattern="^(draft|in_review|approved|rejected)$")
    note: str = Field(default="", max_length=1000)


class OrgQuotaUpdate(BaseModel):
    plan_tier: str = Field(..., pattern="^(community|researcher_pro|research_lab|institutional|enterprise)$")
    storage_quota_bytes: int = Field(..., ge=1024)
    monthly_run_quota: int = Field(..., ge=1)


class WorkspaceItemUpdate(BaseModel):
    status: str | None = Field(default=None, pattern="^(open|in_progress|done|archived)$")
    title: str | None = Field(default=None, min_length=1, max_length=255)
    body_md: str | None = None


class BibtexImportRequest(BaseModel):
    bibtex_text: str = Field(..., min_length=5, max_length=50000)


class WorkflowTemplateCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    plugin_key: str = Field(..., min_length=2, max_length=120)
    plugin_version: str | None = None
    default_params_json: dict[str, Any] = Field(default_factory=dict)
    steps_json: list[dict[str, Any]] | None = None


class DatasetCleanRequest(BaseModel):
    drop_null_rows: bool = False
    fill_numeric_median: bool = False
    drop_duplicate_rows: bool = False
    trim_strings: bool = True
    standardize_columns: bool = False
    source_version_num: int | None = Field(default=None, ge=1)


class CoScientistPlanRequest(BaseModel):
    goal: str = Field(..., min_length=3, max_length=3000)
    preferred_adapter: str | None = None
    compute_target_id: str | None = None
    include_cleaning: bool = False
    provider: str = Field(
        default="local_deterministic",
        pattern="^(local_deterministic|local_ollama|byok_external|platform_collab_api)$",
    )
    confirm_external_egress: bool = False
    model_name: str = Field(default="", max_length=120)
    ollama_url: str = Field(default="http://127.0.0.1:11434", max_length=255)
    external_endpoint: str | None = Field(default=None, max_length=500)
    external_api_key: str | None = Field(default=None, max_length=500)


class SeedSampleDatasetRequest(BaseModel):
    sample_key: str = Field(
        ...,
        pattern=(
            "^(pdb|fasta|bio_csv|smiles|ode_json|cif|ml_csv|"
            "msa_fasta|vcf|ora_csv|signal_csv|ising_json|eos_csv|pca_csv)$"
        ),
    )


class HubWorkflowImportRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    source: str = Field(..., min_length=2, max_length=60)
    source_id: str = Field(..., min_length=1, max_length=255)
    source_url: str = Field(default="", max_length=500)
    descriptor_type: str = Field(default="WORKFLOW", max_length=60)
    description: str = Field(default="", max_length=2000)
    mapped_plugin_key: str | None = Field(default=None, max_length=120)
    steps_json: list[dict[str, Any]] = Field(default_factory=list)


class RunSweepRequest(BaseModel):
    plugin_key: str = Field(..., min_length=2, max_length=120)
    plugin_version: str = Field(..., min_length=1, max_length=40)
    inputs: dict[str, str] = Field(default_factory=dict)
    base_parameters: dict[str, Any] = Field(default_factory=dict)
    sweep_param: str = Field(..., min_length=1, max_length=100)
    sweep_values: list[Any] = Field(..., min_length=2, max_length=6)
    compute_target_id: str | None = None
    adapter_key: str | None = Field(default=None, max_length=60)
