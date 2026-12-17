"""#1242: the transactional GRUB section of the setup script.

The section adds ``usb-storage.quirks=1058:2625:ui`` to the default kernel
command line through a drop-in, so the backup drive is kept out of the boot
(the runtime script releases it afterwards). update-grub and grub.cfg are
stubs under BDR_ROOT; see conftest.SETUP_FAKES and fake_sysfs.gen_grub_cfg.
Every refusal is paired with a positive control on the same fixture.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from . import fake_sysfs
from .conftest import FakeEnv, setup_mutations

TOKEN = "usb-storage.quirks=1058:2625:ui"
NVIDIA = ("nvidia-drm.modeset=1", "nvidia-drm.fbdev=1")
DROPIN = Path("etc/default/grub.d/99-backup-drive-boot-quirk.cfg")
GRUB_CFG = Path("boot/grub/grub.cfg")
CFG_SNAPSHOT = Path("boot/grub/grub.cfg.pre-1242")
QUIRKS = Path(fake_sysfs.QUIRKS)
MARKER = "kg-automation#1242"


def _r(fe: FakeEnv, rel: Path) -> Path:
    return fe.root / rel


def _linux_lines(fe: FakeEnv) -> list[str]:
    return [ln.strip() for ln in _r(fe, GRUB_CFG).read_text().splitlines()
            if ln.strip().startswith("linux")]


def _normal(lines: list[str]) -> list[str]:
    """The boot entries of the main (10_linux) section: not recovery, not
    memtest, not os-prober."""
    return [ln for ln in lines if "/vmlinuz-6.8.0" in ln and "recovery" not in ln.split()]


def _put(path: Path, text: str) -> None:
    """Write a GRUB input with the mode root would have given it, whatever the umask."""
    path.write_text(text)
    path.chmod(0o644)


def _install(fe: FakeEnv, *args: str, **env: str):
    return fe.run(fe.script, *args, **env)


def _grub_calls(fe: FakeEnv) -> int:
    return len(fe.calls_to("update-grub"))


# --- install ---------------------------------------------------------------------


def test_install_writes_marked_drop_in_and_regenerates_grub(setup_host: FakeEnv) -> None:
    cfg_before = _r(setup_host, GRUB_CFG).read_text()
    res = _install(setup_host)
    assert res.returncode == 0, res.stdout + res.stderr
    dropin = _r(setup_host, DROPIN)
    text = dropin.read_text()
    assert MARKER in text.splitlines()[0] and text.splitlines()[0].startswith("#")
    assert f'GRUB_CMDLINE_LINUX_DEFAULT="${{GRUB_CMDLINE_LINUX_DEFAULT}} {TOKEN}"' in text
    assert dropin.stat().st_mode & 0o777 == 0o644
    assert _grub_calls(setup_host) == 1
    # snapshot of the pre-change grub.cfg kept
    assert _r(setup_host, CFG_SNAPSHOT).read_text() == cfg_before
    # the recover script is installed BEFORE the GRUB step
    muts = setup_mutations(setup_host)
    first_install = next(i for i, c in enumerate(muts) if c[0] == "install" and "backup-drive-recover" in c[-1])
    grub = next(i for i, c in enumerate(muts) if c[0] == "update-grub")
    assert first_install < grub


def test_token_is_on_every_non_recovery_linux_line_and_nvidia_kept(setup_host: FakeEnv) -> None:
    assert _install(setup_host).returncode == 0
    lines = _linux_lines(setup_host)
    normal = _normal(lines)
    others = [ln for ln in lines if ln not in normal]
    assert len(normal) == 2 and len(others) == 4   # recovery, 2 memtest, os-prober
    for ln in normal:
        assert TOKEN in ln.split()
        for p in NVIDIA:
            assert p in ln.split()
    assert not any(TOKEN in ln for ln in others)


def test_baseline_reset_is_not_prescribed_for_the_grub_section(setup_host: FakeEnv) -> None:
    """GRUB-only changes (units already current) print no baseline footer."""
    assert _install(setup_host).returncode == 0
    # remove the drop-in only, so only the GRUB section has work to do
    _r(setup_host, DROPIN).unlink()
    fake_sysfs.gen_grub_cfg(setup_host.root)
    setup_host.reset_log()
    res = _install(setup_host)
    assert res.returncode == 0, res.stdout + res.stderr
    assert _grub_calls(setup_host) == 1
    assert "reset the office2 security baselines" not in res.stdout


def test_rerun_is_idempotent(setup_host: FakeEnv) -> None:
    assert _install(setup_host).returncode == 0
    dropin = _r(setup_host, DROPIN).read_bytes()
    cfg = _r(setup_host, GRUB_CFG).read_bytes()
    setup_host.reset_log()
    res = _install(setup_host)
    assert res.returncode == 0, res.stdout + res.stderr
    assert _grub_calls(setup_host) == 0
    assert _r(setup_host, DROPIN).read_bytes() == dropin
    assert _r(setup_host, GRUB_CFG).read_bytes() == cfg


def test_dry_run_changes_nothing(setup_host: FakeEnv) -> None:
    cfg = _r(setup_host, GRUB_CFG).read_bytes()
    res = _install(setup_host, "--dry-run")
    assert res.returncode == 0, res.stdout + res.stderr
    assert not _r(setup_host, DROPIN).exists()
    assert _r(setup_host, GRUB_CFG).read_bytes() == cfg
    assert _grub_calls(setup_host) == 0
    assert not _r(setup_host, CFG_SNAPSHOT).exists()
    assert "update-grub" in res.stdout and "99-backup-drive-boot-quirk.cfg" in res.stdout


def test_foreign_drop_in_is_refused_and_a_marked_one_is_not(setup_host: FakeEnv) -> None:
    dropin = _r(setup_host, DROPIN)
    _put(dropin, 'GRUB_CMDLINE_LINUX_DEFAULT="${GRUB_CMDLINE_LINUX_DEFAULT} quiet"\n')
    res = _install(setup_host)
    assert res.returncode != 0
    assert "not created by" in res.stderr or "foreign" in res.stderr
    assert dropin.read_text().count("quiet") == 1
    assert _grub_calls(setup_host) == 0
    assert setup_mutations(setup_host) == []
    # control: the same file carrying our marker is ours to replace
    _put(dropin, f"# {MARKER} old\n" + dropin.read_text())
    res = _install(setup_host)
    assert res.returncode == 0, res.stdout + res.stderr
    assert TOKEN in dropin.read_text() and "quiet" not in dropin.read_text()
    assert dropin.with_name(dropin.name + ".pre-1242").exists()


@pytest.mark.parametrize("mode", ["fail", "partial"])
def test_update_grub_failure_rolls_back(setup_host: FakeEnv, mode: str) -> None:
    cfg = _r(setup_host, GRUB_CFG).read_bytes()
    res = _install(setup_host, FAKE_GRUB_MODE=mode)
    assert res.returncode != 0
    assert "update-grub" in res.stderr
    assert not _r(setup_host, DROPIN).exists()
    assert _r(setup_host, GRUB_CFG).read_bytes() == cfg
    # control: without the fault the same fixture installs
    res = _install(setup_host)
    assert res.returncode == 0, res.stdout + res.stderr
    assert TOKEN in _r(setup_host, DROPIN).read_text()


def test_rollback_restores_a_previous_drop_in(setup_host: FakeEnv) -> None:
    assert _install(setup_host).returncode == 0
    dropin = _r(setup_host, DROPIN)
    old = dropin.read_text().replace("\n", " \n", 1)  # still marked, different bytes
    _put(dropin, old)
    res = _install(setup_host, FAKE_GRUB_MODE="fail")
    assert res.returncode != 0
    assert dropin.read_text() == old


@pytest.mark.parametrize("mode", ["notoken", "droplast"])
def test_verify_failure_rolls_back(setup_host: FakeEnv, mode: str) -> None:
    """update-grub succeeds but the result lacks the token, or lost an nvidia parameter."""
    cfg = _r(setup_host, GRUB_CFG).read_bytes()
    res = _install(setup_host, FAKE_GRUB_MODE=mode)
    assert res.returncode != 0
    assert "grub.cfg" in res.stderr
    assert not _r(setup_host, DROPIN).exists()
    assert _r(setup_host, GRUB_CFG).read_bytes() == cfg


def test_interrupted_install_rolls_back(setup_host: FakeEnv) -> None:
    cfg = _r(setup_host, GRUB_CFG).read_bytes()
    res = _install(setup_host, FAKE_GRUB_MODE="kill")
    assert res.returncode != 0
    assert not _r(setup_host, DROPIN).exists()
    assert _r(setup_host, GRUB_CFG).read_bytes() == cfg


# --- existing quirk options (R5) --------------------------------------------------


@pytest.mark.parametrize("where, content", [
    ("etc/modprobe.d/usb.conf", "options usb-storage quirks=0781:5583:u\n"),
    ("etc/modprobe.d/usb.conf", "options usb_storage quirks=0781:5583:u\n"),
    ("etc/default/grub", 'GRUB_CMDLINE_LINUX_DEFAULT="quiet usb-storage.quirks=0781:5583:u"\n'),
    ("etc/default/grub.d/50-other.cfg",
     'GRUB_CMDLINE_LINUX_DEFAULT="${GRUB_CMDLINE_LINUX_DEFAULT} usb_storage.quirks=0781:5583:u"\n'),
])
def test_existing_quirk_options_are_refused(setup_host: FakeEnv, where: str, content: str) -> None:
    path = setup_host.root / where
    keep = path.read_text() if path.exists() else ""
    _put(path, keep + content)
    res = _install(setup_host)
    assert res.returncode != 0
    assert "quirks" in res.stderr
    assert not _r(setup_host, DROPIN).exists()
    assert _grub_calls(setup_host) == 0
    assert setup_mutations(setup_host) == []
    # control: an unrelated modprobe option is not a quirk option
    _put(path, keep)
    (setup_host.root / "etc/modprobe.d/other.conf").write_text("options snd_hda_intel power_save=1\n")
    assert _install(setup_host).returncode == 0


def test_the_128_byte_limit_is_checked(setup_host: FakeEnv) -> None:
    long_value = ",".join(f"{i:04x}:0001:u" for i in range(14))  # 14 * 9 + 13 = 139 bytes
    assert len(long_value) > 120
    _r(setup_host, QUIRKS).write_text(long_value + "\n")
    res = _install(setup_host)
    assert res.returncode != 0
    assert "128" in res.stderr
    assert setup_mutations(setup_host) == []
    _r(setup_host, QUIRKS).write_text("0781:5583:u\n")
    assert _install(setup_host).returncode == 0


# --- uninstall ---------------------------------------------------------------------


def test_uninstall_removes_the_token_and_the_drop_in(setup_host: FakeEnv) -> None:
    cfg_original = _r(setup_host, GRUB_CFG).read_text()
    assert _install(setup_host).returncode == 0
    setup_host.reset_log()
    res = _install(setup_host, "--uninstall")
    assert res.returncode == 0, res.stdout + res.stderr
    assert not _r(setup_host, DROPIN).exists()
    assert TOKEN not in _r(setup_host, GRUB_CFG).read_text()
    assert _r(setup_host, GRUB_CFG).read_text() == cfg_original
    assert _grub_calls(setup_host) == 1


def test_uninstall_runs_grub_before_anything_else(setup_host: FakeEnv) -> None:
    assert _install(setup_host).returncode == 0
    setup_host.reset_log()
    assert _install(setup_host, "--uninstall").returncode == 0
    muts = setup_mutations(setup_host)
    grub = next(i for i, c in enumerate(muts) if c[0] == "update-grub")
    stop = next(i for i, c in enumerate(muts) if c[:2] == ["systemctl", "stop"])
    assert grub < stop


def test_uninstall_failure_rolls_back_and_keeps_everything(setup_host: FakeEnv) -> None:
    assert _install(setup_host).returncode == 0
    dropin = _r(setup_host, DROPIN).read_text()
    cfg = _r(setup_host, GRUB_CFG).read_bytes()
    setup_host.reset_log()
    res = _install(setup_host, "--uninstall", FAKE_GRUB_MODE="fail")
    assert res.returncode != 0
    assert _r(setup_host, DROPIN).read_text() == dropin
    assert _r(setup_host, GRUB_CFG).read_bytes() == cfg
    # nothing else was removed behind a failed GRUB step
    assert (setup_host.root / "usr/local/sbin/backup-drive-recover").exists()


def test_uninstall_refuses_a_foreign_drop_in(setup_host: FakeEnv) -> None:
    dropin = _r(setup_host, DROPIN)
    _put(dropin, 'GRUB_CMDLINE_LINUX_DEFAULT="${GRUB_CMDLINE_LINUX_DEFAULT} quiet"\n')
    res = _install(setup_host, "--uninstall")
    assert res.returncode != 0
    assert dropin.exists()
    assert setup_mutations(setup_host) == []


def test_uninstall_is_idempotent(setup_host: FakeEnv) -> None:
    assert _install(setup_host).returncode == 0
    assert _install(setup_host, "--uninstall").returncode == 0
    setup_host.reset_log()
    res = _install(setup_host, "--uninstall")
    assert res.returncode == 0, res.stdout + res.stderr
    assert _grub_calls(setup_host) == 0
    # and install again afterwards works
    assert _install(setup_host).returncode == 0
    assert TOKEN in _r(setup_host, DROPIN).read_text()


def test_install_uninstall_install_cycle(setup_host: FakeEnv) -> None:
    for _ in range(2):
        assert _install(setup_host).returncode == 0
        assert _install(setup_host, "--uninstall").returncode == 0
    assert not _r(setup_host, DROPIN).exists()
    assert TOKEN not in _r(setup_host, GRUB_CFG).read_text()


def test_uninstall_clears_the_runtime_quirk_and_reprobes(setup_host: FakeEnv) -> None:
    dev = fake_sysfs.add_drive(setup_host.root, size=fake_sysfs.CURED_SIZE, bound=False)
    fake_sysfs.add_interface(dev, 1, bound=True)
    (setup_host.root / "sys/bus/usb").mkdir(parents=True, exist_ok=True)
    (setup_host.root / "sys/bus/usb/drivers_probe").write_text("")
    assert _install(setup_host).returncode == 0
    _r(setup_host, QUIRKS).write_text("0781:5583:u,1058:2625:ui\n")
    res = _install(setup_host, "--uninstall")
    assert res.returncode == 0, res.stdout + res.stderr
    assert _r(setup_host, QUIRKS).read_text().strip() == "0781:5583:u"
    probes = [ln for ln in res.stdout.splitlines() if "drivers_probe" in ln and ln.startswith("+")]
    assert len(probes) == 1 and "4-3:1.0" in probes[0] and "4-3:1.1" not in probes[0]


def test_uninstall_without_a_drive_just_clears_the_entry(setup_host: FakeEnv) -> None:
    assert _install(setup_host).returncode == 0
    _r(setup_host, QUIRKS).write_text("1058:2625:ui\n")
    res = _install(setup_host, "--uninstall")
    assert res.returncode == 0, res.stdout + res.stderr
    assert _r(setup_host, QUIRKS).read_text().strip() == ""


# --- the verification is the same strict check on both paths (#1242 review) --------


@pytest.mark.parametrize("mode", ["empty", "nonormal", "droplast"])
def test_uninstall_verify_failure_rolls_back(setup_host: FakeEnv, mode: str) -> None:
    """update-grub exits 0 but the regenerated file is empty, has no usable boot
    entry, or lost an nvidia parameter: uninstall rolls back too."""
    assert _install(setup_host).returncode == 0
    dropin = _r(setup_host, DROPIN).read_text()
    cfg = _r(setup_host, GRUB_CFG).read_bytes()
    setup_host.reset_log()
    res = _install(setup_host, "--uninstall", FAKE_GRUB_MODE=mode)
    assert res.returncode != 0
    assert "grub.cfg" in res.stderr
    assert _r(setup_host, DROPIN).read_text() == dropin
    assert _r(setup_host, GRUB_CFG).read_bytes() == cfg
    assert (setup_host.root / "usr/local/sbin/backup-drive-recover").exists()


@pytest.mark.parametrize("mode", ["empty", "nonormal"])
def test_install_verify_rejects_unusable_configs(setup_host: FakeEnv, mode: str) -> None:
    cfg = _r(setup_host, GRUB_CFG).read_bytes()
    res = _install(setup_host, FAKE_GRUB_MODE=mode)
    assert res.returncode != 0
    assert not _r(setup_host, DROPIN).exists()
    assert _r(setup_host, GRUB_CFG).read_bytes() == cfg


def test_memtest_and_os_prober_lines_are_not_boot_entries(setup_host: FakeEnv) -> None:
    """Control for the verifier: the default fake cfg carries memtest (also a
    serial variant), os-prober and recovery linux lines that never get the token,
    and the install and uninstall both succeed with them present."""
    lines = _linux_lines(setup_host)
    assert any("memtest86+" in ln for ln in lines) and any("vmlinuz-5.15" in ln for ln in lines)
    assert _install(setup_host).returncode == 0
    assert _install(setup_host, "--uninstall").returncode == 0


# --- trust of the GRUB inputs (#1242 review) -------------------------------------


def _trust_cases(fe: FakeEnv) -> dict[str, Path]:
    return {
        "defaults": fe.root / "etc/default/grub",
        "drop-in dir file": fe.root / "etc/default/grub.d/50-other.cfg",
        "generator": fe.root / "etc/grub.d/10_linux",
    }


@pytest.mark.parametrize("which", ["defaults", "drop-in dir file", "generator"])
@pytest.mark.parametrize("mode", [0o664, 0o646, 0o777])
@pytest.mark.parametrize("uninstall", [False, True])
def test_writable_grub_inputs_are_refused(setup_host: FakeEnv, which: str, mode: int,
                                          uninstall: bool) -> None:
    path = _trust_cases(setup_host)[which]
    if which == "drop-in dir file":
        _put(path, "# something\n")
    if uninstall:
        assert _install(setup_host).returncode == 0
    original = path.stat().st_mode & 0o777
    path.chmod(mode | 0o111 if which == "generator" else mode)
    setup_host.reset_log()
    res = _install(setup_host, *(["--uninstall"] if uninstall else []))
    assert res.returncode != 0
    assert path.name in res.stderr and "writable" in res.stderr
    assert setup_mutations(setup_host) == []
    # control: restoring the mode lets the same fixture run
    path.chmod(original)
    assert _install(setup_host, *(["--uninstall"] if uninstall else [])).returncode == 0


def test_grub_input_owned_by_someone_else_is_refused(setup_host: FakeEnv) -> None:
    res = _install(setup_host, BDR_GRUB_OWNER="not-the-owner")
    assert res.returncode != 0
    assert "owned by" in res.stderr and "root" not in res.stderr.split("owned by")[0][-5:]
    assert setup_mutations(setup_host) == []
    assert _install(setup_host).returncode == 0


def test_symlinked_generator_is_refused(setup_host: FakeEnv) -> None:
    gen = setup_host.root / "etc/grub.d/10_linux"
    real = setup_host.tmp / "elsewhere_gen"
    real.write_text("#!/bin/sh\nexit 0\n")
    real.chmod(0o755)
    gen.unlink()
    gen.symlink_to(real)
    res = _install(setup_host)
    assert res.returncode != 0 and "symlink" in res.stderr and "10_linux" in res.stderr
    assert "regular root-owned file" in res.stderr
    assert setup_mutations(setup_host) == []
    gen.unlink()   # control: a regular file in its place
    gen.write_text("#!/bin/sh\nexit 0\n")
    gen.chmod(0o755)
    assert _install(setup_host).returncode == 0


def test_multi_hop_symlinked_generator_is_refused(setup_host: FakeEnv) -> None:
    """/etc/grub.d/10_linux -> links/current -> real, with a writable middle hop."""
    hops = setup_host.tmp / "links"
    hops.mkdir()
    real = setup_host.tmp / "gen"
    real.write_text("#!/bin/sh\nexit 0\n")
    real.chmod(0o755)
    (hops / "current").symlink_to(real)
    hops.chmod(0o777)
    gen = setup_host.root / "etc/grub.d/10_linux"
    gen.unlink()
    gen.symlink_to(hops / "current")
    res = _install(setup_host)
    assert res.returncode != 0 and "symlink" in res.stderr
    assert setup_mutations(setup_host) == []


@pytest.mark.parametrize("uninstall", [False, True])
def test_symlinked_defaults_file_is_refused(setup_host: FakeEnv, uninstall: bool) -> None:
    if uninstall:
        assert _install(setup_host).returncode == 0
    d = setup_host.root / "etc/default"
    real = setup_host.tmp / "grub.real"
    real.write_text((d / "grub").read_text())
    real.chmod(0o644)
    (d / "grub").unlink()
    (d / "grub").symlink_to(real)
    setup_host.reset_log()
    res = _install(setup_host, *(["--uninstall"] if uninstall else []))
    assert res.returncode != 0 and "symlink" in res.stderr and "/etc/default/grub" in res.stderr
    assert setup_mutations(setup_host) == []


def test_symlinked_drop_in_dir_file_is_refused(setup_host: FakeEnv) -> None:
    real = setup_host.tmp / "other.cfg"
    real.write_text("# x\n")
    real.chmod(0o644)
    (setup_host.root / "etc/default/grub.d/50-other.cfg").symlink_to(real)
    res = _install(setup_host)
    assert res.returncode != 0 and "symlink" in res.stderr


@pytest.mark.parametrize("tool", ["update-grub", "grub-mkconfig"])
def test_symlinked_grub_binary_is_refused(setup_host: FakeEnv, tool: str) -> None:
    fake = setup_host.tmp / "fakebin" / tool
    real = setup_host.tmp / (tool + ".real")
    fake.rename(real)
    fake.symlink_to(real)
    res = _install(setup_host)
    assert res.returncode != 0 and "symlink" in res.stderr and tool in res.stderr
    assert setup_mutations(setup_host) == []


def test_symlinked_directory_component_is_checked_at_its_real_directory(setup_host: FakeEnv) -> None:
    """A binary reached through a symlinked directory (/sbin -> usr/sbin) is
    judged by the real directory chain: writable real directory refused, closed
    one accepted."""
    realdir = setup_host.tmp / "usr_sbin"
    realdir.mkdir()
    for tool in ("update-grub", "grub-mkconfig"):
        (setup_host.tmp / "fakebin" / tool).rename(realdir / tool)
    link = setup_host.tmp / "sbin"
    link.symlink_to(realdir)
    path = f"{setup_host.tmp}/fakebin:{link}:" + setup_host.env["PATH"].split(":", 1)[1]
    realdir.chmod(0o777)
    res = _install(setup_host, PATH=path)
    assert res.returncode != 0 and "usr_sbin" in res.stderr and "writable" in res.stderr
    realdir.chmod(0o755)
    assert _install(setup_host, PATH=path).returncode == 0


def test_generator_that_is_not_a_regular_file_is_refused(setup_host: FakeEnv) -> None:
    gen = setup_host.root / "etc/grub.d/20_extra"
    gen.mkdir()
    gen.chmod(0o755)
    res = _install(setup_host)
    assert res.returncode != 0 and "regular file" in res.stderr


def test_non_executable_grub_d_files_are_not_generators(setup_host: FakeEnv) -> None:
    readme = setup_host.root / "etc/grub.d/README"
    readme.chmod(0o666)   # not executable, so never run: not a trust input
    assert _install(setup_host).returncode == 0


def test_update_grub_binary_is_checked(setup_host: FakeEnv) -> None:
    (setup_host.tmp / "fakebin/update-grub").chmod(0o777)
    res = _install(setup_host)
    assert res.returncode != 0 and "update-grub" in res.stderr and "writable" in res.stderr
    (setup_host.tmp / "fakebin/update-grub").chmod(0o755)
    (setup_host.tmp / "fakebin/grub-mkconfig").chmod(0o777)
    res = _install(setup_host)
    assert res.returncode != 0 and "grub-mkconfig" in res.stderr
    (setup_host.tmp / "fakebin/grub-mkconfig").chmod(0o755)
    assert _install(setup_host).returncode == 0


def test_grub_owner_override_needs_test_mode(setup_host: FakeEnv) -> None:
    res = _install(setup_host, BDR_TEST_MODE="", BDR_ROOT="")
    assert res.returncode != 0 and "BDR_TEST_MODE" in res.stderr
    assert setup_host.calls() == []


# --- the drop-in is staged beside its destination (#1242 review) -------------------


def test_drop_in_is_staged_in_its_own_directory_and_renamed(setup_host: FakeEnv) -> None:
    res = _install(setup_host)
    assert res.returncode == 0, res.stdout + res.stderr
    target_dir = str((setup_host.root / DROPIN).parent)
    moves = [c for c in setup_host.calls_to("mv") if c[-1] == str(setup_host.root / DROPIN)]
    assert len(moves) == 1
    assert Path(moves[0][-2]).parent == Path(target_dir)
    assert not Path(moves[0][-2]).name.endswith(".cfg")
    assert not list(Path(target_dir).glob(".99-*"))
    assert (setup_host.root / DROPIN).stat().st_mode & 0o777 == 0o644


def test_failed_install_leaves_no_staging_file(setup_host: FakeEnv) -> None:
    res = _install(setup_host, FAKE_GRUB_MODE="fail")
    assert res.returncode != 0
    assert not list((setup_host.root / DROPIN).parent.glob(".99-*"))


# --- uninstall leaves the running kernel as it is, and says so ----------------------


def test_uninstall_says_the_running_kernel_keeps_the_token(setup_host: FakeEnv) -> None:
    assert _install(setup_host).returncode == 0
    res = _install(setup_host, "--uninstall")
    assert res.returncode == 0, res.stdout + res.stderr
    assert "reboot" in res.stdout.lower()
    assert "until the next reboot" in res.stdout.lower()


# --- the directories above a GRUB input are trusted too (#1242 re-check) -------------


@pytest.mark.parametrize("dirname", ["etc/grub.d", "etc/default/grub.d", "etc/default", "etc"])
@pytest.mark.parametrize("mode", [0o775, 0o757, 0o777])
@pytest.mark.parametrize("uninstall", [False, True])
def test_writable_directory_above_a_grub_input_is_refused(setup_host: FakeEnv, dirname: str,
                                                          mode: int, uninstall: bool) -> None:
    d = setup_host.root / dirname
    if uninstall:
        assert _install(setup_host).returncode == 0
    d.chmod(mode)
    setup_host.reset_log()
    res = _install(setup_host, *(["--uninstall"] if uninstall else []))
    d.chmod(0o755)
    assert res.returncode != 0
    assert "writable" in res.stderr and d.name in res.stderr, res.stderr
    assert setup_mutations(setup_host) == []
    # control: the same fixture runs once the directory is closed again
    assert _install(setup_host, *(["--uninstall"] if uninstall else [])).returncode == 0


def test_sticky_writable_directory_not_owned_by_root_is_refused(setup_host: FakeEnv) -> None:
    """Only a ROOT-owned sticky directory (a /tmp) may be world-writable."""
    if os.geteuid() == 0:
        pytest.skip("as root the test user is root")
    d = setup_host.root / "etc/grub.d"
    d.chmod(0o1777)
    res = _install(setup_host)
    d.chmod(0o755)
    assert res.returncode != 0 and "writable" in res.stderr


def test_office2_shape_passes(setup_host: FakeEnv) -> None:
    """What office2 has today, checked read-only: /etc/default/grub 644,
    /etc/default/grub.d 755 and empty, /etc/grub.d/* 755 with README 644, the
    binaries 755, every directory 755."""
    root = setup_host.root
    for f in (root / "etc/default/grub.d").iterdir():
        f.unlink()
    (root / "etc/default/grub").chmod(0o644)
    for d in (root / "etc", root / "etc/default", root / "etc/default/grub.d", root / "etc/grub.d"):
        d.chmod(0o755)
    for g in (root / "etc/grub.d").iterdir():
        g.chmod(0o644 if g.name == "README" else 0o755)
    for b in ("update-grub", "grub-mkconfig"):
        (setup_host.tmp / "fakebin" / b).chmod(0o755)
    res = _install(setup_host)
    assert res.returncode == 0, res.stdout + res.stderr
    assert _install(setup_host, "--uninstall").returncode == 0
