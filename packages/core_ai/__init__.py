"""Optional, provider-agnostic, evidence-grounded AI audit & interpretation package (ADR-007)."""

from .assistant import (
    AssistantRequest,
    AssistantResponse,
    EgressBlockedError,
    run_grounded_assistant,
)
from .graph_index import CapabilityGraphIndex, get_capability_graph
from .planner import ResearchPlanRequest, build_sample_dataset, generate_research_plan
from .token_budget import get_prompt_cache

__all__ = [
    "AssistantRequest",
    "AssistantResponse",
    "CapabilityGraphIndex",
    "EgressBlockedError",
    "ResearchPlanRequest",
    "build_sample_dataset",
    "generate_research_plan",
    "get_capability_graph",
    "get_prompt_cache",
    "run_grounded_assistant",
]
