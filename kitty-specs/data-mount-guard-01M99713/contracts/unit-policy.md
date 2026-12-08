# Contract: user-unit `/data` policy

Measured on systemd 255 (2026-12-07; Codex post-plan finding 1): a failed `Assert…=` leaves the unit `inactive` with `Result=success`. It is **not** listed by `systemctl --failed` and does **not** trigger `OnFailure=`. A failing `ExecStartPre=` makes the unit `failed`. So the hold is a start guard, not an Assert.

- **Guard script**: `scripts/office2/require-data-mount` (POSIX sh). If the mount point (default `/data`) is not a mount point, it prints `held: /data is not mounted (kentonium3/kg-automation#1196); see docs/runbooks/office2-os-maintenance.md` to stderr and exits 1; otherwise it exits 0. It writes nothing.
- **Held unit**: its `[Service]` section's first `ExecStartPre=` is `ExecStartPre=/home/claude/kg-automation/scripts/office2/require-data-mount`. A repo unit carries it in the unit file. The gateway carries it in the drop-in `openclaw-gateway.service.d/data-mount.conf`; its `Restart=always` then retries every 10 s, so it recovers by itself once `/data` is mounted.
- **Stand-down emitter**: its `[Unit]` section contains `ConditionPathIsMountPoint=/data`, so the `OnFailure=` page from a held unit is skipped silently while `/data` is absent.
- **Exempt**: neither directive (the boot check).
- **Ratchet**: `tests/office2/test_data_mount_unit_policy.py` parses every repo `*.service` and fails when:
  - a unit is unclassified;
  - a held unit lacks the guard;
  - an emitter lacks the Condition;
  - an exempt unit carries either directive;
  - a held unit's `OnFailure=` target is not a stand-down emitter.
