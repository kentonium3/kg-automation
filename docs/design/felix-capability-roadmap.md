---
title: "Felix — Capability Roadmap & Strategy"
doc_type: reference
status: approved
owners: ["@kentonium3"]
last_updated: '2026-12-15'
revision: v0.6
audience: agents_and_humans
---

# Felix — Capability Roadmap & Strategy
## Living Document — Status & Decision Support

Hosted issue queue maintenance (`issue-queue-agents-01M8PTDD`): shared classifier
and organizer implementation is prepared; hosted federation, write and repeat-run
canaries remain pending. Enrollment and wider rollout are separate gates. This
adds administrative classification, priority/duplicate links and explicit symptom
grouping, without root cause research or implementation dispatch. See the
[architecture](architecture/issue-queue-agents.md) and
[operations guide](../runbooks/issue-queue-agents.md).

**Last updated**: 2026-04-06 | **Current focus**: Executive Assistant (Area B) | **F-Series**: F019 complete, F020 next

---

## North Star

Felix is Kent Gale's personal AI operating system — an accountability and automation
infrastructure spanning five capability areas. It is not a task manager or a chatbot.

Felix operates on a founding premise: Kent has declared who he intends to become and
what he intends to build. Felix holds those declarations in trust, surfaces them
persistently, and ensures the gap between intention and action is never comfortable
to ignore.

Felix exists to deliver extraordinary and unprecedented personal leverage through
emerging AI technologies. The purpose is concrete: use AI-assisted automation to build
and run businesses that generate wealth, while affording the time and freedom to live
fully. AI agent orchestration, automated research, autonomous business operations, and
AI-generated content and code are not productivity tools layered onto existing work —
they are the engine of a fundamentally different way of building and operating. Felix
is how that engine is built and kept running.

**What full maturity looks like**: Five integrated agent teams operating across all
life domains — autonomously executing within earned boundaries, escalating
appropriately, and creating compounding leverage on Kent's time and decision quality.
Businesses that run. Wealth that compounds. Time that is Kent's to direct.

---

## Five Capability Areas

| Area | Name | Purpose | Status |
|------|------|---------|--------|
| A | Core Hub | Build, operate, govern, and secure Felix | Sufficient ↻ |
| B | Executive Assistant | Personal executive function and accountability | Active 🔄 |
| C | Development | AI-assisted application and business system development | Not started ⬜ |
| D | Content Creation | Cross-team content generation (shared service) | Not started ⬜ |
| E | Business Operations | Digital business operations across all ventures | Not started ⬜ |

**Note on Core Hub (A)**: Infrastructure, governance, and security — not a user-facing
capability area. "Sufficient" means it supports everything currently active, not that
it is closed. Core Hub grows with every new area activation. Key planned expansions:
OpenTelemetry action logging, security agent (adversarial inspection + threat intel
ingestion), governance framework for directed self-modification, off-site backup,
and active alerting. See *Roadmap Principles* and *Open Decisions — D06*.

**Note on area iteration**: Each area starts with basic core capabilities. As learning
accumulates and concrete needs emerge — particularly from consulting and business
acquisition work — the sequence cycles back. Areas are not built once and closed; they
are iterated as the system and its purposes mature.

---

## Roadmap Principles

These principles govern how the Felix feature sequence is designed. They apply to every
area and capability cluster.

### User/infrastructure development cycle

Felix features alternate intentionally between user-facing capabilities and the
infrastructure required to support them. The general pattern is: **user feature →
infrastructure feature → user feature**. Neither type is more important. User features
are the point; infrastructure features are what make the next user feature possible.

This cycle exists because delivering only user features without the underlying
infrastructure produces brittle systems, while building only infrastructure without
delivering user value produces expensive scaffolding nobody uses. The cycle is the
discipline for keeping both in balance.

### Infrastructure is active, not complete

An infrastructure cluster is sufficient at any moment only relative to the user features
it currently supports. Every new user capability that requires new infrastructure will
reactivate infrastructure work. This is expected and correct — it is a sign the system
is growing, not a sign of poor planning.

When a cluster is marked "sufficient," it means it is not blocking anything currently
planned. It does not mean it is closed. Infrastructure clusters cycle between active and
sufficient as the system grows. The Infrastructure Core cluster will never be permanently
complete.

### The flywheel goal

Well-designed infrastructure investments unlock multiple subsequent user features — not
just the one immediately ahead. A Vikunja API skill enabled every agent that touches
tasks. A Calendar OAuth integration will enable every scheduling capability across
multiple clusters. The architectural goal is for infrastructure investments to have this
leverage property: each one removing a constraint that was blocking several things at
once, compressing the time to deliver user value and accelerating the cycle.

The flywheel is working when completed infrastructure features disproportionately enable
user features — when each infrastructure investment returns more user value per unit of
work than the one before it.

### Reading the cluster view

The cluster status table is a snapshot, not a ledger. The feature type tag in the
F-series tables (U: user-facing, I: infrastructure) and cluster membership together
tell the full story of where work is concentrated at any given time.

---

## Why Executive Assistant First

Three reinforcing reasons, in order of weight:

**1. Learning and discovery** — EA development is the primary vehicle for learning
agent orchestration, the OpenClaw runtime, the three-gate autonomy model, and the
full technology stack. This knowledge is the prerequisite for building Areas C–E
competently. Building the wrong thing here has compounding costs. Building correctly
creates compounding leverage.

**2. Time leverage** — EA capabilities directly return time to Kent across all five
life domains. Every hour recovered funds capacity for everything else.

**3. Accountability and decision support** — The system's founding value proposition.
Goal management, commitment tracking, and habit accountability are the reason Felix
exists. These must be real before anything else is worth building.

### EA Foundation Threshold (D01 — Resolved)

EA is ready to expand to additional capability areas when all of the following are true:

- [ ] Voice capture → structured task creation and updates work reliably without friction
- [ ] Voice capture → calendar event creation and updates work reliably without friction
- [ ] Proactive accountability is real (actual insistence, not just task listing)
- [ ] Goal context is live and influences task prioritization
- [ ] Daily briefing delivers actionable signal, not noise
- [ ] Daily task prioritization and calendaring of work sessions is negotiated smoothly;
      effective voice interaction patterns are established
- [ ] Deep research job management works end-to-end: request by voice, autonomous
      execution, notification on completion (e.g., metal casework industry report)
- [ ] Next EA expansion priorities are explicitly defined before expansion begins

---

## Area B: Executive Assistant — Current State

### Feature Clusters

| Cluster | Description | Type | Status |
|---------|-------------|------|--------|
| Infrastructure Core | Task store, runtime, voice pipeline, messaging channel | I | ↻ Sufficient |
| Knowledge Foundation | Goal structure, vault cleanup, constitution and governance | I/U | ↻ Sufficient |
| Task Intelligence | Structured task creation, enrichment, clarification via agent | U | ↻ Sufficient* |
| Accountability Engine | Escalation, commitment tracking, proactive follow-up, negotiation | U | ⬜ Planned |
| Briefing & Reporting | Daily briefing, weekly review, track record, Someday surfacing | U | ⬜ Planned |
| Calendar Integration | Time-blocking, conflict detection, task ↔ calendar event linking | I/U | 🔄 In progress — Felix-owned Calendar helper delivered (#699, RFC #681 calendar phase); higher-order features (time-blocking, task↔event linking) still planned |
| Email Integration | Triage, digest, solicitation management, identity routing | I/U | 🔄 In progress — mission 1 built (#1225): Gmail helper and inference seam with a $3/day email spend cap, no send path; deploys with Kent's go-ahead. Triage and digest (mission 2) not started |

**I = infrastructure · U = user-facing · I/U = delivers both**
*Task Intelligence: F013 complete. Refinement work identified and tracked; not blocking next cluster.

### F-Series Feature Progress

**Completed: F001–F018**

| # | Feature | Type | Cluster |
|---|---------|------|---------|
| F001 | Vikunja Docker deploy + project structure | I | Infrastructure Core |
| F002 | OpenClaw install + credential store + Anthropic API | I | Infrastructure Core |
| F003 | Whisper transcription skill | I | Infrastructure Core |
| F004 | WhatsApp channel (Baileys) | I | Infrastructure Core |
| F005 | System architecture review + spec standards | I | Infrastructure Core |
| F006 | Goal + outcome structure (declaration format, Goals-MOC) | U | Knowledge Foundation |
| F007 | Vikunja API skill (CRUD wrapper) | I | Infrastructure Core |
| F008 | Inbox processing migration to office2 | U | Infrastructure Core |
| F009 | Daily habit check-in | U | Accountability Engine |
| F010 | Obsidian sync office2 | I | Infrastructure Core |
| F011 | Second brain vault cleanup | U | Knowledge Foundation |
| F012 | Constitution + agent governance setup | I | Knowledge Foundation |
| F013 | Vikunja Task Intelligence Agent (`felix-admin-tasker`) | U | Task Intelligence |
| F014 | Felix Core Digest | U | Briefing & Reporting |
| F015 | Documentation Architecture Rationalization | I | Infrastructure Core |
| F016 | Change Control Governance & Incident Management | I | Infrastructure Core |
| F017 | Vikunja Habit Tracking Architecture Research | I | Infrastructure Core |
| F018 | Habit Today Filter Visibility | U | Task Intelligence |
| F019 | Escalation Engine | I | Accountability Engine |
| F019a | Felix-Vikunja sync infrastructure (Epic #507: driver #518 + touchpoint migration #519 + project layer/URL config #520) | I | Infrastructure Core |

### Knowledge Foundation tooling — Vault Path Registry

| Capability | Status | Issues | Cluster | Notes |
|---|---|---|---|---|
| Vault path registry | ✅ Full | #150 (mission 024 — MVP), #152 (mission 026 — extension) | Knowledge Foundation | Mission 024 (#150) shipped the registry MVP for the inbox alone. Mission 026 (#152) extended it to every top-level vault folder, renumbered the folders to a clean 00–09 ordinal sequence, and created the `02-Inbox-Processed/` destination folder. The registry is the single source of truth for vault folder names; consumers reference logical names (`{{VAULT_INBOX}}`, `{{VAULT_INBOX_PROCESSED}}`, etc.) and the deploy script resolves them at build time. The `02-Inbox-Processed/` folder unblocks the `#149` inbox pre-scan helper mission. |

### Self-documenting system epic (Core Hub infrastructure, cross-cutting)

**Strategic intent**: build the substrate that lets Felix's docs serve as a faithful, machine-readable mirror of system state, so that future autonomous capabilities can read and act on those docs as ground truth — and so that Kent's time goes toward *directing* improvements rather than executing them directly as it does today. This is the Core Hub (Area A) work that the North Star anticipates when it speaks of "compounding leverage on Kent's time and decision quality" and "time that is Kent's to direct." Felix being Kent's personal AI operating system, in the strong sense, requires its own self-knowledge to be trustworthy; until docs accurately reflect state, no agent can be safely delegated the class of work Kent does today.

The epic spans multiple missions and patches across areas — typically a doc-infrastructure mission lands the framework, and a subsequent Area B (or C/D/E, eventually) mission exercises it and surfaces the gaps that the next doc-infrastructure mission closes.

| Contribution | Status | Issues / Missions | Notes |
|---|---|---|---|
| Documentation architecture rationalization | ✅ Shipped | F015 | Established the three-layer doc standard: machine-readable JSON as the authoritative record, narrative markdown for context and rationale, Mermaid diagrams as the preferred structural-communication format. |
| Change-control governance | ✅ Shipped | F016 | Established the standing requirement that every feature touching services/credentials/data flows updates the relevant files in `docs/design/architecture/` and `data/` in the same PR. Five-tier risk taxonomy (Tier 0 hard-lock through Tier 4 auto-commit). |
| Doc-auditor agent | ⏸ Implemented + suspended | #105 (impl) → #137 (unblock) | Hourly systemd-user timer on office2 cross-checks code vs. docs and files issues against drift. The doc-domain map (below) is its routing table. Implementation complete through #343 (scripts-first driver) / #362 (drift_interpretation) / #391 (cron-path fix) / #400 (audit_interpretation). **Suspended indefinitely 2026-05-26** after the May 2026 Anthropic API cap exhaustion; identified as the primary cost driver. Two-layer suspension in place: timer `disabled` + config flags `enabled=false` (commit `d46a9ead`) + GitHub Actions workflows `disabled_manually`. Re-enablement gated on #137 cost-control work landing plus an explicit operator decision. |
| Doc-domain map | ✅ Shipped (gap-patched this session) | #198, #256 (mapping patch) | Maps area labels to docs needing verification when that domain changes. Gap surfaced by the inbox missions below and patched the same day: `service-inventory.md/json` added to `area/felix-core` because the three felix-core missions touched it but the map didn't route there. |
| Inbox parse-failure pipeline (Area B proving ground) | ✅ Verified end-to-end (2026-05-13) | #185 (mission 32), #254 (mission 33), #253 (mission 34), #256 (direct doc patch) | First substantial mission chain to exercise the change-control protocol end-to-end. Each follow-up surfaced and closed a real gap. The chain ran through specify → plan → tasks → implement → review → merge for each mission, plus a doc patch, then verified clean on a live SC-003 canary. Detailed component changes captured in `docs/design/architecture/service-inventory.md` per the standing requirement. |
| State auditor | ⬜ Planned | #106 | Future complement to #105 — cross-checks docs vs. live system state (the reverse direction of the doc-auditor's code-vs-docs check). |
| Felix-Vikunja sync infrastructure | ✅ Shipped | Epic #507 (#518 + #519 + #520) | Three-mission epic: #518 (driver — 6-phase reconciliation loop, ADR-0003), #519 (touchpoint cache migration — 6 scripts now read from `task-cache.json` via shared `sync_cache.py`), #520 (project-layer audit + URL config — `vikunja-base-url.txt` single source of truth, `project-cache.json`, 7-phase full-poll pipeline). Architecture docs updated per change-control.md. Runbook: `docs/runbooks/sync-driver-ops.md`. |
| Felix Calendar helper (direct Google Calendar API) | ✅ Shipped (2026-07-09) | #699 (RFC #681 calendar phase); **closes #679** | First concrete delivery of accepted RFC #681: a Felix-owned deterministic Google Calendar helper (`scripts/google/calendar_helper.py` + `calendar_auth.py`) that talks to the Google Calendar API **directly** via `google-api-python-client`, replacing `gog calendar create` on the calendar surface. Inbox capture now reaches the calendar **inline** through a single deterministic command (`route_calendar_event --create`) — **no agent-to-agent hop**, which is what silently broke inbox→calendar (#679). `felix-admin-calendar` reshaped to a **judgment-only** layer (gog skill removed from its `openclaw.json`). New per-account credential `felix-google-personal-calendar` (default account `personal` = `kentgale@gmail.com`; multi-account-ready). Runs on office2 under a dedicated venv `/data/services/openclaw/felix-calendar/venv`. gog is **not** retired (retains Gmail/Drive/Contacts/Sheets/Docs; #572 residual stays open). Architecture docs updated per change-control.md. Runbook: `docs/runbooks/calendar-helper-ops.md`. |
| Email foundations: Gmail helper + inference seam | 🔄 Built, not yet deployed (2026-12-15) | #1225 (mission 1 of the email capability; mission `gmail-helper-inference-seam-01M9WC1X`) | Capability only, no schedule and no triage. `scripts/google/gmail_helper.py` (list, read, label, archive, trash, `--dry-run`, `--self-check`; **no send, draft, reply or permanent-delete path**) on its own `gmail.modify`-only token, and `scripts/common/inference/` (callers name a function, config picks provider and model; decided/undecided envelope; reservation journal; fail-closed $3/day cap for the `email` group on a separate Anthropic workspace key). Runs under `/data/services/openclaw/felix-email/venv`. Deploys via `deploys/queued/0053-felix-email-foundations.yaml` (Tier 2) after Kent's go-ahead; Kent then provisions the token and key and enables the liveness probe. Runbook: `docs/runbooks/gmail-helper-ops.md`. Mission 2 (triage) is the first caller; `gog` is retired from Gmail after that (#680). |
| Task-intake validation loop (Felix↔Vikunja integration) | ✅ Shipped (2026-07-17) | #749 (mission `task-intake-validation-loop-01KXS06W`); **closes #750** | Delivers the Tier-1 task-intake standard the #714 reset deferred to the Felix↔Vikunja integration epic (`vikunja-configuration-design.md` §Required Fields, now marked implemented). **Rides the existing inbox crons** (~4×/day): after each tick's `route_and_finalize`, `scripts/intake/scan_inbox.py` (felix-bot **read**, Inbox id via the #748 seam) flags not-done Inbox tasks missing a working project / friction `f:1-3` / Eisenhower `q:*` and Felix sends **one batched WhatsApp digest**; Kent replies in compact shorthand, and `scripts/intake/apply_reply.py` applies project + labels + applicable Tier-2 via the **kent** token (`vikunja-api-kent`, #715 two-token model) with read-modify-write + family-replace. Reply↔digest correlation is **content-based** (immutable per-digest records, 48h window, habits `correlate_reply_to_checkin` semantics). Deterministic throughout; LLM is a narrow unresolved-token fallback (Directive 6). **#750 closure:** the felix-bot-can't-attach-kent-labels gap (felix-bot 403 on kent-owned label attach) is closed structurally — all intake writes go through the kent token, no felix-bot label-attach path exists (SC-008). Deploy: **manifest-free** (the #746/#720/#733 pattern) — helpers via office2 checkout self-pull (state dir self-provisioned on first run); capture+main agent prompts via `agent-prompt-sync`; the kent-token secret is a pre-existing #715 dependency; **Rebaseline: not required — #621** (only AGENTS.md + non-audited code changed). Architecture docs updated per change-control.md. Runbook: `docs/runbooks/intake-ops.md`. |
| Capture reliability — note-level atomic finalize | ✅ Shipped (2026-07-17) | #746 (mission `capture-atomic-finalize-01KXRM7J`) | Closes the capture silent-loss class: a note could previously be marked `processed` while a later route silently dropped. Replaces the per-route, mark-then-log sequence with **one note-level finalize transaction** (`scripts/inbox/route_and_finalize.py`) — the single deterministic command capture runs per note. It routes every block and verifies each artifact — delegated `vikunja_task` ids are additionally checked to belong to this note (source provenance via the `Source:` footer); delegated `github_issue` numbers are verified to exist (`gh issue view`), with a null/missing number a finalize failure — writes a per-block routing-log entry keyed on `filename+block_index+block_hash`, then marks the note processed **once, only after all blocks are logged** (log-before-mark; retry-safe — a partial failure re-routes only the missing blocks next tick). `mark_processed` stays a subprocess (preserves the outside-inbox-root + symlink guards); `append_routing_entry` retired from the agent path. The `empty` disposition refuses a non-empty body; `needs-review` is a terminal inbox state. New prescan `processed-without-routing-log` health rail makes any residual silent-loss signature visible and is surfaced through the capture IDLE gate. Deploy: pure helpers (office2 self-pull) + agent prompts (agent-prompt-sync) — **no deploy manifest needed**; **rebaseline not required** (#621). Architecture docs updated per change-control.md. Runbook: `docs/runbooks/inbox-ops.md` § Note-level finalize. |
| OpenClaw skill deploy/sync (SKILL.md faithfulness) | ✅ Shipped (2026-07-19) | #775 (mission `openclaw-skills-sync-01KXW1DQ`) | Closes the **skills** silent-drift gap (#563 class) — repo `SKILL.md` edits previously never reached office2 without a manual copy. Adds `agent-skill-sync`, a pull-based systemd-user timer sibling to `agent-prompt-sync` (#567) and a **third actor** on the shared office2 checkout (reuses the `deploylock` + gitsync race-immune advance). Each ~5-min tick MD5-compares each `scripts/openclaw/skills/<skill>/SKILL.md` against its deployed `/home/claude/.openclaw/skills/<skill>/SKILL.md` and atomically copies drift. **Copy-only** (never prunes; `*.backup*` ignored; orphans alert-only). An **independent** comparator (`scripts/openclaw/enforcement/skills_drift_check.py`, not the sync's own path) is wired as the service canary `health_check`. Deploy via `deploys/queued/skills-sync.yaml` (tier 3) with a **hard verify-before-enable gate**. **Scope**: deploy/sync mechanism only — skill **content** refresh is #714. Architecture docs updated per change-control.md. Runbook: `docs/runbooks/agent-skill-sync-ops.md`. |

**Why this is the foundation, not a side project**: every higher-area capability the roadmap eventually delivers — Area C development agents, Area D content workflows, Area E business-operations agents — assumes the system's documented state is accurate enough to act on. Without this substrate, each new capability has to re-derive system reality at runtime from primary sources (filesystems, service inventories, configs), which is brittle and doesn't scale across five capability areas. With it, capabilities consume the docs as a shared substrate and Kent's involvement compresses to *intent and judgment* rather than execution.

**Planned (tracked in GitHub issues, sequenced by dependency)**

| Feature | Type | Cluster | Depends On | Issue |
|---------|------|---------|------------|-------|
| **Felix Calendar helper — direct Google Calendar API** ✅ Shipped 2026-07-09 | I | Calendar Integration | RFC #681 | #699 (delivers RFC #681 calendar phase; **closes #679**) |
| Google Calendar skill — OAuth (F020) *(gog-based; Calendar surface superseded by #699 helper — gog retains other surfaces)* | I | Calendar Integration | F013 | #100 |
| Task ↔ calendar event linking (F021) | U | Calendar Integration | #699 (helper) | #117 |
| Calendar-aware briefing (formerly F022 daily heartbeat) | U | Briefing & Reporting | F013, F020 | #164 (subsumed #118; epic includes morning briefing as US-01 + US-02) |
| Level 1–2 escalation heartbeat (F023) | U | Accountability Engine | F019, F020 | #119 |
| Gmail integration skill (F024) | I | Email Integration | F020 OAuth creds | #120 |
| Email triage + digest agent (F025) | U | Email Integration | F024 | #121 |
| Solicitation folder hygiene (F026) | U | Email Integration | F024 | #122 |
| Deep research job management | U | Task Intelligence | F019, F022 | #123 |
| Commitment Manager Agent | U | Accountability Engine | F013, F019 | #101 |

---

### Foundation 1 — Health & Observability (Core Hub infrastructure, Epic #516)

**Strategic intent**: give Felix deterministic self-observability — the ability to
detect when its own components fail, drift, or go silent — *without* trusting a
model's assertion about system state (the recurring fabrication class: #562, #662,
#683). This is the observability leg of the Bedrock stabilization program
([`felix-bedrock-stabilization.md`](<./felix-bedrock-stabilization.md>), umbrella
Epic #673). The reusable shape it establishes — inventory-declared health checks →
deterministic systemd-timer scanners (zero LLM) → one canonical alert bus → durable
queryable ledgers — is captured as the **Deterministic-Scanner pattern**
([`architecture/observability-and-alerting.md`](<./architecture/observability-and-alerting.md>))
so future alert producers follow it rather than reinventing it.

| Capability | Status | Issues / Missions | Notes |
|---|---|---|---|
| Component lifecycle status contract | ✅ Shipped (2026-07-11) | ADR-0006 (closes #538) | Splits declared *lifecycle status* (`active`/`running`/`suspended`/…) from observed *health* (`healthy`/`stale`/`failed`/`unknown`). Status gates health — the load-bearing rule the canary implements. Backs Engineering Principle #8 (suspension as an operational state). |
| Unified alert bus (`felix-alert`) | ✅ Shipped + deployed | #701 (unified-alert-bus-01KX5TYT); durable ledger #706 | The single canonical alert stream (INV-003): one `scripts/common/alert_bus.emit()` path → one canonical ntfy thread → one durable JSONL ledger that records even failed deliveries. Migrated the three existing ntfy emitters (felix-deployer, security-monitor, felix-health-check) off per-component topics. Runbook: [`alerting.md`](<../runbooks/alerting.md>). |
| Trust / cron-drift scanner (`felix-trust-scan`) | ✅ Shipped + deployed | #683 (felix-truthful-reporting-01KX6MN5) | First instance of the deterministic-scanner pattern: watches trust drift (rogue/unapproved crons, fabricated completion assertions) on a 15-min systemd-user timer, emits via the #701 bus. Runbook: [`trust-reporting-detector.md`](<../runbooks/trust-reporting-detector.md>). |
| Component-health canary registry (`felix-canary`) | ✅ Shipped + deployed + verified (2026-07-11) | #327 (felix-canary-registry-01KX8T7B); child of Epic #516 | Second instance of the pattern (sibling to trust-scan, DEC-007). A deterministic 15-min scanner that reads every `service-inventory.json` `health_check`, computes health per ADR-0006 (status-gates-health, gate-before-probe), and alerts stale/failed/un-evaluable *live* components via the #701 bus — zero LLM in the tick path. Writes a per-component ledger + self-health tick-signal; adds an `OnFailure=` crash detector trust-scan lacked. Coverage gaps are surfaced, never silently skipped. Deployed via manifest `0017` (verify-before-enable, #703/#711). Runbook: [`canary-registry-ops.md`](<../runbooks/canary-registry-ops.md>). |
| Host-state capture (crontab) | ✅ Shipped (2026-08-28) | #895 (crontab-backup-coverage-01M12V87) | Closes a *recoverability* gap the observability leg had not covered: on 2026-08-27 the `claude` crontab was destroyed with `/home/claude` and its only surviving copy was `crontabs.txt`, a security-monitor **drift-detection** baseline that the documented rebaseline procedure deletes — recovery depended on a file that exists for an unrelated reason. An hourly systemd user timer now captures it into `/data/services/host-state/`, already inside the Restic source set (no source path added: `restic forget` runs with no `--group-by`, so a fifth path would split the snapshot group and strand the existing snapshots from pruning). **Scope is the `claude` crontab only** — `crontab -u kgale -l` and `crontab -u root -l` both return permission denied unprivileged, so those crontabs remain uncovered and would need sudo (Tier 0). The same mission registered `agent-drift-check`, which had no inventory entry at all and so had no canary, no staleness bound, and no coverage-gap signal despite running daily. |
| Backup integrity observability | ✅ Shipped (2026-08-28) — **closed three instances, not the class** | #902, #903, #906 (backup-integrity-observability-01M1414D) | Three defects sharing one shape — a mechanism meant to make failure visible did not. A stale lock blocked `restic forget --prune` for ten hours while every surface read healthy, because the state pointer recorded only the *backup* exit code; the pointer now carries `prune_exit_code` (good set `{0}`, `127` = never attempted) and the canary acts on it. A pointer with no parseable snapshot timestamp no longer falls through to another key and reads fresh. `restic-backup.sh` was repo-tracked but hand-installed with nothing comparing the copies; a daily observe-only comparator now reports divergence. And crontab recovery no longer re-implements header stripping in prose — the capture helper emits its own reinstallable body. **Stated limit:** installing `restic-backup.sh` remains a manual privileged step *by decision*, because letting the pipeline write that directory would recreate the #899 escalation; the mission makes divergence visible rather than automating it away. **A fourth instance of the same shape was left behind by this very mission:** this mission wrote C-003 ("no unread pointer fields"), applied it only to the field it was adding (`prune_exit_code`), and never swept `integrity_check_passed` — already sitting in the pointer, unread. A repository `restic check` had *proven* corrupt read healthy on every surface until the row below closed it. |
| Backup pointer key ledger | ✅ Shipped (2026-08-30) | #934 (pointer-key-ledger-01M189P6) | Closes the fourth instance the row above left open, and generalizes the fix instead of patching the one field: every key `restic-backup.sh` emits is now either **adjudicated** with an explicit good-set or declared **`diagnostic_only`** with a written reason, enforced by a test (`tests/office2/restic_backup/test_ledger_reconciliation.py`) that executes the producer and reconciles the emitted key set against the declaration in both directions — a key the producer starts emitting cannot go unnoticed, and a key the ledger still claims but the producer no longer emits fails the suite too. This makes *silent* inertness impossible; it does **not** remove the reviewer from the loop — `diagnostic_only` remains a legitimate, reviewed escape hatch, which is the same bound this row's own #902 gap should have respected. The producer gained four keys at `schema_version: 2` (`last_integrity_check_utc`, `files_processed`, `source_roots_present`, `repo_fs_free_bytes`), closing three of the four catastrophic conditions the office4 v0.2 review identified — **corrupting repository** (proven-corrupt via `integrity_check_passed`, *and* the check silently ceasing to run via `last_integrity_check_utc`), **empty/partial capture** (`files_processed`, `source_roots_present`), and **disk approaching full** (`repo_fs_free_bytes`). **Stated limits:** the fourth catastrophic condition, the **dead alerter**, is **not** closed (spec R-001) — `felix-canary`'s own liveness is self-observed, so a stopped runner cannot report itself stale; the other 16 pointer-emitting components have no ledger (#937); and the producer install stays the same manual privileged step *by decision* the row above already establishes — unchanged here, not repeated as new. |
| Canary dead-man's switch + independent backup check | ✅ Shipped (2026-10-14) | #1063 (canary-deadman-backup-coverage-01M4XVY3) | Closes the **dead alerter** (spec R-001 of the row above), the instance that actually happened: 2026-09-27 → 10-14 `felix-canary` was dormant (#1062), every nightly backup failed, and `felix-health-check` reported `ALL_HEALTHY` 34 times because its untracked shell script checked neither. The health check now evaluates `felix-canary`'s tick and `restic-backup`'s ledger through the canary's own evaluator on the inventory declarations (one definition of health, observed from an independent calendar timer). The canary's tick declaration gained a `key_ledger`, so a runner that ticks without success or evaluates nothing is not alive. Any inability to check is `UNKNOWN`, never healthy. The script moved into the repo. **Stated limit:** both watchers share office2, one checkout and one alert channel. Host or channel loss blinds both (#1069). |
| Out-of-band dead-timer / whole-host-silence watchdog | ✅ Shipped (2026-10-15) | #1069 (RFC, decided), #1077, #269 | A dead *canary* timer is now caught on-host by felix-health-check (#1063). What remains is what no on-host watcher can see: office2 down, the user manager not started, or the alert channel lost. RFC #1069 (decided 2026-10-15): the canary and felix-health-check ping a hosted dead-man service, which alerts Kent by email, never through ntfy. Shipped in #1077 (`8eddac5c`), verified live: a fail-ping email reached Kent, and real canary ticks ping success. #269/#707 (Felix/OpenClaw outage) stay separate. |
| Crash-loop unit alerting (`felix-canary` crash-loop stage) | ✅ Shipped (deployed 2026-11-24) | #1133 (crash-loop-unit-alerting-01M858E8); unit-file drift follow-up #1138 | Closes the looping-unit blind spot: on 2026-11-23 `obsidian-sync` restarted 39 times in 7 minutes under `Restart=always`, never reached `failed`, and every "is it active" probe read it healthy. A stage in each canary pass now reads the persistent restart counters (systemd `NRestarts` for system and `claude` user services, docker `RestartCount`) unprivileged and, under Kent's 2026-11-24 tick-counting ruling, pages when a counter rose by 3 or more since the previous canary tick or rose on 2 consecutive ticks (no time value is a decision input), with one episode per unit (alert, a re-remind when the rule holds again at least 24 ticks, about 6 h, after the last page, cleared after 2 quiet ticks) and at most 3 alerts plus 1 aggregate per tick. A scope it cannot read is `unknown`, never healthy. Detection only: it never restarts anything. **Stated behaviour:** the 2026-11-23 loop pages on the next tick, a steady 1 or 2 per tick pages on its 2nd rising tick and a slow loop re-reminds every 24 ticks while it keeps rising, a canary outage of several hours counts as one interval (a rise of 3 or more across it pages), a single restart never pages, two rises of 1 or 2 separated by a quiet tick never page (a loop that keeps that pattern is not caught), and a failed delivery is not retried (the dead-man reports it). **Deployed 2026-11-24** (manifest `deploys/applied/0043-crash-loop-unit-alerting.yaml`); the 7-day production check runs on #1133. Runbook: [`canary-registry-ops.md` § Crash-loop detection](<../runbooks/canary-registry-ops.md#crash-loop-detection>). |
| `/data` boot guard + one boot alert | 🔄 In progress — claude-side holds and the boot alert ship through the deploy pipeline; the write guard and docker hold are Tier 0, planned until Kent runs the installer | #1196 (data-mount-guard-01M99713) | Closes the silent wrong-disk boot: on 2026-12-07 the data disk's fsck was killed, `/data` stayed unmounted, the boot reached multi-user, every service started against the bare folder on the root filesystem (transcribe-api downloaded 1.5 GB into it) and nothing alerted. Now: an immutable bare `/data` (no writer, root included, can create entries), docker held by `RequiresMountsFor=/data` + `BindsTo=data.mount`, 17 claude services and the gateway held by a start guard that names `/data`, the three `*-onfailure` emitters standing down, and `felix-data-mount-check` sending **one** `critical` page per boot. **Stated limit:** a boot that drops into emergency mode runs nothing, so it alerts nothing. Runbook: [`office2-os-maintenance.md` § Boot without `/data`](<../runbooks/office2-os-maintenance.md#boot-without-data-1196>). |
| office4 backup retries + missed-run page | 🔄 In progress | #1205 (office4-backup-backoff-alert-01M9EJ9K) | The canary pages `office4-restic-backup-nightly` once per night when no record from office4 has arrived since 03:20 ET by 09:00 ET, separate from the component's stale/failed alerts; ships to office2 through the deploy pipeline. The office4 unit gains exponential retry backoff (about 15/25/42/71/120 min, at most 6 attempts per night when attempts fail in under about 2.6 h, which covers office2 being unreachable); takes effect when the installer is re-run on office4 (#1205). |
| Alert responder | ⬜ RFC | #707 | Future consumer of the durable ledgers — reads alert/health history to act, rather than re-observing. |

**Why this is foundational**: every autonomous capability the roadmap eventually
delivers assumes Felix can tell when its own machinery has broken. Deterministic
observability (not model-asserted status) is the precondition for delegating
higher-autonomy work — and the single canonical alert stream keeps that signal from
fragmenting into per-component notification paths as new producers are added.

---

## Open Decisions

Resolved decisions are retained for record. Open decisions require action before
dependent features can be spec'd.

| # | Decision | Status |
|---|----------|--------|
| D01 | EA Foundation Threshold | ✅ Resolved — see above |
| D02 | Capability area sequencing | ✅ Resolved — see below |
| D03 | Email integration path | ✅ Resolved — Gmail direct |
| D04 | Webhook strategy | ⏸ Deferred — not blocking |
| D05 | Agent vault read permissions | ✅ Resolved — see below |
| D06 | Security and Governance as Core Hub capabilities | 🔄 Scoping required |
| D07 | CRM / relationship management tooling | 🔍 Research required |

### D02 — Capability area sequencing (Resolved)

1. **Content (D) second** — shared service consumed by all other areas; builds leverage
   across the whole system before it's needed
2. **BizOps (E) third** — basic core capabilities focused on revenue; consulting and
   metal casework business operations
3. **Development (C) organic** — emerges from ongoing Felix build work; not a discrete
   activation

Each area starts with basic core capabilities. As learning accumulates and concrete
needs emerge — particularly from consulting work and business acquisition — the sequence
iterates. Areas C, D, and E will each see multiple passes as requirements become clearer.

### D03 — Email integration path (Resolved)

**Decision**: Gmail direct via Google OAuth2 API. Avoids Jace.ai cost and dependency.
If Google API costs prove comparable to or greater than Jace.ai, decision is revisited.

**Email management priorities (in order)**:
1. Intelligent inflow triage: identify items requiring immediate or near-term attention
   and action; separate from information of interest
2. Digest formatting: information-of-interest items surfaced in digest form
3. Solicitation classification: commercial solicitations filed to a designated folder
4. Solicitation hygiene routine: retain X days per vendor, purge obsolete solicitations
   on a schedule

Identity routing (personal vs. Intentional vs. metalbox) applies from the start.

### D04 — Webhook strategy (Deferred)

Webhooks allow external services to push real-time notifications to Felix rather than
Felix polling on a schedule. The constraint: webhooks require a publicly reachable
HTTPS endpoint, which conflicts with the Tailscale-only network posture. Receipt would
require Tailscale Funnel or a Cloudflare Worker relay. Not needed by any currently
planned feature. Revisit when a specific capability demands near-real-time response
(e.g., immediate alerting on flagged email).

### D05 — Agent vault read permissions (Resolved)

**Decision**: Agents may read any vault folder or file as determined by their area of
concern and intentional architectural design. Scope is defined per agent in standing
orders, not as a blanket system-wide policy.

Permissions may be implemented by direction (rules and skill configuration) or at the
OS level via user and group access controls. Both mechanisms are valid and may be
combined. Kent's private growth content (formerly `04-Growth/_private/`) is kept off
office2 entirely — it lives in a separate laptop/phone-only vault office2 never joins,
so the boundary is enforced by physical exclusion rather than an in-repo rule (#848).

A formal agent permission strategy is needed as the agent inventory grows. This is
tracked under D06 / Core Hub governance work.

### D06 — Security and Governance as Core Hub capabilities (Scoping required)

Security and Governance are foundational Core Hub capabilities, not optional enhancements.

**Security scope**:
- Best-practice design advisor role integrated into feature development workflow
- Automated inspection and monitoring (existing `audit.sh` is the foundation; needs
  active alerting and expanded coverage)
- Published threat intelligence ingestion: CISA, SANS ISC, NVD, and similar feeds
  processed and surfaced as actionable advisories
- Supply chain compromise is the primary threat vector of concern: dependency pinning,
  source review, and provenance verification are non-negotiable practices
- Evaluation of a dedicated security agent (non-Claude model for adversarial mindset)

**Governance scope**:
- Essential prerequisite for any directed self-modification of Felix or its subsystems
- Defines what changes agents may propose to their own configuration, skills, and scope
- Audit trail and approval workflow for system-modifying actions
- Change control that distinguishes routine feature work from structural self-modification

**Action required**: Scope a Core Hub feature spec covering security agent architecture
and governance framework before any self-modification capability is designed.

### D07 — CRM and relationship management tooling (Research required)

HubSpot is currently installed and was selected for familiarity, not fitness. Research
is required before committing to any integration.

**Requirements span at least three distinct use cases**:

1. **Personal networking** — maintaining relationships with people Kent wants to know
   and be around; not a sales funnel, a relationship investment tracker
2. **Intentional LLC** — consulting pipeline management; low volume, high value, high
   touch; relationship depth matters more than throughput
3. **Online business (metalbox and future)** — marketing automation, lead capture,
   ecommerce order integration, customer support; high volume relative to consulting

These use cases may be best served by a single API-forward platform, or by separate
tools purpose-fit for each. The rapidly evolving CRM and relationship intelligence
space warrants research before commitment.

**Research questions**:
- What API-forward CRM platforms best serve all three use cases, or which
  combination of tools covers them without excessive integration overhead?
- Does HubSpot's API coverage, pricing, and architecture fit, or is there a
  better-suited alternative given the full requirements?
- Is there a personal relationship management tool (personal CRM) that warrants
  a separate integration alongside a business CRM?

**Next action**: Assign a deep research job to Felix once the research job management
capability (see planned features) is available. Until then, HubSpot remains in place
but no integration work should begin.

---

## Capability Sequencing

```
Core Hub (A) ─── Sufficient (grows continuously)
     │ Governance + Security scoping (D06)
     ▼
Executive Assistant (B) ─── CURRENT FOCUS
  [EA Foundation Threshold — 8 criteria, D01 resolved]
     │
     ▼
Content (D) ─── Second: shared service, enables B and E
     │
     ▼
BizOps (E) ─── Third: basic core, revenue focus
     │
     ▼
Development (C) ─── Organic, concurrent with above

────────────────────────────────────────────────────
Each area iterates. Activation is not a single pass.
Consulting and acquisition work drives re-prioritization.
```

---

## Design Principles (Stable)

These govern every feature decision. They change only with deliberate review.

1. **Transformative action over comfortable inaction** — Felix resists drift
2. **Insistence is a feature** — Explicit permission to escalate when commitments are at risk
3. **Kent has final say — always** — Felix negotiates and pushes back; it does not override
4. **Transparency about limits** — Agents declare boundaries; never fail silently
5. **Narrow agent scope** — One responsibility per agent
6. **Earned autonomy** — Gate 1 (Human In Middle) → Gate 2 (Monitored) → Gate 3 (Autonomous)
7. **Central action logging** — All agent actions logged at machine-auditable granularity
8. **Privacy by physical exclusion** — Kent's private growth content (formerly `04-Growth/_private/`) is never present on office2: it lives in a separate laptop/phone-only Obsidian vault office2 never joins. The boundary is the content's physical absence, not an in-repo "never touch" rule (#848).
9. **GitOps and spec discipline** — Protected main branch; specs before implementation; "What and Why, not How"
10. **Extensible architecture** — New tools and agent teams without major rework
11. **Security and governance are first-class** — Supply chain integrity, adversarial inspection,
    and change governance are built in, not bolted on

---

## Document Maintenance

| Section | Update frequency | Trigger |
|---------|-----------------|---------|
| North Star | On strategic pivot only | Fundamental change to mission |
| Five Capability Areas — status | Per area activation | Area goes active or iterates |
| Roadmap Principles | On strategic pivot only | Change to development approach |
| F-Series progress | Per feature completion | F-series completion checklist |
| Feature clusters — status | Per cluster status change | Active ↔ Sufficient transition |
| Open Decisions | On new question or resolution | Discovery, research result, or decision |
| Capability Sequencing | On strategic pivot | EA Threshold reached or sequencing shifts |
| Design Principles | Quarterly or on major pivot | Architectural change |

---

*This is a living document. It is the authoritative source for roadmap intent,
capability status, and open decisions. The GitHub issue queue is the authoritative
work backlog — all planned features are tracked there. Historical feature specs
are in `docs/func-spec/`. The original architecture spec is archived at
`docs/archive/personal-ai-system-spec-v1.0.md`.*

*Version increments on structural change. Minor updates (status, decisions) are
made in place with `last_updated` refreshed.*
