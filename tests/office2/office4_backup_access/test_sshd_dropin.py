"""T012: the sshd drop-in is exactly contract rev 2 §4, and nothing leaks global."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from .conftest import DROPIN

# Contract rev 2 §4, directive -> exact value.
REQUIRED = {
    "ChrootDirectory": "/mnt/backups/office4",
    "ForceCommand": "internal-sftp -u 0027",
    "AuthenticationMethods": "publickey",
    "PasswordAuthentication": "no",
    "PermitTTY": "no",
    "AllowTcpForwarding": "no",
    "AllowStreamLocalForwarding": "no",
    "AllowAgentForwarding": "no",
    "X11Forwarding": "no",
    "PermitTunnel": "no",
}


def _directives(text: str) -> list[tuple[str, str]]:
    out = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, _, value = line.partition(" ")
        out.append((key, value.strip()))
    return out


def test_every_required_directive_has_the_exact_value() -> None:
    directives = dict(_directives(DROPIN.read_text()))
    for key, value in REQUIRED.items():
        assert directives.get(key) == value, key


def test_match_user_office4_backup_is_the_only_match() -> None:
    matches = [v for k, v in _directives(DROPIN.read_text()) if k == "Match"]
    assert matches == ["User office4-backup"]


def test_no_directive_precedes_the_match() -> None:
    directives = _directives(DROPIN.read_text())
    assert directives[0] == ("Match", "User office4-backup")
    # Positive control for the helper: a directive before Match IS detected.
    leaky = "PermitTTY no\n" + DROPIN.read_text()
    assert _directives(leaky)[0][0] != "Match"


def test_no_directive_outside_the_required_set() -> None:
    keys = {k for k, _ in _directives(DROPIN.read_text())} - {"Match"}
    assert keys == set(REQUIRED)


SSHD = shutil.which("sshd") or ("/usr/sbin/sshd" if os.path.exists("/usr/sbin/sshd") else None)
SSH_KEYGEN = shutil.which("ssh-keygen")


@pytest.fixture
def sshd_config(tmp_path: Path) -> Path:
    if SSHD is None or SSH_KEYGEN is None:
        pytest.skip("sshd/ssh-keygen not installed")
    hostkey = tmp_path / "hostkey"
    subprocess.run([SSH_KEYGEN, "-q", "-t", "ed25519", "-N", "", "-f", str(hostkey)], check=True)
    confd = tmp_path / "sshd_config.d"
    confd.mkdir()
    shutil.copy(DROPIN, confd / "20-office4-backup.conf")
    main = tmp_path / "sshd_config"
    main.write_text(
        f"HostKey {hostkey}\nPidFile {tmp_path}/sshd.pid\nInclude {confd}/*.conf\n"
    )
    return main


def _effective(main: Path, user: str) -> str:
    assert SSHD is not None
    res = subprocess.run(
        [SSHD, "-T", "-f", str(main), "-C", f"user={user},host=office4,addr=192.168.1.97"],
        check=False, capture_output=True, text=True,
    )
    assert res.returncode == 0, res.stderr
    return res.stdout


def test_real_sshd_accepts_the_dropin(sshd_config: Path) -> None:
    assert SSHD is not None
    res = subprocess.run([SSHD, "-t", "-f", str(sshd_config)], check=False, capture_output=True, text=True)
    assert res.returncode == 0, res.stderr


def test_real_sshd_applies_the_jail_to_office4_backup_only(sshd_config: Path) -> None:
    jailed = _effective(sshd_config, "office4-backup")
    assert "chrootdirectory /mnt/backups/office4" in jailed
    assert "forcecommand internal-sftp -u 0027" in jailed
    assert "permittty no" in jailed
    # Control: another user is untouched by the Match block.
    other = _effective(sshd_config, "kgale")
    assert "chrootdirectory none" in other
    assert "forcecommand none" in other
