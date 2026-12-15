# Contract: `scripts.common.inference`

## Python API

```python
from scripts.common.inference import infer, load_config, Decided, Undecided, Failed, Refused

outcome = infer(
    function="email.classify",          # FR-010: a name, never a provider or model
    prompt="...",                       # instruction plus content; content goes to the provider only, never into records
    schema={...},                       # JSON Schema (Draft 2020-12) for the caller's decision or extraction
    subject_ref="gmail:18c2f...",       # null or ^gmail:[0-9a-f]{8,32}$; required for email.* decision functions
    truncated=False,                    # passed through to an UndecidedRecord
    config=None,                        # defaults to load_config() (FELIX_INFERENCE_CONFIG or the repo functions.yaml)
)
match outcome:
    case Decided(value=v): ...
    case Undecided(reason=r, escalate_to=e): ...   # C-007: the caller takes no mail action
    case Failed(cause=c): ...                       # C-007: the caller takes no mail action
    case Refused(cause="budget_exhausted"): ...     # C-007: the caller takes no mail action
```

Guarantees:
1. **Pre-admission errors:** an unknown function (`UnknownFunctionError`), a config error or an invalid `subject_ref` raises before admission. No provider is contacted and nothing is journaled, because it is not a call (FR-010, R12 #20).
2. **Decision envelope:** for `kind: decision`, the schema sent to the provider is the decision envelope wrapping `schema`. The caller never sees the envelope, only `Decided.value` or `Undecided.reason` (FR-013).
3. **Validation and retry:** validation happens in the seam, in two steps (envelope, then `decision` against the caller schema). Invalid output gets one more attempt, which needs its own reservation and is refused if the allowance is gone. Then `Failed(cause="schema_invalid")`. Output is never coerced (FR-012, R12 #3, #17).
4. **Budget before the call:** admission writes a `reserve` journal entry with the attempt's maximum cost, under the journal lock, before any adapter call. A refusal makes 0 network requests (NFR-002, R12 #2).
5. **Records:** every admitted attempt writes `reserve` then `settle`, and a refusal writes one refused entry. If a journal write fails, the call returns `Failed(cause="record_write_failed")`. An unsettled reservation keeps charging its maximum (NFR-006, R12 #4).
6. **Timeout:** the SDK runs with `max_retries=0`. Each attempt is bounded by `timeout_seconds`, lock acquisition by 10 s, and the whole call by 2 × timeout + 10 s (NFR-005, R12 #14).
7. **Escalation:** `escalate_to` is returned on `Undecided`, and `get_function(name).escalate_to` is available. The seam never calls it (FR-015).
8. **Failure alerts:** the first `Failed` outcome per function per UTC day sends one WARN alert through `alert_bus`. A budget refusal sends one WARN per group per day. Delivery is checked, with at most 3 attempts per key per day, and alerts carry no content (R12 #18, #19).
9. **No content leaves via errors:** exceptions are mapped to fixed causes, and provider error bodies and validation messages are never logged or journaled (R12 #7).

## Adapter interface

```python
class Adapter(Protocol):
    def complete(self, *, model: str, prompt: str, json_schema: dict, max_tokens: int,
                 temperature: float, timeout_seconds: int, api_key: str | None) -> AdapterResult: ...
# AdapterResult: text: str, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens (int|None)
```

**Anthropic:** uses the `anthropic` SDK (`max_retries=0`, SDK logging at WARNING with a body-dropping filter) with the key from the budget group's key source. The schema goes in through tool-use-forced or JSON output instructions, and the seam validates the result regardless.

**OpenAI-compatible:** `POST {base_url}/v1/chat/completions` through `httpx`, with `response_format: {"type":"json_schema", ...}` when supported, else instructions. It sends no key when `api_key` is None.

## CLI: `python -m scripts.common.inference <command>`

| Command | Output |
|---|---|
| `validate-config [--config PATH]` | Exit 0 and `SUMMARY: functions=N providers=M` when valid. Exit 2 with every error listed when invalid (FR-011). |
| `spend [--date YYYY-MM-DD] [--group G] [--json]` | Per function: calls, tokens and cost_usd for the UTC day, plus group totals against the cap (FR-020) |
| `undecided [--from D] [--to D] [--function F] [--reason R] [--model M] [--json]` | Matching UndecidedRecords plus counts by reason and function (FR-018) |
| `smoke` | Calls the `smoke.echo` decision function (budget group `smoke`, cap $0.05/day, same email key file) on a fixed synthetic input that contains a marker string. Prints the outcome kind only. This is the live production-path check that `infer()` works end to end and records with no content. |

None of these commands print secret values or record content beyond the record fields.
