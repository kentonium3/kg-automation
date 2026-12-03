"""T014/T016: the office4-side access verifier, against a simulated jail.

Each of the 8 contract §4 checks is broken in turn (FAKE_FAIL_CHECK=N): the
verifier must exit non-zero and FAIL exactly that check. The control run with
nothing broken passes all eight and exits 0.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from .conftest import VERIFY_SCRIPT, FakeEnv

CHECKS = range(1, 9)


def _verdicts(stdout: str) -> dict[int, str]:
    return {int(n): v for v, n in re.findall(r"^(PASS|FAIL) (\d)\b", stdout, re.MULTILINE)}


def _remote(fe: FakeEnv) -> Path:
    return fe.tmp / "fakestate" / "remote"


def test_control_all_checks_pass(office4_verify: FakeEnv) -> None:
    res = office4_verify.run(VERIFY_SCRIPT)
    assert res.returncode == 0, res.stdout + res.stderr
    assert _verdicts(res.stdout) == {n: "PASS" for n in CHECKS}


@pytest.mark.parametrize("broken", CHECKS)
def test_any_single_failed_check_fails_the_run(office4_verify: FakeEnv, broken: int) -> None:
    res = office4_verify.run(VERIFY_SCRIPT, FAKE_FAIL_CHECK=str(broken))
    assert res.returncode != 0
    verdicts = _verdicts(res.stdout)
    assert verdicts[broken] == "FAIL", res.stdout
    assert {n for n, v in verdicts.items() if v == "FAIL"} == {broken}, res.stdout


def test_check2_proves_no_command_ran_and_leaves_no_marker(office4_verify: FakeEnv) -> None:
    res = office4_verify.run(VERIFY_SCRIPT)
    assert res.returncode == 0
    # The verifier did try to run a marker-creating command over the jail account.
    log = office4_verify.log.read_text()
    assert re.search(r"^ssh .*office2-backup .*touch\\? /state/", log, re.MULTILINE), log
    assert list((_remote(office4_verify) / "state").iterdir()) == []


def test_check2_broken_server_marker_is_cleaned_up(office4_verify: FakeEnv) -> None:
    res = office4_verify.run(VERIFY_SCRIPT, FAKE_FAIL_CHECK="2")
    assert res.returncode != 0
    # The command DID run (marker created), the verifier said so and removed it.
    assert _verdicts(res.stdout)[2] == "FAIL"
    assert list((_remote(office4_verify) / "state").iterdir()) == []


def test_check7_reads_as_agent_and_removes_the_file(office4_verify: FakeEnv) -> None:
    res = office4_verify.run(VERIFY_SCRIPT)
    assert res.returncode == 0
    joined = [c[-1] for c in office4_verify.calls_to("ssh") if "office2-claude" in c]
    assert any(j.startswith("cat /mnt/backups/office4/state/") for j in joined), joined
    assert any(j.startswith("stat -c %a /mnt/backups/office4/state/") for j in joined), joined
    assert "test -w /mnt/backups/restic-repo" in joined
    assert list((_remote(office4_verify) / "state").iterdir()) == []


def test_hosts_come_from_environment(office4_verify: FakeEnv) -> None:
    res = office4_verify.run(
        VERIFY_SCRIPT, O4B_SFTP_HOST="o2b-alt", O4B_AGENT_HOST="o2c-alt"
    )
    hosts = {c[-1] for c in office4_verify.calls_to("sftp")}
    assert hosts == {"o2b-alt"}
    assert any("o2c-alt" in c for c in office4_verify.calls_to("ssh"))
    assert not any("office2-claude" in c for c in office4_verify.calls_to("ssh"))
    assert res.returncode == 0, res.stdout + res.stderr


def test_unreachable_jail_fails_everything(office4_verify: FakeEnv) -> None:
    res = office4_verify.run(VERIFY_SCRIPT, FAKE_UNREACHABLE="1")
    assert res.returncode != 0
    assert "PASS" not in res.stdout
    assert "unreachable" in res.stdout.lower()


# --- F6 (post-merge): checks 6 and 2 must not pass for unrelated reasons ----


@pytest.mark.parametrize(
    "mode",
    [
        # An allowed forward whose destination refused: OpenSSH still prints
        # "open failed", but not an administrative prohibition.
        pytest.param("refused", id="allowed-forward-refused-destination"),
        pytest.param("auth", id="authentication-failure"),
        pytest.param("transport", id="transport-failure"),
    ],
)
def test_check6_fails_unless_administratively_prohibited(office4_verify: FakeEnv,
                                                         mode: str) -> None:
    res = office4_verify.run(VERIFY_SCRIPT, FAKE_FORWARD_MODE=mode)
    assert res.returncode != 0
    verdicts = _verdicts(res.stdout)
    assert verdicts[6] == "FAIL", res.stdout
    assert {n for n, v in verdicts.items() if v == "FAIL"} == {6}, res.stdout
    # Control: the same fixture with the server's administrative refusal passes.
    ok = office4_verify.run(VERIFY_SCRIPT, FAKE_FORWARD_MODE="prohibited")
    assert ok.returncode == 0, ok.stdout
    assert _verdicts(ok.stdout)[6] == "PASS"


def test_check2_catches_a_command_run_outside_the_jail(office4_verify: FakeEnv) -> None:
    """A server that runs commands unjailed: `touch /state/<m>` fails there, so
    only the marker at the real path proves the command ran."""
    res = office4_verify.run(VERIFY_SCRIPT, FAKE_FAIL_CHECK="2u")
    assert res.returncode != 0
    verdicts = _verdicts(res.stdout)
    assert verdicts[2] == "FAIL", res.stdout
    assert {n for n, v in verdicts.items() if v == "FAIL"} == {2}, res.stdout
    assert list((_remote(office4_verify) / "state").iterdir()) == [], "marker cleaned up"
    # Control: the same fixture with a confined server passes check 2.
    ok = office4_verify.run(VERIFY_SCRIPT)
    assert ok.returncode == 0, ok.stdout
    assert _verdicts(ok.stdout)[2] == "PASS"


def test_check2_tries_both_paths_and_reads_both_via_the_agent(office4_verify: FakeEnv) -> None:
    res = office4_verify.run(VERIFY_SCRIPT)
    assert res.returncode == 0, res.stdout
    jail_cmds = [c[-1] for c in office4_verify.calls_to("ssh")
                 if "office2-backup" in c and c[-1].startswith("touch ")]
    assert any(c.startswith("touch /state/") for c in jail_cmds), jail_cmds
    assert any(c.startswith("touch /mnt/backups/office4/state/") for c in jail_cmds), jail_cmds
    markers = {c.rsplit("/", 1)[1] for c in jail_cmds}
    assert len(markers) == 2
    agent_tests = [c[-1] for c in office4_verify.calls_to("ssh") if "office2-claude" in c
                   and c[-1].startswith("test -e /mnt/backups/office4/state/")]
    assert {t.rsplit("/", 1)[1] for t in agent_tests} == markers
