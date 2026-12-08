---
work_package_id: WP01
title: Boot check and its single alert
dependencies: []
requirement_refs:
- FR-005
- FR-007
- NFR-001
- NFR-003
- NFR-005
- C-003
- SC-002
- SC-003
planning_base_branch: feat/data-mount-guard
merge_target_branch: feat/data-mount-guard
branch_strategy: Planning artifacts for this mission were generated on feat/data-mount-guard. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/data-mount-guard unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-data-mount-guard-01M99713
base_commit: 84a157a062b3778d3c2caadd51934b6121edf53e
created_at: '2026-12-07T23:22:51.198772+00:00'
subtasks:
- T001
- T002
- T003
- T004
- T005
- T006
phase: Phase 1 - Foundation
agent: claude
history: []
agent_profile: python-pedro
authoritative_surface: scripts/office2/
create_intent:
- scripts/office2/data_mount_check.py
- scripts/office2/felix-data-mount-check.service
- scripts/office2/felix-data-mount-check.timer
- tests/office2/test_data_mount_check.py
execution_mode: code_change
owned_files:
- scripts/office2/data_mount_check.py
- scripts/office2/felix-data-mount-check.service
- scripts/office2/felix-data-mount-check.timer
- tests/office2/test_data_mount_check.py
role: implementer
tags: []
tracker_refs: []
---

# Work Package Prompt: WP01 — Boot check and its single alert

## ⚡ Do This First: Load Agent Profile

Before reading anything else, load your assigned agent profile via the `/spk-charter-profile-load`
skill (profile named in this file's `agent_profile` frontmatter: `python-pedro`). Adopt its
identity, governance scope and boundaries for the whole work package.

## Branch Strategy

- **Planning/base branch**: `feat/data-mount-guard`
- **Final merge target**: `feat/data-mount-guard`
- Execution worktrees are allocated per computed lane from `lanes.json`; `/spec-kitty.implement`
  populates the actual worktree and base branch. Never pick a base branch yourself.
- Implement command: `spec-kitty agent action implement WP01 --agent <name> --mission data-mount-guard-01M99713`
- If human instructions contradict these fields, stop and resolve the landing branch.

## Objective

Build the boot check: a Python module, run once per boot by a claude user timer, that decides
whether `/data` is a mount point and, if it is not, sends **one** `critical` alert to Kent's phone
through the existing felix-alert bus. It also offers a read-only `--report` diagnostic that names
`/data` as the common cause and lists every held service.

Read before coding (all in `kitty-specs/data-mount-guard-01M99713/`):
- `contracts/boot-check.md` — **the authoritative CLI and behaviour contract. Follow it exactly.**
- `data-model.md` — `BootCheckStatus` fields and invariants; `Alert` field values; `UnitPolicy` shape (for `--report`).
- `research.md` R5 (alert path without `/data`) and R8 rows 3, 4, 7.
- `spec.md` FR-005, FR-007, NFR-001, NFR-003, US3.

## Context you need

- **Why**: on 2026-12-07 office2 booted to multi-user with `/data` unmounted (its fsck was killed).
  Nothing noticed. This check is the only thing that will tell Kent.
- **Alert bus API** (existing, do not change it): `scripts/common/alert_bus/__init__.py` exposes
  `emit(alert: Alert) -> AlertResult`. `Alert(source, severity, title, description, action=None,
  details={})`, `Severity` enum in `scripts/common/alert_bus/model.py` (`info < warn < error <
  critical`). `AlertResult(ok: bool, reason: str | None, topic_configured: bool)`. `emit` delivers
  then records to the ledger at `/data/services/alert-bus/ledger` as a **best-effort** side effect
  that never changes the result. Read `__init__.py`, `delivery.py` and `ledger.py` to confirm that a
  ledger write under an unwritable `/data` cannot raise out of `emit`. If you find it can, catch it
  in this module and record it; do **not** modify the alert bus in this WP (it is outside
  `owned_files`) — report it in the handoff note instead.
- **Topic**: delivered via `FELIX_ALERT_NTFY_TOPIC` from `EnvironmentFile=-/home/claude/.config/felix/alert-bus/env`
  (root fs). A missing topic returns `ok=False, reason="NTFY_MISSING_TOPIC", topic_configured=False`.
- **Module invocation convention**: helpers that import `scripts.common.*` are run as
  `python3 -m scripts.office2.data_mount_check` with `WorkingDirectory=/home/claude/kg-automation`
  and `PYTHONPATH=/home/claude/kg-automation` (see `scripts/office2/felix-canary.service`).
- **office2 is python3-only**; use `/usr/bin/python3` in units. Stdlib only.
- **Engineering principles** (`docs/design/engineering-principles.md`): checks distinguish
  verified-false from could-not-check; never operate on `$HOME` without setting it explicitly
  (units set `Environment=HOME=/home/claude`); atomic state writes.

## Subtasks

### T001 — Status record, boot id, atomic status-file write

**Purpose**: the per-boot record that makes a decision terminal and dedupes the page.

**Steps**:
1. In `scripts/office2/data_mount_check.py` define a frozen-ish dataclass `BootCheckStatus` with
   exactly the fields in `data-model.md` (`schema_version=1`, `boot_id`, `checked_at_utc`,
   `mounted`, `source`, `alerted`, `attempts`, `last_reason`, `recovered`, `decided`).
   `to_json()` / `from_json()` round-trip. Unknown or malformed files read as "no record"
   (log the reason to stderr; do not crash).
2. `read_boot_id(path=Path("/proc/sys/kernel/random/boot_id")) -> str` (strip whitespace).
3. `write_status(path, status)`: create parent dirs (`mode=0o700`), write to a temp file in the
   same directory, `os.replace`. **Refuse** (raise a clear error, caught at top level and reported)
   if the resolved status path is under the mountpoint being checked — the status file must never
   land under `/data` (data-model invariant).
4. Default status path: `Path.home() / ".local/state/felix/data-mount-check/last.json"` — resolved
   at call time from `HOME`, which the unit sets explicitly.

**Validation**: round-trip test; malformed-file test; refusal test for a status path under a fake
mountpoint; temp-file left behind on failure is cleaned.

### T002 — Decision and bounded retry loop

**Purpose**: the behaviour in `contracts/boot-check.md` steps 1–4, fully injectable.

**Steps**:
1. A pure-ish `run_check(*, mountpoint, status_path, deadline_s=480, retry_interval_s=45,
   attempt_timeout_s=15, ignore_boot_record=False, dry_run=False, is_mount=..., mount_source=...,
   boot_id=..., now=..., monotonic=..., sleep=..., emit=...) -> tuple[BootCheckStatus, int]`
   returning the final status and the exit code.
2. Mount probe default: `os.path.ismount(mountpoint)`. Source default: `findmnt -n -o SOURCE
   --mountpoint <mp>` via `subprocess.run(..., timeout=5)`; on any failure return `None`
   (source is informational only).
3. Flow:
   - Existing record with same `boot_id` and `decided: true` → return it, exit 0, **no probe, no
     emit** (unless `ignore_boot_record`). This is what stops a deliberate unmount later in the
     boot from being reported as a boot failure.
   - Mounted → record `mounted=True, decided=True, attempts=0, alerted=False`, exit 0.
   - Not mounted → attempt loop. Before **each retry** (not the first attempt) re-probe: if now
     mounted, record `mounted=True, recovered=True, decided=True`, exit 0. Each attempt calls
     `emit`, increments `attempts`, stores `last_reason`, writes the status (not `decided` yet).
     On `result.ok` → `alerted=True, decided=True`, exit 0.
   - Retry only while `monotonic() - start + retry_interval_s + attempt_timeout_s <= deadline_s`
     (remaining-budget bounding; R8 row 4). When exhausted → `decided=True, alerted=False`,
     exit 1 (the unit then shows in `systemctl --user --failed`).
4. `dry_run`: decide and print what would happen; **never emit and never write**.
5. The `attempt_timeout_s` bound: the alert bus's curl already has a timeout — confirm the value
   in `delivery.py`; if it exceeds 15 s, enforce the bound by running `emit` in a worker thread
   with `join(timeout)` and treating a timeout as `ok=False, reason="ATTEMPT_TIMEOUT"` (a
   possible-duplicate case, accepted by NFR-003). Document which you did.

**Validation** (fake clock, fake sleep, scripted emitter):
- mounted → no emit, exit 0, record decided.
- not mounted, first emit ok → exactly 1 emit, exit 0.
- not mounted, emits fail 3× then ok → 4 emits, `attempts=4`, exit 0.
- not mounted, always fail → attempts bounded by deadline (with defaults: attempts at t≈0, 45,
  90 … the last start ≤ 480−15), exit 1, `decided=True`.
- slow failures (each emit advances the fake clock by 15 s) then late success → total elapsed
  ≤ 480 + 15 s (NFR-001 arithmetic: 60 s timer + 495 s < 600 s).
- remount between attempts → stop, `recovered=True`, no further emit.
- second run in same boot after any decision → zero emits.
- new boot id → runs again (repeated failing boots each get one alert).
- `ignore_boot_record=True` → runs even with a decided record.

### T003 — Alert construction and emit integration

**Purpose**: the single page Kent gets.

**Steps**:
1. Build the `Alert` exactly per `data-model.md`: `source="office2/data-mount-check"`,
   `severity=Severity.CRITICAL`, `title="office2: /data not mounted after boot"`, description
   stating dependent services are held and the disk-check log is the place to look, `action`
   naming, in order: `python3 -m scripts.office2.data_mount_check --report` (run as claude from
   `~/kg-automation`), `sudo journalctl -b -u 'systemd-fsck@*'`, and the runbook
   `docs/runbooks/office2-os-maintenance.md` (WP05 writes the section; reference the file, not an
   anchor). `details={"boot_id": ..., "checked_at_utc": ...}`.
2. Default emitter: `scripts.common.alert_bus.emit`. Wrap the call so **any** exception becomes
   `AlertResult(ok=False, reason="EMIT_EXCEPTION:<type>")` — the check must never crash on the
   bus (FR-004 / spec edge case "No alert topic configured").
3. A missing topic (`topic_configured=False`) is still "not delivered": it is retried until the
   deadline like any failure (the env file might be restored), and the final status keeps
   `last_reason="NTFY_MISSING_TOPIC"` so `systemctl --user status` and the status file say why.

**Validation**: alert fields asserted exactly; exception-raising emitter → no crash, counted as a
failed attempt; missing-topic result → exit 1 after the deadline with that reason recorded.

### T004 — `--report` diagnostic

**Purpose**: SC-003 / US2 — one command shows `/data` as the common cause and lists every held
service, **including scheduled services that have not ticked yet** (R8 row 2).

**Steps**:
1. `--report` prints one JSON object to stdout and exits 0 (never emits, never writes):
   - `mountpoint`, `mounted`, `source`;
   - `docker`: `systemctl show docker.service -p ActiveState -p SubState -p Result -p BindsTo
     -p RequiresMountsFor` (system scope; readable without sudo) parsed to a dict, plus
     `guarded: true|false` = `/data` appears in `RequiresMountsFor` or `data.mount` in `BindsTo`;
   - `held`: for each unit in the policy file's `hold` list **and** each key of its `dropins`
     object: `systemctl --user show <unit> -p ActiveState -p SubState -p Result -p
     ExecMainStatus -p NRestarts` parsed, plus `held_by_data: true` (the policy says so, whether
     or not it has tried to start);
   - `status_file`: the current `BootCheckStatus` if present;
   - `summary`: one human sentence, e.g. `"/data is NOT mounted: docker and 18 claude services are held; see docs/runbooks/office2-os-maintenance.md"`.
2. Policy path: default `Path(__file__).with_name("data_mount_policy.json")` (WP02 creates it),
   overridable with `--policy PATH`. If the file is missing or malformed, report
   `"policy": "unavailable: <reason>"` and still print the mount and docker state (could-not-check
   is distinct from verified-false).
3. Inject the `systemctl` runner (`run(argv) -> (rc, out, err)`) for tests; parse `key=value`
   lines yourself (or import `parse_show` from `scripts.deploy.lib.userunits` — your call; a local
   10-line parser avoids importing deploy code into a runtime check, which is preferable).

**Validation**: fixture policy with 2 held units + 1 drop-in; fake runner; assert the JSON shape,
the `guarded` flag both ways, missing-policy degradation, and that `--report` never calls `emit`
and never writes the status file.

### T005 — `felix-data-mount-check.service` and `.timer`  [P]

**Steps**:
1. `scripts/office2/felix-data-mount-check.service`:
   ```ini
   [Unit]
   Description=felix /data mount check — one critical alert per boot when /data is not mounted (#1196)
   # No /data directives: this unit IS the alert (data_mount_policy.json "exempt").
   # No OnFailure=: a failed run (retries exhausted) shows in `systemctl --user --failed`.

   [Service]
   Type=oneshot
   ExecStart=/usr/bin/python3 -m scripts.office2.data_mount_check
   Environment=HOME=/home/claude
   Environment=PYTHONPATH=/home/claude/kg-automation
   WorkingDirectory=/home/claude/kg-automation
   EnvironmentFile=-/home/claude/.config/felix/alert-bus/env
   TimeoutStartSec=600
   ```
   Comment the `EnvironmentFile` line the way `felix-canary.service` does.
2. `scripts/office2/felix-data-mount-check.timer`:
   ```ini
   [Unit]
   Description=Run the /data mount check 60 s after the claude user manager starts (#1196)

   [Timer]
   OnStartupSec=60s
   AccuracySec=1s

   [Install]
   WantedBy=timers.target
   ```
   **No** `Persistent=`, **no** `OnCalendar=` (contract). `OnStartupSec` is relative to the user
   manager start, which is after `local-fs.target` on every boot (research R3 race check).
3. Confirm with `systemd-analyze verify --user` if available on your machine (office4 has systemd
   255); otherwise a parse test is enough.

**Validation**: a test parses both files (configparser with `strict=False`, or a tiny parser) and
asserts the directives above, and asserts the service has **no** `ExecStartPre=`,
`ConditionPathIsMountPoint=`, `RequiresMountsFor=` or `OnFailure=`.

### T006 — Tests

All in `tests/office2/test_data_mount_check.py` (create it; `tests/office2/__init__.py` exists).
Write each test **before** the code it covers and watch it fail first (NFR-005). Use `tmp_path`
for the status file and a temp dir as a fake mountpoint; inject `is_mount`. Cover every validation
bullet above. Add a CLI test that runs `python3 -m scripts.office2.data_mount_check --dry-run
--mountpoint <tmp> --status-file <tmp>/s.json` as a subprocess from the repo root and asserts one
JSON line on stdout and no file written.

## Definition of Done

- [ ] `make test` passes; the new test file passes on its own.
- [ ] Every behaviour in `contracts/boot-check.md` has a test; the "Never" list has a test each.
- [ ] Diff-scoped lint: `ruff check` on changed `.py` files exits 0 (if ruff is configured; else
      `python3 -m pyflakes`). Paste command + exit code in the handoff note.
- [ ] Integration: the service's `ExecStart` module path resolves (`python3 -m
      scripts.office2.data_mount_check --help` from the repo root exits 0).
- [ ] No file outside `owned_files` changed. No change to `scripts/common/alert_bus/`.

## Risks / reviewer guidance

- Reviewer: verify the deadline arithmetic, not just that a deadline exists. Total worst case
  from user-manager start must be < 600 s.
- Verify `decided` is terminal for every branch (mounted, alerted, recovered, exhausted).
- Verify `--dry-run` and `--report` write nothing (assert the status path does not exist after).
- Verify the status path refusal under the mountpoint.
- A same-model review is a degraded check; record reviewer model in the review note.
