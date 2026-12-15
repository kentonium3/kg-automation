---
title: Data Flows
doc_type: reference
status: approved
last_updated: '2026-12-15'
updated_by: 'gmail-helper-inference-seam-01M9WC1X (#1225 — +gmail-helper-mailbox-access, +inference-seam-anthropic-call, +inference-seam-journal-write, planned) + repo-label-scheme-01M9K4R4 (#1201 — hard-fail filing labels P2 + issue type Bug, area/task-intel; cutover_362 query on status/needs-triage) + crash-loop-unit-alerting-01M858E8 (#1133 — +felix-canary-crash-loop flow: the canary reads systemd NRestarts and docker RestartCount unprivileged, keeps each unit''s previous-tick count in crash-loop.json and pages crash loops through the #701 bus under Kent''s 2026-11-24 tick-counting rule; planned until manifest crash-loop-unit-alerting.yaml is applied) + felix-rrule-adaptation-01M7TKNX (#1111 — Felix task writes on PATCH /api/v2/tasks/{id} so RRULE recurrence survives; +v2 write/read flows, sync seed ledger, rule inventory/repair; escalation agent no longer writes Vikunja; morning list and escalation reconcile legs corrected to the sync cache) + canary-deadman-backup-coverage-01M4XVY3 (#1063 — +felix-health-check-coverage flow: twice-daily dead-man''s switch on the canary tick and independent backup check through the canary''s evaluator) + qa-pipeline-decommission-01M219TT (#970 — qa-linear-dispatch-ingress registered-at-retirement: the Linear→office2 QA dispatch flow, the host''s only public-internet data flow, retired; never recorded here while live, an out-of-band gap from #886) + crontab-backup-coverage-01M12V87 (#895 — +crontab-capture flow: hourly claude-crontab capture into /data/services/, already a Restic source path, so the crontab becomes recoverable from a snapshot without depending on a security-monitor drift baseline) + vikunja-token-seam-kent-cutover-01KY8XQ0 (#860 phase 2, ADR-0007 — intake scan flow flips from a felix-bot read token to the kent token, collapsing the #715 two-token model onto the single runtime vikunja-api-kent credential) + openclaw-skills-sync-01KXW1DQ (#775 — +openclaw-skill-sync flow: pull-based SKILL.md deploy/sync repo -> office2 via agent-skill-sync, sibling to agent-prompt-sync #567; closes the #563 skills silent-drift class) + task-intake-validation-loop-01KXS06W (#749 — +intake-validation-loop flow: scan -> WhatsApp digest -> compact-shorthand reply -> kent-token apply; closes #750) + felix-canary-registry-01KX8T7B (#327 — +felix-canary, +felix-trust-scan, +unified-alert-bus-emit observability flows) + felix-calendar-helper-01KX4H3C (#699 — calendar surface now Felix helper -> Google direct, not gog; closes #679) + felix-admin-cron-path-fix-01KWQTY3 (#656) + restore-whatsapp-dm-reply-delivery-01KTVVHH (#588) + inbox-calendar-and-aspiration-routing-01KTHHXS + #520-felix-vikunja-sync-project-layer-and-url-config'
tags: [1225, 1133, 1111, 860, 775, 567, 563, 327, 683, 701, 706, 516, 656, 588, 520, 507, 519, 518, 309, 343, 362, 391, 400, 310, 374]
---

# Data Flows

## Hosted issue queue flow (canaries pending)

The [queue architecture](issue-queue-agents.md) describes a separate GitHub-hosted
flow: default-branch policy and issue context → read-only collect → original
snapshot/trusted-runtime artifacts → OIDC-only inference → validated proposal
artifact → guarded issue writer and bot receipts. Each artifact download uses
an exact same-run ID and fatal digest checks; executable code comes only from
the collector's immutable central revision. Infer receives no GitHub repository
token; apply receives no Anthropic/OIDC authority. No caller code is executed.

| Data | Location and retention | Backup |
| --- | --- | --- |
| Original snapshot, proposals, trusted runtime | Same-run Actions artifacts, one day; private context | No office2/Restic copy |
| Authenticated intent/completion receipts | Enrolled GitHub issue timeline, normal repository retention | GitHub-managed |
| OIDC/provider/job tokens | Hosted job/process memory, provider-controlled expiry | Never persisted |
| Counters and numeric usage | Actions summaries/logs, repository log retention | GitHub-managed |

Live enrollment is unverified until federation/write/repeat-run canaries pass.

Authoritative data: [`data/data-flows.json`](<./data/data-flows.json>)

## Active Flows

### Vikunja Web UI (F001)

```
Kent (Mac/iPhone) → HTTPS via Tailscale Serve → Vikunja :3456 → SQLite
```

Direct task management through the browser. Accessible from any Tailscale-connected device at `https://office2.tail0f5f56.ts.net`.

### Obsidian Vault Sync (updated F011)

**Live sync** (Obsidian Sync — bidirectional):
```
Mac (Obsidian) ↔ Obsidian Sync cloud ↔ office2 (ob sync --continuous) ↔ Obsidian Sync cloud ↔ iPhone (Obsidian)
```

Three-device sync loop: Mac, office2, and iPhone all stay in sync via Obsidian Sync cloud. The `ob` CLI on office2 runs as a continuous daemon (`obsidian-sync.service`, kgale user unit), syncing to `/home/kgale/second-brain/notes`. Changes on any device propagate to the others in near real-time. Obsidian Sync is the live sync mechanism — not git.

**Consumer**: `felix-admin-capture` reads from `/home/kgale/second-brain/notes/01-Inbox/` (3x daily via OpenClaw cron). Processed items are moved to `/home/kgale/second-brain/notes/02-Inbox-Processed/` once the inbox pre-scan helper (#149) ships.

### Second Brain Git Sync (F011) — 🗑 RETIRED 2026-07-12 (#712)

**Retired.** Was a bidirectional git sync (every 15 min, `second-brain-sync.timer`, kgale user unit) of non-vault content (agents/, logs/, config) between `/home/kgale/second-brain` and GitHub:
```
office2 (/home/kgale/second-brain) ↔ git pull --rebase + push ↔ GitHub   [no longer runs]
```

The timer stopped ~2026-06-12 and was retired once it was clear nothing depended on it: the `/home/claude/second-brain` clone that consumed the GitHub side was decommissioned by #659, Restic (nightly `/home/kgale`) covers backup, non-vault logs are read in place on office2, and the vault (`notes/`) syncs via Obsidian Sync. Deploy sources archived to `docs/archive/scripts/office2/`.

### Nightly Backup

```
office2 (/data/services, /data/transcripts, /home/*) → Restic → /mnt/backups/restic-repo
```

Runs at 4AM daily via claude's crontab. GFS retention policy. Excludes transcribe models, temp files, and caches.

### office4 Nightly Backup (#913, live since 2026-12-03)

```
office4 /home/kgale (minus excludes.txt)
  → office4-backup.timer (systemd --user, 03:30 ±10 min, Persistent) → office4-backup.sh (kgale)
  → restic over SFTP, LAN only: 192.168.1.158:22 as office4-backup (chroot /mnt/backups/office4)
  → office2 /mnt/backups/office4/repo                      (encrypted restic repository)
office4-backup.sh EXIT trap (every exit)
  → office4 ~/.local/state/office4-backup/last-backup.json  (local atomic write)
  → office2 /mnt/backups/office4/state/last-backup.json     (sftp put .tmp → chmod 640 → atomic rename)
  → felix-canary (as claude, every 15 min; entry office4-restic-backup) → alert bus (#701) → ntfy
  → felix-canary deadline stage (09:00 ET; key office4-restic-backup-nightly, #1205) → alert bus (#701) → ntfy
```

The same record also feeds the canary's nightly deadline check (#1205): if no record
has arrived since 03:20 ET by 09:00 ET, it pages `office4-restic-backup-nightly: missed`
once per night, separate from the component's own stale/failed alerts. A failed run
retries with backoff, at most 6 attempts per night when attempts fail in under
about 2.6 h (office2 unreachable); that takes effect when the
installer is re-run on office4 (#1205).

office4 is an unmanaged peer (ADR-0008), so it never calls the alert bus; office2's canary
judges the record it uploads, and a dead office4 shows up as a stale record (28 h). The SFTP
account is jailed and is not in the Tailscale SSH ACL. Both flows are `planned` in
`data/data-flows.json` (`office4-nightly-backup`, `office4-backup-record-observation`) until
the inventory entry is flipped to `active`. Runbook:
[office4-backup-ops](<../../runbooks/office4-backup-ops.md>).

### Crontab Capture (#895)

```
crontab -l (claude) → crontab-capture.service (hourly)
                    → /data/services/host-state/crontabs/claude.crontab
                    → [nightly Restic run] → /mnt/backups/restic-repo
```

Runs hourly via a systemd **user** timer (`Persistent=true`, so a run missed
while the host was down executes on the next boot). It exists because on
2026-08-27 the claude crontab was destroyed along with `/home/claude` and the
only surviving copy was `crontabs.txt` — a security-monitor *drift-detection*
baseline that the documented rebaseline procedure deletes.

The artifact lands under `/data/services/`, which is **already** a Restic source
path, so the backup picks it up with no change to the source set. That is
deliberate rather than incidental: `restic forget` runs without `--group-by` and
so defaults to `host,paths`, meaning a fifth source path would put every future
snapshot in a different path-group from the existing ones and permanently strand
them from pruning.

Scope is the **claude** crontab only — `crontab -u kgale -l` and
`crontab -u root -l` both return permission denied to an unprivileged reader, so
those remain uncovered and would require sudo.

The capture refuses to overwrite a good artifact with an empty, failed, or
suspiciously truncated read, because it runs on a timer and can therefore fire
*during* the incident it guards against. A refusal writes an error to the
freshness pointer rather than reporting success.

Recovery is manual: a human reads the artifact, or restores it from a snapshot
(which needs sudo — `/etc/restic/password` is root-only). Nothing reinstalls the
crontab automatically; that would be a reconciler, which is #890's subject.

### Security Audit

```
audit.sh → compare running state against baselines → log alerts
```

Runs at 3AM daily. Checks: Docker images, enabled services, listening ports, SSH keys, crontabs, pip packages, hosts file, pth files.

### Vikunja Base-URL Config Distribution (#520)

```
Operator (deploy-time) → /data/services/openclaw/config/vikunja-base-url.txt (mode 0644)
  → scripts/common/vikunja_config.py get_vikunja_base_url()
       ├─ VIKUNJA_BASE_URL env var (interactive shell via ~/.bashrc;
       │   systemd services via /data/services/openclaw/secrets/openclaw-gateway.env EnvironmentFile)
       └─ /data/services/openclaw/config/vikunja-base-url.txt  (fallback — file read)
  → felix-vikunja-sync-driver (Phase 0 preamble)
  → habits touchpoints (TP-02, TP-03, TP-04 — #519)
  → escalation touchpoint (TP-10 — #519)
  → enrichment touchpoint (TP-12 — #519)
```

Single source of truth for the Vikunja API base URL, introduced by #520 (Mission C of Epic #507).
The file is mode 0644 and is **not** a secret — it contains a URL only
(`https://office2.tail0f5f56.ts.net/api/v1/`). The env var `VIKUNJA_BASE_URL` takes
precedence when set; the file is the fallback. The `get_vikunja_base_url()` helper in
`scripts/common/vikunja_config.py` raises `VikunjaConfigError` if neither is present.
All six scripts migrated by #519 and the sync driver introduced by #518 consume this helper,
ensuring the base URL is configured in exactly one place.

### Felix-Vikunja Sync Driver — Full-Poll Pipeline (#518, #519, #520)

```
felix-vikunja-sync.timer (5-min) → felix-vikunja-sync.service (oneshot)
  → scripts/sync/driver.py
       Phase 0: preamble — read token, freshness, caches, base URL (via vikunja_config.py)
       Phase 1: fetch — GET /tasks/all + GET /projects (full poll every tick)
       Phase 2: diff — 3-way set-diff (in_vikunja_only / in_both / in_cache_only)
       Phase 3: classify — UC-1..UC-4 task classification
       Phase 4: emit — conflict-events.jsonl + WhatsApp for task events;
                       project events to layer_summary only (no WhatsApp, no JSONL)
       Phase 5: update — new_task_cache + new_project_cache in memory
       Phase 5b: deletion-cleanup — history-log → schedule.yaml → cache via Phase 6
       Phase 6: complete — atomic writes of all state files
  → /data/services/openclaw/state/sync/task-cache.json   (atomic write)
  → /data/services/openclaw/state/sync/project-cache.json (atomic write — #520)
  → /data/services/openclaw/state/sync/conflict-events.jsonl   (append)
  → /data/services/openclaw/state/sync/last-tick.json   (atomic write)
  → /data/services/openclaw/state/sync/seed-ledger.jsonl   (atomic replace — #1111 baseline seeds)
  → openclaw send --channel whatsapp   (subprocess, unsafe task events only)
```

**#1111 tracked fields and seed ledger.** The sync tracks `repeat` and
`repeats_from_current_date` (replacing `repeat_after`/`repeat_mode`; `repeats_rrule`
is not tracked because v1 list bodies lack it) and caches `description` untracked,
for the habits `(PAUSED)` check. A cached entry missing a newly tracked field adopts
the live value once without a divergence; every such seed is written to
`seed-ledger.jsonl` (`{cycle_id, task_id, field, seeded_value, at}`) before the
cache, and `last-tick.json` reports `baseline_seeded=N`. The rule inventory reads
the ledger.

The driver is **read-only against Vikunja** (SC-009). Full-poll means every tick fetches the
complete task and project sets — there is no `updated_since` delta or incremental cursor.
The diff phase computes divergences from the in-memory cache, not from a freshness pointer.
Project events (new/changed/deleted projects) go to `layer_summary` in `last-tick.json` only;
they do not trigger WhatsApp messages or JSONL conflict-event rows.
Deletion cleanup (Phase 5b) handles in-cache-only tasks: cross-references
`habits-history.jsonl` and `schedule.yaml` before removing from cache.
State is written atomically in Phase 6 — either all files update or none do.

### OpenClaw → Vikunja API (F007)

```
OpenClaw agent → HTTPS via Tailscale Serve → Vikunja REST API :3456 → SQLite
```

OpenClaw agents use the vikunja_api skill to create, read, update, and query tasks
via the Vikunja REST API. Authentication is via Bearer token read from the
credential store at runtime. Used by all downstream features that touch tasks.

### Observation Digest (F014)

```
Felix agent → log_action.py → JSONL → summarize.py (15-min timer) → Markdown → Obsidian Sync → Kent's devices
```

Agent activity logging and digest generation pipeline:
1. Felix agents call `log_action.py` via OpenClaw's exec tool with structured arguments
2. `log_action.py` validates, enforces schema, and appends a JSONL entry to `/home/kgale/second-brain/agents/logs/{agent}/YYYY-MM-DD.jsonl`
3. `summarize.py` runs every 15 minutes via systemd timer, reads JSONL, generates per-agent Markdown digests at `/home/kgale/second-brain/notes/00-System/agent-activity/Agent-Logs/`
4. Digests reach Kent's Mac and iPhone via the existing Obsidian Sync flow

Raw JSONL logs are gitignored in the second-brain repo. Digest Markdown flows through Obsidian Sync (not git).

### Habits Scripts-First Morning + Reply (#371)

Mirror of the #309 escalation port — same architecture (canonical per-Kent-day state file + deterministic parser + narrow LLM judgment helper) replicated for the habits morning + reply flow. The original bug (#371): the morning cron tick and the reply tick are two separate openclaw sessions; the reply session had no access to the morning session's numbered list and regenerated it independently — orderings diverged, replies got applied to the wrong habits. The fix moves the ordered list and the reply mapping into helper scripts; the agent becomes a thin orchestrator.

**Morning tick (write path)**:

```
felix-admin-habits agent (cron habits-morning-checkin, 7:05 AM ET)
  → scripts/habits/morning_checkin_list.py
       ├─ scripts/habits/query_active_habits_v2.py  (sync cache task-cache.json: Habits project, done=false, due<=EOD-ET, not (PAUSED))
       └─ scripts/habits/exclude_completed_v2.py    (reads /data/services/openclaw/state/habits-history.jsonl)
  → /data/services/openclaw/state/habits/morning-checkin-<YYYY-MM-DD>.json   (atomic write — canonical ordering)
  → stdout (formatted WhatsApp message, relayed verbatim by the agent)
```

Since #519 the habits list comes from the sync cache, not a Vikunja call (this leg was corrected by #1111). Since #1111 a habit whose cached description starts with `(PAUSED)` is skipped; because the cache is refreshed every ~5 minutes, a just-paused habit can still appear for about one sync cycle.

The artifact ordering is byte-identical to the formatted WhatsApp message (FR-002). The agent relays the helper's stdout verbatim with NO commentary or re-ordering (FR-007). One file per Kent-day; ~1 KB at N=8-12 habits (NFR-005); no rotation (~365 files/year).

**Reply tick (read path)**:

```
felix-admin-habits agent (reply tick)
  → scripts/habits/parse_morning_reply.py
       └─ /data/services/openclaw/state/habits/morning-checkin-<YYYY-MM-DD>.json   (read-only)
  → stdout: {tuples, judgment_required, errors} JSON (data-model Entity 2)

For each tuple in deterministic tuples:
  → scripts/habits/record_completion.py --task-id <id> --state <state> --date <date> --source kent_reply --idempotent
       (three-write: PATCH /api/v2/tasks/<id> {done:true} since #1111 → PUT v1 comment → JSONL state log)
```

The parser NEVER re-queries Vikunja (FR-008) — the morning-list artifact is the authoritative source of position->task_id mapping for the date. If the artifact is missing (exit code 4), the agent files a P2 bug via `felix-file-issue.py` rather than falling back to live Vikunja state (FR-009).

**Narrow LLM judgment surface** (only when parser emits `judgment_required`):

```
scripts/habits/parse_morning_reply.py emitted judgment_required (e.g., "PT done" matches multiple PT habits)
  → scripts/habits/judgment/disambiguate_reply.py
       ├─ /data/services/openclaw/secrets/anthropic   (file read 0600)
       └─ api.anthropic.com   (HTTPS via anthropic-python SDK, claude-haiku-4-5)
  → stdout: {result: chosen, chosen_task_id} OR {result: clarify, suggested_question}
```

The LLM is NEVER in the path for the bulk of replies — only for ambiguous reply tokens (FR-006). Mirrors the #343 doc-audit judgment pattern. Validates `chosen_task_id` is within the input's candidate set; out-of-set responses are a hard-fail (exit code 5). On `clarify`, the agent asks Kent ONE clarifying question per ambiguity cluster — never silently guesses.

### Doc-Auditor Direct Anthropic API (#343, v2 since #362)

> ⏸ **Operational status**: this flow is **suspended indefinitely** since
> 2026-05-26 (timer `disabled` + interpretation flags `false` + GH Actions
> `disabled_manually`). The architecture below describes the intended runtime
> behavior; the system does not currently execute it. See the
> [doc-auditor driver runbook](<../../runbooks/doc-auditor-driver-ops.md>)
> for the full suspension context and reactivation gate ([#137](https://github.com/kentonium3/kg-automation/issues/137)).

```
felix-doc-auditor.timer → felix-doc-auditor.service → scripts/doc_audit/run.py
  → Anthropic API (HTTPS, anthropic-python SDK)
  → gh CLI (subprocess; kg-felix-bot PAT)
  → /home/kgale/second-brain/agents/logs/doc-auditor-YYYY-MM-DD.md (file append)
```

Post-#343 doc-audit tick flow. The systemd user timer (`felix-doc-auditor.timer`, `OnCalendar=hourly`, `Persistent=true`) launches the oneshot service which execs the Python driver. The driver:

1. Loads the Anthropic API key from `/data/services/openclaw/secrets/anthropic` (0600 file read) — see **Doc-Auditor Credential Read** below.
2. Calls Anthropic directly at judgment moments. **Post-#400 the surface is five moments**: Moment 0 has TWO surfaces, one per signal class — **drift_interpretation** (per mapped drift event, introduced by #362, cron-path corrected by #391) and **audit_interpretation** (per in-scope doc within a commit-derived audit, introduced by #400). Both classify PROPOSED_EDIT / JUDGMENT_REQUIRED / NO_CHANGE_NEEDED with explicit confidence using a structural-twin module pattern. Moment 1 — **tier_classification** (consumes PROPOSED_EDIT verdicts from either Moment 0 surface). Moments 2 and 3 — **debt_body_generation** and **cross_file_implication** (unchanged from #343). The drift Moment 0 cron-path invocation flows through `signals/drift_event.py::DriftEventSignalSource.commit()` → `routing/drift_moment0.py::route_drift_event()` (post-#391); the audit Moment 0 invocation flows through `helpers/handle_audit_routing.py`'s no-proposals branch (post-#400, gated by `[audit_interpretation].enabled`). PROPOSED_EDIT verdicts at confidence ≥0.80 from EITHER Moment 0 surface are routed through `tier_classification` (preserving SKILL.md §4.3 guardrails). Prompt caching is enabled via the SDK to amortize the cached boilerplate across calls within a tick.
3. Mutates GitHub state exclusively via `gh` subprocess (issue list/edit/create/close, label add/remove, comment create) under the `kg-felix-bot` PAT.
4. Appends a per-tick prose entry to the operator-readable activity log under `/home/kgale/second-brain/agents/logs/`.

This replaces the pre-#343 path that routed through openclaw-gateway and an LLM-interpreted `SKILL.md` procedure. **No openclaw-gateway proxy is in the path** — the driver talks to Anthropic, GitHub, and the filesystem directly. The two Moment 0 LLM call legs are registered as their own flows (`doc-audit-drift-interpretation-llm` and `doc-audit-audit-interpretation-llm`) below for graph clarity. Both Moment 0 surfaces additionally write to their respective ledgers (`doc-audit-drift-ledger-write` and `doc-audit-audit-ledger-write`).

**Signal sources consumed (read-only)**:
- `/data/services/security-monitor/logs/drift-events.jsonl` — drift adapter signal source
- `/home/claude/kg-automation/docs/design/architecture/data/doc-domain-map.json` — changed-file → owning-doc scope contract
- `/home/claude/kg-automation/docs/design/architecture/data/signal-to-doc-map.json` — signal-class → candidate-doc map

### Doc-Auditor Tick Signal Write (#343)

```
scripts/doc_audit/run.py → /data/services/openclaw/felix-doc-auditor-driver/last-tick.json (file write, atomic rename)
```

At the end of each tick, the driver writes a structured JSON tick signal capturing `status`, `exit_code`, `timestamp_utc`, `signals_processed`, judgment-call counts, token usage, and any errors. This is the canonical health-check and tick-observation surface (replaces the pre-#343 reliance on parsing the prose activity log). The file is overwritten each tick — latest-wins. See `contracts/tick-signal.contract.md` for the full schema.

### Doc-Auditor Credential Read (#343)

```
scripts/doc_audit/run.py → /data/services/openclaw/secrets/anthropic (file read, mode 0600)
```

Sensitive credential read path. The scripts-first driver loads the Anthropic API key directly from disk at tick start. Replaces pre-#343 indirect access through openclaw-gateway's auth-profiles indirection. The credential itself is unchanged (same key, same storage); the driver process is now the second consumer of the same secret. Sibling consumer is `openclaw-gateway` (unchanged), which holds it via its native `auth-profiles.json` mechanism.

**Sensitivity discipline**: the key is loaded once per tick into process memory only. It is never logged, never emitted in the tick signal, and never echoed to the activity log.

### Escalation Event Writes (#309 — JSONL state migration, Phase 6 of ADR-0002)

Per-event side-effect dispatch per research D6 (Vikunja PATCH FIRST when applicable, JSONL append LAST — failing the unreliable remote ops first surfaces network issues before any state_log line is written):

```
felix-admin-escalation agent → scripts/escalation/record_completion.py
  → Vikunja PATCH /api/v2/tasks/<id> + GET readback   (done/due_date — only for done/rescheduled events; #1111)
  → scripts/common/state_log.py → /data/services/openclaw/state/escalation/<project-slug>-escalation-history.jsonl
```

Side-effects per event_type:
- `level_sent` — WhatsApp send (upstream of `record_completion`) + JSONL append (sole side-effect of this helper)
- `snoozed` / `dismissed` — JSONL append only
- `done` — `PATCH done=true` (v2 merge patch) + JSONL append; outcome `advanced` / `series_ended` / `done_one_off` / `unexpected` (unexpected still appends, then exit 4)
- `rescheduled` (kent_reply source) — `PATCH due_date` (v2) + readback + JSONL append; a changed rule fails before the append

Since #1111 the agent never writes Vikunja itself; `N done` goes only through this helper. `level_sent` also stores the alerted `due_date` as `due_date_at_alert`, the reconcile baseline.

JSONL state log files are per-project (NFR-003, research D2): filename-based partition keyed on project slug. Schema (data-model Entity 1): `domain=escalation`, `state ∈ {level_sent, snoozed, dismissed, done, rescheduled}`, `source ∈ {agent, reconcile, kent_reply, operator_repair}`.

### Escalation State Read (#309)

```
felix-admin-escalation agent → scripts/escalation/derive_state.py
  → scripts/common/state_log.py → <project-slug>-escalation-history.jsonl   (read-only)
```

`derive_state(records)` is a pure function. Input: list of JSONL records for one task (newest-first). Output: `EscalationState` dataclass with `current_state`, `snooze_active_until`, `next_eligible_level`, `last_event_recorded_at`. All escalation policy lives here; JSONL is the sole substrate.

### Escalation Reconcile Sweep (#309)

```
felix-admin-escalation agent → scripts/escalation/reconcile_completions.py
  → /data/services/openclaw/state/sync/task-cache.json   (via sync_cache.py; no Vikunja call — corrected by #1111)
  → scripts/escalation/record_completion.py --no-vikunja   (synthetic record emit, source=reconcile)
  → scripts/common/state_log.py → <project-slug>-escalation-history.jsonl
```

Runs at tick start (FR-005). Enumerates escalation-subscribed tasks (those with at least one prior `level_sent` JSONL record AND no terminal record since); GETs current Vikunja state per task; emits synthetic records when:
- `vikunja.done=true` but JSONL has no `done` → synthetic `{state: "done", source: "reconcile"}`
- `vikunja.due_date != last_rescheduled_to` (and no terminal record) → synthetic `{state: "rescheduled", source: "reconcile", reschedule_to: <new>}`
- #1111 (FR-015): a cached task **with a rule**, not done, whose due date is later than the current window's baseline (`due_date_at_alert`, else the last `reschedule_to`) → synthetic `done` (Kent completed the occurrence in the UI and the series advanced), not a reschedule

### Enrichment Record Writes (#310 — JSONL state migration, Phase 7 of ADR-0002 / final)

Three-write ordering per the ADR-0002 contract (Vikunja side-effect FIRST, JSONL append SECOND, ack log THIRD — failing the unreliable remote ops first surfaces network issues before any state_log line is written):

```
felix-admin-tasker agent → scripts/enrichment/record_completion.py
  → Vikunja /tasks/<id>/comments                                  (PUT [Felix] enrichment | <state> | <ISO timestamp>)
  → /data/services/openclaw/state/enrichment/enrichment-history.jsonl   (fcntl-locked append)
  → ~/second-brain/agents/logs/<date>.md                          (ack log, best-effort — never blocks)
```

Triggers: `enrich_task` delegation from felix-admin-capture, `retroactive_enrichment` batch, `detect_incomplete` single-task proposal. Per FR-013 (Q10 soft-fail): if the JSONL step fails AFTER the Vikunja comment lands, `record_completion.py` logs a warning and exits 0 — the Vikunja state is consistent and the next enrichment cycle re-proposes (annoying but harmless; reconcile recovers the JSONL row). Pre-Vikunja failures (idempotency-check I/O error) surface as exit 2 cleanly because no side-effect has landed.

JSONL state log is a **single file** (NOT per-project — enrichment is system-wide; ~10 events/month natural traffic). Schema (data-model E1): `EnrichmentCompletion(task_id, state, timestamp_utc, source[, note], schema_version=1)`. `VALID_STATES = {proposed, confirmed, skipped, declined}`. `VALID_SOURCES = {agent, reconcile, backfill, operator_repair}`.

### Enrichment Reconcile / Backfill (#310)

```
Operator (Kent) via cutover_tasker.py → scripts/enrichment/reconcile_completions.py
  → Vikunja /projects, /projects/<id>/tasks, /tasks/<id>/comments   (GET only)
  → scripts/enrichment/record_completion.py --no-vikunja --source backfill
  → /data/services/openclaw/state/enrichment/enrichment-history.jsonl
```

One-shot operator-driven backfill at cutover time (FR-006..FR-009). Read-only on Vikunja (`--no-vikunja` on the replay path skips the comment-write step). Window: 2026-04-11 onward (post-#308 pattern formalization, per FR-008). Disambiguates habit comments (`[Felix] YYYY-MM-DD | <state>`) from enrichment comments (`[Felix] enrichment | <state> | <timestamp>`) by inspecting the second pipe-separated field — only the literal `enrichment` second-field shape is replayed. Idempotent — re-running on the same comment set produces no duplicates (FR-009).

### Enrichment State Read (#310)

```
felix-admin-tasker agent → scripts/enrichment/derive_state.py
  → /data/services/openclaw/state/enrichment/enrichment-history.jsonl   (read-only scan)
```

`derive_state(records)` is a pure function. Input: list of JSONL records for one task (newest-first). Output: `EnrichmentState` with `current_state`, `last_event_recorded_at`. Single-offer policy (skipped/declined are terminal) lives here. Consumed by the tasker agent at every check-before-propose, by `record_completion.py` for idempotency, and by `reconcile_completions.py` for dedup. The agent NO LONGER parses `[Felix] enrichment` Vikunja comments post-cutover.

### Tasker Cutover (#310)

```
Operator (Kent) → scripts/openclaw/helpers/cutover_tasker.py
  → cp scripts/openclaw/skills/task-intelligence/SKILL.md → /home/claude/.openclaw/skills/task-intelligence/SKILL.md
  → cp scripts/openclaw/agents/felix-admin-tasker/AGENTS.md → /data/services/openclaw/tasker-agent/AGENTS.md
  → python3 -m scripts.enrichment.reconcile_completions       (JSONL backfill)
  → ~/.config/openclaw/cutover-310.done                       (idempotency marker)
```

One-shot operator cutover (FR-010, FR-011). Closes the pre-existing skill deployment gap (`task-intelligence` SKILL.md referenced in the deployed AGENTS.md but never deployed — surfaced during #310 spec-readiness probe), deploys the cut AGENTS.md (≤14K chars per NFR-002), runs the JSONL backfill, and writes the marker. Idempotent — re-runs are no-ops unless `--force` is supplied. Pattern source: `scripts/doc_audit/helpers/cutover_362.py`. Exit codes: 0 success/no-op / 1 filesystem / 2 reconcile failed / 3 invalid args.

### Escalation Q10 Hard-Fail (#309)

```
scripts/escalation/reconcile_completions.py (or record_completion.py during validate)
  → scripts/escalation/hard_fail.py
       ├─ dedup_existing_open(): gh issue list --state open --search '...' (research D9)
       └─ file_hard_fail_bug(): scripts/openclaw/agents/main/felix-file-issue.py (subprocess)
            → gh CLI → GitHub API (gh issue create)
```

Hard-fail trigger conditions (FR-008, research D8):
1. `malformed_jsonl_record` — schema validation (via `schema.py`'s `validate_event_params`) fails on a JSONL line.
2. `derive_state_inconsistency` — `derive_state()` raises `EscalationStateError`.

**Surface separation**: `scripts/escalation/schema.py` is the event-parameter validator only (exposes `EVENT_TYPE_PARAMETERS`, `validate_event_params`, `EscalationSchemaError`). It does NOT file bug reports. The Q10 hard-fail bug-filing + dedup helper lives at `scripts/escalation/hard_fail.py`, owned by WP04 in this same mission (forward-referenced from WP08 per C-004).

Filing path: `hard_fail.py` runs the dedup pre-check (`gh issue list --state open --search 'in:title "(task #<id>)" "Escalation hard-fail"'` per research D9). If an open issue exists, it returns `{filed: False, deduped: True}` and does NOT call `felix-file-issue.py`. Otherwise it invokes `scripts/openclaw/agents/main/felix-file-issue.py` as a subprocess; that helper creates the issue with one `gh api` POST carrying labels and type. Identity: `kg-felix-bot` (classic PAT). Labels: `P2, area/task-intel`; issue type Bug. Body template per data-model Entity 5.

### Doc-Audit Drift Interpretation LLM (#362, cron-path corrected by #391)

```
scripts/doc_audit/signals/drift_event.py::DriftEventSignalSource.commit() (cron entry point)
  ├─ delegates to →
scripts/doc_audit/helpers/handle_drift_events.py::process_events()  (operator-replay entry point only — NOT used by cron post-#391)
  └─ delegates to →
scripts/doc_audit/routing/drift_moment0.py::route_drift_event()   (shared Moment 0 routing helper, #391)
  → scripts/doc_audit/judgment/drift_interpretation.py
       ├─ /data/services/openclaw/secrets/anthropic   (file read 0600, via shared JudgmentClient)
       └─ api.anthropic.com   (HTTPS via anthropic-python SDK, model claude-haiku-4-5-20251001)
  → DriftVerdict (PROPOSED_EDIT / JUDGMENT_REQUIRED / NO_CHANGE_NEEDED, confidence ∈ [0.0, 1.0])
```

Moment 0 of the doc-audit judgment surface, introduced by #362. **Cron-path invocation site corrected by #391**: the cron entry point is `signals/drift_event.py::DriftEventSignalSource.commit()`, which delegates to the shared helper `routing/drift_moment0.py::route_drift_event()`. The library/CLI surface `helpers/handle_drift_events.py::process_events()` delegates to the *same* routing helper but is invoked only by operator replay (`python3 -m doc_audit.helpers.handle_drift_events`) — not by the cron service.

Per mapped drift event, the routing helper assembles a `DriftInterpretationContext` (event metadata + diff + mapping rationale + current contents of each `doc_target`) and calls `drift_interpretation.interpret(client, context)`. The helper builds a cache-aware prompt (system portion ≥80% of tokens, marked `cache_control: ephemeral` per the existing `tier_classification.py` pattern — C-005), calls Anthropic via the shared `JudgmentClient` (no new SDK creation — C-004), and parses + validates the response against the E1 invariants (`verdict ∈ {PROPOSED_EDIT, JUDGMENT_REQUIRED, NO_CHANGE_NEEDED}`, `confidence ∈ [0.0, 1.0]`, `proposed_edit` present iff verdict is PROPOSED_EDIT, etc.).

Verdict routing (inside `routing/drift_moment0.py::route_drift_event()`):

- **PROPOSED_EDIT at confidence ≥0.80** → translate via `drift_to_proposed_edit.build()` to a `ProposedEdit` (`change_type='drift_derived'`, `tier='tier_b'` placeholder) and route through the existing `tier_classification` surface (Moment 1). Tier A → auto-commit; Tier B → PR; judgment → docs-debt issue. Defense-in-depth: drift-derived edits the classifier can't confidently tier go to judgment.
- **PROPOSED_EDIT or NO_CHANGE_NEEDED at confidence <0.80** → demoted to JUDGMENT_REQUIRED at the helper boundary; rationale + proposed-edit context folded into the issue body.
- **JUDGMENT_REQUIRED** → file a `[doc-audit]` issue with the LLM's specific question (not "review the diff"), per FR-006.
- **NO_CHANGE_NEEDED at confidence ≥0.80** → auto-close the drift event with a one-line summary; no GitHub issue is filed (FR-007).

Retry policy: 30s / 60s / 120s exponential backoff (FR-008). On retry exhaustion, `interpret()` raises `DriftInterpretationError`; the caller (the cron entry point `signals/drift_event.py` or the replay entry point `helpers/handle_drift_events.py`) catches it, writes a `RETRY_EXHAUSTED` ledger row, and escalates via the pre-#362 `[doc-audit]` issue path with the diagnostic block embedded in the body (FR-009). The routing helper itself never catches this exception — letting it propagate keeps fallback semantics in one place at each caller. Schema violations (malformed JSON, out-of-set `verdict`, out-of-bound `confidence`, out-of-set proposed `doc_path`) demote to JUDGMENT_REQUIRED rather than triggering retry exhaustion (C-006).

Gated by `[drift_interpretation].enabled` in `scripts/doc_audit/config.toml`. Flipping to `false` reverts to deterministic-only behavior in ≤60s (NFR-007 / FR-013) — the next tick reads the updated config and skips Moment 0 entirely.

### Doc-Audit Drift Ledger Write (#362, cron-path corrected by #391)

```
scripts/doc_audit/signals/drift_event.py (cron entry point)   →   scripts/doc_audit/routing/drift_moment0.py::route_drift_event()
scripts/doc_audit/helpers/handle_drift_events.py (replay)     →   scripts/doc_audit/routing/drift_moment0.py::route_drift_event()
  → scripts/doc_audit/output/drift_ledger.py
  → /data/services/security-monitor/logs/drift-events-ledger.jsonl   (append-only JSONL, atomic tempfile + rename)
```

Terminal write for every processed drift event. After the verdict is routed (PROPOSED_EDIT through `tier_classification`, JUDGMENT_REQUIRED via `[doc-audit]` issue, NO_CHANGE_NEEDED auto-closed, or RETRY_EXHAUSTED escalated), `routing/drift_moment0.py::route_drift_event()` calls `drift_ledger.append()` with one `AuditLedgerEntry` (data-model E3). Both the cron entry point (`signals/drift_event.py`) and the replay entry point (`helpers/handle_drift_events.py`) reach this write via the same routing helper, guaranteeing identical behavior across the two surfaces:

```
{
  "event_id": "47:2026-05-22T03:00:07Z",
  "timestamp_utc": "2026-05-22T03:00:07Z",
  "baseline": "openclaw-cron",
  "mapping_id": "openclaw-cron-drift",
  "verdict": "PROPOSED_EDIT",
  "confidence": 0.90,
  "outcome": "auto_committed",
  "doc_paths": ["docs/design/architecture/data/service-inventory.json"],
  "retry_count": 0,
  "latency_ms": 7320,
  "tier_classification_outcome": "tier_a",
  "github_issue_number": null,
  "schema_version": 1
}
```

`outcome ∈ {auto_committed, pr_filed, issue_filed, auto_closed, retry_exhausted}`. Append is atomic (tempfile + rename). The ledger is read-only consumed by the `drift_ledger` CLI subcommands (`summary`, `tail`, `triage-rate`) which back the NFR-001 operator-triage-rate metric over a configurable trailing window (default 7 days). No rotation in v1 (~3-10 entries/day at current drift volume; ~1.1k entries/year).

### Doc-Audit Audit Interpretation LLM (#400)

```
scripts/doc_audit/helpers/handle_audit_routing.py (no-proposals branch)
  → scripts/doc_audit/judgment/audit_interpretation.py
       ├─ /data/services/openclaw/secrets/anthropic   (file read 0600, via shared JudgmentClient)
       └─ api.anthropic.com   (HTTPS via anthropic-python SDK, model claude-haiku-4-5-20251001)
  → list[AuditVerdict]   (one per in-scope doc; PROPOSED_EDIT / JUDGMENT_REQUIRED / NO_CHANGE_NEEDED, confidence ∈ [0.0, 1.0])
```

Moment 0 (commit-audit surface), introduced by #400. Structural twin of `doc-audit-drift-interpretation-llm` adapted for commit-derived `Doc audit:` issues. The invocation site is `handle_audit_routing.py`'s no-proposals branch — i.e., when the deterministic pattern-matching path finds zero auto-applyable proposals AND `[audit_interpretation].enabled = true` in `scripts/doc_audit/config.toml`. The routing helper assembles an `AuditInterpretationContext` (audit issue metadata + commit SHA + commit diff + in-scope doc paths from the audit body + per-doc current contents from disk) and invokes `interpret_audit(client, context)`, which calls Anthropic ONCE PER in-scope doc via the shared `JudgmentClient` (cache-aware prompt: system portion ≥80% of tokens marked `cache_control: ephemeral` per the existing `tier_classification.py` / `drift_interpretation.py` pattern).

Per-doc verdict routing (inside `handle_audit_routing.py`):

- **PROPOSED_EDIT at confidence ≥0.80** → translate to a `ProposedEdit` and route through the existing `tier_classification` surface (Moment 1). Tier A → auto-commit; Tier B → pending-approval issue; judgment → docs-debt issue.
- **PROPOSED_EDIT or NO_CHANGE_NEEDED at confidence <0.80** → demoted to JUDGMENT_REQUIRED at the helper boundary; rationale + proposed-edit context folded into the consolidated comment.
- **PROPOSED_EDIT proposing an edit to a path NOT in the audit's in-scope list** → semantic violation → demoted to JUDGMENT_REQUIRED.
- **JUDGMENT_REQUIRED** → accumulated into a SINGLE consolidated comment posted to the audit issue (per research D3 — avoids comment noise; operator reads one comment to see all questions).
- **NO_CHANGE_NEEDED at confidence ≥0.80 across ALL in-scope docs** → auto-close the audit issue with a summary comment listing the docs as "clean per LLM check" (FR-008).
- **NO_CHANGE_NEEDED at confidence ≥0.80 for SOME docs but ANY doc is JUDGMENT_REQUIRED** → audit stays open with the consolidated comment (FR-009).

Per-doc isolation: retry exhaustion on doc N does NOT prevent docs N±1 from being evaluated. The helper emits a synthetic JUDGMENT_REQUIRED verdict (`confidence=0.0`, `rationale="LLM retry exhausted"`) for the failed doc and continues. Catastrophic per-audit failures fall back to the pre-#400 no-proposals path (lock release + "no automatable edits" comment from the today-merged `handle_audit_routing` fix).

Gated by `[audit_interpretation].enabled` in `scripts/doc_audit/config.toml`. Flipping to `false` reverts to the pre-#400 no-proposals path in ≤60s (FR-013) — the next tick reads the updated config and skips Moment 0 entirely. The deterministic pattern-matching path (when proposals IS non-empty) is unaffected per spec C-002.

Weekly audits (no triggering SHA, empty diff) skip Moment 0 entirely (C-006) — existing weekly behavior preserved.

### Doc-Audit Audit Ledger Write (#400)

```
scripts/doc_audit/helpers/handle_audit_routing.py
  → scripts/doc_audit/output/audit_ledger.py
  → /data/services/openclaw/state/doc_audit/audit-events-ledger.jsonl   (append-only JSONL, atomic tempfile + rename)
```

Terminal write for every in-scope doc evaluated by `audit_interpretation`. One row per (audit_issue, doc_path) pair — i.e., a single audit with 5 in-scope docs produces 5 ledger rows. After the verdict is routed (PROPOSED_EDIT through `tier_classification`, JUDGMENT_REQUIRED accumulated into the consolidated comment, NO_CHANGE_NEEDED auto-closed when all docs clean, or RETRY_EXHAUSTED escalated), `handle_audit_routing.py` calls `audit_ledger.append(entry)`:

```
{
  "audit_issue": 412,
  "doc_path": "docs/design/architecture/data/service-inventory.json",
  "verdict": "PROPOSED_EDIT",
  "confidence": 0.90,
  "outcome": "auto_committed",
  "retry_count": 0,
  "latency_ms": 5840,
  "tier_classification_outcome": "tier_a",
  "timestamp_utc": "2026-05-23T17:42:00Z",
  "schema_version": 1
}
```

`outcome ∈ {auto_committed, pr_filed, judgment_required_posted, auto_closed, retry_exhausted}`. Note `judgment_required_posted` replaces drift's `issue_filed` because audit appends a comment to the EXISTING audit issue rather than creating a new one (per spec D1). The ledger is consumed by the `audit_ledger` CLI subcommands (`summary`, `tail`, `triage-rate`) which back the NFR-001 operator-triage-rate metric (target ≤30%). No rotation in v1.

### Doc-Audit Cutover #362 Issue Close (#362)

```
Operator (Kent) → scripts/doc_audit/helpers/cutover_362.py
  → gh issue list --search 'is:issue is:open label:status/needs-triage "[doc-audit]" in:title'
  → per match: gh issue comment + gh issue close
  → /data/services/security-monitor/.drift-events.cursor   (reset to 0)
  → ~/.config/doc-audit/cutover-362.done   (sentinel marker)
```

One-shot operator-driven backlog cutover that bridges from the pre-#362 deterministic-only pipeline into the new Moment 0 pipeline. Invoked manually post-deploy (Quickstart §3 of the mission's `quickstart.md`). Behavior:

1. Check marker `~/.config/doc-audit/cutover-362.done` — if present and `--force` not set, exit 0 (idempotent no-op).
2. Query GitHub for the 13 known pre-#362 `[doc-audit]` P3 issues (#351-#360, #368-#370). For each: post a comment noting the new pipeline will reprocess the underlying drift event, then close.
3. Reset the drift-events cursor at `/data/services/security-monitor/.drift-events.cursor` to `0` (calls `handle_drift_events --reset-cursor` or writes `0` directly) so existing piled-up drift events get reprocessed via Moment 0 on the next tick.
4. Write the sentinel marker file with `mission`, `mission_id`, `run_at_utc`, `closed_issues`, `cursor_reset_to`.

Identity for the GitHub mutations: `kg-felix-bot` (classic PAT, via `gh` CLI subprocess). `--dry-run` prints intent without mutations. The marker file is permanent — leave it in place as historical record per Quickstart §8.

### Doc-Audit Cleanup #391 Issue Close (#391)

```
Operator (Kent) → scripts/doc_audit/helpers/cleanup_391.py
  → per static issue (#378-#390): gh issue comment + gh issue close → api.github.com
  → ~/.config/doc-audit/cleanup-391.done   (sentinel marker)
```

One-shot operator-driven cleanup that closes the 13 broken-pipeline `[doc-audit]` artifact issues (#378-#390) filed by the broken pre-#391 pipeline replay on 2026-05-22T22:28 UTC. Structurally identical to the #362 cutover script with two deliberate omissions:

1. **Static issue list** — no `gh issue list` query; the 13 issue numbers are baked into the module at code-write time.
2. **No cursor reset** — the fixed pipeline at `signals/drift_event.py` processes subsequent drift events via Moment 0 naturally; we do not re-replay.

Behavior:

1. Check marker `~/.config/doc-audit/cleanup-391.done` — if present and `--force` not set, exit 0 (idempotent no-op).
2. For each of the 13 known artifact issues (#378-#390): post a closing comment noting the fix site (`signals/drift_event.py` via `routing/drift_moment0.py`), then close. Per-issue failures are tolerated; the script continues with the remaining issues.
3. Write the sentinel marker file with `mission`, `mission_id`, `run_at_utc`, `closed_issues`.

Identity for the GitHub mutations: `kg-felix-bot` (classic PAT, via `gh` CLI subprocess). `--dry-run` prints intent without mutations. The marker file is permanent — leave it in place as historical record.

### Main-Session Rotation #374 (post-AGENTS.md deploy)

```
Operator (Kent) → ssh office2-claude
  → python3 ~/kg-automation/scripts/openclaw/helpers/rotate_main_session.py
  → /home/claude/.openclaw/agents/main/sessions/   (rename *.jsonl → *.jsonl.reset.<timestamp>)
  → ~/.config/openclaw/main-rotation-<timestamp>.done   (marker)
```

One-shot operator-driven session rotation that forces the OpenClaw **main** agent to re-load `/data/services/openclaw/data/AGENTS.md`. The cached system prompt in any already-running session would otherwise mask the new content; only the next-started session sees changes. This helper renames every active `<uuid>.jsonl` under the main agent's sessions directory to `<uuid>.jsonl.reset.<timestamp>` (the existing OpenClaw rotation convention), guaranteeing the next `openclaw agent --agent main` invocation starts fresh.

Wraps as step 4 of the 5-step cutover in [`openclaw-agent-setup.md`](<../../runbooks/openclaw-agent-setup.md>) §"Cutover sequence for main-agent AGENTS.md changes (post-#374)" (pull → deploy → verify size → rotate → smoke-test). Behavior:

1. List active `*.jsonl` files in `/home/claude/.openclaw/agents/main/sessions/` (skip already-rotated `.reset.*` artifacts).
2. For each active session: rename to `<uuid>.jsonl.reset.<timestamp>` where the timestamp is `YYYY-MM-DDTHH-MM-SS.mmmZ` (hyphens, not colons; matches the existing auto-rotation pattern on office2; millisecond precision).
3. Write the marker at `~/.config/openclaw/main-rotation-<timestamp>.done` recording `mission`, `run_at_utc`, and the list of rotated session basenames.

Naturally idempotent — each call produces a uniquely-timestamped marker and reset suffix, so re-runs simply rotate whatever sessions have started since the last run (typically zero if no traffic). `--dry-run` prints intent without mutations. `--force` is reserved for future use.

### Signal Extraction → GitHub (#490, signal-driven-monitoring-haiku-gate)

```
felix-core-digest.timer (15-min)
  → felix-core-digest.service (oneshot, two chained ExecStart)
      → summarize.py        (existing — agent-log digest)
      → tick.py             (NEW — deterministic signal extraction)
           → /tmp/openclaw/openclaw-*.log                                (read)
           → /data/services/openclaw/felix-core-digest-signals/state/    (per-signal counters, atomic write)
           → scripts/openclaw/agents/main/felix-file-issue.py            (subprocess on threshold cross)
                → gh issue create (kg-felix-bot PAT)
           → /data/services/openclaw/felix-core-digest-signals/last-tick.json   (atomic write)
           → /data/services/openclaw/felix-core-digest-signals/signals-ledger.jsonl   (append)
```

Deterministic OpenClaw-log signal extraction with threshold-driven GitHub issue filing. **No LLM is in this path** (NFR-003). Replaces the prior heartbeat-driven LLM-judged filing path for the named signal classes defined in `scripts/openclaw/observation/signals/config.toml` (initial set: `whatsapp_creds_restore`, `web_watchdog_reconnect`, `agent_unhandled_error` — FR-006). Novel patterns continue to route through the heartbeat gate (next section).

Behavior per tick:
1. `summarize.py` runs first (existing agent-log digest pass). If it exits non-zero, `tick.py` does **not** run (systemd `Type=oneshot` semantics).
2. `tick.py` reads `/tmp/openclaw/openclaw-*.log` covering the rolling window per signal source.
3. Per signal: increment counters, compare against `cycle_threshold` / `rolling_threshold`.
4. On threshold cross AND no matching open issue in the dedup window (FR-002): invoke `felix-file-issue.py` to file a new issue with template-compliant body (FR-003) under the `kg-felix-bot` identity. Log excerpts are credential-redacted per C-005.
5. Persist per-signal counters atomically (FR-004); cold-start logic re-reads recent log windows before trusting state.
6. Write `last-tick.json` (structured health signal — primary input to the heartbeat gate) and append one row per filing to `signals-ledger.jsonl` (audit trail backing NFR-004).

Signal definitions are edit-without-code-changes (FR-005) — operator edits `signals/config.toml`, commits, deploys; next cycle picks them up.

### Heartbeat Gate → Main Agent (#490 origin; #676 determinized the decision)

```
felix-heartbeat-gate.timer (30-min, +5-min boot offset)
  → felix-heartbeat-gate.service (oneshot)
      → scripts/openclaw/heartbeat_gate/run.py
           → /data/services/openclaw/felix-core-digest-signals/last-tick.json   (read — primary input)
           → /data/services/openclaw/data/HEARTBEAT.md                          (read — contract file, FR-010)
           → decide_deterministic(context)   (pure stdlib rule — NO LLM, NO Anthropic call, #676)
           → openclaw system event --mode now   (subprocess, ON ESCALATE_TO_SONNET or fallback only)
           → /data/services/openclaw/felix-heartbeat-gate/last-gate-decision.json   (atomic write)
           → /data/services/openclaw/felix-heartbeat-gate/gate-ledger.jsonl    (append, gate_*_tokens=0)
```

Deterministic routing gate that fronts OpenClaw's heartbeat. The gate decides whether each 30-minute tick needs to wake the expensive Sonnet main-agent path; on the steady state it does not. **As of #676 the decision is a pure Python rule over the already-deterministic novelty markers — no Haiku/Anthropic call in the tick hot path** (the routing prompt's boolean contract, validated 0 missed / 0 over against 1748 historical ticks). The Anthropic key is no longer read on this path.

Per tick, the gate returns one of:
- **HEARTBEAT_OK** — nothing to do (silent tick, no escalation, no contract task).
- **LOG_AND_SKIP** — observable but doesn't require action this tick.
- **ESCALATE_TO_SONNET** — a novelty marker is present, `HEARTBEAT.md` has tasks, or the tick recorded errors. Gate invokes `openclaw system event --mode now` exactly once (FR-008), wakes the existing Sonnet 4.6 main-agent path with the gate's deterministically-built reason as context.

**Failure handling (FR-011)**: any failure loading the context or computing the decision triggers the fallback path — same `openclaw system event --mode now` invocation, with `fallback_invoked: true` recorded in `last-gate-decision.json`. Observation is **never silently dropped**.

**Contract semantics (FR-010)**: the gate honors the existing `HEARTBEAT.md` "empty = skip" rule. Scheduled tasks in the contract file are executed (cheap-tier where feasible, escalated when judgment is required) — behavior indistinguishable from the pre-#490 path from the contract author's perspective.

**Cutover dependency (Tier 2)**: when this gate goes live, OpenClaw's internal heartbeat must be disabled (`openclaw system heartbeat disable`) to avoid double-fire. Rollback re-enables it. See [`docs/runbooks/signal-driven-monitoring-ops.md`](<../../runbooks/signal-driven-monitoring-ops.md>) for the full cutover procedure including the Restic-backup precondition.

The 5-minute `OnBootSec` offset (vs felix-core-digest's `OnBootSec=3min`) avoids lockstep contention on boot.

### Inbox classification and calendar routing (inbox-calendar-and-aspiration-routing-01KTHHXS)

Extends the `felix-admin-capture` classifier vocabulary to route calendar
events, aspirations, and Someday items out of the Vikunja-only path used for
plain todos. Three JSON flow entries cover the new edges; refer to
[`data/data-flows.json`](<./data/data-flows.json>) by id for the canonical
machine-readable form.

- **`inbox-calendar-create` — Flow A** (rewired by #699, RFC #681 calendar
  phase; closes #679): complete calendar events now reach the calendar
  **inline** — no agent-to-agent hop. Capture classifies the note and
  extracts the natural-language fields, then runs one deterministic command
  (`route_calendar_event --create`) that validates the fields, assembles the
  create envelope, and invokes the **Felix calendar helper**
  (`scripts/google/calendar_helper.py`) in-process. The helper talks to the
  Google Calendar API **directly** via `google-api-python-client` using the
  personal-account credential (`felix-google-personal-calendar`) — **not**
  through `gog` and **not** through Felix main. Default account `personal`
  (`kentgale@gmail.com`), default calendar `primary`; the envelope may
  override per event. No Vikunja todo is created. (Previously, per #679, this
  delegated to Felix main → `gog calendar create`, which silently failed on
  the haiku capture agent.)
- **`inbox-calendar-clarification-loop` — Flow B**: incomplete calendar
  events trigger a single WhatsApp clarification question (`--create` returns
  `needs_clarification` with the missing fields). Capture persists the
  deferred payload to a pending-calendar-clarifications state file (24h
  timeout sweep cleans up stale entries). When Kent replies, the reshaped
  **judgment-only** `felix-admin-calendar` agent reads the open clarification,
  merges the reply into the deferred payload, re-validates, and issues the
  create via the **calendar helper** directly against the Google Calendar API
  — no longer `gog calendar create`, and it holds no gog calendar skill. One
  question per cluster — capture never silently guesses. This path still
  involves `felix-admin-calendar`, but only via a separate inbound message
  from Kent (Kent → agent), which is not capture → agent delegation.
- **`inbox-aspiration-to-journal` — Flow C**: aspirations and musings are
  appended to the dated journal entry at
  `~/second-brain/notes/08-Journal/Journal YYYY-MM-DD HHmm.md`. No Vikunja
  todo, no gog or main delegation. The dated journal is the canonical
  destination for non-actionable reflections.

Someday items continue to flow into the existing Vikunja path; the new
behavior is that capture resolves the target project by name (Someday)
rather than relying on a hard-coded project id. This keeps the routing
table tolerant of future project renames.

### whatsapp-dm-reply (bidirectional DM-initiated reply path)

Restored as part of mission
`restore-whatsapp-dm-reply-delivery-01KTVVHH` (#588), this flow models the
inbound→reply round-trip for operator DMs to Felix's WhatsApp number
(`+16179300916`). An inbound DM is accepted by the openclaw-gateway's
WhatsApp channel (`allowlist` policy, operator number only), which creates a
session keyed `agent:main:whatsapp:direct:+16179300916` (the `v2026.5.28+`
per-channel-peer scoping introduced upstream) and starts an `embedded_run`
for the main agent. The main agent classifies the DM intent and, where
appropriate, delegates to a `felix-admin-*` sub-agent (habits, tasker,
escalation, calendar, capture) via openclaw-agent dispatch. The reply text
returned through the `embedded_run` completion path reaches the
channel-send subsystem, and the gateway dispatches the reply via the
WhatsApp plugin back to the originating DM thread within seconds. A typing
indicator fires for the duration of the agent run.

This is distinct from the cron-driven announce-mode delivery path used by
habits morning checks and escalation alerts (which is fire-and-forget, not
reply-shaped). It is also distinct from inbox-capture's calendar
clarification round-trip — that flow shares the same channel-send substrate
but is driven by a state-file timeout sweep, not by an inbound DM.

The operational invariant is captured by the `embedded_run` lifecycle
contract: every `embedded_run:started` must be followed by
`embedded_run:ended` via `clearActiveEmbeddedRun`. Failing to call
`clearActiveEmbeddedRun` causes the session to enter the stuck-recovery
path after ~378 s, the run is aborted, and no reply is dispatched — this
was the regression #588 was filed to address. Authoritative JSON: see
`flows[?name=whatsapp-dm-reply]` in
[`data/data-flows.json`](<./data/data-flows.json>). Lifecycle contract
(in-mission, may relocate post-merge):
`kitty-specs/restore-whatsapp-dm-reply-delivery-01KTVVHH/contracts/embedded-run-lifecycle.md`.
Troubleshooting: see the DM-reply section of
[`docs/runbooks/openclaw-agent-setup.md`](<../../runbooks/openclaw-agent-setup.md>).

### Felix-deployer ntfy egress (felix-deployer-ntfy-failure-notifications-01KTZ76F, #595)

```
felix-deployer (office2) → HTTPS POST https://ntfy.sh/<topic> → Kent (ntfy phone app)
```

Outbound HTTPS POST from the felix-deployer applier to ntfy.sh whenever a queued
deploy manifest fails apply (any phase). Wire shape per
[`kitty-specs/felix-deployer-ntfy-failure-notifications-01KTZ76F/contracts/ntfy-notification-v1.md`](<../../../kitty-specs/felix-deployer-ntfy-failure-notifications-01KTZ76F/contracts/ntfy-notification-v1.md>):
title `felix-deployer failed: <manifest_name>`, body carries phase + tier +
head SHA prefix + failed-at ISO timestamp + redacted error summary (≤500 chars,
secrets redacted BEFORE truncation). Curl `--max-time 10`.

**Substrate rationale**: chosen for failure-mode independence from openclaw/WhatsApp
— a deploy failure that breaks the openclaw or WhatsApp paths must not also break
the operator notification. Mirrors the security-monitor precedent. Failure isolation
invariant: a dispatch error never crashes the applier tick; the on-disk failure
record in `deploys/failed/<manifest>/` remains the source of truth.

The private topic value is provisioned out-of-band on office2 at
`/home/claude/.config/felix-deployer/env` and exported into the
`felix-deployer.service` process environment via `EnvironmentFile=-`. If the
file is missing, the dispatcher returns `LibResult(ok=False, error_code="NTFY_MISSING_TOPIC")`
without invoking curl. See
[`scripts/deploy/felix-deployer/env.sample`](<../../../scripts/deploy/felix-deployer/env.sample>)
for the operator setup procedure.

This egress flow **replaces** the broken openclaw-cron WhatsApp DM dispatch
that shipped with the parent mission (`pull-based-deploy-pipeline-01KTYQQS`,
#136). The original DM path assumed openclaw 2026.6.5 CLI flags
(`--payload-file`, `--payload-template`, `--kind`, `--schedule manual`) that do
not exist; the applier shipped live on office2 with the notify path silently
failing.

### Felix-deployer installed-file report (#1072)

```
<entrypoint> --apply → $FELIX_DEPLOY_INSTALLED_REPORT (temp JSONL, felix-deployer's tmp) → lib.apply reads it
→ rebaseline.baselines_for_installed_report → rebaseline-pending.json expected_baselines
```

A local, same-user file handoff inside one felix-deployer tick on office2. The
apply gate creates a fresh `felix-installed-report-*` temp directory, passes its
path to `--apply` only, reads the JSONL back and deletes the directory. Library
installers (`scripts/deploy/lib/userunits.py`) append one `{source, dest}` line
per file they wrote. felix-deployer maps entries to security-monitor baselines
only with proof (source inside the checkout, destination under the surface's
`host_paths`), folds them into the pending rebaseline token, and logs a
`rebaseline_reported` event. Nothing leaves the host; the file never outlives
the tick. Contract:
[`kitty-specs/deploy-runtime-installed-report-01M4ZP8E/contracts/installed-report.md`](<../../../kitty-specs/deploy-runtime-installed-report-01M4ZP8E/contracts/installed-report.md>).

### Felix-deployer rebaseline episode hold and deferred stamp (#1164)

```
read-only audit → rebaseline.reconcile → rebaseline-pending.json (episode fields, awaiting_stamp)
final outcome → rebaseline-stamp-pending.json → _tick stamps deploys/applied/<NNNN>-<name>.yaml → git commit → ack_stamp
```

Local state on office2, owned by the rebaseline engine (`rebaseline.py`); the
tick never writes either file. Drift outside the expected set opens an
**episode** in the pending token (`episode_since_utc`, `episode_unexpected`)
and is held as `unexpected_held` for about 15 minutes (a 14-minute window,
`CONFIRM_WINDOW_SECONDS = 840`) from that first observation, or from the
token's `pending_since_utc` when the token is still fresh (one shared deadline
with the audit's push suppression).
The start never moves while the episode is open; only a clean audit closes it.
Held baselines are recorded in `pinned_unexpected` for the token's life.
`expected_drift.py` (the #862 push filter) withholds the audit push while an
audited deploy's pending rebaseline is fresh (younger than the window, no
episode open yet) or its unexpected drift is held inside the window;
felix-deployer's window alert is the authority and pushes resume after the
window. It never treats a pinned baseline as expected.

Applied records on non-final ticks queue in the token's `awaiting_stamp`. On a
final outcome the engine merges the targets and their `rebaseline:` block
(with `held_then_cleared` / `held_since_utc` when an episode cleared) into
`/data/services/felix-deployer/state/rebaseline-stamp-pending.json` with an
atomic write, and only then updates the token: it deletes the token on
`completed` or `cleared_clean`, and on `unexpected_drift` or `failed` keeps it
and clears only its `awaiting_stamp`. The tick stamps the records in
one commit, then calls `ack_stamp()` for the records it committed; failed
targets stay. Every tick retries a leftover file after the git pull, before the
queue (so the stamp commit sits on top of the post-pull head), and a record already
carrying the annotation is acknowledged without a commit. Nothing leaves the
host. Contract:
[`kitty-specs/rebaseline-cutover-writer-pause-01M8Q5VN/contracts/rebaseline-lifecycle-v2-delta.md`](<../../../kitty-specs/rebaseline-cutover-writer-pause-01M8Q5VN/contracts/rebaseline-lifecycle-v2-delta.md>).

### Unified Alert Bus — Shared Emit (#701, ledger #706)

```
any Felix producer → scripts/common/alert_bus.emit(Alert)
  → scripts/common/alert_bus/delivery.py (curl POST) → https://ntfy.sh/<canonical topic>   (one canonical thread)
  → scripts/common/alert_bus/ledger.py → /data/services/alert-bus/ledger/<YYYY-MM-DD>.jsonl   (append, fcntl-locked)
```

The **single canonical alert stream** (INV-003) every Felix producer emits
through — no component keeps its own ntfy/curl code (SC-006). `emit()` is the
sole public entry point and **never raises**: all delivery failures surface as
`AlertResult(ok=False, reason=…)`. Delivery resolves one canonical topic from
`FELIX_ALERT_NTFY_TOPIC` (blank → `NTFY_MISSING_TOPIC`, no POST attempted) and
POSTs the rendered body via `curl` (`--max-time 10`); no auth header — ntfy
topics are public-subscribe and security is topic secrecy (FR-005). Severity
(`info`/`warn`/`error`/`critical`) maps to ntfy Priority + Tags.

After delivery, `emit()` appends one record — the redacted `Alert` plus the
`AlertResult` delivery outcome — to the durable, date-partitioned **#706
ledger**. This is best-effort and fail-safe: it records the fault **even when
ntfy delivery failed** (a failed POST is still a recorded fault), holds
`fcntl.LOCK_EX` so concurrent emitters can't tear a record, redacts with the
exact renderer helper (never holds secrets the alert wouldn't), and a ledger
problem never changes the returned `AlertResult` or raises. Files are pruned past
30 days. The three migrated ntfy emitters (felix-deployer, security-monitor,
felix-health-check) plus the two Foundation-1 scanners below all emit here. See
the pattern doc [`observability-and-alerting.md`](<./observability-and-alerting.md>)
and the how-to [`alerting.md`](<../../runbooks/alerting.md>).

### felix-canary — Component-Health Canary (#327)

```
felix-canary.timer (15-min) → felix-canary.service (oneshot, Type=oneshot)
  → python3 -m scripts.canary.run --once
       → docs/design/architecture/data/service-inventory.json   (read — health_checks + status per service-type entry)
       → per component: pointer/state files it references (e.g. last-backup.json)   (read — freshness probe)
       → scripts.canary.health.evaluate (ADR-0006: status gates health — gate-before-probe)
       → scripts.canary.dedup.decide (component_id → last_outcome/last_emitted; 6h re-remind)
       → scripts/common/alert_bus.emit(Alert)   (#701 bus — only emitting outcomes)
  → /data/services/felix-canary/ledger/<YYYY-MM-DD>.jsonl   (append — one line per component per tick, every outcome)
  → /data/services/felix-canary/state/last-tick.json        (atomic write — aggregate tick-signal, FR-010)
  → /data/services/felix-canary/state/dedup.json            (atomic write — dedup state)
felix-canary.service OnFailure=felix-canary-onfailure.service
  → scripts/common/alert_bus.sh emit   (out-of-band ERROR only on runner-level non-zero exit, SC-006)
```

The deterministic component-health scanner (Foundation 1 / Epic #516). **No LLM
in the tick path** (0 tokens/tick, NFR-003). It reads every service-type entry's
declared `health_check` from `service-inventory.json`, gates on ADR-0006 declared
`status` (only `active`/`running` are probed — a `suspended` component is
recorded `suppressed` and never emits, the single suppression rule), computes a
health outcome (`healthy`/`stale`/`failed`/`unknown`), and routes emitting
outcomes through dedup to the **#701 bus** with `source = felix-canary:<component_id>`.

A component becomes monitored purely by declaring a `health_check` — there is no
separate registry file. A live component with no usable check is surfaced as a
**coverage `gap`** (no-silent-drop), not skipped. **Fail-open:** one component's
probe fault becomes an `unknown` ledger line + an `errors[]` entry and the pass
continues; a completed pass exits 0 even with unhealthy components. A non-zero
**process** exit is reserved for a runner-level fault (inventory unreadable,
state dir unwritable) — that fires the `OnFailure=` shim, a crash detector
`felix-trust-scan` lacked. **Dedup:** keyed on `component_id` + `last_outcome`, so
any transition emits (incl. recovery INFO); `failed`/`stale` page immediately then
once per 6h window; `unknown`/`gap` are recorded but page only once persistent
past the window. The runner registers itself as a canary citizen via its
`last-tick.json` freshness pointer (affirmative `key_ledger` since #1063). The
watcher is watched by `felix-health-check`'s dead-man's switch (flow
`felix-health-check-coverage`, #1063); whole-host silence remains open (#1069). Deploy: manifest `deploys/queued/0017-felix-canary-registry.yaml`
(entrypoint `scripts/deploy/deploy-felix-canary.py`, verify-before-enable per
#703/#711). Ops: [`canary-registry-ops.md`](<../../runbooks/canary-registry-ops.md>);
contract [ADR-0006](<./adr/0006-felix-component-lifecycle-status-contract.md>);
pattern [`observability-and-alerting.md`](<./observability-and-alerting.md>).
The crash-loop stage each pass runs (#1133) is recorded as its own flow,
`felix-canary-crash-loop`, below.

### felix-canary-crash-loop — Crash-Loop Detection Stage (#1133, planned)

```
felix-canary pass (flow felix-canary, after inventory components + coverage gaps)
  → scripts/canary/crash_loop_config.json                    (read — strict validation; invalid → all scopes unknown)
  → flock /data/services/felix-canary/state/crash-loop.lock  (exclusive, non-blocking; busy → stage skipped, crash_loop:locked)
  → /data/services/felix-canary/state/crash-loop.json        (read — fail-safe: missing/corrupt loads empty)
  → /proc/sys/kernel/random/boot_id                          (read — host generation)
  → systemctl list-units + systemctl show -p Id,Restart,NRestarts,…          (scope system, unprivileged)
  → systemctl --user list-units + show (claude's own manager)               (scope user)
  → docker ps -aq --no-trunc + docker inspect --format '<5 fields>'          (scope container; nonexistent DOCKER_CONFIG,
                                                                               DOCKER_HOST=unix:///var/run/docker.sock)
       → scripts.canary.crash_loop.evaluate_tick   (tick-counting rule + per-unit episode state machine)
       → _route: crash-loop:system / crash-loop:user / crash-loop:container   (healthy | unknown "could not check: …")
       → scripts/common/alert_bus.emit(Alert)   (≤ 3 individual + 1 aggregate per tick; no retry)
  → /data/services/felix-canary/ledger/<YYYY-MM-DD>.jsonl    (append — scope lines, event lines)
  → /data/services/felix-canary/state/crash-loop.json        (atomic write after emit)
```

**Status: planned.** The code ships with mission
`crash-loop-unit-alerting-01M858E8`, and the flow becomes live when `deploys/queued/crash-loop-unit-alerting.yaml` is
applied after Kent approves the merge to main. Its `status` in
`data-flows.json` flips to `active` then.

A `Restart=always` unit that loops never reaches `failed`, so the canary's
"is it active" probes miss it. This stage reads the **persistent restart
counters** instead: systemd `NRestarts` and docker `RestartCount`. They survive
the loop, so a loop that starts and ends between two 15-minute ticks still shows
as a rise. **Detection only**: nothing is restarted or stopped. **No LLM.**

- **Reads.** Three scopes, all unprivileged: loaded system services and the
  `claude` user manager's services whose `Restart=` is not `no`, and containers
  whose restart policy is not `no`, minus the ignore list. One deadline of 6 s
  covers all three scopes, and each command gets at most 3 s. **Docker isolation:**
  every docker command runs with `DOCKER_CONFIG` set to a directory that cannot
  exist (`/proc/nonexistent-felix-canary-docker-config`), so the CLI loads no `config.json` and
  no registry credential, and the read writes nothing.
  `DOCKER_HOST` is pinned to the local socket and `DOCKER_CONTEXT` is unset.
  `--format` limits what the CLI prints, not what it fetches: the CLI retrieves
  the full inspect object from the daemon, and the canary process receives only
  the five formatted fields.
- **Decision.** It counts ticks, not time (Kent's ruling, 2026-11-24). Each
  unit's counter is compared with its value at the previous complete tick. It
  pages when the counter **rose by 3 or more** since that tick, or **rose (by 1
  or more) on 2 consecutive ticks**. One episode per unit: an alert, then a
  re-remind when the trigger holds again on a tick at least 24 ticks (about
  6 h) after the last page, then `cleared` after 2 quiet ticks. First sight, a
  counter decrease, a container-ID change and a reboot (boot-ID change) set a
  new baseline and never alert. Timestamps appear in alert text and the ledger
  for information only; none is a decision input.
- **Writes.** Scope health goes through the canary's own dedup path as
  components `crash-loop:<scope>`. Events go to the #701 bus, at most 3
  individually plus one aggregate per tick. The canary ledger gets one line
  per scope per tick and one per event; a rise that does not meet the rule
  writes no line. The state file is written atomically after emit. `last-tick.json` keeps its key set.
- **Fault isolation.** An unexpected fault in the stage is recorded in
  `errors[]` as `crash_loop:<Exc>:<msg>`, and every other component is still
  evaluated.

Ops: [`canary-registry-ops.md` § Crash-loop detection](<../../runbooks/canary-registry-ops.md#crash-loop-detection>);
contract `kitty-specs/crash-loop-unit-alerting-01M858E8/contracts/crash-loop-alert.md`.

### felix-trust-scan — Trust / Cron-Drift Detection (#683)

```
felix-trust-scan.timer (15-min) → felix-trust-scan.service (oneshot)
  → python3 -m scripts.trust.run_trust_scan --json
       → cron-drift detector (live crons vs approved-cron baseline)
       → completion-assertion verifier (asserted-done vs actual artifact, e.g. Vikunja task exists)
       → scripts.trust.state.reconcile (fingerprint → first_seen/last_seen/last_alerted; 24h re-alert)
       → scripts/common/alert_bus.emit(Alert)   (#701 bus — to_alert findings + drift_resolved)
  → /data/services/trust/state/seen-findings.json        (atomic write — seen-findings + cadence)
  → /data/services/trust/state/assertion-watermark.json  (atomic write — per-file verified offset)
```

The trust-drift **sibling** scanner (the first instance of the deterministic-
scanner pattern; the canary above is the second). Different domain — it watches
*trust* (rogue/unapproved crons via a baseline diff, and fabricated completion
assertions) rather than component *health* — but the same shape: a systemd
`--user` 15-min oneshot, no LLM in the tick path, emitting only through the
shared **#701 bus** (`scripts/common/alert_bus.emit`). Alert cadence: first
observation alerts immediately; a persisting finding re-alerts every 24h; a
previously-seen finding that disappears emits a low-priority `drift_resolved` and
is dropped from state. Cron fingerprints fold in the baseline hash so a baseline
edit re-evaluates every **cron** finding; assertion and unit-drift fingerprints do
not depend on the baseline (#1130). **Timer mode always exits 0** — finding drift is
expected signal, never a process failure; each sub-scan is wrapped so a fault in
one never aborts the other. A failed emit reverts the finding's `last_alerted` so
it stays due next scan (no lost alert). Siblings share the *bus*, not the scanner
(DEC-007). Ops: [`trust-reporting-detector.md`](<../../runbooks/trust-reporting-detector.md>);
pattern [`observability-and-alerting.md`](<./observability-and-alerting.md>).

### Felix → Vikunja v2 task writes and rule reads (#1111)

Authoritative: the `vikunja-occurrences-read`, `vikunja-occurrences-preview`,
`vikunja-task-create-v2`, `vikunja-task-field-update`,
`habits-manage-pause-resume-remove`, `habits-schedule-drift-check`,
`sync-seed-ledger` and `vikunja-rule-inventory-repair` entries in
[`data/data-flows.json`](<./data/data-flows.json>).

On the RRULE fork (v2.8.0-rrule.4 and later) a v1 `POST /api/v1/tasks/{id}` replaces the
whole task and strips its rule, and v1 `PATCH` answers 405. Every Felix task-field
write therefore goes through `VikunjaClient.patch_task` (`PATCH /api/v2/tasks/{id}`,
RFC 7396 merge patch of only the changed keys) and is read back over
`GET /api/v2/tasks/{id}`. The configured base URL stays `/api/v1`; the client derives
`/api/v2` from it. List reads, comments and label attach stay on v1.

```
habits/record_completion ─┐
escalation/record_completion ─┤
habits/set_due_dates ─────────┤
habits/sweeper (day-specific) ┤      PATCH /api/v2/tasks/{id}  (+ GET readback: rule,
habits/manage_habit ──────────┼──►   repeats_from_current_date, reminders unchanged)
intake/apply_reply ───────────┤
vikunja/update_task ──────────┤
vikunja/rule_repair (operator)┘
vikunja/create_task ───────────────► POST /api/v2/projects/{id}/tasks (+ readback: same rule)
habits/sweeper ────────────────────► GET /api/v2/tasks/{id}/occurrences?count=1   (tasks.occurrences)
vikunja/preview_rule, record_completion (UNTIL rules)
                   ────────────────► POST /api/v2/tasks/occurrences/preview      (tasks.occurrences_preview)
habits/schedule_loader --check-live, rule_inventory ─► GET /api/v2/tasks/{id}   (read-only)
felix-vikunja-sync ────────────────► /data/services/openclaw/state/sync/seed-ledger.jsonl ─► rule_inventory --seed-ledger
rule_repair ───────────────────────► /data/services/openclaw/state/vikunja-repair/<run_id>/
```

- **Agents do not write tasks.** The escalation, habits and tasker agent docs and the
  `vikunja-api` skill route every write through these helpers.
- **Pause (FR-026).** `manage_habit pause|resume` adds or strips the `(PAUSED) `
  description prefix through `update_task`; `remove` is `end_series` (rule cleared,
  then done), never a delete. The morning list sees a pause through the sync cache
  (within ~5 minutes, and only after the first sync cycle following deploy, when
  cache entries first carry `description`); the sweeper reads each habit live once
  per tick before its first write.
- **Token.** `vikunja-api-kent` needs `tasks.occurrences` and
  `tasks.occurrences_preview`; the re-issue is pending Kent
  ([credentials-and-secrets.md](<./credentials-and-secrets.md>)).

### Task-Intake Validation Loop (#749; folds in #750)

```
felix-admin-capture (each inbox tick, AFTER route_and_finalize)
  → scripts/intake/scan_inbox.py            (kent READ via vikunja-api-kent, ADR-0007; Inbox id via #748 seam; no LLM)
       → Vikunja GET /tasks/all             (enumerate not-done Inbox tasks; classify Tier-1)
       → /data/services/openclaw/state/intake/digests/intake-<digest_id>.json  (immutable record)
       → …/intake/latest.json                                                  (newest-digest pointer)
       → …/intake/intake-tick-<ET-date>.json (+ intake-tick-latest.json)       (FR-014 observability)
  → Kent (WhatsApp)                          (ONE numbered digest of incomplete tasks + missing fields)

Kent (WhatsApp reply, compact shorthand) → Felix main
  → …/intake/latest.json + digest records    (content-based correlation: line-# set + title evidence, 48h)
  → scripts/intake/apply_reply.py            (deterministic parse via shorthand.py; seam resolution)
       → Vikunja PATCH /api/v2/tasks/<id> + v2 readback; v1 label PUT/DELETE; end_series for q:eliminate on a recurring task   (vikunja-api-kent; #1111)
       → …/intake/intake-apply-<ET-date>.jsonl      (append-only ApplyResult ledger)
  → Kent (WhatsApp)                          (per-line confirmation)
```

The **Tier-1 task-intake validation loop** the #714 reset deferred to this
integration epic. It rides the existing inbox crons (no separate schedule): after
`route_and_finalize`, the scan enumerates not-done Vikunja Inbox tasks and flags
any that are **Tier-1-incomplete** — lacking a working project (≠ Inbox), a
friction label `f:1-3`, or an Eisenhower quadrant `q:*` (`f:4-overload` is a
decomposition trigger, not a satisfying friction). One batched WhatsApp digest per
tick numbers them with their missing fields (Output Discipline; silence when
nothing is incomplete). Kent replies in compact shorthand; the **main** DM agent
correlates the reply **content-based** (line-number set + task-title evidence,
habits `correlate_reply_to_checkin` semantics) to the correct digest within the
48h window and applies working project + labels + applicable Tier-2 through the
**kent** write token (`vikunja-api-kent`, now the **sole runtime Vikunja token**
per [ADR-0007](<./adr/0007-retire-vikunja-felix-bot.md>) — the same kent identity
the scan reads under, collapsing the former #715 two-token model) using
read-modify-write with **family-replace** for the mutually-exclusive `q:`/`f:`
families. **This closes #750** (the retired felix-bot path 403'd on the
kent-owned label attach; SC-008). Deterministic
throughout; the LLM is a narrow fallback only for a token the parser cannot
resolve, constrained to a canonical name re-resolved through the seam (Directive
6). Applying project + `f:` + `q:` moves the task out of Inbox so it stops
re-appearing (re-prompt-until-resolved, no suppression state). Ops:
[`intake-ops.md`](<../../runbooks/intake-ops.md>). Authoritative record:
`flows[?name=intake-validation-loop]` in `data/data-flows.json`.

### OpenClaw Skill Sync (#775)

```
GitHub main → office2 checkout /home/claude/kg-automation
  → agent-skill-sync (MD5-diff scripts/openclaw/skills/<skill>/SKILL.md)
  → atomic copy → /home/claude/.openclaw/skills/<skill>/SKILL.md
```

Pull-based OpenClaw **skill** deploy pipeline (`agent-skill-sync.timer`, ~5 min),
sibling to the agent-prompt sync (#567) and a **third actor** on the shared
office2 checkout — it reuses the same race-immune advance + advisory `deploylock`
as `felix-deployer` and `agent-prompt-sync`. Each tick advances the checkout to
`origin/main`, then for each of the six skills (`doc-audit`, `escalation`,
`skill-author`, `task-intelligence`, `vikunja-api`, `whisper`) MD5-compares the
repo `scripts/openclaw/skills/<skill>/SKILL.md` against the deployed
`/home/claude/.openclaw/skills/<skill>/SKILL.md` and atomically copies any drifted
file (destination dir created first).

**Copy-only**: it never prunes a deployed skill that has no repo counterpart (an
**orphan** — reported as an alert, never deleted), ignores `*.backup*` sidecars,
and emits a warning-audit when a repo skill dir carries files beyond `SKILL.md`
(the copied payload stays `SKILL.md` only). An **independent** comparator
(`scripts/openclaw/enforcement/skills_drift_check.py`, NOT the sync's own code
path) is wired as the service canary `health_check` and reports drift + orphans
(`--json`; exit `0`=clean / `1`=drift-or-orphan / `2`=unreadable). Observability:
audit log `agent-skill-sync.jsonl`, freshness pointer `skills-last-tick.json`
(timer-liveness, `exit_code` always 0), and the `agent-skill-sync-git-health.json`
/ `agent-skill-sync-copy-health.json` streak-deduped watermarks on the felix-alert
bus. Closes the SKILL.md silent-drift gap (#563 class); deploy/sync **mechanism**
only — skill **content** refresh is #714. Ops:
[`agent-skill-sync-ops.md`](<../../runbooks/agent-skill-sync-ops.md>).
Authoritative record: `flows[?name=openclaw-skill-sync]` in
`data/data-flows.json`.

### QA Linear Dispatch Ingress (retired 2026-09-08, #970)

**Retired — registered at retirement.** Was the host's only public-internet data
flow (live 2026-08-04..2026-09-08):

```
Linear (cloud) → Tailscale Funnel :8443 (public) → qa-dispatch-webhook 127.0.0.1:3457 (HMAC-verified) → qa-register SQLite :8788   [no longer runs]
```

Deployed out-of-band by the work hat (#886), so it never appeared in this file
while live; this entry closes that gap in the record. Retired by mission
`qa-pipeline-decommission-01M219TT` (#970) via deploy manifest 0030 plus Kent's
root-only operator script (Funnel off). Pre-teardown state — `register.db` (cold
copy), env files, image export, code tarball — is archived with sha256 manifests
at `/data/services/host-state/decommission/qa-pipeline-2026-09-08/` (inside the
Restic source set). See the
[`qa-pipeline-decommission` runbook](<../../runbooks/qa-pipeline-decommission.md>).
Authoritative record: `flows[?name=qa-linear-dispatch-ingress]` in
`data/data-flows.json`.

### Gmail helper mailbox access (#1225, planned)

On-demand only; `status: planned` until `deploys/queued/0053-felix-email-foundations.yaml`
is applied and Kent has staged the token.

```
caller -> gmail_helper (venv, cwd checkout) -> gmail_auth (token 0600, scope == gmail.modify,
profile == gmail-address.txt) -> Gmail API (HTTPS, gmail.googleapis.com) -> stdout (SUMMARY / JSON)
```

The single transport boundary allowlists list, get, label list/create, modify
and trash. There is no send, draft, reply or permanent-delete call. Mutations
take message ids only. The token is used only by the helper. Output is caller
data and is never written to a file or log by the helper. Authoritative record:
`flows[?name=gmail-helper-mailbox-access]` in `data/data-flows.json`.

### Inference seam call and journal (#1225, planned)

```
caller -> seam.infer(function) -> key load (secrets/anthropic-email, 0600)
       -> journal reserve (flock, fail-closed cap) -> Anthropic API (HTTPS, api.anthropic.com)
       -> schema validate (one retry) -> journal settle -> Decided | Undecided | Failed | Refused
```

The call may carry email content to the Anthropic API for classification of the
personal mailbox (permitted by #1225). The seam, the journal and the alert
markers keep none of it: journal entries pass a closed field allowlist. State
lives at `/data/services/openclaw/state/inference/{journal,alerts}`; budget and
failure alerts go through the alert bus (WARN). Authoritative records:
`flows[?name=inference-seam-anthropic-call]` and
`flows[?name=inference-seam-journal-write]` in `data/data-flows.json`.

## Planned Flows (Not Yet Implemented)

| Flow | Features | Description |
|------|----------|-------------|
| WhatsApp Command Channel | F003–F006 | WhatsApp voice/text → OpenClaw → Whisper → Intent Parser → Vikunja |
| Obsidian Inbox Processing | F007–F010 | 01-Inbox → hourly processor → vault routing + Vikunja API |
| Daily Briefing | F014 | Heartbeat → task summary → WhatsApp to Kent |
| Escalation Heartbeat | F015 | Vikunja label state → escalation logic → WhatsApp alert |

## Storage Locations

| Data | Path | Backed Up |
|------|------|-----------|
| Vikunja tasks (SQLite) | `/data/services/vikunja/data/vikunja.db` | Yes |
| Obsidian vault | `/home/kgale/second-brain/notes` | Yes |
| Transcribe data | `/data/services/transcribe` | Yes (excl. models) |
| Backup repo | `/mnt/backups/restic-repo` | N/A (is the backup) |
| Security baselines | `/data/services/security-monitor/baselines` | Yes |
| Security/audit logs | `/data/services/security-monitor/logs` | Yes |
| Backup logs | `/data/services/backup/logs` | Yes |
| Agent JSONL logs | `/home/kgale/second-brain/agents/logs/` | No (gitignored, ephemeral) |
| Agent digest files | `/home/kgale/second-brain/notes/00-System/agent-activity/Agent-Logs/` | Via Obsidian Sync |
| Doc-auditor tick signal | `/data/services/openclaw/felix-doc-auditor-driver/last-tick.json` | No (overwritten each tick) |
| Doc-auditor activity log | `/home/kgale/second-brain/agents/logs/doc-auditor-YYYY-MM-DD.md` | Via Obsidian Sync |
| Anthropic API key (sensitive) | `/data/services/openclaw/secrets/anthropic` | Yes (mode 0600) |
| Escalation JSONL state log (#309) | `/data/services/openclaw/state/escalation/<project-slug>-escalation-history.jsonl` | Yes |
| Escalation pre-backfill snapshot (#309) | `/data/services/openclaw/state/escalation/pre-phase6-snapshot.json` | Yes |
| Enrichment JSONL state log (#310) | `/data/services/openclaw/state/enrichment/enrichment-history.jsonl` | Yes |
| Cutover-310 marker (#310) | `~/.config/openclaw/cutover-310.done` | No (sentinel; ~/.config not in Restic scope) |
| Habits morning-list artifact (#371) | `/data/services/openclaw/state/habits/morning-checkin-<YYYY-MM-DD>.json` | Yes |
| Drift-events ledger (#362) | `/data/services/security-monitor/logs/drift-events-ledger.jsonl` | Yes |
| Audit-events ledger (#400) | `/data/services/openclaw/state/doc_audit/audit-events-ledger.jsonl` | Yes |
| Cutover-362 marker (#362) | `~/.config/doc-audit/cutover-362.done` | No (sentinel; ~/.config not in Restic scope) |
| Cleanup-391 marker (#391) | `~/.config/doc-audit/cleanup-391.done` | No (sentinel; ~/.config not in Restic scope) |
| Main-session rotation marker (#374) | `~/.config/openclaw/main-rotation-<timestamp>.done` | No (audit trail; ~/.config not in Restic scope) |
| Signal-extraction tick signal (#490) | `/data/services/openclaw/felix-core-digest-signals/last-tick.json` | No (overwritten each cycle) |
| Signal-extraction per-signal state (#490) | `/data/services/openclaw/felix-core-digest-signals/state/` | Yes |
| Signal-extraction ledger (#490) | `/data/services/openclaw/felix-core-digest-signals/signals-ledger.jsonl` | Yes |
| Heartbeat-gate decision (#490) | `/data/services/openclaw/felix-heartbeat-gate/last-gate-decision.json` | No (overwritten each tick) |
| Heartbeat-gate ledger (#490) | `/data/services/openclaw/felix-heartbeat-gate/gate-ledger.jsonl` | Yes |
| Vikunja base-URL config (#520) | `/data/services/openclaw/config/vikunja-base-url.txt` | Yes (mode 0644 — not a secret) |
| Sync driver task cache (#518) | `/data/services/openclaw/state/sync/task-cache.json` | Yes |
| Sync driver project cache (#520) | `/data/services/openclaw/state/sync/project-cache.json` | Yes |
| Sync driver conflict events (#518) | `/data/services/openclaw/state/sync/conflict-events.jsonl` | Yes |
| Sync driver last-tick signal (#518) | `/data/services/openclaw/state/sync/last-tick.json` | No (overwritten each tick) |
| Alert-bus durable ledger (#706) | `/data/services/alert-bus/ledger/<YYYY-MM-DD>.jsonl` | Yes (pruned >30 days) |
| Canary per-component ledger (#327) | `/data/services/felix-canary/ledger/<YYYY-MM-DD>.jsonl` | Yes |
| Canary tick-signal (#327) | `/data/services/felix-canary/state/last-tick.json` | No (overwritten each tick) |
| Canary dedup state (#327) | `/data/services/felix-canary/state/dedup.json` | Yes |
| Canary crash-loop state (#1133, planned) | `/data/services/felix-canary/state/crash-loop.json` | Yes (safe to delete: every unit then re-baselines) |
| Canary crash-loop lock (#1133, planned) | `/data/services/felix-canary/state/crash-loop.lock` | Yes (empty lock file) |
| Trust-scan seen-findings (#683) | `/data/services/trust/state/seen-findings.json` | Yes |
| Trust-scan assertion watermark (#683) | `/data/services/trust/state/assertion-watermark.json` | Yes |
