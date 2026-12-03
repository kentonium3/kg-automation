"""T015/T016: the office4 installer (kgale, no sudo), against fakes.

HOME is a tmp dir; ssh/ssh-keygen/systemctl are fakes. The WP01 producer files
are stood in by a tmp source dir (O4B_SRC_DIR), so this lane never depends on
or edits them.
"""

from __future__ import annotations

import stat
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from .conftest import INSTALL_FAKES, INSTALL_SCRIPT, REAL_SSH, FakeEnv, make_fake_env

# The installer verifies its stanza with `ssh -G`; the fakes delegate that to the
# real client, which only parses the tmp config and never connects.
pytestmark = pytest.mark.skipif(REAL_SSH is None, reason="needs the OpenSSH client for ssh -G")

FP = "SHA256:VwgbKsEy5w6un6WVVVIRZbNkcwHQFkpn8sq7koPzrZE"
OTHER_FP = "SHA256:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
REMOTE_LINE = f"256 {FP} root@office2 (ED25519)"
LOCAL_OUT = f"# Host 192.168.1.158 found: line 3 \n192.168.1.158 ED25519 {FP}"
BEGIN = "# >>> office4-backup >>>"
END = "# <<< office4-backup <<<"
SOURCES = ["office4-backup.sh", "excludes.txt", "office4-backup.service", "office4-backup.timer"]


@pytest.fixture
def office4(tmp_path: Path) -> Iterator[FakeEnv]:
    fe = make_fake_env(tmp_path, INSTALL_FAKES)
    src = tmp_path / "src"
    src.mkdir()
    for name in SOURCES:
        (src / name).write_text(f"# stand-in for {name}\n")
    (tmp_path / "home" / ".ssh").mkdir(mode=0o700)
    (tmp_path / "home" / ".ssh" / "known_hosts").write_text("192.168.1.158 ssh-ed25519 AAAA\n")
    fe.env.update(O4B_SRC_DIR=str(src), FAKE_REMOTE_FP_LINE=REMOTE_LINE, FAKE_LOCAL_FP_OUT=LOCAL_OUT)
    (tmp_path / "fakestate" / "remote").mkdir()
    yield fe


def _home(fe: FakeEnv) -> Path:
    return Path(fe.env["HOME"])


def _mode(p: Path) -> int:
    return stat.S_IMODE(p.stat().st_mode)


def _config(fe: FakeEnv) -> Path:
    return _home(fe) / ".ssh" / "config"


# --- refusals and controls --------------------------------------------------


def test_refuses_as_root(office4: FakeEnv) -> None:
    res = office4.run(INSTALL_SCRIPT, FAKE_UID="0")
    assert res.returncode != 0
    assert "root" in res.stderr
    assert not _config(office4).exists()


def test_control_runs_as_kgale(office4: FakeEnv) -> None:
    res = office4.run(INSTALL_SCRIPT, FAKE_UID="1000")
    assert res.returncode == 0, res.stderr
    assert _config(office4).exists()


def test_refuses_fingerprint_mismatch(office4: FakeEnv) -> None:
    res = office4.run(INSTALL_SCRIPT, FAKE_REMOTE_FP_LINE=f"256 {OTHER_FP} root@office2 (ED25519)")
    assert res.returncode != 0
    assert "mismatch" in res.stderr.lower()
    assert FP in res.stdout + res.stderr and OTHER_FP in res.stdout + res.stderr
    assert not _config(office4).exists()
    assert not (_home(office4) / ".ssh/office4_backup_ed25519").exists()


def test_control_fingerprint_match_proceeds(office4: FakeEnv) -> None:
    res = office4.run(INSTALL_SCRIPT)
    assert res.returncode == 0, res.stderr
    assert FP in res.stdout
    assert ["office2-claude", "ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub"] == \
        office4.calls_to("ssh")[0][-2:]
    assert ["-F", "192.168.1.158", "-l", "-f", str(_home(office4) / ".ssh/known_hosts")] in \
        office4.calls_to("ssh-keygen")


def test_refuses_when_lan_host_key_not_known(office4: FakeEnv) -> None:
    res = office4.run(INSTALL_SCRIPT, FAKE_LOCAL_FP_OUT="")
    assert res.returncode != 0
    assert "known_hosts" in res.stderr
    assert not _config(office4).exists()


def test_refuses_when_remote_fingerprint_unreadable(office4: FakeEnv) -> None:
    res = office4.run(INSTALL_SCRIPT, FAKE_REMOTE_FP_LINE="")
    assert res.returncode != 0
    assert "fingerprint" in res.stderr.lower()
    assert not _config(office4).exists()


def test_refuses_when_a_source_file_is_missing(office4: FakeEnv) -> None:
    (Path(office4.env["O4B_SRC_DIR"]) / "excludes.txt").unlink()
    res = office4.run(INSTALL_SCRIPT)
    assert res.returncode != 0
    assert "excludes.txt" in res.stderr
    assert not (_home(office4) / ".config/systemd/user/office4-backup.service").exists()


# --- key --------------------------------------------------------------------


def test_generates_key_without_passphrase_when_absent(office4: FakeEnv) -> None:
    res = office4.run(INSTALL_SCRIPT)
    assert res.returncode == 0, res.stderr
    gens = [c for c in office4.calls_to("ssh-keygen") if "-t" in c]
    assert len(gens) == 1
    g = gens[0]
    assert g[g.index("-t") + 1] == "ed25519"
    assert g[g.index("-N") + 1] == ""
    assert g[g.index("-f") + 1] == str(_home(office4) / ".ssh/office4_backup_ed25519")
    assert "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5FAKEFAKEFAKE office4-backup" in res.stdout


def test_existing_key_is_not_regenerated(office4: FakeEnv) -> None:
    key = _home(office4) / ".ssh/office4_backup_ed25519"
    key.write_text("EXISTING")
    key.chmod(0o600)
    Path(str(key) + ".pub").write_text("ssh-ed25519 AAAAexisting office4-backup\n")
    res = office4.run(INSTALL_SCRIPT)
    assert res.returncode == 0, res.stderr
    assert [c for c in office4.calls_to("ssh-keygen") if "-t" in c] == []
    assert key.read_text() == "EXISTING"


# --- client stanza ----------------------------------------------------------


EXPECTED_STANZA = [
    "Host office2-backup",
    "  HostName 192.168.1.158",
    "  User office4-backup",
    "  IdentityFile ~/.ssh/office4_backup_ed25519",
    "  IdentitiesOnly yes",
    "  BatchMode yes",
    "  StrictHostKeyChecking yes",
    "  ConnectTimeout 20",
    "  ServerAliveInterval 30",
    "  ServerAliveCountMax 4",
    "# Close the block: the rest of the file applies to every host again, so its",
    "# leading global directives (and any Include) stay global.",
    "Host *",
]


def _stanza(text: str) -> list[str]:
    lines = text.splitlines()
    i, j = lines.index(BEGIN), lines.index(END)
    return [line for line in lines[i + 1 : j] if line.strip()]


def test_stanza_matches_data_model(office4: FakeEnv) -> None:
    res = office4.run(INSTALL_SCRIPT)
    assert res.returncode == 0, res.stderr
    assert _stanza(_config(office4).read_text()) == EXPECTED_STANZA
    assert _mode(_config(office4)) == 0o600


def test_stanza_not_duplicated_on_rerun_and_other_config_kept(office4: FakeEnv) -> None:
    cfg = _config(office4)
    cfg.write_text("Host office2-claude\n  HostName office2\n  User claude\n")
    cfg.chmod(0o600)
    assert office4.run(INSTALL_SCRIPT).returncode == 0
    assert office4.run(INSTALL_SCRIPT).returncode == 0
    text = cfg.read_text()
    assert text.count(BEGIN) == 1 and text.count(END) == 1
    assert text.count("Host office2-backup") == 1
    assert text.startswith(BEGIN + "\n"), "F5: the stanza goes first"
    assert text.endswith("Host office2-claude\n  HostName office2\n  User claude\n")


def test_stale_stanza_is_replaced(office4: FakeEnv) -> None:
    cfg = _config(office4)
    cfg.write_text(f"Host a\n  User x\n{BEGIN}\nHost office2-backup\n  User wrong\n{END}\nHost b\n")
    res = office4.run(INSTALL_SCRIPT)
    assert res.returncode == 0, res.stderr
    text = cfg.read_text()
    assert "User wrong" not in text
    assert _stanza(text) == EXPECTED_STANZA
    assert "Host a\n" in text and "Host b\n" in text
    assert text.startswith(BEGIN + "\n"), "a marked block anywhere moves to the top"


# --- F5 (post-merge): first match wins, so the stanza goes first ------------

WILDCARD_FIRST = "Host *\n  User kgale\n  StrictHostKeyChecking no\n  BatchMode no\n"


def _effective(cfg: Path) -> dict[str, str]:
    assert REAL_SSH is not None
    out = subprocess.run([REAL_SSH, "-G", "-F", str(cfg), "office2-backup"],
                         capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL).stdout
    eff: dict[str, str] = {}
    for line in out.splitlines():
        key, _, value = line.partition(" ")
        eff.setdefault(key, value)
    return eff


def _assert_effective_ok(eff: dict[str, str], home: Path) -> None:
    assert eff["hostname"] == "192.168.1.158"
    assert eff["user"] == "office4-backup"
    assert eff["identityfile"] in {"~/.ssh/office4_backup_ed25519",
                                   str(home / ".ssh/office4_backup_ed25519")}
    assert eff["identitiesonly"] == "yes"
    assert eff["stricthostkeychecking"] == "true"
    assert eff["batchmode"] == "yes"


def _backups(fe: FakeEnv) -> list[Path]:
    return sorted((_home(fe) / ".ssh").glob("config.bak-office4-backup-*"))


def test_an_earlier_host_star_cannot_override_the_stanza(office4: FakeEnv) -> None:
    cfg = _config(office4)
    cfg.write_text(WILDCARD_FIRST)
    cfg.chmod(0o600)
    # The defect, on the same fixture: appending after `Host *` loses.
    appended = office4.tmp / "appended-config"
    appended.write_text(WILDCARD_FIRST + "\n".join(EXPECTED_STANZA) + "\n")
    bad = _effective(appended)
    assert bad["user"] == "kgale" and bad["stricthostkeychecking"] == "false"

    res = office4.run(INSTALL_SCRIPT)
    assert res.returncode == 0, res.stderr
    _assert_effective_ok(_effective(cfg), _home(office4))
    text = cfg.read_text()
    assert text.startswith(BEGIN + "\n")
    assert text.endswith(WILDCARD_FIRST), "the existing config is kept, after the stanza"
    assert ["-G", "-F", str(cfg), "office2-backup"] in \
        [c[-4:] for c in office4.calls_to("ssh")], "the installer itself verified with ssh -G"


def _effective_for(cfg: Path, host: str) -> str:
    assert REAL_SSH is not None
    return subprocess.run([REAL_SSH, "-G", "-F", str(cfg), host], capture_output=True,
                          text=True, check=True, stdin=subprocess.DEVNULL).stdout


def test_leading_global_directives_still_apply_to_other_hosts(office4: FakeEnv) -> None:
    """Codex re-check: prepending the stanza put the config's leading global
    directives (and an Include) inside `Host office2-backup`. They must stay
    global, so an unrelated host's effective config is unchanged."""
    included = office4.tmp / "included.conf"
    included.write_text("Host *.example\n  Port 2222\n")
    cfg = _config(office4)
    cfg.write_text(f"User globaluser\nIdentitiesOnly yes\nInclude {included}\n"
                   "\nHost elsewhere\n  HostName 10.9.8.7\n")
    cfg.chmod(0o600)
    before = {h: _effective_for(cfg, h) for h in ("elsewhere", "box.example", "plainhost")}
    assert "user globaluser" in before["plainhost"].splitlines()
    assert "port 2222" in before["box.example"].splitlines()

    res = office4.run(INSTALL_SCRIPT)
    assert res.returncode == 0, res.stderr
    for host, eff in before.items():
        assert _effective_for(cfg, host) == eff, host
    # Control: office2-backup itself still gets the stanza's settings.
    _assert_effective_ok(_effective(cfg), _home(office4))
    # And a re-run is still idempotent.
    first = cfg.read_bytes()
    assert office4.run(INSTALL_SCRIPT).returncode == 0
    assert cfg.read_bytes() == first


def test_missing_end_marker_refuses_and_changes_nothing(office4: FakeEnv) -> None:
    cfg = _config(office4)
    original = f"Host a\n  User x\n{BEGIN}\nHost office2-backup\n  User wrong\nHost b\n  User y\n"
    cfg.write_text(original)
    cfg.chmod(0o600)
    res = office4.run(INSTALL_SCRIPT)
    assert res.returncode != 0
    assert "END" in res.stderr or "end marker" in res.stderr.lower()
    assert cfg.read_text() == original, "never truncate"
    assert _backups(office4) == []
    # Control: the same fixture with its END marker is replaced cleanly.
    cfg.write_text(original.replace("Host b\n", f"{END}\nHost b\n"))
    ok = office4.run(INSTALL_SCRIPT)
    assert ok.returncode == 0, ok.stderr
    assert _stanza(cfg.read_text()) == EXPECTED_STANZA
    assert "Host a\n" in cfg.read_text() and "Host b\n" in cfg.read_text()


def test_config_is_backed_up_before_the_write_and_a_rerun_is_idempotent(office4: FakeEnv) -> None:
    cfg = _config(office4)
    cfg.write_text(WILDCARD_FIRST)
    cfg.chmod(0o600)
    assert office4.run(INSTALL_SCRIPT).returncode == 0
    (backup,) = _backups(office4)
    assert backup.read_text() == WILDCARD_FIRST
    assert backup.name.startswith("config.bak-office4-backup-")
    assert backup.name.endswith("Z")
    first = cfg.read_bytes()
    second = office4.run(INSTALL_SCRIPT)
    assert second.returncode == 0, second.stderr
    assert cfg.read_bytes() == first
    assert len(_backups(office4)) == 1, "an unchanged config is neither rewritten nor backed up"


def test_effective_mismatch_restores_the_backup_and_fails(office4: FakeEnv) -> None:
    cfg = _config(office4)
    cfg.write_text(WILDCARD_FIRST)
    cfg.chmod(0o600)
    wrong = ("hostname 192.168.1.158\nuser kgale\nidentityfile ~/.ssh/office4_backup_ed25519\n"
             "identitiesonly yes\nstricthostkeychecking false\nbatchmode yes")
    res = office4.run(INSTALL_SCRIPT, FAKE_SSH_G_OUT=wrong)
    assert res.returncode != 0
    assert "user" in res.stderr and "stricthostkeychecking" in res.stderr
    assert cfg.read_text() == WILDCARD_FIRST, "restored from the backup"
    assert not (_home(office4) / ".config/systemd/user/office4-backup.service").exists()
    # Control: the same fixture with the real ssh -G passes.
    ok = office4.run(INSTALL_SCRIPT)
    assert ok.returncode == 0, ok.stderr
    _assert_effective_ok(_effective(cfg), _home(office4))


def test_mismatch_with_no_previous_config_removes_the_new_one(office4: FakeEnv) -> None:
    res = office4.run(INSTALL_SCRIPT, FAKE_SSH_G_OUT="hostname 10.0.0.1")
    assert res.returncode != 0
    assert not _config(office4).exists()
    assert office4.run(INSTALL_SCRIPT).returncode == 0
    assert _config(office4).exists()


# --- files, units, timer ----------------------------------------------------


def test_installs_script_excludes_and_units(office4: FakeEnv) -> None:
    res = office4.run(INSTALL_SCRIPT)
    assert res.returncode == 0, res.stderr
    lib = _home(office4) / ".local/lib/office4-backup"
    units = _home(office4) / ".config/systemd/user"
    assert _mode(lib / "office4-backup.sh") == 0o755
    assert _mode(lib / "excludes.txt") == 0o644
    for unit in ("office4-backup.service", "office4-backup.timer"):
        assert (units / unit).read_text() == f"# stand-in for {unit}\n"
    assert ["--user", "daemon-reload"] in office4.calls_to("systemctl")


def test_timer_is_never_enabled_or_started(office4: FakeEnv) -> None:
    assert office4.run(INSTALL_SCRIPT).returncode == 0
    res = office4.run(INSTALL_SCRIPT)
    assert res.returncode == 0
    for call in office4.calls_to("systemctl"):
        assert not {"enable", "start", "restart", "reenable"} & set(call), call
    # Control: the activation command is printed for the operator instead.
    assert "systemctl --user enable --now office4-backup.timer" in res.stdout


def test_state_dir_is_0700(office4: FakeEnv) -> None:
    res = office4.run(INSTALL_SCRIPT)
    assert res.returncode == 0, res.stderr
    assert _mode(_home(office4) / ".local/state/office4-backup") == 0o700


def test_never_uses_sudo(office4: FakeEnv) -> None:
    assert "sudo " not in "\n".join(
        line for line in INSTALL_SCRIPT.read_text().splitlines() if not line.lstrip().startswith("#")
    )
