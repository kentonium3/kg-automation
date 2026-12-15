---
affected_files: []
cycle_number: 1
mission_slug: gmail-helper-inference-seam-01M9WC1X
reproduction_command:
reviewed_at: '2026-12-15T18:20:38Z'
reviewer_agent: codex
wp_id: WP02
---

# WP02 review — cycle 1 (Codex GPT-6, read-only, 2026-12-15) — REJECT

- [MAJOR] scripts/google/gmail_body.py:209 — The log guard leaks provider response content. Using a real `googleapiclient.http.HttpRequest` with a synthetic 403 body `CONTENT-MARKER-91c2` logged that marker despite the guard. Short bodies pass the length/newline heuristic; suppressed records also retain `exc_info`, which standard formatters print. Replace unsafe SDK records with fixed messages and clear exception/stack fields. Add marker tests through an actual SDK request and formatted handler.

- [MAJOR] scripts/google/gmail_transport.py:129 — Non-HTTP SDK failures escape unchanged. A reproduced `httplib2.ServerNotFoundError` bypassed `GmailApiError(status=0, code="network")`; a real SDK response decode raised `UnicodeDecodeError` retaining the response bytes in its exception representation. These are operational failures, despite the “programming error” comment. Map transport and response-decoding failures to fixed errors, raised outside the handler without the original exception chain.

- [MINOR] scripts/google/gmail_body.py:85 — Charset parameter matching is case-sensitive. A Latin-1 message declaring `CHARSET=ISO-8859-1` returned `caf� cr�me` instead of `café crème`; lowercase `charset` succeeded on identical bytes. Parse MIME parameters case-insensitively and test mixed-case names.

- [MINOR] tests/google/test_gmail_body.py:144 — The malformed-base64 assertion is vacuous for string results: `text == "" or isinstance(text, str)` accepts any nonempty string. An in-memory mutation returning `"INCORRECT NONEMPTY DECODE"` still passed. Assert the exact empty result and pair it with a valid decode control.


## Orchestrator notes (felix-lead)
- Fix all four. Log guard: for the guarded SDK families, replace EVERY record's msg with a fixed string carrying only logger name and level (do not rely on a length/newline heuristic), and clear `exc_info`, `exc_text` and `stack_info`. Test through a real `googleapiclient.http.HttpRequest` (with an `httplib2`-shaped fake `http` object) and a real `logging.Formatter` handler, with a positive control.
- Transport: map `httplib2` errors, `socket`/`ssl` errors, `TimeoutError`, `UnicodeDecodeError`/`ValueError` from response decoding to fixed `GmailApiError` codes (`network`, `decode_error`), raised outside the handler with no chain. Keep genuine programming errors (TypeError from our own code) propagating only if they cannot contain response data; justify in a comment.
