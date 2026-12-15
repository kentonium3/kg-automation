---
affected_files: []
cycle_number: 1
mission_slug: gmail-helper-inference-seam-01M9WC1X
reproduction_command:
reviewed_at: '2026-12-15T18:19:41Z'
reviewer_agent: codex
wp_id: WP01
---

# WP01 review — cycle 1 (Codex GPT-6, read-only, 2026-12-15) — REJECT

- [MAJOR] scripts/google/gmail_auth.py:327 — Sensitive exception text survives in `__context__` despite `from None`. Explicit chaining at lines 250 and 266 also exposes original messages in tracebacks. Probes recovered the marker from refresh-error context and from a real credential-parsing traceback. Raise sanitized errors outside the exception handler, remove sensitive chains, and test both chains and formatted tracebacks.

- [MAJOR] scripts/google/gmail_auth.py:173 — Real google-auth refresh errors do not preserve HTTP status in `.response`. A stubbed HTTP 401 `invalid_client` response through google-auth produced `refresh_failed_unknown`, exit 1, violating the required auth-dead exit 3. Preserve status at the transport boundary and test actual google-auth error construction. Real `TransportError` and `invalid_grant` classified correctly.

- [MINOR] tests/google/test_gmail_auth.py:124 — An empty directory proves nothing was created; it cannot prove nothing was read or listed. An in-memory mutation that listed the directory before rejecting the account still passed this test. Spy on filesystem access and add a positive control proving forbidden access is detected.

- [MINOR] scripts/google/gmail_auth.py:118 — Python evaluates `_google_dir()` before `check_account(account)`, constructing the base path for refused accounts. A probe confirmed this ordering. Validate the account in a separate statement before constructing any path.

- (from the checklist) [MINOR] lock-file open / flock failures (OSError) escape untyped; map them to `GmailOperationalError("token_lock_failed")`.

## Orchestrator notes (felix-lead)
- All four findings are in scope; fix them. The 401 one is the important one: the liveness probe depends on a revoked/invalid client reporting exit 3. Build the test from a real `google.auth.exceptions.RefreshError` as google-auth's `_client` constructs it (inspect how the installed google-auth builds the error args/response for a 401 `invalid_client` / `invalid_grant` body) — if google-auth is not importable in CI, vendor the exact arg shape as a fixture and cite the google-auth source line in a comment.
- Exceptions: raise the sanitized error after leaving the `except` block (no `__context__`), drop explicit `from exc` chains, and test `__cause__`, `__context__` and `traceback.format_exception` output for the marker.
