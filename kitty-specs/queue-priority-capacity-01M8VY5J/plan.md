# Implementation Plan: Preserve existing priority catalogs

**Branch**: kitty/mission-queue-priority-capacity-01M8VY5J | **Date**: 2026-12-02 | **Spec**: spec.md

## Summary and Engineering Alignment

Raise the existing trusted-policy priority-label cardinality check from ten to
twenty. Preserve the current public validate_policy entry point, catalog contents,
copy semantics, all other validation and downstream ownership behavior. The
operator already confirmed practical enrollment without label migrations or
additional hardening. One production line and focused tests are sufficient.

## Technical Context

**Language/Version**: Python 3.12+ supported by the existing runtime.
**Primary Dependencies**: Python standard library; existing pytest test tooling.
**Storage**: No storage change.
**Testing**: Production validate_policy calls with actual sixteen-label catalog,
twenty-label acceptance, twenty-one-label refusal and malformed-description refusal.
**Target Platform**: Existing local and GitHub-hosted runtime.
**Project Type**: Existing Python scripts library.
**Performance Goals**: Preserve fixed bounded catalog processing; no new network or model work.
**Constraints**: No auth, workflow, CLI, schema, writer, model, label or retry changes.
**Scale/Scope**: One integer threshold and one cohesive test fixture.

## Charter Check

- Separation of concerns/locality: deterministic trusted-policy validation stays in policy.py.
- Test-first: show the real sixteen-label and twenty-label cases red before the one-line fix.
- Non-vacuity: a twenty-label positive and twenty-one-label refusal use the same fixture; malformed descriptions are refused on the valid sixteen-label fixture.
- Minimality: no new abstraction, configuration field, dependency, rendering or normalization.
- Human priority preservation: retain every configured priority name unchanged; this mission does not alter the writer.
- Documentation sync: no source document states ten as the limit; spec and research record the bounded capacity and source-only change.
- Tier 3 code change, no audited host surface. Rebaseline not required.
- No supply-chain decision, production deployment, external write or live credential acquisition.

## Project Structure and Change Surface

- scripts/issue_queue/policy.py: replace the sole priority cardinality comparison ten with twenty.
- tests/issue_queue/test_policy.py: small shared fixture built from the current sixteen public priority names and descriptions, plus focused positive/refusal tests.
- Existing tests remain the regression checks for all other policy behavior.
- Mission artifacts record design, TDD evidence and review; no architecture mirror or new runtime component.

## Verification and Delivery

1. Add the focused tests under the canonically claimed work package.
2. Run them against the old bound; capture the two valid catalog cases failing.
3. Change the single threshold; verify actual sixteen and boundary twenty accepted without mutation, twenty-one refused, malformed descriptions refused.
4. Run the full existing issue_queue suite once, Ruff, strict mypy and required documentation checks.
5. Obtain native independent work-package review; accept and consolidate canonically.
6. Run the required read-only Codex review on the consolidated complete mission diff and close out the canonical mission review/retrospective.
7. Parent publishes after CI and combines this with the existing repository enrollment canaries. No live verification is claimed here; enrollment is parent-owned.

## Risks and Alternatives

Excluding six legacy priority labels would hide human priorities from downstream
ownership detection; renaming them violates the operator's existing-scheme rule.
An unlimited or policy-configurable maximum is unnecessary. Twenty gives the
verified sixteen-entry scheme a small fixed margin without changing schema.

## Implementation Concern Map

### IC-01 — Bounded priority catalog acceptance

- **Purpose**: Admit the existing complete catalog and preserve bounded refusals.
- **Relevant requirements**: FR-001, FR-002.
- **Affected surfaces**: policy.py and test_policy.py only.
- **Sequencing/depends-on**: none.
- **Risks**: Accidental fixture/catalog mutation or changing a validation rule other than cardinality.
