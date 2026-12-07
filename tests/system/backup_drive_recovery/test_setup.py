"""#1181: the Tier 0 setup script, driven only against a fake root.

Every refusal is paired with a positive control on the same fixture, so a
test cannot pass merely because the script is broken some other way.
"""

from __future__ import annotations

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
    res = setup_host.run(SETUP_SCRIPT, FAKE_UID="1000")
    assert res.returncode != 0
    assert "root" in res.stderr
    assert setup_mutations(setup_host) == []


@pytest.mark.skipif(SETUP_SCRIPT.stat().st_uid == 0, reason="checkout owned by root is always trusted")
def test_refuses_a_checkout_owned_by_another_account(setup_host: FakeEnv) -> None:
    """Root must not install files another account (claude) could have changed."""
    res = setup_host.run(SETUP_SCRIPT, SUDO_USER="nobody-else")
    assert res.returncode != 0
    assert "owned by" in res.stderr
    assert setup_mutations(setup_host) == []


def test_install_as_root(setup_host: FakeEnv) -> None:
    root = setup_host.root
    res = setup_host.run(SETUP_SCRIPT)
    assert res.returncode == 0, res.stdout + res.stderr
    # runtime script: a copy, never a symlink, 0755
    dest = _r(setup_host, BIN)
    assert not dest.is_symlink()
    assert dest.read_bytes() == RECOVER_SCRIPT.read_bytes()
    assert dest.stat().st_mode & 0o777 == 0o755
    assert ["-o", "root", "-g", "root", "-m", "0755", str(RECOVER_SCRIPT), str(dest)] in \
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
    assert setup_host.run(SETUP_SCRIPT).returncode == 0
    fstab_before = _r(setup_host, FSTAB).read_bytes()
    setup_host.reset_log()
    res = setup_host.run(SETUP_SCRIPT)
    assert res.returncode == 0, res.stdout + res.stderr
    assert setup_mutations(setup_host) == []
    assert _r(setup_host, FSTAB).read_bytes() == fstab_before
    assert ["cat", "mnt-backups.automount"] in setup_host.calls_to("systemctl")


def test_dry_run_changes_nothing(setup_host: FakeEnv) -> None:
    fstab_before = _r(setup_host, FSTAB).read_bytes()
    res = setup_host.run(SETUP_SCRIPT, "--dry-run")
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
    res = setup_host.run(SETUP_SCRIPT)
    assert res.returncode != 0
    assert "fstab" in res.stderr
    assert setup_mutations(setup_host) == []
    assert not _installed(setup_host)


def test_fstab_duplicate_line_is_refused(setup_host: FakeEnv) -> None:
    fstab = _r(setup_host, FSTAB)
    fstab.write_text(fstab.read_text() + OLD_FSTAB_LINE + "\n")
    res = setup_host.run(SETUP_SCRIPT)
    assert res.returncode != 0
    assert setup_mutations(setup_host) == []


def test_unreadable_verify_summary_is_refused(setup_host: FakeEnv) -> None:
    res = setup_host.run(SETUP_SCRIPT, FAKE_VERIFY_GARBLED="1")
    assert res.returncode != 0
    assert "verify" in res.stderr
    assert setup_mutations(setup_host) == []


def test_pre_existing_verify_errors_do_not_block(setup_host: FakeEnv) -> None:
    """findmnt --verify counts an absent source as an error even with nofail;
    the edit is judged by whether it adds errors."""
    res = setup_host.run(SETUP_SCRIPT, FAKE_VERIFY_ERRORS="2")
    assert res.returncode == 0, res.stdout + res.stderr
    assert NEW_FSTAB_LINE in _fstab_lines(setup_host)
    assert "already has 2" in res.stdout


@pytest.mark.parametrize("pre_errors", ["0", "2"])
def test_fstab_edit_that_adds_verify_errors_is_reverted(setup_host: FakeEnv,
                                                        pre_errors: str) -> None:
    before = _r(setup_host, FSTAB).read_bytes()
    (setup_host.state / "verify-fail-after-edit").touch()
    res = setup_host.run(SETUP_SCRIPT, FAKE_VERIFY_ERRORS=pre_errors)
    assert res.returncode != 0
    assert "put back" in res.stderr
    assert _r(setup_host, FSTAB).read_bytes() == before
    assert ["enable", "--now", "backup-drive-recover.timer"] not in \
        setup_host.calls_to("systemctl")


def test_live_backup_hash_mismatch_is_refused(setup_host: FakeEnv) -> None:
    _r(setup_host, LIVE).write_text(FAKE_OLD_BACKUP + "# hand edit on office2\n")
    res = setup_host.run(SETUP_SCRIPT)
    assert res.returncode != 0
    assert "backup.sh" in res.stderr and "hash" in res.stderr
    assert setup_mutations(setup_host) == []
    assert _r(setup_host, FSTAB).read_text().count(OLD_FSTAB_LINE) == 1


def test_live_backup_already_current_is_accepted(setup_host: FakeEnv) -> None:
    _r(setup_host, LIVE).write_bytes(RESTIC_SCRIPT.read_bytes())
    res = setup_host.run(SETUP_SCRIPT)
    assert res.returncode == 0, res.stdout + res.stderr
    assert not (_r(setup_host, LIVE).parent / "backup.sh.pre-1181").exists()


def test_missing_automount_unit_fails(setup_host: FakeEnv) -> None:
    res = setup_host.run(SETUP_SCRIPT, FAKE_AUTOMOUNT_RC="1")
    assert res.returncode != 0
    assert "mnt-backups.automount" in res.stderr
    assert ["enable", "--now", "backup-drive-recover.timer"] not in \
        setup_host.calls_to("systemctl")


def test_runtime_symlink_is_replaced_by_a_copy(setup_host: FakeEnv) -> None:
    dest = _r(setup_host, BIN)
    dest.symlink_to(RECOVER_SCRIPT)
    res = setup_host.run(SETUP_SCRIPT)
    assert res.returncode == 0, res.stdout + res.stderr
    assert not dest.is_symlink()
    assert dest.read_bytes() == RECOVER_SCRIPT.read_bytes()


# --- uninstall ----------------------------------------------------------------


def test_uninstall_reverses_install(setup_host: FakeEnv) -> None:
    original_fstab = _r(setup_host, FSTAB).read_bytes()
    assert setup_host.run(SETUP_SCRIPT).returncode == 0
    setup_host.reset_log()
    res = setup_host.run(SETUP_SCRIPT, "--uninstall")
    assert res.returncode == 0, res.stdout + res.stderr
    assert _r(setup_host, FSTAB).read_bytes() == original_fstab
    assert not _installed(setup_host)
    for unit in (SERVICE_UNIT, TIMER_UNIT):
        assert not _r(setup_host, UNITS / unit.name).exists()
    assert _r(setup_host, LIVE).read_text() == FAKE_OLD_BACKUP
    assert _r(setup_host, LIVE).stat().st_mode & 0o777 == 0o750
    assert not (_r(setup_host, LIVE).parent / "backup.sh.pre-1181").exists()
    sc = setup_host.calls_to("systemctl")
    assert ["disable", "--now", "backup-drive-recover.timer"] in sc
    assert ["daemon-reload"] in sc
    assert "security-baseline-ops.md" in res.stdout


def test_uninstall_refuses_on_fstab_mismatch(setup_host: FakeEnv) -> None:
    assert setup_host.run(SETUP_SCRIPT).returncode == 0
    fstab = _r(setup_host, FSTAB)
    fstab.write_text(fstab.read_text().replace(NEW_FSTAB_LINE, NEW_FSTAB_LINE + " "))
    setup_host.reset_log()
    res = setup_host.run(SETUP_SCRIPT, "--uninstall")
    assert res.returncode != 0
    assert "fstab" in res.stderr
    assert setup_mutations(setup_host) == []
    assert _installed(setup_host)


def test_uninstall_dry_run_changes_nothing(setup_host: FakeEnv) -> None:
    assert setup_host.run(SETUP_SCRIPT).returncode == 0
    setup_host.reset_log()
    res = setup_host.run(SETUP_SCRIPT, "--uninstall", "--dry-run")
    assert res.returncode == 0, res.stdout + res.stderr
    assert setup_mutations(setup_host) == []
    assert _installed(setup_host)


def test_uninstall_on_a_clean_host_is_a_no_op(setup_host: FakeEnv) -> None:
    res = setup_host.run(SETUP_SCRIPT, "--uninstall")
    assert res.returncode == 0, res.stdout + res.stderr
    assert setup_mutations(setup_host) == []


def test_bad_argument(setup_host: FakeEnv) -> None:
    res = setup_host.run(SETUP_SCRIPT, "--bogus")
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
