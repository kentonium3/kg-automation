---
tags: [issue-queue, automation]
---
# REASONS Canvas: Shared issue queue administration

## Requirements
The approved administrative scope is FR-001 through FR-010 in spec.md: native issue types and nonpriority labels, priorities and duplicate links, and neutral symptom grouping. C-001 through C-005 define authority and delivery boundaries. The user authorized the two-agent plan, isolated shared clone/feature PR and one private pilot; subsequent steering favors Anthropic identity federation.

## Entities
RepositoryPolicy, IssueSnapshot, Proposal, Receipt and SymptomParent are defined in data-model.md. Configuration and provider IDs are trusted deployment data; issue bodies, comments and proposals are untrusted evidence. A native type represents work type; labels represent area/status/priority. A symptom relationship does not assert root cause.

## Approach
Use two bounded structured prompts and deterministic collection/writing instead of a general coding-agent runtime. Direct HTTP permits inference through short-lived GitHub-to-Anthropic federation without static credentials or an SDK dependency. See plan.md and research.md for chosen boundaries, official API evidence and independent review dispositions.

## Structure
The scripts/issue_queue package separates policy/snapshot/GitHub collection, model/proposal judgment, and writer reconciliation. The final CLI and reusable workflow wire those public interfaces. Tests live in tests/issue_queue. Private enrollment artifacts stay in the private pilot. Four WPs have disjoint ownership in tasks.md; no independent worker edits another WP's files.

## Operations
WP01 establishes strict trusted policy and complete bounded snapshots. WP02 runs classifier then organizer explicitly, or organizer grouping mode, with hard budgets and strict output validation. WP03 refreshes live state, authenticates pending intents, applies permitted operations and reads back results. WP04 integrates hosted collect/infer/apply jobs and operational discovery. Orchestrated follow-through publishes reviewed shared code, privately enrolls one repo, contains inherited workflows, previews, applies a bounded canary, reads back and verifies replay and hosted wiring. Workflow commands own claims, reviews, event logs, worktrees and consolidation.

## Norms
Test first at public interfaces. Pair refusals with same-fixture positive controls and verify production-path wiring. Each run is bounded to 15 minutes, configured issue/call/context/output budgets and zero inference on empty work. Logs expose aggregate status and usage, never secrets/private bodies/model text. Preserve exact evidence of tooling failures; use supported commands, never manual workflow-state repair. Independent post-plan and consolidated pre-main reviews are required.

## Safeguards
No code execution from issue text, root cause research, repair, closure, assignment, cross-repo migration or broader enrollment. Human priority changes are sticky, including removal/re-add, established from complete actor history. Preserve protected/unmanaged metadata and existing parent ownership. Classifier removes only configured triage after successful readback. Pending authenticated intents precede mutations; uncertain outcomes stop for reconciliation. Parent creation is reserved/discovered before retry. Federation inference has id-token authority only, no repository write credential; writer has no provider authority. Trust exact enrolled repository/main/reusable SHA and the explicitly selected nonadministrative workspace scope. Hosted traceability uses authenticated bot/repository/revision/run ID under the narrow charter amendment; office2 identity policy remains for office2 execution.

## Deviations
The live Console exposes only workspace:developer/org:admin; user confirmed workspace:developer for the single dedicated pilot workspace and600second tokens. This explicitly documented nonadministrative scope supersedes earlier inference-only UI instructions. No org:admin authority is permitted.

Other approved changes are the documented user-steered switch from a static API-key prerequisite to workload identity federation and the corresponding narrow hosted actor traceability amendment. Independent review corrections are integrated in plan.md and research.md.
