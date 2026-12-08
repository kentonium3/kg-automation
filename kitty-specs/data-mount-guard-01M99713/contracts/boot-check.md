# Contract: boot check (`python3 -m scripts.office2.data_mount_check`)

**Invocation**: `felix-data-mount-check.service` (Type=oneshot, claude user unit, `EnvironmentFile=-%h/.config/felix/alert-bus/env`, no `/data` directives), fired by `felix-data-mount-check.timer` (`OnStartupSec=60s`, `AccuracySec=1s`, no `Persistent=`, no `OnCalendar`).

**Arguments**: `--mountpoint PATH` (default `/data`); `--status-file PATH` (default `~/.local/state/felix/data-mount-check/last.json`); `--deadline-seconds N` (default 480, measured from process start); `--retry-interval S` (default 45); `--ignore-boot-record` (for the operator drill); `--dry-run` (decide and print; never emit or write); `--report` (diagnostic: print mount state, docker state, and each held unit's state from the policy file; never emit or write).

**Behaviour**
1. Read `boot_id`. If the status file has the same `boot_id` and `decided: true`, exit 0 (unless `--ignore-boot-record`).
2. If mounted, write `mounted: true, decided: true` and exit 0.
3. Otherwise emit one `critical` alert. If not confirmed (`result.ok` false), recheck the mount, then retry while the remaining deadline allows another attempt (each attempt can take up to 15 s). Write the status after each attempt.
4. Exit 0 if alerted or recovered. Exit 1 if the deadline expired unconfirmed (shown in `systemctl --user --failed`), with `decided: true`.

**Timing**: the first attempt is at about 60 s after the user manager starts. The last attempt starts before 60 + 480 s, plus at most 15 s delivery, which is under 10 min (NFR-001).

**Never**: writes under the mountpoint; raises on a ledger failure; emits when mounted; emits again in a boot that already has `decided: true`. A duplicate is possible only when an attempt was delivered but not confirmed (NFR-003).

**Stdout**: one JSON line, the final status record (or the report).
