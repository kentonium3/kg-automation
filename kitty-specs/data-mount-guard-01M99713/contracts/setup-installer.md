# Contract: `scripts/system/data-mount-guard/setup-data-mount-guard.sh` (Tier 0, run by Kent with sudo)

**Modes**: default (install), `--dry-run` (print every action; change nothing), `--uninstall` (reverse; also supports `--dry-run`).

**Common preconditions** (checked before any change; any failure exits non-zero having changed nothing)
- Running as root.
- The checkout is trusted (the #1181 checks): owned by the invoking sudo user or root, no group/other write, no ACL grants, no symlinked ancestors, and not under `/home/claude`.
- Tools present: `chattr`, `lsattr`, `findmnt`, `mount`, `umount`, `stat`, `systemctl`, `install`.
- The underlying directory is reached only through a private bind mount of `/` under `/run`. The installer verifies that `stat -c %d <bind>/data` equals `stat -c %d /` before any attribute change. The bind is always unmounted (EXIT/INT/TERM trap).

**Install-only preconditions**: `/data` is currently mounted, and the underlying directory is empty.

**Uninstall**: works whether `/data` is mounted or not; that is the outage case.

**Install actions**
1. `chattr +i <bind>/data`; read back with `lsattr -d` (must show `i`).
2. Install `docker-data-mount.conf` → `/etc/systemd/system/docker.service.d/10-data-mount.conf` (root:root 0644), containing `[Unit]`, `RequiresMountsFor=/data` and `BindsTo=data.mount`. Run `systemctl daemon-reload`, then read back `systemctl show docker -p RequiresMountsFor -p BindsTo`.
3. Print the MANUAL rebaseline footer (archive first).

**Uninstall actions**: remove the drop-in, run `daemon-reload` and read it back (no `/data` in `BindsTo`/`RequiresMountsFor`), then `chattr -i` through the verified bind and read back (no `i`). Each step is idempotent.

**Never**: restarts docker; edits fstab; touches the mounted data disk.
