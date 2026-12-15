---
id: data-flows.view
title: Data Flows (Rendered)
doc_type: guide
level: reference
status: approved
owners: ["@kentonium3"]
last_updated: '2026-12-15'
revision: v2.1
audience: agents_and_humans
updated_by: 'gmail-helper-inference-seam-01M9WC1X (#1225: +gmail helper and inference seam flows, planned) + repo-label-scheme-01M9K4R4 (#1201 — hard-fail filing labels P2 + issue type Bug, area/task-intel; cutover_362 query on status/needs-triage) + office4-backup-backoff-alert-01M9EJ9K (#1205: the canary also reads the office4 record for the 09:00 ET nightly deadline check, key office4-restic-backup-nightly) + office4-scheduled-backup-01M8WD9P (#913: +office4 subgraph — nightly LAN SFTP backup to office2 /mnt/backups/office4/repo and the uploaded record the canary reads; planned) + felix-rrule-adaptation-01M7TKNX (#1111: Felix task writes on Vikunja v2 PATCH; +rrule subgraph — sweeper occurrences, manage_habit, task helpers, rule inventory/repair, sync seed ledger; morning-list and escalation-reconcile edges corrected to the sync cache) + canary-deadman-backup-coverage-01M4XVY3 (#1063: +felix-health-check mutual watch in the observability subgraph; the canary tick is no longer annotated as waiting on #269) + crontab-backup-coverage-01M12V87 (#895: +crontab-capture — claude crontab captured hourly into /data/services/host-state/, which the existing Restic run already covers; replaces the accidental dependency on the security-monitor crontabs.txt baseline) + felix-canary-registry-01KX8T7B (#327: +observability subgraph — felix-canary + felix-trust-scan deterministic scanners sharing the #701 alert bus + #706 ledger) + restore-whatsapp-dm-reply-delivery-01KTVVHH (#588: +whatsapp_dm subgraph, +phone_wa input node) + #520 (felix-vikunja-sync-project-layer-and-url-config: +sync_driver subgraph, +url_config node)'
---

# data-flows.view

## GitHub-hosted issue queue (separate from office2; canaries pending)

```mermaid
flowchart LR
  Repo[Enrolled repository] -->|read| Collect[Collect]
  Collect --> Runtime[Original snapshot + trusted runtime artifacts]
  Runtime --> Infer[Infer: OIDC only]
  Infer <-->|federated HTTPS| Anthropic[Dedicated Anthropic workspace]
  Infer --> Proposal[Proposal artifact]
  Runtime --> Apply[Apply: issue write only]
  Proposal --> Apply
  Apply -->|guarded writes + receipts| Repo
```

Exact same-run artifact IDs, fatal digest checks and immutable runtime provenance
apply to all downloads. See [queue authority and limits](issue-queue-agents.md).

```mermaid
graph LR
    subgraph inputs["Input Sources"]
        browser["Browser<br/>(Mac/iPhone)"]
        obsidian_app["Obsidian<br/>(Mac/iPhone)"]
        phone_wa["WhatsApp on phone<br/>(operator +16179300916)"]
    end

    subgraph office2["office2"]
        vikunja_ui["Vikunja Web UI<br/>HTTPS :443 → :3456"]
        vikunja_db[("SQLite<br/>/data/services/vikunja/data")]
        ob_sync["Obsidian Sync<br/>daemon"]
        vault[("Obsidian Vault<br/>/home/kgale/second-brain")]
        restic["Restic Backup<br/>4AM daily"]
        backup_repo[("Backup Repo<br/>/mnt/backups")]
        audit["Security Audit<br/>3AM daily"]
        baselines[("Baselines<br/>/data/services/security-monitor")]
        crontab_src[("claude crontab<br/>/var/spool/cron")]
        crontab_capture["crontab-capture.timer<br/>hourly, Persistent"]
        crontab_artifact[("claude.crontab<br/>/data/services/host-state/")]
        o4_repo[("office4 restic repo<br/>/mnt/backups/office4/repo<br/>(#913)")]
        o4_record[("office4 backup record<br/>/mnt/backups/office4/state/<br/>last-backup.json (0640)")]

        subgraph doc_audit["Doc-Auditor (#343 scripts-first; Moment 0 + ledger added #362; cron path corrected #391)"]
            timer["felix-doc-auditor.timer<br/>OnCalendar=hourly"]
            service["felix-doc-auditor.service<br/>(oneshot)"]
            driver["scripts/doc_audit/run.py<br/>(Python driver)"]
            tick_signal[("last-tick.json<br/>/data/services/openclaw/<br/>felix-doc-auditor-driver/")]
            anthropic_key[("anthropic API key<br/>/data/services/openclaw/<br/>secrets/anthropic (0600)")]
            drift_events[("drift-events.jsonl<br/>/data/services/security-monitor/logs/")]
            activity_log[("doc-auditor-YYYY-MM-DD.md<br/>/home/kgale/second-brain/<br/>agents/logs/")]
            da_drift_signal["scripts/doc_audit/signals/<br/>drift_event.py<br/>(cron entry point — #391)"]
            da_handle_drift["scripts/doc_audit/helpers/<br/>handle_drift_events.py<br/>(library + replay CLI; updated_by #391)"]
            da_drift_moment0["scripts/doc_audit/routing/<br/>drift_moment0.py<br/>(shared routing helper — #391)"]
            da_drift_interp["scripts/doc_audit/judgment/<br/>drift_interpretation.py<br/>(Moment 0 — #362)"]
            da_tier_class["scripts/doc_audit/judgment/<br/>tier_classification.py<br/>(Moment 1 — #343)"]
            da_translator["scripts/doc_audit/routing/<br/>drift_to_proposed_edit.py<br/>(translator — #362)"]
            da_ledger["scripts/doc_audit/output/<br/>drift_ledger.py<br/>(append + read-only CLI — #362)"]
            da_ledger_file[("drift-events-ledger.jsonl<br/>/data/services/security-monitor/logs/<br/>(append-only — #362)")]
            da_cutover["scripts/doc_audit/helpers/<br/>cutover_362.py<br/>(one-shot — #362)"]
            da_cutover_marker[("cutover-362.done<br/>~/.config/doc-audit/<br/>(sentinel — #362)")]
            da_cursor[("drift-events.cursor<br/>/data/services/security-monitor/<br/>(reset to 0 by cutover_362)")]
            da_cleanup["scripts/doc_audit/helpers/<br/>cleanup_391.py<br/>(one-shot — #391)"]
            da_cleanup_marker[("cleanup-391.done<br/>~/.config/doc-audit/<br/>(sentinel — #391)")]
        end

        subgraph escalation["Escalation (#309 JSONL state)"]
            esc_agent["felix-admin-escalation<br/>(OpenClaw agent)"]
            esc_record["scripts/escalation/<br/>record_completion.py"]
            esc_reconcile["scripts/escalation/<br/>reconcile_completions.py"]
            esc_derive["scripts/escalation/<br/>derive_state.py"]
            esc_backfill["scripts/escalation/<br/>backfill_jsonl_from_comments.py"]
            esc_schema["scripts/escalation/<br/>schema.py<br/>(event-param validator)"]
            esc_hard_fail["scripts/escalation/<br/>hard_fail.py<br/>(Q10 bug filer, WP04)"]
            esc_jsonl[("escalation JSONL<br/>/data/services/openclaw/state/<br/>escalation/&lt;project-slug&gt;-<br/>escalation-history.jsonl")]
            esc_snapshot[("pre-phase6-snapshot.json<br/>/data/services/openclaw/state/<br/>escalation/")]
            vikunja_api["Vikunja REST API<br/>:3456 (via Tailscale)"]
            felix_file_issue["scripts/openclaw/agents/main/<br/>felix-file-issue.py"]
        end

        subgraph habits["Habits (#371 scripts-first morning + reply)"]
            hab_agent["felix-admin-habits<br/>(OpenClaw agent)"]
            hab_morning["scripts/habits/<br/>morning_checkin_list.py"]
            hab_query["scripts/habits/<br/>query_active_habits_v2.py<br/>(Phase 3 #306)"]
            hab_exclude["scripts/habits/<br/>exclude_completed_v2.py<br/>(Phase 3 #306)"]
            hab_parse["scripts/habits/<br/>parse_morning_reply.py"]
            hab_disambig["scripts/habits/judgment/<br/>disambiguate_reply.py<br/>(narrow LLM judgment)"]
            hab_record["scripts/habits/<br/>record_completion.py<br/>(Phase 3 #306, unchanged)"]
            hab_artifact[("morning-checkin-&lt;date&gt;.json<br/>/data/services/openclaw/state/<br/>habits/")]
            hab_history[("habits-history.jsonl<br/>/data/services/openclaw/state/")]
            hab_backfill["scripts/habits/<br/>backfill_jsonl_from_comments.py<br/>(Phase 4 #307, one-shot)"]
            hab_backfill_snapshot[("habits-history.jsonl.<br/>pre-phase4-backfill.bak<br/>/data/services/openclaw/state/")]
            anthropic_key_habits[("anthropic API key<br/>/data/services/openclaw/<br/>secrets/anthropic (0600)<br/>shared with doc-audit")]
        end

        subgraph enrichment["Enrichment (#310 Phase 7 JSONL state)"]
            tasker_agent["felix-admin-tasker<br/>(OpenClaw agent)"]
            tasker_record["scripts/enrichment/<br/>record_completion.py"]
            tasker_reconcile["scripts/enrichment/<br/>reconcile_completions.py"]
            tasker_jsonl[("enrichment-history.jsonl<br/>/data/services/openclaw/state/<br/>enrichment/")]
        end

        subgraph main_ops["Main Agent Ops (#374 session rotation)"]
            main_rotate["scripts/openclaw/helpers/<br/>rotate_main_session.py<br/>(#374 one-shot)"]
            main_sessions[("OpenClaw sessions<br/>/home/claude/.openclaw/<br/>agents/main/sessions/")]
            main_rotation_marker[("main-rotation-&lt;timestamp&gt;.done<br/>~/.config/openclaw/")]
        end

        url_config[("/data/services/openclaw/config/<br/>vikunja-base-url.txt<br/>mode 0644 — NOT a secret (#520)")]

        subgraph sync_driver["Felix-Vikunja Sync Driver (#518 full-poll + project layer #520)"]
            fvs_timer["felix-vikunja-sync.timer<br/>OnUnitActiveSec=5min"]
            fvs_service["felix-vikunja-sync.service<br/>(oneshot)"]
            fvs_driver["scripts/sync/driver.py<br/>(7-phase pipeline)"]
            fvs_task_cache[("task-cache.json<br/>/data/services/openclaw/<br/>state/sync/<br/>(atomic write, Phase 6)")]
            fvs_project_cache[("project-cache.json<br/>/data/services/openclaw/<br/>state/sync/<br/>(atomic write #520, Phase 6)")]
            fvs_conflict[("conflict-events.jsonl<br/>/data/services/openclaw/<br/>state/sync/<br/>(append, Phase 4 — task events only)")]
            fvs_tick[("last-tick.json<br/>/data/services/openclaw/<br/>state/sync/<br/>(atomic write, Phase 6)")]
            fvs_seed_ledger[("seed-ledger.jsonl<br/>/data/services/openclaw/<br/>state/sync/<br/>(#1111 baseline seeds)")]
        end

        subgraph rrule["RRULE v2 writes (#1111)"]
            hab_sweeper["scripts/habits/<br/>sweeper.py<br/>(felix-habit-sweeper)"]
            hab_manage["scripts/habits/<br/>manage_habit.py<br/>(pause / resume / remove)"]
            hab_drift["scripts/habits/<br/>schedule_loader.py<br/>--check-live"]
            vk_task_helpers["scripts/vikunja/<br/>create_task / update_task /<br/>preview_rule"]
            vk_rule_tools["scripts/vikunja/<br/>rule_inventory / rule_repair<br/>(operator-only)"]
            vk_repair_state[("vikunja-repair/&lt;run_id&gt;/<br/>/data/services/openclaw/state/<br/>(journal + before-images)")]
        end

        subgraph sdm["Signal-Driven Monitoring (#490 — felix-core-digest signal extraction + felix-heartbeat-gate)"]
            fcd_timer["felix-core-digest.timer<br/>OnUnitActiveSec=15min<br/>OnBootSec=3min"]
            fcd_service["felix-core-digest.service<br/>(oneshot, two chained ExecStart)"]
            sdm_summarize["scripts/openclaw/observation/<br/>summarize.py<br/>(existing — agent-log digest)"]
            sdm_tick["scripts/openclaw/observation/<br/>tick.py<br/>(NEW #490 — signal extraction)"]
            sdm_signals_cfg[("signals/config.toml<br/>scripts/openclaw/observation/<br/>(declarative signal defs — FR-005)")]
            openclaw_logs[("/tmp/openclaw/<br/>openclaw-YYYY-MM-DD.log<br/>(read-only)")]
            sdm_state[("per-signal state<br/>/data/services/openclaw/<br/>felix-core-digest-signals/state/<br/>(atomic write)")]
            sdm_tick_signal[("last-tick.json<br/>/data/services/openclaw/<br/>felix-core-digest-signals/<br/>(overwritten each cycle)")]
            sdm_ledger[("signals-ledger.jsonl<br/>/data/services/openclaw/<br/>felix-core-digest-signals/<br/>(append-only)")]
            felix_file_issue_sdm["scripts/openclaw/agents/main/<br/>felix-file-issue.py<br/>(shared subprocess)"]

            gate_timer["felix-heartbeat-gate.timer<br/>OnUnitActiveSec=30min<br/>OnBootSec=5min"]
            gate_service["felix-heartbeat-gate.service<br/>(oneshot)"]
            gate_run["scripts/openclaw/heartbeat_gate/<br/>run.py<br/>(NEW #490)"]
            gate_decide["gate.decide_deterministic(context)<br/>pure stdlib rule — NO LLM (#676)<br/>escalate iff novelty/has_tasks/errors"]
            heartbeat_contract[("HEARTBEAT.md<br/>/data/services/openclaw/data/<br/>(read; FR-010 contract)")]
            gate_decision[("last-gate-decision.json<br/>/data/services/openclaw/<br/>felix-heartbeat-gate/<br/>(overwritten each tick)")]
            gate_ledger[("gate-ledger.jsonl<br/>/data/services/openclaw/<br/>felix-heartbeat-gate/<br/>(append-only)")]
            openclaw_event["openclaw system event --mode now<br/>(subprocess, ONLY on ESCALATE<br/>or fallback)"]
            main_agent_sonnet["OpenClaw main agent<br/>(Sonnet 4.6)<br/>existing expensive-tier path"]
        end

        subgraph whatsapp_dm["WhatsApp DM Reply (#588 — restore-whatsapp-dm-reply-delivery-01KTVVHH)"]
            wa_gateway["openclaw-gateway<br/>WhatsApp channel<br/>(Baileys, allowlist)"]
            wa_main["main agent<br/>(embedded_run; session key<br/>agent:main:whatsapp:direct:&lt;peer&gt;)"]
            wa_subagent["felix-admin-* subagent<br/>(habits / tasker / escalation /<br/>calendar / capture)"]
            wa_channel_send["openclaw-gateway<br/>channel-send subsystem<br/>(WhatsApp plugin)"]
        end

        subgraph felix_deployer["Felix-Deployer Failure Notification (#595 — felix-deployer-ntfy-failure-notifications-01KTZ76F)"]
            fd_applier["felix-deployer applier<br/>(systemd-timer, 5-min)"]
            fd_notify["scripts/deploy/felix-deployer/<br/>notify.py<br/>(curl subprocess)"]
            fd_env_file[("env file<br/>/home/claude/.config/<br/>felix-deployer/env<br/>(FELIX_DEPLOYER_NTFY_TOPIC)")]
            fd_failed_dir[("deploys/failed/<br/>(source of truth)")]
        end

        subgraph observability["Observability — Deterministic Scanners + #701 Alert Bus (#327 canary / #683 trust-scan / #701 bus + #706 ledger)"]
            alert_bus["scripts/common/alert_bus.emit()<br/>(single canonical stream — INV-003;<br/>never raises)"]
            alert_ledger[("alert-bus ledger (#706)<br/>/data/services/alert-bus/<br/>ledger/&lt;date&gt;.jsonl")]

            canary_timer["felix-canary.timer<br/>(15-min)"]
            canary_service["felix-canary.service<br/>(oneshot; OnFailure shim)"]
            canary_run["scripts/canary/run.py --once<br/>(ADR-0006 gate-before-probe;<br/>no LLM, tokens=0)"]
            svc_inventory[("service-inventory.json<br/>health_check + status<br/>(declares what to watch)")]
            canary_ledger[("canary ledger<br/>/data/services/felix-canary/<br/>ledger/&lt;date&gt;.jsonl<br/>(every outcome every tick)")]
            canary_tick[("canary tick-signal<br/>state/last-tick.json<br/>(self-health pointer)")]
            canary_dedup[("dedup.json<br/>component_id → last_outcome")]

            hc_run["felix-health-check run.py<br/>(11:00 + 23:00 UTC; #1063<br/>dead-man's switch + backup check)"]
            hc_record[("health-check last-run.json<br/>(status + coverage_checks)")]
            backup_pointer[("backup pointer<br/>last-backup.json")]

            trust_timer["felix-trust-scan.timer<br/>(15-min)"]
            trust_run["scripts/trust/run_trust_scan.py<br/>(cron-drift + assertion verify;<br/>no LLM)"]
            trust_state[("seen-findings.json<br/>+ assertion-watermark.json")]
        end

        gmail_helper["gmail_helper (planned #1225)<br/>list/read/label/archive/trash<br/>no send path"]
        gmail_token[("gmail-token.json<br/>gmail.modify, 0600")]
        inf_seam["inference seam (planned #1225)<br/>infer() + budget cap"]
        inf_key[("secrets/anthropic-email<br/>0600")]
        inf_journal[("state/inference/{journal,alerts}<br/>content-free, 0750")]
    end

    subgraph office4["office4 (unmanaged peer, ADR-0008)"]
        o4_home[("/home/kgale<br/>minus excludes.txt")]
        o4_backup["office4-backup.timer<br/>03:30 daily, systemd --user (kgale)"]
        o4_local[("local record<br/>~/.local/state/office4-backup/")]
    end

    subgraph external["External"]
        anthropic_api["Anthropic API<br/>api.anthropic.com"]
        gmail_api["Gmail API<br/>gmail.googleapis.com"]
        gh_api["GitHub<br/>(via gh CLI)"]
        ntfy_sh["ntfy.sh<br/>(hosted push service)"]
        phone_ntfy["Kent (ntfy phone app<br/>subscribed to private topic)"]
    end

    gmail_helper -->|"reads, refreshes in place"| gmail_token
    gmail_helper -->|"HTTPS (messages list/get/modify/trash)"| gmail_api
    inf_seam -->|"reads key"| inf_key
    inf_seam -->|"HTTPS (anthropic-python SDK)<br/>may carry email text for classification"| anthropic_api
    inf_seam -->|"reserve/settle under flock<br/>ids and counts only"| inf_journal

    fd_applier -->|"on manifest apply failure"| fd_notify
    fd_applier -->|"writes failure record (source of truth)"| fd_failed_dir
    fd_env_file -.->|"EnvironmentFile=-<br/>(non-fatal if missing)"| fd_applier
    fd_notify -->|"HTTPS POST (curl --max-time 10)<br/>per ntfy-notification-v1 contract"| ntfy_sh
    ntfy_sh -->|"ntfy push (websocket / FCM)"| phone_ntfy

    %% Observability — deterministic scanners share the #701 bus (siblings, DEC-007)
    canary_timer -->|"systemd activation"| canary_service
    canary_service -->|"ExecStart (--once)"| canary_run
    canary_run -->|"read health_check + status<br/>(a component = a declared check)"| svc_inventory
    canary_run -->|"emitting outcomes only<br/>(dedup: transition/6h window)"| alert_bus
    canary_run -->|"append every outcome (FR-008)"| canary_ledger
    canary_run -->|"atomic write (FR-010)"| canary_tick
    canary_run -->|"atomic write"| canary_dedup
    canary_service -.->|"OnFailure: non-zero exit<br/>(runner-level fault, SC-006)"| alert_bus
    canary_tick -.->|"registered as own health_check<br/>(key_ledger, #1063)"| svc_inventory
    hc_run -->|"dead-man's switch: evaluate the tick<br/>via the canary's own evaluator"| canary_tick
    hc_run -->|"independent backup check<br/>(same key_ledger)"| backup_pointer
    hc_run -->|"read declarations"| svc_inventory
    hc_run -->|"one alert; coverage details first"| alert_bus
    hc_run -->|"atomic write"| hc_record
    canary_run -.->|"#891: is the health check running?"| hc_record

    trust_timer -->|"systemd activation → oneshot"| trust_run
    trust_run -->|"findings + drift_resolved<br/>(24h re-alert cadence)"| alert_bus
    trust_run -->|"atomic write"| trust_state

    alert_bus -->|"curl POST (fail-safe)<br/>single canonical topic"| ntfy_sh
    alert_bus -->|"append redacted record<br/>even on delivery failure (#706)"| alert_ledger

    browser -->|"HTTPS via Tailscale Serve"| vikunja_ui
    vikunja_ui --> vikunja_db
    obsidian_app -->|"Obsidian Sync"| ob_sync
    ob_sync --> vault
    vikunja_db -->|"included in"| restic
    vault -->|"included in"| restic
    restic --> backup_repo
    audit --> baselines
    crontab_src -->|"crontab -l, hourly"| crontab_capture
    crontab_capture -->|"atomic write, on change only"| crontab_artifact
    crontab_artifact -.->|"already inside an existing<br/>Restic source path"| restic

    %% office4 nightly backup (#913, live since 2026-12-03) — LAN SFTP, jailed account office4-backup
    o4_home -->|"restic backup --host Office4"| o4_backup
    o4_backup -->|"restic sftp, LAN 192.168.1.158:22<br/>as office4-backup (chroot)"| o4_repo
    o4_backup -->|"EXIT trap, every run"| o4_local
    o4_local -->|"sftp put → chmod 640 → atomic rename"| o4_record
    canary_run -->|"read as claude<br/>(entry office4-restic-backup;<br/>09:00 ET deadline key<br/>office4-restic-backup-nightly, #1205)"| o4_record

    timer -->|"systemd"| service
    service -->|"exec"| driver
    driver -->|"read (0600)"| anthropic_key
    driver -->|"read"| drift_events
    driver -->|"HTTPS (anthropic-python SDK)"| anthropic_api
    driver -->|"subprocess (kg-felix-bot PAT)"| gh_api
    driver -->|"append"| activity_log
    driver -->|"write (atomic rename)"| tick_signal
    audit -->|"writes drift events"| drift_events

    driver -->|"per drift event:<br/>invoke signal source (cron path — #391)"| da_drift_signal
    da_drift_signal -->|"read (from cursor)"| drift_events
    da_drift_signal -->|"delegate route_drift_event()<br/>(cron path)"| da_drift_moment0
    da_handle_drift -.->|"delegate route_drift_event()<br/>(operator replay only)"| da_drift_moment0
    da_drift_moment0 -->|"Moment 0: invoke<br/>(when [drift_interpretation].enabled=true)"| da_drift_interp
    da_drift_interp -->|"read (0600,<br/>via shared JudgmentClient)"| anthropic_key
    da_drift_interp -->|"HTTPS (anthropic-python SDK,<br/>claude-haiku-4-5-20251001)"| anthropic_api
    da_drift_moment0 -.->|"on PROPOSED_EDIT, conf >=0.80"| da_translator
    da_translator -.->|"ProposedEdit<br/>(change_type=drift_derived)"| da_tier_class
    da_drift_moment0 -->|"all branches:<br/>append AuditLedgerEntry"| da_ledger
    da_ledger -->|"file append<br/>(atomic rename)"| da_ledger_file
    da_drift_moment0 -.->|"JUDGMENT_REQUIRED /<br/>NO_CHANGE_NEEDED /<br/>RETRY_EXHAUSTED:<br/>file/close [doc-audit] issue"| gh_api

    da_cutover -->|"list+comment+close<br/>13 pre-#362 P3 issues"| gh_api
    da_cutover -->|"reset to 0"| da_cursor
    da_cutover -->|"write sentinel"| da_cutover_marker

    da_cleanup -->|"comment+close<br/>13 broken-pipeline artifact<br/>issues #378-#390"| gh_api
    da_cleanup -->|"write sentinel"| da_cleanup_marker

    esc_agent -->|"event: invoke"| esc_record
    esc_agent -->|"tick start: invoke"| esc_reconcile
    esc_agent -->|"per-task: invoke"| esc_derive
    esc_record -->|"Vikunja side-effect FIRST<br/>(PATCH /api/v2 done/due_date + readback, #1111)"| vikunja_api
    esc_record -->|"state_log.append LAST<br/>(canonical write)"| esc_jsonl
    esc_record -.->|"validate_event_params<br/>(EscalationSchemaError)"| esc_schema
    esc_reconcile -->|"read cache (no Vikunja call)"| fvs_task_cache
    esc_reconcile -->|"synthetic record<br/>(--no-vikunja, source=reconcile)"| esc_record
    esc_reconcile -->|"Q10 hard-fail<br/>(malformed/phantom/derive_state)"| esc_hard_fail
    esc_derive -->|"state_log.read"| esc_jsonl
    esc_backfill -->|"GET comments (read-only)"| vikunja_api
    esc_backfill -->|"snapshot BEFORE writes"| esc_snapshot
    esc_backfill -->|"state_log.append<br/>(source=backfill)"| esc_jsonl
    esc_hard_fail -->|"dedup_existing_open<br/>(gh issue list --search)"| gh_api
    esc_hard_fail -->|"file_hard_fail_bug<br/>(subprocess)"| felix_file_issue
    felix_file_issue -->|"gh api POST /issues<br/>(P2, area/task-intel, type Bug)"| gh_api

    hab_agent -->|"morning tick: invoke"| hab_morning
    hab_agent -->|"reply tick: invoke"| hab_parse
    hab_morning -->|"python-import"| hab_query
    hab_morning -->|"python-import"| hab_exclude
    hab_query -->|"read cache: Habits, due<=EOD-ET,<br/>done=false, not (PAUSED)"| fvs_task_cache
    hab_exclude -->|"state_log.read (habits)"| hab_history
    hab_morning -->|"atomic write<br/>(canonical ordering)"| hab_artifact
    hab_parse -->|"read (per-date)"| hab_artifact
    hab_parse -->|"per tuple: subprocess<br/>(--source kent_reply --idempotent)"| hab_record
    hab_parse -.->|"on judgment_required only"| hab_disambig
    hab_disambig -->|"read (0600)"| anthropic_key_habits
    hab_disambig -->|"HTTPS (anthropic-python SDK,<br/>claude-haiku-4-5)"| anthropic_api
    hab_record -->|"three-write (Phase 3 #306)<br/>PATCH /api/v2 done=true (#1111) + PUT comment"| vikunja_api
    hab_record -->|"state_log.append (habits)"| hab_history

    hab_backfill -->|"GET comments (read-only)"| vikunja_api
    hab_backfill -->|"snapshot BEFORE writes"| hab_backfill_snapshot
    hab_backfill -->|"state_log.append<br/>(source=historical-backfill)"| hab_history

    tasker_agent -->|"per state transition: invoke"| tasker_record
    tasker_agent -->|"create / edit / preview (#1111)"| vk_task_helpers
    hab_agent -->|"add (preview + create)"| vk_task_helpers
    hab_agent -->|"pause / resume / remove"| hab_manage
    hab_manage -->|"PATCH /api/v2 description<br/>or end_series (never delete)"| vikunja_api
    vk_task_helpers -->|"POST /api/v2/projects/{id}/tasks,<br/>PATCH /api/v2, occurrences/preview"| vikunja_api
    hab_sweeper -->|"GET /api/v2 pause check,<br/>occurrences?count=1, PATCH due_date"| vikunja_api
    hab_sweeper -->|"append auto_skipped"| hab_history
    hab_drift -->|"GET /api/v2/tasks/{id}<br/>(read-only)"| vikunja_api
    fvs_driver -->|"atomic replace (baseline seeds)"| fvs_seed_ledger
    vk_rule_tools -->|"read --seed-ledger"| fvs_seed_ledger
    vk_rule_tools -->|"GET /api/v2, PATCH /api/v2<br/>(repair --apply only)"| vikunja_api
    vk_rule_tools -->|"journal + before-images"| vk_repair_state
    tasker_record -->|"Vikunja side-effect FIRST<br/>(PUT [Felix] enrichment comment)"| vikunja_api
    tasker_record -->|"state_log.append SECOND<br/>(fcntl-locked; FR-013 soft-fail)"| tasker_jsonl
    tasker_reconcile -->|"GET tasks + comments (read-only)"| vikunja_api
    tasker_reconcile -->|"subprocess (--no-vikunja<br/>--source backfill)"| tasker_record

    main_rotate -->|"rename *.jsonl → *.reset.&lt;ts&gt;<br/>(operator post-AGENTS.md deploy)"| main_sessions
    main_rotate -->|"write marker"| main_rotation_marker

    fcd_timer -->|"systemd activation"| fcd_service
    fcd_service -->|"ExecStart 1 (must exit 0)"| sdm_summarize
    fcd_service -->|"ExecStart 2 (only if summarize 0)"| sdm_tick
    sdm_tick -->|"read (FR-005 declarative)"| sdm_signals_cfg
    sdm_tick -->|"read (rolling window)"| openclaw_logs
    sdm_tick -->|"per-signal: atomic write<br/>(FR-004 persistent counters)"| sdm_state
    sdm_tick -.->|"threshold cross + no open dedup match:<br/>subprocess (FR-002/FR-003)"| felix_file_issue_sdm
    felix_file_issue_sdm -->|"gh issue create<br/>(kg-felix-bot PAT; C-001/C-005)"| gh_api
    sdm_tick -->|"atomic write<br/>(canonical health signal)"| sdm_tick_signal
    sdm_tick -->|"append per filing<br/>(NFR-004 audit trail)"| sdm_ledger

    gate_timer -->|"systemd activation"| gate_service
    gate_service -->|"ExecStart"| gate_run
    gate_run -->|"read (PRIMARY INPUT)"| sdm_tick_signal
    gate_run -->|"read (FR-010 contract)"| heartbeat_contract
    gate_run -->|"in-process pure rule<br/>(no LLM, tokens=0; #676)"| gate_decide
    gate_run -.->|"ONLY on ESCALATE_TO_SONNET<br/>OR fallback (FR-008/FR-011)"| openclaw_event
    openclaw_event -->|"wake existing main-agent path"| main_agent_sonnet
    gate_run -->|"atomic write per tick<br/>(FR-009 audit surface)"| gate_decision
    gate_run -->|"append per tick<br/>(NFR-001 cost telemetry)"| gate_ledger

    fvs_timer -->|"systemd activation"| fvs_service
    fvs_service -->|"exec"| fvs_driver
    fvs_driver -->|"read base URL<br/>(env var or file fallback)"| url_config
    fvs_driver -->|"GET /tasks/all + GET /projects<br/>(full-poll, read-only — SC-009)"| vikunja_api
    fvs_driver -->|"atomic write<br/>(Phase 6)"| fvs_task_cache
    fvs_driver -->|"atomic write<br/>(Phase 6 — #520)"| fvs_project_cache
    fvs_driver -->|"append<br/>(Phase 4 — task events only)"| fvs_conflict
    fvs_driver -->|"atomic write<br/>(Phase 6)"| fvs_tick
    fvs_driver -.->|"subprocess<br/>(unsafe task events only,<br/>three delivery guards)"| openclaw_event

    hab_query -->|"read base URL<br/>(TP-02/TP-03/TP-04, #519)"| url_config
    esc_record -->|"read base URL<br/>(TP-10, #519)"| url_config
    tasker_record -->|"read base URL<br/>(TP-12, #519)"| url_config

    phone_wa -->|"inbound DM<br/>(WhatsApp Web — Baileys)"| wa_gateway
    wa_gateway -->|"embedded_run<br/>(session per channel+peer)"| wa_main
    wa_main -.->|"delegate (conditional)<br/>via openclaw-agent dispatch"| wa_subagent
    wa_subagent -.->|"reply text"| wa_main
    wa_main -->|"reply text<br/>(embedded_run completion)"| wa_channel_send
    wa_channel_send -->|"[whatsapp] Sending<br/>(reply to originating DM thread)"| phone_wa
```
