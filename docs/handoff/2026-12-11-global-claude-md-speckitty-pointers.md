---
title: 'Handoff: repoint ~/.claude/CLAUDE.md spec-kitty procedure pointers to kg-automation'
doc_type: note
audience: agents_and_humans
status: active
last_updated: '2026-12-11'
---

# Handoff — global CLAUDE.md spec-kitty procedure pointers

**For:** the agent-bus lead (cross-machine rollout of `~/.claude/CLAUDE.md`, which lives in dotfiles and is read by both Claude accounts on every machine).
**Why:** kg-automation#1216. Kent now files spec-kitty reports as an outside user, so the bug-reporting procedure, fault protocol, upgrade runbook, templates and registry were copied from spec-kitty-qa into kg-automation (mission `speckitty-user-reporting-runbooks-01M9M0YM`). The spec-kitty-qa originals remain unchanged. `.agents/rules/cross-repo-standing-rules.md` (imported into the global file) was repointed in the same mission. This mission did not edit `~/.claude/CLAUDE.md` (constraint C-004).

## Current text (`~/.claude/CLAUDE.md` lines 390-391, work-account section, as of 2026-12-11)

```text
Issue-reporting doctrine and templates for work repos live in
`~/repos/spec-kitty-qa/docs/runbooks/` and `~/repos/spec-kitty-qa/docs/templates/`
(imported copies; the internal tracker there is `spec-kitty/spec-kitty-qa`).
```

(The sentence starts on line 389; lines 390-391 are the two lines naming the spec-kitty-qa paths.)

## Proposed replacement

```text
Issue-reporting doctrine, templates and the workaround registry live in
`~/repos/kg-automation/docs/runbooks/spec-kitty-*.md` and
`~/repos/kg-automation/docs/diagnostics/spec-kitty-*.md` (copied from spec-kitty-qa 2026-12-11,
kg-automation#1216; reports are filed as an outside user of the open-source project).
```

The sentence sits in the "Upstream Spec-Kitty Source Contribution (WORK ACCOUNT ONLY)" section; the lead should decide whether the work-hat framing still applies. The same global file also says Kent files as a customer in the "Which account is running" section; no path change is needed there.

## Agent-memory files that name spec-kitty-qa procedure paths

Found with `grep -rl 'spec-kitty-qa/docs' ~/.claude/projects/*/memory/` on 2026-12-11. Update after the mission merges.

- `~/.claude/projects/-home-kgale--config-Claude-scratch-workspaces-4aeb4b21-209d-48cc-8159-8b0b019200b3-dbb24b38-baaa-4d03-824b-77845db1ccc5-scratch-2026-10-21-ed2c9d/memory/feedback-spec-kitty-reporting-single-track.md`
- `~/.claude/projects/-home-kgale-repos-kg-automation/memory/project_autonomous_run_20260827.md`
- `~/.claude/projects/-home-kgale-repos-kg-automation/memory/project_962_speckitty_326_customer_upgrade.md`
- `~/.claude/projects/-home-kgale-repos-kg-automation/memory/reference_speckitty_version_history.md`
- `~/.claude/projects/-home-kgale-repos-kg-automation/memory/reference_uv_provenance_and_tty_probe.md`
- `~/.claude/projects/-home-kgale-repos-local-agent-bus/memory/project-docs-reorg-decisions.md`
- `~/.claude/projects/-home-kgale-repos-vikunja-harness/memory/project_spec_kitty_bug_reporting_canonical.md`
- `~/.claude/projects/-home-kgale-repos-vikunja-harness/memory/feedback_upstream_bug_reporting_protocol.md`
- `~/.claude/projects/-home-kgale-src-local-agent-bus-w2/memory/spike-spec-kitty-fault-ledger.md`

Some of these are historical records and should stay as written; the lead decides which are live pointers (likely the vikunja-harness pair and the kg-automation `MEMORY.md` index lines that name "retired pointers").

## Verification record (WP02 T013)

Run from the repo root on 2026-12-11 after the WP02 edits (exit codes shown).

| Check | Command | Result |
|---|---|---|
| Quickstart 1 | copies carry provenance (loop) and combined template removed | exit 0, all 7 ok |
| Quickstart 2 | `grep -nE 'from:qa\|status:triage\|qa:failed'` over copies | exit 1, zero hits |
| Quickstart 3 | user-rule greps on the bug-reporting runbook | exit 0, 5 of 5 ok |
| Quickstart 4 | `python3 kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/checks/registry_rows.py` | exit 0, source 86 + 1 = 87, copy 87, MATCH |
| Quickstart 5 | `git grep` for `spec-kitty-qa/docs` and `spec-kitty-qa/blob` outside the excepted paths | two hits, both in `docs/runbooks/spec-kitty-upgrade.md` (links to a pinned-SHA evidence record that was not copied) |
| Quickstart 6 | `build_runbook_filter.py --write` | exit 0, up to date |
| Quickstart 6 | `validate_docs.py` | exit 0, OK |
| Quickstart 6 | `check_doc_links.py` | exit 0, 0 broken |
| Quickstart 6 | `python3 -m pytest -q` | exit 0, 13270 passed, 55 skipped, 1 xfailed |
| Quickstart 6b | `python3 kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/checks/fragments.py` | exit 0 |
| Quickstart 7 | spec-kitty-qa `status`, `log -1`, `gh pr list` | still 68bad769 on registry/upgrade-dryrun-plan-count; no PRs |
