# Data Model: Rebaseline survives the cutover writer pause

The baseline is `kitty-specs/auto-rebaseline-on-deploy-01KVAYJN/data-model.md`. Only the deltas are listed here.

> **Revision 2 (2026-11-30)**, after the post-plan review. The window is per **episode**, not per set. Held baselines are **pinned**. The engine owns all state. Deferred stamps survive a crash.

## Entity: Rebaseline-Pending Token (extended)

Path is unchanged. `schema_version` stays `1`. All new fields are optional, and **`observe` preserves them on merge**.

| Field | Type | Notes |
|-------|------|-------|
| `episode_since_utc` | ISO-8601 str | First observation of a non-empty unexpected set in the open episode. The window is measured from here and **never moves** while the episode is open. |
| `episode_unexpected` | list[str] | Union of the unexpected baselines seen during the open episode. |
| `pinned_unexpected` | list[str] | Every baseline ever held on this token. Subtracted from `expected_baselines` for the token's life, so a later fold cannot make held evidence "expected". |
| `episode_provenance` | object | `{held_since_utc, held_unexpected}` of the last closed episode. Feeds the final stamp. |
| `awaiting_stamp` | list[str] | Repo-relative applied-record paths queued on non-final outcomes. |
| `alerts_emitted` | list[str] | Gains set-keyed entries, `unexpected_drift:<sorted,baselines>`. The bare legacy `unexpected_drift` is ignored. |

## Entity: Stamp-pending file (new)

`/data/services/felix-deployer/state/rebaseline-stamp-pending.json`, written atomically and owned by the engine.

| Field | Notes |
|-------|-------|
| `outcome` | The final outcome being stamped. |
| `targets` | Repo-relative applied-record paths. |
| `annotation` | The `rebaseline:` block to write, including optional `held_then_cleared` / `held_since_utc`. |

Lifecycle: the engine writes it on a final outcome. The tick stamps and commits, then calls `ack_stamp()`, which deletes it. Any tick that finds it present retries the stamp first.

## Entity: Rebaseline Outcome (extended)

| `outcome` | Alerts? | Stamps? |
|-----------|---------|---------|
| `unexpected_held` (**new**: open episode, inside the window) | no | no; records queued |
| `unexpected_drift` (the episode has lasted the full window) | yes, once per set | yes |
| `completed` / `cleared_clean` / `failed` | as v1 | yes, with provenance if an episode preceded |
| `pending_clean` / `inconclusive` | as v1 | **no**; records queued until a final outcome (a change from v1) |

## State machine (per reconcile)

`D` = drifted, `E_eff = expected − pinned`, `U = D − E_eff`, `t0` = `episode_since_utc`, `W` = 900 s.

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Episode: U ≠ ∅ (t0 = now, pin U)
    Episode --> Episode: U ≠ ∅ and now−t0 < W (t0 unchanged, pin U)
    Episode --> Alerted: U ≠ ∅ and now−t0 ≥ W → unexpected_drift
    Episode --> Pending: U = ∅ (close, keep provenance)
    Episode --> Episode: inconclusive, now−t0 < W (no change)
    Episode --> Alerted: inconclusive, now−t0 ≥ W (fail closed)
    Alerted --> Alerted: same set (deduped)
    Alerted --> Alerted: new set (one new alert)
    Alerted --> Pending: U = ∅ (close; set keys persist for token life)
    Pending --> Done: D ⊆ E_eff → completed / cleared_clean / failed
```

**Security invariant**: while any baseline outside `E_eff` keeps drifting, the episode stays open and its start never moves. An alert therefore fires on the first tick at or after 15 minutes, whatever the set does: alternating, growing, or overlapping with new deploys.

## Applied record annotation (schema change)

`deploys/schema/manifest-v1.schema.json`, `properties.rebaseline`, gains the optional `held_then_cleared` (boolean) and `held_since_utc` (string). `additionalProperties: false` is kept.
