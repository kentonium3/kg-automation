"""#1242: the transactional GRUB section of the setup script.

The section adds ``usb-storage.quirks=1058:2625:ui`` to the default kernel
command line through a drop-in, so the backup drive is kept out of the boot
(the runtime script releases it afterwards). update-grub and grub.cfg are
stubs under BDR_ROOT; see conftest.SETUP_FAKES and fake_sysfs.gen_grub_cfg.
Every refusal is paired with a positive control on the same fixture.
"""

from __future__ import annotations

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
    return [ln for ln in lines if "recovery" not in ln.split()]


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
    normal, recovery = _normal(lines), [ln for ln in lines if ln not in _normal(lines)]
    assert len(normal) == 2 and len(recovery) == 1
    for ln in normal:
        assert TOKEN in ln.split()
        for p in NVIDIA:
            assert p in ln.split()
    assert TOKEN not in recovery[0]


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
    dropin.write_text('GRUB_CMDLINE_LINUX_DEFAULT="${GRUB_CMDLINE_LINUX_DEFAULT} quiet"\n')
    res = _install(setup_host)
    assert res.returncode != 0
    assert "not created by" in res.stderr or "foreign" in res.stderr
    assert dropin.read_text().count("quiet") == 1
    assert _grub_calls(setup_host) == 0
    assert setup_mutations(setup_host) == []
    # control: the same file carrying our marker is ours to replace
    dropin.write_text(f"# {MARKER} old\n" + dropin.read_text())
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
    dropin.write_text(old)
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
    path.write_text(keep + content)
    res = _install(setup_host)
    assert res.returncode != 0
    assert "quirks" in res.stderr
    assert not _r(setup_host, DROPIN).exists()
    assert _grub_calls(setup_host) == 0
    assert setup_mutations(setup_host) == []
    # control: an unrelated modprobe option is not a quirk option
    path.write_text(keep)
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
    dropin.write_text('GRUB_CMDLINE_LINUX_DEFAULT="${GRUB_CMDLINE_LINUX_DEFAULT} quiet"\n')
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
