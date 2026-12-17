"""Provider-agnostic evidence-grounded AI audit & interpretation engine (ADR-007)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import httpx

from .graph_index import get_capability_graph
from .token_budget import (
    build_token_telemetry,
    clamp_prompt_text,
    compact_json,
    estimate_tokens,
    get_prompt_cache,
)

SUPPORTED_PROVIDERS = {"local_deterministic", "local_ollama", "byok_external", "platform_collab_api"}
EXTERNAL_PROVIDERS = {"byok_external", "platform_collab_api"}
_AUDITOR_SYSTEM_PROMPT = (
    "Scientific reproducibility auditor. Cite only metrics and SHA-256 hashes present in JSON. "
    "Never invent citations, p-values, or parameters."
)


class EgressBlockedError(PermissionError):
    """Raised when an external LLM call is attempted without both project & per-request consent."""


@dataclass(slots=True)
class AssistantRequest:
    mode: str  # "reproducibility_audit" | "results_interpretation"
    provider: str  # "local_deterministic" | "local_ollama" | "byok_external" | "platform_collab_api"
    question: str
    runs_data: list[dict[str, Any]]
    project_title: str
    project_allow_external_egress: bool
    confirm_external_egress: bool = False
    ollama_url: str = "http://127.0.0.1:11434"
    external_endpoint: str | None = None
    external_api_key: str | None = None
    collab_endpoint: str | None = None
    collab_api_key: str | None = None
    collab_model: str | None = None
    model_name: str = ""
    max_output_tokens: int = 280


@dataclass(slots=True)
class AssistantResponse:
    provider_used: str
    mode: str
    origin: str
    computed_facts: list[str] = field(default_factory=list)
    findings: list[dict[str, str]] = field(default_factory=list)
    interpretation_md: str = ""
    evidence_refs: list[dict[str, str | None]] = field(default_factory=list)
    egress_occurred: bool = False
    token_telemetry: dict[str, Any] = field(default_factory=dict)


def _extract_facts_and_checks(
    runs_data: list[dict[str, Any]],
) -> tuple[list[str], list[dict[str, str]], list[dict[str, str | None]]]:
    facts: list[str] = []
    findings: list[dict[str, str]] = []
    evidence_refs: list[dict[str, str | None]] = []

    if not runs_data:
        findings.append(
            {
                "severity": "warning",
                "check": "run_coverage",
                "detail": "No completed workflow runs were attached for evidence grounding.",
            }
        )
        return facts, findings, evidence_refs

    for run in runs_data:
        run_id = str(run["run_id"])
        plugin_key = str(run["plugin_key"])
        plugin_ver = str(run.get("plugin_version", "unknown"))
        status = str(run.get("status", "unknown"))
        vlevel = int(run.get("validation_level", 1))
        digest = str(run.get("container_digest", ""))
        ro_sha = run.get("ro_crate_blob_sha256")
        inputs = list(run.get("inputs", []))
        outputs = list(run.get("outputs", []))
        metrics = dict(run.get("metrics", {}))
        overrides = dict(run.get("param_overrides", {}))

        facts.append(
            f"Run `{run_id[:8]}` executed `{plugin_key}@{plugin_ver}` (status={status}, validation_level=L{vlevel}, "
            f"inputs={len(inputs)}, outputs={len(outputs)})."
        )

        for inp in inputs:
            evidence_refs.append(
                {"run_id": run_id, "dataset_sha256": inp.get("sha256"), "label": f"input:{inp.get('filename')}"}
            )
        for out in outputs:
            evidence_refs.append(
                {"run_id": run_id, "dataset_sha256": out.get("sha256"), "label": f"output:{out.get('filename')}"}
            )

        # Provenance & scientific quality checks
        if ro_sha and all(i.get("sha256") for i in inputs) and digest:
            findings.append(
                {
                    "severity": "pass",
                    "check": f"provenance:{run_id[:8]}",
                    "detail": f"Full SHA-256 input/output checksums and RO-Crate ({str(ro_sha)[:12]}...) recorded.",
                }
            )
        else:
            findings.append(
                {
                    "severity": "warning",
                    "check": f"provenance:{run_id[:8]}",
                    "detail": "Missing RO-Crate archive, container digest, or input SHA-256 checksum.",
                }
            )

        if vlevel < 3:
            findings.append(
                {
                    "severity": "warning",
                    "check": f"validation_level:{run_id[:8]}",
                    "detail": f"Plugin `{plugin_key}` is at Validation Level L{vlevel} (< L3 Reference Tested).",
                }
            )
        elif vlevel == 4:
            findings.append(
                {
                    "severity": "info",
                    "check": f"validation_level:{run_id[:8]}",
                    "detail": (
                        f"Plugin `{plugin_key}` is Level 4 Benchmarked; "
                        "independent Level 5 external peer review is pending."
                    ),
                }
            )

        if overrides:
            findings.append(
                {
                    "severity": "info",
                    "check": f"param_overrides:{run_id[:8]}",
                    "detail": f"Non-default parameter overrides applied: {json.dumps(overrides, sort_keys=True)}.",
                }
            )

        # Domain-specific metric interpretation facts
        if plugin_key == "compbio.seq_qc":
            pass_rate = metrics.get("pass_rate_percent")
            mean_phred = metrics.get("mean_phred")
            facts.append(
                f"Seq QC (`{run_id[:8]}`): total_records={metrics.get('total_records')}, "
                f"pass_rate={pass_rate}%, n50={metrics.get('n50')}, "
                f"mean_gc={metrics.get('mean_gc_percent')}%, mean_phred={mean_phred}."
            )
            if isinstance(pass_rate, (int, float)) and pass_rate < 80.0:
                findings.append(
                    {
                        "severity": "warning",
                        "check": f"seq_pass_rate:{run_id[:8]}",
                        "detail": (
                            f"Sequence pass rate is {pass_rate}% (<80%); "
                            "inspect read lengths / quality trimming."
                        ),
                    }
                )
        elif plugin_key == "compbio.structure_qc":
            facts.append(
                f"Structure QC (`{run_id[:8]}`): chains={metrics.get('chain_count')}, "
                f"polymer_residues={metrics.get('polymer_residue_count')}, "
                f"ramachandran_pairs={metrics.get('ramachandran_residue_count')}, "
                f"mean_b_factor={metrics.get('mean_b_factor')}."
            )
            if metrics.get("ramachandran_residue_count") == 0 and (metrics.get("polymer_residue_count") or 0) > 0:
                findings.append(
                    {
                        "severity": "info",
                        "check": f"non_protein_polymer:{run_id[:8]}",
                        "detail": (
                            "0 Ramachandran phi/psi pairs computed despite polymer residues "
                            "(expected for nucleic acids or CA-only traces)."
                        ),
                    }
                )
        elif plugin_key == "compbio.tabular_stats":
            facts.append(
                f"Tabular Stats (`{run_id[:8]}`): tested={metrics.get('features_tested')}, "
                f"skipped_na={metrics.get('skipped_rows')}, "
                f"significant={metrics.get('significant_count')} "
                f"(up={metrics.get('up_regulated')}, down={metrics.get('down_regulated')}, "
                f"method={metrics.get('test_method')})."
            )
            if (metrics.get("skipped_rows") or 0) > 0:
                findings.append(
                    {
                        "severity": "info",
                        "check": f"na_rows_skipped:{run_id[:8]}",
                        "detail": f"{metrics.get('skipped_rows')} rows skipped due to <2 finite values in a group.",
                    }
                )
        elif plugin_key == "chem.mol_descriptors":
            facts.append(
                f"Cheminformatics (`{run_id[:8]}`): molecules={metrics.get('molecule_count')}, "
                f"lipinski_pass={metrics.get('lipinski_pass_count')} "
                f"({metrics.get('lipinski_pass_rate_percent')}%), mean_qed={metrics.get('mean_qed')}, "
                f"max_tanimoto={metrics.get('max_tanimoto')}."
            )
        elif plugin_key == "physics.ode_solver":
            facts.append(
                f"Physics ODE (`{run_id[:8]}`): system={metrics.get('system_type')}, "
                f"method={metrics.get('solver_method')}, nfev={metrics.get('nfev')}, "
                f"invariant_drift={metrics.get('max_invariant_drift')}."
            )
        elif plugin_key == "materials.crystal_qc":
            facts.append(
                f"Crystal QC (`{run_id[:8]}`): space_group={metrics.get('space_group')}, "
                f"volume={metrics.get('unit_cell_volume_a3')} A^3, density={metrics.get('density_g_cm3')} g/cm3, "
                f"pxrd_peaks={metrics.get('pxrd_peak_count')}."
            )
        elif plugin_key == "datascience.tabular_ml":
            facts.append(
                f"Tabular ML (`{run_id[:8]}`): task={metrics.get('task_type')}, model={metrics.get('model_type')}, "
                f"{metrics.get('primary_metric_name')}_test={metrics.get('primary_metric_test')}, "
                f"cv_mean={metrics.get('cv_mean_score')}, top_feature={metrics.get('top_feature')}."
            )

    return facts, findings, evidence_refs


def _deterministic_synthesis(
    req: AssistantRequest,
    facts: list[str],
    findings: list[dict[str, str]],
    evidence_refs: list[dict[str, str | None]],
) -> str:
    warn_count = sum(1 for f in findings if f["severity"] == "warning")
    lines = [
        f"### Evidence-Grounded {req.mode.replace('_', ' ').title()} ({req.project_title})",
        "",
        "**Notice:** This synthesis was generated deterministically offline (`$0` API cost) with **zero** "
        "parameter mutations and **zero** unverified external literature citations.",
        "",
        f"**Question:** {req.question.strip() or 'Standard reproducibility & results summary.'}",
        "",
        f"- **Runs Audited:** {len(req.runs_data)} | **Evidence Pointers:** {len(evidence_refs)} | "
        f"**Warnings:** {warn_count}",
        "",
        "#### Verified Observations",
    ]
    for fact in facts:
        lines.append(f"- {fact}")
    lines.append("")
    lines.append("#### Quality & Reproducibility Findings")
    for f in findings:
        lines.append(f"- **[{f['severity'].upper()}] `{f['check']}`:** {f['detail']}")
    return "\n".join(lines)


def _call_openai_compatible(
    *,
    endpoint: str,
    api_key: str | None,
    model: str,
    prompt: str,
    system_prompt: str = _AUDITOR_SYSTEM_PROMPT,
    max_tokens: int = 280,
) -> str:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    is_ollama = endpoint.rstrip("/").endswith("/api/chat")
    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
    }
    if is_ollama:
        payload["stream"] = False
        payload["options"] = {"temperature": 0.1, "num_predict": max_tokens}
    else:
        payload["temperature"] = 0.1
        payload["max_tokens"] = max_tokens

    resp = httpx.post(
        endpoint,
        headers=headers,
        json=payload,
        timeout=30.0,
    )
    resp.raise_for_status()
    data = resp.json()
    choices = data.get("choices") or []
    if choices:
        return str(choices[0].get("message", {}).get("content", "")).strip()
    msg = data.get("message", {})
    if isinstance(msg, dict) and "content" in msg:
        return str(msg["content"]).strip()
    raise RuntimeError("Unexpected response schema from LLM endpoint.")


def _validate_egress_and_endpoint(
    *,
    provider: str,
    project_allow_external_egress: bool,
    confirm_external_egress: bool,
    endpoint: str | None,
    model_name: str,
) -> None:
    if provider not in EXTERNAL_PROVIDERS:
        return
    if not project_allow_external_egress:
        raise EgressBlockedError(
            "External AI egress is disabled for this project (allow_external_ai_egress=false). "
            "Enable it in project settings or switch to 'local_deterministic'."
        )
    if not confirm_external_egress:
        raise EgressBlockedError(
            "Explicit per-request confirmation (confirm_external_egress=true) "
            "is required before external AI egress."
        )
    if not endpoint or not model_name:
        raise ValueError(f"{provider} requires a configured endpoint and model name.")


def run_grounded_assistant(req: AssistantRequest) -> AssistantResponse:
    """Execute optional AI audit/interpretation while enforcing ADR-007 & ADR-008 invariants."""
    if req.mode not in {"reproducibility_audit", "results_interpretation"}:
        raise ValueError(f"Unsupported assistant mode '{req.mode}'.")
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

    graph_stats = get_capability_graph().stats()
    facts, findings, evidence_refs = _extract_facts_and_checks(req.runs_data)
    deterministic_md = _deterministic_synthesis(req, facts, findings, evidence_refs)

    if req.provider == "local_deterministic":
        return AssistantResponse(
            provider_used="local_deterministic",
            mode=req.mode,
            origin="ai_interpretation",
            computed_facts=facts,
            findings=findings,
            interpretation_md=deterministic_md,
            evidence_refs=evidence_refs,
            egress_occurred=False,
            token_telemetry=build_token_telemetry(
                ai_track="local_deterministic",
                prompt_tokens_est=0,
                completion_tokens_est=0,
                naive_context_tokens_est=graph_stats["naive_context_tokens_est"],
                cache_hit=False,
                routing_time_ms=0.0,
                graph_nodes_indexed=graph_stats["nodes"],
                graph_edges_indexed=graph_stats["edges"],
            ),
        )

    compact_packet = compact_json(
        {
            "project": req.project_title[:80],
            "mode": req.mode,
            "q": req.question.strip()[:280],
            "facts": [f[:160] for f in facts[:8]],
            "checks": [
                {"sev": f["severity"], "chk": f["check"][:32], "det": f["detail"][:120]}
                for f in findings[:6]
            ],
        }
    )
    grounded_prompt, _ = clamp_prompt_text(compact_packet, max_tokens=550)
    prompt_tokens_est = estimate_tokens(_AUDITOR_SYSTEM_PROMPT) + estimate_tokens(grounded_prompt)

    cache = get_prompt_cache()
    cache_key = cache.make_key(req.provider, resolved_model, req.mode, _AUDITOR_SYSTEM_PROMPT, grounded_prompt)
    cached_text = cache.get(cache_key)
    cache_hit = cached_text is not None

    if cached_text is not None:
        text = cached_text
    else:
        assert resolved_endpoint is not None
        text = _call_openai_compatible(
            endpoint=resolved_endpoint,
            api_key=resolved_api_key,
            model=resolved_model,
            prompt=grounded_prompt,
            system_prompt=_AUDITOR_SYSTEM_PROMPT,
            max_tokens=min(req.max_output_tokens, 280),
        )
        cache.set(cache_key, text)

    completion_tokens_est = estimate_tokens(text)
    provider_label = f"{req.provider}:{resolved_model}"
    egress = (req.provider in EXTERNAL_PROVIDERS) and (not cache_hit)
    return AssistantResponse(
        provider_used=provider_label,
        mode=req.mode,
        origin="ai_interpretation",
        computed_facts=facts,
        findings=findings,
        interpretation_md=text,
        evidence_refs=evidence_refs,
        egress_occurred=egress,
        token_telemetry=build_token_telemetry(
            ai_track=provider_label,
            prompt_tokens_est=prompt_tokens_est,
            completion_tokens_est=completion_tokens_est,
            naive_context_tokens_est=graph_stats["naive_context_tokens_est"],
            cache_hit=cache_hit,
            routing_time_ms=0.0,
            graph_nodes_indexed=graph_stats["nodes"],
            graph_edges_indexed=graph_stats["edges"],
        ),
    )
