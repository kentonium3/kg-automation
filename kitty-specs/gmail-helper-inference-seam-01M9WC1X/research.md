# Research: Gmail helper, inference seam and email spend cap

Sources:
- a read-only codebase survey (2026-12-15);
- a read-only office2 inspection as `claude` (2026-12-15). Names and metadata only were listed, and no secret was read.

## R1. Gmail credential shape
- **Decision**: a separate token `personal/gmail-token.json` with the scope `https://www.googleapis.com/auth/gmail.modify`. It reuses `personal/client_secret.json` (Desktop client, GCP project `felix-personal`).
- **Rationale**:
  - The calendar token (`personal/token.json`) carries `calendar.events` and `spreadsheets`, and calendar, sheets and timelog consume it. Adding Gmail to it would give all of them mail access.
  - A separate token keeps least privilege and gets its own liveness probe.
  - The auth pattern refreshes only when the token is expired, raises a typed auth error on any refresh failure, writes atomically at 0600, and never runs a consent flow (`scripts/google/calendar_auth.py:132-246`).
- **Alternatives**: one combined token was rejected for blast radius. The full `mail.google.com` scope was rejected because it permits permanent delete (C-002).
- **Open at implement**: confirm the `felix-personal` project has the Gmail API enabled. Kent's re-consent will fail clearly if not, and the runbook covers enabling it.

## R2. Account guard
- **Finding**: the calendar check (`calendar_auth.py:59, 97-109`) is a charset regex only, so it admits any account name.
- **Decision**: `gmail_auth.ALLOWED_ACCOUNTS = frozenset({"personal"})`, checked before any path is built. Anything else is a usage error (exit 2).

## R3. Dependencies and venv
- **Finding**:
  - The calendar venv `/data/services/openclaw/felix-calendar/venv` (Python 3.12.3) has the Google libraries (pins in `scripts/deploy/deploy-felix-calendar-helper.py:88-94`), but no `anthropic`, `httpx` or `jsonschema`.
  - System Python has only an old `jsonschema` 4.10.3.
  - `requirements.txt` is an audited surface (`audited-surfaces.json:67-77`), and venv pins are not.
- **Decision**: a new venv `/data/services/openclaw/felix-email/venv`, built by the deploy script with `uv`, the way the calendar deploy does. It pins the three Google packages, `anthropic`, `jsonschema` and `httpx`. Exact versions are fixed at implement time and recorded in the deploy script and runbook.
- **Supply-chain (DIRECTIVE_051, advisory)**:
  - **Dependency choice:** all six packages are first-party or widely used: Google, Anthropic, the python-jsonschema org and encode/httpx. No new transitive ecosystem is introduced.
  - **Install safety:** pins are exact `==` versions installed from PyPI by `uv` into an isolated venv, with no post-install scripts beyond wheels.
  - **Verification:** the deploy's import check confirms each version.
  - **Not done:** hash pinning (`--require-hashes`) is not used by the existing calendar deploy, and it is not added here, for consistency. That deferral is recorded.
  - **Adversarial squad:** the dependency set is not new to the repo (`anthropic` and `jsonschema` are already declared, and the Google packages are already deployed). So no adversarial-squad pass is run for the dependency decision. The post-plan independent review covers the plan as a whole.

## R4. Shared library location
- **Finding**: `scripts/lib/` doesn't exist. Shared code lives in `scripts/common/`: `alert_bus/`, `state_log.py`, `vikunja_client.py`, `deadman.py`. `docs/design/helper-script-conventions.md:34, 38, 309-314` names `scripts/lib/`.
- **Decision**: `scripts/common/inference/`. A follow-up issue will fix the conventions doc. It is out of scope here.

## R5. Existing LLM callers (fit check, not migrated)
- `scripts/issue_queue/model.py`: urllib with an OIDC bearer token, model `claude-haiku-5-5`, a call-count budget and usage capture (`:51, 307-336, 471, 490-500, 638`).
- `scripts/doc_audit/judgment/client.py`: the `anthropic` SDK, with the key from `/data/services/openclaw/secrets/anthropic` (`:70-74`; `doc_audit/config.py:88`).
- `scripts/habits/judgment/disambiguate_reply.py`: the SDK with the same key file, model `claude-haiku-4-5`, and hand-written JSON validation (`:60, 64, 350-365, 439`).
- **Implication**: the seam's call shape (function, input text plus structured context, schema) fits all three: each sends one prompt and parses one JSON object. `issue_queue`'s OIDC auth would need a third key-source type later; the key abstraction is a "key source" so it can be added.

## R6. Prices
- **Finding**: the only table is `scripts/openclaw/heartbeat_gate/baselines/measure-tokens.py:127-133`, May 2026 and stale.
- **Decision**: prices live in `functions.yaml` under `prices.<model>` with `input_per_mtok`, `output_per_mtok`, `cache_read_per_mtok`, `cache_write_per_mtok` and `effective_date`. Config load fails if an Anthropic-served model has no price. Local providers are priced at 0.
- **Open at implement**: current Haiku and Sonnet list prices are filled in from Anthropic's pricing page on the implement date and cited in the commit. They are not guessed.

## R7. Records, retention and budget day *(superseded in part by R12, 2026-12-15: one reservation journal kept 365 days replaces `records.py` and the separate usage and undecided files; the UTC budget day stands)*
- **Finding**:
  - `scripts/common/state_log.py` appends JSONL under `/data/services/openclaw/state` with no retention.
  - The alert-bus ledger uses one file per UTC day with `RETENTION_DAYS = 30` pruning (`scripts/common/alert_bus/ledger.py:38-51, 94`).
- **Decision**: a dedicated `records.py` following the alert-bus daily-file pattern, because budget accounting needs per-UTC-day totals. Usage is kept 90 days and undecided records 365 days. The budget day is the UTC calendar day.
- **Concurrency**: callers are single-process today. An `fcntl.flock` on `<dir>/.lock` serialises appends and budget reads, so a later scheduled run can't double-count.

## R8. Budget overshoot bound *(superseded by R12, 2026-12-15: reserve-before-dispatch means admission refuses when spent + reserved + this call's maximum cost would exceed the cap, so there is no overshoot)*
- **Finding**: the cost of a call is known only after it returns.
- **Decision**: refuse when `spent_today(group) >= cap`. The worst-case overshoot is one call's maximum cost, `max_tokens × output price + input`. With Haiku-class models and `max_tokens ≤ 1024`, that is under $0.01 against a $3 cap. The console spend limit on the `felix-email` workspace (FR-021) is the hard outer bound.

## R9. Alerting *(amended by R12 #18–19, 2026-12-15: markers record attempted vs delivered, up to 3 attempts per key per day, and failure alerts are added)*
- **Finding**: `scripts.common.alert_bus.emit(Alert(source, severity, title, description, action, details))`, with severities INFO, WARN, ERROR and CRITICAL mapped to ntfy priorities (`alert_bus/model.py:78-104`).
- **Decision**: budget exhaustion sends `WARN` with source `inference-budget`, at most once per group per UTC day. The guard is a marker file written under the lock before emit. If the emit fails, the marker is kept and the failure is logged, so a broken alert path never causes an alert storm.

## R10. Liveness probe
- **Finding**:
  - `scripts/security/credential_health_check/liveness.py` runs the `liveness_probe.command` from each manifest entry. Exit 0 means alive.
  - An exit code listed in `dead_exit_codes` means dead (verified false). Anything else means `probe-error` (could not check).
  - The timer `credential-liveness-probe.timer` runs every 6 h.
  - The only probe today is the calendar's, with `dead_exit_codes: [3]`.
- **Decision**: a new manifest entry `felix-google-personal-gmail` with the probe `[felix-email venv python, -m, scripts.google.gmail_helper, --self-check, --account, personal]` and `dead_exit_codes: [3]`.
  - Missing Google libraries exit 1, not 3, mirroring `calendar_helper.py:784-795`.
  - The entry merges with `enabled: false` and is enabled after Kent provisions the token.

## R11. gog manifest contradiction
- **Finding**: `gog-credentials-keyring` (`credential-manifest.json:248`) is `active`, but its `liveness_probe_removed` note (`:269`) calls gog decommissioned. Meanwhile the calendar entry (`:426`) says gog remains active for Gmail, Drive and others.
- **Decision**: rewrite the note to say gog remains active for `main`'s ad hoc Gmail lookups until it is replaced after mission 2 (#680), and remains liveness-skipped. Status stays `active`.

## R12. Post-plan review dispositions (Codex GPT-6, 2026-12-15)

The review is saved verbatim in `post-plan-review-codex.txt`. Each finding was rated by realistic likelihood. Every one is folded in except #1, which changes a confirmed invariant and goes to Kent.

| # | Sev | Disposition |
|---|---|---|
| 1 | BLOCKER | **Kent decides.** The invariant "Felix cannot send" over-claims. `gmail.modify` can send, and gog still reaches Gmail from `main` (#680, out of scope C-004). The proposal narrows it to: *the Gmail helper and the inference seam expose no send, draft, reply or permanent-delete path, and the Gmail token is used by nothing else*. Felix-wide "cannot send" is reached when gog Gmail is retired after mission 2. |
| 2–5, 15 | BLOCKER/MAJOR | **Adopted: a single reservation journal.** Each call writes, under one `fcntl` lock, a `reserve` entry holding the call's maximum cost and its accounting day, then dispatches. It later writes a `settle` entry with the actual cost and the outcome. Admission counts settled cost plus open reservations. An open reservation with no settle (crash or timeout) keeps charging its maximum. The retry reserves again and is refused if the allowance is gone. The undecided query reads the same journal, so the records can't disagree. One journal, kept 365 days. It replaces the separate usage and undecided files. |
| 3 | MAJOR | **Adopted.** Maximum cost = `estimated_input_tokens × input price` (prompt length in bytes ÷ 3, as a conservative estimate) + `max_tokens × output price`. Email functions are capped at `max_tokens ≤ 2048` by config policy, and the prompt is capped at 96 KB. "Stops cold" now means *no call is admitted once settled + reserved ≥ cap*. |
| 6 | MAJOR | **Adopted.** Helper stdout is caller data. The contract says no deploy, probe or launcher may persist it, and `--self-check` prints a fixed status line only. The live smoke test prints counts and IDs, not subjects (quickstart amended). |
| 7 | MAJOR | **Adopted.** Errors are fixed codes plus allowlisted fields. Exceptions are never interpolated. SDK logging is pinned to WARNING with a filter dropping request and response bodies. Tests plant markers in provider errors, validation errors and chained exceptions, and assert the marker is absent from stderr, logs and the journal. |
| 8 | MAJOR | **Adopted.** `subject_ref` must match `^gmail:[0-9a-f]{8,32}$` or be null. Every persisted string field is an identifier or an enum, validated before the provider call. |
| 9 | MAJOR | **Adopted.** All Gmail API access goes through one `_gmail_call(resource, method, **kw)` function with an explicit allowlist. The AST test asserts that no other module in `scripts/google/gmail_*` touches the client or `httplib2`/`requests`/`urllib`. Positive controls cover a planted `.send(`, a `getattr(..., "se"+"nd")` and a raw `urllib` POST. |
| 10 | MAJOR | **Adopted.** On load, the token's granted scopes must equal `{gmail.modify}` exactly, and `getProfile().emailAddress` must equal the configured address for `personal`. Anything else is an auth/config failure. Fixtures cover over-scoped and foreign-account tokens. |
| 11 | MAJOR | **Adopted.** In `--self-check` and every command, HTTP 401 and `invalid_grant` map to exit 3. Network failures, 429 and 5xx map to exit 1. |
| 12 | MAJOR | **Adopted, simplified.** Mutations take message IDs only, so there are no thread mutations. `list --threads` stays read-only. |
| 13 | MAJOR | **Adopted.** Cross-field policy is checked at load: an `anthropic` provider can't be `local: true`; any non-local provider model needs a price; `email.*` functions must use budget group `email`. |
| 14 | MAJOR | **Adopted.** The SDK uses `max_retries=0`. Each attempt has its own `timeout_seconds`, and lock acquisition has a 10 s timeout that fails closed. The total is bounded by 2 × timeout + 10 s. |
| 16 | MAJOR | **Adopted.** Token refresh holds a lock and rereads the token after acquiring it. The temp file is uniquely named and created at mode 0600 (`os.open` with `O_EXCL`). |
| 17 | MAJOR | **Adopted, simplified.** Validation happens in two steps: the seam validates the envelope with its own schema, then validates `decision` against the caller's schema on its own, so `$ref` resolution is untouched. The provider is given both, with the caller schema as a separate block. |
| 18 | MAJOR | **Adopted.** The marker records `attempted` and `delivered`, and the `AlertResult` is inspected. Undelivered alerts are retried on later refusals, at most 3 attempts per group per day. Acceptance: exactly one *delivered* alert, or 3 recorded failed attempts. |
| 19 | MAJOR | **Adopted.** Token failure alerts through the liveness probe, which already exists. Failed outcomes (`schema_invalid`, `provider_error`, `timeout`, `record_write_failed`) send one WARN alert per function per UTC day, deduplicated the same way. Alerts carry no content. |
| 20 | MAJOR | **Adopted.** Unknown functions and config errors raise before admission and are not calls, so nothing is recorded. `attempts` is 0–2, with 0 for refused. `subject_ref` is required for `email.*` decision functions. |
| 21 | MINOR | **Adopted.** Pruning runs on every write and every CLI run. Budget markers are kept 30 days. |
