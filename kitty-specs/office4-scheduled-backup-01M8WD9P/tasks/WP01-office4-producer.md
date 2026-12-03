---
work_package_id: WP01
title: office4 producer — backup script, record, units
dependencies: []
requirement_refs:
- FR-001
- FR-003
- FR-004
- FR-005
- FR-006
- FR-012
- NFR-002
- NFR-003
- NFR-005
- C-001
- C-002a
- C-005
- C-006
planning_base_branch: feat/office4-scheduled-backup
merge_target_branch: feat/office4-scheduled-backup
branch_strategy: Planning artifacts for this mission were generated on feat/office4-scheduled-backup. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/office4-scheduled-backup unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-office4-scheduled-backup-01M8WD9P
base_commit: 413094eb7c57a1273feb56459defe1b06370b264
created_at: '2026-12-02T22:39:59.256744+00:00'
subtasks:
- T001
- T002
- T003
- T004
- T005
- T006
phase: Foundation
history:
- at: '2026-12-02T22:40:00Z'
  actor: claude-code
  action: Prompt generated via spec-kitty-tasks
agent_profile: python-pedro
authoritative_surface: scripts/office4/backup/
create_intent:
- scripts/office4/backup/office4-backup.sh
- scripts/office4/backup/excludes.txt
- scripts/office4/backup/office4-backup.service
- scripts/office4/backup/office4-backup.timer
- tests/office4/__init__.py
- tests/office4/backup/__init__.py
- tests/office4/backup/conftest.py
- tests/office4/backup/test_producer_paths.py
- tests/office4/backup/test_producer_record.py
execution_mode: code_change
owned_files:
- scripts/office4/backup/office4-backup.sh
- scripts/office4/backup/excludes.txt
- scripts/office4/backup/office4-backup.service
- scripts/office4/backup/office4-backup.timer
- tests/office4/__init__.py
- tests/office4/backup/__init__.py
- tests/office4/backup/conftest.py
- tests/office4/backup/test_producer_paths.py
- tests/office4/backup/test_producer_record.py
- tests/deploy/test_audited_surface_unit_coverage.py
- docs/design/architecture/data/audited-surfaces.json
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

## ⚡ Do This First: Load Agent Profile

Use the /spk-charter-profile-load skill to load the frontmatter profile (`python-pedro`) before parsing the rest of this prompt. Load charter context for implement. Respect user/global rules and work only in the workflow-generated lane workspace.

## Objectives & Success Criteria

Build the office4 backup **producer**: one bash script that, run nightly as kgale with no sudo:
- backs up `/home/kgale` (minus `excludes.txt`) with restic over SFTP to `sftp:office2-backup:/repo`;
- applies retention;
- runs a rotating integrity check;
- writes a ledger-shaped JSON record on **every** exit;
- uploads that record to `/state/last-backup.json` on office2, atomically and readably.

It also ships the systemd user units that run it, and the unit-coverage exemption those units need.

**Authoritative design**: `kitty-specs/office4-scheduled-backup-01M8WD9P/contracts/office4-backup-contract.md` rev 2, §1, §2 and §6, and `data-model.md` rev 2 (the record table is the exact key set). Where this prompt and the contract disagree, the contract wins; report the conflict.

Done when:
- every subtask's tests are written red first and then pass;
- `python3 -m pytest tests/office4/backup tests/deploy/test_audited_surface_unit_coverage.py -q` is green;
- `make test` is green (`TMPDIR=/dev/shm`);
- diff-scoped `uvx ruff check` is clean;
- `bash -n` and `shellcheck` (if installed) are clean on the script.

## Context

- **Pattern to follow, not copy blindly:** `scripts/office2/restic-backup.sh`, which carries the office2 producer's EXIT trap, 127 sentinels, atomic `.tmp`+`mv`, the carry-forward guards for `last_integrity_check_utc` (64 KB cap, `timeout 5 jq`, format check), and its test harness `tests/office2/restic_backup/test_pointer_emission.py` / `test_ledger_reconciliation.py` (fake commands on PATH, env-redirected paths). **Two of its derivations are office2-only and MUST NOT be copied** (post-plan blocking finding P1):
  1. Its timestamp jq strips fractions and appends `Z`. office4 is America/New_York, so restic times carry `-05:00`/`-04:00`. Convert to **true UTC** (`date -u -d "<restic time>" +%Y-%m-%dT%H:%M:%SZ`).
  2. It selects `restic snapshots --latest 1 --json | .[0]`, which is per host+paths group. The office4 repository already holds the interim snapshot `dcea691c` (host `Office4`, a different path set), so `.[0]` can be that old snapshot. Take `snapshot_id`, `files_processed` (`files_new + files_changed + files_unmodified`) and the snapshot time from **this run's** `backup --json` final `summary` message (restic 0.16.4 emits `message_type: "summary"` with `snapshot_id`; get the time from `restic snapshots --json <snapshot_id>`).
- office4 is an **unmanaged peer** (ADR-0008): no sudo, no deploy manifest. The script must never call the alert bus. The observer is office2's canary (WP02).
- **Secrets (C-005):** never print the password, the key, or the environment. Never `set -x`.

## Subtasks

### T001 — `excludes.txt` and path safety (FR-003, FR-004)

Create `scripts/office4/backup/excludes.txt` (restic exclude-file syntax; absolute paths are under `/home/kgale`):
```
/home/kgale/.cache
/home/kgale/models
/home/kgale/.local/state/vikunja-*
/home/kgale/agent-bus-work
/home/kgale/agent-bus-cleanup-*
/home/kgale/go/pkg/mod
/home/kgale/.npm
/home/kgale/.config/google-chrome
/home/kgale/.codex/visualizations
/home/kgale/.codex-work/visualizations
/home/kgale/Downloads
/home/kgale/.local/share/Trash
.venv
node_modules
__pycache__
*.tmp
```
Test `tests/office4/backup/test_producer_paths.py`:
- the password file `/etc/restic/office4-password` and the repository (remote) are not under the source root `/home/kgale`;
- the script's source root is exactly `/home/kgale` (parse the script's `SOURCE_ROOT` variable, or run it under the harness and capture the restic argv);
- the exclude list does **not** exclude `.claude`, `.codex` (as a whole), `repos`, `.ssh`, `.config/secrets` or `agent-notes`. This is the paired positive control: a do-nothing exclude list must fail it if it over-excludes.

### T002 — Producer core (contract §1 P1–P4, P9, P10)

`scripts/office4/backup/office4-backup.sh` (bash, `set -uo pipefail`, no `-e` across the trap logic). Every path comes from an environment variable with the contract default:
- `RESTIC_REPOSITORY`, `RESTIC_PASSWORD_FILE`;
- `OFFICE4_BACKUP_STATE_DIR` (default `$HOME/.local/state/office4-backup`);
- `OFFICE4_BACKUP_EXCLUDES` (default: the script's sibling `excludes.txt`);
- `OFFICE4_BACKUP_SFTP_HOST` (default `office2-backup`);
- `OFFICE4_BACKUP_SOURCE` (default `/home/kgale`).

Order:
1. Initialise every record variable. Exit codes start at `127`; measurements start `null`; `failure_reason` starts `unclassified`.
2. Install `trap write_and_upload_record EXIT` immediately.
3. **Preflight:**
   - password file readable, else `failure_reason=password_unreadable`, exit 2;
   - repository reachable (`restic cat config` with a bounded `timeout 120`); classify unreachable SFTP as `repo_unreachable` and a wrong password or corrupt repository as `repo_inaccessible`, then exit 2.
4. `restic unlock` (stale locks only; **never** `--remove-all`). A failure here is logged, not fatal.
5. `restic backup "$SOURCE" --host Office4 --exclude-file "$EXCLUDES" --one-file-system --exclude-caches --json`. Capture rc into `restic_exit_code`, and parse the `summary` line. rc not in {0, 3} → `failure_reason=backup_failed`.
6. Snapshot time comes from `restic snapshots --json <id>`, converted to true UTC. A conversion failure leaves `snapshot_timestamp_utc` null (unhealthy downstream; never fake a time).
7. On success, set `failure_reason` to JSON `null`.
8. Exit codes (P10): exit 0 only when `restic_exit_code` is in {0, 3} **and** `prune_exit_code` is 0; otherwise exit 1, or 2 for a preflight failure.

### T003 — Retention and integrity (P6, P7)

- `restic forget --host Office4 --group-by host --keep-daily 7 --keep-weekly 4 --keep-monthly 6 --keep-yearly 1 --prune` sets `prune_exit_code`. Run it only after a backup that produced a snapshot. Otherwise it stays 127.
- **Integrity:**
  - Read the previous local record (same guards as office2: size cap, `timeout 5 jq`, ISO format check).
  - Run `restic check --read-data-subset="${n}/8"` when any of these hold:
    - weekday is Sunday (`date +%u` = 7);
    - the carried `last_integrity_check_utc` is absent, invalid or older than 7 days;
    - the previous record's `integrity_check_passed` is `false`.
  - `n = (10#$(date +%V) % 8) + 1`.
  - Pass: `integrity_check_passed=true`, `last_integrity_check_utc=now`.
  - Fail: `false`; the timestamp is unchanged (carried).
  - **Not run:** carry the previous `integrity_check_passed` **as is**. If it was `false` it stays `false` (sticky); `null` only when no previous value exists.
  - `integrity_check_run` records whether it ran.

### T004 — Measurements, record, upload (P8, §2)

- `snapshot_count`: `restic snapshots --host Office4 --json | jq length` (all path groups). `null` on failure.
- `repo_size_bytes`: `restic stats --mode raw-data --json | .total_size`. `null` on failure.
- `repo_fs_free_bytes`: run `sftp -b - "$SFTP_HOST"` with `df /repo`. Parse the available column, which OpenSSH prints in 1 KiB blocks, so ×1024. Confirm the units against `sftp`'s `df` output format and document the parse in a comment. `null` on failure.
- `source_roots_present`: `true` iff the snapshot's `paths` contains `$SOURCE`.
- `producer: "office4-restic-backup"`, `schema_version: 1`, `script_finished_at_utc` (UTC now).
- **Record write:** `write_and_upload_record` builds the JSON with `jq -n` (typed: ints as numbers, null as null). It writes `$STATE_DIR/last-backup.json.tmp`, `chmod 0640`, then `mv -f`. The **exact key set** is the data-model table: 17 keys including `upload_ok`. Make it static (one `jq -n` with every key), so the key set cannot vary by path.
- **Upload:** a `sftp -b` batch of `put <local> /state/last-backup.json.tmp`, then `chmod 640 /state/last-backup.json.tmp`, then `rename /state/last-backup.json.tmp /state/last-backup.json`. **No `rm` fallback.** On sftp failure set `upload_ok=false` and rewrite the local record. The uploaded copy carries `upload_ok: true` by construction; that is fine, because it reports the run that uploaded it. Upload on **every** exit, including preflight failures, so a reachable office2 sees the 127 record.

### T005 — Units and the unit-coverage exemption (P2, P9)

- `office4-backup.service`:
  - `[Unit] Description=…`, `Wants=network-online.target`, `After=network-online.target`, `StartLimitIntervalSec=6h`, `StartLimitBurst=3`;
  - `[Service] Type=oneshot`, `Environment=HOME=/home/kgale` plus the contract's env defaults, `ExecStart=/home/kgale/.local/lib/office4-backup/office4-backup.sh` (the install location WP03's installer uses), `TimeoutStartSec=3h`, `Restart=on-failure`, `RestartSec=15min`, `Nice=10`, `IOSchedulingClass=idle`.
- `office4-backup.timer`: `OnCalendar=*-*-* 03:30:00`, `Persistent=true`, `RandomizedDelaySec=10min`, `[Install] WantedBy=timers.target`.
- `tests/deploy/test_audited_surface_unit_coverage.py` default-denies tracked units outside office2 surface patterns or `system_scope_units`.
  - Add a **new** top-level list `non_office2_units` (entries `{path, reason}`) to `docs/design/architecture/data/audited-surfaces.json`, with reasons citing ADR-0008 ("office4 unmanaged peer; installed by hand on office4; office2's security monitor never sees it").
  - Make `_exempt()` read both lists.
  - Keep `test_exemptions_are_live_and_necessary` meaningful: every `non_office2_units` path must exist and must not match an office2 pattern.
  - Do **not** add an office2 surface pattern, and do **not** list these under `system_scope_units`.
  - Update the JSON's `updated_by`.
  - Run `python3 tooling/scripts/validate_architecture_data.py`.

### T006 — Producer harness tests (`tests/office4/backup/test_producer_record.py`, `conftest.py`)

Reuse the office2 harness technique: fake `restic`, `sftp` and `date` executables on PATH, driven by env or fixture files, with every state path in `tmp_path`. Run the **real** script with `bash`. Cases, each paired with a control on the same fixture:
1. Happy path, restic time `2026-12-03T03:31:07.123-05:00` → `snapshot_timestamp_utc == "2026-12-03T08:31:07Z"`. Repeat with `-04:00` (DST).
2. Two path groups in the repository (the interim plus new): `snapshot_id` and `files_processed` come from this run's summary, not from `.[0]`. `snapshot_count` counts both.
3. Integrity sticky: the previous record has `integrity_check_passed:false`, today is Monday, and check passes on retry → `true`. The control: check fails again → still `false`. A third case: the previous value is `false` and check is not run. That cannot happen, because a previous `false` forces a run; assert that the run is forced.
4. Weekly rotation: the Sunday fixture shows `--read-data-subset=<n>/8` with the expected `n`.
5. Preflight failure (unreadable password) → record has `restic_exit_code=127`, `prune_exit_code=127`, `failure_reason=password_unreadable`; exit 2; upload still attempted.
6. Backup rc 1 → `backup_failed`, prune not run (127), exit 1.
7. rc 3 → success path (exit 0 if prune 0).
8. Upload failure (fake sftp exits 1 on `put`) → local `upload_ok:false`; the script's exit code is unchanged by upload failure.
9. The upload batch contains exactly `put`, `chmod 640`, `rename` in that order, with no `rm` (assert on the fake sftp's recorded batch).
10. Key set is static: the emitted keys equal the data-model's 17 keys on the happy, preflight-fail and backup-fail paths.
11. No secret in output: run with a known fake password and assert it appears nowhere in stdout, stderr or the record.

## Definition of Done

- T001–T006 done, red then green, with paired controls.
- The script never uses `--remove-all`, never appends `Z` to an offset time, and never selects `.[0]` from `snapshots`.
- Gates green: the pytest targets above, `make test`, `validate_architecture_data`, `validate_docs`, ruff (diff-scoped), `bash -n`.
- Commit with scoped `git add`. The message ends with the session's Co-Authored-By line.

## Risks

- **sftp `df` output format:** verify the parse against OpenSSH 9.6 `sftp` (`df` prints `Size Used Avail (root) %Capacity` in KiB). If unsure, implement the parse plus a fixture from a real capture. The lead can provide one from office2 on request.
- restic `--json` summary field names differ across versions: target 0.16.4 (installed on office4).

## Reviewer Guidance

- Check the two office2 derivations were **not** copied.
- Check the integrity carry is sticky.
- Check upload ordering and no `rm`.
- Check the key set equals the data-model.
- Check the exemption class is new and truthful.
- Check every negative test has a same-fixture positive control.
