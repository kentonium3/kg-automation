---
work_package_id: WP03
title: Gmail helper CLI and no-send enforcement
dependencies:
- WP01
- WP02
requirement_refs:
- FR-001
- FR-007
- FR-009
- NFR-001
- NFR-003
- FR-002
- FR-003
- FR-004
- FR-005
- FR-006
- SC-001
planning_base_branch: feat/gmail-helper-inference-seam
merge_target_branch: feat/gmail-helper-inference-seam
branch_strategy: Planning artifacts for this mission were generated on feat/gmail-helper-inference-seam. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/gmail-helper-inference-seam unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-gmail-helper-inference-seam-01M9WC1X
base_commit: c9efb37ac068bb9f75e0f02e64cd3ded49ccd73f
created_at: '2026-12-15T18:37:24.102275+00:00'
subtasks:
- T011
- T012
- T013
- T014
- T015
- T016
phase: Phase 1 - Gmail path
history:
- at: '2026-12-15T18:03:32Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: scripts/google/gmail_helper.py
create_intent:
- scripts/google/gmail_helper.py
- tests/google/test_gmail_helper.py
- tests/google/test_gmail_no_send.py
execution_mode: code_change
model: claude-sonnet-5-5
owned_files:
- scripts/google/gmail_helper.py
- tests/google/test_gmail_helper.py
- tests/google/test_gmail_no_send.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP03 – Gmail helper CLI and no-send enforcement

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: `claude`

---

## ⚠️ IMPORTANT: Review Feedback

Check `review_ref` in the event log (`spec-kitty agent tasks status`). If this WP came back from review, every feedback item is your TODO list. Record changes with `spec-kitty agent tasks add-history WP03 --note "..."`.

---

## Objectives & Success Criteria

Ship `python3 -m scripts.google.gmail_helper`, the CLI in `contracts/gmail-helper-cli.md`, built on WP01 (`gmail_auth`) and WP02 (`gmail_transport`, `gmail_body`). Plus the AST test that makes the no-send property impossible to erode silently (FR-006).

Done when:
- Commands `list`, `read`, `label`, `archive`, `trash` and top-level `--self-check` behave exactly as the contract says, with `--json`, `--dry-run`, `--account`.
- Stdout: optional sorted-key JSON line, then a final `SUMMARY: k=v ...` line with counts and IDs only. Stderr: `ERROR: <fixed code>` lines only. Exit codes 0/1/2/3.
- `--account` other than `personal` exits 2 before any file or network access.
- Every Gmail call goes through `gmail_transport.gmail_call`. The AST test proves no other code in `scripts/google/gmail_*.py` touches the client, `httplib2`, `requests`, `urllib` or `http.client`, and has red-on-plant positive controls.
- `--dry-run` on any modify command makes **zero** modify calls (NFR-003); the same fixture without `--dry-run` makes the expected modify call (FR-005 pairing).
- `--self-check` loads/refreshes the token, verifies exact scope (WP01) and that `users.getProfile().emailAddress` equals `gmail_auth.expected_address("personal")`, and prints one fixed status line. Exit 0 alive; 3 auth-dead (missing/revoked token, wrong scope, wrong account, unconfigured address, 401); 1 dependency/network/429/5xx.

## Context & Constraints

- Read first: `contracts/gmail-helper-cli.md` (the whole file is the contract), `spec.md` US1 and US5, `research.md` R10, R12 #6, #9–#12.
- Model the CLI on `scripts/google/calendar_helper.py`: `_emit_summary`, the `--self-check` top-level flag (lines ~624–640, ~675–775), `main(argv)` returning an int, and the dependency-error handling (~784–795). Use `python3 -m scripts.google.gmail_helper` invocation form (imports `scripts.google.*`).
- Build the service with `googleapiclient.discovery.build("gmail", "v1", credentials=creds, cache_discovery=False)` inside one function `_build_service(creds)`; it is the only place the client is constructed. Call `gmail_transport.install_log_guard()` at the top of `main`.
- **Profile-address check** runs at the start of every command (not only self-check), so a foreign-account token is never used for anything. Cache the result per process.
- **Security property:** the Gmail helper and the inference seam expose no send, draft, reply or permanent-delete path; the Gmail token is used only by the helper; no email content is logged or persisted.

## Branch Strategy

- **Planning base branch**: `feat/gmail-helper-inference-seam`
- **Merge target branch**: `feat/gmail-helper-inference-seam`
- Implement: `spec-kitty agent action implement WP03 --agent claude --mission gmail-helper-inference-seam-01M9WC1X`.

## Subtasks & Detailed Guidance

### Subtask T011 – CLI skeleton

- argparse with global flags at the top level **and** on each subcommand (as calendar does) so `--self-check --account personal` parses.
- Account guard: call `gmail_auth.check_account` first thing; `GmailUsageError` → `ERROR: account_not_allowed`, exit 2.
- One `try` in `main` maps typed errors to exit codes: `GmailUsageError`→2, `GmailAuthError`→3, `GmailDependencyError`/`GmailOperationalError`→1, `GmailApiError`→ via `gmail_auth.classify_http_status(status)`, `ForbiddenGmailCall`→1 (a programming error; it must never happen). Print only `ERROR: <code>`; never `str(exc)`.
- `_emit_summary(dict)` prints `SUMMARY: ` + space-joined `k=v` in a stable key order; values are ints, IDs or fixed words.

### Subtask T012 – `list` and `read`

- `list --query Q --max N --page-token T [--threads]`: `messages.list` (or `threads.list` with `--threads`), then `messages.get(format="metadata", metadataHeaders=[From,To,Subject,Date,List-Unsubscribe])` per ID → `gmail_body.message_ref`. `--max` 1–500 (argparse error → exit 2). JSON: `{"status":"ok","items":[...],"next_page_token":...}`. SUMMARY: `op=list count=N next_page=yes|no`.
- `read --id ID --max-bytes N`: `messages.get(format="full")` → `gmail_body.read_result`. JSON per contract. SUMMARY: `op=read id=<id> truncated=true|false full_size_bytes=N` — no subject.
- Without `--json`, list/read print only the SUMMARY line (content goes to stdout only when asked for).

### Subtask T013 – `label`, `archive`, `trash`, `--dry-run`

- Message IDs only (`--id ID ...`, 1–1000). No `--thread-id` option.
- `label --add NAME... --remove NAME... [--create-missing]`: `labels.list` to resolve names → IDs; missing name without `--create-missing` → exit 2 `label_not_found`; with it, `labels.create` (skipped and reported under dry-run). For each message, `messages.get(format="minimal")` to read current `labelIds`; compute the delta; empty delta → `unchanged`; else `messages.modify` (or one `messages.batchModify` per identical delta group). Re-running is a no-op (FR-003).
- `archive`: delta = remove `INBOX` where present.
- `trash`: messages already labelled `TRASH` → unchanged; else `messages.trash`.
- `--dry-run`: compute and report `changed`/`unchanged`/`created_labels`, `dry_run: true`, and make **no** call to `messages.modify`, `messages.batchModify`, `messages.trash` or `labels.create`. Reads are allowed.
- SUMMARY: `op=<cmd> changed=N unchanged=M dry_run=true|false`.

### Subtask T014 – `--self-check`

- Load creds (WP01, which checks scope), build service, `users.getProfile`, compare `emailAddress.lower()` to `expected_address("personal")`; mismatch → `GmailAuthError("account_mismatch")` exit 3.
- Print exactly `SUMMARY: op=self-check status=ok account=personal` on success. Nothing else on stdout.
- Missing Google libraries → exit 1 (`dependency_missing`), mirroring calendar.

### Subtask T015 – No-send AST test (`tests/google/test_gmail_no_send.py`)

- A reusable checker `scan(path) -> list[str]` that parses a file with `ast` and reports:
  1. any `Attribute` or `Name` whose identifier is in `{send, drafts, delete, batchDelete, insert, import_, untrash}` (`import` cannot be an attribute name in source; match the string literal instead);
  2. any `Constant` string equal to one of `send`, `drafts`, `delete`, `batchDelete`, `import`, `insert`, `untrash`, or containing `"/send"`;
  3. any call to `getattr`/`setattr` whose name argument is not a plain string literal (dynamic attribute access), or any `BinOp` string concatenation inside a `getattr` argument;
  4. any import of `httplib2`, `requests`, `urllib`, `urllib.request`, `http.client`, `socket` in any `scripts/google/gmail_*.py` file;
  5. any reference to `googleapiclient.discovery.build` or `.users()` outside `gmail_helper._build_service` and `gmail_transport`'s dispatch table.
- Run it over every `scripts/google/gmail_*.py` and assert no findings.
- **Positive controls** (must go red): copy `gmail_helper.py` into `tmp_path` and plant, one per test: `service.users().messages().send(userId="me", body={}).execute()`; `getattr(svc, "se" + "nd")`; `import urllib.request; urllib.request.urlopen("https://gmail.googleapis.com/...", data=b"x")`; `service.users().drafts()`. Assert `scan` reports each.
- Rules 1–2 will also flag the transport module's own allowlist if it names forbidden methods — it must not; the forbidden list lives only in this test.

### Subtask T016 – Helper CLI tests (`tests/google/test_gmail_helper.py`)

- Fake service object that records `(resource, method, kwargs)` and returns fixture payloads (reuse WP02 fixtures under `tests/google/fixtures/gmail/`). Patch `_build_service` and `gmail_auth.load_credentials`/`expected_address`.
- Cases: list paging; read truncation flags; label idempotence (second run `changed=[]`, zero modify calls); `--create-missing`; archive/trash unchanged detection; **dry-run makes zero modify calls** and the paired non-dry-run makes them; non-personal account exits 2 with no auth call; self-check ok / account mismatch (3) / 401 (3) / 503 (1) / missing libs (1); stderr contains only `ERROR: <code>` lines.
- **Content marker**: a fixture whose subject and body contain `CONTENT-MARKER-5d8e`. Run every command with `caplog` and capsys; assert the marker appears on stdout only for `read --json`/`list --json` (positive control) and never in stderr, logs, or SUMMARY lines.
- **Run**: `python3 -m pytest -q tests/google`.

## Risks & Mitigations

- `messages.batchModify` silently accepts IDs it can't find; idempotence still needs the per-message read first.
- A future "convenience" thread command would bypass the message-ID rule; the AST test only catches forbidden names, so reviewers must check for `threads.modify`/`threads.trash` too (the transport allowlist rejects them at runtime).

## Review Guidance

- Run the no-send positive controls and confirm each goes red.
- Confirm the profile-address check runs on every command, not just self-check.
- Confirm dry-run is inert by call counts, not by inspection.

## Activity Log

- 2026-12-15T18:03:32Z – system – Prompt created.
