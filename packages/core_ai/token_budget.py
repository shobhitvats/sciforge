"""Deterministic token-budget enforcement, prompt-hash LRU cache, and telemetry (ADR-008)."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import OrderedDict
from typing import Any

# Transparent mini-tier baseline pricing estimate ($/1M tokens) solely for cost visibility.
_INPUT_USD_PER_M = 0.15
_OUTPUT_USD_PER_M = 0.60


def estimate_tokens(text: str) -> int:
    """Fast O(1) ~4 chars/token heuristic without loading heavy tokenizer vocabularies."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def compact_json(obj: Any) -> str:
    """Serialize JSON with zero whitespace padding to eliminate token bloat."""
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=True, sort_keys=True)


def clamp_prompt_text(text: str, max_tokens: int = 550) -> tuple[str, bool]:
    """Deterministically cap prompt byte length to enforce hard input token ceilings."""
    max_chars = max(64, int(max_tokens) * 4)
    if len(text) <= max_chars:
        return text, False
    suffix = "...[truncated]"
    return text[: max_chars - len(suffix)] + suffix, True


def estimate_cost_usd(provider: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Compute transparent estimated cloud API cost ($0.0 for local tracks or cache hits)."""
    base_provider = provider.split(":", 1)[0]
    if base_provider in {"local_deterministic", "local_ollama"} or (prompt_tokens == 0 and completion_tokens == 0):
        return 0.0
    cost = (prompt_tokens / 1_000_000.0) * _INPUT_USD_PER_M + (completion_tokens / 1_000_000.0) * _OUTPUT_USD_PER_M
    return round(cost, 6)


def build_token_telemetry(
    *,
    ai_track: str,
    prompt_tokens_est: int,
    completion_tokens_est: int,
    naive_context_tokens_est: int,
    cache_hit: bool,
    routing_time_ms: float,
    graph_nodes_indexed: int,
    graph_edges_indexed: int,
) -> dict[str, Any]:
    """Assemble standardized token-efficiency telemetry for both Co-Scientist & Auditor responses."""
    effective_prompt = 0 if cache_hit else max(0, int(prompt_tokens_est))
    effective_completion = 0 if cache_hit else max(0, int(completion_tokens_est))
    total = effective_prompt + effective_completion
    naive = max(total, int(naive_context_tokens_est))
    saved = max(0, naive - total)
    savings_pct = round((saved / naive) * 100.0, 2) if naive > 0 else 100.0
    return {
        "ai_track": ai_track,
        "prompt_tokens_est": effective_prompt,
        "completion_tokens_est": effective_completion,
        "total_tokens_est": total,
        "naive_context_tokens_est": naive,
        "tokens_saved_vs_naive": saved,
        "savings_pct": savings_pct,
        "estimated_cost_usd": estimate_cost_usd(ai_track, effective_prompt, effective_completion),
        "cache_hit": cache_hit,
        "routing_time_ms": round(float(routing_time_ms), 3),
        "graph_nodes_indexed": int(graph_nodes_indexed),
        "graph_edges_indexed": int(graph_edges_indexed),
    }


class PromptResponseCache:
    """Thread-safe bounded LRU + TTL cache keyed by SHA-256 of canonical prompt inputs."""

    def __init__(self, maxsize: int = 256, ttl_seconds: float = 900.0) -> None:
        self._maxsize = maxsize
        self._ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._store: OrderedDict[str, tuple[float, str]] = OrderedDict()
        self.hits = 0
        self.misses = 0

    @staticmethod
    def make_key(provider: str, model: str, mode: str, system_prompt: str, user_prompt: str) -> str:
        raw = compact_json([provider, model, mode, system_prompt, user_prompt])
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get(self, key: str) -> str | None:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self.misses += 1
                return None
            expires_at, value = entry
            if expires_at < now:
                del self._store[key]
                self.misses += 1
                return None
            self._store.move_to_end(key)
            self.hits += 1
            return value

    def set(self, key: str, value: str) -> None:
        now = time.monotonic()
        with self._lock:
            self._store[key] = (now + self._ttl_seconds, value)
            self._store.move_to_end(key)
            while len(self._store) > self._maxsize:
                self._store.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
            self.hits = 0
            self.misses = 0

    def stats(self) -> dict[str, int]:
        now = time.monotonic()
        with self._lock:
            expired = [k for k, (exp, _) in self._store.items() if exp < now]
            for k in expired:
                del self._store[k]
            return {
                "entries": len(self._store),
                "maxsize": self._maxsize,
                "hits": self.hits,
                "misses": self.misses,
            }


_PROMPT_CACHE = PromptResponseCache()


def get_prompt_cache() -> PromptResponseCache:
    """Return process-wide bounded prompt-response cache."""
    return _PROMPT_CACHE
