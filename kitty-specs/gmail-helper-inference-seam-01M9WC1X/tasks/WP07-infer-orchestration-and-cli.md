---
work_package_id: WP07
title: infer() orchestration and CLI
dependencies:
- WP04
- WP05
- WP06
requirement_refs:
- FR-010
- FR-012
- FR-013
- FR-014
- FR-015
- FR-016
- FR-017
- FR-018
- FR-019
- FR-020
- NFR-001
- NFR-002
- NFR-005
- NFR-006
- SC-002
- SC-003
- SC-004
- SC-006
- C-007
planning_base_branch: feat/gmail-helper-inference-seam
merge_target_branch: feat/gmail-helper-inference-seam
branch_strategy: Planning artifacts for this mission were generated on feat/gmail-helper-inference-seam. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/gmail-helper-inference-seam unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-gmail-helper-inference-seam-01M9WC1X
base_commit: 0bbb559b645139b202bf9b53b9ce515e9a58c69e
created_at: '2026-12-15T18:50:17.148204+00:00'
subtasks:
- T032
- T033
- T034
- T035
- T036
- T037
phase: Phase 2 - Inference seam
history:
- at: '2026-12-15T18:03:32Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: scripts/common/inference/seam.py
create_intent:
- scripts/common/inference/seam.py
- scripts/common/inference/__main__.py
- tests/common/inference/test_seam.py
- tests/common/inference/test_caller_contract.py
- tests/common/inference/test_no_content.py
- tests/common/inference/test_cli.py
execution_mode: code_change
model: claude-sonnet-5-5
owned_files:
- scripts/common/inference/seam.py
- scripts/common/inference/__main__.py
- tests/common/inference/test_seam.py
- tests/common/inference/test_caller_contract.py
- tests/common/inference/test_no_content.py
- tests/common/inference/test_cli.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP07 – infer() orchestration and CLI

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: `claude`

---

## ⚠️ IMPORTANT: Review Feedback

Check `review_ref` in the event log (`spec-kitty agent tasks status`). If this WP came back from review, every feedback item is your TODO list. Record changes with `spec-kitty agent tasks add-history WP07 --note "..."`.

---

## Objectives & Success Criteria

Wire WP04 (config, outcomes, envelope), WP05 (adapters) and WP06 (journal, budget, keys, alerts) into `infer()`, and ship `python3 -m scripts.common.inference` with `validate-config`, `spend`, `undecided` and `smoke`. This WP also owns the mission's end-to-end proofs: SC-002, SC-003, SC-004, SC-006.

Done when every guarantee 1–9 in `contracts/inference-seam-api.md` holds and is tested, and `python3 -m pytest -q tests/common/inference` is green.

## Context & Constraints

- Read first: `contracts/inference-seam-api.md` (all), `data-model.md` (outcome state diagram, Journal), `spec.md` US2–US4, FR-010–FR-020, NFR-001/002/005/006, SC-002–SC-006, C-007, `research.md` R12.
- **Out-of-map edit expected**: extend `scripts/common/inference/__init__.py` (owned by WP04) to export the public API. Record a one-line rationale in your commit ("WP07 completes the public API that WP04 stubbed").
- `infer()` signature exactly as the contract shows, plus keyword-only injection points for tests: `adapter_factory=None`, `emit=None`, `state_dir=None`, `clock=None`.
- **Security property:** the Gmail helper and the inference seam expose no send, draft, reply or permanent-delete path; the Gmail token is used only by the helper; no email content is logged or persisted.

## Branch Strategy

- **Planning base branch**: `feat/gmail-helper-inference-seam`
- **Merge target branch**: `feat/gmail-helper-inference-seam`
- Implement: `spec-kitty agent action implement WP07 --agent claude --mission gmail-helper-inference-seam-01M9WC1X`.

## Subtasks & Detailed Guidance

### Subtask T032 – `infer()` orchestration (`seam.py`)

Sequence (each step's failure mode in brackets):
1. **Pre-admission** (raise, nothing journaled — R12 #20): load config [`ConfigError`]; `get_function` [`UnknownFunctionError`]; validate `subject_ref` with `SUBJECT_REF_RE` (null allowed, **required** for `email.*` decision functions) [`InvalidSubjectRefError`]; check caller schema is a valid schema [`ConfigError`]; prompt ≤ 96 KB [`PromptTooLargeError`]; load key for the group [`Failed(config_error)` is wrong here — raise `ConfigError("key_unavailable")` so a missing key surfaces before any spend].
2. `call_id = new ulid`; `deadline = now + 2 × timeout + 10 s` (R12 #14).
3. For `attempt in (1, 2)`:
   - **Admit** (WP06 `admit`) → on refusal return `Refused("budget_exhausted", group, spent, cap)` and fire `maybe_alert("budget:<group>")`. Journal error → `Failed("record_write_failed")`.
   - **Dispatch**: adapter `complete(... json_schema=envelope.provider_schema(kind, schema), timeout_seconds=min(fn.timeout_seconds, remaining_deadline))`. `AdapterError("timeout")` → settle `failed/timeout`, return `Failed("timeout")` (no retry). `AdapterError("provider_error")` → settle, return `Failed("provider_error")`. `AdapterError("not_json")` → treat as schema-invalid (retry path).
   - **Validate** (`envelope.validate_reply`): `ReplyInvalid` → settle this attempt as `failed/schema_invalid`; if attempt 1 and deadline allows, continue to attempt 2 (which reserves again and may be refused); else return `Failed("schema_invalid")`.
   - **Success** → settle with outcome `decided` or `undecided` (with `reason`, `truncated`, `escalate_to = fn.escalate_to`), return `Decided(value)` or `Undecided(reason, fn.escalate_to)`.
   - Any `JournalError` while settling → return `Failed("record_write_failed")` (NFR-006). The reservation stays open and keeps charging its maximum — that is correct.
4. Every `Failed` return fires `maybe_alert("failure:<function>")` (R12 #19). Alert failures never change the returned outcome.
5. The seam never follows `escalate_to` (FR-015). Exceptions from adapters are caught and mapped; nothing interpolates exception text (R12 #7).

### Subtask T033 – Public API (`__init__.py`)

Export: `infer`, `load_config`, `Decided`, `Undecided`, `Failed`, `Refused`, `Outcome`, `UNDECIDED_REASONS`, `UnknownFunctionError`, `ConfigError`, `InvalidSubjectRefError`, `PromptTooLargeError`. Keep `__all__` explicit. C-007 note in the docstring: callers must take no mail action on anything but `Decided`.

### Subtask T034 – CLI (`__main__.py`)

Per the contract table. Every command runs `journal.prune()` first (R12 #21).
- `validate-config [--config PATH]`: exit 0 + `SUMMARY: functions=N providers=M`; exit 2 printing each error as `ERROR: <field-path>: <fixed reason>`.
- `spend [--date D] [--group G] [--json]`: per function calls, tokens, cost; group totals vs cap including open reservations.
- `undecided [--from D] [--to D] [--function F] [--reason R] [--model M] [--json]`: records plus counts by reason and function (FR-018).
- `smoke`: `infer(function="smoke.echo", prompt=<fixed synthetic text containing SMOKE-MARKER-0000>, schema={"type":"object","required":["echo"],"properties":{"echo":{"type":"string","enum":["ok"]}},"additionalProperties":false}, subject_ref=None)`; prints only `SUMMARY: op=smoke outcome=<kind>`; exit 0 on Decided/Undecided, 1 on Failed/Refused.
- Output: counts, IDs, enums, money only. Never print keys.

### Subtask T035 – Caller contract across both adapters (SC-002)

`tests/common/inference/test_caller_contract.py`: one parametrised caller suite — a sample "classify" caller function that calls `infer("email.classify", ...)` and branches on the outcome — run against (a) the Anthropic adapter with a mocked SDK and (b) the OpenAI-compatible adapter against WP05's loopback `stub_openai_server`, switched **only** by the config file (`provider:` line). Identical assertions, no code change between runs. Include decided, undecided and schema-invalid-then-valid cases.

### Subtask T036 – No-content proof (NFR-001, SC-006)

`tests/common/inference/test_no_content.py`: run a mix of calls whose prompt, fake replies (decided values are caller data and **are** returned — but must not be journaled), provider error bodies and subject lines carry `CONTENT-MARKER-e6f1`. Then scan every file under the test `state_dir`, `caplog.text`, captured stderr, and every emitted alert's text: 0 occurrences. **Positive control** in the same test: the scanner finds the marker in a file deliberately written with it, and the stub server's recorded request body contains it (proves the probe can see it).

### Subtask T037 – Outcome mix and refusal (SC-003, SC-004)

- `test_seam.py`: 20 calls with a scripted fake adapter producing a fixed mix (e.g. 9 decided, 6 undecided across all five reasons, 3 failed of different causes, 2 refused); then `undecided` view returns exactly the 6, each once, with the right reason, and none of the others. Plus: unknown function → raises and journal untouched; invalid subject_ref → raises; retry once then `Failed(schema_invalid)`; retry refused when the second reservation would exceed the cap; timeout → `Failed(timeout)` with no retry; journal write failure after a successful provider call → `Failed(record_write_failed)` and the reservation stays open; local provider past cap succeeds at cost 0; email function uses the email key file (assert the key passed to the adapter), a non-email function its own.
- Refusal (SC-003): seed spend at the cap; call → `Refused`, adapter call count 0, exactly 1 alert emitted; 5 more calls → still 1 alert.
- `test_cli.py`: each command's exit codes and output shape on seeded journals.

## Risks & Mitigations

- The second attempt must reserve again; reusing attempt 1's reservation undercounts.
- Exceptions inside `maybe_alert` must never mask the real outcome.

## Review Guidance

- Walk the contract guarantees 1–9 and find the test for each.
- Run the no-content test and check its positive control.
- Confirm the deadline bounds total time, including the retry.

## Activity Log

- 2026-12-15T18:03:32Z – system – Prompt created.
