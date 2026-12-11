---
affected_files: []
cycle_number: 1
mission_slug: repo-label-scheme-01M9K4R4
reproduction_command:
reviewed_at: '2026-12-11T21:15:31Z'
reviewer_agent: codex::reviewer-renata
wp_id: WP02
---

# WP02 review feedback — cycle 1 (Codex, cross-vendor, read-only, 2026-12-11)

Reviewer: Codex CLI (OpenAI; implementer is Claude Opus 5.5). Verdict: REJECT. Fix both; each with a test that fails before the fix.

1. **BLOCKING — P2:** [handle_audit_routing.py:1246](/home/kgale/repos/kg-automation/scripts/doc_audit/helpers/handle_audit_routing.py:1246) still passes nonexistent `docs-debt` to `gh issue create`. Audit-derived judgment and error fallbacks therefore fail to create follow-up issues. Callers discard the failure and record `outcome="issue_filed"` (e.g. line 1586), hiding lost work. This is preexisting but explicitly within WP02’s live-consumer scope. Use taxonomy labels, set the appropriate native type, and preserve failed-filing outcomes.

2. **NON-BLOCKING — P3:** [spec-lifecycle.yml:237](/home/kgale/repos/kg-automation/.github/workflows/spec-lifecycle.yml:237) searches all open P1/P2 issues but always stops after the first 200. Already promoted and ineligible issues remain in that result set, so subsequent runs need not reach later candidates. An in-memory execution with 201 eligible issues produced 200 promotions, then zero on the next run; issue 201 remained unpromoted. Filter completed/ineligible candidates or rotate pagination across runs.

**Verification:** 412 focused tests passed. Mocked execution confirmed the requested SC-005 paths, closed-state skips, cleanup, and P0 precedence. Policy/catalog, filer compatibility, identity checks, guard positive control, and history preservation checks passed. No live GitHub probe was performed; no files were edited.


Lead notes: for finding 1, editing tests/doc_audit/helpers/test_handle_audit_routing.py (not in owned_files) is authorised for this fix; record it in the handoff. Use labels from the taxonomy (P2 + doc-audit as appropriate), set issue type Debt in the creating call or an immediate gh api PATCH (office2 gh 2.45 has no --type), and make a failed filing visible in the recorded outcome instead of outcome=issue_filed. For finding 2, count only issues actually eligible (open, Feature/Task, no spec/ready or spec/pending) toward the per-run cap, or skip ineligible ones before applying the cap.
