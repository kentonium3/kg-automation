# Implementation Plan: office4 scheduled backup

**Branch**: `kitty/mission-office4-scheduled-backup-01M8WD9P` → `feat/office4-scheduled-backup` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md) (rev 2)
**Input**: Mission specification from `kitty-specs/office4-scheduled-backup-01M8WD9P/spec.md`, the design record `docs/design/office4-backup.md` v0.2 (branch `feat/913-office4-restic-backup`, not merged), and Kent's planning rulings of 2026-12-02.

## Summary

A nightly `systemd --user` timer on office4 runs a backup script as kgale. The script backs up `/home/kgale`, minus an explicit exclude list, with restic over SFTP:
- **Connection:** a new jailed, SFTP-only office2 account, `office4-backup`, reached at office2's LAN address.
- **Target:** the existing office4 repository, moved under that account's jail.
- **Retention:** applied per host.
- **Integrity:** checked weekly.
- **Record:** a per-run state record written atomically on every exit, then uploaded next to the repository.

On office2, a new inventory entry gives felix-canary a key-ledger for that record. The canary already runs every 15 minutes, and felix-health-check already watches the canary. A stale, failed, empty, corrupt or wiped office4 backup therefore alerts through the existing alert bus, even if office4 is dead.

```mermaid
flowchart LR
  subgraph office4 [office4 — unmanaged peer, kgale]
    T[office4-backup.timer] --> S[office4-backup.sh]
    S -->|restic over SFTP, LAN| R
    S -->|EXIT trap: write record locally, then upload| P
  end
  subgraph office2 [office2 — managed host]
    subgraph jail [/mnt/backups/office4 — chroot for office4-backup]
      R[(repo/ — restic repository)]
      P[state/last-backup.json]
    end
    C[felix-canary every 15 min] -->|reads via group claude| P
    C -->|unhealthy| A[alert bus → ntfy]
    H[felix-health-check] -->|dead-man| C
  end
```

## Technical Context

**Language/Version**: Bash (the office4 producer script, mirroring `scripts/office2/restic-backup.sh`); Python 3.12+ (tests, the existing canary and ledger code; no new Python runtime code is expected)
**Primary Dependencies**: restic 0.16.4 on both hosts; OpenSSH `sftp`/`internal-sftp`; systemd user units on office4; the existing `scripts/canary/ledger.py`, `scripts/canary/probes.py` and `scripts/common/alert_bus/` on office2. **No new third-party dependencies**, so DIRECTIVE_051 has nothing to assess.
**Storage**: restic repository at office2 `/mnt/backups/office4/repo` (jail-relative `/repo`); state record at office2 `/mnt/backups/office4/state/last-backup.json`, with a local copy at office4 `~/.local/state/office4-backup/last-backup.json`.
**Testing**: pytest. A shell-harness test runs the real `office4-backup.sh` with fake `restic`, `sftp`, `ssh` and `date` on PATH, following the pattern of `tests/office2/restic_backup/test_ledger_reconciliation.py`. A ledger reconciliation test uses `tests/canary/ledger_reconcile.py`, plus per-rule unhealthy/healthy fixture pairs evaluated through the real `scripts/canary/ledger.evaluate` and the probe freshness path. Live verification: three nightly runs, a restore test, and the account refusal checks.
**Target Platform**: office4 (Linux Mint 22.3, kgale, linger on) and office2 (Ubuntu 24.04; sshd is socket-activated on :22 and reachable at 192.168.1.158 from office4's wired interface)
**Project Type**: single (scripts plus data in the kg-automation repo)
**Performance Goals**: nightly incremental run under 30 minutes (NFR-003); the first full run took 2m07s for 34 GiB
**Constraints**:
- no sudo on office4;
- no Tier 0 commands by agents (C-003);
- secrets never printed (C-005);
- office4 never writes into office2's repository (C-001);
- office4 gets no deploy manifest (C-002a).
**Scale/Scope**: about 60 GB read per run after excludes; about 20 GB stored; one host

## Charter Check

*GATE: checked before Phase 0 and re-checked after Phase 1.*

- **Change-Risk Taxonomy**:
  - **Tier 0 (Kent runs, agents author):** the `office4-backup` account, its `authorized_keys`, the sshd `Match` drop-in, `/mnt/backups` ownership and mode, moving and re-owning the repository. The mission ships these as a reviewed script and verification steps; no agent executes them.
  - **Tier 2:** on office2, the backup drive layout. On office4, a new state-bearing job. The interim snapshot `dcea691c` already exists, which satisfies the "snapshot first" spirit for office4's data.
  - **Tier 3:** scripts, units and tests.
- **Rebaseline obligation (#557):**
  - No office2 audited surface changes through the pipeline. `service-inventory.json` is not an audited surface, and nothing deploys to office2's systemd user units, OpenClaw, Docker or dependency manifests.
  - The sshd drop-in is host config applied by hand by Kent. It is outside the manifest pipeline, so it surfaces as drift if the daily audit hashes it. Its baseline then needs a manual reset (the out-of-band exception in CLAUDE.md); the runbook says so.
  - The merge commit records: `Rebaseline: not required — no pipeline-applied audited-surface change; Kent-applied sshd drop-in handled per the out-of-band exception`.
- **Deployment constraints:**
  - office2 receives only data (the inventory entry). felix-canary reads the inventory from the auto-pulled checkout, so no manifest is needed. **To verify in WP review:** if the canary caches its target list or needs a restart, add a verification-only manifest.
  - office4 is installed by hand (ADR-0008).
- **Testing standards and quality gates:** TDD. Each "unhealthy" assertion is paired with a healthy control on the same fixture. `make test`, `validate_docs` and `validate_architecture_data` must be green.
- **Directive 6:** entirely deterministic; no agent judgment in the path.
- **Engineering principles:**
  - #14 (verified-false versus could-not-check): an unreachable office2 sets the exit codes to the 127 sentinel and makes the record unhealthy; it never reads healthy.
  - #15 (`$HOME` set explicitly): the unit sets `HOME` and every path is absolute.
  - Idempotency: rerunning the job is safe.

Result: **PASS**. The Tier 0 items are handled by Kent-run scripts, as the taxonomy prescribes. Re-checked after Phase 1: still PASS.

## Project Structure

### Documentation (this mission)

```
kitty-specs/office4-scheduled-backup-01M8WD9P/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md
├── contracts/office4-backup-contract.md
├── checklists/requirements.md
└── tasks.md, tasks/  (created by /spec-kitty.tasks)
```

### Source Code (repository root)

```
scripts/office4/backup/
  office4-backup.sh              # producer: backup, forget, weekly check, record, upload
  excludes.txt                   # exclude list (FR-003)
  office4-backup.service         # systemd --user oneshot
  office4-backup.timer           # nightly, Persistent=true
  install-office4-backup.sh      # idempotent office4 install as kgale (no sudo)
scripts/office2/office4-backup-access/
  setup-office4-backup-account.sh   # Tier 0 — Kent runs as office2-kgale; agents never execute it
  20-office4-backup.conf            # sshd Match drop-in installed by that script
  verify-office4-backup-access.sh   # SC-004 refusal checks, run from office4
tests/office4/backup/
  test_ledger_reconciliation.py  # emitted keys == declared ledger (harness named in the inventory)
  test_record_rules.py           # per-rule unhealthy fixture + healthy control, via the real evaluator
  test_producer_paths.py         # FR-003/FR-004: excludes, key and repository outside the source roots
docs/runbooks/office4-backup-ops.md   # FR-014
docs/design/office4-backup.md         # merged from the design branch, amended to v0.3 (supersessions noted)
docs/design/architecture/…            # service-inventory, data-flows, network-topology, credential-manifest, security-posture, INDEX
```

**Structure Decision**: mirror office2's backup layout (`scripts/office2/restic-backup.sh` plus inventory ledger plus reconciliation harness) under `scripts/office4/`, because the canary, ledger and tests already expect that shape.

## Complexity Tracking

None. A jailed account is the minimum that makes FR-010 true over SFTP. The canary is reused, not extended.

## Implementation Concern Map

> **Revision 2 (2026-12-02)**, after the post-plan review: Codex gpt-6.1-sol (10 findings, 2 blocking) and paula-patterns on Claude Fable 5.2 (10 findings, 1 blocking). The authoritative design is `contracts/office4-backup-contract.md` rev 2 and `data-model.md` rev 2. Changes:
> - true-UTC timestamps, and snapshot facts taken from this run's `backup --json` (both blocking issues would have made every night read unhealthy, or silently stale);
> - sticky integrity failure, plus an 8-week rotating `--read-data-subset`;
> - `chmod 640` and atomic-only rename on upload;
> - `--host Office4` pinned;
> - the exact `systemd_user_timer` type;
> - `planned`→`active` activation, with a **verification-only manifest** that keeps C-002a;
> - no suppress window;
> - a `non_office2_units` exemption for the unit-coverage test;
> - **no baseline reset**, because nothing on office2 fingerprints the change;
> - unit timeouts and bounded restart;
> - a reordered rollout.
>
> Spec rev 3 corrects three contradicted statements. The Charter Check's rebaseline and deployment bullets above are superseded by contract §5 and the verification manifest.

### IC-01 — office4 producer script and its record

- **Purpose**: one script that runs the backup, retention and weekly check, and writes and uploads a ledger-shaped record on every exit.
- **Relevant requirements**: FR-001, FR-003, FR-004, FR-005, FR-006, FR-012, FR-013, NFR-002, NFR-003, NFR-005, C-001, C-005, C-006
- **Affected surfaces**: `scripts/office4/backup/office4-backup.sh`, `excludes.txt`, units, `tests/office4/backup/*`, plus the audited-surfaces registry `non_office2_units` exemption read by `tests/deploy/test_audited_surface_unit_coverage.py`
- **Sequencing/depends-on**: none for code and tests. Live runs depend on IC-03.
- **Risks**:
  - The EXIT trap must write the record even on early failure, with sentinels set to 127 and never null.
  - `restic unlock` must remove only stale locks.
  - The upload is two steps: write `.tmp`, then rename. A failed upload leaves office2's copy stale, so the canary alerts (intended).
  - The host name used for `--group-by host` must match the interim snapshot's host (`Office4`).

### IC-02 — office2 observation: inventory component and ledger

- **Purpose**: register `office4-restic-backup` so felix-canary evaluates the uploaded record and alerts.
- **Relevant requirements**: FR-007, FR-008, FR-009, FR-013, NFR-001, C-004, C-006
- **Affected surfaces**: `docs/design/architecture/data/service-inventory.json` (`systemd_user_timer`, `status: planned`, then `active`), `deploys/queued/office4-backup-observed.yaml` (verification-only; asserts the canary target), `tests/office4/backup/test_ledger_reconciliation.py`, a `load_targets` test. The validator needs no change: `host` and `observed_on` are unconstrained (verified in review)
- **Sequencing/depends-on**: IC-01 (the emitted key set)
- **Risks**:
  - The inventory currently has only `office2` and `github-actions` hosts, so the validator and canary may assume them. Use `host: office4` with `observed_on: office2` if the schema allows; otherwise extend the validator. Never misstate the host.
  - The suppress instant for FR-013 must be dated at rollout.

### IC-03 — office2 access account (Tier 0, Kent-run)

- **Purpose**: a jailed SFTP-only account that owns only the office4 jail, plus a script Kent runs and a verifier the agent runs from office4.
- **Relevant requirements**: FR-010, FR-012, C-003, SC-004, SC-005
- **Affected surfaces**: `scripts/office2/office4-backup-access/*`
- **Sequencing/depends-on**: none to author. Kent runs it before IC-04's live install.
- **Risks**:
  - Chroot requires root-owned, non-group-writable parents. `/mnt/backups` goes from `claude:secondbrain 0770` to `root:secondbrain 0750`; office2's own backup writes only inside `restic-repo` (verified in `scripts/office2/restic-backup.sh`).
  - sshd is socket-activated: verify with `sshd -t` and a test login, not by assuming a reload.
  - The account must not be added to the Tailscale SSH ACL.

### IC-04 — office4 install, live verification and restore

- **Purpose**: install units, the SSH stanza and the key on office4; switch from the interim `claude` path; run three nights; prove a restore.
- **Relevant requirements**: FR-001, FR-002, FR-011, SC-001, SC-003, SC-005
- **Affected surfaces**: `scripts/office4/backup/install-office4-backup.sh`, units, office4 `~/.ssh/config`, `~/.config/systemd/user/`
- **Sequencing/depends-on**: IC-01, IC-02, IC-03
- **Risks**:
  - The live install runs on office4 as kgale (attended peer; Tier 3).
  - SC-001 needs three real nights, so mission acceptance waits for them or records the gap honestly.

### IC-05 — Runbook and architecture docs

- **Purpose**: the operator runbook and the standing architecture updates.
- **Relevant requirements**: FR-014, plus the standing directive
- **Affected surfaces**:
  - `docs/runbooks/office4-backup-ops.md`;
  - `docs/design/office4-backup.md` (merge plus v0.3 amendments);
  - `security-posture.md` (account table);
  - `data/data-flows.json`, `data/network-topology.json` (LAN SFTP path), `data/credential-manifest.json` (restic password, backup SSH key);
  - `docs/INDEX.md` and `DEVELOPER_PORTAL.md` per `signal-to-doc-map.json`;
  - an ADR-0008 note.
- **Sequencing/depends-on**: IC-01 to IC-03 (facts)
- **Risks**: navigation docs get missed (#492). Use `signal-to-doc-map.json` classes `runbook-added`, `data-flow-added-or-modified`, `credential-added-or-modified` and `network-topology-changed`.

## Architecture Impact

Change classes from `docs/design/architecture/data/signal-to-doc-map.json`: `runbook-added`, `data-flow-added-or-modified`, `credential-added-or-modified`, `network-topology-changed`, `architecture-doc-added`. Every `doc_targets` entry for those classes is reviewed in the merge.
