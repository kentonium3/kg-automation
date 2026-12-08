# Tasks: data-mount-guard-01M99713

**Mission**: Hold /data consumers and alert when /data is not mounted (kentonium3/kg-automation#1196)
**Planning base / merge target**: `feat/data-mount-guard` (then PR to `main`)
**Inputs**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

## Subtask Index

| ID | Description | WP | Parallel |
|----|-------------|----|----------|
| T001 | Status record, boot id, atomic status-file write | WP01 | |
| T002 | Decision and bounded retry loop (injected probe, clock, emitter) | WP01 | |
| T003 | Alert construction and emit integration (ledger failure safe, missing topic safe) | WP01 | |
| T004 | `--report` diagnostic (mount, docker, held units from the policy file) | WP01 | |
| T005 | `felix-data-mount-check.service` and `.timer` | WP01 | [P] |
| T006 | Tests for the boot check | WP01 | |
| T007 | `require-data-mount` start-guard script and its tests | WP02 | |
| T008 | `data_mount_policy.json` classification of every repo unit | WP02 | |
| T009 | Add the start guard to the 17 held repo units | WP02 | |
| T010 | Add `ConditionPathIsMountPoint=/data` to the 3 alert emitters | WP02 | [P] |
| T011 | Gateway drop-in `openclaw-gateway.service.d/data-mount.conf` | WP02 | [P] |
| T012 | Ratchet test `test_data_mount_unit_policy.py` | WP02 | |
| T013 | Deploy entrypoint `deploy-data-mount-guard-units.py` (dry-run / apply) | WP03 | |
| T014 | Post-apply verification (loaded guard, emitter condition, timer enabled, check runs healthy) | WP03 | |
| T015 | Manifest `deploys/queued/data-mount-guard-units.yaml` | WP03 | |
| T016 | Tests for the deploy entrypoint | WP03 | |
| T017 | Docker drop-in source `docker-data-mount.conf` | WP04 | [P] |
| T018 | Installer skeleton: args, root, trust checks, tool preflight (reuse #1181) | WP04 | |
| T019 | Private bind of `/`, device-id verification, trap cleanup | WP04 | |
| T020 | Install path: empty-dir check, `chattr +i`, drop-in, daemon-reload, read-backs | WP04 | |
| T021 | Uninstall path (works with `/data` unmounted) and `--dry-run` for both | WP04 | |
| T022 | Installer tests | WP04 | |
| T023 | Runbook: boot-without-/data recovery, live drill, cleanup note (`chattr -i`) | WP05 | |
| T024 | Service inventory JSON + markdown (boot check, docker `/data` dependency, held set) | WP05 | |
| T025 | Backup-and-recovery architecture doc, audited-surfaces note, INDEX and portal | WP05 | |
| T026 | Signal-to-doc-map sweep and validators (`validate_docs.py`, `validate_architecture_data.py`) | WP05 | |

## Phase 1 — Foundation

### WP01 — Boot check and its single alert

**Prompt**: [tasks/WP01-boot-check.md](tasks/WP01-boot-check.md) · **Priority**: P1 · **Depends on**: none · **Requirements**: FR-005, FR-007, NFR-001, NFR-003, NFR-005, C-003

**Goal**: `python3 -m scripts.office2.data_mount_check` decides once per boot whether `/data` is mounted, sends one `critical` alert through the existing felix-alert bus when it is not, retries delivery within a 480 s deadline, and offers a `--report` diagnostic. A user timer fires it 60 s after the user manager starts.

**Independent test**: `pytest tests/office2/test_data_mount_check.py` with an injected mount probe, boot id, clock and emitter.

T001 Status record, boot id, atomic status-file write (WP01)
T002 Decision and bounded retry loop (injected probe, clock, emitter) (WP01)
T003 Alert construction and emit integration (ledger failure safe, missing topic safe) (WP01)
T004 `--report` diagnostic (mount, docker, held units from the policy file) (WP01)
T005 `felix-data-mount-check.service` and `.timer` (WP01)
T006 Tests for the boot check (WP01)

**Sketch**: model and status file → decision loop → alert → report → units → tests (TDD: write each test first).
**Risks**: status file must never land under `/data`; a ledger write failure must not raise; the deadline must bound total latency under 10 min.

### WP04 — Tier-0 installer (write guard + docker hold)

**Prompt**: [tasks/WP04-tier0-installer.md](tasks/WP04-tier0-installer.md) · **Priority**: P1 · **Depends on**: none · **Requirements**: FR-001, FR-002, FR-008, NFR-002, C-001, C-002, C-005

**Goal**: `scripts/system/data-mount-guard/setup-data-mount-guard.sh` lets Kent install, preview and remove the immutable bare-`/data` guard and the docker drop-in. Agents never run it on office2.

**Independent test**: `pytest tests/system/data_mount_guard/`, which exercises the script's functions and its dry-run against a temporary root with stubbed privileged tools, plus `shellcheck`.

T017 Docker drop-in source `docker-data-mount.conf` (WP04)
T018 Installer skeleton: args, root, trust checks, tool preflight (reuse #1181) (WP04)
T019 Private bind of `/`, device-id verification, trap cleanup (WP04)
T020 Install path: empty-dir check, `chattr +i`, drop-in, daemon-reload, read-backs (WP04)
T021 Uninstall path (works with `/data` unmounted) and `--dry-run` for both (WP04)
T022 Installer tests (WP04)

**Parallel**: independent of WP01–WP03; can run concurrently with WP01.
**Risks**: `chattr` on the wrong inode (the mounted disk) — guarded by the device-id check; a leaked bind mount — guarded by the trap.

## Phase 2 — Holds

### WP02 — User-unit hold policy

**Prompt**: [tasks/WP02-unit-hold-policy.md](tasks/WP02-unit-hold-policy.md) · **Priority**: P1 · **Depends on**: WP01 · **Requirements**: FR-003, FR-004, FR-006, NFR-004, C-007

**Goal**: every repo claude user service that touches `/data` carries the `ExecStartPre=` start guard; the three `*-onfailure` emitters carry `ConditionPathIsMountPoint=/data`; the gateway gets a drop-in; a policy file classifies every repo unit and a ratchet test enforces it.

**Independent test**: `pytest tests/office2/test_data_mount_unit_policy.py tests/office2/test_require_data_mount.py`.

T007 `require-data-mount` start-guard script and its tests (WP02)
T008 `data_mount_policy.json` classification of every repo unit (WP02)
T009 Add the start guard to the 17 held repo units (WP02)
T010 Add `ConditionPathIsMountPoint=/data` to the 3 alert emitters (WP02)
T011 Gateway drop-in `openclaw-gateway.service.d/data-mount.conf` (WP02)
T012 Ratchet test `test_data_mount_unit_policy.py` (WP02)

**Depends on WP01** because the policy's exempt set names `felix-data-mount-check.service`, which WP01 creates, and the `--report` diagnostic reads this policy file.
**Risks**: forgetting an emitter pages N times; a guard placed after another `ExecStartPre` that writes `/data` would let that write run first.

## Phase 3 — Delivery

### WP03 — User-scope deploy through the manifest pipeline

**Prompt**: [tasks/WP03-user-scope-deploy.md](tasks/WP03-user-scope-deploy.md) · **Priority**: P2 · **Depends on**: WP01, WP02 · **Requirements**: FR-009, C-004

**Goal**: `scripts/deploy/deploy-data-mount-guard-units.py` installs the changed units, the gateway drop-in and the new timer through `scripts.deploy.lib.userunits`, without bouncing any running service, and verifies the loaded configuration; the queued manifest drives it.

**Independent test**: `pytest tests/deploy/test_deploy_data_mount_guard_units.py tests/deploy/test_unit_install_uses_userunits.py tests/deploy/test_manifest_schema.py`.

T013 Deploy entrypoint `deploy-data-mount-guard-units.py` (dry-run / apply) (WP03)
T014 Post-apply verification (loaded guard, emitter condition, timer enabled, check runs healthy) (WP03)
T015 Manifest `deploys/queued/data-mount-guard-units.yaml` (WP03)
T016 Tests for the deploy entrypoint (WP03)

**Risks**: restarting the gateway would take Felix down — use `action="none"` for it; the deployer installs a change to its own unit — `none` is safe for a oneshot.

## Phase 4 — Records

### WP05 — Recovery runbook and architecture records

**Prompt**: [tasks/WP05-runbook-and-architecture-docs.md](tasks/WP05-runbook-and-architecture-docs.md) · **Priority**: P2 · **Depends on**: WP01, WP02, WP03, WP04 · **Requirements**: FR-010, FR-011, C-006

**Goal**: the operator procedure for a boot without `/data`, the live drill, and the architecture records describe what WP01–WP04 ship.

**Independent test**: `python3 tooling/scripts/validate_docs.py` and `python3 tooling/scripts/validate_architecture_data.py` pass; `pytest tests/docs tests/tooling` (the broken-link gate lives in pytest) passes.

T023 Runbook: boot-without-/data recovery, live drill, cleanup note (`chattr -i`) (WP05)
T024 Service inventory JSON + markdown (boot check, docker `/data` dependency, held set) (WP05)
T025 Backup-and-recovery architecture doc, audited-surfaces note, INDEX and portal (WP05)
T026 Signal-to-doc-map sweep and validators (WP05)

## Dependency graph

```
WP01 ──► WP02 ──► WP03 ──┐
WP04 ────────────────────┼──► WP05
```

MVP: WP01 + WP02 + WP03 give the alert and the holds; WP04 gives the write guard (the safety layer) and is Kent-run.
