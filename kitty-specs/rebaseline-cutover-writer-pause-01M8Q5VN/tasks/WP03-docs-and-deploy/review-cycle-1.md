---
affected_files: []
cycle_number: 1
mission_slug: rebaseline-cutover-writer-pause-01M8Q5VN
reproduction_command:
reviewed_at: '2026-11-30T23:19:40Z'
reviewer_agent: claude:claude-fable-5-2:reviewer-renata
wp_id: WP03
---

# WP03 review — changes requested (cycle 1)

Reviewer: reviewer-renata on Claude Fable 5.2 (`claude-fable-5-2`), 2026-11-30.
Implementer: python-pedro on Claude Opus 5.5. Reviewed commit `8d09e54d6`
against contract `rebaseline-lifecycle-v2-delta.md` revision 3.

One blocking finding. Everything else passes; the fix is two lines of runbook
text.

## Blocking

### B1 — the go list still pre-authorizes a baseline reset, now only in the suspicious case

`docs/runbooks/vikunja-release-cutover.md`, go list (lines 48-49):

> the history-record PR merge and, only if the automatic rebaseline did not
> complete (section 7), the security-baseline reset.

This bullet sits under "the Claude session runs them without asking again".
After this mission, the automatic rebaseline fails to complete after writers
resume in exactly one situation: drift outside the expected set is still
there, or the rebaseline failed. That is the case
`security-baseline-ops.md` answers with "Do not auto-reset; investigate", and
the case spec.md line 18 names as destroying drift evidence. The manual reset
deletes all 15 baselines, so it also hides any unrelated drift.

So the edit narrows a standing authorization to the one case where it must
not be standing. Section 7 says "investigate", but the go list still lets the
session finish that investigation with a reset, with no decision from Kent.

Requested change:

- Remove the security-baseline reset from the pre-authorized go list.
- Add it to the "These stay with Kent under the go" list, for example:
  "**Baseline reset:** any manual security-baseline reset. After #1164 a
  cutover needs none; if the automatic rebaseline does not complete once
  writers resume, the session investigates and reports, and Kent decides."
- In section 7, end the long-acceptance paragraph with the same rule: if the
  next tick does not log `completed`, stop, do not reset, report to Kent.

## Non-blocking (fix if you touch the files)

- **N1** `data-flows.md`: "and only then clears the token". The contract and
  the engine delete the token on `completed` / `cleared_clean` / `failed`, and
  keep it (clearing only `awaiting_stamp`) on `unexpected_drift`. Say
  "deletes the token, or clears its `awaiting_stamp` when the token survives".
- **N2** `test_runs_by_file_path_from_any_cwd` runs only `--dry-run`, which
  never imports the engine, so the `sys.path` bootstrap is not exercised by
  path. I ran `--apply` by path from an empty cwd with `PYTHONPATH` unset: exit
  0. Add that as a subprocess case (state dir absent gives 0 records).
- **N3** Vikunja section 7 says the in-window outcome is `completed`. That
  holds when ACTIVATE has expected drift to rebaseline; with none it is
  `cleared_clean`. "`completed` (or `cleared_clean`)" would be exact.

## Verified, no change needed

- `security-baseline-ops.md` matches rev 3 on every point checked: 15 minutes
  from the first unexpected observation, one episode never restarted, closed
  only by a clean audit, fail-closed on inconclusive after the window, pinned
  for the token's life, deferred durable stamp, `held_then_cleared`, alert
  means persisted at least 15 minutes, "do not auto-reset; investigate" kept.
- Long-acceptance path (alert, then `completed` after resume, record keeps the
  `unexpected_drift` stamp) matches the WP01 engine: `unexpected_drift`
  finalizes with `delete_token=False`.
- Verify entrypoint: read-only (`pending_stamp()` only reads), index mode
  `100755`, uses the engine's real `records` shape, tests fail on each missing
  or wrong export.
- Manifest validates against `manifest-v1.schema.json`, has no numeric prefix,
  and the no-`expected_baselines` reasoning is right: felix-deployer `*.py` is
  on no surface with baselines (`systemd-user-units` covers only its
  `*.service` / `*.timer`; `deploy-pipeline` has `affected_baselines: []`).
- `validate_docs`: OK. `validate_architecture_data`: OK, 0 findings.
