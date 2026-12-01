# Work Packages

## WP01 — Semantic classification and mode-budget primitives
Priority P1. Dependencies: none. Producer/policy primitives with direct production
callers. Independent test: actual classifier Messages payload receives trusted
definitions and evidence-first type/label rules; pure budget helper is used by
pre-inference target validation. No writer/collector/workflow changes in this WP.

T001 Add red policy/payload/classification-context controls (WP01)
T002 Implement optional trusted definitions and evidence-first type/label rules (WP01)
T003 Implement effective target helper and pre-inference guard; verify regressions (WP01)

Prompt: [WP01-classification-primitives.md](tasks/WP01-classification-primitives.md).

## WP02 — Bounded manual batches and reviewed effective actions
Priority P1. Depends on WP01. Integrates primitive into collector/rotation, adds
manual targets, read-only whole-batch writer preparation/digest/guard and workflow/docs.
Independent test: matching digest applies actual prepared effects; changed later or
pending effects refuse before every receipt/mutation. New-parent create/reuse and
cross-comparison own/external updates run through actual writer/CLI paths.

T004 Add red collection/manual-control/digest production-path tests (WP02)
T005 Integrate bounded manual selection and safe workflow/CLI inputs (WP02)
T006 Prepare whole batch, canonicalize/check effective actions, execute same rows safely (WP02)
T007 Synchronize operator/architecture docs and complete local checks (WP02)

Prompt: [WP02-reviewed-batches.md](tasks/WP02-reviewed-batches.md).

Two dependent WPs, single computed lane expected; no parallel writers. Explicit
disjoint source ownership. Orchestrator owns state, mission artifacts and commits;
workers never publish or run live calls. Parent owns separate public adapter and canaries.

Coverage: WP01 FR-001/002 and shared FR-003 primitive; WP02 FR-003–007 integration.
All NFRs/constraints/SCs mapped where relevant. Hosted tests are parent gates, not
claimed by offline checks or local acceptance.
