---
affected_files: []
cycle_number: 2
mission_slug: gmail-helper-inference-seam-01M9WC1X
reproduction_command:
reviewed_at: '2026-12-15T18:25:18Z'
reviewer_agent: codex
wp_id: WP05
---

# WP05 review — cycle 2 (Codex GPT-6, read-only, 2026-12-15) — REJECT

- [MAJOR] scripts/common/inference/adapters/anthropic_adapter.py:105 — Required forced structured output is absent: the request supplies neither forced `tool_choice` nor native structured-output configuration. A real-SDK MockTransport probe confirmed both controls were absent; a text-only response became `not_json`. This permits avoidable failures and retries. Use native structured output for newer models, or forced tool selection where supported. Newer models’ forced-tool restriction explains avoiding that parameter, but does not provide the required output guarantee. [Anthropic guidance](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools)

All three cycle-1 fixes passed independent probes: child-log redaction, elapsed-time deadlines, and scalar/null decoding. Factory chaining, idempotence, unrelated logging, and late ordinary worker-exception containment also passed.

Security: WP05 introduces no Gmail operations, token access, or persistence. Tested errors had no content-bearing chains. Full helper/token isolation remains unverified because those components are absent from this lane.


## Orchestrator notes (felix-lead)
- The WP required forced tool use OR the SDK's native JSON-schema output mode. Use native structured output for the Anthropic adapter: load the `claude-api` skill and use its documented parameter shape for JSON-schema structured outputs on the installed SDK version (0.125.0) and the configured models. Do not guess parameter names; cite the skill section in a code comment.
- Native structured output supports a subset of JSON Schema. If a schema uses a keyword the mode does not support, the adapter must not silently drop constraints: either keep the tool + instruction path as a documented fallback for that case, or raise a fixed `AdapterError("provider_error")` — the seam re-validates either way. Test both a supported schema (request carries the structured-output config, verified via httpx.MockTransport request body) and the fallback/rejection path.
- Everything else passed; do not rework it.
