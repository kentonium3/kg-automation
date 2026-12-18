"""#1181: the backup-drive startup recovery job, driven only against fakes.

Every branch of backup-drive-recover.sh runs against a fake sysfs/dev/proc
root (fake_sysfs.py) with PATH stubs. The kernel's reaction to a reset is
simulated by the fake ``sleep`` hook (conftest.SLEEP_HOOK).
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from . import fake_sysfs
from .conftest import RECOVER_SCRIPT, FakeEnv, sleep_states, status

PORT4 = "sys/devices/pci0000:00/0000:00:14.0/usb4/4-0:1.0/usb4-port3"
PORT3 = "sys/devices/pci0000:00/0000:00:14.0/usb3/3-0:1.0/usb3-port10"


def _writes(stdout: str) -> list[tuple[str, str]]:
    """The sysfs writes the script announced, in order: (value, path)."""
    return [(m.group(1), m.group(2))
            for m in re.finditer(r"^\S* ?\+ echo (\S+) > (\S+)$", stdout, re.M)]


def _real(fe: FakeEnv, rel: str) -> str:
    return os.path.realpath(fe.root / rel)


def _mount(fe: FakeEnv, fstype: str) -> None:
    (fe.state / "mounted").write_text(fstype + "\n")


def _no_resets(fe: FakeEnv, stdout: str) -> None:
    assert fe.calls_to("usbreset") == []
    assert _writes(stdout) == []


# --- step 0 -----------------------------------------------------------------


def test_already_mounted_is_a_no_op(office2: FakeEnv) -> None:
    _mount(office2, "ext4")
    res = office2.run(RECOVER_SCRIPT)
    assert res.returncode == 0, res.stdout + res.stderr
    st = status(office2)
    assert st["outcome"] == "already_mounted"
    _no_resets(office2, res.stdout)
    # The predicate touches the path first, then asks for a real ext4 mount.
    assert office2.calls_to("stat")[0] == ["/mnt/backups/."]
    assert ["-n", "-t", "ext4", "--mountpoint", "/mnt/backups"] in office2.calls_to("findmnt")


def test_autofs_trigger_alone_is_not_a_mount(office2: FakeEnv) -> None:
    """Under x-systemd.automount the autofs trigger is always there; it must
    not read as the drive being mounted."""
    _mount(office2, "autofs")
    res = office2.run(RECOVER_SCRIPT)
    assert status(office2)["outcome"] != "already_mounted"
    assert res.returncode == 1


def test_label_present_and_mount_ok(office2_bare: FakeEnv) -> None:
    fake_sysfs.add_drive(office2_bare.root, size=fake_sysfs.CURED_SIZE,
                         partition=True, label=True)
    res = office2_bare.run(RECOVER_SCRIPT)
    assert res.returncode == 0, res.stdout + res.stderr
    assert status(office2_bare)["outcome"] == "mounted_no_reset"
    assert ["start", "mnt-backups.mount"] in office2_bare.calls_to("systemctl")
    _no_resets(office2_bare, res.stdout)


def test_label_present_and_mount_fails(office2_bare: FakeEnv) -> None:
    fake_sysfs.add_drive(office2_bare.root, size=fake_sysfs.CURED_SIZE,
                         partition=True, label=True)
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_MOUNT_START_RC="1")
    assert res.returncode == 1
    assert status(office2_bare)["outcome"] == "mount_failed"
    _no_resets(office2_bare, res.stdout)


# --- locating the drive -----------------------------------------------------


def test_drive_absent(office2_bare: FakeEnv) -> None:
    res = office2_bare.run(RECOVER_SCRIPT)
    assert res.returncode == 1
    assert status(office2_bare)["outcome"] == "drive_absent"
    _no_resets(office2_bare, res.stdout)


def test_other_vendor_or_product_is_not_the_drive(office2_bare: FakeEnv) -> None:
    fake_sysfs.add_drive(office2_bare.root, pid="2626")
    res = office2_bare.run(RECOVER_SCRIPT)
    assert status(office2_bare)["outcome"] == "drive_absent"
    assert res.returncode == 1


def test_ambiguous(office2: FakeEnv) -> None:
    fake_sysfs.add_drive(office2.root, bus=3, port=7, devnum=5, blk="sdd", host=7)
    res = office2.run(RECOVER_SCRIPT)
    assert res.returncode == 1
    assert status(office2)["outcome"] == "ambiguous"
    _no_resets(office2, res.stdout)


# --- guards -----------------------------------------------------------------


def test_in_use_guard_refuses(office2_bare: FakeEnv) -> None:
    fake_sysfs.add_drive(office2_bare.root, partition=True)
    (office2_bare.root / "proc/mounts").write_text(
        "/dev/nvme0n1p2 / ext4 rw 0 0\n/dev/sdc1 /media/stray ext4 rw 0 0\n")
    res = office2_bare.run(RECOVER_SCRIPT)
    assert res.returncode == 1
    assert status(office2_bare)["outcome"] == "in_use"
    _no_resets(office2_bare, res.stdout)


def test_in_use_guard_control_unrelated_mount_does_not_block(office2_bare: FakeEnv) -> None:
    fake_sysfs.add_drive(office2_bare.root, partition=True)
    (office2_bare.root / "proc/mounts").write_text(
        "/dev/nvme0n1p2 / ext4 rw 0 0\n/dev/sdc10 /x ext4 rw 0 0\n/dev/sdcd1 /y ext4 rw 0 0\n")
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_CURE="A")
    assert status(office2_bare)["outcome"] == "recovered_rung_A", res.stdout


def test_drive_with_capacity_but_no_label_is_not_reset(office2_bare: FakeEnv) -> None:
    """Not the wedge signature (0 bytes); resetting would only disturb it."""
    fake_sysfs.add_drive(office2_bare.root, size=fake_sysfs.CURED_SIZE)
    res = office2_bare.run(RECOVER_SCRIPT)
    assert res.returncode == 1
    assert status(office2_bare)["outcome"] == "not_wedged"
    _no_resets(office2_bare, res.stdout)


def test_quiesce_gate_timeout(office2_bare: FakeEnv) -> None:
    fake_sysfs.add_drive(office2_bare.root, inflight="       1        0")
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_CURE="A")
    assert res.returncode == 1
    assert status(office2_bare)["outcome"] == "quiesce_timeout"
    _no_resets(office2_bare, res.stdout)


def test_quiesce_gate_waits_for_error_handling(office2_bare: FakeEnv) -> None:
    fake_sysfs.add_drive(office2_bare.root, state="blocked")
    res = office2_bare.run(RECOVER_SCRIPT)
    assert status(office2_bare)["outcome"] == "quiesce_timeout"
    _no_resets(office2_bare, res.stdout)


@pytest.mark.parametrize("state", ["running", "offline"])
def test_quiesce_gate_control_passes(office2_bare: FakeEnv, state: str) -> None:
    fake_sysfs.add_drive(office2_bare.root, state=state)
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_CURE="A")
    assert status(office2_bare)["outcome"] == "recovered_rung_A", res.stdout


# --- the rungs --------------------------------------------------------------


def test_rung_a_success(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="A")
    assert res.returncode == 0, res.stdout + res.stderr
    st = status(office2)
    assert st["outcome"] == "recovered_rung_A"
    assert st["rung"] == "A"
    assert st["smart_health"] == "PASSED"
    resets = office2.calls_to("usbreset")
    # usbutils' usbreset takes BBB/DDD; a /dev path would be read as a product name.
    assert resets == [["004/002"]]
    auth = os.path.join(_real(office2, "sys/bus/usb/devices/4-3"), "authorized")
    writes = _writes(res.stdout)
    assert [v for v, p in writes if p == auth] == ["0", "1"]
    # Rung B never ran.
    assert not any(p.endswith("/disable") for _, p in writes)
    assert ["start", "mnt-backups.mount"] in office2.calls_to("systemctl")
    assert ["-H", "-d", "sat", "/dev/sdc"] in office2.calls_to("smartctl")
    assert any("PASSED" in line for line in res.stdout.splitlines())


def test_rung_a_usbreset_alone_cures_skips_authorized_cycle(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="A_usbreset")
    assert res.returncode == 0, res.stdout + res.stderr
    assert status(office2)["outcome"] == "recovered_rung_A"
    assert _writes(res.stdout) == []


def test_rung_a_writes_authorized_only_after_usbreset(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="B")
    out = res.stdout
    first_auth = next(i for i, ln in enumerate(out.splitlines())
                      if "+ echo" in ln and ln.endswith("/authorized"))
    first_reset = next(i for i, ln in enumerate(out.splitlines()) if "+ usbreset" in ln)
    assert first_reset < first_auth


def test_rung_b_success_with_peer_ordering(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="B")
    assert res.returncode == 0, res.stdout + res.stderr
    st = status(office2)
    assert st["outcome"] == "recovered_rung_B"
    assert st["rung"] == "B"
    assert st["usb2_fallback"] is False
    p4 = os.path.join(_real(office2, PORT4), "disable")
    p3 = os.path.join(_real(office2, PORT3), "disable")
    disables = [(v, p) for v, p in _writes(res.stdout) if p.endswith("/disable")]
    assert disables == [("1", p3), ("1", p4), ("0", p4), ("0", p3)]
    assert (office2.root / PORT4 / "disable").read_text().strip() == "0"
    assert (office2.root / PORT3 / "disable").read_text().strip() == "0"
    # disable -> sleep 5 -> enable: exactly one sleep sees both ports off, and it is the 5 s one.
    off = [x for x in sleep_states(office2) if x.endswith(":11")]
    assert off == ["5:11"], sleep_states(office2)


def test_rung_b_usb2_fallback_counts_as_success(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="B_usb2")
    assert res.returncode == 0, res.stdout + res.stderr
    st = status(office2)
    assert st["outcome"] == "recovered_rung_B"
    assert st["usb2_fallback"] is True
    assert "USB2" in res.stdout and "480" in res.stdout
    assert ["-H", "-d", "sat", "/dev/sdd"] in office2.calls_to("smartctl")


def test_all_rungs_fail(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="none")
    assert res.returncode == 1
    st = status(office2)
    assert st["outcome"] == "needs_physical_replug"
    assert st["rung"] == "B"
    assert len(office2.calls_to("usbreset")) == 1
    assert ["start", "mnt-backups.mount"] not in office2.calls_to("systemctl")
    # Ports are always re-enabled.
    assert (office2.root / PORT4 / "disable").read_text().strip() == "0"
    assert (office2.root / PORT3 / "disable").read_text().strip() == "0"


def test_evidence_is_captured_around_every_rung(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="none")
    ev = status(office2)["evidence"]
    for tag in ("before rung A", "after rung A", "before rung B", "after rung B"):
        lines = [e for e in ev if e.startswith(tag)]
        assert lines, tag
        joined = " ".join(lines)
        for key in ("size=", "state=", "ioerr_cnt=", "iotmo_cnt=", "lsusb:"):
            assert key in joined, (tag, key)
    assert "Port 003: Dev 002" in " ".join(ev)
    for e in ev:
        assert e in res.stdout  # the journal carries the same evidence


def test_recovered_mount_must_really_mount(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="A", FAKE_MOUNT_START_RC="1")
    assert res.returncode == 1
    assert status(office2)["outcome"] == "mount_failed"


def test_smart_failure_is_diagnostic_only(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="A", FAKE_SMART="FAILED!")
    assert res.returncode == 0
    st = status(office2)
    assert st["outcome"] == "recovered_rung_A"
    assert st["smart_health"] == "FAILED!"


# --- port derivation --------------------------------------------------------


def test_ports_are_derived_from_sysfs(tmp_path: Path) -> None:
    """A different topology: drive on usb4-port2, peered with usb3-port7.
    Hard-coded port names would write to the wrong attributes."""
    from .conftest import RUNTIME_FAKES, make_fake_env
    fe = make_fake_env(tmp_path, RUNTIME_FAKES)
    fake_sysfs.build_base(fe.root, peer=(3, 7), port=2)
    fake_sysfs.add_drive(fe.root, port=2, devnum=5)
    p4 = "sys/devices/pci0000:00/0000:00:14.0/usb4/4-0:1.0/usb4-port2"
    p3 = "sys/devices/pci0000:00/0000:00:14.0/usb3/3-0:1.0/usb3-port7"
    res = fe.run(RECOVER_SCRIPT, FAKE_CURE="none", FAKE_P4=p4, FAKE_P3=p3)
    assert status(fe)["outcome"] == "needs_physical_replug", res.stdout
    d4 = os.path.join(_real(fe, p4), "disable")
    d3 = os.path.join(_real(fe, p3), "disable")
    disables = [(v, p) for v, p in _writes(res.stdout) if p.endswith("/disable")]
    assert disables == [("1", d3), ("1", d4), ("0", d4), ("0", d3)]
    assert fe.calls_to("usbreset") == [["004/005"]]


def test_port_mismatch_is_refused(office2_bare: FakeEnv) -> None:
    fake_sysfs.add_drive(office2_bare.root, port_link="../4-0:1.0/usb4-port2")
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_CURE="B")
    assert res.returncode == 1
    assert status(office2_bare)["outcome"] == "port_mismatch"
    _no_resets(office2_bare, res.stdout)


def test_missing_peer_is_refused(office2: FakeEnv) -> None:
    (office2.root / PORT4 / "peer").unlink()
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="B")
    assert status(office2)["outcome"] == "port_mismatch"
    _no_resets(office2, res.stdout)


# --- status file ------------------------------------------------------------


@pytest.mark.parametrize(
    ("setup", "cure", "outcome"),
    [
        ("mounted", "none", "already_mounted"),
        ("absent", "none", "drive_absent"),
        ("wedged", "A", "recovered_rung_A"),
        ("wedged", "B", "recovered_rung_B"),
        ("wedged", "none", "needs_physical_replug"),
    ],
)
def test_status_file_written_on_every_exit(office2_bare: FakeEnv, setup: str, cure: str,
                                           outcome: str) -> None:
    if setup == "mounted":
        _mount(office2_bare, "ext4")
    if setup == "wedged":
        fake_sysfs.add_drive(office2_bare.root)
    office2_bare.run(RECOVER_SCRIPT, FAKE_CURE=cure)
    path = office2_bare.root / "var/lib/backup-drive-recover/last.json"
    st = status(office2_bare)
    assert st["outcome"] == outcome
    assert set(st) >= {"checked_at_utc", "outcome", "rung", "evidence", "smart_health", "boot_id"}
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", st["checked_at_utc"])
    assert st["boot_id"] == "0f0e0d0c-0b0a-4908-8706-050403020100"
    assert isinstance(st["evidence"], list)
    assert path.stat().st_mode & 0o777 == 0o644
    assert not [p for p in path.parent.iterdir() if p.name != "last.json"], "no temp left"


def test_status_file_on_unexpected_exit(office2: FakeEnv) -> None:
    """A run that dies mid-way (here: killed by its own sleep) still records."""
    hook = office2.tmp / "kill-hook.sh"
    hook.write_text('kill -TERM "$PPID"\n')
    office2.run(RECOVER_SCRIPT, FAKE_HOOK=str(hook))
    assert status(office2)["outcome"] == "interrupted"


# --- re-rooting is a test seam only ----------------------------------------


@pytest.mark.skipif(os.geteuid() == 0 or Path("/var/lib/backup-drive-recover").exists(),
                    reason="needs an unprivileged runner with no real status dir")
def test_bdr_root_ignored_as_uid_0(office2: FakeEnv) -> None:
    _mount(office2, "ext4")
    res = office2.run(RECOVER_SCRIPT, FAKE_UID="0")
    assert "BDR_ROOT ignored" in res.stdout + res.stderr
    # The real status path was used (and is unwritable here), not the fake root's.
    assert not (office2.root / "var/lib/backup-drive-recover/last.json").exists()


def test_bdr_root_honoured_as_uid_0_in_test_mode(office2: FakeEnv) -> None:
    _mount(office2, "ext4")
    res = office2.run(RECOVER_SCRIPT, FAKE_UID="0", BDR_TEST_MODE="1")
    assert res.returncode == 0, res.stdout + res.stderr
    assert status(office2)["outcome"] == "already_mounted"


# --- forbidden mechanisms ---------------------------------------------------


def test_never_writes_remove_unbind_or_hub_reset(office2: FakeEnv) -> None:
    office2.run(RECOVER_SCRIPT, FAKE_CURE="none")
    names = {p.name for p in office2.root.rglob("*")}
    assert not names & {"remove", "unbind", "bind"}
    drive = office2.root / "sys/bus/usb/devices/4-3"
    target = f"{int((drive / 'busnum').read_text()):03d}/{int((drive / 'devnum').read_text()):03d}"
    resets = office2.calls_to("usbreset")
    assert resets and all(r == [target] for r in resets), resets
    assert ["004/001"] not in resets  # the root hub
    src = RECOVER_SCRIPT.read_text()
    code = "\n".join(line for line in src.splitlines() if not line.lstrip().startswith("#"))
    assert "/remove" not in code and "unbind" not in code


# --- positive evidence of quiescence ------------------------------------------


def test_no_block_device_is_unknown_not_idle(office2_bare: FakeEnv) -> None:
    fake_sysfs.add_drive(office2_bare.root, blk=None)
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_CURE="A")
    assert res.returncode == 1
    assert status(office2_bare)["outcome"] == "quiesce_timeout"
    _no_resets(office2_bare, res.stdout)


def test_scsi_host_not_running_is_not_idle(office2_bare: FakeEnv) -> None:
    fake_sysfs.add_drive(office2_bare.root, host_state="recovery")
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_CURE="A")
    assert status(office2_bare)["outcome"] == "quiesce_timeout"
    _no_resets(office2_bare, res.stdout)


def test_delayed_sdx_registration_is_waited_for(office2: FakeEnv) -> None:
    """After usbreset the disk is unregistered for a while; the authorized
    write must wait until it is back and idle."""
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="A", FAKE_VANISH="3")
    assert status(office2)["outcome"] == "recovered_rung_A", res.stdout
    assert (office2.state / "auth-cycled").exists()
    assert not (office2.state / "violation-auth-while-unregistered").exists()


def test_sdx_gone_after_usbreset_skips_authorized_and_escalates_to_rung_b(office2: FakeEnv) -> None:
    """No block device for the whole bounded wait and no SCSI host in
    recovery: nothing can be mounted, so the port cycle may run, but the
    authorized write may not."""
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="none", FAKE_VANISH="100000")
    assert status(office2)["outcome"] == "needs_physical_replug", res.stdout
    assert len(office2.calls_to("usbreset")) == 1
    writes = _writes(res.stdout)
    assert not any(p.endswith("/authorized") for _, p in writes)
    assert [v for v, p in writes if p.endswith("/disable")] == ["1", "1", "0", "0"]


def test_sdx_gone_without_this_runs_usbreset_refuses(office2: FakeEnv) -> None:
    """devnum unreadable: usbreset is skipped. The empty-device exception
    needs this run's own usbreset, so the port cycle must not run."""
    (office2.root / "sys/devices/pci0000:00/0000:00:14.0/usb4/4-3/devnum").write_text("xx")
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="none", FAKE_VANISH_FROM_SLEEP="4")
    assert res.returncode == 1, res.stdout
    st = status(office2)
    assert st["outcome"] == "quiesce_timeout"
    assert any("usbreset was not performed" in e for e in st["evidence"]), res.stdout
    assert office2.calls_to("usbreset") == []
    assert _writes(res.stdout) == []


def test_sdx_gone_after_failed_usbreset_refuses(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="none", FAKE_VANISH="100000",
                      FAKE_USBRESET_RC="1")
    assert res.returncode == 1, res.stdout
    st = status(office2)
    assert st["outcome"] == "quiesce_timeout"
    assert any("usbreset was not performed" in e for e in st["evidence"])
    assert _writes(res.stdout) == []


def test_sdx_gone_with_host_in_recovery_refuses(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="none", FAKE_VANISH="100000",
                      FAKE_HOST_RECOVERY_AFTER_RESET="1")
    assert res.returncode == 1
    assert status(office2)["outcome"] == "quiesce_timeout"
    assert len(office2.calls_to("usbreset")) == 1
    assert _writes(res.stdout) == []


def test_settle_needs_iorequest_cnt_unchanged(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="A", FAKE_IOREQ_TICK="1")
    assert res.returncode == 1
    assert status(office2)["outcome"] == "quiesce_timeout"
    _no_resets(office2, res.stdout)


def test_settle_is_held_not_sampled_once(office2: FakeEnv) -> None:
    office2.run(RECOVER_SCRIPT, FAKE_CURE="A")
    calls = office2.calls()
    first_reset = next(i for i, c in enumerate(calls) if c[0] == "usbreset")
    slept = sum(int(c[1]) for c in calls[:first_reset] if c[0] == "sleep")
    assert slept >= 15, calls[:first_reset]


def test_restore_failure_after_recovery_exits_non_zero(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="B", FAKE_PEER_STUCK="1")
    assert res.returncode != 0, res.stdout
    st = status(office2)
    assert st["outcome"] == "restore_failed"
    assert any("restore failed" in e for e in st["evidence"])


def test_smart_skipped_when_budget_is_short(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="A", BDR_SMART_MIN_SECONDS="100000")
    assert res.returncode == 0, res.stdout
    st = status(office2)
    assert st["outcome"] == "recovered_rung_A"
    assert st["smart_health"] == "skipped"
    assert office2.calls_to("smartctl") == []


def test_definite_failure_needs_60_s_of_continuous_idle(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="none")
    st = sleep_states(office2)
    # Between the authorized write (sleep 1) and the port cycle, at least
    # 12 polls of 5 s observed the 0-byte idle disk.
    i = st.index("1:00")
    j = next(k for k, x in enumerate(st) if x.endswith(":11"))
    assert sum(1 for x in st[i + 1:j] if x.startswith("5:")) >= 12, st
    assert "60 s" in res.stdout


# --- re-checks immediately before each disruptive write ------------------------


def test_drive_recovering_during_quiesce_wait_is_not_reset(office2_bare: FakeEnv) -> None:
    fake_sysfs.add_drive(office2_bare.root, inflight="       1        0")
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_CURE="late")
    assert res.returncode == 0, res.stdout
    assert status(office2_bare)["outcome"] == "mounted_no_reset"
    _no_resets(office2_bare, res.stdout)


def test_drive_mounted_during_quiesce_wait_is_not_reset(office2_bare: FakeEnv) -> None:
    fake_sysfs.add_drive(office2_bare.root, inflight="       1        0", partition=True)
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_MOUNT_LATE="1")
    assert res.returncode == 1
    assert status(office2_bare)["outcome"] == "in_use"
    _no_resets(office2_bare, res.stdout)


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads a mode-000 file")
def test_unreadable_proc_mounts_fails_closed(office2: FakeEnv) -> None:
    (office2.root / "proc/mounts").chmod(0)
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="A")
    assert res.returncode == 1
    assert status(office2)["outcome"] == "mounts_unreadable"
    _no_resets(office2, res.stdout)


# --- interruption safety ---------------------------------------------------------


def test_kill_while_deauthorized_reauthorizes(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_KILL_AT="auth")
    auth = office2.root / "sys/bus/usb/devices/4-3/authorized"
    assert auth.read_text().strip() == "1"
    assert status(office2)["outcome"] == "interrupted", res.stdout


def test_kill_while_ports_off_restores_superspeed_first(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_KILL_AT="ports")
    assert (office2.root / PORT4 / "disable").read_text().strip() == "0"
    assert (office2.root / PORT3 / "disable").read_text().strip() == "0"
    assert status(office2)["outcome"] == "interrupted"
    d4 = os.path.join(_real(office2, PORT4), "disable")
    d3 = os.path.join(_real(office2, PORT3), "disable")
    disables = [(v, p) for v, p in _writes(res.stdout) if p.endswith("/disable")]
    assert disables == [("1", d3), ("1", d4), ("0", d4), ("0", d3)]
    assert office2.calls_to("usbreset")  # rung A ran first


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes a mode-0444 file")
def test_failed_restore_is_recorded(office2: FakeEnv) -> None:
    office2.run(RECOVER_SCRIPT, FAKE_KILL_AT="ports_restore_fail")
    st = status(office2)
    assert st["outcome"] == "restore_failed"
    assert any("restore failed" in e and "usb3-port10" in e for e in st["evidence"])
    assert (office2.root / PORT4 / "disable").read_text().strip() == "0"


# --- time budget ------------------------------------------------------------------


def test_no_rung_starts_without_budget(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="A", BDR_BUDGET_SECONDS="200")
    assert res.returncode == 1
    assert status(office2)["outcome"] == "deadline"
    _no_resets(office2, res.stdout)


def test_rung_b_not_started_past_budget(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="none", BDR_BUDGET_SECONDS="550")
    assert status(office2)["outcome"] == "deadline", res.stdout
    assert len(office2.calls_to("usbreset")) == 1
    assert not any(p.endswith("/disable") for _, p in _writes(res.stdout))


def test_rung_reserve_covers_rung_b_mount_and_smart() -> None:
    src = RECOVER_SCRIPT.read_text()
    reserve = int(re.search(r"^RUNG_RESERVE=(\d+)", src, re.M).group(1))
    # port-off 5 + outcome wait 240 + mount 90 + verify 15 + SMART 120
    assert reserve >= 480


def test_blocking_commands_are_bounded() -> None:
    src = RECOVER_SCRIPT.read_text()
    for cmd in ("usbreset", "smartctl", "systemctl start", "udevadm settle"):
        assert re.search(r"\btimeout \S+ " + cmd, src), cmd


# --- rung 0: release the boot quirk (#1242) ------------------------------------

QUIRKS = fake_sysfs.QUIRKS
DRIVES_PROBE = "sys/bus/usb/drivers_probe"
ENTRY = "1058:2625:ui"


def _set_quirks(fe: FakeEnv, value: str) -> None:
    (fe.root / QUIRKS).write_text(value)


def _quirks(fe: FakeEnv) -> str:
    return (fe.root / QUIRKS).read_text().strip()


def _probed(stdout: str) -> list[str]:
    """Interfaces written to drivers_probe, in order."""
    return [v for v, path in _writes(stdout) if path.endswith(DRIVES_PROBE)]


def _held_cured_drive(fe: FakeEnv, *, bound: bool = False) -> Path:
    """A drive that is fine once something binds it: capacity and a label."""
    return fake_sysfs.add_drive(fe.root, size=fake_sysfs.CURED_SIZE, partition=True,
                                label=True, bound=bound)


@pytest.mark.parametrize("before, after", [
    (ENTRY, ""),
    (f"{ENTRY},0781:5583:u", "0781:5583:u"),
    (f"0781:5583:u,{ENTRY}", "0781:5583:u"),
    (f"0781:5583:u,{ENTRY},aaaa:bbbb:o", "0781:5583:u,aaaa:bbbb:o"),
    # only an exact 1058:2625: prefix is ours
    (f"1058:2626:ui,{ENTRY}", "1058:2626:ui"),
    (f"1058:26250:ui,{ENTRY}", "1058:26250:ui"),
    ("2058:2625:u,1058:2625:u", "2058:2625:u"),
])
def test_release_strips_only_our_entry(office2_bare: FakeEnv, before: str, after: str) -> None:
    _held_cured_drive(office2_bare)
    _set_quirks(office2_bare, before + "\n")
    res = office2_bare.run(RECOVER_SCRIPT)
    assert res.returncode == 0, res.stdout + res.stderr
    assert _quirks(office2_bare) == after
    assert status(office2_bare)["release"]["outcome"] == "held_released"


def test_held_released_probes_only_unbound_interfaces(office2_bare: FakeEnv) -> None:
    dev = _held_cured_drive(office2_bare, bound=False)
    fake_sysfs.add_interface(dev, 1, bound=True)   # already bound: must not be probed
    fake_sysfs.add_interface(dev, 2, bound=False)
    _set_quirks(office2_bare, ENTRY + "\n")
    res = office2_bare.run(RECOVER_SCRIPT)
    assert res.returncode == 0, res.stdout + res.stderr
    assert _probed(res.stdout) == ["4-3:1.0", "4-3:1.2"]
    rel = status(office2_bare)["release"]
    assert rel["outcome"] == "held_released"
    assert rel["quirks_before"] == ENTRY and rel["quirks_after"] == ""
    assert rel["interfaces_probed"] == ["4-3:1.0", "4-3:1.2"]
    # rung 0 never toggles authorized or unbinds
    assert [w for w in _writes(res.stdout) if w[1].endswith(("authorized", "disable", "unbind"))] == []
    # the quirk is cleared before the first probe
    out = res.stdout
    assert out.index("quirks") < out.index("drivers_probe")
    assert status(office2_bare)["outcome"] == "mounted_no_reset"


def test_already_released_is_a_no_op(office2: FakeEnv) -> None:
    _mount(office2, "ext4")
    res = office2.run(RECOVER_SCRIPT, FAKE_OTHER_JOBS="docker.service")
    assert res.returncode == 0, res.stdout + res.stderr
    st = status(office2)
    assert st["release"]["outcome"] == "already_released"
    assert st["outcome"] == "already_mounted"
    assert _writes(res.stdout) == [] and _probed(res.stdout) == []
    assert _quirks(office2) == ""
    # nothing to write means the readiness gate is not even consulted
    assert ["list-jobs", "--no-legend"] not in office2.calls_to("systemctl")
    assert not any(c[:1] == ["is-active"] for c in office2.calls_to("systemctl"))


def test_unrelated_quirk_entries_are_left_alone(office2_bare: FakeEnv) -> None:
    _held_cured_drive(office2_bare, bound=True)
    _set_quirks(office2_bare, "0781:5583:u\n")
    res = office2_bare.run(RECOVER_SCRIPT)
    assert res.returncode == 0, res.stdout + res.stderr
    assert status(office2_bare)["release"]["outcome"] == "already_released"
    assert _quirks(office2_bare) == "0781:5583:u"


def test_cleared_quirk_with_unbound_interface_is_reprobed(office2_bare: FakeEnv) -> None:
    _held_cured_drive(office2_bare, bound=False)
    _set_quirks(office2_bare, "\n")
    res = office2_bare.run(RECOVER_SCRIPT)
    assert res.returncode == 0, res.stdout + res.stderr
    assert _probed(res.stdout) == ["4-3:1.0"]
    assert status(office2_bare)["release"]["outcome"] == "held_released"
    assert _quirks(office2_bare) == ""


def test_not_ready_defers_and_touches_nothing(office2_bare: FakeEnv) -> None:
    _held_cured_drive(office2_bare, bound=False)
    _set_quirks(office2_bare, ENTRY + "\n")
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_OTHER_JOBS="docker.service",
                           BDR_GATE_SECONDS="30")
    assert res.returncode == 1
    st = status(office2_bare)
    assert st["outcome"] == "release_deferred_not_ready"
    assert st["release"]["outcome"] == "release_deferred_not_ready"
    assert _quirks(office2_bare) == ENTRY
    assert _writes(res.stdout) == []
    assert office2_bare.calls_to("usbreset") == []
    assert (office2_bare.root / DRIVES_PROBE).read_text() == ""


def test_gate_does_not_wait_on_its_own_start_job(office2_bare: FakeEnv) -> None:
    """The recover service is a oneshot: its own start job keeps the job queue
    non-empty, so is-system-running reads `starting` for as long as it runs. A
    gate on that deadlocks and defers; the gate must ignore this unit's job."""
    _held_cured_drive(office2_bare, bound=False)
    _set_quirks(office2_bare, ENTRY + "\n")
    res = office2_bare.run(RECOVER_SCRIPT, BDR_GATE_SECONDS="30")
    assert res.returncode == 0, res.stdout + res.stderr
    assert status(office2_bare)["release"]["outcome"] == "held_released"
    assert ["is-system-running"] not in office2_bare.calls_to("systemctl")


@pytest.mark.parametrize("legend", ["0", "1"])
def test_gate_reads_list_jobs_in_either_format(office2_bare: FakeEnv, legend: str) -> None:
    """Another queued job defers; with only our own job (legend lines and a
    '2 jobs listed.' footer included) the gate passes."""
    _held_cured_drive(office2_bare, bound=False)
    _set_quirks(office2_bare, ENTRY + "\n")
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_JOBS_LEGEND=legend, BDR_GATE_SECONDS="20")
    assert res.returncode == 0, res.stdout + res.stderr
    assert status(office2_bare)["release"]["outcome"] == "held_released"
    office2_bare.reset_log()
    _set_quirks(office2_bare, ENTRY + "\n")
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_JOBS_LEGEND=legend, BDR_GATE_SECONDS="20",
                           FAKE_OTHER_JOBS="docker.service")
    assert status(office2_bare)["release"]["outcome"] == "release_deferred_not_ready"
    assert _quirks(office2_bare) == ENTRY


def test_multi_user_target_must_be_active(office2_bare: FakeEnv) -> None:
    _held_cured_drive(office2_bare, bound=False)
    _set_quirks(office2_bare, ENTRY + "\n")
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_INACTIVE_UNITS="multi-user.target",
                           BDR_GATE_SECONDS="20")
    assert res.returncode == 1
    assert status(office2_bare)["outcome"] == "release_deferred_not_ready"
    assert _quirks(office2_bare) == ENTRY


def test_gate_waits_then_passes(office2_bare: FakeEnv) -> None:
    """Another job is queued for the first polls, then done: released."""
    _held_cured_drive(office2_bare, bound=False)
    _set_quirks(office2_bare, ENTRY + "\n")
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_JOBS_UNTIL="2")
    assert res.returncode == 0, res.stdout + res.stderr
    assert status(office2_bare)["release"]["outcome"] == "held_released"
    assert len(office2_bare.calls_to("systemctl")) > 3


def test_gate_caps_each_query_and_sleep_at_the_time_left(office2_bare: FakeEnv) -> None:
    _held_cured_drive(office2_bare, bound=False)
    _set_quirks(office2_bare, ENTRY + "\n")
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_OTHER_JOBS="docker.service", BDR_GATE_SECONDS="4")
    assert status(office2_bare)["outcome"] == "release_deferred_not_ready"
    limits = [int(c[0]) for c in office2_bare.calls_to("timeout")
              if c[1:2] == ["systemctl"] and c[2:3] in (["list-jobs"], ["is-active"])]
    assert limits and max(limits) <= 4
    naps = [int(c[0]) for c in office2_bare.calls_to("sleep")]
    assert naps and max(naps) <= 4, res.stdout


def test_gate_is_bounded_by_the_clock_not_by_counting_sleeps(office2_bare: FakeEnv) -> None:
    """Every query takes 2 real seconds (the sleeps are no-ops here). A gate that
    only counted naps would make one query, nap 5 s and stop; the clock-bounded
    gate keeps querying until the 5 s run out. Two or three queries depending on
    where the whole-second boundaries fall (a slow CI runner gets two; asserting
    three flaked on #1244). A fourth 2 s query cannot fit in 5 s, so more than
    three means the gate stopped watching the clock."""
    _held_cured_drive(office2_bare, bound=False)
    _set_quirks(office2_bare, ENTRY + "\n")
    res = office2_bare.run(RECOVER_SCRIPT, BDR_GATE_SECONDS="5", FAKE_ISACTIVE_SLEEP="2",
                           FAKE_OTHER_JOBS="docker.service")
    assert status(office2_bare)["outcome"] == "release_deferred_not_ready", res.stdout
    queries = [c for c in office2_bare.calls_to("systemctl") if c[:1] == ["is-active"]]
    assert 2 <= len(queries) <= 3, (len(queries), res.stdout)


def test_release_records_unit_checks_and_uptime(office2_bare: FakeEnv) -> None:
    _held_cured_drive(office2_bare, bound=False)
    _set_quirks(office2_bare, ENTRY + "\n")
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_INACTIVE_UNITS="tailscaled.service")
    assert res.returncode == 0, res.stdout + res.stderr
    rel = status(office2_bare)["release"]
    assert rel["docker_active"] is True and rel["tailscaled_active"] is False
    assert rel["multi_user_active"] is True and rel["other_jobs"] == 0
    # a recorded check, not a hard block
    assert rel["outcome"] == "held_released"


def test_readback_mismatch_is_release_failed(office2_bare: FakeEnv) -> None:
    _held_cured_drive(office2_bare, bound=False)
    _set_quirks(office2_bare, ENTRY + "\n")
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_QUIRK_MANGLE="1")
    assert res.returncode == 1
    st = status(office2_bare)
    assert st["outcome"] == "release_failed" and st["release"]["outcome"] == "release_failed"
    # no rung, and no probe after a quirk that did not take
    assert _probed(res.stdout) == [] and office2_bare.calls_to("usbreset") == []


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write a 0444 file")
def test_unwritable_quirks_is_release_failed(office2_bare: FakeEnv) -> None:
    _held_cured_drive(office2_bare, bound=False)
    _set_quirks(office2_bare, ENTRY + "\n")
    (office2_bare.root / QUIRKS).chmod(0o444)
    res = office2_bare.run(RECOVER_SCRIPT)
    assert res.returncode == 1
    assert status(office2_bare)["outcome"] == "release_failed"
    assert _probed(res.stdout) == [] and office2_bare.calls_to("usbreset") == []


def test_drive_absent_still_clears_our_quirk_behind_the_gate(office2_bare: FakeEnv) -> None:
    """A drive plugged in later must bind normally: the quirk goes even with no drive."""
    _set_quirks(office2_bare, f"0781:5583:u,{ENTRY}\n")
    res = office2_bare.run(RECOVER_SCRIPT)
    assert res.returncode == 1
    st = status(office2_bare)
    assert st["outcome"] == "drive_absent" and st["release"]["outcome"] == "drive_absent"
    assert st["release"]["quirk_cleared"] is True
    assert _quirks(office2_bare) == "0781:5583:u"
    assert _probed(res.stdout) == [] and office2_bare.calls_to("usbreset") == []


def test_drive_absent_with_nothing_to_clear_is_quiet(office2_bare: FakeEnv) -> None:
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_OTHER_JOBS="docker.service")
    st = status(office2_bare)
    assert st["release"]["outcome"] == "drive_absent" and st["release"]["quirk_cleared"] is False
    _no_resets(office2_bare, res.stdout)


def test_drive_absent_not_ready_leaves_the_quirk(office2_bare: FakeEnv) -> None:
    _set_quirks(office2_bare, ENTRY + "\n")
    res = office2_bare.run(RECOVER_SCRIPT, FAKE_OTHER_JOBS="docker.service", BDR_GATE_SECONDS="10")
    assert status(office2_bare)["outcome"] == "release_deferred_not_ready"
    assert _quirks(office2_bare) == ENTRY
    assert res.returncode == 1


def test_held_released_is_logged_before_the_first_probe(office2_bare: FakeEnv) -> None:
    _held_cured_drive(office2_bare, bound=False)
    _set_quirks(office2_bare, ENTRY + "\n")
    res = office2_bare.run(RECOVER_SCRIPT)
    out = res.stdout
    assert "release: held_released" in out
    assert out.index("release: held_released") < out.index("drivers_probe")


def test_ambiguous_with_held_quirk_changes_nothing(office2: FakeEnv) -> None:
    fake_sysfs.add_drive(office2.root, bus=3, port=7, devnum=5, blk="sdd", host=7, bound=False)
    _set_quirks(office2, ENTRY + "\n")
    res = office2.run(RECOVER_SCRIPT)
    assert res.returncode == 1
    st = status(office2)
    assert st["outcome"] == "ambiguous" and st["release"]["outcome"] == "ambiguous"
    assert _quirks(office2) == ENTRY
    _no_resets(office2, res.stdout)


def test_released_but_no_disk_registers_keeps_the_existing_outcome(office2_bare: FakeEnv) -> None:
    """Released, probed, and still no sdX: the existing flow's outcome stands."""
    fake_sysfs.add_drive(office2_bare.root, blk=None, bound=False)
    _set_quirks(office2_bare, ENTRY + "\n")
    res = office2_bare.run(RECOVER_SCRIPT)
    st = status(office2_bare)
    assert st["release"]["outcome"] == "held_released"
    assert st["release"]["sd_registered"] is False
    assert st["outcome"] != "release_failed" and res.returncode == 1


def test_release_object_is_present_on_every_run(office2: FakeEnv) -> None:
    _mount(office2, "ext4")
    office2.run(RECOVER_SCRIPT)
    assert set(status(office2)["release"]) >= {
        "outcome", "quirks_before", "quirks_after", "interfaces_probed", "sd_registered"}


def _jobs_fake(fe: FakeEnv, body: str) -> None:
    fake = fe.tmp / "fakebin" / "systemctl"
    text = fake.read_text()
    fake.write_text(text.replace("if [[ $1 == list-jobs ]]; then", "if [[ $1 == list-jobs ]]; then\n" + body, 1))


@pytest.mark.parametrize("failure", ["exit 1", "exit 124"])
def test_last_json_stays_valid_when_list_jobs_fails_or_times_out(office2_bare: FakeEnv,
                                                                  failure: str) -> None:
    """An unknown job count must be JSON null, not a bare `?`."""
    _held_cured_drive(office2_bare, bound=False)
    _set_quirks(office2_bare, ENTRY + "\n")
    _jobs_fake(office2_bare, failure)
    res = office2_bare.run(RECOVER_SCRIPT, BDR_GATE_SECONDS="10")
    st = status(office2_bare)       # json.loads inside: raises on invalid JSON
    assert st["outcome"] == "release_deferred_not_ready", res.stdout
    assert st["release"]["other_jobs"] is None
    assert st["release"]["multi_user_active"] is True


def test_every_release_field_is_valid_json_in_each_outcome(office2_bare: FakeEnv) -> None:
    """Not-run/early outcomes too: the whole object parses, with typed values."""
    office2_bare.run(RECOVER_SCRIPT)
    rel = status(office2_bare)["release"]
    assert isinstance(rel["quirk_cleared"], bool)
    for k in ("multi_user_active", "docker_active", "tailscaled_active"):
        assert rel[k] is None or isinstance(rel[k], bool)
    assert rel["other_jobs"] is None or isinstance(rel["other_jobs"], int)
