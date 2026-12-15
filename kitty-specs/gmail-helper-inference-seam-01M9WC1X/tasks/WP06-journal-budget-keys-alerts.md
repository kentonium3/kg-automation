---
work_package_id: WP06
title: Journal, budget, keys and alerts
dependencies:
- WP04
requirement_refs:
- FR-016
- FR-017
- FR-019
- FR-021
- NFR-002
- NFR-006
planning_base_branch: feat/gmail-helper-inference-seam
merge_target_branch: feat/gmail-helper-inference-seam
branch_strategy: Planning artifacts for this mission were generated on feat/gmail-helper-inference-seam. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/gmail-helper-inference-seam unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-gmail-helper-inference-seam-01M9WC1X
base_commit: 40842f26fc135f6bc5b8e9368b300eaec365b3b4
created_at: '2026-12-15T18:34:54.352397+00:00'
subtasks:
- T026
- T027
- T028
- T029
- T030
- T031
phase: Phase 2 - Inference seam
history:
- at: '2026-12-15T18:03:32Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: scripts/common/inference/journal.py
create_intent:
- scripts/common/inference/journal.py
- scripts/common/inference/budget.py
- scripts/common/inference/keys.py
- scripts/common/inference/alerts.py
- tests/common/inference/test_journal.py
- tests/common/inference/test_budget.py
- tests/common/inference/test_keys.py
- tests/common/inference/test_alerts.py
execution_mode: code_change
model: claude-sonnet-5-5
owned_files:
- scripts/common/inference/journal.py
- scripts/common/inference/budget.py
- scripts/common/inference/keys.py
- scripts/common/inference/alerts.py
- tests/common/inference/test_journal.py
- tests/common/inference/test_budget.py
- tests/common/inference/test_keys.py
- tests/common/inference/test_alerts.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP06 – Journal, budget, keys and alerts

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: `claude`

---

## ⚠️ IMPORTANT: Review Feedback

Check `review_ref` in the event log (`spec-kitty agent tasks status`). If this WP came back from review, every feedback item is your TODO list. Record changes with `spec-kitty agent tasks add-history WP06 --note "..."`.

---

## Objectives & Success Criteria

The money-and-memory layer of the seam, designed after the post-plan review (R12 #2–5, #15, #18, #19, #21):

- **One journal** per UTC accounting day with `reserve` and `settle` entries, written under one `fcntl` lock. Usage and undecided views are both derived from it.
- **Admission by reservation**: an attempt is admitted only if `settled + open reservations + this attempt's max cost ≤ cap`. An open reservation with no settle keeps charging its maximum.
- **Key selection** by budget group.
- **Alerts** for budget refusal (once per group per day) and failures (once per function per day), with delivered/attempted state.

Done when the entry shapes in `data-model.md` § Journal are produced exactly, concurrency cannot overshoot the cap, and every failure to write fails closed.

## Context & Constraints

- Read first: `data-model.md` (Journal, AlertMarker), `research.md` R7, R9, R12 (rows 2–5, 15, 18, 19, 21), `spec.md` FR-016, FR-017, FR-019, FR-021, NFR-001, NFR-002, NFR-006, US4.
- Imports from WP04: `scripts.common.inference.config` (`InferenceConfig`, `FunctionConfig`, `BudgetGroup`, `Price`), `scripts.common.inference.outcomes` (codes, `SUBJECT_REF_RE`). Use the `tmp_config` fixture from `tests/common/inference/conftest.py`.
- State root: `FELIX_INFERENCE_STATE_DIR` env, default `/data/services/openclaw/state/inference`. Subdirs `journal/` and `alerts/`. Every function takes an explicit `state_dir` parameter (default from env) so tests use `tmp_path`.
- Alert API: `from scripts.common.alert_bus import emit` and `from scripts.common.alert_bus.model import Alert, Severity`; `emit(alert) -> AlertResult` with `.ok`, `.reason`, `.topic_configured` (`scripts/common/alert_bus/model.py:79-120`). Inject `emit` as a parameter for tests.
- Pattern reference for daily files and pruning: `scripts/common/alert_bus/ledger.py:38-51, 94`.
- **Security property:** the Gmail helper and the inference seam expose no send, draft, reply or permanent-delete path; the Gmail token is used only by the helper; no email content is logged or persisted.

## Branch Strategy

- **Planning base branch**: `feat/gmail-helper-inference-seam`
- **Merge target branch**: `feat/gmail-helper-inference-seam`
- Implement: `spec-kitty agent action implement WP06 --agent claude --mission gmail-helper-inference-seam-01M9WC1X`.

## Subtasks & Detailed Guidance

### Subtask T026 – Journal writes, lock, retention

- `class Journal(state_dir)`, with a context manager `journal.locked(timeout=10.0)` taking `fcntl.flock(LOCK_EX)` on `journal/.lock` with a `LOCK_NB` poll loop; timeout → `JournalError("lock_timeout")`. Admission (T028) and every append run inside the same lock hold.
- `append(entry: dict)`: validate the entry against a **closed** field allowlist per kind (reserve, settle, refused) — unknown fields or a string field that is not an enum/identifier/pattern-matching value → `JournalError("invalid_entry")` (R12 #8; this is the structural no-content guard). Write one JSON line (`sort_keys=True`, `\n`), `flush` + `os.fsync`. File `journal/<accounting_day>.jsonl` created `0640`. Any `OSError` → `JournalError("write_failed")`.
- Entry builders: `reserve_entry(call_id, attempt, accounting_day, fn, provider, model, max_cost_usd, subject_ref)`, `settle_entry(call_id, attempt, usage, cost_usd, outcome, cause, reason, truncated, escalate_to)`, `refused_entry(...)` per data-model. `call_id` is a ULID-like sortable id (implement a tiny ULID: 48-bit ms timestamp + 80 random bits, Crockford base32) — do not add a dependency.
- `accounting_day` = UTC date at **reservation** time; the settle is written to the same day's file even after midnight (R12 #15).
- Retention: `prune(now)` deletes `journal/*.jsonl` older than 365 days and `alerts/*.json` older than 30 days. Called on every append (cheap: at most once per process per hour via a module-level timestamp) and by every CLI run (WP07).

### Subtask T027 – Views

- `spent(group, day) -> float`: sum `settle.cost_usd` for the group's calls + `max_cost_usd` of every `reserve` with no matching `(call_id, attempt)` settle. Refused entries contribute 0.
- `usage(day, group=None) -> list[dict]`: settle entries joined to their reserve (function, provider, model, group, tokens, cost, outcome).
- `undecided(start_day, end_day, function=None, reason=None, model=None) -> list[dict]`: settle entries with `outcome == "undecided"` joined to reserve for `subject_ref`, function, provider, model; includes `reason`, `truncated`, `ts`. Reads only the day files in range.
- A corrupt line → skip it and count it in a returned `corrupt_lines` figure; never crash a read view. (Admission treats corruption differently — see T028.)

### Subtask T028 – Budget admission

- `max_cost_usd(fn: FunctionConfig, price: Price | None, prompt_bytes: int, local: bool) -> float`: 0 for local; else `(prompt_bytes / 3) / 1e6 * input_per_mtok + fn.max_tokens / 1e6 * output_per_mtok` (R12 #3). Reject prompts over 96 KB (`ValueError` → the seam maps to a pre-admission `ConfigError`-class error; coordinate with WP07 by raising `PromptTooLargeError`, defined here).
- `admit(journal, cfg, fn, attempt, call_id, max_cost, subject_ref, now) -> Admitted | RefusedInfo`: inside `journal.locked()`: if the provider is local → write reserve with `max_cost 0` and admit (FR-019 local exemption); else compute `spent(group, today)`; if `spent + max_cost > cap` → write a `refused` entry and return `RefusedInfo(group, spent, cap)`; else write the `reserve` entry and return `Admitted(accounting_day)`. If the journal file has corrupt lines, **fail closed** for non-local providers (refuse with cause `budget_exhausted` is wrong — raise `JournalError("journal_corrupt")`, which the seam maps to `Failed(record_write_failed)`).
- `settle(journal, call_id, attempt, accounting_day, usage, price, outcome, cause, reason, truncated, escalate_to)`: computes actual cost from tokens (`cost_usd = max_cost` when tokens are unknown) and appends under the lock.

### Subtask T029 – Key selection

- `load_key(cfg, group) -> str | None`: provider-local functions → `None`. Else read `budgets[group].key_source.path`, strip, return. Missing/empty/unreadable → `KeyError_("key_unavailable")` (fixed code, no path contents). Never log the key or include it in any error. Refuse (`key_shared_forbidden`) if an `email`/`smoke` group resolves to `/data/services/openclaw/secrets/anthropic` (defence in depth for FR-021).

### Subtask T030 – Alerts

- `AlertMarkers(state_dir)`: `alerts/<day>.json` holding `{key: {"attempts": n, "delivered": bool, "last_attempt_at": ts}}`, read-modify-write under `alerts/.lock`, written via temp + `os.replace`.
- `maybe_alert(key, build_alert, emit, now)`: if `delivered` → no-op; if `attempts >= 3` → no-op; else increment attempts, persist, call `emit(build_alert())`, set `delivered = result.ok`, persist. An exception from `emit` counts as a failed attempt.
- Keys: `budget:<group>` (WARN, source `inference-budget`, title "Inference budget reached", description with group, spent and cap only); `failure:<function>` (WARN, source `inference-failure`, title "Inference failures", description with function and cause only). **No content, no subject refs** in alerts.

### Subtask T031 – Tests

- `test_journal.py`: entry shapes match data-model exactly; unknown field rejected; free-text string rejected; `0640` file mode; `write_failed` when the dir is read-only; lock timeout; retention prunes 366-day-old journal and 31-day-old alert files and keeps newer; settle after midnight goes to the reservation day's file; views (`spent` with an orphaned reserve counts its max; `undecided` filters by function/reason/model/date; corrupt line skipped and counted).
- `test_budget.py`: max-cost formula; 96 KB limit; admit under cap; refuse when `spent + max > cap` (boundary: exactly equal is admitted); local provider admitted past the cap at cost 0; **concurrency**: 8 processes (`multiprocessing`) each trying to admit a $0.50 reservation against a $3 cap with $0 spent → exactly 6 admitted (proves no overshoot); orphaned reservation still counts; corrupt journal fails closed for non-local.
- `test_keys.py`: email group → email key file; a non-email group → its own path; local → None; missing file → `key_unavailable`; shared-key path for `email` → `key_shared_forbidden`; key value never in `caplog` or error strings (positive control: the file contains it).
- `test_alerts.py`: first refusal emits once; repeated refusals same day emit no more once delivered; undelivered (`ok=False`) retried on later calls up to 3 attempts total; new UTC day resets; emit exception counts as an attempt; failure alerts keyed per function; alert text contains no planted content marker.
- **Run**: `python3 -m pytest -q tests/common/inference`.

## Risks & Mitigations

- Reading the journal outside the lock during admission would reintroduce the race — keep read + decide + append in one lock hold.
- `fcntl` locks are per open file description; open the lock file once per lock acquisition, not shared across forks.

## Review Guidance

- Run the concurrency test and confirm exactly cap/cost admissions.
- Confirm the entry allowlist makes free text structurally impossible.
- Confirm every write failure becomes a typed error the seam can map to `record_write_failed`.

## Activity Log

- 2026-12-15T18:03:32Z – system – Prompt created.
