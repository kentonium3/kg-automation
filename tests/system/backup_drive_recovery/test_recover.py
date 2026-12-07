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
from .conftest import RECOVER_SCRIPT, FakeEnv, status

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
    assert ["5"] in office2.calls_to("sleep")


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


def test_ports_are_derived_from_sysfs(office2: FakeEnv) -> None:
    res = office2.run(RECOVER_SCRIPT, FAKE_CURE="B")
    assert "usb4-port3" in res.stdout and "usb3-port10" in res.stdout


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
    assert status(office2)["outcome"] == "error"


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
    src = RECOVER_SCRIPT.read_text()
    code = "\n".join(line for line in src.splitlines() if not line.lstrip().startswith("#"))
    assert "/remove" not in code and "unbind" not in code
