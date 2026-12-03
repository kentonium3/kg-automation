# Research: office4 scheduled backup

All findings were verified on 2026-12-02 against live hosts or repo source unless marked otherwise.

## R-1 — Why the account cannot ride Tailscale SSH

- **Decision**: connect over office2's LAN sshd (`192.168.1.158:22`) with a `Match User office4-backup` drop-in: `ForceCommand internal-sftp -u 0027`, `ChrootDirectory /mnt/backups/office4`, public-key only, no TTY, no forwarding.
- **Rationale**:
  - office2 runs Tailscale SSH (`RunSSH: true`), and tailscaled terminates tailnet port-22 connections itself (`security-posture.md`, "Over the tailnet, membership alone grants a shell"). sshd `Match`, `ForceCommand` and `ChrootDirectory` therefore never apply to a tailnet login, and Tailscale's SSH ACL has users and actions but no command restriction.
  - office2's sshd listens on `0.0.0.0:22` (socket-activated; `ss -tlnp` shows `:22`) with `PasswordAuthentication no`.
  - office4 reaches `192.168.1.158` directly on `enp191s0` (`ip route get`), and a TCP connect to `:22` succeeds.
- **Alternatives considered**:
  - restic rest-server in append-only mode. This would fix the delete-own-backups limit, but needs a new office2 service, port, manifest and Tier 1 checks. Rejected by Kent, 2026-12-02 (`access_transport`).
  - Keep using `claude` over Tailscale SSH. Rejected at specify (`repo_access_identity`).

## R-2 — Chroot requirements versus the current `/mnt/backups` ownership

- **Decision**: Kent sets `/mnt/backups` to `root:secondbrain 0750` and creates `/mnt/backups/office4` as `root:root 0755`. Inside it go `repo/` (`office4-backup:office4-backup 0700`) and `state/` (`office4-backup:claude 2750`).
- **Rationale**:
  - sshd requires every component of `ChrootDirectory` to be root-owned and not writable by group or others. `/mnt/backups` is `claude:secondbrain 0770` today (verified), which fails that test.
  - office2's backup script writes only inside `/mnt/backups/restic-repo`, which is `claude`-owned `0700` (verified: `scripts/office2/restic-backup.sh` lines 71, 104-105, 340, 412-413). Removing group write at the top level therefore breaks nothing.
  - `restore-20260827` is already root-owned.
  - The `state/` group is `claude` with setgid, and `internal-sftp -u 0027` makes uploaded files `0640`. felix-canary, running as `claude`, can then read the record, and nothing else can.
- **Alternatives considered**: a bind-mounted jail under `/srv` adds fstab state for no gain. Leaving the account unjailed would give it read access to world-readable office2 paths such as `/data/services` (`0775`).

## R-3 — Who observes health, and how

- **Decision**: felix-canary on office2 evaluates the uploaded record through a new `service-inventory.json` entry, `office4-restic-backup`, with `health_check.method: state-file` and its own `key_ledger`.
- **Rationale**:
  - The canary already reads every inventory `state_path` as a local file (`scripts/canary/run.py:199-202`). It routes ledgered components through `_probe_freshness_with_ledger` (`scripts/canary/probes.py:607`) and alerts through `emit` (`run.py:248`).
  - felix-health-check is its dead-man.
  - Because the evaluator is generic (contract `pointer-key-ledger-01M189P6/contracts/key-ledger.md`: no host or component names), adopting a second producer needs no code change. That is C-004.
  - The future-skew guard (`probes.py:183`, 5 minutes) is global, so office4's clock skew is covered.
- **Alternatives considered**:
  - A checker on office4. It goes silent when office4 dies, which is the main threat. Rejected by Kent (`health_observer`).
  - A design v0.2 `probe_last_tick_utc` key. It is not needed: the observer is the canary, already watched by felix-health-check.

## R-4 — Alert bus on office2 only

- **Decision**: no alert-bus configuration on office4.
- **Rationale**: the bus is configured per host through `FELIX_ALERT_NTFY_TOPIC` and a ledger directory under `/data/services/alert-bus/ledger` (`scripts/common/alert_bus/delivery.py:34-36`, `ledger.py:38-48`). The shell shim hard-codes office2 paths. With office2 observing, office4 never emits.

## R-5 — Record shape: reuse office2's ledger shape, with a distinct identity

- **Decision**: office4's record mirrors office2's schema-v2 keys, with `producer: "office4-restic-backup"`, its own `schema_version` (1 for this producer), and the same sentinel and atomic-write discipline (`scripts/office2/restic-backup.sh:117-140, 141-296`). Details are in data-model.md.
- **Rationale**: the canary and ledger already judge these keys. A distinct producer identity satisfies C-006, and design v0.2's "schema_version 1 would lie" concern is met by the separate component and producer field.

## R-6 — Freshness math (NFR-001)

- **Decision**: `snapshot_timestamp_utc` is the freshness anchor, with `max_age_seconds` 100800 (28 hours). The canary interval is 15 minutes.
- **Rationale**: the worst-case detection is 28 hours plus 15 minutes, which meets NFR-001. The timer uses `Persistent=true`, so a night missed while office4 was off runs at the next boot, and the anchor still catches a long outage.

## R-7 — Host grouping and the interim snapshot

- **Decision**: `restic forget --group-by host` with keep 7/4/6/1, and the hostname left at restic's default.
- **Rationale**: the interim snapshot `dcea691c` was taken with an explicit path list. Under `host,paths` it would sit in its own group forever. Under `--group-by host` it ages out normally (design D3). Moving the repository directory on office2 does not change the snapshots.

## R-8 — Existing rule: the first-run exemption

- **Decision**: `snapshot_count` takes `minimum: 2` with `suppress_until_utc` set to the rollout date plus 2 days, written into the inventory at rollout.
- **Rationale**: the key-ledger contract (line 131) names exactly this case for #913. The interim snapshot means the count is already 1 before the first scheduled run, and 2 after it, so the exemption is likely moot but stays as the documented safe default.

## R-9 — Measured source set (FR-003)

Home is 259 GB. Excluded, measured 2026-12-02:

| Excluded path | Size |
|---|---|
| `~/.cache` | 79 GB |
| `~/models` | 70 GB |
| `~/.local/state/vikunja-*` | 22 GB |
| `~/agent-bus-work` | 16 GB |
| `~/agent-bus-cleanup-*` | 3 GB |
| `~/go/pkg/mod` | about 3.5 GB |
| `~/.npm` | about 2 GB |
| `~/.config/google-chrome` | 5 GB |
| `~/.codex*/visualizations` | 7 GB |
| `~/Downloads` | 2 GB |
| `~/.local/share/Trash` | — |
| pattern excludes (`.venv`, `node_modules`, `__pycache__`, `*.tmp`) | — |

The remainder is about 60 GB read. The interim subset stored 10.6 GiB from 34 GiB read.

## R-10 — Known limitation kept

`office4-backup` owns `repo/`, so a compromised office4 can delete its own backups. Accepted in spec Out of Scope; R-1's alternative is the upgrade path.

## Post-plan review

The post-plan review findings and their dispositions are appended below once the review has run.

### Dispositions (2026-12-02)

Reviewers: **Codex gpt-6.1-sol** (C1–C10) and **paula-patterns on Claude Fable 5.2** (P1–P10). The planner and lead is Claude Opus 5.5, so the review was independent and cross-vendor. Every finding was accepted; none was dropped.

| Finding | Severity | Disposition |
|---|---|---|
| C1 verify before alias exists; sshd activation | BLOCKING | Accepted: quickstart reordered; `sshd -T -C` plus a conditional reload; host-key check |
| C3 integrity failure clears to healthy | BLOCKING | Accepted: sticky `false`; retry after failure |
| P1 office2's `Z`-append and `snapshots .[0]` | BLOCKING | Accepted: true UTC; this run's `backup --json`; offset and two-group fixtures |
| C2 / P8 type spelling | SHOULD / MINOR | Accepted: `systemd_user_timer`; `load_targets` test |
| C4 / P3 uploaded mode | SHOULD | Accepted: `chmod 640`; read as `claude` in the verifier |
| C5 timezone | SHOULD | Folded into P1 |
| C6 check reads no data | SHOULD | Accepted: `--read-data-subset=n/8` rotation |
| C7 failed upload / non-atomic fallback | SHOULD | Accepted: bounded delay documented and tested; no `rm`/`rename` fallback |
| C8 hostname | SHOULD | Accepted: `--host Office4` (verified) |
| C9 / P4 / P5 manifest and sequencing | SHOULD | Accepted: planned→active; verification manifest; spec rev 3 |
| C10 `/mnt/backups` assumption | MINOR | Accepted: spec rev 3; verify item 8 |
| P2 unit-coverage default-deny | SHOULD | Accepted: `non_office2_units` exemption class |
| P6 rebaseline remedy destructive | SHOULD | Accepted: no reset; gap recorded in security-posture |
| P7 unknown pages late | SHOULD | Accepted: outcome-class table; upload on every reachable exit |
| P9 reload, hangs, catch-up | MINOR | Accepted: unit `TimeoutStartSec`, bounded `Restart`, client timeouts |
| P10 null free space; suppress window | MINOR | Accepted: null is unhealthy by design; no suppress window |
