---
affected_files: []
cycle_number: 2
mission_slug: issue-queue-agents-01M8PTDD
reproduction_command:
reviewed_at: '2026-11-30T18:42:33Z'
reviewer_agent: codex::reviewer-renata
wp_id: WP01
---

# WP01 review cycle 2: one introduced regression

Original PR starvation and double rotation findings are fixed; independently all27tests pass.

Medium: snapshot.py:278 passes daily open rotation into closed context. The required comparison window is most recently updated closed reports. On one fixture, issue_window('closed',1,0) gives newest #1 but rotation1 gives older #2; beyond10pages newest page can be absent entirely.

Smallest correction: closed context calls github.issue_window('closed',cap,0), retaining open rotation. Add public collect regression showing changing dates rotates open targets while newest closed reports remain selected. No broad rewrite needed. Source: independent Reviewer Renata cycle2.
