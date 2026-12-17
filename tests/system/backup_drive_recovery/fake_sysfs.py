"""Builds an office2-shaped fake sysfs/dev/proc tree for the #1181 recovery script.

Used two ways: imported by conftest.py to lay out a test root, and run as a
script by the fake ``sleep`` hook to simulate the kernel's reaction to a reset
(``python3 fake_sysfs.py cure <root> <A|A_usbreset|B|B_usb2>``).

The layout mirrors the real topology on office2: the WD easystore 2625
(1058:2625) enumerates as USB device ``4-3`` on the Intel xHCI at 00:14.0,
on SuperSpeed root-hub port ``usb4-port3`` whose USB2 peer is
``usb3-port10``. Paths are the ones the kernel exposes; only the values are
invented.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

PCI = "sys/devices/pci0000:00/0000:00:14.0"
CURED_SIZE = "1953458176"  # 512-byte sectors: the 931.5 GiB raw disk
INFLIGHT_IDLE = "       0        0"
QUIRKS = "sys/module/usb_storage/parameters/quirks"


def _w(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value + "\n")


def _link(link: Path, target: str | Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to(target)


def build_base(root: Path, peer: tuple[int, int] = (3, 10), port: int = 3) -> None:
    """Root hubs, the SuperSpeed port ``usb4-port<port>`` peered with
    ``usb<peer[0]>-port<peer[1]>``, /proc and /dev skeletons."""
    pci = root / PCI
    for bus, nports in ((4, 10), (3, 16)):
        hub = pci / f"usb{bus}"
        _w(hub / "idVendor", "1d6b")
        _w(hub / "idProduct", "0003" if bus == 4 else "0002")
        _w(hub / "busnum", str(bus))
        _w(hub / "devnum", "1")
        _w(hub / "devpath", "0")
        _w(hub / "speed", "10000" if bus == 4 else "480")
        intf = hub / f"{bus}-0:1.0"
        intf.mkdir(parents=True, exist_ok=True)
        _link(root / "sys/bus/usb/devices" / f"usb{bus}", hub)
        _link(root / "sys/bus/usb/devices" / f"{bus}-0:1.0", intf)
        for n in range(1, nports + 1):
            _w(intf / f"usb{bus}-port{n}" / "disable", "0")
    pb, pn = peer
    p4 = pci / f"usb4/4-0:1.0/usb4-port{port}"
    p3 = pci / f"usb{pb}/{pb}-0:1.0/usb{pb}-port{pn}"
    _link(p4 / "peer", f"../../../usb{pb}/{pb}-0:1.0/usb{pb}-port{pn}")
    _link(p3 / "peer", f"../../../usb4/4-0:1.0/usb4-port{port}")
    # An unrelated device, so the vendor/product filter is exercised.
    other = pci / "usb3/3-5"
    _w(other / "idVendor", "046d")
    _w(other / "idProduct", "c52b")
    _w(other / "busnum", "3")
    _w(other / "devnum", "3")
    _w(other / "devpath", "5")
    _w(other / "speed", "12")
    _link(root / "sys/bus/usb/devices/3-5", other)
    (root / "sys/block").mkdir(parents=True, exist_ok=True)
    _w(root / "proc/mounts", "/dev/nvme0n1p2 / ext4 rw,relatime 0 0")
    _w(root / "proc/sys/kernel/random/boot_id", "0f0e0d0c-0b0a-4908-8706-050403020100")
    (root / "dev/disk/by-label").mkdir(parents=True, exist_ok=True)
    (root / "var/lib/backup-drive-recover").mkdir(parents=True, exist_ok=True)
    # The usb-storage module parameter (module_param_string, 0644) and the
    # sysfs trigger that re-runs driver matching for an interface (#1242).
    _w(root / QUIRKS, "")
    (root / "sys/bus/usb/drivers_probe").write_text("")


def add_drive(root: Path, *, bus: int = 4, port: int = 3, devnum: int = 2,
              speed: str = "5000", blk: str | None = "sdc", size: str = "0",
              state: str = "running", inflight: str = INFLIGHT_IDLE, host: int = 6,
              vid: str = "1058", pid: str = "2625", partition: bool = False,
              label: bool = False, port_link: str | None = None,
              host_state: str = "running", bound: bool = True) -> Path:
    """Add a USB mass-storage device on a root-hub port; return its sysfs dir."""
    name = f"{bus}-{port}"
    dev = root / PCI / f"usb{bus}" / name
    _w(dev / "idVendor", vid)
    _w(dev / "idProduct", pid)
    _w(dev / "busnum", str(bus))
    _w(dev / "devnum", str(devnum))
    _w(dev / "devpath", str(port))
    _w(dev / "speed", speed)
    _w(dev / "authorized", "1")
    _link(dev / "port", port_link or f"../{bus}-0:1.0/usb{bus}-port{port}")
    _link(root / "sys/bus/usb/devices" / name, dev)
    (dev / f"{name}:1.0").mkdir(parents=True, exist_ok=True)
    _link(root / "sys/bus/usb/devices" / f"{name}:1.0", dev / f"{name}:1.0")
    if bound:  # a bound interface has a `driver` symlink; an unbound one has none
        _link(dev / f"{name}:1.0/driver", "../../../../../../../bus/usb/drivers/usb-storage")
    (root / f"dev/bus/usb/{bus:03d}").mkdir(parents=True, exist_ok=True)
    (root / f"dev/bus/usb/{bus:03d}/{devnum:03d}").write_text("")
    # The SCSI host exists once uas binds, with or without a disk behind it.
    (dev / f"{name}:1.0/host{host}").mkdir(parents=True, exist_ok=True)
    _w(root / "sys/class/scsi_host" / f"host{host}" / "state", host_state)
    if blk:
        sdev = dev / f"{name}:1.0/host{host}/target{host}:0:0/{host}:0:0:0"
        _w(sdev / "state", state)
        _w(sdev / "iorequest_cnt", "0x10")
        _w(sdev / "ioerr_cnt", "0x5")
        _w(sdev / "iotmo_cnt", "0x3")
        bdir = sdev / "block" / blk
        _w(bdir / "size", size)
        _w(bdir / "inflight", inflight)
        _link(bdir / "device", "../../../" + f"{host}:0:0:0")
        _link(root / "sys/block" / blk, bdir)
        (root / "dev" / blk).write_text("")
        if partition:
            _w(bdir / f"{blk}1" / "partition", "1")
            _w(bdir / f"{blk}1" / "size", size)
            (root / "dev" / f"{blk}1").write_text("")
        if label:
            make_label(root, blk)
    return dev


def add_interface(dev: Path, number: int, *, bound: bool = True) -> Path:
    """A further interface (``<dev>:1.<number>``) of the drive."""
    intf = dev / f"{dev.name}:1.{number}"
    intf.mkdir(parents=True, exist_ok=True)
    if bound:
        _link(intf / "driver", "../../../../../../../bus/usb/drivers/usb-storage")
    return intf


def make_label(root: Path, blk: str) -> None:
    (root / "dev" / f"{blk}1").write_text("")
    _link(root / "dev/disk/by-label/backups", f"../../{blk}1")


def unregister(root: Path, blk: str = "sdc") -> None:
    """The SCSI disk goes away (the reset dropped it); its sysfs dir stays for re-registration."""
    link = root / "sys/block" / blk
    if link.is_symlink():
        target = os.path.realpath(link)
        link.unlink()
        (Path(target).parent.parent / ".unregistered").write_text(target)


def reregister(root: Path, blk: str = "sdc") -> None:
    for marker in root.rglob(".unregistered"):
        _link(root / "sys/block" / blk, marker.read_text())
        marker.unlink()


def cure(root: Path, mode: str) -> None:
    """What the kernel does when the bridge comes back: capacity, then a label."""
    if mode == "B_usb2":
        # The drive re-enumerates on the USB2 peer port as 3-10, with a new sdd.
        old = root / "sys/bus/usb/devices/4-3"
        for p in (old, root / "sys/bus/usb/devices/4-3:1.0", root / "sys/block/sdc"):
            if p.is_symlink():
                p.unlink()
        add_drive(root, bus=3, port=10, devnum=4, speed="480", blk="sdd",
                  size=CURED_SIZE, host=7, partition=True, label=True)
        return
    # A, A_usbreset, B: the same device, now with its capacity and label.
    bdir = Path(os.path.realpath(root / "sys/block/sdc"))
    _w(bdir / "size", CURED_SIZE)
    _w(bdir / "sdc1" / "partition", "1")
    make_label(root, "sdc")


def gen_grub_cfg(root: Path, mode: str = "") -> None:
    """What update-grub does, reduced to the lines that matter (#1242).

    GRUB_CMDLINE_LINUX_DEFAULT comes from <root>/etc/default/grub, then each
    /etc/default/grub.d/*.cfg in order (a ``${GRUB_CMDLINE_LINUX_DEFAULT} x``
    assignment appends). Normal entries carry it; the recovery entry does not.
    ``mode``: notoken (ignore the drop-ins), droplast (lose the last token),
    partial (write half a file and fail), empty (an empty file, rc 0),
    nonormal (no vmlinuz entry of the main section, rc 0).
    """
    import re
    base = root / "etc/default/grub"
    files = [base]
    if mode != "notoken":
        files += sorted((root / "etc/default/grub.d").glob("*.cfg"))
    cmdline = ""
    for f in files:
        for line in f.read_text().splitlines():
            m = re.match(r'^GRUB_CMDLINE_LINUX_DEFAULT="(.*)"$', line)
            if m:
                cmdline = m.group(1).replace("${GRUB_CMDLINE_LINUX_DEFAULT}", cmdline).strip()
    if mode == "droplast":
        cmdline = cmdline.rsplit(" ", 1)[0]
    if mode == "empty":
        cfg = root / "boot/grub/grub.cfg"
        cfg.parent.mkdir(parents=True, exist_ok=True)
        cfg.write_text("")
        return
    out = ["### BEGIN /etc/grub.d/10_linux ###"]
    for ver in ("6.8.0-155-generic", "6.8.0-154-generic"):
        out += [f"menuentry 'Ubuntu, with Linux {ver}' {{",
                f"\tlinux\t/boot/vmlinuz-{ver} root=UUID=aaaa-bbbb ro  {cmdline}",
                "\tinitrd\t/boot/initrd.img-" + ver, "}"]
    out += ["menuentry 'Ubuntu, with Linux 6.8.0-155-generic (recovery mode)' {",
            "\tlinux\t/boot/vmlinuz-6.8.0-155-generic root=UUID=aaaa-bbbb ro recovery nomodeset",
            "}", "### END /etc/grub.d/10_linux ###",
            "### BEGIN /etc/grub.d/20_memtest86+ ###",
            "menuentry 'Memory test (memtest86+x64.efi)' {",
            "\tlinux\t/boot/memtest86+x64.efi",
            "}",
            "menuentry 'Memory test (memtest86+x64.efi, serial console)' {",
            "\tlinux\t/boot/memtest86+x64.efi console=ttyS0,115200",
            "}", "### END /etc/grub.d/20_memtest86+ ###",
            "### BEGIN /etc/grub.d/30_os-prober ###",
            "menuentry 'Other Linux on /dev/sdb1' {",
            "\tlinux\t/boot/vmlinuz-5.15.0-1-generic root=/dev/sdb1 ro quiet",
            "}", "### END /etc/grub.d/30_os-prober ###"]
    if mode == "nonormal":
        out = [ln for ln in out if "6.8.0-15" not in ln]
        out = [ln for ln in out if "initrd" not in ln]
    cfg = root / "boot/grub/grub.cfg"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(out) + "\n"
    cfg.write_text(text[: len(text) // 2] if mode == "partial" else text)
    if mode == "partial":
        sys.exit(1)


if __name__ == "__main__":
    if len(sys.argv) in (3, 4) and sys.argv[1] == "grub":
        gen_grub_cfg(Path(sys.argv[2]), sys.argv[3] if len(sys.argv) == 4 else "")
    elif len(sys.argv) == 4 and sys.argv[1] == "cure":
        cure(Path(sys.argv[2]), sys.argv[3])
    elif len(sys.argv) == 3 and sys.argv[1] in ("unregister", "reregister"):
        {"unregister": unregister, "reregister": reregister}[sys.argv[1]](Path(sys.argv[2]))
    else:
        sys.exit("usage: fake_sysfs.py cure <root> <A|A_usbreset|B|B_usb2> | unregister|reregister <root>")
