# Decision Moment `01M8Q6FN45NBK76FTXPTBVSH1K`

- **Mission:** `rebaseline-cutover-writer-pause-01M8Q5VN`
- **Origin flow:** `plan`
- **Slot key:** `plan.architecture.record-stamp-timing`
- **Input key:** `record_stamp_timing`
- **Status:** `resolved`
- **Created:** `2026-11-30T21:41:26.277328+00:00`
- **Resolved:** `2026-11-30T22:16:11.462622+00:00`
- **Opened by:** `cli`
- **Other answer:** `false`

## Question

FR-005 needs the applied record to carry the final rebaseline outcome, which may only be known a few ticks after apply. That means felix-deployer must commit a record stamp to main on a later tick that applied nothing. Options: (A) stamp once, when the outcome is final; the pending token remembers the awaiting record paths, and the apply tick leaves the record unstamped while held; (B) stamp 'held' on the apply tick, then re-stamp the final outcome later (two commits); (C) no later commit: stamp 'held' only, and the final outcome lives in the tick log; Other

## Options

- A: stamp once at final outcome
- B: stamp held, then re-stamp
- C: no later commit
- Other

## Final answer

A: stamp once at final outcome; token remembers awaiting records; engineering alignment confirmed (engine-level unexpected_held outcome, 15-min wall-clock window, restart on new set, TDD on real reconcile/tick, manifest-pipeline deploy)

## Rationale

_(none)_

## Change log

- `2026-11-30T21:41:26.277328+00:00` - opened
- `2026-11-30T22:16:11.462622+00:00` - resolved (final_answer="A: stamp once at final outcome; token remembers awaiting records; engineering alignment confirmed (engine-level unexpected_held outcome, 15-min wall-clock window, restart on new set, TDD on real reconcile/tick, manifest-pipeline deploy)")
