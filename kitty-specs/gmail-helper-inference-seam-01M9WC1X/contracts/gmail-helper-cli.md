# Contract: `scripts.google.gmail_helper` CLI

Invocation: `<felix-email venv python> -m scripts.google.gmail_helper [--account personal] [--json] <command> [...]`

## Global flags

| Flag | Meaning |
|---|---|
| `--account` | Default `personal`. Any other value exits 2 before any file or network access (FR-007). |
| `--json` | Emit one JSON line on stdout before the `SUMMARY:` line |
| `--dry-run` | On modify commands, report the change and make 0 modify calls (FR-005, NFR-003) |
| `--self-check` | Top-level. Load and refresh the token, verify scopes = {gmail.modify} and the profile address = the configured personal address, and call `users.getProfile`. Prints one fixed status line only. Exits 0 alive, 3 auth dead (401, `invalid_grant`, missing or revoked token, wrong scope or account), 1 dependency, network, 429 or 5xx failure (R12 #10, #11). |

## Commands

| Command | Arguments | JSON result |
|---|---|---|
| `list` | `--query Q` (Gmail search syntax, default `in:inbox`), `--max N` (1–500, default 50), `--page-token T`, `--threads` | `{"status":"ok","items":[MessageRef...],"next_page_token":T\|null}` |
| `read` | `--id MESSAGE_ID`, `--max-bytes N` (≤ 65536, default 65536) | `{"status":"ok","message":MessageRef+{text,truncated,full_size_bytes,source_format}}` |
| `label` | `--id ID ...`; `--add NAME ...`; `--remove NAME ...`; `--create-missing` | `{"status":"ok","changed":[ids],"unchanged":[ids],"created_labels":[names],"dry_run":bool}` |
| `archive` | `--id ID ...` | `{"status":"ok","changed":[ids],"unchanged":[ids],"dry_run":bool}` |
| `trash` | `--id ID ...` | `{"status":"ok","changed":[ids],"unchanged":[ids],"dry_run":bool}` |

How "unchanged" is decided:
- `label` reads the current labels first, so adding a label that is already present (or removing one that is absent) is reported unchanged and makes no modify call (FR-003).
- `archive` treats a message already without the `INBOX` label as unchanged.
- `trash` treats a message already carrying the `TRASH` label as unchanged.
- Mutations act on message IDs only. Thread mutations are deliberately absent, because they would touch every message in the thread (R12 #12).

## Stdout, stderr and exit codes (same as the calendar helper)

**Stdout:**
- optional sorted-key JSON line first;
- last line always `SUMMARY: k=v ...`, with counts and IDs only.

**Stderr:** `ERROR: <message>` only. An error message never includes body, subject or snippet text.

**Exit codes:**

| Code | Meaning |
|---|---|
| 0 | ok |
| 1 | operational error (including missing Google libraries) |
| 2 | usage error, including a forbidden account |
| 3 | auth failure (the token is missing, revoked or unrefreshable) |

## Output handling (R12 #6, #7)

- Stdout from `list` and `read` is **caller data**. No deploy script, probe or launcher may write it to a file or log, and `--self-check` never emits it.
- Errors are fixed codes plus allowlisted fields such as message ID and HTTP status. Exception text is never interpolated, and SDK and `googleapiclient` logging is capped at WARNING with a body-dropping filter.
- Refresh holds `<token>.lock`, rereads the token after acquiring the lock, and writes through a unique temp file created at 0600 with `O_EXCL` (R12 #16).

## Forbidden (FR-006)

The module and its imports from `scripts/google/gmail_*` contain no reference to the Gmail API methods `send`, `drafts`, `delete`, `batchDelete`, `import`, `insert` or `untrash`, and no `.messages().send` or `.drafts()`.

`tests/google/test_gmail_no_send.py` enforces this:
- it parses the AST of every `scripts/google/gmail_*.py` file and rejects any attribute access or string literal matching the forbidden set;
- as a positive control, the same check runs on a fixture copy with a planted `.send(` call and must go red.

**Transport boundary (R12 #9):** every Gmail API call goes through one `_gmail_call(resource, method, **kw)` function with an explicit allowlist. The AST test also asserts that no other code in `scripts/google/gmail_*` touches the client object, `httplib2`, `requests`, `urllib` or `http.client`. Positive controls on fixture copies go red for each of these: a planted `.send(`, `getattr(x, "se"+"nd")`, and a raw `urllib.request` POST.

The allowlist, where anything else fails: `users.getProfile`, `messages.list`, `messages.get`, `messages.modify`, `messages.batchModify`, `messages.trash`, `threads.list`, `threads.get`, `labels.list`, `labels.create`.

## Body conversion (FR-002)

- **Part preference:** the first `text/plain` part, else `text/html` converted to text with the standard library's `html.parser`. Scripts and styles are stripped and entities decoded.
- **Ceiling:** the cut is made at a UTF-8 boundary, no more than `--max-bytes`.
- **Size and truncation:** `full_size_bytes` is the decoded size before the cut, and `truncated` is true when that size is greater than `--max-bytes`.
