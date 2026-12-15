---
work_package_id: WP02
title: Gmail transport boundary and message conversion
dependencies: []
requirement_refs:
- FR-001
- FR-002
- FR-006
- NFR-001
- NFR-004
planning_base_branch: feat/gmail-helper-inference-seam
merge_target_branch: feat/gmail-helper-inference-seam
branch_strategy: Planning artifacts for this mission were generated on feat/gmail-helper-inference-seam. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/gmail-helper-inference-seam unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-gmail-helper-inference-seam-01M9WC1X
base_commit: 93ecd34abd86fb8111ef0a5cd1bb36f57a6a9753
created_at: '2026-12-15T18:12:17.410222+00:00'
subtasks:
- T006
- T007
- T008
- T009
- T010
phase: Phase 1 - Gmail path
history:
- at: '2026-12-15T18:03:32Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: scripts/google/gmail_transport.py
create_intent:
- scripts/google/gmail_transport.py
- scripts/google/gmail_body.py
- tests/google/test_gmail_transport.py
- tests/google/test_gmail_body.py
execution_mode: code_change
model: claude-sonnet-5-5
owned_files:
- scripts/google/gmail_transport.py
- scripts/google/gmail_body.py
- tests/google/test_gmail_transport.py
- tests/google/test_gmail_body.py
- tests/google/fixtures/gmail/**
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP02 – Gmail transport boundary and message conversion

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: `claude`

---

## ⚠️ IMPORTANT: Review Feedback

Check `review_ref` in the event log (`spec-kitty agent tasks status`). If this WP came back from review, every feedback item is your TODO list. Record changes with `spec-kitty agent tasks add-history WP02 --note "..."`.

---

## Objectives & Success Criteria

Two small library modules that WP03's CLI builds on:

1. `scripts/google/gmail_transport.py` — the **single** place any Gmail API method is invoked, with an explicit allowlist (R12 #9). Nothing else in `scripts/google/gmail_*` may touch the API client.
2. `scripts/google/gmail_body.py` — pure functions turning a `users.messages.get(format="full")` payload into a MessageRef plus bounded plain text (FR-001, FR-002, NFR-004).

Done when:
- `gmail_call(service, resource, method, **kwargs)` executes only `(resource, method)` pairs in `ALLOWED_CALLS` and raises `ForbiddenGmailCall` for anything else **before** touching `service`.
- `ALLOWED_CALLS` is exactly: `users.getProfile`, `messages.list`, `messages.get`, `messages.modify`, `messages.batchModify`, `messages.trash`, `threads.list`, `threads.get`, `labels.list`, `labels.create`. (No `threads.modify`/`threads.trash`: mutations act on message IDs only, R12 #12.)
- Body conversion prefers the first `text/plain` part, else converts `text/html` with the stdlib `html.parser` (scripts/styles stripped, entities decoded), cuts at a UTF-8 boundary ≤ `max_bytes` (default and maximum 65536), and reports `truncated` and `full_size_bytes`.
- No function in either module logs, prints or embeds message content in an exception.

## Context & Constraints

- Read first: `contracts/gmail-helper-cli.md` (Forbidden, Transport boundary, Body conversion, Output handling), `data-model.md` (Gmail message reference), `research.md` R12 #6, #7, #9, #12.
- The API client object comes from `googleapiclient.discovery.build("gmail", "v1", credentials=creds, cache_discovery=False)` — built in WP03, passed in here. This module must not import `googleapiclient` at module level.
- `gmail_call` maps `(resource, method)` to the discovery chain: `service.users().<resource>().<method>(userId="me", **kwargs).execute()`, with `users.getProfile` → `service.users().getProfile(userId="me").execute()`. Implement the chain with an explicit dispatch table of lambdas (one per allowed pair), **not** `getattr` on a caller-supplied name, so the allowlist is the code itself.
- **Security property:** the Gmail helper and the inference seam expose no send, draft, reply or permanent-delete path; the Gmail token is used only by the helper; no email content is logged or persisted.

## Branch Strategy

- **Planning base branch**: `feat/gmail-helper-inference-seam`
- **Merge target branch**: `feat/gmail-helper-inference-seam`
- Implement: `spec-kitty agent action implement WP02 --agent claude --mission gmail-helper-inference-seam-01M9WC1X`.

## Subtasks & Detailed Guidance

### Subtask T006 – Transport boundary

- **Steps**:
  1. `ALLOWED_CALLS: Final[frozenset[tuple[str, str]]]` as listed above.
  2. `_DISPATCH: dict[tuple[str,str], Callable[[Any, dict], Any]]` — one lambda per allowed pair building the request. Assert at import that `set(_DISPATCH) == ALLOWED_CALLS`.
  3. `def gmail_call(service, resource: str, method: str, **kwargs) -> dict`: reject unknown pairs with `ForbiddenGmailCall(resource, method)` (message names only the pair); else execute.
  4. Error mapping: catch `googleapiclient.errors.HttpError` (import lazily inside the except path, or match by duck type `resp.status`) and raise `GmailApiError(status=int, code=<fixed>)` — `code` from a fixed set (`unauthorized`, `forbidden`, `not_found`, `rate_limited`, `server_error`, `bad_request`, `other`). Never include the response body or `str(exc)`. Do not import `gmail_auth` here (WP01 runs in parallel). WP03 maps `GmailApiError.status` to exit codes through WP01's `classify_http_status`.
  5. Socket/transport errors → `GmailApiError(status=0, code="network")`.
- **Notes**: keep this module dependency-free at import time.

### Subtask T007 – Body conversion and ceiling

- **Steps**:
  1. Walk the MIME tree in `payload` (`parts` recursive). Pick the first `text/plain` part with data; else the first `text/html`; else empty text with `source_format="none"` — add `"none"` to the allowed values and note it in your commit, since the contract lists only two formats.
  2. Decode `body.data` with `base64.urlsafe_b64decode` (pad as needed), then decode bytes with the part's `charset` (from `headers` Content-Type) falling back to UTF-8 with `errors="replace"`.
  3. HTML → text: an `html.parser.HTMLParser` subclass that drops `script`/`style` content, inserts newlines at block tags (`p`, `br`, `div`, `li`, `tr`, `h1`–`h6`), and uses `convert_charrefs=True`. Collapse runs of blank lines.
  4. `full_size_bytes = len(text.encode("utf-8"))`. If over `max_bytes`, cut the encoded bytes at `max_bytes` and back off to a valid UTF-8 boundary (`decode("utf-8", errors="ignore")` on the cut slice is acceptable). `truncated = full_size_bytes > max_bytes`.
  5. Validate `1 <= max_bytes <= 65536`, else `ValueError`.
- **Parallel**: independent of T006.

### Subtask T008 – Metadata extraction

- `def message_ref(msg: dict) -> dict` returning `id`, `thread_id`, `from`, `to`, `subject`, `date`, `label_ids` (list), `category` (derived from `CATEGORY_*` labels: `primary`, `promotions`, `social`, `updates`, `forums`, else `null`), `has_list_unsubscribe` (bool from the `List-Unsubscribe` header). Header lookup is case-insensitive. Works for both `format="metadata"` and `format="full"` payloads.
- `def read_result(msg, max_bytes) -> dict` = `message_ref` + `text`, `truncated`, `full_size_bytes`, `source_format`.

### Subtask T009 – Error and logging discipline

- Provide `install_log_guard()` that sets the `googleapiclient`, `google_auth_httplib2`, `urllib3` and `httplib2` loggers to `WARNING` and attaches a filter that drops any record whose message or args exceed 200 characters or contain a newline (bodies), replacing it with a fixed `"<suppressed>"` record. WP03 calls it at CLI start.
- Module-level rule: no `print`, no `logging` of anything derived from a message payload. Add a short module docstring stating that stdout data from these functions is caller data and must not be persisted (R12 #6).

### Subtask T010 – Tests

- **Fixtures** in `tests/google/fixtures/gmail/`: synthetic JSON modelled on real `users.messages.get(format=full)` shapes — `plain.json`, `multipart_alternative.json`, `html_only.json` (with `<script>` and `&amp;`), `big_plain.json` (> 64 KB, includes multi-byte characters straddling the cut), `latin1_charset.json`, `no_text.json`, `metadata_only.json`. **No real mail.**
- `tests/google/test_gmail_transport.py`:
  - every allowed pair dispatches to the right chain on a fake service (record calls);
  - `("messages","send")`, `("drafts","create")`, `("messages","delete")`, `("messages","batchDelete")`, `("messages","insert")`, `("messages","import")`, `("messages","untrash")`, `("threads","modify")`, `("threads","trash")` raise `ForbiddenGmailCall` and the fake service records **zero** calls;
  - `set(_DISPATCH) == ALLOWED_CALLS`;
  - HttpError 401/403/404/429/500 map to the fixed codes; a planted body marker `CONTENT-MARKER-91c2` in the fake error response never appears in the raised error (positive control: the marker is in the fake response).
- `tests/google/test_gmail_body.py`: plain preferred over HTML; HTML-only converted, script/style dropped, entities decoded; ceiling cut lands on a UTF-8 boundary and `truncated`/`full_size_bytes` are right; under-ceiling → `truncated=False`; charset honoured; `max_bytes` out of range raises; metadata fields and category derivation; `has_list_unsubscribe` true/false.
- **Run**: `python3 -m pytest -q tests/google/test_gmail_transport.py tests/google/test_gmail_body.py`.

## Risks & Mitigations

- A `getattr(service, name)` dispatcher would let a caller-supplied string reach any method. Use the explicit table.
- Cutting UTF-8 mid-character corrupts the last glyph; test with multi-byte text at the boundary.

## Review Guidance

- Allowlist is the code (dispatch table), asserted equal to the constant.
- No thread mutations, no send/draft/delete/untrash anywhere.
- No content in errors or logs; marker tests have positive controls.

## Activity Log

- 2026-12-15T18:03:32Z – system – Prompt created.
