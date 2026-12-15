---
work_package_id: WP04
title: 'Seam foundations: outcomes, config, envelope'
dependencies: []
requirement_refs:
- FR-010
- FR-011
- FR-013
- FR-015
- C-008
planning_base_branch: feat/gmail-helper-inference-seam
merge_target_branch: feat/gmail-helper-inference-seam
branch_strategy: Planning artifacts for this mission were generated on feat/gmail-helper-inference-seam. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/gmail-helper-inference-seam unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-gmail-helper-inference-seam-01M9WC1X
base_commit: 61975cf17806d6f981b210309b4d08394f352e38
created_at: '2026-12-15T18:12:31.190435+00:00'
subtasks:
- T017
- T018
- T019
- T020
- T021
phase: Phase 2 - Inference seam
history:
- at: '2026-12-15T18:03:32Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: scripts/common/inference/config.py
create_intent:
- scripts/common/inference/__init__.py
- scripts/common/inference/outcomes.py
- scripts/common/inference/config.py
- scripts/common/inference/envelope.py
- scripts/common/inference/functions.yaml
- scripts/common/inference/functions-config.schema.json
- tests/common/inference/__init__.py
- tests/common/inference/conftest.py
- tests/common/inference/test_outcomes.py
- tests/common/inference/test_config.py
- tests/common/inference/test_envelope.py
execution_mode: code_change
model: claude-sonnet-5-5
owned_files:
- scripts/common/inference/__init__.py
- scripts/common/inference/outcomes.py
- scripts/common/inference/config.py
- scripts/common/inference/envelope.py
- scripts/common/inference/functions.yaml
- scripts/common/inference/functions-config.schema.json
- tests/common/inference/__init__.py
- tests/common/inference/conftest.py
- tests/common/inference/test_outcomes.py
- tests/common/inference/test_config.py
- tests/common/inference/test_envelope.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP04 – Seam foundations: outcomes, config, envelope

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: `claude`

---

## ⚠️ IMPORTANT: Review Feedback

Check `review_ref` in the event log (`spec-kitty agent tasks status`). If this WP came back from review, every feedback item is your TODO list. Record changes with `spec-kitty agent tasks add-history WP04 --note "..."`.

---

## Objectives & Success Criteria

The pure, dependency-light foundation every other seam WP imports:

- `outcomes.py`: the four outcome types and the fixed code sets.
- `config.py`: load `functions.yaml` (or `FELIX_INFERENCE_CONFIG`), validate it against the JSON Schema, then enforce cross-references and cross-field policy; return frozen dataclasses.
- `envelope.py`: build the decision envelope for the provider, and validate a reply in two steps.
- `functions.yaml`: the repo default config with real, cited prices.

Done when every rule in `data-model.md` (FunctionConfig, ProviderConfig, BudgetGroup, Price, cross-field policy, outcome variants, envelope) is enforced by code and covered by a test, and `load_config()` on the repo `functions.yaml` succeeds.

## Context & Constraints

- Read first: `data-model.md` (entire), `contracts/functions-config.schema.json`, `contracts/inference-seam-api.md`, `research.md` R6 and R12 #13, #17, #20, `spec.md` FR-010, FR-011, FR-013, FR-015, C-007, C-008.
- Dependencies available in CI: `pyyaml`, `jsonschema>=4,<5` (`requirements.txt`). Use `jsonschema.Draft202012Validator` (as `scripts/deploy/lib/manifest.py` does).
- `scripts/common/inference/__init__.py` is created here as a **minimal** package marker exporting only what this WP defines (`load_config`, outcome types). WP07 owns the final public API but must extend this file — coordinate by keeping it short. (Ownership note: WP07 lists this file as an out-of-map edit with rationale; that is expected.)
- `tests/common/inference/conftest.py` is created here with shared fixtures: a `tmp_config(tmp_path, **overrides)` factory that writes a valid minimal YAML config (anthropic provider, a `local` openai-compatible provider at `http://127.0.0.1:1`, budget groups `email` and `smoke` with key paths under `tmp_path`, prices for the test models, functions `email.classify` (decision) and `email.extract` (extraction)). Later WPs reuse it; keep its signature stable.
- **Security property:** the Gmail helper and the inference seam expose no send, draft, reply or permanent-delete path; the Gmail token is used only by the helper; no email content is logged or persisted.

## Branch Strategy

- **Planning base branch**: `feat/gmail-helper-inference-seam`
- **Merge target branch**: `feat/gmail-helper-inference-seam`
- Implement: `spec-kitty agent action implement WP04 --agent claude --mission gmail-helper-inference-seam-01M9WC1X`.

## Subtasks & Detailed Guidance

### Subtask T017 – Outcomes

- Frozen dataclasses: `Decided(value: Any)`, `Undecided(reason: str, escalate_to: str | None)`, `Failed(cause: str)`, `Refused(cause: str, group: str, spent_usd: float, cap_usd: float)`. `Outcome = Decided | Undecided | Failed | Refused`.
- `UNDECIDED_REASONS = ("ambiguous_intent","body_truncated","conflicting_signals","unfamiliar_sender_pattern","other")` (C-008). `FAILED_CAUSES = ("schema_invalid","timeout","provider_error","record_write_failed","config_error")`. Constructors validate membership (`ValueError` otherwise).
- Exceptions raised **before admission**: `UnknownFunctionError`, `ConfigError`, `InvalidSubjectRefError` (R12 #20). Messages contain only identifiers (function name, field path), never caller input.
- `SUBJECT_REF_RE = re.compile(r"^gmail:[0-9a-f]{8,32}$")` lives here.

### Subtask T018 – Config loader

- Ship `functions-config.schema.json` inside the package (copy of `contracts/functions-config.schema.json`, with `"$comment"` kept). Load via `importlib.resources` or a path relative to `__file__`.
- `load_config(path: str | Path | None = None) -> InferenceConfig`: path → else env `FELIX_INFERENCE_CONFIG` → else the package `functions.yaml`. `yaml.safe_load`; schema-validate collecting **all** errors (`iter_errors`), then cross-checks, then raise one `ConfigError` listing every problem (FR-011; the `validate-config` CLI in WP07 prints the list).
- Cross-references: function `provider`, `budget_group`, `escalate_to` name existing entries; `escalate_to` not self and no cycles (walk the chain).
- Cross-field policy (R12 #13): an `anthropic` provider cannot be `local: true`; every function whose provider is non-local needs `prices[model]`; `email.*` functions need `budget_group == "email"` and `max_tokens <= 2048`; `smoke.*` functions need `budget_group == "smoke"`; `email.*` and `smoke.*` budget groups' `key_source.path` must not be the shared key `/data/services/openclaw/secrets/anthropic` (FR-021).
- Defaults: `timeout_seconds` 60.
- Frozen dataclasses: `InferenceConfig(providers, budgets, prices, functions)`, `FunctionConfig`, `ProviderConfig`, `BudgetGroup`, `KeySource`, `Price`. `InferenceConfig.get_function(name)` raises `UnknownFunctionError`; `FunctionConfig.escalate_to` exposed (FR-015).

### Subtask T019 – Envelope

- `ENVELOPE_SCHEMA` exactly as in `data-model.md` (decision property `{}`; reason enum = `UNDECIDED_REASONS`).
- `provider_schema(kind, caller_schema) -> dict`: for `decision`, a schema the adapters send to the model that shows both shapes — `{"oneOf":[{decided with "decision": caller_schema}, {undecided}]}` — so the model sees the caller's structure. For `extraction`, the caller schema unchanged.
- `validate_reply(kind, caller_schema, reply: Any) -> Decided | Undecided` raising `ReplyInvalid(fixed_code)` on failure:
  - `decision`: step 1 validate `reply` against `ENVELOPE_SCHEMA`; step 2 if decided, validate `reply["decision"]` against `caller_schema` **on its own** (so caller `$ref`/`$defs` resolve against the caller root, R12 #17). An undecided reason outside the list fails step 1.
  - `extraction`: validate `reply` against `caller_schema`; return `Decided(reply)`. Extraction never returns `Undecided`.
  - `ReplyInvalid` carries only a fixed code (`envelope_invalid`, `decision_invalid`, `extraction_invalid`, `not_json`) — never the validator message, which can quote content (R12 #7).
- Validate the caller schema itself once with `Draft202012Validator.check_schema`; a bad caller schema is a `ConfigError` raised before admission.

### Subtask T020 – Repo `functions.yaml`

- Providers: `anthropic` (`type: anthropic`, `local: false`), `local_openai` (`type: openai_compatible`, `base_url: http://127.0.0.1:8080`, `local: true`) — present for #1224, unused by default.
- Budgets: `email` (`daily_cap_usd: 3.00`, key `/data/services/openclaw/secrets/anthropic-email`) per decision `01M9WDDKGBQ8C562JKZ9Q37D3Y`; `smoke` (`daily_cap_usd: 0.05`, same key file).
- Functions: `email.classify` (decision, anthropic, the current Haiku-class model id, `max_tokens: 1024`, `temperature: 0`, `timeout_seconds: 60`, budget `email`, `escalate_to: email.classify_strong`); `email.classify_strong` (decision, the current Sonnet-class model id, `max_tokens: 2048`, budget `email`); `smoke.echo` (decision, Haiku-class, `max_tokens: 64`, budget `smoke`).
- **Prices**: fill `input_per_mtok`, `output_per_mtok`, `cache_read_per_mtok`, `cache_write_per_mtok` and `effective_date` for each model from Anthropic's official pricing page **on the implement date**, and cite the URL and date in a YAML comment and in the commit message (R6). Use the `claude-api` skill or the official docs page to get model IDs and prices. **Do not guess.** If you cannot reach an authoritative source, stop and report the WP as blocked instead of inventing numbers.

### Subtask T021 – Tests

- `test_outcomes.py`: membership validation; dataclasses frozen; subject-ref regex accepts `gmail:18c2f0a1b2` and rejects uppercase, `gmail:` empty, 33+ hex chars, other prefixes.
- `test_config.py`: repo `functions.yaml` loads; `FELIX_INFERENCE_CONFIG` override wins; one test per rejection — unknown provider, missing model, max_tokens 0 and 9000, temperature 1.5, unknown budget group, escalate self, escalate cycle (a→b→a), anthropic `local: true`, missing price for anthropic model, `email.*` in group `smoke`, `email.*` max_tokens 4096, `email` group pointing at the shared key; **multiple errors reported together** in one `ConfigError`; local provider model needs no price.
- `test_envelope.py`: decided valid; decided with invalid decision → `decision_invalid`; undecided valid for each reason; undecided with `"reason": "I think it's spam"` → `envelope_invalid`; both `decision` and `reason` present → invalid; extraction valid/invalid; extraction never returns `Undecided`; caller schema using `$defs`/`$ref` validates correctly (R12 #17 regression); `ReplyInvalid` string contains no part of a planted `CONTENT-MARKER-a41b` reply value (positive control: the marker is in the reply).
- **Run**: `python3 -m pytest -q tests/common/inference`.

## Risks & Mitigations

- jsonschema error messages quote instance values — never surface them; map to fixed codes.
- Price drift: prices carry `effective_date`; the commit cites the source.

## Review Guidance

- Every data-model rule has a rejecting test.
- No validator message reaches an exception string.
- Prices cited with URL and date; nothing guessed.

## Activity Log

- 2026-12-15T18:03:32Z – system – Prompt created.
