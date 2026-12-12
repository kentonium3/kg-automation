# Research: Spec-kitty bug reporting as a user

All findings measured 2026-12-11 unless stated.

## R1 — Source revision

- **Decision**: copy from spec-kitty-qa `origin/main` after a read-only `git fetch`, reading files
  with `git show origin/main:<path>`. Record the commit in each copy. The #7993 registry row comes
  from local commit `68bad769` on branch `registry/upgrade-dryrun-plan-count`.
- **Rationale**: the local checkout is on that branch, 1 ahead and 5 behind `origin/main`. Its
  working copies of the upgrade runbook and registry are stale (origin/main has v1.13 of the
  upgrade runbook and newer registry rows). Only the #7993 row is local-only
  (`git show origin/main:docs/spec-kitty-issues.md | grep -c 7993` → 0; on HEAD → 1; no PR exists).
- **Alternatives**: copy the working tree (stale); pull/switch the checkout (violates C-001).

## R2 — What an outside reporter can set upstream (FR-005)

- **Measured**: `gh api repos/spec-kitty/spec-kitty --jq .permissions` → `maintain, push, triage,
  pull` true, `admin` false. Same on spec-kitty-open-packs. Upstream's
  `.github/ISSUE_TEMPLATE/bug_report.md` sets `title: "[bug] "` and `type: "Bug"`, with sections
  What happened / What you expected / Steps to reproduce / Environment / Logs. Upstream
  `docs/development/contributing.md` tells outside filers to use the bug/enhancement/idea
  templates; "a maintainer will triage it". Upstream's issue lifecycle (`status:triage` →
  `status:ready` …) is applied by maintainers (`manage-issue-tracker.md`, audience
  internal/maintainer).
- **Decision**: a user-voice report uses upstream's bug template shape and issue type Bug, and
  applies **no** labels, priority, milestone or status — even though Kent's account currently
  retains maintain/triage. Triage is the maintainers' job. The runbook records the measurement,
  the posture, and that a lone outside contributor's label arguments would be dropped anyway.
- **Rationale**: "report as a user" (Kent, 2026-12-11). Using retained team rights would be acting
  as the team.
- **Alternatives**: keep applying `status:triage` because the account still can — rejected; it is
  the team mechanism being retired. Measure by filing a test issue — rejected; pollutes the
  upstream queue.

**Amended 2026-12-11 (plan ruling 5):** the measurement above is of Kent's account, which an
outside contributor would not have. GitHub drops `--label`/type arguments from users without
triage, and upstream's template applies type Bug only through the web form. The posture is
therefore: template title prefix and sections; **no** type, labels, priority, milestone or status
set by CLI/API; classification left to upstream.

## R3 — Layout in kg-automation

- **Decision**: runbooks → `docs/runbooks/` (two replace existing pointer stubs of the same name;
  two are new). Registry → `docs/diagnostics/spec-kitty-issues.md`. Templates →
  `docs/diagnostics/` replacing the same-named pointer stubs; the older combined
  `spec-kitty-bug-report-template.md` (a pointer, deprecated 2026-05-28) is removed and its INDEX
  entry dropped.
- **Rationale**: `docs/diagnostics/` is the repo's "active troubleshooting" directory and already
  holds the template stubs and the spec-kitty workflow journal; reusing the stub filenames keeps
  existing inbound links valid. kg-automation has no `docs/templates/`.
- **Alternatives**: mirror spec-kitty-qa's `docs/templates/` + `docs/spec-kitty-issues.md` layout —
  rejected; creates a new top-level docs directory and leaves the stubs as duplicates.

## R4 — Gates the copies must pass

- `tooling/scripts/validate_docs.py` (pre-commit and Docs CI): frontmatter requires `title`,
  `doc_type`, `status`, with values from `docs/design/standards/allowed-values.json`. Source
  frontmatter uses spec-kitty-qa's schema and must be converted.
- `tooling/scripts/check_doc_links.py` (run by pytest, not Docs CI): every relative link must
  resolve. It skips `docs/archive/`, `kitty-specs/`, skills and the autonomous-run guard.
- Relative links in the sources that need rewriting: `../spec-kitty-issues.md`, `../templates`,
  `../runbooks/*` (from templates), `qa-verdict-writer.md` and `cli-qa.md` (QA-only, removed),
  `runbooks/*` (from the registry).

## R5 — References in kg-automation (occurrence survey)

`git grep -n spec-kitty-qa` outside `kitty-specs/` and `docs/handoff/` hits 37 files. Classified:

- **Live procedure pointers (repoint)**: `.agents/rules/cross-repo-standing-rules.md` (10),
  `.github/ISSUE_TEMPLATE/config.yml` (2), `docs/INDEX.md` (5; one line is a work-hat runbook
  description and stays), `docs/runbooks/spec-kitty-bug-reporting.md` (stub),
  `docs/runbooks/spec-kitty-workflow-fault-protocol.md` (stub),
  `docs/runbooks/spec-kitty-per-repo-upgrade.md` (1),
  `docs/diagnostics/spec-kitty-workflow-journal.md` (1), the three `docs/diagnostics/` template stubs.
- **Historical (C-002, untouched)**: QA-pipeline decommission (`scripts/decommission/**`,
  `docs/runbooks/qa-pipeline-decommission.md`, `deploys/applied/0030-…`), architecture inventory
  (`docs/design/architecture/**`), `docs/runbooks/teamspace-saas-local-qa-setup.md`,
  `docs/runbooks/office4-work-hat-environment.md`, `tooling/scripts/check_doc_links.py`, and all of
  `.agents/autonomous-run-guard/**` (byte-identical intake; `OURS` constant is wired only in the
  work-hat settings).
- **Outside the repo (FR-009)**: `~/.claude/CLAUDE.md` lines 390–391 (work-account section) name
  spec-kitty-qa runbook/template paths. Cross-machine rollout → agent-bus lead. Agent memory files
  that name spec-kitty-qa paths are updated by the session after merge.

## R6 — Registry going forward

- **Decision**: after merge the kg-automation registry is where new rows go; the standing rules
  say so. The spec-kitty-qa registry is left as it was (C-001) and will drift; each copy's
  provenance note names the source commit so the divergence point is visible.
