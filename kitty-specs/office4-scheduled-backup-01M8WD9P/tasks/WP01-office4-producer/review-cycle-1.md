---
affected_files: []
cycle_number: 1
mission_slug: office4-scheduled-backup-01M8WD9P
reproduction_command:
reviewed_at: '2026-12-02T23:02:44Z'
reviewer_agent: claude:claude-fable-5-2:reviewer-renata
wp_id: WP01
---

# WP01 review, cycle 1: changes requested

Reviewer: reviewer-renata on Claude Fable 5.2 (implementer: Claude Opus 5.5), 2026-12-02.
Range reviewed: `413094eb7c57..75cf3249c66d`. Tests: `python3 -m pytest tests/office4/backup tests/deploy/test_audited_surface_unit_coverage.py -q` gives 83 passed. `tooling/scripts/validate_architecture_data.py` is clean.

No fail-open path was found: no run that skips or fails the backup can produce a record whose adjudicated keys all read healthy. The two findings below are about a run that stops backing up until someone intervenes, and a run that reports success without a snapshot. Both are small changes in `scripts/office4/backup/office4-backup.sh`.

## Finding 1 (blocking): a stale exclusive lock stops every later run, and `restic unlock` is never reached

`scripts/office4/backup/office4-backup.sh:187` runs `restic cat config` as the preflight. `restic unlock` is at line 195, after it.

`cat` takes a read lock. A stale exclusive lock (left by an interrupted `forget --prune` or `check`) makes it fail, so the script exits 2 with `repo_inaccessible` before the unlock step that would have cleared the lock. Every following night does the same until someone runs `restic unlock` by hand.

Reproduced with the installed restic 0.16.4 on a throwaway local repository (no real host or repository touched):

```
restic check --read-data &   ; kill -9   -> one lock left in repo/locks
restic cat config            -> rc 1: "repository is already locked exclusively by PID ... the `unlock` command can be used to remove stale locks"
restic unlock                -> "successfully removed 1 locks", rc 0
restic cat config            -> rc 0
```

Realistic triggers: office2 reboots or the LAN drops during the nightly prune or the weekly check (restic cannot delete its lock over a dead connection), a power loss on office4, or a SIGKILL after a stop timeout.

The outcome is loud (the record reads unhealthy), not silent. But it turns a recoverable interruption into a permanent outage of the only backup of this machine, and it makes contract P5 dead code in the one case P5 exists for. The cause code is also misleading: the repository is fine.

The WP prompt (step 3 then step 4) prescribes this order, so this is a design defect the implementation inherited, not an implementer deviation.

Requested change:
- Run `restic unlock` after the SFTP reachability probe and before `restic cat config` (or give the `cat config` probe `--no-lock`). Keep unlock failure non-fatal and never `--remove-all`.
- Add a test with a control on the same fixture: a fake repository holding a stale lock makes `cat config` fail until `unlock` has run; the run then completes. Without the reorder the same fixture exits 2. The fake restic needs a lock knob for this (for example, `cat` fails while a lock marker file exists and `unlock` removes it).

## Finding 2 (blocking, small): exit 0 and `failure_reason: null` when the run identified no snapshot

`office4-backup.sh:241-244` and `:300-302`. When restic returns 0 or 3 but no usable summary line reaches `backup-summary.json` (the grep at line 230 matches nothing, or the id fails the hex check), the script still runs `forget --prune`, sets `failure_reason` to null and exits 0.

Observed by running the real script against the fakes with `FAKE_SNAPSHOT_ID=NOT-HEX`: exit 0, `snapshot_id: null`, `snapshot_timestamp_utc: null`, `source_roots_present: null`, `failure_reason: null`, and one `forget` call.

Contract P10 says exit 0 only when the backup produced a snapshot, and P6 as implemented says retention runs only after a backup that produced a snapshot. The record itself stays fail-closed (null anchor, null roots), so office2 will page. But systemd sees success, no restart happens, and the journal shows a clean run.

On the grep filter itself: the pattern is sound against real restic 0.16.4 output (`{"message_type":"summary",...}`, verified), a file name cannot forge a match because JSON escapes its quotes, a mid-run failure gives a non-0/3 exit code, and the summary file is truncated on every run so a stale summary cannot be reused. The gap is only that an empty result is not treated as a failure.

Requested change:
- When rc is 0 or 3 and `SNAPSHOT_ID` is empty, do not exit 0 and do not leave `failure_reason` null. Skip `forget --prune` on that path. `unclassified` is in the closed vocabulary and fits; do not invent a new code without a data-model change.
- Add a test: rc 0 with no summary line (a new fake knob) gives a non-zero exit, a non-null `failure_reason` and no `forget` call. The control is the existing happy path on the same fixture.

## Non-blocking notes (no change required this cycle)

- `tests/office4/backup/test_producer_record.py:245` and `:255` (`repo_unreachable`, `repo_inaccessible`) have no same-fixture positive control in the test body. One line each (`assert producer.run().returncode == 0`) would match the rule the file's docstring states.
- The upload tests prove the batch text and the fake's `os.replace`. A failed `chmod` or `rename` step (as opposed to `put`) is not exercised. A `FAKE_SFTP_FAIL_RENAME` case asserting `upload_ok: false` and an unchanged remote record would cover contract section 2's "no fallback" line directly.
- `office4-backup.service` sets no `PATH`. `restic`, `jq` and `sftp` are all in `/usr/bin` on office4 today, so this works under a lingering user manager. If `/usr/bin/jq` ever goes away, no record is written and the run still exits 0. Worth one line in the WP03 installer's checks, not a WP01 change.
- `network-online.target` does not exist in the user manager, so `Wants=`/`After=` on it do nothing. Harmless: the `repo_unreachable` exit plus `Restart=on-failure` covers a start before the network is up. The contract did not ask for it either way.

## Checked and found correct

- True UTC through `date -u -d`, with `-05:00` and `-04:00` fixtures run through the real `date` and a control against the append-`Z` result.
- Snapshot facts taken from this run's summary and selected by id; `snapshot_count` pinned to `--host Office4` across path groups.
- Integrity result sticky through early exits, a retry after a failure, and the timestamp never advanced by a failed check.
- Upload is `put`, `chmod 640`, `rename`, with no `rm`; local and uploaded records are 0640; one static `jq -n` gives the same 17 keys on every path.
- `restic unlock` without `--remove-all`; `--host Office4` on backup, forget and the count.
- No secret, environment dump or xtrace in any output.
- Unit `ExecStart` and environment match the contract and the script's variable names.
- `non_office2_units` is exact-path, cites ADR-0008, is kept apart from `system_scope_units`, is covered by the liveness test, and has a control proving an unlisted office4 unit still fails the default-deny. The office2 guard is not weakened.
- The three additions: the `ls /repo` probe is a sound way to separate unreachable from inaccessible; the TERM/INT trap exits 143 with `unclassified` and is tested with a control; the grep filter is covered above.

## Anti-pattern checklist

1. Dead code: PASS (subject to finding 1: the unlock step is unreachable in the stale-exclusive-lock case).
2. Synthetic-fixture test: PASS. Every record test runs the real script.
3. Silent empty return: PASS. The soft failures are measurements that the contract defines as null.
4. FR coverage: PASS.
5. Frozen surface: PASS.
6. Locked decision: FAIL on P10 (finding 2).
7. Shared-file ownership: PASS. `audited-surfaces.json` and the unit-coverage test are WP01-owned in this mission.

Dependency note: WP02 depends on WP01 and should rebase after the fix. The conftest fixture API that WP02 imports does not need to change, only gain knobs.
