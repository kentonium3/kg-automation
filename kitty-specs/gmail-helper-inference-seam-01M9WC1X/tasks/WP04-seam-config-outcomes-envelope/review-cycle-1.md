---
affected_files: []
cycle_number: 1
mission_slug: gmail-helper-inference-seam-01M9WC1X
reproduction_command:
reviewed_at: '2026-12-15T18:20:47Z'
reviewer_agent: codex
wp_id: WP04
---

# WP04 review — cycle 1 (Codex GPT-6, read-only, 2026-12-15) — REJECT

- [MAJOR] scripts/common/inference/envelope.py:93 — Content survives in exception chains. A malformed reply containing `CONTENT-MARKER-a41b` remains in `ReplyInvalid.__context__.doc`; invalid UTF-8 bytes expose it in `repr(__context__)`. `from None` only suppresses traceback display. Raise sanitized exceptions outside the handler and add chain-inspection regression tests. The same issue affects `check_caller_schema()` at line 62.

- [MAJOR] scripts/common/inference/envelope.py:78 — Hoisting definitions breaks valid caller references. A schema using `#/properties/a`, or `$id` together with `#/$defs/item`, validates independently but its provider wrapper raises `_WrappedReferencingError`. Metaschema validation alone does not detect this. Preserve the caller’s schema resource and reference scope, or reject unsupported references safely before admission; test both cases.

- [MAJOR] scripts/common/inference/config.py:153 — The shared-key prohibition compares literal strings rather than paths. `/data/services/openclaw/secrets/./anthropic` is accepted for the email group while naming the prohibited shared file. Normalize paths before comparison and test equivalent paths for both email and smoke.

- [MAJOR] scripts/common/inference/config.py:95 — Nonfinite financial values pass validation. Probes successfully loaded an infinite daily cap and a NaN input price; a NaN cap also loads. These cannot support reliable spend comparisons. Reject nonfinite caps and prices explicitly, with regression tests.

- [MINOR] scripts/common/inference/config.py:215 — Schema errors suppress all policy diagnostics. With `max_tokens=0`, an unknown provider and an unknown budget group, only the token error appears. This contradicts the promised combined error report; the existing test explicitly tolerates it. Collect policy errors wherever the relevant fields remain structurally usable.

- [MINOR] scripts/common/inference/config.py:95 — Date format validation is inactive. `effective_date: not-a-date` loads successfully because the validator has no format checker. Enable date checking and add a rejecting test.


## Orchestrator notes (felix-lead)
- Fix all six. For the `$ref` finding the simplest acceptable fix: `check_caller_schema()` rejects (pre-admission `ConfigError`, fixed reason `unsupported_schema_reference`) any caller schema that uses `$id`, `$anchor`, `$dynamicRef`, or a `$ref` not of the form `#/$defs/<name>`, and a `$defs` name that collides with an envelope name; then hoisting is safe. Test both rejected shapes and a supported `$defs` schema.
- Exceptions: raise sanitized errors outside handlers; test `__cause__`, `__context__` (and `.doc`), `repr` and `traceback.format_exception` for the marker.
- Paths: compare `os.path.normpath` (and reject relative / `..` segments) for the shared-key rule.
- Finite: reject NaN/inf for caps and prices (`math.isfinite`); enable `FormatChecker` for dates.
