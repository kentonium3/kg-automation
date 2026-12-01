# Rebaseline lifecycle contract — v2 delta

Amends `kitty-specs/auto-rebaseline-on-deploy-01KVAYJN/contracts/rebaseline-lifecycle-v1.md`. Clauses not named here are unchanged.

> **Revision 3 (2026-11-30)** — a second Codex pass (gpt-6.1-sol) added: fail-closed escalation on an inconclusive audit after the window, durable handoff ordering, merge-only stamp-pending with per-record acknowledgement, idempotent replay, and token-scoped dedupe. Alert latency stays at the first tick at or after 15 minutes (about 18 minutes at today's cadence), inside NFR-001's 20 minutes.
>
> **Revision 2 (2026-11-30)** — folds in the post-plan review: Codex gpt-6.1-sol, plus paula-patterns on Claude Opus 5.5. The first draft restarted the window whenever the unexpected set changed; that let an alternating or growing drift evade the alert. It also left the engine and the tick sharing token fields, and lost provenance and deferred stamps across observe, intermediate outcomes and crashes.

## Ownership

`rebaseline.py` (the engine) owns **every** field of the pending token and of the new stamp-pending file. `_tick.py` never writes either file. It passes inputs to the engine and acts on what the engine returns.

## C1 (observe) — amended

When merging into an existing token, `observe` **preserves** every v2 field: `episode_since_utc`, `episode_unexpected`, `pinned_unexpected`, `awaiting_stamp`, `episode_provenance`, and set-keyed entries in `alerts_emitted`.

## C2 (reconcile) — amended

Signature: `reconcile(..., applied_record_paths: list[str] = ())`.

Let `E_eff = E − pinned_unexpected` and `U = D − E_eff`.

1. **Inconclusive audit**: append `applied_record_paths` to `awaiting_stamp` and leave the episode untouched. **Fail closed:** if an episode is open and `now − episode_since_utc ≥ CONFIRM_WINDOW_SECONDS`, return `unexpected_drift` for the last known `episode_unexpected`, with an alert. Otherwise return `inconclusive`. (rev 3)
2. **`U ≠ ∅` and no episode open**: open one. Set `episode_since_utc = now`, `episode_unexpected = sorted(U)`, and add U to `pinned_unexpected`.
3. **`U ≠ ∅` and an episode is open**: keep `episode_since_utc` **unchanged**. Union U into `episode_unexpected` and `pinned_unexpected`.
4. After step 2 or 3:
   - if `now − episode_since_utc < CONFIRM_WINDOW_SECONDS`, append `applied_record_paths` to `awaiting_stamp` and return `unexpected_held` (no alert, no reset);
   - otherwise return `unexpected_drift` (alert, no reset), with `alert_key = "unexpected_drift:" + ",".join(sorted(U))`.
5. **`U = ∅`**: close the episode. Record `episode_provenance = {held_since_utc, held_unexpected}` if an episode existed. Proceed with v1 classification against `E_eff`:
   - drift entirely within the expected set → rebaseline (`completed` or `failed`);
   - no drift → `pending_clean` or `cleared_clean`.

   `pinned_unexpected` **persists for the token's life**. A later fold cannot make a held baseline expected.
6. **Final outcomes** (`completed`, `cleared_clean`, `unexpected_drift`, `failed`): the result carries `stamp_targets = awaiting_stamp ∪ applied_record_paths` and `annotation_extra = {held_then_cleared, held_since_utc}`; the extra is present only when `episode_provenance` exists and the outcome is not `unexpected_drift`. **Ordering (rev 3):** the engine merges these into the stamp-pending file **first**, with an atomic write. Only after that does it delete the token, or clear the token's `awaiting_stamp` if the token survives. A crash at any point leaves the targets in at least one durable place.
7. **Non-final outcomes** (`unexpected_held`, `pending_clean`, `inconclusive`): append `applied_record_paths` to `awaiting_stamp` and return `stamp_targets = []`.

`CONFIRM_WINDOW_SECONDS = 900` is exported. Malformed episode fields are treated as "no episode" and open a fresh one at `now`, which bounds NFR-001.

## Stamp-pending file — new

`/data/services/felix-deployer/state/rebaseline-stamp-pending.json` is written atomically. It holds `{targets: [...], annotation: {...}, outcome}`.

- **Merge, never overwrite (rev 3).** A new batch is unioned into any existing one. A record that appears in both keeps its latest annotation.
- `pending_stamp()` returns the batch, or `None` when absent.
- `ack_stamp(stamped)` removes **only** the records actually stamped and committed. Failed targets stay, so a partial success never drops them. The file is deleted when it is empty.
- **Idempotent replay (rev 3).** Before stamping, the tick treats a record whose `rebaseline:` block already equals the annotation as stamped, so it is acknowledged with no commit. This covers a crash between commit and acknowledgement.

At the start of every tick, the tick retries any stamp-pending file left by an earlier tick. This covers a crash or a failed commit.

## C5 (alerts) — amended

- `unexpected_held` dispatches **no** alert.
- `unexpected_drift` dedupe keys on `alert_key`, the set, scoped to the **token** (NFR-003). Keys persist for the token's life and are not cleared when an episode closes. A different set on the same token alerts once.
- A legacy bare `unexpected_drift` marker from a v1 token is ignored. Worst case, one repeat alert per in-flight token at upgrade.

## #688 (record stamp) — amended

- The tick stamps exactly the engine's `stamp_targets`, in one second commit. The SHA joins `own_commit_shas` before the watermark advances, as in v1. The tick then calls `ack_stamp()`.
- Records applied on ticks with a non-final outcome are stamped later, by the tick that reaches the final outcome. This also changes v1 for `pending_clean` and `inconclusive`, which used to be stamped on the apply tick.

## Schema

`deploys/schema/manifest-v1.schema.json`, `properties.rebaseline`: add the optional `held_then_cleared` (boolean) and `held_since_utc` (ISO string). The block stays `additionalProperties: false`. `unexpected_held` is never stamped, so the outcome enum is unchanged.

## Revision 4 (2026-11-30): post-merge review fold-in

Sources: the Codex post-merge review (gpt-6.1-sol) and the mission review (Claude Fable 5.2). The lead accepted these; implemented on `fix/rebaseline-cutover-writer-pause`. Where this section conflicts with the clauses above, this section wins.

- **Window**: `CONFIRM_WINDOW_SECONDS = 840` (14 min). With the `OnUnitActiveSec=5min` timer (about 5–6 min ticks), a persisting drift alerts on the third tick, at about 15–18 min, within NFR-001's 20 min.
- **Audit push (new)**: `expected_drift.py`, the #862 push filter `audit.sh` consults, withholds the push for:
  - (a) fresh expected baselines minus pinned ones;
  - (b) an open episode's `episode_unexpected`, while that episode is inside the window;
  - (c) every drifted baseline **except pinned baselines and IOC (non-baseline) records**, while a pending token is fresh (`pending_since_utc` less than the window old) and no episode is open.

  After the window, pushes resume. Any error or malformed field withholds nothing extra. felix-deployer's own window alert is the authority for drift on a pending rebaseline. This closes the gap where the reconcile audit itself paged during a hold, including on the first tick.
- **Skipped ticks (new)**: `expired_episode_alert()` returns the alert key and set for an open episode that has passed the window. The tick calls it when it skips reconcile (lock busy, checkout-advance failure), then dispatches and records the alert through `record_alert`.
- **Alert before stamp**: the tick dispatches the rebaseline alert before the stamp commit and push.
- **Durability**: `reconcile` writes this tick's `applied_record_paths` into `awaiting_stamp` before running the audit; a runner exception becomes `inconclusive`. `ack_stamp(stamped, token_path=…)` also retires acknowledged records from the token's `awaiting_stamp`. A carried-over target already in stamp-pending is not handed off again.
- **Stamp-pending format**: `{schema_version, outcome, targets, records: {path: rebaseline block}}` (per-record; read only through `pending_stamp()`).
- **Retry timing**: leftover stamp-pending records are retried **after the git pull or advance, before the queue**, not at tick start (C4: the stamp commit sits on the post-pull head).
- **Fail closed on write failure**: if the episode can't be saved (`write_token` returns False), reconcile returns `unexpected_drift`.
- **Malformed `pinned_unexpected`**: kept verbatim. All drift is treated as unexpected (held, then alerted); never silently dropped.
- **Provenance after alert**: escalating to `unexpected_drift` drops `episode_provenance` and sets `episode_alerted`, a v2 field carried by `observe`. Later records on that token are not stamped `held_then_cleared`.
- **Far-future clamp**: the inconclusive path clamps a far-future `episode_since_utc` the same way the conclusive path does.
- **Equal-but-dirty records**: the record is reset to HEAD and re-stamped before the commit, so unrelated working-tree edits never ride the stamp commit.
- **Not changed (accepted)**: alert dedupe keys stay token-scoped (v1 behaved the same; NFR-003).
- **Shared deadline (rev 4, Codex re-check)**: an episode opened while its pending token is still fresh (`now − pending_since_utc < W`) starts at `pending_since_utc`, not at `now`. The pre-episode push blanket (c) and the episode window (b) therefore end together at `pending_since_utc + W`, and suppression never exceeds one window from the deploy. A drift first seen on a stale token gets a full window from `now`.
- **Acknowledgement retirement**: `ack_stamp` keeps a stamp-pending entry whenever retiring it from the token's `awaiting_stamp` fails, and the next tick retries.
- **Accepted limitation (documented, not fixed)**: if `write_token` fails while queuing this tick's applied paths *and* the audit then kills or hangs the process, those paths can be lost. That takes two failures at once (state-dir write failure plus a process kill); judged improbable (Kent's "practical, not edge cases" rule). The record keeps its manifest-applied state and can be re-stamped by hand.
- **Pre-audit anchor**: reconcile reads the clock *before* running the audit and uses that reading to decide token freshness and the episode start, so an audit that straddles the freshness deadline cannot open a second window. `last_check_utc` still records post-audit time.
