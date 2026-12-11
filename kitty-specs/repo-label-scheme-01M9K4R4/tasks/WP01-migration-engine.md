---
work_package_id: WP01
title: Label taxonomy and migration helper
dependencies: []
requirement_refs:
- C-001
- C-005
- C-007
- FR-001
- FR-002
- FR-003
- FR-004
- FR-005
- FR-006
- FR-015
- NFR-001
- NFR-002
- NFR-003
- SC-002
- SC-003
planning_base_branch: feat/repo-label-scheme
merge_target_branch: feat/repo-label-scheme
branch_strategy: Planning artifacts for this mission were generated on feat/repo-label-scheme. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/repo-label-scheme unless the human explicitly redirects the landing branch.
subtasks:
- T001
- T002
- T003
- T004
- T005
- T006
- T007
- T008
agent: claude
history: []
agent_profile: python-pedro
authoritative_surface: scripts/repo_labels/
create_intent:
- docs/design/architecture/data/label-taxonomy.json
- scripts/repo_labels/__init__.py
- scripts/repo_labels/taxonomy.py
- tests/repo_labels/__init__.py
- tests/repo_labels/test_taxonomy.py
- scripts/repo_labels/github.py
- scripts/repo_labels/migrate.py
- tests/repo_labels/fake_github.py
- tests/repo_labels/test_migrate.py
- tests/repo_labels/test_github.py
execution_mode: code_change
owned_files:
- docs/design/architecture/data/label-taxonomy.json
- scripts/repo_labels/__init__.py
- scripts/repo_labels/taxonomy.py
- tests/repo_labels/__init__.py
- tests/repo_labels/test_taxonomy.py
- scripts/repo_labels/github.py
- scripts/repo_labels/migrate.py
- tests/repo_labels/fake_github.py
- tests/repo_labels/test_migrate.py
- tests/repo_labels/test_github.py
role: implementer
tags: []
tracker_refs: []
---

# Work Package Prompt: WP01 — Label taxonomy and migration helper

## ⚡ Do This First: Load Agent Profile

Before reading anything else, load your assigned agent profile using the `/spk-charter-profile-load` skill (the profile named in this file's `agent_profile` frontmatter: `python-pedro`). Adopt its identity, governance scope and boundaries for the whole work package.

## Branch Strategy

- **Planning/base branch**: `feat/repo-label-scheme`
- **Final merge target**: `feat/repo-label-scheme`
- Execution worktrees are allocated per computed lane from `lanes.json`; `/spec-kitty.implement` provides the actual worktree and base branch. Never pick a base branch yourself.
- Implement command: `spec-kitty agent action implement WP01 --agent <name> --mission repo-label-scheme-01M9K4R4`
- No dependencies. WP02 depends on this WP (it reads the taxonomy file).

## Read first (authoritative design)

- `kitty-specs/repo-label-scheme-01M9K4R4/spec.md` — approved mapping table, FR/NFR/C, and the 2026-12-11 addendum.
- `kitty-specs/repo-label-scheme-01M9K4R4/plan.md` — rulings 1–8 and the post-plan review rulings 9–22 (these supersede anything earlier that conflicts).
- `kitty-specs/repo-label-scheme-01M9K4R4/data-model.md`, `contracts/label-migration-cli.md`, `research.md`, `occurrence_map.yaml`.

## Standing rules for this WP

- `.github/` edits are approved for this mission only where this WP owns the file (Decision 01M9K4S7CRCNYKJS917YYHQA1N).
- History is preserved (C-002): never edit `kitty-specs/**`, `docs/diagnostics/**`, `docs/research/**`, `docs/design/research/**`, `docs/design/coherence/decisions.jsonl`, `docs/design/architecture/baselines/**`, `docs/design/architecture/adr/**`, `docs/archive/**`, `scripts/openclaw/agents/tests/fixtures/*-pre-1143.txt`. In live JSON, `updated_by` / history strings are history: append to them, do not rewrite old label names inside them.
- No live GitHub writes from this WP. Nothing here creates, renames, deletes or applies a label on the real repository; the rollout is an operator step after merge.
- No secrets (C-007). Scoped `git add`/`spec-kitty safe-commit` of your own files only.
- Python invocations follow the repo convention `python3 -m scripts.<pkg>.<mod>`.
- Before handoff: `python3 -m pytest -q <your test files>` green, the full `python3 -m pytest -q -x` suite green, and `ruff check` on the changed `.py` files exit 0. Paste the commands and exit codes into the handoff note.

## Why two WPs (lead ruling, 2026-12-11)

The draft had six WPs with disjoint files. spec-kitty counts each as its own code lane, and more than one code lane settles the mission to `lanes_with_coord`, which carries several open defects on the installed build (spec-kitty-qa registry: #7916, #7747, #7759 and others). At most two WPs settle to `single_branch`. The draft's dependency chain was serial anyway, so nothing is lost. The six parts are kept as sections below, in order; finish and commit each part before the next.

## Part: Label taxonomy file and loader

#### Objective

Create the single source of truth for kg-automation's label scheme, `docs/design/architecture/data/label-taxonomy.json`, and a validated loader, `scripts/repo_labels/taxonomy.py`. The migration helper (next part), the issue-queue consistency test and the retired-label guard (both WP02) all read it (plan ruling 1).

#### Subtasks

##### T001 — Capture the current label set (read-only)

Run `gh label list --repo kentonium3/kg-automation --limit 200 --json name,color,description` (read-only) and keep the output as the starting point for colours and descriptions of the labels that stay. Do not commit the raw dump. 45 labels exist as of 2026-12-11.

##### T001 — Write `label-taxonomy.json`

Shape per `data-model.md` (`schema_version`, `last_updated`, `updated_by`, `repository`, `axes`, `labels`, `retired`, `historical_paths`). Content:

- **`labels`** — the complete live set after migration:
  - priority: `P0` (Critical: blocking active work), `P1` (current cycle), `P2` (backlog), `P3` (low priority / someday). Distinct colours, red→grey.
  - status: `status/needs-triage`, `status/needs-decision`, `status/blocked`, `status/deferred`, `status/in-progress`.
  - spec: `spec/brief`, `spec/pending`, `spec/ready` (keep the current `spec: *` colours/descriptions, adjusted to the new names).
  - closure: `wontfix`, `duplicate`.
  - area: every existing `area/*` label unchanged (do **not** add `area/escalation`).
  - tracking: `audit-pending-approval`, `audit-approve`, `audit-reject`, `audit-skip`, `doc-audit`, `ci-failing`, `spec-kitty`, `upstream-filed`, `upstream-pending-release`, `upstream-released`, `upstream-pr-submitted` — unchanged.
  - Descriptions ≤ 100 chars, plain language, say what the label means and (for status) when to remove it.
- **`retired`** — every old name from the spec's approved mapping table, with `to`, `type`, `rename`:
  - `P0-bug`→`["P0"]`,Bug; `P0-infra`→`["P0"]`,Task; `P1-bug`/`P2-bug`/`P3-bug`→Bug; `P1-feature`/`P2-feature`/`P3 - feature`→Feature; `P1-infra`/`P2-infra`→Task; `P1-debt`/`P2-debt`/`P3-debt`→Debt; `P1-rfc`/`P2-rfc`→RFC. All `rename: false`.
  - `P3-candidate`→`["status/needs-triage"]`, type null, `rename: false`; `status:triage`→`["status/needs-triage"]`, `rename: false` (two sources, one target — cannot rename in place).
  - `status:blocked`→`status/blocked`, `status:in-progress`→`status/in-progress`, `status:judgment-required`→`status/needs-decision`, `spec: brief|pending|ready`→`spec/brief|pending|ready`, `won't fix`→`wontfix`: all `rename: true`, type null.
- **`historical_paths`** — the C-002 list in this prompt's standing rules, as globs.
- **`guard_exempt_paths`** — `docs/design/architecture/data/label-taxonomy.json`, `scripts/repo_labels/**`, `tests/repo_labels/**` (plan ruling 20). Add the field to data-model's shape (WP01 owns the file's shape; note it in the handoff).

##### T002 — Loader `scripts/repo_labels/taxonomy.py`

- `load(path: Path | None = None) -> Taxonomy` (frozen dataclass): default path is the repo file resolved from the module location, not CWD.
- Validation (raise `TaxonomyError` with a precise message), per `data-model.md` § Rules:
  - every label has an `axis` in `axes`, a non-empty description ≤ 100 chars, a 6-hex colour;
  - priority axis is exactly `{P0,P1,P2,P3}`;
  - every `retired[*].to` is a live label; no retired name is live; `type` ∈ {null, Task, Bug, Feature, Documentation, Research, RFC, Debt};
  - `rename: true` only when `to` has one entry and no other retired label maps to the same target.
- Helpers used downstream: `retired_names()`, `rename_pairs() -> list[tuple[str,str]]`, `map_labels(labels: Iterable[str]) -> tuple[set[str] added, set[str] removed, set[str] implied_types]`, `is_historical(path)`, `is_guard_exempt(path)` (fnmatch-style globs with `**`).
- Standard library only.

##### T002 — Tests `tests/repo_labels/test_taxonomy.py`

- The real file loads and validates.
- Each validation rule has a failing fixture built by mutating a copy of the real file (prove each check can fail).
- `map_labels` cases: `{"P2-bug","area/tooling"}` → add `P2`, remove `P2-bug`, implies Bug; `{"P1-feature","P2-bug"}` (double priority) → both `P1`,`P2` added, both kinds implied; `{"P3-candidate","status:triage"}` → one `status/needs-triage`; unrelated labels untouched.
- `rename_pairs()` contains exactly the seven one-to-one renames.

#### Definition of Done

- File validates via the loader and via `python3 tooling/scripts/validate_architecture_data.py --strict` (generic JSON parse; it must not raise new findings).
- Tests green; ruff clean.
- `docs/INDEX.md` / portal pointers are WP02's job.

#### Reviewer guidance

Check the retired mapping against the spec table line by line, the `rename` flags (only seven `true`), and that no `area/escalation` appears.

## Part: Migration helper: create, rename, plan, apply, verify, delete

#### Objective

Build `python3 -m scripts.repo_labels.migrate` exactly as specified in `contracts/label-migration-cli.md` (revised 2026-12-11): `create-labels`, `rename-labels`, `plan`, `apply`, `verify`, `delete-retired`. It is the only tool that will touch the real repository's labels, and it is tested entirely against an in-memory fake. Covers FR-002–FR-006, NFR-001–NFR-003, C-001, C-007.

#### Subtasks

##### T003 — `scripts/repo_labels/github.py`: thin `gh api` client

- Shell out to `gh api` (`subprocess.run([...], check=False)`, args list, never `shell=True`); JSON in via `--input -`, JSON out parsed. Use `-i`/`--include` or `gh api` error output to read status and headers.
- Methods: `list_labels()`, `create_label(name,color,description)`, `update_label(name, new_name=None, color=None, description=None)`, `delete_label(name)`, `iter_issues()` (REST `/repos/{r}/issues?state=all&per_page=100`, exhaustive pagination via `--paginate` or Link headers; PRs identified by the `pull_request` key), `get_issue(n)` (labels + `type`), `patch_issue(n, labels, type=None)` (REST `PATCH /repos/{r}/issues/{n}` with `labels` (full set) and, only when given, `type` by name).
- Rate limiting (plan ruling 15): a `Pacer` enforcing `min_interval` (default 2.0 s) between **writes**; on 403/429 or secondary-limit messages, back off exponentially (base 30 s, cap 15 min) using `Retry-After` / `x-ratelimit-reset` when present and the exponential schedule when not; bounded retries (default 6) then raise `RateLimitExhausted`. Inject `sleep` and `clock` for tests.
- Never read, print or log a token. Do not pass `GH_TOKEN` around; rely on the caller's `gh` session.
- `tests/repo_labels/test_github.py`: command construction and backoff schedule with a fake runner (no network).

##### T003 — `tests/repo_labels/fake_github.py`

In-memory double with the same interface: repo labels (name, colour, description), issues and PRs (number, state, labels, type, is_pr), rename semantics (renaming a label renames it on every item; refuses if the target exists), and fault injection (fail the Nth write; return 429 once; make a write "uncertain" — applied server-side but raising). Fixtures should mirror real `gh api` shapes (take one real issue JSON with `gh api repos/kentonium3/kg-automation/issues/1201` read-only and trim it).

##### T004 — `create-labels` and `rename-labels`

- `create-labels`: create every taxonomy label that is absent and is not the target of a `rename: true` pair; update colour/description of present labels that differ. Never delete. Idempotent (second run: 0 changes).
- `rename-labels --log FILE`: for each rename pair: source present & target absent → rename (preserving colour/description, then apply taxonomy colour/description); source absent & target present → skip (already done); both present → refuse that pair, exit 1 at the end; neither → report. Log before/after metadata.

##### T005 — `plan --out FILE`

Read all labels and every issue/PR. For each item carrying any retired label (after renames — renamed labels are no longer retired names on items): compute `after.labels` = (labels − retired) ∪ mapped; `after.type` = `before.type` if set, else the single implied type if exactly one, else unchanged and a `conflicts` entry. PRs: never a type. Conflicts: two priorities (`priority_conflict`), multiple implied types (`type_ambiguous`), existing type disagreeing with implied (`type_disagrees`, keep existing — plan ruling 7). Write the plan JSON per `data-model.md` (sorted, deterministic) with totals and per-priority before/after counts (before: counted by old priority prefix per item; after: new P-label per item). Print a JSON summary; write nothing to GitHub.

##### T006 — `apply --plan FILE --log FILE [--min-interval S]`

Per item in plan order: write a `phase: intent` log line; re-read the item; current == `after` → `skipped/already`; current != `before` → `skipped/drift` (reported, never improvised); else one `patch_issue(after.labels, type=after.type if before.type is None and after.type else None)`; re-read to confirm; log `done` or `uncertain` (an exception after send → re-read; equals `after` → done, equals `before` → retry, else uncertain and stop). Resumable: rerun after a crash completes the rest; rerun after completion → 0 writes (FR-005). Stop cleanly on `RateLimitExhausted` with a resumable summary. Log lines never include tokens.

##### T007 — `verify` and `delete-retired`

- `verify --plan FILE --out FILE`: every plan item's current labels and type equal `after` (labels as a set; unrelated labels must be unchanged); also scan all items for any retired label. Write the verification record (`plan_digest` = SHA-256 of the plan file bytes). Exit 1 on any failure.
- `delete-retired --verified FILE --log FILE`: refuse unless the record `passed`, its `plan_digest` matches, and its `at` is later than the last `done` apply line in the log; re-scan and refuse if any item carries a retired label; then delete each retired label still present, logging name/colour/description.

##### T008 — `tests/repo_labels/test_migrate.py` (fake GitHub; no network)

Required scenarios: full happy path (create → rename → plan → apply → verify → delete) on a fixture repo of ~20 items including closed issues, PRs, double priority, typed and untyped issues, `P3-candidate`+`status:triage` on one item; dry run writes nothing (fake records zero writes); idempotent second apply (0 writes); crash mid-apply then resume; uncertain write resolved by re-read; drift skipped; 429 backoff without `Retry-After`; `delete-retired` refuses without verification / with stale verification / with a leftover retired label; NFR-001 per-priority counts equal before vs after; PRs never get a type; existing types never overwritten; no token-like string in any log line.

#### Definition of Done

All contract commands behave as specified; tests green; ruff clean; `python3 -m scripts.repo_labels.migrate --help` works from the repo root. Do **not** run any write command against the real repository (that is the post-merge operator rollout). A read-only `plan` against the real repo is allowed and encouraged as a smoke check; attach its summary (counts only) to the handoff note.

#### Reviewer guidance

Hunt for: any path where a retired label could be removed without its replacement and type in the same write; non-exhaustive pagination; tokens in logs; `apply` recomputing instead of consuming the saved plan.
