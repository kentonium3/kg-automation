---
title: Issue queue runtime
doc_type: reference
status: approved
last_updated: '2026-12-14'
---

# Issue queue runtime

Standard-library Python 3.12 runtime for the two administrative agents. Enrollment
is explicit per repository. The fixed policy path is `.github/issue-queue.json`;
the policy is plain JSON, never imported or executed. See the
[operator runbook](../../docs/runbooks/issue-queue-agents.md) for enrollment,
credential boundaries, recovery and rollout gates.

All three enrolled repositories pin `5556f47c6f6dbf3e49c72c01c70f318f9fb59394`.
The initial [#1207 rollout](https://github.com/kentonium3/kg-automation/issues/1207)
was verified December 11; the bounded
[#1221 follow-up](https://github.com/kentonium3/kg-automation/issues/1221) passed
review, CI, live federation/application and unchanged replay December 14.
See the runbook and architecture enrollment records.

Run from the repository root (or the extracted trusted runtime root):

```sh
python -m scripts.issue_queue collect --repository OWNER/REPO --mode catchup --runtime-revision FULL_SHARED_SHA --output private/snapshot.json
python -m scripts.issue_queue infer --snapshot private/snapshot.json --output private/proposals.json
python -m scripts.issue_queue preview --snapshot private/snapshot.json --bundle private/proposals.json
python -m scripts.issue_queue apply --snapshot private/snapshot.json --bundle private/proposals.json
```

`collect` needs a repository-scoped `GITHUB_TOKEN` with contents/issue read access.
`infer` needs GitHub Actions OIDC request variables plus the Anthropic federation
configuration; it receives no GitHub repository token. `preview`/`apply` use a
repository token; writes need issue write access. These commands do not acquire
interactive credentials. No runtime packages need installing.

For operator-run private-repository maintenance without Actions, use the portable
[manual skill](../skills/issue-queue-maintenance/SKILL.md) through the current
agent session. It does not make this runtime's OIDC-only `infer` command local.

Modes: `event --issue NUMBER` handles one issue, `catchup` handles a bounded
rotating queue, and `group` explicitly considers symptom groups of at least
three issues. Use `--takeover` consistently at every stage only on an authenticated
manual workflow dispatch. Human hold labels remain absolute. The writer performs
the live permission check before manual takeover writes.

The snapshot file wraps the original snapshot, policy/runtime revisions, actor,
takeover flag and trusted hosted run provenance. In Actions, the CLI derives run
ID/attempt from GitHub context and checks the shared revision/repository supplied
directly by the verified workflow. Later jobs require an exact handoff/context
match. The writer receives that context separately from model proposals.
Inference derives the eligible view; apply receives the
original snapshot so pending writes can be reconciled. Completed unchanged work
is filtered before inference. Pending-only recovery produces an empty inference
bundle without provider authentication or paid requests.

The #1221 follow-up bounds optional comparison reports at both collection and
actual model-request preparation. Closed comparisons are trimmed first, then
optional open comparisons; target evidence and policy are never truncated.
Omitted comparisons make their coverage explicitly incomplete and cannot be
cited by that model call. Required context that cannot fit still fails before
credential acquisition or paid inference; incomplete grouping context remains
ineligible for automatic group creation.

Completed authenticated receipts from a different policy retain bounded
historical taxonomy values for reading only. They cannot authorize new operations
or priority ownership under the current policy. Pending and same-policy receipts
still require the current allowed taxonomy. A validated classifier abstention
whose target closes before apply produces `skipped_closed: 1`, without an issue
write or comment. Changed-open evidence and stale mutation proposals still fail.

The original handoff also freezes the prior bounded failure checkpoint. An
exhausted classifier/organizer validation rejection is a separate validated
`rejections` record, never an ordinary abstention or completed receipt. Every
eligible target has exactly one decision or rejection. Valid sibling decisions
can be applied; rejected targets receive no issue writes or comments. If all
eligible targets reject, the writer first gets its pending-recovery opportunity,
then the run surfaces failure. Authentication, transport, unknown-call and trusted
handoff/bundle failures remain hard failures.

The Actions cache holds only bounded public-read-safe hashed metadata, scoped by
caller repository and immutable runtime revision. It is not confidential storage
and never grants mutation authority. An unchanged exhausted target waits at most
72 hours; changed target evidence or policy, a new runtime, expiry or explicit
manual dispatch permits reconsideration. Changed comparison context also
invalidates organizer-rejection cooldown. Invalid cache data is not authority to
suppress work indefinitely. New failure state is for subsequent runs; all jobs
use the original frozen state for the current run's scope. Pending-intent recovery
remains independent of cooldown, and grouping retains its explicit manual path.

Hosted receipts persist the current intent's immutable origin (repository,
shared workflow repository/revision, run ID/attempt) before mutations. Up to 16
distinct resumption attempts are retained in encounter order and saved/read back
before further mutations. Run IDs need not increase. Missing/contradictory context,
unknown pending origins or exhausted history fail before further writes. New
decisions after completed work start a fresh origin/recovery budget. Prior intent
versions follow GitHub comment-history retention; this is not a permanent audit
archive. Local transport fixtures/CLI calls do not assert hosted provenance.

Commands emit aggregate JSON and, in Actions, a step summary. They do not print
issue bodies, prompts, responses, credentials or exception payloads. Exit 1 means
the command did not complete; errors retain safe counters and usage when known.
`argparse` reports invalid command syntax with exit 2. Cost estimates are per
model call, dated, and distinguish unknown usage. Apply/preview repeat the bundle
usage for traceability; add only `new_model_calls` across jobs when counting calls.

Inference failures also emit fixed `error_code` and `error_stage` values. An
integer `http_status` (100–599) is included only for an HTTP failure. Stage is
derived from the code allowlist. Unknown codes become `inference_failed` /
`inference` without HTTP status; invalid status is omitted while a known code
and its derived stage are retained. No exception message,
traceback, endpoint URL, header, token value or provider body is logged.

| Fixed diagnostic code | Stage / interpretation |
|---|---|
| `oidc_endpoint_invalid`, `oidc_request_credential_invalid`, `oidc_identity_invalid` | `oidc`: endpoint, runner request credential or returned identity credential validation failed |
| `federation_config_invalid` | `federation`: a required local federation identifier or expected scope is invalid |
| `federation_token_type_invalid`, `federation_scope_invalid`, `federation_lifetime_invalid` | `federation`: returned token type, exact scope or 60–600 second lifetime was rejected |
| `federation_access_credential_invalid`, `federation_access_prefix_invalid` | `federation`: returned access credential or required prefix was rejected |
| `{oidc,federation,messages}_transport_failed` | Corresponding stage: request transport failed |
| `{oidc,federation,messages}_http_failed` | Corresponding stage: non-success/invalid HTTP status; bounded valid status included when known |
| `{oidc,federation,messages}_response_too_large` | Corresponding stage: response exceeded byte/type boundary |
| `{oidc,federation,messages}_response_json_invalid` | Corresponding stage: malformed, duplicate-key, invalid encoding or deeply nested JSON |
| `{oidc,federation,messages}_response_invalid` | Corresponding stage: decoded response was not an object |
| `messages_proposal_json_invalid` | `messages`: the returned structured proposal text was invalid JSON |
| `inference_failed` | `inference`: no more specific trusted diagnostic is available |

These diagnostics do not establish a provider root cause or relax authentication.
Parser nesting exhaustion follows the same sanitized failure/accounting path as
other invalid JSON. A Messages request without valid usage remains an unknown
paid call; an authentication failure before Messages reports zero model calls.

Proposal-validation failures also emit finite `error_code` and `error_stage`
metadata. Validation stages identify classifier, organizer, grouping or generic
validation. Codes distinguish existing bounded-text, evidence, label, priority
and relationship checks. Unknown/mutated metadata uses a fixed fallback. These
codes explain a rejected administrative proposal, without establishing why the
model produced it. Strict evidence and authority predicates remain mandatory;
per-target rejection isolation changes batch handling, not their acceptance.

| Proposal diagnostic code | Interpretation |
|---|---|
| `proposal_fields_invalid`, `proposal_list_invalid`, `proposal_identity_invalid` | Unexpected object fields, collection budget or issue identity |
| `proposal_text_invalid` | Bounded rationale/summary or prohibited text syntax |
| `proposal_evidence_invalid` | Invalid, duplicated, missing-required or out-of-scope evidence reference |
| `classifier_labels_invalid`, `classifier_labels_duplicate` | Unapproved or repeated classifier label |
| `classification_not_allowed` | Type, hold or completeness requires abstention |
| `proposal_priority_invalid`, `proposal_abstention_invalid` | Unapproved priority or inconsistent abstention |
| `duplicate_relationship_invalid` | Self-link, repeated or unknown duplicate target |
| `group_membership_invalid`, `group_evidence_incomplete`, `group_member_held` | Invalid group membership, incomplete evidence or human hold |
| `group_parent_invalid`, `group_context_incomplete`, `group_mode_invalid` | Invalid parent, incomplete comparison context or grouping mode |
| `proposal_validation_failed` | No more specific trusted validation category |

Stage is one of `classify`, `organize`, `group`, or `validation`, normalized
against a fixed allowlist independently of application text.

All three system prompts assign collected identifiers such as `issue:59`,
`comment:11` and `event:12` exclusively to the appropriate `evidence` arrays.
Top-level rationale, each duplicate rationale, and group rationale/summary use
normal prose references such as “Issue 59”. These text fields must not contain
scheme-shaped strings or a colon without a following space, mentions, HTML or
URLs/links. For example, `Issue 59 has a workaround: use the keyboard shortcut.`
is prose; `issue:59` belongs in evidence. Existing single-line and 500/120-character
limits still apply. The runtime validates returned output unchanged and never
repairs or normalizes evidence. Evidence generation is schema-constrained to the
actual bounded request context, while deterministic required-citation, uniqueness
and scope checks remain independent. At most one fresh regeneration per issue is
permitted only when existing call ceilings can still fund the next stage and all
remaining targets' base work. No policy budget is raised and no ambiguous paid
provider call is retried.

Optionally preserve rejected application evidence locally:

```sh
python -m scripts.issue_queue infer --snapshot private/snapshot.json --output private/proposals.json --failure-output private/rejected-proposal.json
```

The diagnostic destination must be new, distinct from the snapshot, validated
output and Actions command files, with no symlink ancestors or special-device
aliases. It is checked before inference and created exclusively with mode0600;
existing evidence is never overwritten. Capture itself is optional and makes no
model calls; bounded regeneration is a separate inference decision. Capture failure
cannot erase authoritative validation outcomes or known/unknown usage.

The file is explicitly untrusted application data, never a validated bundle.
Stage-specific typed projection retains only known application fields with their
expected shapes; unknown keys and wrong-type subtrees are omitted. Fixed omission
metadata describes unsupported/excessive evidence. Bounds are depth 8, 2,048 nodes,
100 array items, 4,096 characters per string and 65,536 bytes per projected envelope.
Partial batches wrap bounded final-failure envelopes in a version-2 diagnostic
container, capped at the CLI's 2,000,000-byte file limit.
Provider responses, thinking, HTTP headers and credential metadata are excluded.
Untrusted application strings may repeat issue content; they appear only in the
artifact, never stdout/stderr/step summary.

The reusable workflow uploads a distinct `issue-queue-rejected-proposal-…`
artifact whenever this invocation creates fresh rejected evidence, including
partial-success batches. All run artifacts are retained for 14 days. Rejected
evidence is never consumed by preview/apply or exposed as the validated
proposal artifact. Repository readers can access run artifacts, including public
repository readers; the diagnostic artifact shares the existing snapshot
readership boundary. Handle retained copies according to that content's audience.

## Administrative prose

All classifier, organizer and duplicate rationales, plus each group rationale and
summary, must pass the shared writer prose guard without changing the string.
Model validation retains its stricter URL/reference checks and rejects anything
the writer would reject or render differently. Literal diagnostic phrases matching
`root.?cause`, `caused by` or `structural fix` remain forbidden even in denials or
disclaimers; state observed symptoms directly. Square brackets, backslash, numeric
scheme-shaped text and formatting rewritten by the writer also fail early with
the existing `proposal_text_invalid` diagnostic. Literal intraword identifiers
such as `for_review` are preserved; emphasis-style markup remains prohibited.
No response is silently repaired; any allowed regeneration is a fresh, fully
validated request under the unchanged call ceiling.

Prompts prefer rationale lengths up to 200 characters and summaries up to 80;
unchanged hard maxima remain 500 and 120. Evidence IDs stay in evidence arrays.
Old authenticated receipts retain their ownership/recovery role; stricter model
checks are not applied retroactively to receipt authority. A neutral counterpart
must reach the writer unchanged. Rejected targets make no writer changes, even
when valid siblings proceed. Diagnostics do not establish why a model erred.

Visible issue comments name only actual type/label/priority changes and give the
corresponding short rationale. They omit ticket summaries, unchanged-stage recaps
and visible run/resumption boilerplate. New duplicate links keep their relationship
reason. Hidden authenticated receipts retain full recovery and provenance data.
New no-op or abstaining decisions create no comment; existing pending intents
still reconcile through their normal receipt path. A successful no-op without a
receipt may be reconsidered by a later bounded sweep.

## Classification meanings and reviewed manual batches

Policy may supply `type_definitions`: exactly all configured type names, at most
100 entries, each nonempty, control-free and at most 1000 characters. Omitting the
map preserves normalized policy/hash compatibility. Classifier context then uses
the established Bug/Feature/Documentation/Research/RFC/Debt meanings only for those
configured names; undefined custom meanings are not invented. Research measures
before choosing a remedy, Debt is concrete behavior-preserving cleanup, and a
known violated contract remains Bug despite diagnosis/refactoring. Existing type
is evidence, not a freeze. Fitting managed labels are retained; changing scope or
adding secondary/platform labels needs specific evidence. Prompts improve guidance;
offline fixture outputs do not prove a model will make the right judgment.

Classification capacity is `min(max_targets, max_calls // 2)`; explicit grouping
retains `max_targets` and uses one model call. Collection rotates at that effective
stride. Insufficient classification budget fails before paid inference;
disabled/empty inference remains zero-call. Original pending/held snapshot evidence
keeps its structural bounds for safe recovery.

Manual `collect --issues "36, 77,79"` selects unique positive IDs, at most 1024 ASCII
characters and no more than the mode's effective cap. It is mutually exclusive
with `--issue` and available for catchup/group, not event intake. Hosted explicit
lists and nonempty `--expected-actions-digest` require `workflow_dispatch`.
Malformed/manual-only controls fail before collection; limit-dependent checks
first resolve the trusted policy. Library collection rejects invalid lists before
taxonomy/issue reads. No new permissions or cross-run artifact access are needed.

Preview/apply emit an `actions_digest` (64 lowercase hexadecimal characters) in
aggregate JSON, step summary and `GITHUB_OUTPUT`. A fresh preview is advisory unless
its digest is supplied to later apply with `--expected-actions-digest DIGEST` (or
the reusable workflow's `expected_actions_digest` input). The writer read-only
prepares the entire batch, including pending recovery, compares effective actions
before any receipt/issue/parent write, then executes those same prepared rows.
Mismatch fails with `actions_digest_mismatch: true`, current digest and preserved
usage, with zero writes. It does not repair or retry a changed model proposal.

The digest binds effective type, managed labels/protected priority, operations,
duplicate IDs, group members/resolved existing parent, each member's reserved
group-or-retained-other-parent outcome, and actual new-parent
title/body/labels/type. Sorting, usage, timestamps, progress/provenance and
nonoperative receipt explanation do not change it. A changed new-parent title or
body does. Own completed attachment prefixes and authenticated lost-parent discovery
preserve that intended outcome. Unparented and already-at-destination states share
the same intended outcome, regardless of who established that matching destination.
A different retained-parent ID or group-versus-retained outcome changes the digest. This approves
administrative effects, not exact-copy explanatory comments.
Duplicate links appear in source bot receipts; no reciprocal target comment is
promised. Independent stale-state, hold, permission, provenance and reconciliation
checks still apply. Verified own batch metadata can advance only matching later
duplicate reservations; external changes still fail closed. GitHub writes are not
transactional. An unchanged collector no-op skips inference/apply without forcing
a digest check or extra work. Automatic callers omit manual controls and apply the
plan inferred within their own run.

Development checks:

```sh
python -m pytest tests/issue_queue
ruff check scripts/issue_queue tests/issue_queue
mypy --strict --explicit-package-bases scripts/issue_queue tests/issue_queue
python -m compileall -q scripts/issue_queue
```

Tests use injected HTTP transports and neutral fixtures. They exercise the CLI,
archive layout, provenance checks, failure summaries and permission boundaries;
they do not substitute for the live federation and write canaries.

Operators can validate a trusted local enrollment file before publishing it using
the supported Python API from the shared runtime checkout:

```python
from scripts.issue_queue.policy import load_policy

policy = load_policy("/path/to/enrolled-repo/.github/issue-queue.json")
```

`load_policy` bounds the file and validates its JSON taxonomy and limits. The
operator establishes trust in the local path. Hosted collection obtains policy
from the enrolled repository's resolved default-branch revision.
