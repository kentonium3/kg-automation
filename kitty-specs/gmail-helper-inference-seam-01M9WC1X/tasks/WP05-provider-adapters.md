---
work_package_id: WP05
title: Provider adapters
dependencies: []
requirement_refs:
- FR-014
- NFR-001
- NFR-005
planning_base_branch: feat/gmail-helper-inference-seam
merge_target_branch: feat/gmail-helper-inference-seam
branch_strategy: Planning artifacts for this mission were generated on feat/gmail-helper-inference-seam. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/gmail-helper-inference-seam unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-gmail-helper-inference-seam-01M9WC1X
base_commit: e67a19b1a059c53b4c24c1c49b325c38488ff3c3
created_at: '2026-12-15T18:12:44.924413+00:00'
subtasks:
- T022
- T023
- T024
- T025
phase: Phase 2 - Inference seam
history:
- at: '2026-12-15T18:03:32Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: scripts/common/inference/adapters/
create_intent:
- scripts/common/inference/adapters/__init__.py
- scripts/common/inference/adapters/base.py
- scripts/common/inference/adapters/anthropic_adapter.py
- scripts/common/inference/adapters/openai_compat_adapter.py
- tests/common/inference/test_adapters.py
- tests/common/inference/stub_openai_server.py
execution_mode: code_change
model: claude-sonnet-5-5
owned_files:
- scripts/common/inference/adapters/**
- tests/common/inference/test_adapters.py
- tests/common/inference/stub_openai_server.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP05 – Provider adapters

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: `claude`

---

## ⚠️ IMPORTANT: Review Feedback

Check `review_ref` in the event log (`spec-kitty agent tasks status`). If this WP came back from review, every feedback item is your TODO list. Record changes with `spec-kitty agent tasks add-history WP05 --note "..."`.

---

## Objectives & Success Criteria

Two adapters behind one protocol, so a function moves between Claude and a local OpenAI-compatible server by config only (FR-014, RFC #986 north star).

Done when:
- `adapters/base.py` defines `Adapter` (Protocol), `AdapterResult`, and `AdapterError(cause)` with `cause ∈ {"timeout","provider_error","not_json"}`.
- The Anthropic adapter uses the `anthropic` SDK with `max_retries=0`, an explicit per-call timeout, forced structured output, and a logging filter that keeps request/response bodies out of logs.
- The OpenAI-compatible adapter `POST`s `{base_url}/v1/chat/completions` with `httpx`, uses `response_format: {"type":"json_schema",...}`, falls back to instructions-only on a 400 that rejects `response_format`, and sends no `Authorization` header when `api_key is None`.
- Adapters return **parsed JSON** (`text` plus `parsed`), never validate it against the schema (the seam does, WP04/WP07), and never retry.
- No adapter error string contains prompt, reply or provider error-body text.

## Context & Constraints

- Read first: `contracts/inference-seam-api.md` (Adapter interface), `research.md` R5, R12 #7, #14, `spec.md` FR-014, NFR-001, NFR-005.
- Existing SDK usage to mirror for client construction: `scripts/doc_audit/judgment/client.py`. Use the `claude-api` skill for current SDK structured-output/tool-use idioms and parameter names; do not rely on memory.
- `httpx` is available in CI as a dependency of `anthropic` (`requirements.txt` installs `anthropic`). Import it lazily in the OpenAI adapter.
- The adapters do not import `config.py`; they receive plain arguments. This keeps WP05 independent of WP04.
- **Security property:** the Gmail helper and the inference seam expose no send, draft, reply or permanent-delete path; the Gmail token is used only by the helper; no email content is logged or persisted.

## Branch Strategy

- **Planning base branch**: `feat/gmail-helper-inference-seam`
- **Merge target branch**: `feat/gmail-helper-inference-seam`
- Implement: `spec-kitty agent action implement WP05 --agent claude --mission gmail-helper-inference-seam-01M9WC1X`.

## Subtasks & Detailed Guidance

### Subtask T022 – Protocol and result

```python
@dataclass(frozen=True)
class AdapterResult:
    parsed: Any                 # json.loads of the model's structured output
    input_tokens: int | None
    output_tokens: int | None
    cache_read_tokens: int | None
    cache_write_tokens: int | None

class Adapter(Protocol):
    def complete(self, *, model: str, prompt: str, json_schema: dict, max_tokens: int,
                 temperature: float, timeout_seconds: int, api_key: str | None) -> AdapterResult: ...
```

- `AdapterError(cause)`: `str()` is `f"adapter_error:{cause}"` only. Use `raise AdapterError(...) from None` so the chained provider exception (which may carry content) is not attached (`__cause__`/`__context__` suppressed).
- `get_adapter(provider_type: str, base_url: str | None) -> Adapter` factory.
- Note: the contract lists `text` on `AdapterResult`; carry `parsed` instead so raw reply text never leaves the adapter. Record this deviation in the module docstring.

### Subtask T023 – Anthropic adapter

- Client: `anthropic.Anthropic(api_key=api_key, max_retries=0, timeout=timeout_seconds)` per call (or cached per key). `api_key=None` is an error here → `AdapterError("provider_error")` (Anthropic always needs a key).
- Structured output: force a single tool whose `input_schema` is `json_schema` with `tool_choice={"type":"tool","name":...}`, then read the tool-use block's `input` as `parsed`. (If the SDK version offers a native JSON-schema output mode, either is acceptable; the seam re-validates regardless.) Missing tool block → `AdapterError("not_json")`.
- Usage: map `usage.input_tokens`, `output_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens` (None when absent).
- Errors: `anthropic.APITimeoutError` → `timeout`; `anthropic.APIConnectionError`, `APIStatusError` (any status) → `provider_error`; anything else from the SDK → `provider_error`.
- Logging: at import, set `logging.getLogger("anthropic")` and `"httpx"`/`"httpcore"` to `WARNING` and attach a filter that drops records containing a newline or longer than 200 characters. Also ensure `ANTHROPIC_LOG` env debug mode is not honoured by unsetting/ignoring it inside the adapter (document how).

### Subtask T024 – OpenAI-compatible adapter

- `httpx.Client(timeout=timeout_seconds)`; body `{"model", "messages":[{"role":"user","content": prompt + schema instruction}], "max_tokens", "temperature", "response_format": {"type":"json_schema","json_schema":{"name":"reply","schema": json_schema,"strict": true}}}`.
- On HTTP 400 whose JSON error mentions `response_format`, retry **once in the same attempt** without `response_format` (instructions only: "Reply with only a JSON object matching this schema: ..."). This is capability negotiation, not a schema retry; document it.
- Parse `choices[0].message.content` with `json.loads` (strip a ```json fence if present) → `parsed`; failure → `not_json`.
- Usage from `usage.prompt_tokens`/`completion_tokens`; cache fields None.
- `api_key` None → no `Authorization` header; else `Bearer`.
- Errors: `httpx.TimeoutException` → `timeout`; other `httpx` errors and non-2xx → `provider_error`. Never read the error body into the exception.

### Subtask T025 – Tests (`tests/common/inference/test_adapters.py`)

- `stub_openai_server.py`: a `http.server.ThreadingHTTPServer` on `127.0.0.1:0` in a background thread (fixture yields `base_url`), configurable responses: valid JSON content, fenced JSON, non-JSON, 400 rejecting `response_format` then success, 500, a sleep longer than the timeout. Records request headers and bodies for assertions. ⚠ If the test environment blocks loopback sockets (e.g. a sandbox), the tests must still be correct when run unsandboxed in CI — do not mock away the server.
- Anthropic: patch `anthropic.Anthropic` with a fake whose `messages.create` returns a tool-use block / raises `APITimeoutError` / `APIStatusError` / `APIConnectionError`; assert `max_retries=0` and `timeout` passed; usage mapping; missing tool block → `not_json`.
- OpenAI: each stub mode → the right result or cause; no `Authorization` header when key None, `Bearer` when set; fallback path sends a second request without `response_format`.
- **No-content**: plant `CONTENT-MARKER-c07e` in the prompt and in stub/fake error bodies. Assert it never appears in `str(err)`, `repr(err)`, `err.__cause__`, `err.__context__`, or `caplog.text` — with a positive control asserting the stub actually received the marker in the request body.
- **Run**: `python3 -m pytest -q tests/common/inference/test_adapters.py`.

## Risks & Mitigations

- SDK default `max_retries=2` would multiply spend and break the time bound — assert it is 0.
- Exception chaining leaks provider bodies into tracebacks; `from None` plus the test on `__cause__`/`__context__`.

## Review Guidance

- Adapters never validate against the caller schema and never retry for schema reasons.
- Error strings are fixed; chaining suppressed.
- The loopback stub is a real HTTP server, not a mock.

## Activity Log

- 2026-12-15T18:03:32Z – system – Prompt created.
