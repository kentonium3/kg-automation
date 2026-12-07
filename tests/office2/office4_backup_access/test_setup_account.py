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
    backups = str(_root(office2) / "mnt/backups")
    assert office2.calls_to("findmnt") == [["-n", "-t", "ext4", "--mountpoint", backups]]
    # The path is touched first, so an automount fires before the check (#1181).
    assert office2.calls_to("stat")[0] == [backups + "/."]


def test_refuses_an_autofs_trigger_alone(office2: FakeEnv) -> None:
    """#1181: with x-systemd.automount an autofs trigger sits on /mnt/backups
    even when the drive is absent; building the jail there would land on the
    root filesystem."""
    res = office2.run(SETUP_SCRIPT, VALID_KEY, FAKE_MOUNT_FSTYPE="autofs")
    assert res.returncode != 0
    assert "mountpoint" in res.stderr
    assert mutations(office2) == []
    assert not _dropin_installed(office2)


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


# --- F2 (post-merge): confinement is validated before the key is authorised --


AUTH_KEYS = Path("home/office4-backup/.ssh/authorized_keys")
OLD_WORKING_DROPIN = DROPIN.read_text() + "# an older, working revision\n"
ROTATED_KEY = VALID_KEY.replace("t4u5", "t4u6").replace(" office4-backup", " rotated")


def _auth_keys(fe: FakeEnv) -> Path:
    return _root(fe) / AUTH_KEYS


def _key_install_index(fe: FakeEnv) -> int:
    calls = fe.calls()
    hits = [i for i, c in enumerate(calls)
            if c[0] == "install" and c[-1].endswith("/.ssh/authorized_keys")]
    assert len(hits) == 1, calls
    return hits[0]


def _index(fe: FakeEnv, call: list[str]) -> int:
    calls = fe.calls()
    assert call in calls, calls
    return calls.index(call)


VALIDATION_FAILURES = [
    pytest.param({"FAKE_SSHD_T_RC": "1"}, id="sshd-t"),
    pytest.param({"FAKE_SSHD_TT_OUT": "chrootdirectory none\nforcecommand none"}, id="sshd-T"),
]


@pytest.mark.parametrize("failure", VALIDATION_FAILURES)
def test_first_install_failure_leaves_no_authorized_keys(office2: FakeEnv,
                                                         failure: dict[str, str]) -> None:
    res = office2.run(SETUP_SCRIPT, VALID_KEY, **failure)
    assert res.returncode != 0
    assert not _auth_keys(office2).exists()
    assert not any(c[-1].endswith("/.ssh/authorized_keys") for c in office2.calls_to("install"))
    assert not _dropin_installed(office2)
    # Control: the same fixture without the failure authorises the key.
    control = office2.run(SETUP_SCRIPT, VALID_KEY)
    assert control.returncode == 0, control.stderr
    assert _auth_keys(office2).read_text() == VALID_KEY + "\n"


@pytest.mark.parametrize("failure", VALIDATION_FAILURES)
def test_failed_rerun_restores_a_previous_working_dropin_and_keeps_the_old_key(
    office2: FakeEnv, failure: dict[str, str]
) -> None:
    first = office2.run(SETUP_SCRIPT, VALID_KEY)
    assert first.returncode == 0, first.stderr
    dest = _root(office2) / DROPIN_DEST
    dest.write_text(OLD_WORKING_DROPIN)  # an older revision that was working
    before = dest.read_bytes()
    office2.reset_log()
    res = office2.run(SETUP_SCRIPT, ROTATED_KEY, **failure)
    assert res.returncode != 0
    assert _dropin_install_attempted(office2), "the new drop-in was staged, then rolled back"
    assert dest.read_bytes() == before, "the previous drop-in is restored byte-identical"
    assert _auth_keys(office2).read_text() == VALID_KEY + "\n", "the old key is kept"
    assert "restored" in res.stderr
    assert ["reload", "ssh"] not in office2.calls_to("systemctl")
    # Control: the same re-run without the failure installs both new pieces.
    ok = office2.run(SETUP_SCRIPT, ROTATED_KEY)
    assert ok.returncode == 0, ok.stderr
    assert dest.read_text() == DROPIN.read_text()
    assert _auth_keys(office2).read_text() == ROTATED_KEY + "\n"


@pytest.mark.parametrize("failure", VALIDATION_FAILURES)
def test_failed_rerun_never_deletes_an_identical_working_dropin(
    office2: FakeEnv, failure: dict[str, str]
) -> None:
    first = office2.run(SETUP_SCRIPT, VALID_KEY)
    assert first.returncode == 0, first.stderr
    office2.reset_log()
    res = office2.run(SETUP_SCRIPT, ROTATED_KEY, **failure)
    assert res.returncode != 0
    assert (_root(office2) / DROPIN_DEST).read_text() == DROPIN.read_text()
    assert _auth_keys(office2).read_text() == VALID_KEY + "\n"
    # Control: without the failure, the rotation lands.
    ok = office2.run(SETUP_SCRIPT, ROTATED_KEY)
    assert ok.returncode == 0, ok.stderr
    assert _auth_keys(office2).read_text() == ROTATED_KEY + "\n"


def test_failure_with_no_dropin_to_restore_removes_a_stale_key(office2: FakeEnv) -> None:
    """A key left by an earlier half-finished run, with no confinement on disk,
    must not stay authorised after this run fails."""
    stale = _auth_keys(office2)
    stale.parent.mkdir(parents=True)
    stale.write_text(VALID_KEY + "\n")
    res = office2.run(SETUP_SCRIPT, VALID_KEY, FAKE_SSHD_T_RC="1")
    assert res.returncode != 0
    assert not stale.exists()
    assert not _dropin_installed(office2)
    # Control: the same fixture without the failure keeps the key and the jail.
    stale.write_text(VALID_KEY + "\n")
    ok = office2.run(SETUP_SCRIPT, VALID_KEY)
    assert ok.returncode == 0, ok.stderr
    assert stale.read_text() == VALID_KEY + "\n"
    assert _dropin_installed(office2)


def test_success_path_writes_the_key_last(office2: FakeEnv) -> None:
    res = office2.run(SETUP_SCRIPT, VALID_KEY)
    assert res.returncode == 0, res.stderr
    key_at = _key_install_index(office2)
    spec = "user=office4-backup,host=office4,addr=192.168.1.97"
    assert _index(office2, ["sshd", "-t"]) < key_at
    assert _index(office2, ["sshd", "-T", "-C", spec]) < key_at
    assert _index(office2, ["systemctl", "reload", "ssh"]) < key_at
    dropin_at = next(i for i, c in enumerate(office2.calls())
                     if c[0] == "install" and c[-1].endswith("sshd_config.d/"))
    assert dropin_at < key_at
    # No mutating command follows the key write.
    assert [c for c in office2.calls()[key_at + 1:] if c[0] in
            {"useradd", "chown", "chmod", "install", "mv", "cp", "rm"}] == []


def test_reload_message_when_ssh_active(office2: FakeEnv) -> None:
    res = office2.run(SETUP_SCRIPT, VALID_KEY, FAKE_SSH_ACTIVE_RC="0")
    assert res.returncode == 0, res.stderr
    assert "ssh.service reloaded" in res.stdout
    assert "next connection" not in res.stdout


def test_reload_message_when_ssh_inactive(office2: FakeEnv) -> None:
    res = office2.run(SETUP_SCRIPT, VALID_KEY, FAKE_SSH_ACTIVE_RC="3")
    assert res.returncode == 0, res.stderr
    assert "socket-activated sshd reads the config at the next connection" in res.stdout
    assert "ssh.service reloaded" not in res.stdout
