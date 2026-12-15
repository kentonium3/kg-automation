# Data Model: Gmail helper, inference seam and email spend cap

No record type has a field that can hold message body, subject, snippet or prompt/reply text (NFR-001). Mail is referenced only by its Gmail message ID.

## FunctionConfig (from `functions.yaml`)

| Field | Type | Rules |
|---|---|---|
| `name` | string | Key, `^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$` (for example `email.classify`). Unique. |
| `kind` | `decision` \| `extraction` | `decision` means the seam wraps the caller schema in the decision envelope (FR-013, C-007). |
| `provider` | string | Must name an entry in `providers`. Unknown names are rejected at load (FR-011). |
| `model` | string | Required. If the provider is `anthropic`, the model must appear in `prices` (D6). |
| `max_tokens` | int | 1–8192 |
| `temperature` | number | 0–1 |
| `timeout_seconds` | int | 1–300, default 60 (NFR-005) |
| `budget_group` | string | Must name an entry in `budgets` |
| `escalate_to` | string, optional | Must name another function. Self-reference and cycles are rejected. The seam exposes this field and never follows it on its own (FR-015). |

Cross-field policy, checked at load (R12 #13):
- An `anthropic` provider can't be `local`.
- Every non-local provider model needs a price.
- `email.*` functions must use budget group `email` and `max_tokens ≤ 2048`.
- `smoke.*` functions must use budget group `smoke`.

## ProviderConfig

| Field | Type | Rules |
|---|---|---|
| `type` | `anthropic` \| `openai_compatible` | |
| `base_url` | string | Required for `openai_compatible` |
| `local` | bool | `true` means zero marginal cost and exemption from the cap (FR-019) |

## BudgetGroup

| Field | Type | Rules |
|---|---|---|
| `daily_cap_usd` | number | > 0. `email` = 3.00 (decision `01M9WDDKGBQ8C562JKZ9Q37D3Y`). |
| `key_source` | `{type: file, path}` | `email` → `/data/services/openclaw/secrets/anthropic-email`. Key contents are never logged. |

## Price

`input_per_mtok`, `output_per_mtok`, `cache_read_per_mtok`, `cache_write_per_mtok` (USD per million tokens), plus `effective_date`.

## Inference outcome (returned to the caller)

```mermaid
stateDiagram-v2
  [*] --> BudgetCheck
  BudgetCheck --> Refused: spent + reserved + max_cost > cap (non-local)
  BudgetCheck --> Calling
  Calling --> Validate
  Validate --> Calling: invalid, first attempt (retry once)
  Validate --> Failed: invalid after retry / timeout / provider error
  Validate --> Decided: envelope outcome = decided
  Validate --> Undecided: envelope outcome = undecided
  Decided --> Recorded
  Undecided --> Recorded
  Failed --> Recorded
  Refused --> Recorded
  Recorded --> [*]
  Recorded --> Failed: record write failed (NFR-006)
```

| Variant | Payload |
|---|---|
| `Decided` | `value` (validated against the caller schema) |
| `Undecided` | `reason` ∈ {`ambiguous_intent`, `body_truncated`, `conflicting_signals`, `unfamiliar_sender_pattern`, `other`} (C-008) |
| `Failed` | `cause` ∈ {`schema_invalid`, `timeout`, `provider_error`, `record_write_failed`, `config_error`} |
| `Refused` | `cause` = `budget_exhausted`, `group`, `spent_usd`, `cap_usd` (0 attempts) |

An `extraction` function never returns `Undecided`.

## Decision envelope (built by the seam; validated in two steps, R12 #17)

Step 1 validates the envelope below. Step 2 validates `decision` against the caller's schema on its own, so the caller's `$ref` resolution is unchanged.

```json
{"oneOf": [
  {"type":"object","required":["outcome","decision"],"additionalProperties":false,
   "properties":{"outcome":{"const":"decided"},"decision":{}}},
  {"type":"object","required":["outcome","reason"],"additionalProperties":false,
   "properties":{"outcome":{"const":"undecided"},
                 "reason":{"enum":["ambiguous_intent","body_truncated","conflicting_signals","unfamiliar_sender_pattern","other"]}}}
]}
```

## Journal (`journal/<YYYY-MM-DD>.jsonl`, 365-day retention). Replaces the separate usage and undecided files (R12 #2–5)

There is one append-only journal per UTC accounting day. All writes and admission reads hold `journal/.lock`, using `fcntl` with a 10 s acquire timeout that fails closed. There are two entry kinds.

**`reserve`** is written before dispatch:
- `ts`, `call_id` (ULID), `attempt` (1–2), `accounting_day`;
- `function`, `provider`, `model`, `budget_group`;
- `max_cost_usd` = estimated input + `max_tokens` × output price, 0 for local providers;
- `subject_ref` (null or `^gmail:[0-9a-f]{8,32}$`).

**`settle`** is written after the attempt ends:
- `ts`, `call_id`, `attempt`;
- `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens` (int or null);
- `cost_usd` (actual; equals `max_cost_usd` when tokens are unknown);
- `outcome` ∈ {`decided`, `undecided`, `failed`};
- `cause` (enum or null), `reason` (undecided only, enum per C-008);
- `truncated` (bool);
- `escalate_to` (function name or null).

A **refused** call writes one `settle`-shaped entry with `attempt: 0`, `outcome: refused`, `cause: budget_exhausted` and `cost_usd: 0`, and no `reserve`.

**Derived views:**
- **spent(group, day):** the sum of `settle.cost_usd`, plus `max_cost_usd` for every `reserve` without a matching `settle`. An orphaned reservation keeps charging its maximum.
- **Admission:** refuse if `spent + this.max_cost_usd > cap`.
- **Usage view (FR-016, FR-020):** settle entries joined to their reserve.
- **Undecided view (FR-017, FR-018):** settle entries with `outcome = undecided`.

Undecided and usage can't disagree because they read the same entries.

Every string field is an identifier, an enum or a pattern-validated reference. There is no free-text field (NFR-001, R12 #8).

## AlertMarker (`alerts/<YYYY-MM-DD>.json`, 30-day retention)

`{"budget:<group>" | "failure:<function>": {"attempts": n, "delivered": bool, "last_attempt_at": ts}}`. There are at most 3 attempts per key per day, and delivery is taken from the `AlertResult` (R12 #18, #19).

## Gmail message reference (helper output)

- **list item** (mutations take message IDs only; threads are listed read-only, R12 #12): `id`, `thread_id`, `from`, `to`, `date`, `label_ids`, `category`, `has_list_unsubscribe`, plus `subject`. The subject is header metadata returned to the caller on stdout and never logged.
- **read adds:** `text` (≤ 64 KB), `truncated` (bool), `full_size_bytes` (int), `source_format` ∈ {`text/plain`, `text/html→text`}.
