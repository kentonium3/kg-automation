"""#1196: the Tier 0 data-mount guard installer, driven only against a fake root.

Every refusal is paired with a positive control on the same fixture, so a test
cannot pass merely because the script is broken some other way. The contract's
"Never" list (no docker restart, no fstab edit, the mounted disk untouched, no
bind left behind) is asserted after every test by the ``host`` fixture.
"""

from __future__ import annotations

import grp
import os
import pwd
import shutil
import subprocess
from pathlib import Path

import pytest

from .conftest import DROPIN_SRC, SETUP_SCRIPT, FakeEnv, copy_checkout

BIND_PREFIX = "data-mount-guard."


def _bind_paths(fe: FakeEnv) -> list[str]:
    return [c[-1] for c in fe.calls_to("mount")]


def _order(fe: FakeEnv) -> list[str]:
    """The sequence of interesting calls, by name (systemctl by verb)."""
    out = []
    for c in fe.calls():
        if c[0] == "systemctl":
            out.append(f"systemctl {c[1]}")
        elif c[0] in {"mount", "umount", "chattr", "install", "rm"}:
            out.append(c[0])
        elif c[0] == "stat" and c[1:3] == ["-c", "%d"]:
            out.append("stat-dev")
    return out


# --- install --------------------------------------------------------------------


def test_install_happy_path(host: FakeEnv) -> None:
    res = host.run()
    assert res.returncode == 0, res.stdout + res.stderr
    # bind: non-recursive, private, of /, under /run
    mounts = host.calls_to("mount")
    assert len(mounts) == 1
    assert mounts[0][:3] == ["--bind", "--make-private", str(host.root)]
    bind = mounts[0][3]
    assert bind.startswith(str(host.run_dir / BIND_PREFIX))
    # verified, then made immutable, read back
    assert ["-c", "%d", "--", f"{bind}/data"] in host.calls_to("stat")
    assert ["-c", "%d", "--", str(host.root)] in host.calls_to("stat")
    assert host.calls_to("chattr") == [["+i", f"{bind}/data"]]
    assert host.immutable()
    # drop-in installed root:root 0644 with -D
    assert host.dropin.read_bytes() == DROPIN_SRC.read_bytes()
    assert host.dropin.stat().st_mode & 0o777 == 0o644
    copied_src = host.script.parent / DROPIN_SRC.name
    assert ["-D", "-o", "root", "-g", "root", "-m", "0644", str(copied_src),
            str(host.dropin)] in host.calls_to("install")
    # order: bind -> verify -> chattr -> unbind (as soon as the attribute is
    # done) -> install -> daemon-reload -> show
    order = _order(host)
    seq = ["mount", "stat-dev", "chattr", "umount", "install", "systemctl daemon-reload",
           "systemctl show"]
    idx = [order.index(s) for s in seq]
    assert idx == sorted(idx), order
    assert host.calls_to("umount") == [[bind]]
    assert ["show", "docker.service", "-p", "RequiresMountsFor", "-p", "BindsTo",
            "-p", "DropInPaths"] in host.calls_to("systemctl")
    # MANUAL footer, archive first
    assert "security-baseline-ops.md" in res.stdout
    assert "archive" in res.stdout.lower()


def test_rerun_is_a_no_op(host: FakeEnv) -> None:
    assert host.run().returncode == 0
    host.reset_log()
    res = host.run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert host.calls_to("chattr") == []
    assert host.calls_to("install") == []
    # daemon-reload always runs (harmless); nothing else mutates.
    assert host.mutations() == [["systemctl", "daemon-reload"]]
    assert "reset the office2 security baselines" not in res.stdout
    assert host.immutable()


def test_install_refuses_when_data_not_mounted(host: FakeEnv) -> None:
    host.unmount_data()
    res = host.run()
    assert res.returncode != 0
    assert "not mounted" in res.stderr or "not a mount point" in res.stderr
    assert host.mutations() == []
    assert host.calls_to("mount") == []
    assert not host.immutable()


def test_install_refuses_non_empty_underlying_dir(host: FakeEnv) -> None:
    (host.underlying / "services").mkdir()
    (host.underlying / "stray-download.bin").write_text("x")
    res = host.run()
    assert res.returncode != 0
    assert "not empty" in res.stderr
    assert "services" in res.stderr and "stray-download.bin" in res.stderr
    assert "office2-os-maintenance.md" in res.stderr
    assert host.mutations() == []
    assert not host.dropin.exists()
    assert not host.immutable()
    # the bind was still cleaned up (asserted by the fixture too)
    assert len(host.calls_to("umount")) == 1


def test_non_empty_listing_is_capped_at_ten(host: FakeEnv) -> None:
    for i in range(15):
        (host.underlying / f"entry-{i:02d}").write_text("x")
    res = host.run()
    assert res.returncode != 0
    listed = [ln for ln in res.stderr.splitlines() if "entry-" in ln]
    assert len(listed) == 10
    assert "15" in res.stderr


@pytest.mark.parametrize("mode", [[], ["--uninstall"]])
def test_refuses_when_bind_shows_another_device(host: FakeEnv, mode: list[str]) -> None:
    """If <bind>/data is not on /'s device we would be about to chattr the data
    disk itself. No chattr may run, in either mode."""
    res = host.run(*mode, FAKE_DEV_BIND_DATA="2065")
    assert res.returncode != 0
    assert "device" in res.stderr
    assert host.calls_to("chattr") == []
    assert host.calls_to("lsattr") == []
    assert host.mutations() == []
    assert len(host.calls_to("umount")) == 1


def test_refuses_when_bind_data_is_a_symlink(host: FakeEnv) -> None:
    res = host.run(FAKE_BIND_DATA_SYMLINK="1")
    assert res.returncode != 0
    assert "symlink" in res.stderr
    assert host.calls_to("chattr") == []
    assert host.mutations() == []


def test_chattr_readback_failure_is_fatal(host: FakeEnv) -> None:
    res = host.run(FAKE_CHATTR_NOOP="1")
    assert res.returncode != 0
    assert "lsattr" in res.stderr or "immutable" in res.stderr
    assert host.calls_to("install") == []
    assert len(host.calls_to("umount")) == 1


def test_systemctl_readback_failure_is_fatal(host: FakeEnv) -> None:
    res = host.run(FAKE_RELOAD_IGNORES_DROPIN="1")
    assert res.returncode != 0
    assert "docker.service" in res.stderr
    assert len(host.calls_to("umount")) == 1


def test_differing_dropin_is_replaced(host: FakeEnv) -> None:
    host.dropin.parent.mkdir(parents=True)
    host.dropin.write_text("[Unit]\nRequiresMountsFor=/elsewhere\n")
    res = host.run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert host.dropin.read_bytes() == DROPIN_SRC.read_bytes()


# --- the trap ----------------------------------------------------------------------


@pytest.mark.parametrize("fail", ["FAKE_CHATTR_FAIL", "FAKE_CHATTR_KILL"])
def test_bind_is_unmounted_when_a_later_step_fails(host: FakeEnv, fail: str) -> None:
    """set -e exit (chattr fails) and SIGTERM (arrives during chattr): the EXIT
    trap still unmounts the bind and removes its directory, and the original
    failure status is kept."""
    res = host.run(**{fail: "1"})
    assert res.returncode == (143 if fail == "FAKE_CHATTR_KILL" else 1), res.stderr
    bind = _bind_paths(host)[0]
    assert host.calls_to("umount") == [[bind]]
    assert not Path(bind).exists()
    assert host.calls_to("install") == []


def test_mount_failure_leaves_no_directory(host: FakeEnv) -> None:
    res = host.run(FAKE_MOUNT_FAIL="1")
    assert res.returncode != 0
    assert host.calls_to("umount") == []  # never mounted, so nothing to unmount
    assert host.calls_to("chattr") == []


# --- partial failure: the baseline footer ------------------------------------------

FOOTER = "reset the office2 security baselines"


def test_partial_install_prints_the_baseline_footer(host: FakeEnv) -> None:
    """chattr +i succeeded, then install failed: the out-of-band attribute is in
    place, so the MANUAL baseline reset must still be printed on the way out."""
    res = host.run(FAKE_INSTALL_FAIL="1")
    assert res.returncode != 0
    assert host.immutable() and not host.dropin.exists()
    assert "partial install" in res.stderr
    assert "rerun" in res.stderr.lower()
    assert FOOTER in res.stderr and "security-baseline-ops.md" in res.stderr
    assert len(host.calls_to("umount")) == 1


def test_partial_uninstall_prints_the_baseline_footer(host: FakeEnv) -> None:
    """The drop-in was removed, then the read-back failed: footer on exit."""
    assert host.run().returncode == 0
    sc = host.tmp / "fakebin" / "systemctl"
    sc.write_text(sc.read_text().replace('else /bin/rm -f "$FAKE_STATE/loaded"; fi', "fi"))
    res = host.run("--uninstall")
    assert res.returncode != 0
    assert not host.dropin.exists()
    assert "partial uninstall" in res.stderr
    assert FOOTER in res.stderr


@pytest.mark.parametrize("knob", ["FAKE_CHATTR_FAIL", "FAKE_MOUNT_FAIL"])
def test_failure_before_any_change_prints_no_footer(host: FakeEnv, knob: str) -> None:
    res = host.run(**{knob: "1"})
    assert res.returncode != 0
    assert not host.immutable() and not host.dropin.exists()
    assert FOOTER not in res.stdout + res.stderr
    assert "partial" not in res.stdout + res.stderr


def test_non_empty_refusal_prints_no_footer(host: FakeEnv) -> None:
    (host.underlying / "stray").write_text("x")
    res = host.run()
    assert res.returncode != 0
    assert FOOTER not in res.stdout + res.stderr


# --- dry run -----------------------------------------------------------------------


@pytest.mark.parametrize("mode", [["--dry-run"], ["--uninstall", "--dry-run"],
                                  ["--dry-run", "--uninstall"]])
def test_dry_run_changes_nothing(host: FakeEnv, mode: list[str]) -> None:
    res = host.run(*mode)
    assert res.returncode == 0, res.stdout + res.stderr
    names = host.names()
    for forbidden in ("mount", "umount", "chattr", "install"):
        assert forbidden not in names, f"{forbidden} ran under {mode}"
    assert ["daemon-reload"] not in host.calls_to("systemctl")
    assert host.mutations() == []
    assert not host.dropin.exists()
    assert "DRY-RUN" in res.stdout
    assert "mount --bind" in res.stdout
    assert "would check" in res.stdout


def test_dry_run_after_install_changes_nothing(host: FakeEnv) -> None:
    assert host.run().returncode == 0
    host.reset_log()
    res = host.run("--uninstall", "--dry-run")
    assert res.returncode == 0, res.stdout + res.stderr
    assert host.mutations() == []
    assert host.dropin.exists() and host.immutable()


# --- uninstall ---------------------------------------------------------------------


def test_uninstall_reverses_install(host: FakeEnv) -> None:
    assert host.run().returncode == 0
    host.reset_log()
    res = host.run("--uninstall")
    assert res.returncode == 0, res.stdout + res.stderr
    assert not host.dropin.exists()
    assert not host.immutable()
    bind = _bind_paths(host)[0]
    assert host.calls_to("chattr") == [["-i", f"{bind}/data"]]
    order = _order(host)
    seq = ["mount", "stat-dev", "rm", "systemctl daemon-reload", "systemctl show",
           "chattr", "umount"]
    idx = [order.index(s) for s in seq]
    assert idx == sorted(idx), order
    assert "security-baseline-ops.md" in res.stdout


def test_uninstall_works_when_data_not_mounted(host: FakeEnv) -> None:
    """The outage case: the disk is gone and Kent wants the guard off."""
    assert host.run().returncode == 0
    host.unmount_data()
    host.reset_log()
    res = host.run("--uninstall")
    assert res.returncode == 0, res.stdout + res.stderr
    assert not host.dropin.exists()
    assert not host.immutable()


def test_uninstall_on_a_clean_host_changes_nothing_but_reloads(host: FakeEnv) -> None:
    res = host.run("--uninstall")
    assert res.returncode == 0, res.stdout + res.stderr
    assert host.mutations() == [["systemctl", "daemon-reload"]]


def test_uninstall_tolerates_data_deps_from_another_source(host: FakeEnv) -> None:
    assert host.run().returncode == 0
    res = host.run("--uninstall", FAKE_OTHER_DATA_DEP="1")
    assert res.returncode == 0, res.stdout + res.stderr
    assert "another source" in res.stdout


def test_uninstall_refuses_if_dropin_still_loaded(host: FakeEnv) -> None:
    assert host.run().returncode == 0
    # daemon-reload "fails" to drop it: keep the loaded marker after removal.
    sc = host.tmp / "fakebin" / "systemctl"
    sc.write_text(sc.read_text().replace('else /bin/rm -f "$FAKE_STATE/loaded"; fi', "fi"))
    host.reset_log()
    res = host.run("--uninstall")
    assert res.returncode != 0
    assert "DropInPaths" in res.stderr
    assert host.calls_to("chattr") == []


# --- environment, args, root, tools --------------------------------------------------


def test_test_root_refused_without_test_mode(host: FakeEnv) -> None:
    res = host.run(DMG_TEST_MODE="")
    assert res.returncode != 0
    assert "DMG_TEST_MODE" in res.stderr
    assert host.calls() == [], "refused before running anything"


def test_refuses_when_not_root(host: FakeEnv) -> None:
    res = host.run(FAKE_UID="1000")
    assert res.returncode != 0
    assert "root" in res.stderr
    assert host.mutations() == [] and host.calls_to("mount") == []


@pytest.mark.parametrize("args", [["--bogus"], ["--uninstall", "extra"], ["install"]])
def test_bad_argument(host: FakeEnv, args: list[str]) -> None:
    res = host.run(*args)
    assert res.returncode == 2
    assert "usage" in res.stderr.lower()
    assert host.calls() == []


@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_help(host: FakeEnv, flag: str) -> None:
    res = host.run(flag)
    assert res.returncode == 0
    assert "usage" in (res.stdout + res.stderr).lower()
    assert host.calls() == []


@pytest.mark.parametrize("tool", ["chattr", "lsattr", "findmnt", "mount", "umount",
                                  "systemctl", "install"])
def test_missing_tool_is_refused(host: FakeEnv, tool: str) -> None:
    (host.tmp / "fakebin" / tool).unlink()
    res = host.run()
    assert res.returncode != 0
    assert tool in res.stderr
    assert host.mutations() == [] and host.calls_to("mount") == []


# --- checkout trust ------------------------------------------------------------------


@pytest.mark.skipif(os.geteuid() == 0, reason="a root-owned checkout is always trusted")
def test_refuses_a_checkout_owned_by_another_account(host: FakeEnv) -> None:
    res = host.run(SUDO_USER="nobody-else")
    assert res.returncode != 0
    assert "owned by" in res.stderr
    assert host.mutations() == [] and host.calls_to("mount") == []


def _other_group() -> str | None:
    me = pwd.getpwuid(os.geteuid()).pw_name
    for gid in os.getgroups():
        name = grp.getgrgid(gid).gr_name
        if name != me:
            return name
    return None


@pytest.mark.parametrize("target", ["dropin", "dir", "setup-script"])
def test_group_writable_by_another_group_is_refused(host: FakeEnv, target: str) -> None:
    group = _other_group()
    if group is None:
        pytest.skip("the test user is in no group but its own")
    path = {"dropin": host.script.parent / DROPIN_SRC.name,
            "dir": host.script.parent.parent,
            "setup-script": host.script}[target]
    shutil.chown(path, group=group)
    path.chmod(path.stat().st_mode | 0o020)
    res = host.run()
    assert res.returncode != 0
    assert "group-writable" in res.stderr
    assert host.mutations() == [] and host.calls_to("mount") == []


def test_private_group_writable_checkout_is_accepted(host: FakeEnv) -> None:
    src = host.script.parent / DROPIN_SRC.name
    st = src.stat()
    if grp.getgrgid(st.st_gid).gr_name != pwd.getpwuid(st.st_uid).pw_name:
        pytest.skip("the test user's primary group is not a private group")
    src.chmod(0o664)
    res = host.run()
    assert res.returncode == 0, res.stdout + res.stderr


def test_world_writable_ancestor_is_refused(host: FakeEnv) -> None:
    (host.tmp / "checkout").chmod(0o777)
    res = host.run()
    assert res.returncode != 0
    assert "world-writable" in res.stderr
    assert host.mutations() == [] and host.calls_to("mount") == []


def test_named_acl_entry_is_refused(host: FakeEnv) -> None:
    src = host.script.parent / DROPIN_SRC.name
    fake = host.tmp / "fakebin" / "getfacl"
    fake.write_text(
        "#!/bin/bash\n"
        f'for a in "$@"; do [[ $a == "{src}" ]] && {{ echo "user::rw-"; echo "user:intruder:rw-"; '
        'echo "group::r--"; echo "mask::rw-"; echo "other::r--"; }; done\nexit 0\n')
    fake.chmod(0o755)
    res = host.run()
    assert res.returncode != 0
    assert "ACL" in res.stderr
    assert host.mutations() == [] and host.calls_to("mount") == []


def test_trivial_acls_are_accepted(host: FakeEnv) -> None:
    fake = host.tmp / "fakebin" / "getfacl"
    fake.write_text("#!/bin/bash\nexit 0\n")
    fake.chmod(0o755)
    res = host.run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert "mode bits only" not in res.stdout


def test_symlinked_source_is_refused(host: FakeEnv) -> None:
    src = host.script.parent / DROPIN_SRC.name
    real = host.tmp / "elsewhere.conf"
    real.write_bytes(src.read_bytes())
    src.unlink()
    src.symlink_to(real)
    res = host.run()
    assert res.returncode != 0
    assert "symlink" in res.stderr
    assert host.mutations() == [] and host.calls_to("mount") == []


def test_symlinked_ancestor_is_refused(host: FakeEnv) -> None:
    link = host.tmp / "linked-checkout"
    link.symlink_to(host.tmp / "checkout")
    script = link / SETUP_SCRIPT.relative_to(SETUP_SCRIPT.parents[3])
    res = host.run(script=script)
    assert res.returncode != 0
    assert "symlink" in res.stderr
    assert host.mutations() == [] and host.calls_to("mount") == []
    # control: the same checkout through its real path is accepted
    host.reset_log()
    assert host.run().returncode == 0


def test_checkout_under_home_claude_is_refused(host: FakeEnv) -> None:
    """Never install from claude's checkout, even one that passes the
    ownership checks (here: a copy under the fake root's /home/claude)."""
    script = copy_checkout(host.root / "home/claude/kg-automation")
    for d in (host.root / "home", host.root / "home/claude"):
        d.chmod(0o755)
    res = host.run(script=script)
    assert res.returncode != 0
    assert "/home/claude" in res.stderr
    assert host.mutations() == [] and host.calls_to("mount") == []


# --- static -----------------------------------------------------------------------------


def test_script_is_executable_in_git() -> None:
    try:
        out = subprocess.run(
            ["git", "ls-files", "-s", str(SETUP_SCRIPT)], cwd=SETUP_SCRIPT.parent,
            check=True, capture_output=True, text=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        pytest.skip("git not available")
    if not out:
        pytest.skip("not yet tracked")
    assert out.split()[0] == "100755"


def test_dropin_content() -> None:
    lines = [ln.strip() for ln in DROPIN_SRC.read_text().splitlines()
             if ln.strip() and not ln.startswith("#")]
    assert lines == ["[Unit]", "RequiresMountsFor=/data", "BindsTo=data.mount"]


def test_bash_syntax() -> None:
    res = subprocess.run(["bash", "-n", str(SETUP_SCRIPT)], capture_output=True, text=True,
                         check=False)
    assert res.returncode == 0, res.stderr


# Local fast feedback only; the CI `shellcheck` job (test-ci.yml, #1198) is the authoritative gate.
@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="shellcheck not installed")
def test_shellcheck() -> None:
    res = subprocess.run(["shellcheck", "-x", "-S", "warning", str(SETUP_SCRIPT)],
                         capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stdout


def test_script_never_restarts_docker_or_touches_fstab() -> None:
    text = SETUP_SCRIPT.read_text()
    code = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
    for verb in ("systemctl restart", "systemctl start", "systemctl stop", "try-restart",
                 "systemctl reload", "systemctl kill", "systemctl enable", "systemctl mask"):
        assert verb not in code
    assert "/etc/fstab" not in code and "etc/fstab" not in code
