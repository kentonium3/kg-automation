"""The office4 producer's record and upload, exercised rather than read
(WP01 T002-T004, T006; contract rev 2 §1, §2; data-model rev 2).

Every negative assertion is paired with a positive control on the same fixture.
"""

from __future__ import annotations

import datetime as dt

import pytest

from tests.office4.backup.conftest import (
    FAILURE_REASON_CODES,
    FAKE_PASSWORD,
    INTERIM_SNAPSHOT,
    RECORD_KEYS,
    SCRIPT,
    SFTP_DF_AVAIL_BYTES,
    ProducerHarness,
)

UPLOAD_BATCH_OPS = ["put", "chmod", "rename"]


def _iso(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _recent() -> str:
    return _iso(dt.datetime.now(dt.UTC) - dt.timedelta(days=2))


def _upload_batch(result) -> list[str]:  # type: ignore[no-untyped-def]
    batches = [b for b in result.sftp_batches if "last-backup.json" in b]
    assert len(batches) == 1, result.sftp_batches
    return [ln.strip() for ln in batches[0].splitlines() if ln.strip()]


# --- happy path, true UTC (P4) ---------------------------------------------


@pytest.mark.parametrize(("restic_time", "utc"), [
    ("2026-12-03T03:31:07.123-05:00", "2026-12-03T08:31:07Z"),
    ("2026-07-03T03:31:07.123456789-04:00", "2026-07-03T07:31:07Z"),
])
def test_snapshot_time_is_true_utc(producer: ProducerHarness, restic_time: str, utc: str) -> None:
    r = producer.run(FAKE_SNAPSHOT_TIME=restic_time)
    assert r.returncode == 0, r.stderr
    assert r.record is not None
    assert r.record["snapshot_timestamp_utc"] == utc
    # Control: the naive office2 derivation (strip fraction, append Z) differs.
    naive = restic_time.split(".")[0] + "Z"
    assert r.record["snapshot_timestamp_utc"] != naive


def test_unparseable_snapshot_time_is_null_never_faked(producer: ProducerHarness) -> None:
    r = producer.run(FAKE_SNAPSHOT_TIME="not-a-time")
    assert r.record is not None and r.record["snapshot_timestamp_utc"] is None
    control = producer.run()
    assert control.record is not None and control.record["snapshot_timestamp_utc"] is not None


def test_happy_path_record(producer: ProducerHarness) -> None:
    r = producer.run()
    assert r.returncode == 0, r.stderr
    rec = r.record
    assert rec is not None
    assert rec["producer"] == "office4-restic-backup"
    assert rec["schema_version"] == 1
    assert rec["restic_exit_code"] == 0
    assert rec["prune_exit_code"] == 0
    assert rec["failure_reason"] is None
    assert rec["files_processed"] == 1015
    assert rec["source_roots_present"] is True
    assert rec["repo_fs_free_bytes"] == SFTP_DF_AVAIL_BYTES
    assert rec["repo_size_bytes"] == 123456789
    assert rec["upload_ok"] is True
    assert isinstance(rec["script_finished_at_utc"], str)
    assert rec["script_finished_at_utc"].endswith("Z")
    assert r.remote_record == rec
    assert r.remote_mode == 0o640
    assert (producer.record_path.stat().st_mode & 0o777) == 0o640


# --- P3: this run's summary, not ".[0]" -------------------------------------


def test_snapshot_facts_come_from_this_runs_summary(producer: ProducerHarness) -> None:
    # The interim snapshot sorts first and is newest-looking in no way we rely on.
    r = producer.run(FAKE_SNAPSHOT_ID="feedface" * 8, FAKE_FILES="1,2,3")
    rec = r.record
    assert rec is not None
    assert rec["snapshot_id"] == "feedface" * 8
    assert rec["snapshot_id"] != INTERIM_SNAPSHOT["id"]
    assert rec["files_processed"] == 6
    assert rec["snapshot_count"] == 2, "counts both path groups for host Office4"
    assert rec["snapshot_timestamp_utc"] == "2026-12-03T08:31:07Z"


def test_snapshot_count_only_counts_host_office4(producer: ProducerHarness) -> None:
    other = {**INTERIM_SNAPSHOT, "id": "0" * 64, "short_id": "00000000", "hostname": "office2"}
    producer.set_snapshots([INTERIM_SNAPSHOT, other])
    r = producer.run()
    assert r.record is not None and r.record["snapshot_count"] == 2
    counted = [c for c in r.restic("snapshots") if "--host" in c]
    assert counted and all(c[c.index("--host") + 1] == "Office4" for c in counted)


def test_source_root_absent_from_snapshot_paths_is_false(producer: ProducerHarness) -> None:
    r = producer.run(FAKE_SNAPSHOT_PATHS="/home/kgale/repos")
    assert r.record is not None and r.record["source_roots_present"] is False
    control = producer.run()
    assert control.record is not None and control.record["source_roots_present"] is True


_FORBIDDEN = ("--remove-all", ".[0]", '+ "Z"', '+"Z"', "set -x")


def _forbidden_in(text: str) -> list[str]:
    code = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
    return [tok for tok in _FORBIDDEN if tok in code]


def test_script_never_uses_the_forbidden_derivations() -> None:
    assert _forbidden_in(SCRIPT.read_text()) == []
    # Control: the scan finds the office2 derivations in a script that has them.
    office2_style = 'ts=$(jq -r \'.[0].time | . + "Z"\')\nrestic unlock --remove-all\n'
    assert _forbidden_in(office2_style) == ["--remove-all", ".[0]", '+ "Z"']


# --- integrity (P7) -----------------------------------------------------------


def test_previous_failure_forces_a_check_and_a_pass_clears_it(producer: ProducerHarness) -> None:
    producer.write_previous_record(integrity_check_passed=False, last_integrity_check_utc=_recent())
    r = producer.run(FAKE_DOW="1", FAKE_RESTIC_CHECK_RC="0")
    rec = r.record
    assert rec is not None
    assert rec["integrity_check_run"] is True
    assert len(r.restic("check")) == 1
    assert rec["integrity_check_passed"] is True
    assert rec["last_integrity_check_utc"] != _recent()


def test_previous_failure_stays_false_when_the_retry_fails(producer: ProducerHarness) -> None:
    last = _recent()
    producer.write_previous_record(integrity_check_passed=False, last_integrity_check_utc=last)
    r = producer.run(FAKE_DOW="1", FAKE_RESTIC_CHECK_RC="1")
    rec = r.record
    assert rec is not None
    assert rec["integrity_check_run"] is True
    assert rec["integrity_check_passed"] is False
    assert rec["last_integrity_check_utc"] == last, "a failure never advances the timestamp"
    assert r.returncode == 0, "integrity pages under its own key, not the exit code"


@pytest.mark.parametrize(("retry_rc", "passed"), [("1", False), ("0", True)])
def test_a_retry_after_a_subset_failure_reads_all_data(producer: ProducerHarness,
                                                       retry_rc: str, passed: bool) -> None:
    """F3 (post-merge): Sunday's rotating subset finds damage; Monday's retry must
    read ALL data, not a different eighth, before it may clear the failure."""
    producer.write_previous_record(integrity_check_passed=True, last_integrity_check_utc=_recent())
    sunday = producer.run(FAKE_DOW="7", FAKE_ISO_WEEK="49", FAKE_RESTIC_CHECK_RC="1")
    (sun_call,) = sunday.restic("check")
    assert "--read-data-subset=2/8" in sun_call, "Sunday's subset is unchanged"
    assert sunday.record is not None and sunday.record["integrity_check_passed"] is False
    last = sunday.record["last_integrity_check_utc"]

    monday = producer.run(FAKE_DOW="1", FAKE_ISO_WEEK="50", FAKE_RESTIC_CHECK_RC=retry_rc)
    (mon_call,) = monday.restic("check")
    assert "--read-data" in mon_call
    assert not any(a.startswith("--read-data-subset") for a in mon_call), mon_call
    assert monday.record is not None
    assert monday.record["integrity_check_passed"] is passed
    if passed:
        assert monday.record["last_integrity_check_utc"] != last
    else:
        assert monday.record["last_integrity_check_utc"] == last


def test_recent_pass_on_a_weekday_skips_the_check_and_carries(producer: ProducerHarness) -> None:
    """Control for the forced run: same fixture with a previous pass is NOT run."""
    last = _recent()
    producer.write_previous_record(integrity_check_passed=True, last_integrity_check_utc=last)
    r = producer.run(FAKE_DOW="1")
    rec = r.record
    assert rec is not None
    assert r.restic("check") == []
    assert rec["integrity_check_run"] is False
    assert rec["integrity_check_passed"] is True
    assert rec["last_integrity_check_utc"] == last


def test_a_failure_is_sticky_through_a_run_that_cannot_check(producer: ProducerHarness) -> None:
    """A backup failure exits before the check: false must carry, not reset."""
    last = _recent()
    producer.write_previous_record(integrity_check_passed=False, last_integrity_check_utc=last)
    r = producer.run(FAKE_RESTIC_BACKUP_RC="1")
    rec = r.record
    assert rec is not None
    assert r.restic("check") == []
    assert rec["integrity_check_passed"] is False
    assert rec["last_integrity_check_utc"] == last
    # Control: a previous pass carries as true on the same failing path.
    producer.write_previous_record(integrity_check_passed=True, last_integrity_check_utc=last)
    r2 = producer.run(FAKE_RESTIC_BACKUP_RC="1")
    assert r2.record is not None and r2.record["integrity_check_passed"] is True


@pytest.mark.parametrize("last", [None, "garbage", "2026-01-01T00:00:00Z"])
def test_absent_invalid_or_old_last_check_forces_a_run(producer: ProducerHarness, last) -> None:  # type: ignore[no-untyped-def]
    producer.write_previous_record(integrity_check_passed=True, last_integrity_check_utc=last)
    r = producer.run(FAKE_DOW="1")
    assert len(r.restic("check")) == 1
    assert r.record is not None and r.record["integrity_check_run"] is True


def test_no_previous_record_and_no_check_is_null(producer: ProducerHarness) -> None:
    """No record at all forces a run (absent timestamp); a failing check is false.
    The null case is the not-run path with no previous value: a backup failure."""
    r = producer.run(FAKE_RESTIC_BACKUP_RC="1")
    assert r.record is not None and r.record["integrity_check_passed"] is None
    assert r.record["last_integrity_check_utc"] is None
    r2 = producer.run()
    assert r2.record is not None and r2.record["integrity_check_passed"] is True


@pytest.mark.parametrize(("week", "n"), [("49", 2), ("08", 1), ("01", 2), ("15", 8)])
def test_sunday_rotates_the_read_data_subset(producer: ProducerHarness, week: str, n: int) -> None:
    producer.write_previous_record(integrity_check_passed=True, last_integrity_check_utc=_recent())
    r = producer.run(FAKE_DOW="7", FAKE_ISO_WEEK=week)
    (call,) = r.restic("check")
    assert f"--read-data-subset={n}/8" in call
    # Control: the same fixture on a Monday does not run it.
    assert producer.run(FAKE_DOW="1", FAKE_ISO_WEEK=week).restic("check") == []


def test_oversized_previous_record_is_ignored(producer: ProducerHarness) -> None:
    producer.state.mkdir(parents=True, exist_ok=True)
    producer.record_path.write_text('{"integrity_check_passed": false, "pad": "' + "x" * 70000 + '"}')
    r = producer.run(FAKE_RESTIC_BACKUP_RC="1")
    assert r.record is not None and r.record["integrity_check_passed"] is None
    # Control: the same document without the padding is read, and false carries.
    producer.record_path.write_text('{"integrity_check_passed": false}')
    r2 = producer.run(FAKE_RESTIC_BACKUP_RC="1")
    assert r2.record is not None and r2.record["integrity_check_passed"] is False


# --- preflight, backup failure, exit codes (P1, P10) ------------------------


def test_unreadable_password_records_sentinels_and_still_uploads(producer: ProducerHarness) -> None:
    r = producer.run(RESTIC_PASSWORD_FILE=str(producer.tmp / "missing-password"))
    rec = r.record
    assert rec is not None
    assert r.returncode == 2
    assert rec["restic_exit_code"] == 127
    assert rec["prune_exit_code"] == 127
    assert rec["failure_reason"] == "password_unreadable"
    assert rec["snapshot_timestamp_utc"] is None
    assert r.restic("backup") == []
    assert len(_upload_batch(r)) == 3, "upload attempted on a preflight failure"
    assert r.remote_record == rec
    # Control: the same harness with the password present succeeds.
    assert producer.run().returncode == 0


def test_unreachable_office2_is_repo_unreachable(producer: ProducerHarness) -> None:
    r = producer.run(FAKE_SFTP_UNREACHABLE="1")
    rec = r.record
    assert rec is not None
    assert r.returncode == 2
    assert rec["failure_reason"] == "repo_unreachable"
    assert rec["upload_ok"] is False
    assert r.restic("backup") == []
    # Control: the same harness with office2 reachable succeeds.
    assert producer.run().returncode == 0


def test_repo_that_will_not_open_is_repo_inaccessible(producer: ProducerHarness) -> None:
    r = producer.run(FAKE_RESTIC_CAT_RC="1")
    rec = r.record
    assert rec is not None
    assert r.returncode == 2
    assert rec["failure_reason"] == "repo_inaccessible"
    assert rec["restic_exit_code"] == 127
    assert rec["upload_ok"] is True
    # Control: the same harness with a repository that opens succeeds.
    assert producer.run().returncode == 0


def test_a_stale_lock_is_cleared_before_the_repository_probe(producer: ProducerHarness) -> None:
    """Review cycle 1, finding 1: an interrupted prune/check leaves an exclusive
    lock. The run must unlock before probing, not wedge on repo_inaccessible."""
    lock = producer.leave_stale_lock()
    r = producer.run(**lock)
    assert r.returncode == 0, r.stderr
    assert r.record is not None and r.record["failure_reason"] is None
    unlock_at = r.restic_calls.index(r.restic("unlock")[0])
    cat_at = r.restic_calls.index(r.restic("cat")[0])
    assert unlock_at < cat_at
    assert not any("--remove-all" in c for c in r.restic("unlock"))


def test_a_lock_unlock_cannot_clear_still_reads_inaccessible(producer: ProducerHarness) -> None:
    """Control on the same fixture: the lock knob really does block the probe
    when unlock fails (a live lock), so the pass above is the reorder's doing."""
    lock = producer.leave_stale_lock()
    r = producer.run(FAKE_RESTIC_UNLOCK_RC="1", **lock)
    assert r.returncode == 2
    assert r.record is not None and r.record["failure_reason"] == "repo_inaccessible"
    assert r.restic("backup") == []


def test_backup_failure(producer: ProducerHarness) -> None:
    r = producer.run(FAKE_RESTIC_BACKUP_RC="1")
    rec = r.record
    assert rec is not None
    assert r.returncode == 1
    assert rec["restic_exit_code"] == 1
    assert rec["failure_reason"] == "backup_failed"
    assert rec["prune_exit_code"] == 127
    assert r.restic("forget") == []
    assert rec["snapshot_id"] is None and rec["files_processed"] is None


@pytest.mark.parametrize("overrides", [
    {"FAKE_RESTIC_NO_SUMMARY": "1"},
    {"FAKE_RESTIC_NO_SUMMARY": "1", "FAKE_RESTIC_BACKUP_RC": "3"},
    {"FAKE_SNAPSHOT_ID": "NOT-HEX"},
])
def test_no_identified_snapshot_is_a_failed_backup(producer: ProducerHarness,
                                                   overrides: dict[str, str]) -> None:
    """Review cycle 1, finding 2 (P6, P10): rc 0/3 without a usable summary
    produced no snapshot this run can name, so no prune and no exit 0."""
    r = producer.run(**overrides)
    rec = r.record
    assert rec is not None
    assert r.returncode == 1
    assert rec["failure_reason"] == "backup_failed"
    assert rec["prune_exit_code"] == 127
    assert r.restic("forget") == []
    assert rec["snapshot_id"] is None
    # Control: the same fixture with a usable summary is a clean run.
    control = producer.run()
    assert control.returncode == 0
    assert control.record is not None and control.record["failure_reason"] is None
    assert len(control.restic("forget")) == 1


def test_backup_rc3_is_incomplete_keeps_the_snapshot_and_fails(producer: ProducerHarness) -> None:
    """F1 (post-merge): restic exit 3 means some source files could not be read.
    The snapshot is usable, so it is kept and retention still runs, but the run
    is a failure: ``backup_incomplete``, exit 1, and the unreadable count."""
    r = producer.run(FAKE_RESTIC_BACKUP_RC="3", FAKE_RESTIC_ERRORS="2")
    rec = r.record
    assert rec is not None
    assert r.returncode == 1, r.stderr
    assert rec["restic_exit_code"] == 3
    assert rec["failure_reason"] == "backup_incomplete"
    assert rec["unreadable_count"] == 2
    assert rec["snapshot_id"] is not None, "the incomplete snapshot is still recorded"
    assert rec["prune_exit_code"] == 0
    (forget,) = r.restic("forget")
    for arg in ("--host", "Office4", "--group-by", "host", "--keep-daily", "7", "--keep-weekly",
                "4", "--keep-monthly", "6", "--keep-yearly", "1", "--prune"):
        assert arg in forget
    # restic's error lines still reach the journal (stderr).
    assert r.stderr.count('"message_type": "error"') == 2
    # Control: the same fixture with rc 0 and no errors is a clean run.
    c = producer.run()
    assert c.returncode == 0
    assert c.record is not None
    assert c.record["failure_reason"] is None
    assert c.record["unreadable_count"] == 0
    assert len(c.restic("forget")) == 1


def test_unreadable_count_is_null_when_backup_never_ran(producer: ProducerHarness) -> None:
    r = producer.run(FAKE_RESTIC_CAT_RC="1")
    assert r.record is not None and r.record["unreadable_count"] is None
    c = producer.run()
    assert c.record is not None and c.record["unreadable_count"] == 0


def test_prune_failure_exits_1_but_the_run_completed(producer: ProducerHarness) -> None:
    r = producer.run(FAKE_RESTIC_FORGET_RC="1")
    rec = r.record
    assert rec is not None
    assert r.returncode == 1
    assert rec["prune_exit_code"] == 1
    assert rec["failure_reason"] is None


def test_unlock_never_removes_all_and_its_failure_is_not_fatal(producer: ProducerHarness) -> None:
    r = producer.run(FAKE_RESTIC_UNLOCK_RC="1")
    (unlock,) = r.restic("unlock")
    assert "--remove-all" not in unlock
    assert r.returncode == 0


def test_failed_measurements_are_null(producer: ProducerHarness) -> None:
    r = producer.run(FAKE_RESTIC_STATS_FAIL="1", FAKE_SFTP_DF_FAIL="1")
    rec = r.record
    assert rec is not None
    assert rec["repo_size_bytes"] is None
    assert rec["repo_fs_free_bytes"] is None
    assert r.returncode == 0
    r2 = producer.run(FAKE_RESTIC_SNAPSHOTS_FAIL="1")
    assert r2.record is not None and r2.record["snapshot_count"] is None
    assert r2.record["snapshot_timestamp_utc"] is None


def test_df_batch_targets_the_repository(producer: ProducerHarness) -> None:
    r = producer.run()
    assert any(b.strip() == "df /repo" for b in r.sftp_batches)


# --- upload (§2) ----------------------------------------------------------------


def test_upload_batch_is_put_chmod_rename_with_no_rm(producer: ProducerHarness) -> None:
    r = producer.run()
    lines = _upload_batch(r)
    assert [ln.split()[0] for ln in lines] == UPLOAD_BATCH_OPS
    assert lines[0].endswith(" /state/last-backup.json.tmp")
    assert lines[1] == "chmod 640 /state/last-backup.json.tmp"
    assert lines[2] == "rename /state/last-backup.json.tmp /state/last-backup.json"
    assert not any(ln.split()[0] in ("rm", "-rm") for b in r.sftp_batches for ln in b.splitlines()
                   if ln.strip())


def test_upload_failure_marks_local_record_and_keeps_exit_code(producer: ProducerHarness) -> None:
    r = producer.run(FAKE_SFTP_FAIL_PUT="1")
    assert r.record is not None and r.record["upload_ok"] is False
    assert r.returncode == 0, "upload failure does not change the exit code"
    assert r.remote_record is None
    r2 = producer.run(FAKE_SFTP_FAIL_PUT="1", FAKE_RESTIC_BACKUP_RC="1")
    assert r2.returncode == 1 and r2.record is not None and r2.record["upload_ok"] is False


@pytest.mark.parametrize("knob", ["FAKE_SFTP_FAIL_CHMOD", "FAKE_SFTP_FAIL_RENAME"])
def test_a_failed_chmod_or_rename_is_a_failed_upload(producer: ProducerHarness, knob: str) -> None:
    """Contract §2: no fallback. A later batch step failing leaves office2's
    record untouched and marks the local record upload_ok false."""
    first = producer.run()
    assert first.remote_record is not None and first.record is not None
    assert first.record["upload_ok"] is True
    r = producer.run(**{knob: "1"})
    assert r.record is not None and r.record["upload_ok"] is False
    assert r.returncode == 0
    assert r.remote_record == first.remote_record, "the previous upload is not replaced"
    assert all(ln.split()[0] != "rm" for b in r.sftp_batches for ln in b.splitlines() if ln.strip())


def test_a_second_upload_replaces_the_first(producer: ProducerHarness) -> None:
    first = producer.run(FAKE_SNAPSHOT_ID="11111111" * 8)
    assert first.remote_record is not None and first.remote_record["snapshot_id"] == "11111111" * 8
    second = producer.run(FAKE_SNAPSHOT_ID="22222222" * 8)
    assert second.remote_record is not None and second.remote_record["snapshot_id"] == "22222222" * 8
    assert not (producer.jail / "state" / "last-backup.json.tmp").exists()


# --- static key set and secrets (§2, P9) -------------------------------------


@pytest.mark.parametrize("overrides", [
    {},
    {"RESTIC_PASSWORD_FILE": "/nonexistent/pw"},
    {"FAKE_SFTP_UNREACHABLE": "1"},
    {"FAKE_RESTIC_CAT_RC": "1"},
    {"FAKE_RESTIC_BACKUP_RC": "1"},
    {"FAKE_RESTIC_FORGET_RC": "1", "FAKE_SFTP_FAIL_PUT": "1"},
])
def test_key_set_is_static(producer: ProducerHarness, overrides: dict[str, str]) -> None:
    r = producer.run(**overrides)
    assert r.record is not None
    assert set(r.record) == RECORD_KEYS
    assert len(RECORD_KEYS) == 18
    assert r.record["failure_reason"] is None or r.record["failure_reason"] in FAILURE_REASON_CODES
    for key in ("restic_exit_code", "prune_exit_code"):
        assert isinstance(r.record[key], int) and not isinstance(r.record[key], bool)


def test_killed_run_is_unclassified(producer: ProducerHarness) -> None:
    """A run stopped by SIGTERM still writes a record, and it is not clean."""
    r = producer.run(FAKE_RESTIC_BACKUP_RC="0", FAKE_KILL_ON="forget")
    assert r.record is not None
    assert r.returncode != 0
    assert r.record["failure_reason"] == "unclassified"
    assert producer.run().record["failure_reason"] is None  # type: ignore[index]


def test_password_never_appears_in_output_or_record(producer: ProducerHarness) -> None:
    for overrides in ({}, {"FAKE_RESTIC_CAT_RC": "1"}, {"FAKE_RESTIC_BACKUP_RC": "1"}):
        r = producer.run(**overrides)
        assert r.restic_calls, "restic ran, so the password file was in play"
        for stream in (r.stdout, r.stderr, r.raw_record, "\n".join(r.sftp_batches)):
            assert FAKE_PASSWORD not in stream
    # Control: the detector does see the secret where it actually is.
    assert FAKE_PASSWORD in producer.password_file.read_text()
