---
affected_files: []
cycle_number: 2
mission_slug: gmail-helper-inference-seam-01M9WC1X
reproduction_command:
reviewed_at: '2026-12-15T18:27:33Z'
reviewer_agent: codex
wp_id: WP04
---

# WP04 review — cycle 2 (Codex GPT-6, read-only, 2026-12-15) — REJECT

- [MAJOR] scripts/common/inference/config.py:155 — Shared-key protection remains bypassable. Both `email` and `smoke` accept `//data/services/openclaw/secrets/anthropic`. `posixpath.normpath` preserves the double leading slash, but Linux resolves it to the prohibited file; a synthetic-file probe confirmed this equivalence. Reject double-leading-slash paths or canonicalize them for the Linux target, and add regressions for both groups.

- [MAJOR] scripts/common/inference/envelope.py:131 — Non-JSON numeric constants can bypass schema bounds. With `score` constrained to a number between 0 and 1, `{"outcome":"decided","decision":{"score":NaN}}` returns `Decided(value={'score': nan})`. Controls accepted `0.5` and rejected `2`. Reject nonfinite numbers during parsing and in already-parsed replies, using sanitized `ReplyInvalid` errors.


## Orchestrator notes (felix-lead)
- Shared-key: reject any key path that is not exactly its own `posixpath.normpath` after collapsing a leading `//` (i.e. require canonical absolute form: starts with exactly one `/`, no `.`/`..`/empty segments, no trailing slash); then compare. Tests for `//data/...`, `///data/...` on both groups.
- Non-finite numbers: `json.loads(..., parse_constant=<raise>)` and a recursive finite check on already-parsed replies (dict/list/float), sanitized `ReplyInvalid("non_finite_number")`.
- ADDITIONAL (cross-WP, required): WP05's Anthropic adapter now uses native structured output only for schemas in a supported subset that excludes `oneOf` and requires `additionalProperties: false`. The current decision envelope's provider schema uses `oneOf`, so every decision call would fall back. Change `provider_schema("decision", ...)` to a flat object: `{"type":"object","properties":{"outcome":{"enum":["decided","undecided"]},"decision": <caller schema>,"reason":{"enum": UNDECIDED_REASONS}},"required":[...],"additionalProperties":false}` — consult the `claude-api` skill's structured-outputs limitations for whether every property must be listed in `required` (if so, allow `decision`/`reason` to be null via `anyOf` with `{"type":"null"}` only if the skill says anyOf is supported; otherwise keep them optional). Seam-side validation (`validate_reply`) stays strict and two-step exactly as now. Test that the provider schema contains no `oneOf` and has `additionalProperties: false`.
- This is cycle 3 of 3 next; everything else passed — do not rework it.
