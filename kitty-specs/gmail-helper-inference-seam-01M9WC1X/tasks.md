# Tasks: Gmail helper, inference seam and email spend cap

**Mission**: `gmail-helper-inference-seam-01M9WC1X` (#1225)
**Inputs**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md) (R12 holds the post-plan review dispositions), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)
**Branches**: plan on `feat/gmail-helper-inference-seam`; WPs merge back into `feat/gmail-helper-inference-seam`. `feat → main` needs Kent's go-ahead (Tier 2 plus a `deploys/queued/` manifest).

Security property for every implementer and reviewer: **the Gmail helper and the inference seam expose no send, draft, reply or permanent-delete path; the Gmail token is used only by the helper; and no email content is logged or persisted by the helper, the seam or the journal.** (DM-01M9WF12ERP8DN46WT86E0H882)

Tests are required by the spec (every FR/NFR/SC is test-backed). Run `python3 -m pytest -q tests/google tests/common/inference` before handing off any WP.

## Subtask Index

| ID | Description | WP | Parallel |
|---|---|---|---|
| T001 | Account allowlist, credential paths, typed errors | WP01 | |
| T002 | Token load and refresh under a lock, 0600 `O_EXCL` atomic write | WP01 | |
| T003 | Granted-scope check (exactly `gmail.modify`) | WP01 | |
| T004 | Auth failure classification (401 / `invalid_grant` → auth-dead) | WP01 | |
| T005 | `tests/google/test_gmail_auth.py` | WP01 | |
| T006 | Transport boundary `_gmail_call` with method allowlist | WP02 | [P] |
| T007 | Body conversion (plain preferred, HTML → text) and UTF-8-safe ceiling | WP02 | [P] |
| T008 | Message metadata extraction (MessageRef) | WP02 | |
| T009 | Error and logging discipline (fixed codes, body-dropping log filter) | WP02 | |
| T010 | Tests for transport, body and metadata | WP02 | |
| T011 | CLI skeleton, global flags, account guard, exit codes, `SUMMARY:` line | WP03 | |
| T012 | `list` and `read` commands | WP03 | |
| T013 | `label`, `archive`, `trash` with idempotence and `--dry-run` | WP03 | |
| T014 | `--self-check` (scopes, profile address, fixed status line) | WP03 | |
| T015 | No-send AST test with positive controls | WP03 | |
| T016 | Helper CLI tests, including the content-marker test | WP03 | |
| T017 | Outcome types and reason codes | WP04 | [P] |
| T018 | Config loader: JSON Schema, cross-references, cross-field policy | WP04 | |
| T019 | Decision envelope and two-step validation | WP04 | [P] |
| T020 | Repo `functions.yaml` with researched, cited prices | WP04 | |
| T021 | Tests for outcomes, config and envelope | WP04 | |
| T022 | Adapter protocol, `AdapterResult`, fixed adapter error causes | WP05 | |
| T023 | Anthropic adapter (`max_retries=0`, logging filter, structured output) | WP05 | |
| T024 | OpenAI-compatible adapter (`httpx`) | WP05 | |
| T025 | Adapter tests (mocked SDK, loopback stub server) | WP05 | |
| T026 | Journal: reserve/settle entries, lock, retention | WP06 | |
| T027 | Journal views: spent, usage, undecided | WP06 | |
| T028 | Budget: max-cost estimate and admission | WP06 | |
| T029 | Key selection by budget group | WP06 | [P] |
| T030 | Alerts: budget and failure, delivered-state markers | WP06 | [P] |
| T031 | Tests for journal, budget, keys, alerts | WP06 | |
| T032 | `infer()` orchestration | WP07 | |
| T033 | Public package API (`__init__.py`) | WP07 | |
| T034 | CLI: `validate-config`, `spend`, `undecided`, `smoke` | WP07 | |
| T035 | One caller suite passes against both adapters (SC-002) | WP07 | |
| T036 | No-content test with positive control (NFR-001, SC-006) | WP07 | |
| T037 | 20-mixed-outcome undecided test and budget refusal test (SC-003, SC-004) | WP07 | |
| T038 | Deploy script `deploy-felix-email-foundations.py` | WP08 | |
| T039 | Queued deploy manifest | WP08 | |
| T040 | Runbook `docs/runbooks/gmail-helper-ops.md` | WP08 | [P] |
| T041 | Credential manifest: Gmail token (probe disabled), email key, gog reconcile | WP08 | |
| T042 | Data flows, service inventory, markdown views, INDEX | WP08 | |
| T043 | Deploy and architecture-data tests and validators | WP08 | |

## Phase 1 — Gmail path (US1, US5)

### WP01 — Gmail credential and account guard
- **Prompt**: [tasks/WP01-gmail-auth.md](tasks/WP01-gmail-auth.md)
- **Goal**: load and refresh a `gmail.modify`-only personal token, fail loudly, refuse any other account.
- **Priority**: P1. **Independent test**: `pytest tests/google/test_gmail_auth.py`.
- **Requirements**: FR-007, FR-008, C-001, C-002.
- **Dependencies**: none.
- **Subtasks**:
T001 Account allowlist, credential paths, typed errors (WP01)
T002 Token load and refresh under a lock, 0600 `O_EXCL` atomic write (WP01)
T003 Granted-scope check (exactly `gmail.modify`) (WP01)
T004 Auth failure classification (401 / `invalid_grant` → auth-dead) (WP01)
T005 `tests/google/test_gmail_auth.py` (WP01)
- **Risks**: copying calendar's regex-only account check; colliding with calendar's `token.json`.

### WP02 — Gmail transport boundary and message conversion
- **Prompt**: [tasks/WP02-gmail-transport-and-body.md](tasks/WP02-gmail-transport-and-body.md)
- **Goal**: one allowlisted choke point for every Gmail API call, plus bounded plain-text body conversion and metadata extraction.
- **Priority**: P1. **Independent test**: `pytest tests/google/test_gmail_transport.py tests/google/test_gmail_body.py`.
- **Requirements**: FR-001, FR-002, FR-006, NFR-001, NFR-004.
- **Dependencies**: none (parallel with WP01).
- **Subtasks**:
T006 Transport boundary `_gmail_call` with method allowlist (WP02)
T007 Body conversion (plain preferred, HTML → text) and UTF-8-safe ceiling (WP02)
T008 Message metadata extraction (MessageRef) (WP02)
T009 Error and logging discipline (fixed codes, body-dropping log filter) (WP02)
T010 Tests for transport, body and metadata (WP02)

### WP03 — Gmail helper CLI and no-send enforcement
- **Prompt**: [tasks/WP03-gmail-helper-cli.md](tasks/WP03-gmail-helper-cli.md)
- **Goal**: the `gmail_helper` CLI (list, read, label, archive, trash, dry-run, self-check), with the AST no-send test.
- **Priority**: P1. **Independent test**: `pytest tests/google/test_gmail_helper.py tests/google/test_gmail_no_send.py`.
- **Requirements**: FR-001–FR-007, FR-009 (self-check is the probe command), NFR-001, NFR-003.
- **Dependencies**: WP01, WP02.
- **Subtasks**:
T011 CLI skeleton, global flags, account guard, exit codes, `SUMMARY:` line (WP03)
T012 `list` and `read` commands (WP03)
T013 `label`, `archive`, `trash` with idempotence and `--dry-run` (WP03)
T014 `--self-check` (scopes, profile address, fixed status line) (WP03)
T015 No-send AST test with positive controls (WP03)
T016 Helper CLI tests, including the content-marker test (WP03)

## Phase 2 — Inference seam (US2, US3, US4)

### WP04 — Seam foundations: outcomes, config, envelope
- **Prompt**: [tasks/WP04-seam-config-outcomes-envelope.md](tasks/WP04-seam-config-outcomes-envelope.md)
- **Goal**: typed outcomes, a validated function config with prices and policy, and the decision envelope.
- **Priority**: P1. **Independent test**: `pytest tests/common/inference/test_config.py tests/common/inference/test_envelope.py tests/common/inference/test_outcomes.py`.
- **Requirements**: FR-010, FR-011, FR-013, FR-015, C-008.
- **Dependencies**: none (parallel with Phase 1).
- **Subtasks**:
T017 Outcome types and reason codes (WP04)
T018 Config loader: JSON Schema, cross-references, cross-field policy (WP04)
T019 Decision envelope and two-step validation (WP04)
T020 Repo `functions.yaml` with researched, cited prices (WP04)
T021 Tests for outcomes, config and envelope (WP04)

### WP05 — Provider adapters
- **Prompt**: [tasks/WP05-provider-adapters.md](tasks/WP05-provider-adapters.md)
- **Goal**: an Anthropic adapter and an OpenAI-compatible adapter behind one protocol, mapping every failure to a fixed cause with no content.
- **Priority**: P1. **Independent test**: `pytest tests/common/inference/test_adapters.py`.
- **Requirements**: FR-014, NFR-001, NFR-005.
- **Dependencies**: none (parallel).
- **Subtasks**:
T022 Adapter protocol, `AdapterResult`, fixed adapter error causes (WP05)
T023 Anthropic adapter (`max_retries=0`, logging filter, structured output) (WP05)
T024 OpenAI-compatible adapter (`httpx`) (WP05)
T025 Adapter tests (mocked SDK, loopback stub server) (WP05)

### WP06 — Journal, budget, keys and alerts
- **Prompt**: [tasks/WP06-journal-budget-keys-alerts.md](tasks/WP06-journal-budget-keys-alerts.md)
- **Goal**: the reserve/settle journal with its derived views, reservation-based admission, key selection and delivered-state alerts.
- **Priority**: P1. **Independent test**: `pytest tests/common/inference/test_journal.py tests/common/inference/test_budget.py tests/common/inference/test_keys.py tests/common/inference/test_alerts.py`.
- **Requirements**: FR-016, FR-017, FR-019, FR-021, NFR-002, NFR-006.
- **Dependencies**: WP04 (config and outcome types).
- **Subtasks**:
T026 Journal: reserve/settle entries, lock, retention (WP06)
T027 Journal views: spent, usage, undecided (WP06)
T028 Budget: max-cost estimate and admission (WP06)
T029 Key selection by budget group (WP06)
T030 Alerts: budget and failure, delivered-state markers (WP06)
T031 Tests for journal, budget, keys, alerts (WP06)

### WP07 — `infer()` orchestration and CLI
- **Prompt**: [tasks/WP07-infer-orchestration-and-cli.md](tasks/WP07-infer-orchestration-and-cli.md)
- **Goal**: wire config → admission → adapter → two-step validation → retry → settle → alerts, and ship the four CLI commands.
- **Priority**: P1. **Independent test**: `pytest tests/common/inference`.
- **Requirements**: FR-010, FR-012, FR-013, FR-014, FR-015, FR-016, FR-017, FR-018, FR-019, FR-020, NFR-001, NFR-002, NFR-005, NFR-006, SC-002, SC-003, SC-004, SC-006, C-007.
- **Dependencies**: WP04, WP05, WP06.
- **Subtasks**:
T032 `infer()` orchestration (WP07)
T033 Public package API (`__init__.py`) (WP07)
T034 CLI: `validate-config`, `spend`, `undecided`, `smoke` (WP07)
T035 One caller suite passes against both adapters (SC-002) (WP07)
T036 No-content test with positive control (NFR-001, SC-006) (WP07)
T037 20-mixed-outcome undecided test and budget refusal test (SC-003, SC-004) (WP07)

## Phase 3 — Deploy and documentation (US5, provisioning)

### WP08 — Deploy, runbook and architecture data
- **Prompt**: [tasks/WP08-deploy-runbook-architecture.md](tasks/WP08-deploy-runbook-architecture.md)
- **Goal**: the venv and state directories through the manifest pipeline, Kent's provisioning runbook, and architecture data with the probe registered disabled.
- **Priority**: P1. **Independent test**: `pytest tests/deploy` plus `python3 scripts/validate_architecture_data.py` (or the repo's current validator entry point) and the docs CI checks.
- **Requirements**: FR-009, FR-021, C-005, C-006, SC-001, SC-005.
- **Dependencies**: WP03, WP07.
- **Subtasks**:
T038 Deploy script `deploy-felix-email-foundations.py` (WP08)
T039 Queued deploy manifest (WP08)
T040 Runbook `docs/runbooks/gmail-helper-ops.md` (WP08)
T041 Credential manifest: Gmail token (probe disabled), email key, gog reconcile (WP08)
T042 Data flows, service inventory, markdown views, INDEX (WP08)
T043 Deploy and architecture-data tests and validators (WP08)

## Dependency graph

```mermaid
flowchart LR
  WP01 --> WP03
  WP02 --> WP03
  WP04 --> WP06
  WP04 --> WP07
  WP05 --> WP07
  WP06 --> WP07
  WP03 --> WP08
  WP07 --> WP08
```

**Parallel start**: WP01, WP02, WP04 and WP05 have no dependencies.
**MVP**: WP01 → WP02 → WP03 (a safe Gmail path) is independently useful; the seam (WP04–WP07) is the other half of mission 2's prerequisites.
