---
affected_files: []
cycle_number: 2
mission_slug: gmail-helper-inference-seam-01M9WC1X
reproduction_command:
reviewed_at: '2026-12-15T18:27:17Z'
reviewer_agent: codex
wp_id: WP02
---

# WP02 review — cycle 2 (Codex GPT-6, read-only, 2026-12-15) — REJECT

- [MAJOR] scripts/google/gmail_transport.py:133 — Every `RefreshError` becomes HTTP 401. A real SDK refresh error with `retryable=True` and `temporarily_unavailable` mapped to `(401, "unauthorized")`. WP03 would consequently report dead credentials during a temporary outage, contrary to R12 #11. Preserve refresh classification through WP01’s classifier, then raise a sanitized error without its original chain.

- [MINOR] scripts/google/gmail_body.py:124 — Decoded text can contain lone surrogates. A UTF-7 message containing `CONTENT-MARKER-91c2+2AA-` raises `UnicodeEncodeError`; its `repr()` and `.object` retain the message content. Standard traceback formatting did not expose the marker. Normalize invalid Unicode before UTF-8 sizing and add a regression covering bounded output and content-free exceptions.


## Orchestrator notes (felix-lead)
- RefreshError during execute(): do not map to 401. Map it to a distinct fixed code (e.g. `GmailApiError(status=0, code="refresh_failed")` carrying a classification field computed by the same rules as WP01's `classify_refresh_error` — `auth_dead` for invalid_grant / invalid_client / unauthorized_client / 401, else `transient`), sanitized and chain-free. WP02 must not import gmail_auth (parallel WP); duplicate the small rule table here with a comment pointing at WP01 and a test that the two stay aligned will be added in WP03. Test with real-shape RefreshError for invalid_grant (auth_dead) and temporarily_unavailable / retryable=True (transient).
- Lone surrogates: decode with errors="replace" and normalise (e.g. `text.encode("utf-8", "replace").decode("utf-8")`) before sizing; regression with the UTF-7 case, bounded output, and no content in any exception.
- This is cycle 3 of 3 next; everything else passed — do not rework it.
