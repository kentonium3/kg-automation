---
work_package_id: WP01
title: Align administrative proposal and writer prose contracts
dependencies: []
requirement_refs:
- FR-001
- FR-002
- FR-003
- FR-004
- NFR-001
- NFR-002
- C-001
- C-002
- C-003
- SC-001
- SC-002
- SC-003
planning_base_branch: codex/queue-prose-contract
merge_target_branch: codex/queue-prose-contract
branch_strategy: Planning artifacts for this mission were generated on codex/queue-prose-contract. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into codex/queue-prose-contract unless the human explicitly redirects the landing branch.
subtasks:
- T001
- T002
- T003
- T004
history: []
agent_profile: reviewer-renata
authoritative_surface: scripts/issue_queue/
create_intent:
- scripts/issue_queue/prose.py
- tests/issue_queue/test_prose.py
execution_mode: code_change
owned_files:
- scripts/issue_queue/prose.py
- scripts/issue_queue/proposals.py
- scripts/issue_queue/writer.py
- scripts/issue_queue/prompts/classifier.md
- scripts/issue_queue/prompts/organizer.md
- scripts/issue_queue/prompts/grouping.md
- tests/issue_queue/test_prose.py
- tests/issue_queue/test_inference.py
- tests/issue_queue/test_cli_workflow.py
- tests/issue_queue/test_writer.py
- scripts/issue_queue/README.md
- docs/runbooks/issue-queue-agents.md
- docs/design/architecture/issue-queue-agents.md
- docs/design/architecture/data/issue-queue-agents.json
role: reviewer
tags: []
tracker_refs: []
---

## ⚡ Do This First: Load Agent Profile

Use `/spk-charter-profile-load` to resolve `implementer-ivan`, then load implement
charter context. Read this mission's `spec.md`, `plan.md`, `research.md` and
`contracts/prose.md` before implementation. The operator approved the complete arc
and reduced discovery; do not ask new phase-confirmation questions.

You are not alone. Preserve other agents' edits and own only the paths above.
The orchestrator owns mission artifacts, commits, lifecycle and review verdicts.
Do not run workflow state commands, edit event logs or commit/push from this WP.
This prompt is not an implementation claim: start only after canonical allocation.

## Objective

Align model-proposal acceptance with the existing writer guard and exact renderer,
while retaining stricter proposal-only URL/reference restrictions. Reject unsafe or
rewritable generated prose early; do not repair it or weaken the writer. Preserve
historic authenticated receipt compatibility and existing finite diagnostics/usage.

The observed failure shape is a neutral symptom sentence containing a negated
literal diagnostic phrase. Negation does not exempt the phrase from lexical bans.
The local live evidence is not a fixture source for private issue text or metadata.

## Branch Strategy and Safeguards

Canonical allocation command:
`spec-kitty agent action implement WP01 --agent codex --profile implementer-ivan --mission queue-prose-contract-01M8VN5E`.
Use only the workspace/lane returned by that command; `lanes.json` and the CLI own
execution placement. Planning/base and final local target are both
`codex/queue-prose-contract`. No manual branches, worktrees or lane transitions.

Frozen: model/CLI implementation, policy, schemas, budgets, workflow, credentials,
permissions, endpoints, digests/relationship rules and all unrelated runtime behavior.
Tests may exercise model/CLI paths through existing injection seams, not modify them.
No real API/model requests, paid calls, installs, unsupported schema constraints,
output normalization/repair, retry, deployment, publication or automatic activation.
Root owns tracking issue 1158 and all external canaries; do not create another ticket.

## T001 — Characterize exact behavior and add failing production controls

Write tests before changing runtime or prompts. Save the initial failing result to
an external `/tmp` log so review can distinguish the old mismatch from the fix.
New `test_prose.py` should provide a compact independent table of exact original
writer acceptance/rendering, not a test implementation copied from the new helper.

Characterize existing rejection of blank/non-string/overlength/control-bearing text,
mentions, angle/square brackets, backslash, double slash and writer scheme syntax,
including a numeric scheme such as `1:2`. Preserve exact original matching behavior
for mixed case and separators in `root.?cause`, `caused by` and `structural fix`.
Include a negated phrase such as "Reports share symptoms without asserting a common
root cause."; it is still rejected. Do not commit actual live proposal payloads.

Characterize exact original rendering of `#` before digits, backticks, asterisks
and underscores, including adjacent/repeated markers and preserved surrounding
spaces. Do not simplify whitespace, trim input or change the order of replacements.
Keep the writer's existing 500/120 boundaries and control-character definition;
test exact-limit and one-over-limit values with otherwise safe text.

Exercise all five real field paths: classifier rationale, organizer rationale,
nested duplicate rationale, group rationale and group summary. A bad text fixture
must reject at proposal validation after the fix; an otherwise identical neutral
counterpart must pass. Use a separate under-120-character summary pair so length
does not hide the diagnostic-phrase/syntax predicate. Evidence arrays and valid
duplicate/group membership stay identical between each pair.

Production CLI controls must cover classify/organize/group stages, the existing
`proposal_text_invalid` code, nonzero exit and exact known numeric usage. Assert
bounded separate rejected-proposal evidence, no validated success bundle, no raw
sentinel in stdout/stderr/step summary and no writer invocation or additional calls.
Use the same fixture's neutral text to reach actual writer preview and execution
through the recording GitHub transport; verify unchanged prose, metadata/evidence
and relationships. A helper-only positive does not satisfy this requirement.

## T002 — Extract shared pure guard/renderer and adapt proposal/writer boundaries

Add dependency-free `scripts/issue_queue/prose.py` for the exact existing writer
guard/renderer. Use a small helper-specific error or equivalent stable exception
contract; do not import proposal or writer exceptions into this low-level module.
Both consumers must have real production callers, with no circular dependency.

Move the existing writer logic without behavioral changes: same type/blank/length/
control checks, same regular expressions/case behavior and same replacement result.
The writer's `_plain` remains its independent exception adapter, retaining existing
`WriterError` semantics. Preserve writer acceptance of text such as `www.example.com`
where the historical writer accepts it; that stricter model-only rule must not be
applied retroactively to authenticated receipts. No receipt schema/version migration.

Proposal `_text` must retain every current stricter URL/reference check, require the
shared writer guard to succeed, and require rendered output to equal original input
exactly. Return the ORIGINAL string only. If rendering would strip or replace any
character, reject with the existing constant ProposalError/finite code. Computing a
comparison is validation, not permission to return cleaned text or change a response.

This is a union of protections. Do not relax lexical diagnostic bans for negation,
interpret semantic intent, replace forbidden phrases, catch/re-infer, or widen allowed
URLs/markup/identifiers. All five existing `_text` callers retain hard 500/120 bounds.
Preserve error propagation so the existing inference capture attaches bounded known
usage and sanitized diagnostics before the CLI returns failure. No new diagnostic code,
artifact format, logging surface or provider/request payload retention is needed.

Review the characterization matrix against both shared helper and writer adapter.
For every model-accepted test string, the actual writer must return exactly that
string. Writer-only legacy compatibility examples may remain model-rejected.
Run the focused field/CLI/receipt controls before broadening to the full suite.

## T003 — Deliver explicit field-local producer guidance through all three prompts

Update the actual classifier, organizer and grouping Markdown prompts. Keep IDs
exclusively in their evidence arrays, with normal prose references in free text.
Classifier rationale, organizer top-level/each duplicate rationale, and grouping
summary/rationale all need the same compatible text contract. Do not rely on an
unrelated "do not diagnose" sentence to express the literal string prohibition.

Explicitly forbid the diagnostic phrases even in denials/disclaimers: describe
observed symptoms directly instead. Retain scheme/URL/link/mention/HTML restrictions
and forbid standalone square brackets/backslash plus formatting the writer rewrites
(backticks, asterisks, underscores and issue-style hash-number references). Scope
these restrictions to prose values, not JSON syntax or collected evidence IDs.

Encourage desired rationale lengths of at most 300 characters and summaries at most
80, while clearly retaining hard maxima of 500 and 120 respectively. Do not change
validation limits, JSON schemas, provider output settings or call budgets. Examples
must be neutral, compatible and physically single-line within each quoted scalar.

Use actual production request preparation or captured injected Messages payloads
to assert each updated prompt delivers the field rules and desired/hard lengths.
Do not test separate literal prompts or brittle whole-file snapshots. Normalize
whitespace only in test assertions where line wrapping is immaterial; do not hide
invalid quoted examples. Prove the prompts load through existing runtime packaging.
Mocks establish delivery/validation behavior, not guaranteed semantic model accuracy.

## T004 — Matching operator docs, full verification and review handoff

Update only the owned queue README, operator runbook and architecture narrative/JSON.
Document early rejection, union plus unchanged-render acceptance, literal phrase bans
even in disclaimers, all prose fields and desired versus hard lengths. Explain that
the writer/old receipts retain their original compatibility and no output repair or
retry was introduced. Keep private live payloads out of documentation and fixtures.

State the proven failure class without claiming earlier unrelated discarded outputs
had the same cause. Preserve the existing usage/privacy/artifact/authority boundaries
and all digest/group relationships/source guards. Root owns new immutable source pin,
hosted preview/apply/replay and conditional agent-bus-only activation. Wider rollout
remains held. No workflow change means no new runner-timing exception is introduced.

Use the existing `/tmp/queue-agents-test-venv` tools; do not install or upgrade them.
Run focused red-green controls, then all `tests/issue_queue` (394 baseline plus new
meaningful cases), Ruff and strict mypy with `--explicit-package-bases`. Run the
existing ambient-hosted-PR test variant specified by the orchestrator, preserving
normal fixture isolation rather than changing runtime auth to make tests pass.
Run `tooling/scripts/validate_docs.py`, strict architecture validation, generated
doc-standards `--check`, JSON parsing and `git diff --check` as existing tooling directs.

Return exact commands, counts and external red/green log paths, changed files,
compatibility observations and any unresolved limitation. Freeze source/docs for an
independent profile-loaded reviewer. Do not record your own verdict, transition lanes,
commit, push, run a real workflow or call a model; the orchestrator performs those
steps through the authoritative workflow and root owns external actions.

## Definition of Done and Reviewer Guidance

All FR-001–004 have non-vacuous production-path proof. Inspect shared guard extraction
against original `_plain` rather than assuming equivalent regexes; verify exact
rendering/spacing and old-receipt `www.` compatibility. Check every model prose field,
the unchanged hard bounds and original-string return. No forbidden diagnostic wording
can pass merely because it is negated. No generated output is silently rewritten.

Inspect actual prompt payloads and neutral same-fixture CLI/writer positives, bounded
failure artifacts, precise usage and public-output confidentiality. Confirm no frozen
surface changed and no new dependency/permission/call/retry was introduced. Significant
findings must be fixed within scope, then rerun only justified affected checks.
After local acceptance/consolidation, the mandatory whole-diff readonly Codex review
and canonical mission review remain orchestrator responsibilities, not optional gates.
