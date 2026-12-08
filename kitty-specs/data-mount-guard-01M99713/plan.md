# Implementation Plan: Hold /data consumers and alert when /data is not mounted

**Branch**: `kitty/mission-data-mount-guard-01M99713` → `feat/data-mount-guard` → `main` (PR) | **Date**: 2026-12-07 | **Spec**: [spec.md](spec.md)
**Input**: Mission specification from `kitty-specs/data-mount-guard-01M99713/spec.md` (issue kentonium3/kg-automation#1196)

## Summary

When office2 boots without its `/data` disk, three independent layers make the failure safe, clear and loud:

1. **Write guard (Tier 0).** The bare `/data` directory on the root filesystem is made immutable (`chattr +i`). While the data disk is unmounted, every create under `/data` fails with EPERM, whoever tries: root, Docker's bind-mount auto-create, cron jobs. When the disk is mounted, its own root directory is used and the attribute is invisible.
2. **Holds.**
   - `docker.service` gains `RequiresMountsFor=/data` and `BindsTo=data.mount` through a system drop-in (Tier 0).
   - Each claude user service that touches `/data` gains a start guard: `ExecStartPre=` a tiny script that fails with `held: /data is not mounted` (Tier 3). Assert is not used: on systemd 255 a failed Assert neither marks the unit failed nor fires `OnFailure=` (measured 2026-12-07; see research R8).
   - The three `*-onfailure` alert emitters gain `ConditionPathIsMountPoint=/data`, so they stand down silently when `/data` is the cause.
   - A diagnostic, `python3 -m scripts.office2.data_mount_check --report`, lists the whole held set, including scheduled services that have not ticked yet.
3. **One boot alert (Tier 3).** A new claude user oneshot, `felix-data-mount-check`, fired by a timer 60 s after the user manager starts (`AccuracySec=1s`), checks `/data`. If it is not a mount point, it emits one `critical` alert through the existing felix-alert bus. Delivery is retried within a 480 s deadline, with the mount rechecked before each retry. A per-boot status file on the root fs makes any decision terminal for that boot.

The Tier-0 parts ship as `scripts/system/data-mount-guard/setup-data-mount-guard.sh`, modelled on the #1181 `setup-backup-drive-recovery.sh`: `--dry-run`, `--uninstall`, and checkout trust checks. The Tier-3 parts ship through a `deploys/queued/` manifest.

### Engineering Alignment (recorded, not interviewed)

Planning questions were minimised under Kent's "autonomous run protocol" instruction (see the spec's Intent Summary). The choices below are the defaults taken; each is reversible and is listed in research.md with alternatives.
- The write guard is the safety layer; the holds are the clarity layer. Neither depends on the other.
- Held services use a failing `ExecStartPre` guard, so they appear in `systemctl --failed` and the reason names `/data`. Neither Assert (silent on systemd 255) nor Condition (silent) is used for them. Condition is used only for the alert emitters, where silence is intended.
- The OpenClaw gateway is held (C-007). Its agent workspaces live under `/data/services/openclaw`.
- The claude crontab is **not** edited. Its three repo-code jobs are covered by the write guard, so they fail with EPERM instead of writing to the wrong disk.

## Technical Context

**Language/Version**: Python 3.12 (office2 system `python3`; boot check and deploy entrypoint), POSIX sh (start-guard script), Bash 5 (Tier-0 installer), systemd 255 unit syntax (Ubuntu 24.04)
**Primary Dependencies**: stdlib only; existing in-repo `scripts.common.alert_bus` (emit API) and `scripts.deploy.lib.userunits` (install primitives). No new packages.
**Storage**: per-boot status file `~claude/.local/state/felix/data-mount-check/last.json` (root fs, never under `/data`)
**Testing**: pytest (`make test`), with fixtures that inject the mount probe, boot id, clock and emitter. Unit-file policy tests parse every repo user unit. The installer is tested by running it in `--dry-run` and unit-function modes against a temporary root, in the style of `tests/system/backup_drive_recovery/`. shellcheck runs in CI.
**Target Platform**: office2, Ubuntu 24.04 LTS (systemd 255, ext4 `/data` on sda1, no `nofail`)
**Project Type**: single project (kg-automation)
**Performance Goals**: alert within 10 min of user-manager start (NFR-001); zero healthy-boot cost (NFR-004)
**Constraints**: Tier 0 executed only by Kent (C-001); fstab untouched (C-002); existing alert topic only (C-003); user units through the manifest pipeline (C-004); installer refuses the agent checkout (C-005)
**Scale/Scope**: 1 system drop-in, 1 file attribute, 17 repo user services + 1 gateway drop-in held, 3 alert emitters conditioned, 1 new service + timer, 1 installer, 1 deploy entrypoint + manifest, docs

## Charter Check

- **Change-Risk Taxonomy:** mixed Tier 0 and Tier 3. Tier 0 is generated only (installer plus runbook); Tier 3 rides the manifest pipeline. ✅
- **Rebaseline obligation:** systemd user units are an audited surface. The pipeline deploy rebaselines automatically, and the manifest declares `expected_baselines` for the drop-in and unit files it installs. The Tier-0 install is out of band, so it needs a manual archive-then-reset (runbook step). ✅
- **Deployment constraints:** a manifest for the user-scope deploy. Root-run content is never installed from `/home/claude/kg-automation`. ✅
- **Testing standards / quality gates:** `make test`, `validate_docs.py` and `validate_architecture_data.py` must pass; the new code gets red-then-green tests. ✅
- **Design principles:** deterministic work only (mount probe, dedupe, emit); no LLM step (Directive 6). Guardrail preference: one immutable-attribute guard instead of per-writer checks. ✅
- No violations, so Complexity Tracking is empty.

## Project Structure

### Documentation (this mission)

```
kitty-specs/data-mount-guard-01M99713/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── boot-check.md
│   ├── unit-policy.md
│   └── setup-installer.md
└── tasks/            (created by /spec-kitty.tasks)
```

### Source Code (repository root)

```
scripts/office2/data_mount_check.py            # boot check + --report diagnostic (new)
scripts/office2/require-data-mount             # ExecStartPre start guard (new, POSIX sh)
scripts/office2/felix-data-mount-check.service # (new) oneshot
scripts/office2/felix-data-mount-check.timer   # (new) OnStartupSec=60s, AccuracySec=1s
scripts/office2/data_mount_policy.json         # (new) hold / exempt classification of every claude user unit
scripts/office2/*.service, scripts/deploy/felix-deployer/felix-deployer.service,
scripts/openclaw/deploy/agent-*-sync.service, scripts/sync/systemd/felix-vikunja-sync.service
                                               # + ExecStartPre=…/require-data-mount (held) or ConditionPathIsMountPoint=/data (emitters)
scripts/openclaw/openclaw-gateway.service.d/data-mount.conf  # (new) drop-in for the gateway; sits beside pythonpath.conf, matched by the audited-surface pattern scripts/openclaw/*.service.d/*.conf (path corrected at /spec-kitty.tasks, 2026-12-07)
scripts/deploy/deploy-data-mount-guard-units.py    # (new) deploy entrypoint, uses scripts.deploy.lib.userunits
deploys/queued/data-mount-guard-units.yaml         # (new) manifest
scripts/system/data-mount-guard/setup-data-mount-guard.sh  # (new) Tier-0 installer
scripts/system/data-mount-guard/docker-data-mount.conf     # (new) docker.service drop-in source
tests/office2/test_data_mount_check.py
tests/office2/test_data_mount_unit_policy.py
tests/system/data_mount_guard/test_setup_data_mount_guard.py
tests/deploy/test_deploy_data_mount_guard_units.py
docs/runbooks/office2-os-maintenance.md (or a new data-mount runbook section), docs/design/architecture/backup-and-recovery.md,
docs/design/architecture/data/service-inventory.json (+ .md), audited-surfaces.json, docs/INDEX.md
```

**Structure Decision**: single project. New code sits next to its domain (`scripts/office2/` for the user-side check, `scripts/system/` for root-installed content, as #1181 did), following helper-script conventions §9. It is a domain-co-located helper, not a shared library; there is only one caller.

## Complexity Tracking

None.

## Implementation Concern Map

### IC-01 — Boot check and its alert

- **Purpose**: detect "not mounted after boot" and send exactly one alert per boot through the existing bus (FR-005, FR-004, FR-007, NFR-001, NFR-003).
- **Relevant requirements**: FR-005, FR-007, NFR-001, NFR-003, NFR-005, C-003
- **Affected surfaces**: `scripts/office2/data_mount_check.py`, `felix-data-mount-check.{service,timer}`, `tests/office2/test_data_mount_check.py`
- **Sequencing/depends-on**: none
- **Risks**: the network may not be up at 60 s, so delivery retries are bounded by a 480 s deadline. Recheck the mount before each retry. A delivered-but-unconfirmed attempt can duplicate a page; that is accepted (NFR-003). Dedupe is keyed on `/proc/sys/kernel/random/boot_id`. The alert-bus ledger write lands under `/data` and fails safely; it must not raise. The status file must be on the root fs. A missing topic must not crash the check.

### IC-02 — User-unit hold policy

- **Purpose**: every claude user unit that touches `/data` is held with a reason naming `/data`; alert emitters stand down; every repo user unit is classified, so a future unit cannot be silently missed (FR-003, FR-004, FR-006).
- **Relevant requirements**: FR-003, FR-004, FR-006, FR-007, C-007
- **Affected surfaces**: the 17 repo user `.service` files listed in research.md R3, the 3 `*-onfailure.service` files, the gateway drop-in, `scripts/office2/data_mount_policy.json`, `tests/office2/test_data_mount_unit_policy.py`
- **Sequencing/depends-on**: IC-01 (the boot check is in the exempt set)
- **Risks**: a failing `ExecStartPre` puts the unit in `failed` and fires `OnFailure=`, so the emitters must carry the Condition or they page N times. The gateway (`Restart=always`, `RestartSec=10`) loops every 10 s while held and recovers by itself once `/data` is mounted. The crash-loop canary stage will then see its `NRestarts` jump once; document this, or make the canary ignore restarts accrued while held. System units under the repo (vikunja, transcribe, backup-drive-recover, office4 units) are excluded by classification, not by path accident.

### IC-03 — User-scope deploy

- **Purpose**: deliver IC-01 and IC-02 to office2 through the manifest pipeline with a dry run, recorded installs and the rebaseline declaration (FR-009, C-004).
- **Relevant requirements**: FR-009, C-004
- **Affected surfaces**: `scripts/deploy/deploy-data-mount-guard-units.py`, `deploys/queued/data-mount-guard-units.yaml`, `tests/deploy/test_deploy_data_mount_guard_units.py`
- **Sequencing/depends-on**: IC-01, IC-02
- **Risks**: the deployer installs a change to its own unit. Use `action="none"` for service units (oneshots take the new definition at the next timer start), `restart` only for the new timer, and `enable-now` for the new timer. Do not restart the gateway: the drop-in takes effect at the next start. Including it in `daemon-reload` is enough; dropping the restart avoids a Felix outage. Declare `expected_baselines` for unit files changed in this commit range if the observe range will not see them.

### IC-04 — Tier-0 installer

- **Purpose**: let Kent apply and remove the write guard and the docker hold safely (FR-001, FR-002, FR-008, C-001, C-005).
- **Relevant requirements**: FR-001, FR-002, FR-008, C-001, C-002, C-005
- **Affected surfaces**: `scripts/system/data-mount-guard/setup-data-mount-guard.sh`, `docker-data-mount.conf`, `tests/system/data_mount_guard/`
- **Sequencing/depends-on**: none (independent of IC-01..03; either order works)
- **Risks**: uninstall must work while `/data` is unmounted (the outage case). The underlying directory is reachable only through a private bind mount of `/`. The installer must verify the bind target is the root-fs directory (device id equals `/`), not the mounted data disk, before `chattr`. It refuses if the underlying dir is not empty. It always unmounts the bind (trap). It needs `/data` mounted at install time. It reuses #1181's trust checks (owner, group/other write, ACLs, ancestors, symlinks). `daemon-reload` only; no docker restart.

### IC-05 — Recovery runbook and architecture records

- **Purpose**: the operator recovery procedure and the architecture records match the host (FR-010, FR-011).
- **Relevant requirements**: FR-010, FR-011
- **Affected surfaces**: `docs/runbooks/office2-os-maintenance.md` (or a new section in backup-and-recovery), `docs/design/architecture/data/service-inventory.json` + `.md`, `audited-surfaces.json`, `docs/INDEX.md`, `docs/design/architecture/backup-and-recovery.md`
- **Sequencing/depends-on**: IC-01..IC-04 (documents what they ship)
- **Risks**: the architecture validator is a blocking gate; the inventory's `updated_by` chain must be extended, not rewritten. The 2026-12-07 cleanup procedure (bind mount, `rm`) must note that `chattr -i` is needed first once the guard is installed.
