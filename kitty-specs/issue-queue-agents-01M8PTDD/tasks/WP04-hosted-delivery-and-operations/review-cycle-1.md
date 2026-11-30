---
affected_files: []
cycle_number: 1
mission_slug: issue-queue-agents-01M8PTDD
reproduction_command:
reviewed_at: '2026-11-30T20:14:22Z'
reviewer_agent: codex::reviewer-renata
wp_id: WP04
---

# WP04 changes requested

## High: durable hosted action provenance is missing

The charter requires every hosted administrative action to be traceable to its authenticated bot, exact repository, immutable shared workflow revision and workflow run ID. The CLI handoff records a runtime revision but discards it before the writer call. Issue and group receipts have no run/revision mapping. Aggregate logs and one-day artifacts are insufficient.

Derive run ID/attempt and immutable runtime revision from trusted hosted context and the verified original collection handoff, never issue/model fields. Persist immutable origin provenance in pending issue/group receipts before mutations. On recovery under a different run, retain origin and record resumption provenance so completed operations remain attributable. Construct any GitHub run URL deterministically, do not accept arbitrary URLs. Invalid or contradictory hosted provenance must fail before issue writes.

Add production-path positive/negative tests for first writes, pending recovery under a new run, forged or contradictory provenance, group provenance and unchanged replay with zero auth/model/writes. Preserve existing pending-intent, policy/freshness, ownership and budget safeguards. No independent audit store or admin reset feature is needed.

## Explicit file coordination

WP03 is approved and its worker is idle. The orchestrator authorizes WP04's fix worker to additionally modify scripts/issue_queue/writer.py and tests/issue_queue/test_writer.py for the receipt provenance contract, alongside the existing WP04 CLI/workflow/test/docs ownership. These are coordinated integration changes in lane-d; do not edit any other lane or revert predecessor behavior. Root also owns the two already submitted dummy-token fixture substitutions in tests/issue_queue/test_inference.py. Review these outside-declaration paths explicitly with this rationale.

Live pilot criteria remain unperformed post-publication follow-through. Do not claim that offline tests establish provider authentication, external issue writes or hosted event execution.
