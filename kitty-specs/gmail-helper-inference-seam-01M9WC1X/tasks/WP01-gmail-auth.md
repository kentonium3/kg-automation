---
work_package_id: WP01
title: Gmail credential and account guard
dependencies: []
requirement_refs:
- FR-007
- FR-008
- C-001
- C-002
planning_base_branch: feat/gmail-helper-inference-seam
merge_target_branch: feat/gmail-helper-inference-seam
branch_strategy: Planning artifacts for this mission were generated on feat/gmail-helper-inference-seam. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/gmail-helper-inference-seam unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-gmail-helper-inference-seam-01M9WC1X
base_commit: 0f7f50b9b90f1d7273b96237d184763a0e960187
created_at: '2026-12-15T18:12:03.682123+00:00'
subtasks:
- T001
- T002
- T003
- T004
- T005
phase: Phase 1 - Gmail path
history:
- at: '2026-12-15T18:03:32Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: scripts/google/gmail_auth.py
create_intent:
- scripts/google/gmail_auth.py
- tests/google/test_gmail_auth.py
execution_mode: code_change
model: claude-sonnet-5-5
owned_files:
- scripts/google/gmail_auth.py
- tests/google/test_gmail_auth.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP01 – Gmail credential and account guard

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: `claude`

---

## ⚠️ IMPORTANT: Review Feedback

Check the `review_ref` field in the event log (`spec-kitty agent tasks status`). If this WP came back from review, every feedback item is your TODO list. Record what you changed with `spec-kitty agent tasks add-history WP01 --note "..."`.

---

## Objectives & Success Criteria

Build `scripts/google/gmail_auth.py`, which loads and refreshes a personal-account Gmail token that carries **exactly** the `https://www.googleapis.com/auth/gmail.modify` scope, refuses every account other than `personal`, and fails loudly instead of re-minting.

Done when:
- `gmail_auth.ALLOWED_ACCOUNTS == frozenset({"personal"})` and any other account raises a usage error **before** any path is built or file touched (FR-007).
- The token lives at `~/.config/felix/google/personal/gmail-token.json` (never `token.json`, which calendar owns) and shares `client_secret.json` (D1).
- Refresh runs only when expired, holds a lock, rereads the token after acquiring it, and writes via a unique temp file created `0600` with `O_EXCL`, then `os.replace` (R12 #16).
- A token whose granted scopes are not exactly `{gmail.modify}` is rejected as an auth/config failure (R12 #10).
- 401 and `invalid_grant` classify as **auth-dead** (exit 3 downstream); network, 429 and 5xx classify as **operational** (exit 1) (R12 #11).
- No consent flow exists in the module. No secret value is ever logged, printed or put in an exception message.

## Context & Constraints

- Read first: `kitty-specs/gmail-helper-inference-seam-01M9WC1X/spec.md` (FR-007, FR-008, C-001, C-002, C-006), `plan.md` (D1, D2, IC-01), `research.md` (R1, R2, R12 #10, #11, #16), `contracts/gmail-helper-cli.md`.
- **Model to copy, not reuse:** `scripts/google/calendar_auth.py`. Mirror its structure: `DEFAULT_GOOGLE_DIR`, `_google_dir()` (honours an env override for tests — check what calendar uses and use a Gmail-specific or the same variable consistently), `credential_dir`, `client_secret_path`, `token_path`, `_write_token`, `load_credentials`, and the two typed errors (`CalendarDependencyError`, `CalendarAuthError` at lines ~63–85). **Do not** copy `_validate_account`'s regex as the guard (R2): it admits any name.
- Google libraries are imported lazily inside functions so the module imports without them; a missing library raises `GmailDependencyError` (maps to exit 1, mirroring `calendar_helper.py:784-795`).
- **Security property:** the Gmail helper and the inference seam expose no send, draft, reply or permanent-delete path; the Gmail token is used only by the helper; no email content is logged or persisted.
- Agents never read, print, copy or move real credential files. Tests use `tmp_path` fakes only.

## Branch Strategy

- **Strategy**: populated by finalize-tasks.
- **Planning base branch**: `feat/gmail-helper-inference-seam`
- **Merge target branch**: `feat/gmail-helper-inference-seam`

Execution worktrees are allocated per computed lane from `lanes.json`. Implement command: `spec-kitty agent action implement WP01 --agent claude --mission gmail-helper-inference-seam-01M9WC1X`.

## Subtasks & Detailed Guidance

### Subtask T001 – Account allowlist, credential paths, typed errors

- **Purpose**: make "personal only" structural.
- **Steps**:
  1. Constants: `GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.modify"`, `SCOPES = (GMAIL_SCOPE,)`, `ALLOWED_ACCOUNTS = frozenset({"personal"})`, `DEFAULT_ACCOUNT = "personal"`, `TOKEN_FILENAME = "gmail-token.json"`, `CLIENT_SECRET_FILENAME = "client_secret.json"`.
  2. `def check_account(account: str) -> str` raises `GmailUsageError` (new, maps to exit 2) unless `account in ALLOWED_ACCOUNTS`. Every path builder calls it first.
  3. Typed errors: `GmailUsageError` (exit 2), `GmailAuthError` (exit 3, auth-dead), `GmailOperationalError` (exit 1), `GmailDependencyError` (exit 1). Each carries a fixed `code` string (e.g. `token_missing`, `token_revoked`, `scope_mismatch`, `refresh_failed_auth`, `refresh_failed_transient`, `account_not_allowed`) and **no** interpolated exception text. Expose `exit_code` as a class attribute.
- **Files**: `scripts/google/gmail_auth.py`.

### Subtask T002 – Token load and refresh under a lock

- **Purpose**: refresh safely when two processes start together; never leave a world-readable or half-written token.
- **Steps**:
  1. `load_credentials(account="personal") -> Credentials`: check account; missing token file → `GmailAuthError("token_missing")`; load with `Credentials.from_authorized_user_file(path, SCOPES)`.
  2. If `creds.valid`, return. If expired with a refresh token: take an exclusive `fcntl.flock` on `<token>.lock` (create `0600`), with a bounded wait (e.g. poll `LOCK_NB` for up to 10 s, then `GmailOperationalError("token_lock_timeout")`). After acquiring, **reread** the token file; if it is now valid (another process refreshed), use it. Otherwise call `creds.refresh(Request())`.
  3. Write: `fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)` where `tmp` is a unique name in the same directory (`tempfile`-style random suffix); write `creds.to_json()`; `os.fsync`; `os.replace(tmp, path)`; on any failure unlink `tmp`.
  4. No consent flow (`InstalledAppFlow`) anywhere in the module.
- **Notes**: the calendar `_write_token` is a reference for the shape; the `O_EXCL` + unique name + lock are new requirements.

### Subtask T003 – Granted-scope check

- **Purpose**: an over-scoped token (e.g. full `mail.google.com`) in the personal directory must not be used (R12 #10).
- **Steps**: after load (and after refresh), compare the granted scopes to `{GMAIL_SCOPE}`. Use `creds.granted_scopes` when present, else the `scopes` recorded in the token JSON. Not exactly equal → `GmailAuthError("scope_mismatch")`. A token with no scope information at all is also `scope_mismatch` (fail closed).
- **Notes**: the profile-address check (token belongs to the configured personal address) needs an API call, so it lives in WP03's self-check and command startup, not here. Expose a helper `expected_address(account) -> str` that reads the configured address from `<credential_dir>/gmail-address.txt` (one line, stripped, lower-cased; Kent writes it during provisioning beside the token). A missing or empty file raises `GmailAuthError("address_unconfigured")`. Never hard-code Kent's address in the repo. Use a file, not an env var, because the liveness runner invokes the probe command without a custom environment. WP03 enforces the comparison.

### Subtask T004 – Auth failure classification

- **Purpose**: the liveness probe must report a revoked token as dead (exit 3), not "could not check" (R12 #11).
- **Steps**: `classify_refresh_error(exc) -> GmailAuthError | GmailOperationalError`:
  - `google.auth.exceptions.RefreshError` whose payload indicates `invalid_grant`, `unauthorized_client` or HTTP 401 → `GmailAuthError("token_revoked")`.
  - transport errors, timeouts, 429, 5xx → `GmailOperationalError("refresh_failed_transient")`.
  - anything else → `GmailOperationalError("refresh_failed_unknown")`.
  Inspect structured attributes (`exc.args`, response status) — never include `str(exc)` in the raised error.
  Also export `classify_http_status(status: int)` for WP03 to map API `HttpError`s: 401 → auth-dead, 403 with an auth reason → auth-dead, 429/5xx → operational.

### Subtask T005 – Tests

- **File**: `tests/google/test_gmail_auth.py`.
- **Pattern**: fake `google.*` modules in `sys.modules` exactly as `tests/google/test_calendar_auth.py::_install_fake_google` does (line ~92). Point the Google dir at `tmp_path` through the env override.
- **Cases** (each a separate test):
  - `personal` accepted; `intentional`, `spec-kitty`, `pointerhealth`, `Personal`, `personal ` and `""` refused with exit 2 **and** no file access (assert the directory was never created or listed).
  - Token filename is `gmail-token.json`; calendar's `token.json` in the same dir is never read or written.
  - Missing token → `GmailAuthError` code `token_missing`, exit 3.
  - Valid token → returned without refresh or write.
  - Expired token → refreshed once; written file mode is `0o600`; temp file gone.
  - Two-process race simulation: a token already refreshed by "another process" while waiting on the lock is reread and not refreshed again.
  - Over-scoped token (`mail.google.com`) and under-scoped (`gmail.readonly`) → `scope_mismatch`.
  - `invalid_grant` RefreshError → `token_revoked`, exit 3; a connection error → exit 1.
  - Missing Google libraries → `GmailDependencyError`, exit 1.
  - **Marker test**: plant `SECRET-MARKER-7f3a` in the fake refresh token and in a fake RefreshError message; assert it never appears in any raised error's `str()` or in captured logs (`caplog`) — plus a positive control showing the marker is present in the token file the test wrote.
- **Run**: `python3 -m pytest -q tests/google/test_gmail_auth.py`.

## Risks & Mitigations

- Reusing calendar's token path would hand calendar consumers Gmail access, or overwrite calendar's token. Test both paths explicitly.
- Interpolating exception text can leak a token fragment. Use fixed codes only.

## Review Guidance

- Confirm the allowlist check runs before any filesystem access.
- Confirm there is no consent flow, and no `print`/log of token or client-secret contents.
- Confirm the scope check is exact equality, not "contains".
- Confirm 401/`invalid_grant` → exit 3 and transient → exit 1.

## Activity Log

- 2026-12-15T18:03:32Z – system – Prompt created.
