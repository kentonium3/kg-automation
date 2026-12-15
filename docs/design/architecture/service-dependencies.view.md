---
title: Service Dependencies (Rendered)
doc_type: guide
level: reference
status: approved
owners: [kgale]
last_validated: 2026-12-15
revision: v1.8
audience: agents_and_humans
updated_by: 'gmail-helper-inference-seam-01M9WC1X (#1225: +felix-gmail-helper and +felix-inference-seam, both planned; +felix_gmail_creds and +email_key config nodes; Gmail API external node) + #1196 (2026-12-08: docker /data drop-in installed) + #1196 (+data_disk /data node: docker requires it through a Tier-0 drop-in, planned until Kent runs setup-data-mount-guard.sh; openclaw-gateway and the held claude services require it; +felix-data-mount-check, the once-per-boot /data alert) + #1181 (+backup-drive-recover: restic-backup requires the drive it recovers; planned until Kent runs the setup script) + crash-loop-unit-alerting-01M858E8 (#1133: +Observability subgraph — felix-canary reads systemd NRestarts and docker RestartCount for crash-loop detection, unprivileged; planned until manifest crash-loop-unit-alerting.yaml is applied) + #1120 (+canonical-livepatch, independent host hardening; no Felix service depends on it) + backup-integrity-observability-01M1414D (#903: +backup-script-drift, observe-only) + crontab-backup-coverage-01M12V87 (#895: +Host-State Capture subgraph — crontab-capture produces into an existing Restic source path; agent-drift-check registered for health) + #699'
tags: [309, 408, 518, 519, 520, 579, 679, 699, 1120, 1133, 1196]
---

# Service Dependencies

Visual dependency map of office2 services, grouped by tier.
Arrows show runtime dependencies. The critical external path
(port 443 through tailscale-serve into vikunja) is highlighted.
Updated 2026-12-07 (#1196, mission `data-mount-guard-01M99713`) — added the
`/data` data-disk node. `docker` requires it (dotted: planned, a Tier-0
`docker.service` drop-in not installed until Kent runs
`setup-data-mount-guard.sh`), so vikunja and transcribe-api are held with it;
`openclaw-gateway` and the claude services drawn here are held by a start guard
while it is unmounted (the full list of 17 held services is
`scripts/office2/data_mount_policy.json`, not drawn). `felix-data-mount-check`
monitors it and pages once per boot when it is missing.
Updated 2026-11-23 (#1133, mission `crash-loop-unit-alerting-01M858E8`) — added
the Observability subgraph with `felix-canary` and its crash-loop read
dependencies on the systemd system manager, the `claude` user manager and the
docker daemon (dotted, read-only, no privilege). Planned: these edges become
live when `deploys/queued/crash-loop-unit-alerting.yaml` is applied.
The canary's other dependencies (the inventory and the alert bus) are not
modelled in this view.
Updated 2026-07-09 (#699, closes #679) — the Calendar surface migrated
off `gog`: added the `felix-calendar-helper` node (on-demand helper, venv)
with direct edges to `Google Calendar API v3` and the per-account personal
OAuth credential; `felix-admin-calendar` is now judgment-only and calls the
helper; `inbox-processing` reaches the calendar via a deterministic helper
call (no agent-to-agent delegation). The `gog` CLI is retained for its other
Workspace surfaces.
Updated 2026-06-11 (#579) — added `felix-admin-calendar` agent node
(extracted from `main/AGENTS.md` per mission
`felix-calendar-subagent-extraction-01KTTA33`) with delegation edges
from `main` and `inbox-processing` (capture initiates calendar event
creation) and runtime edges to the `gog` CLI (Google Calendar) and
`openclaw-gateway-env` (credential surface for `GOG_KEYRING_PASSWORD`).
Updated 2026-06-05 (#520) — added `felix-vikunja-sync-driver` node and
`vikunja-url-config` file node; the sync driver depends on Vikunja API
and the URL config file, and the URL config file is also consumed by the
six migrated touchpoints (habits, escalation, enrichment). Updated
2026-05-22 (#371) — `habit-checkin` cron is now scripts-first
for both the morning tick and reply handling (mirrors the #309
escalation port); the agent dependency edge is unchanged but the
agent now depends on the `anthropic-api` for narrow LLM judgment on
ambiguous replies (via `scripts/habits/judgment/disambiguate_reply.py`),
the same direct path used by `felix-doc-auditor` (#343). Updated
2026-05-21 (#309) to include `escalation-daily`, which migrates
to a JSONL state model parallel to the post-#306 habits pattern; see
[`data-flows.view.md`](<./data-flows.view.md>) for the escalation
subgraph (record/reconcile/derive_state/backfill/hard-fail) and the
habits subgraph (morning_checkin_list/parse_morning_reply/disambiguate_reply)
detail.

```mermaid
graph LR
    subgraph Infrastructure["Infrastructure (Tier 0-1)"]
        security-monitor["security-monitor<br/>Tier 1"]
        livepatch["canonical-livepatch<br/>Tier 0<br/>(Ubuntu Pro, #1120)"]
    end

    subgraph Core["Core Services (Tier 2)"]
        vikunja["vikunja<br/>Tier 2"]
        openclaw["openclaw-gateway<br/>Tier 2"]
        transcribe["transcribe-api<br/>Tier 2"]
        restic["restic-backup<br/>Tier 2"]
    end

    subgraph Agents["Agent Services (Tier 3)"]
        main["openclaw-main<br/>Tier 3<br/>(orchestrator)"]
        inbox["inbox-processing<br/>Tier 3<br/>(felix-admin-capture)"]
        habits["habit-checkin<br/>Tier 3<br/>(scripts-first #371)"]
        habitsweeper["felix-habit-sweeper<br/>Tier 3<br/>(48hr auto-skip #408)"]
        taskdet["task-detection<br/>Tier 3"]
        escalation["escalation-daily<br/>Tier 3<br/>(JSONL state #309)"]
        calendar["felix-admin-calendar<br/>Tier 3<br/>(judgment-only #699)"]
        calendar_helper["felix-calendar-helper<br/>Tier 3<br/>(on-demand helper, venv #699)"]
        gmail_helper["felix-gmail-helper<br/>Tier 2, planned<br/>(on-demand helper, venv #1225)"]
        inference_seam["felix-inference-seam<br/>Tier 2, planned<br/>(on-demand library + CLI #1225)"]
        digest["felix-core-digest<br/>Tier 3"]
    end

    subgraph HostState["Host-State Capture (Tier 3, #895)"]
        crontabcap["crontab-capture<br/>Tier 3<br/>(hourly, Persistent)"]
        scriptdrift["backup-script-drift<br/>Tier 3<br/>(daily, observe-only)"]
        driftcheck["agent-drift-check<br/>Tier 3<br/>(daily 06:00)<br/>monitors agent-prompt-sync,<br/>not modelled in this view"]
        drivercv["backup-drive-recover<br/>Tier 2, root system timer<br/>(startup + 03:45, planned #1181)"]
    end

    subgraph Observability["Observability (Tier 3)"]
        canary["felix-canary<br/>Tier 3<br/>(15-min, crash-loop stage #1133)"]
        datamountcheck["felix-data-mount-check<br/>Tier 3<br/>(once per boot, #1196)"]
    end

    subgraph Sync["Sync Services (Tier 3)"]
        obsidian["obsidian-sync<br/>Tier 3"]
        secondbrain["second-brain-sync<br/>Tier 3<br/>🗑 RETIRED #712"]
        vikunja_sync["felix-vikunja-sync-driver<br/>Tier 3<br/>(full-poll #518+#520)"]
    end

    subgraph Config["Config Files"]
        url_config["vikunja-base-url.txt<br/>/data/services/openclaw/config/<br/>mode 0644 — #520"]
        gateway_env["openclaw-gateway-env<br/>/data/services/openclaw/secrets/<br/>GOG_KEYRING_PASSWORD"]
        felix_google_creds["felix-google-personal-creds<br/>~/.config/felix/google/personal/<br/>calendar.events token (0600) — #699"]
        felix_gmail_creds["felix-google-personal-gmail<br/>~/.config/felix/google/personal/<br/>gmail.modify token (0600), planned — #1225"]
        email_key["anthropic-api-key-email<br/>/data/services/openclaw/secrets/anthropic-email<br/>workspace felix-email (0600), planned — #1225"]
    end

    subgraph External["External Dependencies"]
        tailscale["tailscale-serve:443"]
        anthropic["anthropic-api"]
        docker["docker"]
        systemd_sys["systemd<br/>(system manager)"]
        systemd_user["systemd --user<br/>(claude manager)"]
        gog["gog CLI<br/>(Workspace: mail/drive —<br/>Calendar migrated off #699)"]
        google_cal_api["Google Calendar API v3"]
        gmail_api["Gmail API<br/>gmail.googleapis.com"]
        livepatch_cloud["livepatch.canonical.com"]
        data_disk["/data<br/>(data.mount, data disk)"]
    end

    vikunja -->|"requires"| tailscale
    vikunja -->|"requires"| docker
    tailscale -.->|"port 443<br/>CRITICAL"| vikunja

    openclaw -->|"requires"| anthropic
    openclaw -->|"requires"| vikunja

    transcribe -->|"requires"| docker

    livepatch -->|"requires<br/>(outbound HTTPS, kernel patches)"| livepatch_cloud

    inbox -->|"requires"| openclaw
    habits -->|"requires"| openclaw
    habits -->|"requires<br/>(disambiguator only, #371)"| anthropic
    habitsweeper -->|"requires<br/>(POST due_date for<br/>day-specific habits)"| vikunja
    taskdet -->|"requires"| openclaw
    escalation -->|"requires"| openclaw
    digest -->|"requires"| openclaw

    main -->|"delegation<br/>(conversational +<br/>clarification reply, #579)"| calendar
    inbox -->|"deterministic helper call<br/>(route_calendar_event --create,<br/>no agent hop — closes #679)"| calendar_helper
    calendar -->|"requires<br/>(calendar_helper create, #699)"| calendar_helper
    calendar_helper -->|"requires<br/>(Calendar API v3, direct)"| google_cal_api
    calendar_helper -->|"reads credentials<br/>(personal OAuth token)"| felix_google_creds
    gmail_helper -->|"requires<br/>(Gmail API; no send path, #1225)"| gmail_api
    gmail_helper -->|"reads credentials<br/>(gmail.modify token; only consumer)"| felix_gmail_creds
    inference_seam -->|"requires<br/>(messages API, email workspace key)"| anthropic
    inference_seam -->|"reads key<br/>(email and smoke budget groups)"| email_key

    vikunja_sync -->|"GET /tasks/all<br/>GET /projects<br/>(full-poll, #518)"| vikunja
    vikunja_sync -->|"reads base URL<br/>(#520)"| url_config
    habits -->|"reads base URL<br/>(TP-02/TP-03/TP-04, #519)"| url_config
    escalation -->|"reads base URL<br/>(TP-10, #519)"| url_config
    taskdet -->|"reads base URL<br/>(TP-12, #519)"| url_config
    crontabcap -->|"produces-for<br/>(writes into an existing<br/>Restic source path, #895)"| restic
    scriptdrift -->|"monitors<br/>(repo vs deployed script;<br/>never writes, #903)"| restic
    restic -.->|"requires<br/>(/mnt/backups really mounted;<br/>best-effort recovery, #1181)"| drivercv

    docker -.->|"requires<br/>(RequiresMountsFor + BindsTo;<br/>Tier 0, #1196; installed 2026-12-08)"| data_disk
    openclaw -->|"requires<br/>(held by start guard, #1196)"| data_disk
    canary -->|"requires<br/>(held by start guard, #1196)"| data_disk
    crontabcap -->|"requires<br/>(held by start guard, #1196)"| data_disk
    datamountcheck -.->|"monitors<br/>(one critical page per boot<br/>when unmounted, #1196)"| data_disk

    canary -.->|"monitors<br/>(NRestarts, unprivileged;<br/>planned #1133)"| systemd_sys
    canary -.->|"monitors<br/>(NRestarts, own manager;<br/>planned #1133)"| systemd_user
    canary -.->|"monitors<br/>(RestartCount, nonexistent DOCKER_CONFIG;<br/>planned #1133)"| docker
```

## Reading the Diagram

| Symbol | Meaning |
|--------|---------|
| Solid arrow (`-->`) | Runtime dependency ("requires") |
| Dotted arrow (`-.->`) | Critical external ingress path; or a read-only monitoring edge (labelled `monitors`) |
| Subgraph shading | Tier grouping |

## Key Observations

- **Single point of failure**: All four agent services depend on
  openclaw-gateway, which in turn depends on both anthropic-api (external)
  and vikunja (internal). An openclaw outage disables all agent automation.
- **Critical ingress chain**: External HTTPS traffic reaches vikunja only
  through tailscale-serve on port 443. Loss of Tailscale severs remote
  access to task management.
- **Infrastructure isolation**: security-monitor has no upstream
  dependencies and no downstream consumers shown here; it operates
  independently.
- **Crash-loop detection reads, never acts (#1133, planned)**: `felix-canary`
  reads the persistent restart counters (`NRestarts` from the system manager
  and its own `claude` user manager, `RestartCount` from the docker daemon)
  without sudo or the journal. It never restarts or stops a unit. A manager it
  cannot read makes that scope `unknown`; the scope is never read as healthy.
- **One disk, one cause (#1196)**: the `/data` data disk is a shared
  dependency of docker (so vikunja and transcribe-api), the gateway and 17
  claude services. Without it they are held, not started against the bare
  folder on the root filesystem, and `felix-data-mount-check`, which has no
  `/data` dependency itself, sends the single page. The docker edge is planned
  until Kent runs the Tier-0 installer.
- **Sync independence**: obsidian-sync has no dependency on the core or
  agent tiers, so sync continues even during service outages.
  (second-brain-sync was retired 2026-07-12 — #712.)
- **Sync driver read-only contract**: felix-vikunja-sync-driver reads
  Vikunja state via the REST API (full-poll, GET only — never writes to
  Vikunja) and resolves the base URL from the shared config file
  (`vikunja-base-url.txt`, mode 0644 — not a secret). The same config
  file is consumed by the six touchpoint scripts migrated by #519.
- **Calendar substrate is now a Felix-owned helper (#699, closes #679)**:
  Google Calendar interactions no longer go through `gog`. The deterministic
  **`felix-calendar-helper`** CLI (run on-demand under a dedicated venv,
  `/data/services/openclaw/felix-calendar/venv`) talks to the Google Calendar
  API v3 directly, authenticating with a per-account personal OAuth token
  (`~/.config/felix/google/personal/`, scope `calendar.events`, 0600). Two
  callers: (1) `inbox-processing` reaches the calendar via a single
  deterministic helper call (`route_calendar_event --create`) — **no
  agent-to-agent delegation**, which is what closes #679; (2) `felix-admin-calendar`
  is now judgment-only (natural-language parsing + clarification round-trips
  for the conversational path relayed from `main`) and invokes the same helper
  instead of `gog`. The `gog` CLI is retained for its other Workspace surfaces
  (mail/drive) and its `GOG_KEYRING_PASSWORD` credential; only the Calendar
  surface migrated off it (#572 gog residual stays open).
- **Email foundations are on-demand and planned (#1225)**: `felix-gmail-helper`
  and `felix-inference-seam` run only when invoked, under the dedicated venv
  `/data/services/openclaw/felix-email/venv`; nothing depends on them yet (the
  email triage mission is the first caller). The helper has no send, draft,
  reply or permanent-delete path, and its token is used only by it. The seam
  reaches the Anthropic API with a separate workspace key and keeps no email
  content.
