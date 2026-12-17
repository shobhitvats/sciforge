# AI Tracks: Zero-Token Graph Routing, Local Ollama & Bring Your Own Key (BYOK)

SciForge never locks core science behind mandatory paid AI subscriptions and enforces **ADR-007** (no silent parameter mutation, no citation fabrication) + **ADR-008** (0-token capability graph routing & strict token caps).

## Available Open-Source AI Tracks

1. **`local_deterministic` (Default — `0` LLM tokens, `$0.00`):**
   - Routes natural-language scientific goals across 16 plugins, 60 workflows, and curated federated hubs using an in-memory `CapabilityGraphIndex` (**123 nodes, 392 edges, `0.054 ms` average**), saving ~**39,670** naive catalog tokens per turn.
   - Generates deterministic reproducibility audits grounded strictly in SHA-256 dataset checksums and computed run metrics.
2. **`local_ollama` (`$0` cloud cost, private):**
   - Connects to your local Ollama server (default `http://127.0.0.1:11434`, e.g., `qwen2.5-coder:3b`).
   - Sends compact minified JSON packets (`<= 550` input tokens, `num_predict <= 280`, cached via 256-entry LRU SHA-256 cache).
3. **`byok_external` (Bring Your Own API Key):**
   - Connects to any OpenAI-compatible `/v1/chat/completions` endpoint (OpenAI, Gemini OpenAI endpoint, OpenRouter, Groq, Anthropic-compatible proxy, or institutional vLLM).
   - **Privacy Guarantees:**
     - Fails closed (`HTTP 403`) unless **both** Project Settings -> External AI Allowed **and** the per-request confirmation checkbox are checked.
     - Your API key lives strictly in browser/request memory and is **never written** to SQLite, `AuditLog`, or RO-Crate exports.
     - Prompt compaction (`<= 550` in / `<= 280` out) + LRU prompt caching reduce API spend by ~98–100%.
