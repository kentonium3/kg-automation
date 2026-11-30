---
affected_files: []
cycle_number: 1
mission_slug: issue-queue-agents-01M8PTDD
reproduction_command:
reviewed_at: '2026-11-30T18:37:12Z'
reviewer_agent: codex::reviewer-renata
wp_id: WP01
---

# WP01 review cycle 1: changes required

High: scripts/issue_queue/snapshot.py:274 caps raw /issues results before excluding PRs. An older PR followed by an actual issue with max_open=1/max_targets=1 yields zero candidates and zero targets on consecutive catchup runs, open_complete:false. Rotation never reaches the real issue. This violates daily catchup/no-starvation.

Count actual issues when building the issue window. Keep scanning bounded and define deterministic continuation/rotation when API scan budget is exhausted. Do not silently report empty eligible work due to a PR-only prefix. Add same-fixture regression through public collect proving real issue reachability on repeated catchup, including scan budget exhaustion behavior. Preserve fixed bounds and report incomplete coverage explicitly.

Reviewer independently passed existing 24 tests, Ruff and strict mypy; source ownership and authority boundaries otherwise pass. REASONS safeguard_violation_block until corrected. No code edits or live API calls by reviewer. Source reviewer: independent Reviewer Renata child queue_wp01_review.
