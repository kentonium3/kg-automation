# Implementation Plan: Gmail helper, inference seam and email spend cap

**Branch**: `kitty/mission-gmail-helper-inference-seam-01M9WC1X` → merges into `feat/gmail-helper-inference-seam` → `main` (with Kent's go-ahead; Tier 2) | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)
**Input**: Mission specification from `kitty-specs/gmail-helper-inference-seam-01M9WC1X/spec.md`

## Summary

The mission builds three things, all on office2:

- **A Gmail helper** for Kent's personal account. It clones the shape of the calendar helper: a CLI with JSON on stdout, a `SUMMARY:` line and exit codes 0/1/2/3. It has its own narrowly scoped token.
- **A provider-neutral inference seam**, in `scripts/common/inference/`. Callers name a function. Config chooses the provider and model. Decision functions are automatically wrapped in a decided/undecided envelope.
- **Usage, undecided and budget records**, kept as one file per UTC day. A fail-closed $3/day guard covers the `email` budget group, and email calls use a separate Anthropic key.

The deploy creates a dedicated venv and state directories through the manifest pipeline. Kent provisions the Gmail token and the email key, then the liveness probe is enabled.

## Planning decisions (Kent, 2026-12-15)

Decision `01M9WDDKGBQ8C562JKZ9Q37D3Y` resolved the cap at **$3/day for the `email` budget group, for now**, and confirmed alignment points D1–D9:

| # | Decision |
|---|---|
| D1 | Separate Gmail token, `~/.config/felix/google/personal/gmail-token.json`, with the `gmail.modify` scope only. It shares the personal OAuth client (`client_secret.json`, GCP project `felix-personal`). The calendar token is untouched. |
| D2 | New `scripts/google/gmail_auth.py` with an explicit account allowlist `{"personal"}`. The calendar regex check is not reused as the guard. |
| D3 | A dedicated venv, `/data/services/openclaw/felix-email/venv`. Dependencies are pinned in the deploy script, not in `requirements.txt` (audited surface), so no rebaseline is needed. |
| D4 | Shared code lives in `scripts/common/inference/`. The conventions doc says `scripts/lib/`, which doesn't exist; that drift is recorded as a follow-up issue. |
| D5 | The Anthropic adapter uses the `anthropic` SDK, as `doc_audit` does. The OpenAI-compatible adapter uses `httpx` and is stub-tested only. |
| D6 | Prices live in the seam config, per model, with an effective date. An Anthropic model with no price fails config load. |
| D7 | Records are daily JSONL files under `/data/services/openclaw/state/inference/`. Budget alerts go through `scripts.common.alert_bus` at WARN, at most once per group per UTC day. *Revised by R12: a single reservation journal kept 365 days replaces the separate usage (90-day) and undecided (365-day) files, and failure alerts are added once per function per day.* |
| D8 | The email key is `/data/services/openclaw/secrets/anthropic-email` (0600), in a new Anthropic workspace `felix-email` with a console spend limit. Kent creates it. |
| D9 | Reconcile the contradictory gog entries in `credential-manifest.json`: gog stays active because `main` still uses it (#680), and it stays liveness-skipped. |

## Technical Context

**Language/Version**: Python 3.12 (office2 `/usr/bin/python3.12`, venv), and Python 3.12/3.13 in CI.

**Primary Dependencies**: pinned in the deploy script:
- `google-api-python-client==2.198.0`, `google-auth==2.55.2`, `google-auth-oauthlib==1.4.0` (the same pins as the calendar helper);
- `anthropic` (pinned at implement time within the `requirements.txt` range `>=0.103,<1.0`);
- `jsonschema` (within `>=4.0,<5.0`, with Draft 2020-12 as already used in `scripts/deploy/lib/manifest.py`);
- `httpx`.

**Storage** (revised after the post-plan review, R12 #2–5):
- one reservation journal per UTC accounting day, `/data/services/openclaw/state/inference/journal/<YYYY-MM-DD>.jsonl`, kept 365 days, holding `reserve` and `settle` entries;
- alert markers in `.../inference/alerts/<YYYY-MM-DD>.json`, kept 30 days.

The usage and undecided views are both derived from the journal. Writes and admission run under one `fcntl` lock with a 10 s fail-closed timeout. Pruning runs on every write and every CLI run.

**Testing**: pytest. Google modules are faked by injecting into `sys.modules` (the pattern in `tests/google/test_calendar_*.py`). The Anthropic SDK is mocked. The OpenAI-compatible adapter runs against a loopback `http.server` stub on scratch data.

The no-send and no-content tests are non-vacuous: each one pairs its absence check with a positive control on the same fixture.

**Target Platform**: office2 (Ubuntu 24.04), with outbound HTTPS only. `gmail.googleapis.com` resolves (DNS only, 2026-12-15).

**Project Type**: single repository, helpers under `scripts/` and tests under `tests/`.

**Performance Goals**: inference calls are bounded by their configured timeout (default 60 s) plus at most one schema retry (NFR-005). Gmail reads return at most 64 KB of text (NFR-004).

**Constraints**:
- no send, draft, reply or permanent-delete path (FR-006);
- no content in logs or records (NFR-001);
- fail closed on budget exhaustion or a record-write failure (NFR-002, NFR-006);
- personal account only;
- no schedule.

**Scale/Scope**: about 200 messages a day of expected load in mission 2. This mission adds capability only and no schedule.

## Charter Check

*Gate before Phase 0; re-checked after Phase 1.*

| Charter rule | Status |
|---|---|
| Python helpers ship with pytest coverage | ✅ Every module gets tests. Live smoke tests are listed in quickstart. |
| Fixtures mirror real inputs | ✅ Gmail fixtures are modelled on real `users.messages.get` payload shapes (format `full`, multipart/alternative, HTML-only). No real mail is committed. |
| No dead code | ⚠ The seam has no production caller until mission 2. Mitigation: the helper's `--self-check`, the seam's `validate-config`, the `spend` and `undecided` CLIs and the liveness probe are all live entry points exercised after deploy. The seam's `infer()` runs live in the deploy smoke test with a fixed, non-email test input under a separate `smoke` budget group (C-006 bars real mail from that step). This is recorded in Complexity Tracking. |
| Live verification, scaled to feasibility | ✅ After deploy: a read-only Gmail list of 5 messages (metadata only), the probe healthy, one real seam call through the email key on a synthetic input, and a ledger entry visible through the `spend` CLI. |
| Deploys go through the manifest | ✅ `deploys/queued/<NNNN>-felix-email-foundations.yaml`, plus a deploy script using `scripts/deploy/lib/` |
| Tier 2 needs Restic ≤24h | ✅ Manifest `verification.pre` runs `snapshot verify_restic_recent 24` |
| Architecture docs are updated in the same change | ✅ `credential-manifest.json`, `data-flows.json`, `service-inventory.json`, plus markdown views, INDEX.md and a new runbook |
| Rebaseline obligation | ✅ Not required. No audited surface is touched: the venv is not `requirements.txt`, and there are no prompts, units or Docker changes. The merge commit records `Rebaseline: not required — venv-pinned deps, no audited surface`. |
| Constitution Directive 6 (deterministic vs stochastic) | ✅ All mail actions are deterministic helper code. The LLM is reached only through the seam, and mission 2 is its first decision caller. |

## Project Structure

### Documentation (this mission)

```
kitty-specs/gmail-helper-inference-seam-01M9WC1X/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md
├── contracts/
│   ├── gmail-helper-cli.md
│   ├── inference-seam-api.md
│   └── functions-config.schema.json   (record shapes: data-model.md)
└── tasks.md   (from /spec-kitty.tasks)
```

### Source Code (repository root)

```
scripts/google/
├── gmail_auth.py            # token load/refresh, allowlist {personal}, gmail.modify, no consent flow
└── gmail_helper.py          # CLI: list | read | label | archive | trash, --dry-run, --self-check
scripts/common/inference/
├── __init__.py              # public: infer(), Outcome types, load_config()
├── __main__.py              # CLI: validate-config | spend | undecided
├── config.py                # load + schema-validate functions config, price table
├── outcomes.py              # Decided / Undecided / Failed / Refused, reason codes
├── envelope.py              # wraps a decision schema in the decided/undecided envelope
├── seam.py                  # infer(): budget check → adapter → validate → retry → record
├── keys.py                  # budget group → key file (email → anthropic-email)
├── budget.py                # daily cap per group, alert-once marker
├── journal.py               # reserve/settle daily journal, lock, retention, usage + undecided views
├── alerts.py                # budget + failure alerts, delivered-state markers
├── adapters/anthropic_adapter.py
├── adapters/openai_compat_adapter.py
└── functions.yaml           # repo-tracked default config (FELIX_INFERENCE_CONFIG overrides)
scripts/deploy/deploy-felix-email-foundations.py
deploys/queued/<NNNN>-felix-email-foundations.yaml
docs/runbooks/gmail-helper-ops.md      # re-consent, key provisioning, probe enable, rollback
tests/google/test_gmail_auth.py, test_gmail_helper.py, test_gmail_no_send.py
tests/common/inference/test_*.py
```

**Structure Decision**: a single repo with domain-co-located helpers. The Gmail code sits beside the calendar code in `scripts/google/`. The seam is a shared library in `scripts/common/`, because three or more callers are expected: missions 2 and 3, #1224, and the later migration of the existing callers.

## Complexity Tracking

| Violation | Why needed | Simpler alternative rejected because |
|---|---|---|
| The seam's `infer()` has no production caller in this mission (no-dead-code rule) | #1225 scopes mission 1 as capability only. Mission 2 is the first caller. | Building mission 2's caller here would breach C-003 (no schedule, no triage). Instead the live entry points (CLIs, self-check, probe, deploy smoke call) are exercised, and mission 2 is blocked on this mission. |
| A new venv instead of reusing the calendar venv | It isolates email deps and its key from calendar, and keeps calendar's deploy untouched. | Extending the calendar venv couples two deploys, and a seam bug could break calendar. |

## Implementation Concern Map

### IC-01 — Gmail credential and account guard
- **Purpose**: Load and refresh a `gmail.modify`-only personal token, fail loudly, and refuse every account except `personal`.
- **Relevant requirements**: FR-007, FR-008, C-001, C-002
- **Affected surfaces**: `scripts/google/gmail_auth.py`, `tests/google/test_gmail_auth.py`
- **Sequencing/depends-on**: none
- **Risks**: Copying calendar's regex-only account check would silently allow other accounts. The token filename must differ from `token.json`, or it overwrites calendar's token.

### IC-02 — Gmail helper CLI
- **Purpose**: List, read (bounded, truncation reported), label, archive and trash, with dry-run, `--self-check` and no send/draft/delete path.
- **Relevant requirements**: FR-001–FR-006, NFR-003, NFR-004, NFR-001 (logs)
- **Affected surfaces**: `scripts/google/gmail_helper.py`, `tests/google/test_gmail_helper.py`, `tests/google/test_gmail_no_send.py`
- **Sequencing/depends-on**: IC-01
- **Risks**:
  - The no-send property is enforced at a single transport boundary with an allowlist. The AST test has positive controls for direct, dynamic and raw-HTTP escapes (R12 #9).
  - Mutations take message IDs only; there are no thread mutations (R12 #12).
  - Token scope and account identity are verified on load (R12 #10). API 401 and `invalid_grant` map to exit 3 (R12 #11).
  - Read output is caller data on stdout. Content must never reach stderr or log files.

### IC-03 — Inference seam core
- **Purpose**: Function-name routing, validated config with prices, the decision envelope with the undecided outcome and fixed reason codes, schema validation with a single retry, and two adapters.
- **Relevant requirements**: FR-010–FR-015, NFR-005, C-008
- **Affected surfaces**: `scripts/common/inference/{config,outcomes,envelope,seam}.py`, `adapters/*`, `functions.yaml`, tests
- **Sequencing/depends-on**: none (parallel to IC-01/02)
- **Risks**:
  - The envelope must make undecided structurally available, so callers cannot opt out of C-007.
  - A reason code outside the list is schema-invalid.
  - The OpenAI-compatible JSON mode differs from Anthropic's, so validation must happen in the seam, not the adapter.

### IC-04 — Records, budget and key selection
- **Purpose**: A usage ledger and an undecided record with no content, a fail-closed daily cap with one alert per day, per-group key selection, and the `spend`/`undecided` CLIs.
- **Relevant requirements**: FR-016–FR-021, NFR-001, NFR-002, NFR-006, plus the failure alerts (R12 #19)
- **Affected surfaces**: `scripts/common/inference/{journal,budget,alerts,keys,__main__}.py`, tests
- **Sequencing/depends-on**: IC-03 (the seam calls budget before and records after)
- **Risks**:
  - Admission reserves each attempt's maximum cost before dispatch, so concurrent callers can't overshoot the cap (R12 #2–4).
  - A record-write failure after a successful provider call must surface as a failure (NFR-006), even though money was spent.
  - The no-content guard is the structure itself: there is no field for content at all. Tests use a marker string plus a positive control.

### IC-05 — Deploy, credentials and architecture docs
- **Purpose**: Create the venv and state dirs through the manifest pipeline, give Kent a provisioning runbook (Gmail re-consent and the email key), enable the liveness probe once the token exists, and update the architecture data and docs.
- **Relevant requirements**: FR-009, FR-021, C-005, C-006, SC-001, SC-005
- **Affected surfaces**:
  - `scripts/deploy/deploy-felix-email-foundations.py` and `deploys/queued/*.yaml`
  - `docs/runbooks/gmail-helper-ops.md`
  - `docs/design/architecture/data/{credential-manifest,data-flows,service-inventory}.json` and their markdown views
  - `docs/INDEX.md`
- **Sequencing/depends-on**: IC-01–IC-04
- **Risks**:
  - Enabling the probe before Kent mints the token makes it report dead every 6 h. So the probe entry merges with `enabled: false`, and a second small commit enables it after provisioning.
  - The `feat → main` merge adds a `deploys/queued/` manifest and a credential, so it needs Kent's go-ahead.
  - The deploy runs as `claude`. Agents never read the secret files.

```mermaid
flowchart TB
  IC01[IC-01 Gmail auth] --> IC02[IC-02 Gmail helper]
  IC03[IC-03 Seam core] --> IC04[IC-04 Records, budget, keys]
  IC02 --> IC05[IC-05 Deploy + docs]
  IC04 --> IC05
```
