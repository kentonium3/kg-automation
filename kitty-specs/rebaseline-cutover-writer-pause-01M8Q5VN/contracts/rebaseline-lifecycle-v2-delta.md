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
