"""T013/T016: the Tier 0 office2 account setup, driven only against fakes.

Every refusal is paired with a same-fixture positive control, so a test cannot
pass merely because the script is broken in some other way.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from .conftest import DROPIN, SETUP_SCRIPT, VALID_KEY, FakeEnv, mutations

DROPIN_DEST = Path("etc/ssh/sshd_config.d/20-office4-backup.conf")


def _root(fe: FakeEnv) -> Path:
    return Path(fe.env["O4B_ROOT"])


def _dropin_installed(fe: FakeEnv) -> bool:
    return (_root(fe) / DROPIN_DEST).exists()


def _dropin_install_attempted(fe: FakeEnv) -> bool:
    return any(c and c[-1].endswith("sshd_config.d/") for c in fe.calls_to("install"))


# --- refusals, each with its control ---------------------------------------


def test_refuses_when_not_root(office2: FakeEnv) -> None:
    res = office2.run(SETUP_SCRIPT, VALID_KEY, FAKE_UID="1000")
    assert res.returncode != 0
    assert "root" in res.stderr
    assert mutations(office2) == []


def test_control_proceeds_as_root(office2: FakeEnv) -> None:
    res = office2.run(SETUP_SCRIPT, VALID_KEY, FAKE_UID="0")
    assert res.returncode == 0, res.stderr
    assert _dropin_installed(office2)


def test_refuses_without_mountpoint(office2: FakeEnv) -> None:
    res = office2.run(SETUP_SCRIPT, VALID_KEY, FAKE_MOUNT_RC="1")
    assert res.returncode != 0
    assert "mountpoint" in res.stderr
    assert mutations(office2) == []
    assert not _dropin_installed(office2)


def test_control_proceeds_with_mountpoint(office2: FakeEnv) -> None:
    res = office2.run(SETUP_SCRIPT, VALID_KEY, FAKE_MOUNT_RC="0")
    assert res.returncode == 0, res.stderr
    assert office2.calls_to("mountpoint") == [["-q", str(_root(office2) / "mnt/backups")]]


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABAQ office4",
        'command="/bin/sh" ' + VALID_KEY,
        "no-pty " + VALID_KEY,
        VALID_KEY + "\n" + VALID_KEY,
        "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5short",
        "ssh-ed25519 " + "A" * 68,
    ],
    ids=["empty", "rsa", "command-option", "no-pty-option", "two-lines", "short", "wrong-blob"],
)
def test_refuses_malformed_key(office2: FakeEnv, bad: str) -> None:
    res = office2.run(SETUP_SCRIPT, bad)
    assert res.returncode != 0
    assert "key" in res.stderr.lower()
    assert mutations(office2) == []


@pytest.mark.parametrize(
    "good", [VALID_KEY, VALID_KEY.split(" office4")[0]], ids=["with-comment", "no-comment"]
)
def test_control_accepts_valid_key_line(office2: FakeEnv, good: str) -> None:
    res = office2.run(SETUP_SCRIPT, good)
    assert res.returncode == 0, res.stderr
    ak = _root(office2) / "home/office4-backup/.ssh/authorized_keys"
    assert ak.read_text() == good + "\n"


def test_refuses_without_argument(office2: FakeEnv) -> None:
    res = office2.run(SETUP_SCRIPT)
    assert res.returncode != 0
    assert "usage" in res.stderr.lower()
    assert mutations(office2) == []


# --- dry run ----------------------------------------------------------------


def test_dry_run_prints_steps_and_changes_nothing(office2: FakeEnv) -> None:
    res = office2.run(SETUP_SCRIPT, "--dry-run", VALID_KEY)
    assert res.returncode == 0, res.stderr
    assert mutations(office2) == []
    assert office2.calls_to("sshd") == []
    assert ["reload", "ssh"] not in office2.calls_to("systemctl")
    assert not _dropin_installed(office2)
    assert not (_root(office2) / "home/office4-backup").exists()
    assert "useradd" in res.stdout and "DRY-RUN" in res.stdout


# --- happy path: the exact host changes -------------------------------------


def test_happy_path_applies_contract_layout(office2: FakeEnv) -> None:
    root = _root(office2)
    res = office2.run(SETUP_SCRIPT, VALID_KEY)
    assert res.returncode == 0, res.stderr
    assert [
        "--system", "--create-home", "--home-dir", str(root / "home/office4-backup"),
        "--shell", "/usr/sbin/nologin", "--user-group", "office4-backup",
    ] in office2.calls_to("useradd")
    chowns = office2.calls_to("chown")
    chmods = office2.calls_to("chmod")
    assert ["root:secondbrain", str(root / "mnt/backups")] in chowns
    assert ["0750", str(root / "mnt/backups")] in chmods
    installs = office2.calls_to("install")
    assert ["-d", "-o", "root", "-g", "root", "-m", "0755",
            str(root / "mnt/backups/office4")] in installs
    assert ["-d", "-o", "office4-backup", "-g", "claude", "-m", "2750",
            str(root / "mnt/backups/office4/state")] in installs
    assert ["-m", "0644", "-o", "root", "-g", "root", str(DROPIN),
            str(root / "etc/ssh/sshd_config.d") + "/"] in installs
    assert (root / DROPIN_DEST).read_text() == DROPIN.read_text()
    assert ["-t"] in office2.calls_to("sshd")
    assert ["-T", "-C", "user=office4-backup,host=office4,addr=192.168.1.97"] in \
        office2.calls_to("sshd")
    # authorized_keys 0600 and .ssh 0700, owned by the account.
    ssh_dir = root / "home/office4-backup/.ssh"
    assert ["-d", "-o", "office4-backup", "-g", "office4-backup", "-m", "0700",
            str(ssh_dir)] in installs
    assert any(c[:6] == ["-m", "0600", "-o", "office4-backup", "-g", "office4-backup"]
               and c[-1] == str(ssh_dir / "authorized_keys") for c in installs)
    assert "verify-office4-backup-access.sh" in res.stdout


def test_steps_are_printed_before_they_run(office2: FakeEnv) -> None:
    res = office2.run(SETUP_SCRIPT, VALID_KEY)
    assert res.returncode == 0, res.stderr
    assert "+ useradd" in res.stdout
    assert "+ systemctl reload ssh" in res.stdout


# --- sshd validation rollback -----------------------------------------------


def test_sshd_t_failure_removes_dropin(office2: FakeEnv) -> None:
    res = office2.run(SETUP_SCRIPT, VALID_KEY, FAKE_SSHD_T_RC="1")
    assert res.returncode != 0
    assert _dropin_install_attempted(office2)  # it was installed, then rolled back
    assert "removed" in res.stderr
    assert not _dropin_installed(office2)
    assert ["reload", "ssh"] not in office2.calls_to("systemctl")


def test_control_sshd_t_success_keeps_dropin(office2: FakeEnv) -> None:
    res = office2.run(SETUP_SCRIPT, VALID_KEY, FAKE_SSHD_T_RC="0")
    assert res.returncode == 0, res.stderr
    assert _dropin_installed(office2)


@pytest.mark.parametrize(
    "output",
    [
        "forcecommand internal-sftp -u 0027\nchrootdirectory none",
        "chrootdirectory /mnt/backups/office4\nforcecommand none",
        "chrootdirectory /mnt/backups/office4x\nforcecommand internal-sftp -u 0027",
    ],
    ids=["no-chroot", "no-forcecommand", "chroot-prefix-only"],
)
def test_sshd_T_missing_jail_removes_dropin(office2: FakeEnv, output: str) -> None:
    res = office2.run(SETUP_SCRIPT, VALID_KEY, FAKE_SSHD_TT_OUT=output)
    assert res.returncode != 0
    assert _dropin_install_attempted(office2)
    assert "removed" in res.stderr
    assert not _dropin_installed(office2)
    assert ["reload", "ssh"] not in office2.calls_to("systemctl")


def test_control_sshd_T_with_jail_keeps_dropin(office2: FakeEnv) -> None:
    res = office2.run(
        SETUP_SCRIPT, VALID_KEY,
        FAKE_SSHD_TT_OUT="chrootdirectory /mnt/backups/office4\nforcecommand internal-sftp -u 0027",
    )
    assert res.returncode == 0, res.stderr
    assert _dropin_installed(office2)


# --- reload only when active ------------------------------------------------


def test_reload_skipped_when_ssh_inactive(office2: FakeEnv) -> None:
    res = office2.run(SETUP_SCRIPT, VALID_KEY, FAKE_SSH_ACTIVE_RC="3")
    assert res.returncode == 0, res.stderr
    assert ["reload", "ssh"] not in office2.calls_to("systemctl")


def test_control_reload_runs_when_ssh_active(office2: FakeEnv) -> None:
    res = office2.run(SETUP_SCRIPT, VALID_KEY, FAKE_SSH_ACTIVE_RC="0")
    assert res.returncode == 0, res.stderr
    assert ["reload", "ssh"] in office2.calls_to("systemctl")


# --- repository move: never overwrite ---------------------------------------


def test_interim_repo_moved_when_destination_absent(office2: FakeEnv) -> None:
    root = _root(office2)
    interim = root / "mnt/backups/office4-restic"
    interim.mkdir()
    (interim / "config").write_text("interim")
    res = office2.run(SETUP_SCRIPT, VALID_KEY)
    assert res.returncode == 0, res.stderr
    assert office2.calls_to("mv") == [[str(interim), str(root / "mnt/backups/office4/repo")]]
    assert (root / "mnt/backups/office4/repo/config").read_text() == "interim"
    assert ["-R", "office4-backup:office4-backup", str(root / "mnt/backups/office4/repo")] \
        in office2.calls_to("chown")


def test_existing_repo_is_never_overwritten(office2: FakeEnv) -> None:
    root = _root(office2)
    interim = root / "mnt/backups/office4-restic"
    interim.mkdir()
    (interim / "config").write_text("interim")
    repo = root / "mnt/backups/office4/repo"
    repo.mkdir(parents=True)
    (repo / "config").write_text("live")
    res = office2.run(SETUP_SCRIPT, VALID_KEY)
    assert res.returncode == 0, res.stderr
    assert office2.calls_to("mv") == []
    assert (repo / "config").read_text() == "live"
    assert (interim / "config").read_text() == "interim"
    assert not any(c[:1] == ["-d"] and c[-1] == str(repo) for c in office2.calls_to("install"))


def test_empty_repo_created_when_neither_exists(office2: FakeEnv) -> None:
    root = _root(office2)
    res = office2.run(SETUP_SCRIPT, VALID_KEY)
    assert res.returncode == 0, res.stderr
    assert office2.calls_to("mv") == []
    assert ["-d", "-o", "office4-backup", "-g", "office4-backup", "-m", "0700",
            str(root / "mnt/backups/office4/repo")] in office2.calls_to("install")


# --- idempotency ------------------------------------------------------------


def test_rerun_records_no_mutation(office2: FakeEnv) -> None:
    root = _root(office2)
    (root / "mnt/backups/office4-restic").mkdir()
    first = office2.run(SETUP_SCRIPT, VALID_KEY)
    assert first.returncode == 0, first.stderr
    assert mutations(office2) != []  # control: the first run did change things
    office2.reset_log()
    second = office2.run(SETUP_SCRIPT, VALID_KEY)
    assert second.returncode == 0, second.stderr
    assert mutations(office2) == []


def test_rerun_with_new_key_replaces_authorized_keys(office2: FakeEnv) -> None:
    first = office2.run(SETUP_SCRIPT, VALID_KEY)
    assert first.returncode == 0, first.stderr
    new_key = VALID_KEY.replace("t4u5", "t4u6").replace(" office4-backup", " rotated")
    office2.reset_log()
    second = office2.run(SETUP_SCRIPT, new_key)
    assert second.returncode == 0, second.stderr
    ak = _root(office2) / "home/office4-backup/.ssh/authorized_keys"
    assert ak.read_text() == new_key + "\n"
    assert office2.calls_to("useradd") == []
