---
affected_files: []
cycle_number: 1
mission_slug: repo-label-scheme-01M9K4R4
reproduction_command:
reviewed_at: '2026-12-11T20:28:28Z'
reviewer_agent: codex::reviewer-renata
wp_id: WP01
---

# WP01 review feedback — cycle 1 (Codex gpt cross-vendor review, read-only, 2026-12-11)

Reviewer: Codex CLI (OpenAI, different vendor from the Claude Opus 5.5 implementer). Verdict: REJECT. Fix all four; each needs a test that fails before the fix.

1. **BLOCKING — Creation and metadata updates can go unlogged.** [migrate.py:483](/home/kgale/repos/kg-automation/scripts/repo_labels/migrate.py:483) makes `create-labels --log` optional; writes at lines 155–165 proceed without it. The default command therefore violates NFR-002’s requirement to record every live change for rollback. Require a durable log for these mutations.

2. **BLOCKING — An uncertain rename loses its rollback metadata.** [migrate.py:179](/home/kgale/repos/kg-automation/scripts/repo_labels/migrate.py:179) performs the rename before logging its original metadata. If GitHub applies it but the response fails, execution exits without a record; rerunning skips the already-renamed label. Reproduced in memory: server renamed successfully, **zero log records**. Persist intent before mutation and resolve uncertain outcomes by rereading.

3. **BLOCKING — Actual subprocess timeouts bypass uncertain-write recovery.** [github.py:122](/home/kgale/repos/kg-automation/scripts/repo_labels/github.py:122) can raise `subprocess.TimeoutExpired`, but [migrate.py:340](/home/kgale/repos/kg-automation/scripts/repo_labels/migrate.py:340) catches only `GhError`. A PATCH timeout therefore escapes without rereading, recording an uncertain outcome, or returning the promised resumable summary. Reproduced: `TimeoutExpired` escaped with only an `intent` recorded. Normalize transport exceptions into the recovery path and test this exception explicitly.

4. **BLOCKING — Deletion verification is not bound to the target repository.** [migrate.py:441](/home/kgale/repos/kg-automation/scripts/repo_labels/migrate.py:441) compares the verification digest with the supplied log, but neither is checked against the current `--repo`; [migrate.py:428](/home/kgale/repos/kg-automation/scripts/repo_labels/migrate.py:428) omits repository identity from verification. Reproduced: artifacts from one repository authorized deletion of `P2-bug` in another repository with no carriers. Bind verification and apply records to repository identity and reject mismatches before deletion.

