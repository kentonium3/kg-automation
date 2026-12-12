# Quickstart: verifying the mission

Run from the kg-automation root on the feature branch.

## 1. Copies exist with provenance (FR-001, FR-002, C-003)

```bash
for f in docs/runbooks/spec-kitty-{bug-reporting,workflow-fault-protocol,upgrade,implementations}.md docs/diagnostics/spec-kitty-{issues,bug-report-external-template,upstream-comment-template}.md; do grep -q 'spec-kitty/spec-kitty-qa' "$f" && grep -qE 'commit `?[0-9a-f]{7,}' "$f" && echo "ok $f" || echo "MISSING $f"; done
test ! -e docs/diagnostics/spec-kitty-bug-report-template.md && echo "combined template removed"
```

## 2. No company-QA requirements (NFR-003, SC-002)

```bash
grep -nE 'from:qa|status:triage|qa:failed' docs/runbooks/spec-kitty-*.md docs/diagnostics/spec-kitty-{issues,bug-report-external-template,upstream-comment-template}.md
```

Every hit must be inside a passage explicitly framed as history. Zero hits is the expected result.

## 3. User rules survive (FR-004)

```bash
for p in 'closed' 'dedup|duplicate' '@mention' 'provenance|SHA' 'verif'; do grep -qiE "$p" docs/runbooks/spec-kitty-bug-reporting.md && echo "ok $p" || echo "MISSING $p"; done
```

## 4. Registry complete (FR-007, NFR-002; plan ruling 4)

Row-for-row comparison, not a count. The WP that copies the registry commits the checker as
`kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/checks/registry_rows.py`. It:

- reads the source registry from `git -C ~/repos/spec-kitty-qa show 0edd8a27:docs/spec-kitty-issues.md`
  and the #7993 row from `68bad769`;
- parses every data row (not header or separator) of every markdown table in source and copy;
- applies only the link rewrites listed in the copy's provenance note;
- exits non-zero unless copy rows == source rows + exactly the #7993 row.

```bash
python3 kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/checks/registry_rows.py
```

## 5. No live pointers into spec-kitty-qa (FR-008, SC-001)

```bash
git grep -n 'spec-kitty-qa/docs\|spec-kitty-qa/blob' -- ':!kitty-specs' ':!docs/handoff' ':!docs/design/architecture' ':!scripts/decommission' ':!deploys' ':!.agents/autonomous-run-guard' ':!docs/runbooks/qa-pipeline-decommission.md' ':!docs/runbooks/teamspace-saas-local-qa-setup.md' ':!docs/runbooks/office4-work-hat-environment.md'
```

Remaining hits are allowed only in the copies' provenance notes.

## 6. Gates (NFR-001, SC-003)

Stage new files first: the link gate only sees tracked files.

```bash
git add -N docs/runbooks/spec-kitty-*.md docs/diagnostics/spec-kitty-*.md
python3 tooling/scripts/build_runbook_filter.py --write
python3 tooling/scripts/validate_docs.py
python3 tooling/scripts/check_doc_links.py
python3 -m pytest -q
```

## 6b. Fragment audit (plan ruling 7)

The link gate ignores `#fragments`. The WP that finishes the repoint commits
`kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/checks/fragments.py`, which checks every
`](path#frag)` and `](#frag)` link in the copies and in every file linking to them against
GitHub-style heading slugs in the target, and exits non-zero on any miss.

```bash
python3 kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/checks/fragments.py
```

## 7. spec-kitty-qa untouched (C-001, SC-004)

```bash
git -C ~/repos/spec-kitty-qa status --short --branch
git -C ~/repos/spec-kitty-qa log -1 --format=%h   # still 68bad769 on registry/upgrade-dryrun-plan-count
gh pr list --repo spec-kitty/spec-kitty-qa --author @me --state all --search "created:>=2026-12-11"
```
