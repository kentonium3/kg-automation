---
affected_files: []
cycle_number: 1
mission_slug: gmail-helper-inference-seam-01M9WC1X
reproduction_command:
reviewed_at: '2026-12-15T18:43:09Z'
reviewer_agent: codex
wp_id: WP06
---

# WP06 review — cycle 1 (Codex GPT-6, read-only, 2026-12-15) — REJECT

- [MAJOR] scripts/common/inference/alerts.py:129 — Marker keys bypass validation before persistence. Passing `"secret subject and email body"` to `maybe_alert()` writes that text verbatim to the marker file; reproduced directly. Validate keys against the closed `budget:<group>` / `failure:<function>` shapes before writing.

- [MAJOR] scripts/common/inference/alerts.py:84 — Corrupt or unreadable marker state becomes empty state, resetting delivery and attempt limits. The probe produced four deliveries for the same group/day by corrupting the marker between calls. Distinguish a missing file from damaged/unreadable state and suppress delivery when prior state is unknown. Update `test_alerts.py:111`, which currently expects duplicate delivery.

- [MINOR] scripts/common/inference/journal.py:109 — Corrupt numeric fields can escape corruption handling. A complete reserve line containing `max_cost_usd = 10**400` makes `usage()` raise `OverflowError`; admission also loses its typed failure. Treat numeric conversion overflow as invalid entry data so views skip/count it and admission raises `journal_corrupt`.

- [MINOR] tests/common/inference/test_journal.py:106 — The disk-content assertion scans an empty glob because validation fails before creating the journal directory. It has no positive control demonstrating marker detection. Exercise an existing journal and pair the scanner with a planted-marker control.


## Orchestrator notes (felix-lead)
- Fix all four. Budget core passed (orphans at max, over-cap refusal, settle-after-midnight replacement, shared-key + symlink refusal); do not rework it.
- "Dead code" is expected at this point: WP07 wires the callers. Not a reject reason.
- Alert markers: validate keys against the closed shapes `budget:<group>` / `failure:<function>` with the same identifier regex, fixed-code error, before any filesystem write. Corrupt/unreadable marker state: fail closed — treat as "already delivered / attempts exhausted" for that key-day (no delivery), return `error`, and do not overwrite the damaged file silently (the next day starts fresh). Test the corrupt case with a positive control that a clean state does deliver.
- Overflow: catch OverflowError/ValueError in numeric conversion as invalid entry data (views skip/count it; admission raises journal_corrupt).
- Disk-content test: exercise an existing journal and add a planted-marker positive control for the scanner.
