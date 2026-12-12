# Mission Review: speckitty-user-reporting-runbooks-01M9M0YM

**Reviewer**: reviewer-renata, model Sonnet 5.5 (claude-sonnet-5-5). Implementation and WP reviews were by other agents (WP reviews: codex::reviewer-renata). Review date: 2026-12-12.
**Scope**: `git diff main...feat/speckitty-user-reporting-runbooks` (42 files), kg-automation#1216.
**WPs**: WP01, WP02 both `done` (status.json), one review cycle each, both approved first pass, no rejections, no arbiter or forced transitions.

## Verdict: PASS WITH NOTES

Every FR, NFR, C and SC is delivered and the mission's own checks pass when re-run. One decision item (finding 1, private-to-public copy) needs Kent's explicit acknowledgement. I rate it MEDIUM because Kent directed the copy and the spec never recorded the visibility question; if Kent did not consider it, treat it as blocking.

## Gate results
- Contract/architectural/e2e gates (spec-kitty source repo gates): not applicable. Docs and rules mission, no `src/`.
- Gate 4 (`spec-kitty review --mode post-merge`): verdict pass, 0 findings, 2 issue-matrix rows validated. Side effect: it wrote the untracked `mission-review-report.md` (finding 6).

## Quickstart re-run
| Step | Result |
|---|---|
| 1 provenance, 7 copies, combined template removed | 7/7 ok, removed |
| 2 no `from:qa`/`status:triage`/`qa:failed` | 0 hits |
| 3 user rules (closed, dedup, @mention, provenance, verif) | 5/5 |
| 4 registry_rows.py | MATCH: source 86 + #7993 = 87, copy 87, exit 0 |
| 5 live pointers into spec-kitty-qa | 2 hits, both the accepted pinned-SHA evidence links (`docs/runbooks/spec-kitty-upgrade.md:138`, `:1344`) |
| 6 validate_docs, check_doc_links, runbook filter | OK, 0 broken links, filter clean (pytest skipped per instruction; 13270 passed reported) |
| 6b fragments.py | exit 0 |
| 7 spec-kitty-qa untouched | still `68bad769` on `registry/upgrade-dryrun-plan-count` (ahead 1, behind 5, as planned); no PRs from the account since 2026-12-11. Three untracked paths exist (`.claude/CLAUDE.md`, `.kittify/.migration-backup/`, `output/`); I cannot attribute them, and none is a docs file. |

## FR/NFR/C/SC trace
| ID | Verdict | Evidence |
|---|---|---|
| FR-001 | Delivered | 7 copies with provenance (step 1). |
| FR-002 | Delivered | `docs/runbooks/spec-kitty-implementations.md`; inbound anchors pass fragments.py. |
| FR-003 | Delivered | Step 2 zero hits. No `upstream_dedup.py`, exact-copy gate or QA tooling remains in docs/.agents outside the excepted run-guard. |
| FR-004 | Delivered | Step 3. Closed-match, no-@mention and provenance rules survive. Standing rules still carry them. |
| FR-005 | Delivered | Runbook sets no type, labels, priority, milestone or status (`spec-kitty-bug-reporting.md:149,224,341`; templates and fault protocol match). Plan ruling 5 followed. |
| FR-006 | Delivered | Stubs replaced; combined template deleted. |
| FR-007 / NFR-002 | Delivered | Row-for-row checker, not a count (ruling 4). |
| FR-008 | Delivered | `.agents/rules/cross-repo-standing-rules.md`, `config.yml`, INDEX, per-repo upgrade, journal, coord-flatten, DEVELOPER_PORTAL (ruling 6) all repointed. The config.yml exception is recorded in `occurrence_map.yaml`. |
| FR-009 | Handoff delivered | `docs/handoff/2026-12-11-global-claude-md-speckitty-pointers.md`. The bus message and memory updates are post-merge (accepted). Until then `~/.claude/CLAUDE.md` still points at spec-kitty-qa. |
| NFR-001 | Pass | Link gate and fragment audit. |
| NFR-003 | Pass | See FR-003. |
| C-001, SC-004 | Pass | Step 7. |
| C-002 | Pass | No edits to the excepted historical files. |
| C-003 | Pass | Source repo, commit and date in each copy. |
| C-004 | Pass | The global CLAUDE.md was not edited. |
| SC-001 | Pass | Only the 2 accepted history links remain. |
| SC-002 | Pass | Zero hits. |
| SC-003 | Pass by re-run of docs and link gates; pytest not re-run. |

Plan rulings 1-7 are visible in the delivered text: scoped-autonomy replaces exact-copy approval, the repo set is the current six, and the registry is canonical locally.

## Findings
1. **MEDIUM (decision needed), confidentiality.** `spec-kitty/spec-kitty-qa` is PRIVATE and `kentonium3/kg-automation` is PUBLIC (`gh repo view`). The mission copied about 2,600 lines of company-internal runbooks, an 86-row internal findings registry (`docs/diagnostics/spec-kitty-issues.md`), and machine, account and hat specifics into a public repo. The spec, plan and research never address the visibility change. Kent directed the copy, and the registry header calls itself agent reference rather than team-facing copy, so this may be fully intended. It should still be acknowledged on the record. The provenance notes (and `spec-kitty-upgrade.md:138,1344`) link to a private repo, so public readers get 404s. Recommend a one-line note in the mission record or #1216 confirming that Kent accepted publishing this material.
2. **LOW, issue-matrix staleness.** `issue-matrix.json` row `#1216` has verdict `in-mission` with evidence "WP02 (repoint) pending", although both WPs are done. The `in-mission` verdict is meant to be rejected at `done`; the gate passed anyway. Row `#7993` keeps the placeholder title `<fill at WP-implementation time>`. The matrix should be fixed (for example #1216 to `fixed`) through the sanctioned path, not by hand-editing state.
3. **LOW, acceptance-matrix quality.** `acceptance-matrix.json` has only FR-001..009. All nine criteria carry boilerplate `"notes": "TODO: replace with a real acceptance criterion"`. NFR-001..003, C-001..004 and SC-001..004 have no rows, and `negative_invariants` is empty. C-001 (spec-kitty-qa untouched) is the natural negative invariant. The evidence text is real, so this is a record-quality gap, not a delivery gap.
4. **LOW, hard-coded stale target.** `docs/runbooks/spec-kitty-upgrade.md:1277` loops over `spec-kitty-qa spec-kitty-saas` reading `~/repos/$r/.kittify/metadata.yaml`. It is a machine-fact check that will print nothing useful once the clone is retired. `:664` keeps `kent@spec-kitty.ai` in a public file (the same address is already in INDEX.md:140, so there is no new exposure).
5. **LOW, global pointer window.** Until the FR-009 rollout lands, `~/.claude/CLAUDE.md` still sends agents on all machines to spec-kitty-qa, which now holds the superseded procedure including `from:qa`. Do the bus-lead message promptly after merge.
6. **INFO, process.** Gate 4 created untracked `kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/mission-review-report.md`. The orchestrator can commit or drop it. My report is `mission-review-human.md` as instructed.
7. **INFO, unverified.** I did not re-run full pytest, and I checked the registry's workaround text only through the row-for-row checker, not by reading all 87 rows.

Silent-failure and security notes: no code was added. The checker scripts (`checks/registry_rows.py`, `checks/fragments.py`) have no subprocess or network use beyond reading git objects. No secrets found in the copies.

## Retrospective reminder
`retrospective.yaml` is already present in the mission directory (commit 15f6d05fd). Verify it, then run `spec-kitty retrospect summary`.

---

## Lead addendum: post-merge Codex checkpoint and decisions (2026-12-12)

Recorded by the orchestrator (Claude Opus 5.5). Reviewers used: mission review above by Claude Sonnet 5.5; post-merge checkpoint by OpenAI Codex (`codex exec -s read-only`, cross-vendor), 2026-12-12.

**Finding 1 (private → public).** Verified: `spec-kitty/spec-kitty-qa` is private, `kentonium3/kg-automation` is public. Kent was asked before anything was pushed and chose **"Publish as is"** (2026-12-12, in session).

**Post-merge Codex checkpoint: REJECT → five fix rounds → APPROVE.**

| Round | Commit | Codex result |
|---|---|---|
| initial | — | REJECT: registry row treated as known workaround even when `None known`; same-version upgrade selects no stale command files; fragments.py ignores git errors |
| 1 | 829bac7e5 | REJECT: STOP-B ignored upstream/memory workarounds; marker presence deletes hand edits |
| 2 | 07ae36c70 | REJECT: post-upgrade ownership proof misclassifies every stale file |
| 3–4 | ebad61b78, ec787824a | Two-phase classify-before-upgrade recipe; `doctor command-files` found to be a check, `doctor skills --fix` regenerates; diff direction fixed. REJECT: 0444 restore, startup-sync wording, list reuse |
| 5 | 339f7a0a9 | **APPROVE**, no realistic significant defects |

The two significant defects (registry-row semantics, same-version upgrade recipe) were inherited from the spec-kitty-qa source documents; each fix is noted in the copy's provenance block. The §3a recipe has been verified against the installed source but has not been executed.

**Remaining LOW notes, accepted:** acceptance-matrix rows keep the template "TODO" note text alongside real evidence; `spec-kitty-upgrade.md` keeps a spec-kitty-qa clone loop and a work address already public in INDEX.md (historical procedure for the work hat). Issue-matrix #1216 evidence refreshed 2026-12-12.
