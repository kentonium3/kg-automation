---
affected_files: []
cycle_number: 2
mission_slug: gmail-helper-inference-seam-01M9WC1X
reproduction_command:
reviewed_at: '2026-12-15T18:28:19Z'
reviewer_agent: codex
wp_id: WP01
---

# WP01 review — cycle 2 (Codex GPT-6, read-only, 2026-12-15) — REJECT

- [MAJOR] scripts/google/gmail_auth.py:184 — HTTP 401 classification still depends on a proxy: an OAuth error string. Real google-auth drops HTTP status. A stubbed 401 response containing `{"error":"unauthorized"}` through its actual token-endpoint code produced `refresh_failed_unknown`, exit 1, instead of required exit 3. `invalid_client` now works, but the general 401 requirement remains unfixed. Preserve status at the refresh transport boundary and test both responses.

- [MINOR] tests/google/test_gmail_auth.py:174 — The calendar-token test cannot detect forbidden reads. I wrapped `load_credentials()` to read calendar’s `token.json` before proceeding; this test still passed. Spy on reads and add a positive control proving that reading the calendar token fails the guard.

- [MINOR] scripts/google/gmail_auth.py:375 — Lock-release failures still escape as untyped `OSError`, potentially replacing the primary auth error. An injected `LOCK_UN` failure reproduced this after successful refresh. Sanitize release/close failures into a fixed operational error while preserving any primary failure.


## Orchestrator notes (felix-lead)
- 401: pass `creds.refresh()` a small wrapper around the google-auth transport request (`google.auth.transport.requests.Request`, as calendar uses) whose `__call__` delegates and records the last response's integer `status` on itself. On `RefreshError`, classify as auth-dead when the recorded status is 401 (or the OAuth error is in the auth-dead set); keep the 429/5xx -> transient rule using the recorded status too. Test through the real token-endpoint code path if the library is importable (the reviewer found google-auth source on this machine — e.g. PYTHONPATH=/home/kgale/.local/share/uv/tools/gam7/lib/python3.13/site-packages); otherwise with a fake inner request returning a 401 `{"error":"unauthorized"}` body, and with `{"error":"invalid_grant"}` 400, and a 503. Note: do not import `requests`/`urllib`/`http.client` directly in gmail_* modules (WP03's AST test forbids it); `google.auth.transport.requests` is fine.
- Calendar-token test: spy on reads; positive control that a planted read of `token.json` fails the guard.
- Lock release/close failures: sanitize into GmailOperationalError("token_lock_release_failed") without masking a primary error (primary wins).
- This is cycle 3 of 3; everything else passed — do not rework it.
