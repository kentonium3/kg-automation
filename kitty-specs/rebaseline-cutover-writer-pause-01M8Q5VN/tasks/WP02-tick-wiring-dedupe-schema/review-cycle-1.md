---
affected_files: []
cycle_number: 1
mission_slug: rebaseline-cutover-writer-pause-01M8Q5VN
reproduction_command:
reviewed_at: '2026-11-30T23:21:16Z'
reviewer_agent: claude:claude-fable-5-2:reviewer-renata
wp_id: WP02
---

# WP02 review cycle 1 — changes requested

Reviewer: reviewer-renata on Claude Fable 5.2 (`claude-fable-5-2`), 2026-11-30. Implementer: python-pedro on Claude Opus 5.5. Reviewed commit `78f7d03b4` (range `f251a26de..78f7d03b4`).

Gate, run by the reviewer in the lane worktree: `make test` 11246 passed, 834 skipped, 1 xfailed; `validate_docs` OK; `validate_architecture_data --strict` OK (0 findings). The gate is green. The rejection is for one durability defect.

## Issue 1 (MEDIUM, blocking): an uncommitted stamp is acknowledged as "already stamped"

`_stamp_pending_records` (`scripts/deploy/felix-deployer/_tick.py`) decides idempotent replay by reading the **working-tree** file:

```python
if isinstance(current, dict) and current.get("rebaseline") == annotation:
    already.append(rel)
    continue
```

That is true after a crash between commit and ack, which is the case the contract names. It is also true when the stamp was written but **never committed**:

- `git commit` (or `git add`) fails and the restore `git checkout HEAD -- <paths>` fails too. These share causes: a stale `.git/index.lock` or a full disk fails both.
- the process is killed between `stamp_rebaseline` and the commit.

On the next tick the record equals its annotation, so it is acked with no commit. The committed record never carries the outcome (FR-005), the stamp-pending entry is gone so nothing retries, and the checkout keeps a dirty tracked file under `deploys/applied/*.yaml`. This breaks T009 step 4 ("ack only the records that were stamped **and committed** ... failures stay pending") and the contract's `ack_stamp` clause.

Reproduced on the tick path with the WP's own fixture (commit and checkout both return 128 on tick 1, git healthy on tick 2): after tick 2 `pending_stamp()` is `None`, there are no stamp commits, and the fake's HEAD copy of the record has no `rebaseline` block.

```python
def test_uncommitted_stamp_is_not_acked_without_a_commit(world, monkeypatch):
    w = world; git = w["git"]
    w["seed_token"](); rel = w["queue"]("0299-probe")
    state = {"broken": True}
    def _g(args, cwd):
        if state["broken"] and args[0] in ("commit", "checkout"):
            return _Proc(128, stderr="index.lock exists")
        return git(args, cwd)
    monkeypatch.setattr(tick, "_git", _g)
    w["run"](0, _Audit([EXPECTED]))
    assert rebaseline.pending_stamp()["targets"] == [rel]
    state["broken"] = False
    w["run"](360, _Audit([]))
    assert "rebaseline" in yaml.safe_load(git.head[rel])   # fails today
    assert len(git.stamp_commits()) == 1
    assert rebaseline.pending_stamp() is None
```

**Fix**: treat a record as already stamped only when it equals the annotation **and** is clean against HEAD (for example `git diff --quiet HEAD -- <rel>` through `_git`). When it is equal but dirty, skip the rewrite and put it in the list that gets added and committed, so it lands in the one stamp commit and is acked only after that commit succeeds. Add the test above. The `_Git` fake needs a `diff` verb that compares the file with `self.head`; keep the existing crash-after-commit test green (equal and clean, so no new commit).

## Non-blocking notes (no change required to pass)

1. **C4, leftover-retry path.** The early retry's SHA does reach `own_commit_shas` before the watermark write, and `own_commit_shas` is now declared before the retry. It still depends on the rebaseline block reaching the watermark write. `test_leftover_stamp_is_retried_at_tick_start_before_the_queue` makes `reconcile` raise, so in that test the watermark is never written. `deploys/applied/*.yaml` is an audited-surface glob, so that stamp commit is re-observed next tick and opens a token. It is not a feedback loop: the token has no applied records, so its final outcome has empty `stamp_targets` and makes no commit. v1 has the same exposure for `deploy(applied)` commits. Worth one sentence in the docstring.
2. **Retry after the advance, not before the pull.** Sound, for the reason given in the code comment. It differs from the contract's "at the start of every tick", and a failed advance skips the retry for that tick. WP03's docs should say so.
3. **Missing file → ack + log.** Accepted. The record is written and committed by the deployer in the same checkout before its path is ever queued, and the checkout only fast-forwards `main`. A path can be absent later only if the record was removed upstream or the checkout was reset, and neither can be stamped.
4. `notify.py`, the comment above `alerts_emitted.append(key)`, still says the caller persists through `rebaseline.write_token`. It is now `rebaseline.record_alert`.

## Checks that passed

- `unexpected_held` dispatches no alert; persisting drift alerts once per set, including across sets on one token; a legacy bare marker does not suppress.
- `_tick.py` has no `write_token` / `clear_token` call and never opens the token or stamp-pending file; dedupe persists through `rebaseline.record_alert`. The out-of-map edit to `rebaseline.py` is justified and has a production caller.
- Partial `stamp_rebaseline` failure and a commit failure with a working restore keep targets pending; crash after commit replays with no new commit.
- Schema: two optional keys added, `additionalProperties: false` kept, unknown keys still rejected (schema test and `stamp_rebaseline` test).

## Anti-pattern checklist

1. Dead code: PASS. 2. Synthetic fixture: PASS (real tick, engine and notify). 3. Silent empty return: PASS. 4. FR coverage: PASS (FR-005). 5. Frozen surface: PASS. 6. Locked decision: **FAIL** (Issue 1: ack without commit). 7. Shared-file ownership: PASS (`rebaseline.py` rationale recorded in the docstring; WP01 is approved and merged into this lane). 8. Production fragility: PASS (no new `raise`).
