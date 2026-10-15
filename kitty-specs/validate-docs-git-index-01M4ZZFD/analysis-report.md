---
schema_version: 1
artifact_type: spec-kitty.analysis-report
command: /spec-kitty.analyze
mission_slug: validate-docs-git-index-01M4ZZFD
mission_id: 01M4ZZFD9W78KXGZM6W298NABS
generated_at: '2026-10-15T15:44:01.839984+00:00'
analyzer_agent: unknown
input_artifacts:
  spec.md:
    path: kitty-specs\validate-docs-git-index-01M4ZZFD\spec.md
    sha256: 528aeaadfc400f54c055e988bf3cb2fdb0750de4b1f2a8b80e27972e39557d95
  plan.md:
    path: kitty-specs\validate-docs-git-index-01M4ZZFD\plan.md
    sha256: 177658ebf7dcbce677d5b0f926ab9ee547023b14663582646c4283e69b77e862
  tasks.md:
    path: kitty-specs\validate-docs-git-index-01M4ZZFD\tasks.md
    sha256: 4b3de921dc76278f53457eb38b424d3f148953b56d447e08e26d2844225ef01a
  charter:
    path: .kittify\charter\charter.yaml
    sha256: 21f17e542a9be02a6a1d9eb96c493a379f255e95c9ab6ca0e18bceee9a189b30
verdict: ready
issue_counts:
  critical: 0
  low: 3
  medium: 2
  high: 0
  info: 0
findings:
- id: U1
  severity: medium
  category: underspecification
  summary: "NFR-001's Linux half has no defined pre-main verification route: Test CI and Docs CI trigger only on push/PR to main (plus workflow_dispatch), but WP02/WP03 say 'green in Linux CI after push' without naming a push or dispatch."
- id: U2
  severity: medium
  category: underspecification
  summary: SC-002/FR-004 file-set equality (137 paths) is evidenced in WP03 T013 by a one-off script that mirrors the production predicate, not by the production entry point.
- id: C1
  severity: low
  category: coverage
  summary: FR-003's undecodable-name case is tested only at lister level (WP01 T003 test 6); no CLI-level test shows validate_docs turning it into exit 2.
- id: C2
  severity: low
  category: coverage
  summary: C-003 (tooling only, no audited surface) has no explicit verification step; it holds by construction of the owned_files, but no task asserts it.
- id: D1
  severity: low
  category: charter
  summary: The charter-mandated post-merge sparse-checkout staleness recovery appears only in quickstart.md; no task or WP owns it (consolidate is not a WP).
---

## Specification Analysis Report

Mission `validate-docs-git-index-01M4ZZFD`, analysed 2026-10-15 on `fix/validate-docs-git-index` at `ff919886`. Inputs: spec.md, plan.md (including the post-plan Codex review dispositions F1–F9), tasks.md and WP01–WP03, research.md, data-model.md, contracts/validate-docs-enumeration.md, quickstart.md, and the charter (`.kittify/charter/charter.md`).

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| U1 | Underspecification | MEDIUM | spec.md NFR-001; tasks/WP02 T008 ("Linux coverage comes from CI on the pushed branch"); tasks/WP03 objectives; `.github/workflows/test-ci.yml:15-20`, `docs-ci.yml:2-7` | Both workflows run only on `push`/`pull_request` to `main` and on `workflow_dispatch`. A lane or `fix/` branch push triggers nothing, so the Linux half of NFR-001 cannot be observed at WP review time as worded. | Define the route. After consolidate, push `fix/validate-docs-git-index` and run `gh workflow run test-ci.yml --ref fix/validate-docs-git-index` (and `docs-ci.yml`), requiring green **before** the `fix → main` merge. WP reviews verify Windows only and say so. |
| U2 | Underspecification | MEDIUM | tasks/WP03 T013 step 5; spec SC-002 | The 137-path equality is computed by a one-off script mirroring T010's comprehension, not the production path (tactic `acceptance-criteria-non-vacuity`, "exercise the production path"). The production path is covered for scope by WP03 tests 4 and 5, and the decision re-admission by test 5, so the residual risk is the replica drifting from the code. | Accept as evidence with the replica's source quoted in the implement output, or build the post-change set by importing the scope set from the changed module (`ast`) so only the predicate shape is replicated. |
| C1 | Coverage | LOW | spec FR-003; tasks/WP01 T003 test 6; tasks/WP03 T010 step 4 | Strict decode raises `RuntimeError` in the lister, and validate_docs maps every `RuntimeError` to exit 2, so the case is covered by composition, but no single test runs the CLI with an undecodable name. | Optional: a monkeypatched CLI-level test is impractical (subprocess); accept composition and note it in WP03 review. |
| C2 | Coverage | LOW | spec C-003 | Holds by construction (owned_files are `tooling/scripts/` and `tests/` only; neither is in `audited-surfaces.json`). | Reviewer confirms with `git diff --stat` at mission review. |
| D1 | Charter | LOW | charter Branch Strategy ("Sparse-checkout staleness recovery is mandatory after every `spec-kitty merge`"); quickstart.md "After consolidate" | The obligation is documented but not owned by a work package, because consolidate happens after the WPs. | Run `git status` and the recovery immediately after `spec-kitty consolidate`, as quickstart says. |

**Coverage Summary Table:**

| Requirement Key | Has Task? | Task IDs | Notes |
|-----------------|-----------|----------|-------|
| FR-001 judge-only-tracked-markdown | Yes | T001, T009, T010 | WP01 lister + WP03 switch; tests 1–3 |
| FR-002 untracked-ignored-dirs-invisible | Yes | T009, T012 | red-first test 1; half (a) proof |
| FR-003 fail-closed-unreadable-or-empty-list | Yes | T001, T003, T009, T011 | lister failure modes + CLI exit 2 (tests 6–10); see C1 |
| FR-004 deliberate-exclusions-preserved | Yes | T009, T013 | test 4 positive control; 137-path baseline (see U2) |
| FR-005 two-lists-two-jobs | Yes | T010, T012 | tests 15, 16; half (b) proof |
| FR-006 secret-scan-unchanged | Yes | T008, T009, T013 | named control + `--staged` test 11 |
| NFR-001 cross-platform | Partial | T003, T008, T013 | Windows defined; Linux route undefined (U1) |
| NFR-002 gate-speed | Yes | T013 | timed hook run |
| C-001 scope-policy-unchanged | Yes | T010, T013 | 16 names verbatim + baseline |
| C-002 secret-scan-out-of-scope | Yes | T010, T011 | untouched sections, test 11 |
| C-003 tooling-only | By construction | — | see C2 |
| C-004 no-third-copy | Yes | T001, T002 | `ls-files` grep check |
| SC-001…SC-004 | Yes | T009, T012, T013 | all referenced by WP03 |

**Charter Alignment Issues:** none blocking. pytest coverage, fixtures mirroring real inputs, no dead code (the lister gains a live caller in WP01), and the feasibility-scaled integration check (pre-merge live run, T013) are all present. D1 is documented, not omitted.

**Unmapped Tasks:** none. Every T001–T013 maps to at least one requirement.

**Metrics:**

- Total Requirements: 16 (6 FR, 2 NFR, 4 C, 4 SC)
- Total Tasks: 13 (WP01: 4, WP02: 4, WP03: 5)
- Coverage %: 100% of FRs; 15 of 16 requirements fully, 1 partially (NFR-001, U1)
- Ambiguity Count: 0
- Duplication Count: 0
- Critical Issues Count: 0

## Next Actions

- No CRITICAL or HIGH findings: implementation may proceed.
- Resolve **U1** before the `fix → main` landing step. It concerns the post-consolidate route, not any WP's implementation.
- **U2**: the WP03 implementer quotes the predicate replica in the T013 evidence; the reviewer checks it against T010's code.
