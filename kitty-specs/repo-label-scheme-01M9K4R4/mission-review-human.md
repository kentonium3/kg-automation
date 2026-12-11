# Mission Review: repo-label-scheme-01M9K4R4

**Reviewer model**: Claude Sonnet 5.5 (claude-sonnet-5-5), independent of the implementer (Claude Opus 5.5); per-WP reviews were by Codex (OpenAI).
**Date**: 2026-12-11
**Baseline**: e360539e2 | **Merged**: 6dd8fb9bb | **Branch reviewed**: feat/repo-label-scheme (HEAD c5a6cb1f4)
**WPs**: WP01 (migration engine), WP02 (consumers, docs, guard), both `done`; each had 2 review cycles; 1 forced transition on WP01 (force_count 1).
**Scope note**: READ-ONLY review. I did not run `spec-kitty review`. The skill's Gates 1-3 (spec-kitty `tests/contract`, `tests/architectural`, cross-repo E2E) belong to the spec-kitty source repo and do not apply to kg-automation. Gate 4 (issue matrix) is assessed by hand below.
**Evidence run**: `pytest tests/repo_labels` gave 132 passed. A wider run over doc_audit, escalation, issue_queue, security, openclaw/agents/main and repo_labels gave 1959 passed, 2 skipped. My own scan of tracked files for retired label tokens, outside the historical and guard-exempt globs, found 0 hits.

## Verdict: READY-WITH-FIXES (no CRITICAL or HIGH findings)

The merged code matches the spec. The live relabel is correctly deferred to the operator rollout. The findings below are rollout-hygiene and robustness items, none blocking. Fix F1 and F2, plus the known delete-retired item, before or during the rollout.

## Gate results
- Gates 1-3: not applicable (spec-kitty repo gates).
- Gate 4 (issue matrix): 5 rows. Verdicts are 4 `not-applicable` and 1 `in-mission` (#1201). Per the skill, `in-mission` is rejected on the `done` transition, yet the mission is `done`. See F3. No `unknown` or empty verdicts.

## FR / NFR / C / SC coverage

| ID | Evidence | Adequacy |
|---|---|---|
| FR-001 label set exists | `label-taxonomy.json` (24 retired, new set defined); `cmd_create_labels` / `cmd_rename_labels` in `migrate.py:152-226`; fake-GitHub tests. The live set does not exist yet, and the acceptance matrix marks it `deferred` to #1201. | ADEQUATE for tooling; live deferred (accepted) |
| FR-002 dry run | `build_plan`/`cmd_plan` (`migrate.py:272-330`); test "dry run writes nothing"; real read-only plan of 865 items | ADEQUATE |
| FR-003 lossless | per-item `plan_item`, `cmd_verify` (`migrate.py:442`); per-priority count tests | ADEQUATE |
| FR-004 kind backfill | `_write_type`, tests (untyped gets a type, existing never overwritten, PRs never typed) | ADEQUATE |
| FR-005 idempotent | `_apply_one` precondition check; tests for second apply with 0 writes, crash/timeout resume (`test_migrate.py:326, 601`) | ADEQUATE |
| FR-006 delete last | `cmd_delete_retired` (`migrate.py:468-510`) checks the verification record passed, repo, plan digest and freshness, and that no item still carries a retired label; tests | ADEQUATE (known caveat F2) |
| FR-007 promotion | `spec-lifecycle.yml` job `priority-promotion`: P1/P2, Feature or Task, open, no ready/pending; adds pending, removes brief; Bug/Debt/RFC skipped | ADEQUATE statically; behaviour unproven until the SC-005 probe |
| FR-008 ready cleanup | job `spec-ready-cleanup` | same |
| FR-009 roadmap sync | job `priority-field-sync`: P0 to the field's P1 option, fresh GraphQL read, closed issues skipped | same |
| FR-010 queue config | `.github/issue-queue.json` plus `test_issue_queue_catalog.py`; `Task` type added; `hold_label` and `triage_label` renamed | ADEQUATE |
| FR-011 Felix filers | felix-file-issue.py (type set in the creating REST call), hard_fail.py (`area/escalation` fixed to `area/task-intel`), github_writer.py, doc_audit run.py, signals, doc-audit workflows; unit tests updated | ADEQUATE (see F4, F5) |
| FR-012 templates | all 6 templates use `status/needs-triage`, `spec/*` and a `type:` front-matter key | ADEQUATE |
| FR-013 live docs | CLAUDE.md, CODEX.md, adapter, runbooks, architecture JSON/MD; guard finds 0 retired names | ADEQUATE |
| FR-014 guard | `tests/repo_labels/test_retired_label_guard.py`, with a planted-file positive control | ADEQUATE |
| FR-015 reference | `docs/runbooks/label-taxonomy.md` (142 lines), linked from INDEX | ADEQUATE |
| NFR-001 | per-item verify plus a per-priority count test; live check at rollout | ADEQUATE, live pending |
| NFR-002 change log | `ChangeLog`, intent/done records with exact before/after; rename logs original metadata | ADEQUATE; rollback is documented only and not automated (accepted in plan) |
| NFR-003 rate limits | `github.py` Pacer, backoff honoring Retry-After/x-ratelimit-reset, bounded retries, then `RateLimitExhausted`; `apply` stops with `resumable`; tests `test_github.py:154`, `test_migrate.py:384` | ADEQUATE. It stops and resumes by rerun and does not auto-wait indefinitely, which is reasonable. |
| NFR-004 no closed-issue spec churn | spec labels renamed in place, no per-item spec writes; workflows skip CLOSED issues by fresh read | ADEQUATE |
| NFR-005 guard speed | a guard test exists, and the whole `tests/repo_labels` suite takes 1.6s | ADEQUATE |
| C-001 dry run first | the plan is a saved artifact; `apply` consumes the reviewed plan only; mandatory stop in quickstart | MET (process) |
| C-002 history | historical globs in the taxonomy; guard skips them | MET |
| C-003 `.github` edits | authorized by decision moment DM-01M9K4S7... | MET |
| C-004 this repo only | the taxonomy `repository` field is validated; verify/apply/delete refuse another repo | MET |
| C-005 types not renamed | `ISSUE_TYPES` frozen set; `Task` is used, not added | MET |
| C-006 order | quickstart order: create-labels, disable workflows, merge, converge, rename, plan, apply, verify, delete, enable | MET on paper (see F1) |
| C-007 no secrets | `gh api` argument lists, no shell, token-pattern redaction in `github.py`, no token read | MET |
| SC-001..003, SC-005 | not demonstrable pre-rollout; they depend on the live run and the sandbox probe | OPEN by design (rollout) |
| SC-004 | the guard test fails on a planted example | MET |

## Spec to code drift
- No non-goal invasion or locked-decision violation found.
- D1 (LOW): spec Assumptions say "about 1,250 issues/PRs"; the WP01 real read-only plan counted 865 items (720 closed, 145 open, 0 PRs). This is a documentation discrepancy only. Rollout expectations (about 1-2 hours) are conservative.
- D2 (LOW): the acceptance-matrix FR-001 `notes` still reads "TODO: replace with a real acceptance criterion", and `overall_verdict: pass` coexists with a `deferred` row. This is cosmetic, but SC-001/002/003/005 are not proven by the matrix; they rely on the rollout.
- D3 (LOW, ruled): P0 maps to the Roadmap field's P1 option (the field has no P0). This is an explicit ruling.
- D4 (LOW): doc_audit debt filing no longer applies the `docs-debt` label (`run.py`, `_handle_missing_file_signal`/`_file_debt_for_rejected_edit`); kind is carried by the type. This is consistent with the scheme but is a behaviour change for anything filtering on `docs-debt`.

## Findings (likelihood x impact)

**F1 MEDIUM-LOW: rollout window between merge and `rename-labels`.** Once the merge lands and office2 converges, `felix-file-issue.py` posts `spec/brief`-style labels via the REST create call. REST issue creation silently creates unknown labels, so a Felix filing in the window would auto-create `spec/brief`. `cmd_rename_labels` then reports `refused_both_exist` and exits `EXIT_REFUSED` (`migrate.py:223`), with no merge path. The pre-merge workflow disables cover only the two workflows, not the filers. Likelihood is low (a window of minutes, and Felix filing is infrequent); impact is recoverable but needs manual repair. Suggest the quickstart add "check `refused_both_exist`; if it fires, relabel the stray items then delete the auto-created label, rerun" or pause Felix filers during the window. The same gap applies to label-less GitHub-UI template issues, which are harmless.

**F2 LOW-MEDIUM: SC-005 depends on the REST `type` field.** `felix-file-issue.py` and `github_writer.py` set the type via `POST /issues` with `"type"`, and office2's gh 2.45 cannot use `--type`. I did not verify live that the field is honored. If it is ignored, Felix issues are untyped. The promotion job and the reconcile job both require type Feature or Task, so such issues would never get `spec/pending`, and nothing flags it. Do the quickstart probe with a Felix-filed sandbox issue, not only a UI-created one. Doc-audit's `_set_issue_type` PATCH is best-effort and failure only logs a warning (same silent-untyped outcome, LOW).

**F3 LOW: Gate 4 hygiene.** #1201 has verdict `in-mission` (WP01) although the mission is `done`. Skill rule: `in-mission` must be terminal by merge. Reclassify to `deferred-with-followup` with `evidence_ref` naming the rollout, or close it after rollout. This is a bookkeeping item, not a code defect.

**F4 LOW (known, accepted): delete-retired freshness counts its own deletion records** (`migrate.py:504`, `writes = [... phase in {"done","uncertain"}]`, `log.write(... "phase": "done")` in the delete loop). A retry after a partial deletion failure refuses until `verify` is rerun. Safe-fail, only an inconvenience. It is queued for the post-merge fix batch. Fix by filtering the freshness check to non-`delete` ops.

**F5 LOW: reconcile job bounds.** It caps at 200 promotions and 10 search pages per run, with a silent truncation to the next day's run. This is not a defect at current volume (147 open issues).

**F6 LOW: AGENTS.md size.** felix-doc-auditor AGENTS.md is about 19.1k characters, under the 20k injection limit, with no registered budget. The next edit may breach it. This is a known item; consider registering a budget.

## Silent failure candidates
| Location | Condition | Result | Impact |
|---|---|---|---|
| doc_audit `_set_issue_type` | the PATCH fails | logs a warning and returns False | the debt issue is untyped and never auto-promoted (LOW) |
| workflows `.catch(() => {})` on removeLabel | label missing or API error | swallowed | an issue may keep `spec/brief` next to `spec/pending` (LOW) |
| migrate `apply` | rate limit or transport error | stops, `resumable: true`, non-zero exit, logged | not silent |

## Security notes
- All `gh` calls use argument lists with no shell, timeouts (180s in `github.py`, 30s in the filer), and no token read, printed or logged; token-shaped strings are redacted (`github.py:29`). No path traversal: the plan and log paths are CLI-supplied by the operator.
- Per-item preconditions prevent the migration from overwriting concurrent edits (drift is skipped and reported). Verify, apply and delete refuse a plan or record for another repo or digest.
- The workflows grant only `issues: write`; the project-field write uses the existing narrow PAT (`PROJECT_SYNC_PAT`). No expansion. The change log can contain issue numbers and label names only.

## Cross-WP integration
WP01's taxonomy file is consumed by the WP02 guard and the issue-queue catalog test, and both pass. There are no dead modules: `scripts/repo_labels/*` is invoked through the `migrate` CLI (operator-run by design) and imported by tests and the guard. Parallel edits to the shared docs showed no dropped content.

## Open items (non-blocking)
F1 and F2 should become quickstart amendments before the rollout. F3 is a matrix correction. F4 goes in the post-merge fix batch. Post-rollout: run the SC-001/002/003/005 checks and close #1201.

## Retrospective Reminder
`retrospective.yaml` exists in the mission directory (committed in c5a6cb1f4). Verify it, then run `spec-kitty retrospect summary` and `spec-kitty agent retrospect synthesize --mission repo-label-scheme-01M9K4R4` (dry-run by default).
