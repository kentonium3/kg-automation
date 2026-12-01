# Implementation Plan: Safe rejected-proposal evidence

Branch contract: current `kitty/mission-queue-proposal-diagnostics-01M8RSNA`;
planning/base and final local merge target `codex/queue-proposal-diagnostics`;
CLI branch match true. Parent owns remote publication and hosted retry.

## Summary

Add finite validation diagnostics and opt-in bounded application-proposal evidence
at the existing infer/validate failure boundary. Keep the validator and writer
authority unchanged. Scope and full arc were already approved by the operator.

## Technical Context

**Language/Version**: Python 3.12 standard library.
**Primary Dependencies**: existing issue_queue modules and pinned upload-artifact action; no additions.
**Storage**: optional distinct rejected-proposal JSON file, maximum 65536 bytes; one-day hosted artifact.
**Testing**: pytest production CLI with injected transport, Ruff, strict mypy and docs checks.
**Target Platform**: existing GitHub-hosted reusable workflow; offline local tests.
**Project Type**: single Python CLI/library.
**Performance Goals**: bounded traversal and serialization; zero extra model/network calls.
**Constraints**: metadata-only public outputs; never serialize exceptions or provider response envelopes; no repair/retries or validator relaxation.
**Scale/Scope**: one WP integrating proposals/model/CLI/workflow and matching docs.

## Charter Check

Preserve deterministic helpers, scoped authority, idempotency and fail-closed writer
gates. A rejected proposal stays unsuccessful. Numeric observability remains intact
even if optional capture fails. Diagnostic artifacts share existing snapshot reader
visibility, including public repository readers; do not call them confidential.
Tier3 code/Tier4 docs only; no host/install/deployment/rebaseline/credential changes.

## Design

1. ProposalError retains constructor compatibility, gains finite diagnostic metadata.
   Define codes for existing fixed validation predicates, not exception messages at
   output. Normalize plain-string code/stage on every emission using fixed allowlists;
   hostile mutable metadata falls back to proposal_validation_failed/validation.
2. At classify, organize and group validation calls, retain only the just-parsed
   application proposal plus minimal trusted target IDs/context identities necessary
   to explain evidence rejection. Attach failure context only to ProposalError;
   transport/auth/JSON failures never retain provider data. Final bundle validation
   failures receive a fixed stage and can omit evidence rather than expose envelopes.
3. The optional infer `--failure-output` requests a distinct failure envelope.
   Before handoff reading or inference, reject aliases of the snapshot/validated
   output, GITHUB_STEP_SUMMARY/GITHUB_OUTPUT/GITHUB_ENV/GITHUB_PATH command files,
   and stdout/stderr descriptor/device paths. Reject existing destination paths
   (including hardlinks), symlinks in destination or ancestors, and unsafe special
   files. Create the file exclusively with mode0600; never remove/reuse an existing
   file. A fresh creation flag is set only after a complete successful write.
   Canonical checks precede mutations and model calls; tests cover command-file
   aliases, symlink ancestors and preexisting files without overwriting evidence.
   Mandatory stage-specific recursive field/type projection copies only known
   classifier/organizer/group fields with their expected scalar/container shapes.
   Unknown keys and wrong-type subtrees are never copied, even underneath an
   expected key; fixed omission metadata describes their absence. Application
   strings remain untrusted issue/model text within the existing snapshot-reader
   boundary, but provider envelopes/credential metadata are never sources.
   Capture accepts exact built-in JSON types only, with depth<=8, nodes<=2048,
   array length<=100, string length<=4096, cycle detection and finite numbers.
   Check limits before copying/traversing/escaping each node and before large
   allocations; count the complete encoded envelope toward65536 bytes including
   multibyte/escaped strings. Excessive or unsupported evidence yields a fixed
   omission reason; primary failure and usage survive every capture failure.
4. Public stdout/stderr/summary contain only normalized codes/stages and bounded
   existing numeric accounting. Optional artifact write failure cannot replace the
   primary validation code or lose paid usage. Failure stays exit1. No validated
   bundle or writer call follows a failed validation.
5. Workflow marks the infer step, passes a dedicated rejected-proposal path, and
   conditionally uploads only on that step's failure plus its fresh-evidence flag.
   Use distinct artifact name, path and one-day retention. No diagnostic artifact ID
   is exposed as proposal_artifact; validated upload/apply remain success-gated.

```mermaid
flowchart LR
  P[Parsed application proposal] --> V[Unchanged validator]
  V -->|valid| B[Validated bundle / existing writer gate]
  V -->|invalid| E[ProposalError + fixed code/stage]
  E --> L[Metadata-only public summary + numeric usage]
  E -->|opt-in bounded capture| A[Distinct untrusted one-day artifact]
```

## Project Structure and ownership

- `scripts/issue_queue/proposals.py`: finite categories and sanitized evidence helper.
- `scripts/issue_queue/model.py`: capture only application validation failures.
- `scripts/issue_queue/__main__.py`: optional failure file and normalized emission.
- `.github/workflows/issue-queue-reusable.yml`: failure-only distinct upload.
- `tests/issue_queue/test_inference.py`, `test_cli_workflow.py`: red-green controls.
- CLI README, runbook, architecture narrative/JSON: matching observable contract,
  public artifact readership, actual OIDC-sub verification and separate service
  account workspace-membership step with verified explicit workspace ID.

## Implementation Concern Map

### IC-01 — Safe diagnostics and bounded capture
FR-001, FR-002, FR-003; NFR-001, NFR-002; C-001, C-002. One WP. Add production
CLI failure tests before code for malformed rationale/evidence/labels/duplicates,
group-stage rejection, mutated metadata, deep/oversized/custom data and optional
write failure. Assert no leaked sentinels in public output, correct known/unknown
usage, no validated bundle, no writer calls and no extra inference attempts.

### IC-02 — Workflow and operator contract
FR-004, FR-005; NFR-003; C-003. Same WP ensures fresh-file signaling, failure-only
upload and writer-ineligible artifact together. Same-fixture valid positive control
proves existing validated output and accounting remain compatible. Full queue
regressions, Ruff, strict mypy, architecture JSON and docs validation are required.

## Reviews and deployment

Mandatory plain Codex readonly post-plan review before task decomposition, independent
native-agent WP review, acceptance/consolidation, then plain Codex readonly whole-diff
review. Fix material findings. Do not run real hosted workflows here; return clean
local branch and exact revision to parent. Exact pilot rejection cause remains unknown.

Post-plan readonly Codex review found two high and one medium design gaps: optional
projection could retain credential-shaped wrong-type subtrees, diagnostic paths
could alias public command files, and work bounds were not concrete. All accepted
and incorporated above: mandatory typed projection, pre-inference path isolation /
exclusive creation, and explicit depth/node/scalar/array/complete-byte budgets.

## Complexity Tracking

No new dependencies or services. One optional evidence envelope is necessary because
the provider Console exposes metadata only. Logging raw output and weakening validators
were rejected; blind paid retry cannot recover the rejected proposal.
