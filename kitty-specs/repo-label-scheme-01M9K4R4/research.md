# Research: repo-label-scheme-01M9K4R4

Measured 2026-12-11 unless stated.

## R1. Kind already lives in native issue types

- Decision: drop kind from labels; use issue types (Task, Bug, Feature, Documentation, Research, RFC, Debt).
- Evidence: `repository.issueTypes` lists those seven; 142 of 147 open issues already carry one (Bug 43, Debt 13, Documentation 3, Feature 54, RFC 13, Research 16, none 5). The issue-queue automation already classifies type (`.github/issue-queue.json` `types`).
- Alternatives: `kind/*` labels (rejected: duplicates a native field); GitHub default `bug`/`enhancement` labels (rejected: same).

## R2. Old-kind to type for the backfill

- Decision: bug → Bug, feature → Feature, infra → Task, debt → Debt, rfc → RFC; candidate implies nothing. Only untyped issues are written.
- Rationale: infra work has no dedicated type; Task is the type for "planned work that is neither a bug nor a feature" (vikunja-harness defines it the same way) and `area/infrastructure` keeps the infra signal.

## R3. Setting issue types from scripts

- `gh` 2.100 (office4) has `gh issue create --type` and `gh issue edit --type`. `gh` 2.45 on office2 does not.
- REST `PATCH /repos/{owner}/{repo}/issues/{n}` with `type=<name>` works on any `gh` through `gh api`.
- Decision: the migration helper uses `gh api` (version-independent). Felix filers on office2 that already know the kind (`felix-file-issue.py --type`) set the type with one `gh api` PATCH after creation; other filers rely on the issue-queue automation, which classifies type when an issue is opened.

## R4. Issue-queue automation constraints

- `snapshot._catalog` raises `Configured labels or issue types are unavailable` when any label in the config's `labels` catalog is missing from the repository. So new labels must exist before the config change reaches `main`, and old labels must not be deleted while the config still names them.
- `policy.validate_policy` requires `priority_labels`, `classifier_labels`, `triage_label` and `hold_label` to be disjoint and all inside `labels`. The new values: priority `P0`–`P3`; triage `status/needs-triage`; hold `status/blocked`; classifier labels unchanged (`area/*`, `spec-kitty`).
- The workflow calls the reusable runtime pinned at `29eff88db`; that runtime reads the config from the checkout, and the schema is unchanged, so no runtime change is needed.
- The queue triggers on `opened`, `edited`, `reopened` and a daily schedule, not on `labeled`, so the bulk migration does not trigger it.

## R5. Bulk label events

- Each label added fires an `issues.labeled` event. Spec Lifecycle Labels runs on every labeled event whose label starts with `P` (priority-field-sync) and on the promotion list. About 1,400 events would mean about 1,400 runs and possible spec-label changes on closed issues.
- Decision (Kent, Decision 01M9K570ZBXZMQJM4D4WRYBPYV): disable the workflow for the live window and re-enable after; also skip closed issues permanently.

## R6. Spec promotion without kind labels

- Today: promotion fires on `P1-feature`, `P2-feature`, `P1-infra`, `P2-infra`, skipping issues carrying `P1-rfc`, `P2-bug`, `P2-debt`, `P3-candidate`.
- Decision: fire on `P1`/`P2` when the issue type is Feature or Task. The webhook `issues` payload includes `issue.type` (an object with `name`) on repositories with issue types; the script falls back to a GraphQL `issue { issueType { name } }` lookup when the field is absent. Untyped issues are skipped (no kind signal, conservative).

## R7. Roadmap Priority field

- The Felix Roadmap project's Priority single-select has options P1, P2, P3 and none (IDs in `spec-lifecycle.yml`).
- Decision: map `P0` to the P1 option; read plain `P0`–`P3`. Adding a P0 option is out of scope.

## R8. Migration scale and rate limits

- About 1,250 issues and pull requests carry a label to migrate (label usage counts, open/closed, 2026-12-11). Each needs about 2–4 calls (add labels, optionally set type, remove old labels): about 4,000 calls.
- REST core limit is 5,000 per hour for the authenticated user (4,984 remaining at measurement). Secondary limits apply to bursts of writes.
- Decision: the helper paces writes (default one write per 0.5 s), honours `Retry-After` and `x-ratelimit-reset`, and is resumable (idempotent), so a long or interrupted run finishes without loss. Expected duration about 35–50 minutes.

## R9. Historical mentions

- 404 mentions of retired names across 80 files outside `kitty-specs/` and `.kittify/`. Historical sets (diagnostics, research, coherence log, baselines, ADRs, frozen pre-#1143 fixtures) keep their names (C-002); `occurrence_map.yaml` lists them, and the guard's allowlist is the same list, held in `label-taxonomy.json`.
- Some live JSON (`service-inventory.json`, `data-flows.json`, `signal-to-doc-map.json`) mentions labels both in behaviour descriptions (rename) and in `updated_by` history strings (keep): manual review per occurrence.

## R10. `area/escalation`

- `scripts/escalation/hard_fail.py` applies `area/escalation`, which has never existed (label list, 2026-12-11). `gh issue create --label` with a missing label fails, so hard-fail issue filing would fail at that step; the implementer confirms the actual behaviour from the code and tests.
- Decision: use `area/task-intel` (its description covers the escalation engine). The implementer confirms the current failure mode from the code and records it.

## R11. Post-plan review corrections (Codex, 2026-12-11)

- **R6 corrected:** `issue.type` is not declared in the published webhook issue schema; treat it as absent. The workflow fetches labels, state and type by GraphQL on every run.
- **R8 corrected:** GitHub's secondary limits cap content-creating requests at 80 per minute (and lower hourly caps on some endpoints), and secondary throttling may omit `Retry-After`. Default pacing is now one write per 2 s, with exponential backoff, and one `PATCH` per item (labels and type together), about 1,250 writes; expect 1–2 hours.
- **R3 extended:** the issue queue writes types with the Actions `GITHUB_TOKEN` (`issue-queue-reusable.yml`), and writes made with that token do not trigger other workflows, so a type set by the queue never re-runs spec promotion. Hence the reconcile job (plan ruling 16).
- **R4 extended:** the queue's hold and ownership logic reads `hold_label` and `priority_labels` (`scripts/issue_queue/writer.py`, `model.py`), so it is paused for the window (plan ruling 9). Its `types` list lacks `Task`; added (ruling 17).
- **New, in-place rename:** GitHub label rename (`PATCH /labels/{name}` with `new_name`) moves every issue's label in one call. Used for the one-to-one status, spec and closure labels (ruling 22).
