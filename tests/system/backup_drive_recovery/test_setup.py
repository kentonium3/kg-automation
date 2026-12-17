"""#1181: the Tier 0 setup script, driven only against a fake root.

Every refusal is paired with a positive control on the same fixture, so a
test cannot pass merely because the script is broken some other way.
"""

from __future__ import annotations

import grp
import os
import pwd
import shutil
import subprocess
from pathlib import Path

import pytest

from .conftest import (
    FAKE_OLD_BACKUP,
    NEW_FSTAB_LINE,
    OLD_FSTAB_LINE,
    RECOVER_SCRIPT,
    REPO_ROOT,
    RESTIC_SCRIPT,
    SERVICE_UNIT,
    SETUP_SCRIPT,
    TIMER_UNIT,
    FakeEnv,
    setup_mutations,
    sha256,
)

BIN = Path("usr/local/sbin/backup-drive-recover")
UNITS = Path("etc/systemd/system")
STATE_DIR = Path("var/lib/backup-drive-recover")
LIVE = Path("data/services/backup/scripts/backup.sh")
FSTAB = Path("etc/fstab")

#: The commit this change was cut from; its restic-backup.sh is the version
#: running on office2 as /data/services/backup/scripts/backup.sh.
PRE_CHANGE_COMMIT = "ac5eb5d78"


def _r(fe: FakeEnv, rel: Path) -> Path:
    return fe.root / rel


def _fstab_lines(fe: FakeEnv) -> list[str]:
    return _r(fe, FSTAB).read_text().splitlines()


def _installed(fe: FakeEnv) -> bool:
    return _r(fe, BIN).exists()


# --- refusals, each with its control -----------------------------------------


def test_refuses_when_not_root(setup_host: FakeEnv) -> None:
    res = setup_host.run(setup_host.script, FAKE_UID="1000")
    assert res.returncode != 0
    assert "root" in res.stderr
    assert setup_mutations(setup_host) == []


@pytest.mark.skipif(os.geteuid() == 0, reason="a root-owned checkout is always trusted")
def test_refuses_a_checkout_owned_by_another_account(setup_host: FakeEnv) -> None:
    """Root must not install files another account (claude) could have changed."""
    res = setup_host.run(setup_host.script, SUDO_USER="nobody-else")
    assert res.returncode != 0
    assert "owned by" in res.stderr
    assert setup_mutations(setup_host) == []


def test_install_as_root(setup_host: FakeEnv) -> None:
    root = setup_host.root
    res = setup_host.run(setup_host.script)
    assert res.returncode == 0, res.stdout + res.stderr
    # runtime script: a copy, never a symlink, 0755
    dest = _r(setup_host, BIN)
    assert not dest.is_symlink()
    assert dest.read_bytes() == RECOVER_SCRIPT.read_bytes()
    assert dest.stat().st_mode & 0o777 == 0o755
    copied_recover = setup_host.script.parent / RECOVER_SCRIPT.name
    assert ["-o", "root", "-g", "root", "-m", "0755", str(copied_recover), str(dest)] in \
        setup_host.calls_to("install")
    # units
    for unit in (SERVICE_UNIT, TIMER_UNIT):
        got = _r(setup_host, UNITS / unit.name)
        assert got.read_bytes() == unit.read_bytes()
        assert got.stat().st_mode & 0o777 == 0o644
    # state dir
    assert _r(setup_host, STATE_DIR).is_dir()
    # backup.sh upgraded, previous kept, mode preserved
    live = _r(setup_host, LIVE)
    assert live.read_bytes() == RESTIC_SCRIPT.read_bytes()
    assert live.stat().st_mode & 0o777 == 0o750
    assert (live.parent / "backup.sh.pre-1181").read_text() == FAKE_OLD_BACKUP
    # fstab: exactly the one line substituted, everything else byte-identical
    lines = _fstab_lines(setup_host)
    assert NEW_FSTAB_LINE in lines and OLD_FSTAB_LINE not in lines
    assert len(lines) == 4
    assert _r(setup_host, Path("etc/fstab.pre-1181")).read_text().count(OLD_FSTAB_LINE) == 1
    assert ["--verify", "--tab-file", str(root / FSTAB)] in setup_host.calls_to("findmnt")
    # systemd: reload, automount asserted, timer enabled AND started
    sc = setup_host.calls_to("systemctl")
    assert ["daemon-reload"] in sc
    assert ["cat", "mnt-backups.automount"] in sc
    assert ["enable", "--now", "backup-drive-recover.timer"] in sc
    assert sc.index(["daemon-reload"]) < sc.index(["enable", "--now", "backup-drive-recover.timer"])
    # never touches the live automount or the mount
    assert not any(c[:1] == ["start"] for c in sc)
    # ends by printing the baseline reset steps
    assert "security-baseline-ops.md" in res.stdout
    assert "archive" in res.stdout.lower()


def test_rerun_is_a_no_op(setup_host: FakeEnv) -> None:
    assert setup_host.run(setup_host.script).returncode == 0
    fstab_before = _r(setup_host, FSTAB).read_bytes()
    setup_host.reset_log()
    res = setup_host.run(setup_host.script)
    assert res.returncode == 0, res.stdout + res.stderr
    # daemon-reload always runs (harmless, and picks up any unit drift).
    assert setup_mutations(setup_host) == [["systemctl", "daemon-reload"]]
    assert "reset the office2 security baselines" not in res.stdout
    assert _r(setup_host, FSTAB).read_bytes() == fstab_before
    assert ["cat", "mnt-backups.automount"] in setup_host.calls_to("systemctl")


def test_dry_run_changes_nothing(setup_host: FakeEnv) -> None:
    fstab_before = _r(setup_host, FSTAB).read_bytes()
    res = setup_host.run(setup_host.script, "--dry-run")
    assert res.returncode == 0, res.stdout + res.stderr
    assert setup_mutations(setup_host) == []
    assert _r(setup_host, FSTAB).read_bytes() == fstab_before
    assert not _installed(setup_host)
    assert _r(setup_host, LIVE).read_text() == FAKE_OLD_BACKUP
    assert "DRY-RUN" in res.stdout
    assert "enable" in res.stdout and "daemon-reload" in res.stdout


def test_fstab_mismatch_is_refused(setup_host: FakeEnv) -> None:
    fstab = _r(setup_host, FSTAB)
    fstab.write_text(fstab.read_text().replace(OLD_FSTAB_LINE,
                                               OLD_FSTAB_LINE.replace("0 2", "0 0")))
    res = setup_host.run(setup_host.script)
    assert res.returncode != 0
    assert "fstab" in res.stderr
    assert setup_mutations(setup_host) == []
    assert not _installed(setup_host)


def test_fstab_duplicate_line_is_refused(setup_host: FakeEnv) -> None:
    fstab = _r(setup_host, FSTAB)
    fstab.write_text(fstab.read_text() + OLD_FSTAB_LINE + "\n")
    res = setup_host.run(setup_host.script)
    assert res.returncode != 0
    assert setup_mutations(setup_host) == []


def test_unreadable_verify_summary_is_refused(setup_host: FakeEnv) -> None:
    res = setup_host.run(setup_host.script, FAKE_VERIFY_GARBLED="1")
    assert res.returncode != 0
    assert "verify" in res.stderr
    assert setup_mutations(setup_host) == []


def test_pre_existing_verify_errors_do_not_block(setup_host: FakeEnv) -> None:
    """findmnt --verify counts an absent source as an error even with nofail;
    the edit is judged by whether it adds errors."""
    res = setup_host.run(setup_host.script, FAKE_VERIFY_ERRORS="2")
    assert res.returncode == 0, res.stdout + res.stderr
    assert NEW_FSTAB_LINE in _fstab_lines(setup_host)
    assert "already has 2" in res.stdout


@pytest.mark.parametrize("pre_errors", ["0", "2"])
def test_fstab_edit_that_adds_verify_errors_is_reverted(setup_host: FakeEnv,
                                                        pre_errors: str) -> None:
    before = _r(setup_host, FSTAB).read_bytes()
    (setup_host.state / "verify-fail-after-edit").touch()
    res = setup_host.run(setup_host.script, FAKE_VERIFY_ERRORS=pre_errors)
    assert res.returncode != 0
    assert "put back" in res.stderr
    assert _r(setup_host, FSTAB).read_bytes() == before
    assert ["enable", "--now", "backup-drive-recover.timer"] not in \
        setup_host.calls_to("systemctl")


def test_live_backup_hash_mismatch_is_refused(setup_host: FakeEnv) -> None:
    _r(setup_host, LIVE).write_text(FAKE_OLD_BACKUP + "# hand edit on office2\n")
    res = setup_host.run(setup_host.script)
    assert res.returncode != 0
    assert "backup.sh" in res.stderr and "hash" in res.stderr
    assert setup_mutations(setup_host) == []
    assert _r(setup_host, FSTAB).read_text().count(OLD_FSTAB_LINE) == 1


def test_live_backup_already_current_is_accepted(setup_host: FakeEnv) -> None:
    _r(setup_host, LIVE).write_bytes(RESTIC_SCRIPT.read_bytes())
    res = setup_host.run(setup_host.script)
    assert res.returncode == 0, res.stdout + res.stderr
    assert not (_r(setup_host, LIVE).parent / "backup.sh.pre-1181").exists()


def test_missing_automount_unit_fails(setup_host: FakeEnv) -> None:
    res = setup_host.run(setup_host.script, FAKE_AUTOMOUNT_RC="1")
    assert res.returncode != 0
    assert "mnt-backups.automount" in res.stderr
    assert ["enable", "--now", "backup-drive-recover.timer"] not in \
        setup_host.calls_to("systemctl")


def test_runtime_symlink_is_replaced_by_a_copy(setup_host: FakeEnv) -> None:
    dest = _r(setup_host, BIN)
    dest.symlink_to(RECOVER_SCRIPT)
    res = setup_host.run(setup_host.script)
    assert res.returncode == 0, res.stdout + res.stderr
    assert not dest.is_symlink()
    assert dest.read_bytes() == RECOVER_SCRIPT.read_bytes()


# --- uninstall ----------------------------------------------------------------


def test_uninstall_reverses_install(setup_host: FakeEnv) -> None:
    original_fstab = _r(setup_host, FSTAB).read_bytes()
    assert setup_host.run(setup_host.script).returncode == 0
    setup_host.reset_log()
    res = setup_host.run(setup_host.script, "--uninstall")
    assert res.returncode == 0, res.stdout + res.stderr
    assert _r(setup_host, FSTAB).read_bytes() == original_fstab
    assert not _installed(setup_host)
    for unit in (SERVICE_UNIT, TIMER_UNIT):
        assert not _r(setup_host, UNITS / unit.name).exists()
    # backup.sh is left alone: its real-mount check is right with or without
    # the automount. The pre-#1181 copy is kept and named in the output.
    assert _r(setup_host, LIVE).read_bytes() == RESTIC_SCRIPT.read_bytes()
    assert (_r(setup_host, LIVE).parent / "backup.sh.pre-1181").read_text() == FAKE_OLD_BACKUP
    assert "backup.sh.pre-1181" in res.stdout
    sc = setup_host.calls_to("systemctl")
    assert ["disable", "--now", "backup-drive-recover.timer"] in sc
    assert ["daemon-reload"] in sc
    assert "security-baseline-ops.md" in res.stdout
    assert "until the next reboot" in res.stdout


def test_uninstall_refuses_on_fstab_mismatch(setup_host: FakeEnv) -> None:
    assert setup_host.run(setup_host.script).returncode == 0
    fstab = _r(setup_host, FSTAB)
    fstab.write_text(fstab.read_text().replace(NEW_FSTAB_LINE, NEW_FSTAB_LINE + " "))
    setup_host.reset_log()
    res = setup_host.run(setup_host.script, "--uninstall")
    assert res.returncode != 0
    assert "fstab" in res.stderr
    assert setup_mutations(setup_host) == []
    assert _installed(setup_host)


def test_uninstall_dry_run_changes_nothing(setup_host: FakeEnv) -> None:
    assert setup_host.run(setup_host.script).returncode == 0
    setup_host.reset_log()
    res = setup_host.run(setup_host.script, "--uninstall", "--dry-run")
    assert res.returncode == 0, res.stdout + res.stderr
    assert setup_mutations(setup_host) == []
    assert _installed(setup_host)


def test_uninstall_on_a_clean_host_changes_nothing_but_reloads(setup_host: FakeEnv) -> None:
    res = setup_host.run(setup_host.script, "--uninstall")
    assert res.returncode == 0, res.stdout + res.stderr
    assert setup_mutations(setup_host) == [
        ["systemctl", "stop", "backup-drive-recover.service"],
        ["systemctl", "daemon-reload"],
    ]


def test_uninstall_stops_a_running_service_before_removing_it(setup_host: FakeEnv) -> None:
    assert setup_host.run(setup_host.script).returncode == 0
    (setup_host.state / "service-active").touch()
    setup_host.reset_log()
    res = setup_host.run(setup_host.script, "--uninstall")
    assert res.returncode == 0, res.stdout + res.stderr
    muts = setup_mutations(setup_host)
    stop = muts.index(["systemctl", "stop", "backup-drive-recover.service"])
    # (the GRUB drop-in is removed first, by design; it is not a unit or the script)
    first_rm = next(i for i, c in enumerate(muts)
                    if c[0] == "rm" and "99-backup-drive-boot-quirk" not in c[-1])
    assert stop < first_rm
    assert not (setup_host.state / "service-active").exists()


def test_uninstall_refuses_when_the_service_will_not_stop(setup_host: FakeEnv) -> None:
    assert setup_host.run(setup_host.script).returncode == 0
    (setup_host.state / "service-active").touch()
    setup_host.reset_log()
    res = setup_host.run(setup_host.script, "--uninstall", FAKE_SERVICE_STUCK="1")
    assert res.returncode != 0
    assert "still activating" in res.stderr
    assert "nothing was removed" in res.stderr
    assert not any(c[0] == "rm" and "99-backup-drive-boot-quirk" not in c[-1]
                   for c in setup_mutations(setup_host))
    assert _installed(setup_host)


@pytest.mark.parametrize("pre_errors", ["0", "2"])
def test_uninstall_with_either_verify_output_form(setup_host: FakeEnv, pre_errors: str) -> None:
    original_fstab = _r(setup_host, FSTAB).read_bytes()
    assert setup_host.run(setup_host.script, FAKE_VERIFY_ERRORS=pre_errors).returncode == 0
    res = setup_host.run(setup_host.script, "--uninstall", FAKE_VERIFY_ERRORS=pre_errors)
    assert res.returncode == 0, res.stdout + res.stderr
    assert _r(setup_host, FSTAB).read_bytes() == original_fstab


# --- environment and checkout trust ---------------------------------------------


@pytest.mark.parametrize("var", ["BDR_ROOT", "BDR_PRE_HASH"])
def test_test_seams_refused_without_test_mode(setup_host: FakeEnv, var: str) -> None:
    env = {"BDR_TEST_MODE": ""}
    if var == "BDR_PRE_HASH":
        env["BDR_ROOT"] = ""  # only the hash override is left set
    res = setup_host.run(setup_host.script, **env)
    assert res.returncode != 0
    assert "BDR_TEST_MODE" in res.stderr
    assert setup_mutations(setup_host) == []
    assert setup_host.calls() == [], "refused before running anything"


@pytest.mark.parametrize("tool", ["usbreset", "smartctl", "lsusb", "udevadm", "findmnt"])
def test_missing_tool_is_refused(setup_host: FakeEnv, tool: str) -> None:
    (setup_host.tmp / "fakebin" / tool).unlink()
    res = setup_host.run(setup_host.script)
    assert res.returncode != 0
    assert tool in res.stderr
    assert setup_mutations(setup_host) == []


def _other_group() -> str | None:
    me = pwd.getpwuid(os.geteuid()).pw_name
    for gid in os.getgroups():
        name = grp.getgrgid(gid).gr_name
        if name != me:
            return name
    return None


def _private_group_writable(fe: FakeEnv) -> int:
    """Make a source file and its directory writable by the owner's group,
    if that group is the owner's private group; return its gid."""
    timer = fe.script.parent / TIMER_UNIT.name
    st = timer.stat()
    if grp.getgrgid(st.st_gid).gr_name != pwd.getpwuid(st.st_uid).pw_name:
        pytest.skip("the test user's primary group is not a private group")
    timer.chmod(0o664)
    timer.parent.chmod(0o775)
    return st.st_gid


def test_private_group_writable_checkout_is_accepted(setup_host: FakeEnv) -> None:
    _private_group_writable(setup_host)
    res = setup_host.run(setup_host.script)
    assert res.returncode == 0, res.stdout + res.stderr


@pytest.mark.parametrize("target", ["file", "dir", "setup-script"])
def test_group_writable_by_another_group_is_refused(setup_host: FakeEnv, target: str) -> None:
    group = _other_group()
    if group is None:
        pytest.skip("the test user is in no group but its own")
    path = {"file": setup_host.script.parent / TIMER_UNIT.name,
            "dir": setup_host.script.parent.parent,
            "setup-script": setup_host.script}[target]
    shutil.chown(path, group=group)
    path.chmod(path.stat().st_mode | 0o020)
    res = setup_host.run(setup_host.script)
    assert res.returncode != 0
    assert "group-writable" in res.stderr
    assert setup_mutations(setup_host) == []


def test_world_writable_ancestor_is_refused(setup_host: FakeEnv) -> None:
    anc = setup_host.tmp / "checkout"
    anc.chmod(0o777)
    res = setup_host.run(setup_host.script)
    assert res.returncode != 0
    assert "world-writable" in res.stderr
    assert setup_mutations(setup_host) == []


def test_symlinked_source_is_refused(setup_host: FakeEnv) -> None:
    timer = setup_host.script.parent / TIMER_UNIT.name
    real = setup_host.tmp / "elsewhere.timer"
    real.write_bytes(timer.read_bytes())
    timer.unlink()
    timer.symlink_to(real)
    res = setup_host.run(setup_host.script)
    assert res.returncode != 0
    assert "symlink" in res.stderr
    assert setup_mutations(setup_host) == []


def test_bad_argument(setup_host: FakeEnv) -> None:
    res = setup_host.run(setup_host.script, "--bogus")
    assert res.returncode != 0
    assert "usage" in res.stderr.lower()


# --- the embedded pre-change hash -------------------------------------------


def test_embedded_pre_hash_is_the_pre_change_restic_script() -> None:
    """The constant must describe the restic-backup.sh this branch was cut
    from (what office2 runs today). Needs the commit in local history; a
    shallow CI clone skips."""
    try:
        old = subprocess.run(
            ["git", "show", f"{PRE_CHANGE_COMMIT}:scripts/office2/restic-backup.sh"],
            cwd=REPO_ROOT, check=True, capture_output=True,
        ).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        pytest.skip(f"{PRE_CHANGE_COMMIT} not in local history")
    assert f"PRE_1181_BACKUP_SHA256={sha256(old)}" in SETUP_SCRIPT.read_text()


def test_private_group_with_members_is_refused(setup_host: FakeEnv) -> None:
    _private_group_writable(setup_host)
    res = setup_host.run(setup_host.script, FAKE_GROUP_MEMBERS="intruder")
    assert res.returncode != 0
    assert "has other members" in res.stderr
    assert setup_mutations(setup_host) == []


def test_private_group_as_another_accounts_primary_group_is_refused(setup_host: FakeEnv) -> None:
    gid = _private_group_writable(setup_host)
    res = setup_host.run(setup_host.script,
                         FAKE_PASSWD_EXTRA=f"intruder:x:2001:{gid}::/home/intruder:/bin/bash")
    assert res.returncode != 0
    assert "primary group of intruder" in res.stderr
    assert setup_mutations(setup_host) == []


def test_named_acl_entry_is_refused(setup_host: FakeEnv) -> None:
    timer = setup_host.script.parent / TIMER_UNIT.name
    fake = setup_host.tmp / "fakebin" / "getfacl"
    fake.write_text(
        "#!/bin/bash\n"
        f'for a in "$@"; do [[ $a == "{timer}" ]] && {{ echo "user::rw-"; echo "user:intruder:rw-"; '
        'echo "group::r--"; echo "mask::rw-"; echo "other::r--"; }; done\nexit 0\n')
    fake.chmod(0o755)
    res = setup_host.run(setup_host.script)
    assert res.returncode != 0
    assert "ACL" in res.stderr
    assert setup_mutations(setup_host) == []


def test_trivial_acls_are_accepted(setup_host: FakeEnv) -> None:
    fake = setup_host.tmp / "fakebin" / "getfacl"
    fake.write_text("#!/bin/bash\nexit 0\n")  # --skip-base: nothing to show
    fake.chmod(0o755)
    res = setup_host.run(setup_host.script)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "mode bits only" not in res.stdout


def test_without_getfacl_says_mode_bits_only(setup_host: FakeEnv) -> None:
    res = setup_host.run(setup_host.script)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "mode bits only" in res.stdout


def test_install_always_reloads(setup_host: FakeEnv) -> None:
    assert setup_host.run(setup_host.script).returncode == 0
    setup_host.reset_log()
    assert setup_host.run(setup_host.script).returncode == 0
    assert ["daemon-reload"] in setup_host.calls_to("systemctl")
