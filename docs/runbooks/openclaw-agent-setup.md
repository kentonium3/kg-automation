---
title: OpenClaw Agent Setup
doc_type: runbook
status: approved
audience: agents_and_humans
last_updated: '2026-11-27'
last_validated: '2026-07-05'
updated_by: '#1146 (announce agents: tool policy; live agents.entries shape) + #374 + vikunja-client-and-habits-weekly-report-01KTKSFT (#561) + felix-calendar-subagent-extraction-01KTTA33 (#579) + restore-whatsapp-dm-reply-delivery-01KTVVHH (#588) + agent-runtime-env-guardrails-01KWT3GH (#658) + #1122 (smoke command scoped to ≤2026.7.x; 2026.11.7 version + selfChatMode) + #1135 (TOOLS.md retired; tool mechanics live in AGENTS.md; prompt budgets)'
revision: v1.7
---

# OpenClaw agent setup

How to register and deploy an OpenClaw agent on office2. Every Felix agent
(felix-admin-capture, felix-admin-habits, felix-admin-tasker, etc.) follows
this pattern.

## Two registrations, not one

An agent must be registered in **both** of these systems:

1. **Governance registry** (`docs/constitution/agent-registry.json`) — who
   the agent is, its autonomy level, and its team. This is the kg-automation
   record.
2. **OpenClaw config** (`~/.openclaw/openclaw.json` on office2) — how
   OpenClaw discovers and runs the agent. Without this, delegation fails
   with "Unknown agent id."

Neither is sufficient alone. The governance registry without OpenClaw
registration means the agent exists on paper but can't run. OpenClaw
registration without governance means the agent runs but isn't tracked
under Felix's governance framework.

## Per-agent workspace files

Each agent has a workspace directory at `/data/services/openclaw/<agent-name>/`.
These files define the agent's identity and behavior.

**Workspaces are self-contained (no inheritance).** OpenClaw loads each configured
agent's prompt files strictly from that agent's own workspace directory — it does
**not** fall back to `defaults.workspace` for a configured agent (source-verified in
[#553](https://github.com/kentonium3/kg-automation/issues/553): `plan.js` loads
`path.join(workspaceDir, "SOUL.md")` with no fallback). Every applicable workspace
must therefore carry its shared invariants (privacy boundary, Output Discipline) in
its own files. The `defaults.workspace/` directory is the factory scaffold for
*unconfigured* agents, not a base layer configured Felix agents inherit from.

**Author to the standard.** Which concern belongs in which file — and which
invariants must be present per workspace — is governed by the
[OpenClaw Workspace Authoring Standard](<../design/openclaw-workspace-authoring-standard.md>)
(#587). The tables below summarize; the standard is authoritative. Validate a
workspace against it with:

```bash
python3 -m scripts.openclaw.agents.validate_workspace --json
```

### Required files

| File | Purpose |
|------|---------|
| **AGENTS.md** | Standing orders — the agent's complete operational instructions. Scope, workflow, constraints, delegation rules, **and its tool mechanics** (paths, endpoints, API skills, date handling, helper invocations), in a named section beside the step that uses them. This is the longest and most important file. Its size budget is in `scripts/openclaw/agents/prompt_budgets.py` (18,000 UTF-16 units by default under OpenClaw's 20,000 injection limit; calendar 12,000); register a new agent there. |
| **SOUL.md** | Voice, tone, and stance — how the agent writes ("write as Kent"). Per the authoring standard, SOUL carries only a one-line privacy **stance** ("I work only where I'm invited"); the *enforceable* privacy rule and the role/purpose live in AGENTS.md, **not** in SOUL. |
| **IDENTITY.md** | Short identity card — name, emoji, creature type, vibe. OpenClaw reads this to display agent identity in `openclaw agents` output. |

### Optional files

| File | Purpose | When to include |
|------|---------|-----------------|
| **USER.md** | Information about the human the agent serves — name, timezone, preferences. | When the agent communicates with the user directly. |
| **HEARTBEAT.md** | Periodic check tasks the agent runs on heartbeat intervals. | When the agent has scheduled proactive work. Empty file or omit if agent only runs via delegation. |
| **BOOTSTRAP.md** | First-run instructions. Agent reads it on first session, then deletes it. | Only during initial agent creation. |

**Do not create `TOOLS.md`.** OpenClaw 2026.11.7 no longer injects it (#1135), so
nothing in it reaches the model. Put tool mechanics in an `AGENTS.md` section.
`scripts/openclaw/agents/tests/test_tools_md_retired.py` fails if an active
workspace carries one, and agent-prompt-sync archives and removes any deployed copy.

### Example: IDENTITY.md

```markdown
# IDENTITY.md

- **Name:** Felix (Admin Tasker)
- **Creature:** Task intelligence agent
- **Vibe:** Precise, structured, deliberate — every task gets the right shape
- **Emoji:** 🎯
```

### Example: SOUL.md

Per the authoring standard, SOUL is voice/stance only — the role/purpose lives in
AGENTS.md and the enforceable privacy rule in AGENTS.md:

```markdown
# SOUL.md — felix-admin-tasker

## Voice — write as Kent

Follow the same voice principles as other Felix agents. First person,
direct, no filler.

## Privacy stance

I work only where I'm invited. (Kent's private growth content lives in a
separate laptop/phone-only vault office2 never joins, so it is never present
here — privacy by physical exclusion, #848; no in-prompt never-touch rule to
carry.)
```

### Output Discipline (Hard Rules) — standard for user-facing surfaces

Any agent whose AGENTS.md or standing orders surface to user-facing
WhatsApp (announce-channel cron messages, direct replies, escalation
pings) MUST carry the canonical Output Discipline Hard Rules block.
The canonical source is `scripts/openclaw/agents/felix-admin-capture/AGENTS.md`
(currently lines ~33–84). As of mission
`vikunja-client-and-habits-weekly-report-01KTKSFT` (#561 co-shipped
output discipline), the same block is also installed on
`felix-admin-habits` and audited on `felix-admin-escalation` and
`felix-admin-tasker`.

The three Hard Rules forbid:

1. Any preamble before the `Sent by <agent-id>:<model>` identity line in
   a user-facing message.
2. Between-tool-calls narration (the agent talking to itself in the
   announce channel).
3. Any text — internal reasoning, planning, monologue — appearing
   above the identity line in cron-fired announce messages.

When deploying a new agent that emits user-facing WhatsApp, copy the
canonical block from felix-admin-capture's AGENTS.md verbatim and adapt
only the `<agent-id>` placeholder. Agents that do NOT emit user-facing
WhatsApp must carry an explicit "no user-facing WhatsApp" annotation in
their standing orders so the audit trail records the deliberate
non-application of the rules.

### Delivery doctrine block (#1143) — required for announce-cron agents

An agent whose cron uses `delivery.mode: "announce"` (today: felix-admin-capture,
felix-admin-escalation, felix-admin-habits) MUST carry `DELIVERY_DOCTRINE_BLOCK`
from `scripts/openclaw/agents/delivery_doctrine.py` byte-for-byte. It says the
final reply is the only delivery path and forbids searching for or calling any
send/notify/agent tool. Under OpenClaw 2026.11.7 Code Mode, prompt wording such
as "Send Kent ONE WhatsApp" led capture to call `conversations_send` and invent
`send()`, which looped until the turn was stopped and nothing was delivered.
The block also forbids `automations` / `record_result` (OpenClaw's injected
hint says "record no_change", and a recorded no_change suppresses the final
reply) and repeating an unchanged call rejected for invalid input or schema.
When you add an announce agent, add it to `ANNOUNCE_AGENTS` and copy the block in;
`scripts/openclaw/agents/tests/test_delivery_doctrine.py` enforces the block and
rejects send/ship wording outside it.

### Announce agents: tool policy (#1146)

An agent whose cron delivers by `announce` delivers only through its final
reply (the delivery doctrine, #1143). Wording alone does not enforce that, so
each announce agent also holds a capability deny in live `openclaw.json`:
`agents.entries.<id>.tools.deny = ["conversations_*", "sessions_*", "message", "automations"]`.
The four groups are the send, session, notify and automation tools the doctrine
forbids; `exec` and the runtime tools stay available. It is a second layer behind
the prompt, not a replacement (see
[security-posture.md](<../design/architecture/security-posture.md>)).

- **Set it through the deploy pipeline, never by hand.** The reference is manifest
  `deploys/queued/announce-agent-tool-deny.yaml` and its entrypoint
  `scripts/deploy/deploy-announce-agent-tool-deny.py`; the pattern is in
  [deploy/discipline.md](<./deploy/discipline.md#editing-openclawjson-through-a-manifest>).
- **A new announce agent needs both**: the doctrine block above and the deny.
  Copying the block alone leaves the capability open. Do **not** extend the
  existing entrypoint's `TARGETS`. Its write-once receipt records exactly the
  original three agents, and receipt validation refuses any other set. Instead,
  add a new entrypoint and manifest, with their own receipt path, modelled on
  `deploy-announce-agent-tool-deny.py`.
- The entrypoint refuses an agent that already has `tools.allow`/`alsoAllow` or a
  different `tools.deny`, because patched arrays replace.

### Runtime-environment guardrails (#662, corrects #658) — canonical invocation form

Every command a newly-authored agent prompt emits that invokes a repo helper
MUST use the canonical, **self-contained checkout-`cd`** form. Do **not** rely on
the current working directory, an inherited `PYTHONPATH`, `~`/`HOME` expansion, or
a guessed checkout path — those are the recurring silent-failure / wrong-location
bug class this guardrail eliminates fleet-wide.

**Why the `${PYTHONPATH:?}` form (#658) was wrong.** OpenClaw's `exec` tool runs
commands in a sanitized subshell that **strips `PYTHONPATH`**, so
`cd "${PYTHONPATH:?PYTHONPATH unset}"` exits 127 ("PYTHONPATH unset") on every
cron run. #662 corrects #658: the only form that works is the exact checkout-`cd`.

**Canonical form** — `cd` into the exact OpenClaw checkout, then invoke a relative
helper. No env-var dependence, no path guessing:

```bash
cd /home/claude/kg-automation && python3 -m scripts.<pkg>.<mod> [absolute args]
# file-path variant — ONLY for a self-contained script (see caveat below):
cd /home/claude/kg-automation && python3 scripts/<path>.py [absolute args]
```

**Prefer the `-m scripts.<pkg>.<mod>` form for every repo helper.** The file-path
variant (`python3 scripts/<path>.py`) puts the *script's own directory* on
`sys.path[0]`, NOT the repo root — so any helper that does `import scripts.…` /
`from scripts.… import …` fails with `ModuleNotFoundError` when run by path (the
`cd` sets the cwd but the cwd is not on `sys.path` for a script invocation). The
file-path form is safe ONLY for a truly self-contained script that never imports
the `scripts` package. When in doubt, use `-m` — it always puts the checkout
(cwd) on `sys.path`. (Standing rule; see the "Helper -m invocation" memory.)

The checkout path is `/home/claude/kg-automation` **exactly** — it is a deploy
invariant on office2 (the repo is always cloned there for the `claude` user).

**Banned shapes** (each is a guard violation):

- A **`${PYTHONPATH:?…}` anchor** such as `cd "${PYTHONPATH:?…}" && …` or
  `python3 "${PYTHONPATH:?…}/scripts/…py"` — it exits 127 under `exec`'s
  PYTHONPATH sanitization (`pythonpath_anchor`).
- A **bare** `python3 -m scripts.<mod>` with no `cd /home/claude/kg-automation`
  anchor — it fails with `ModuleNotFoundError` from the deployed workspace cwd
  (`bare_m_scripts`).
- A **relative** `python3 scripts/<path>.py`, or a **bare imperative**
  `scripts/<path>.py` in prose, with no checkout-`cd` anchor — same failure mode
  (`relative_script`).
- A **hardcoded absolute path** such as `python3 /home/claude/kg-automation/scripts/…py`
  — use the relative `cd … && python3 scripts/…py` form instead (`hardcoded_abs_path`).
- A `~`/`HOME`-relative **write** — write to a canonical absolute anchor instead
  (`home_relative_write`). (Reads of `~/.openclaw/…`, OpenClaw's own stable home,
  are permitted, with one exception below.)
- Any mention of `~/.openclaw/workspace` (any home spelling, prose or command) —
  that is OpenClaw's unused starter default, not the configured workspace; name
  the workspace `service-inventory.json` records for the agent instead
  (`stale_default_workspace`, #1204).

Helper path arguments must be **absolute** so the `cd` never breaks a
cwd-relative argument.

**Enforcement (two layers, same checker).** The shared deterministic checker is
`scripts/openclaw/agents/env_assumptions.py`. It is consumed by:

- `validate_workspace.py`'s **`runtime_env_assumptions`** check
  (`check_runtime_env_assumptions()`) — run at authoring time via
  `cd /home/claude/kg-automation && python3 -m scripts.openclaw.agents.validate_workspace`,
  so a workspace carrying a banned shape is rejected before it is ever deployed.
- The **Test-CI env-assumption guard**
  (`scripts/openclaw/agents/tests/test_env_assumptions_guard.py`) — rides the
  existing pytest Test CI and turns red on any unremediated invocation across
  all agent prompts.

If a specific line is a deliberate, documented exception, waive it inline with a
marker on the same or preceding line:
`# env-guard: waive <kind> — <reason>` (kinds: `bare_m_scripts`, `relative_script`,
`pythonpath_anchor`, `hardcoded_abs_path`, `home_relative_write`). Prefer
conversion over waiver.

## OpenClaw configuration

### openclaw.json agent entry

Register the agent in `~/.openclaw/openclaw.json`. Note: the live 2026.11.7 config keys agents as a map, `agents.entries.<id>` (plus `agents.ownership`), not the `agents.list[]` array this example shows; read the live file's shape before editing, and edit through `openclaw config patch` (see the announce-agent note above), not a direct file write. Historical array form:

```json
{
  "id": "felix-admin-tasker",
  "name": "felix-admin-tasker",
  "workspace": "/data/services/openclaw/tasker-agent",
  "agentDir": "/home/claude/.openclaw/agents/felix-admin-tasker/agent",
  "model": "anthropic/claude-sonnet-4-6"
}
```

| Field | Value |
|-------|-------|
| `id` | Agent identifier — must match what other agents use for delegation |
| `name` | Display name (typically same as id) |
| `workspace` | Path to the agent's workspace directory containing AGENTS.md, SOUL.md, etc. |
| `agentDir` | Path to the agent's runtime directory under `~/.openclaw/agents/` |
| `model` | LLM model for this agent (see Model Tier Assignment below) |

### Model Tier Assignment

New agents default to Haiku (`anthropic/claude-haiku-4-5`) — the global
default in `openclaw.json`. Only use Sonnet or higher when the task requires
complex multi-step reasoning, trend analysis, or orchestration.

When registering a new agent:

1. **Set the `model` field** in the `openclaw.json` agent entry
2. **Add `model`, `model_policy`, and `model_rationale`** to the agent's
   entry in `docs/constitution/agent-registry.json`
3. **Update `AGENT-REGISTRY.md`** with the model assignment

Model policy values:
- **pinned**: Must stay on this model. Change requires validation with
  representative production inputs and documented justification.
- **optimizable**: May move to a cheaper model if one passes quality validation.

If Sonnet is needed, document why in `model_rationale`. If unsure, start with
Haiku and validate — it's easier to upgrade than to discover a downgrade broke
something.

### Agent runtime directory

Create `~/.openclaw/agents/<agent-id>/agent/` and add `auth-profiles.json`.
Copy from an existing agent:

```bash
mkdir -p ~/.openclaw/agents/felix-admin-tasker/agent
cp ~/.openclaw/agents/felix-admin-capture/agent/auth-profiles.json \
   ~/.openclaw/agents/felix-admin-tasker/agent/
```

## Restart and verification

OpenClaw reads `openclaw.json` at startup. After adding or modifying an
agent entry, restart the gateway:

```bash
systemctl --user restart openclaw-gateway.service
```

Verify the agent is visible:

```bash
openclaw agents
```

The output should show the new agent with its identity (from IDENTITY.md),
workspace path, and model.

## Deploy pipeline (post-#567)

As of mission `agent-prompt-deploy-pipeline-01KTMDDD` (#567), the agent
prompt files (`AGENTS.md`, `IDENTITY.md`, `SOUL.md`, `USER.md`)
under `scripts/openclaw/agents/<slug>/` in the repo are **auto-synced** to
their deployed locations under `/data/services/openclaw/<deploy-dir>/`
within 5 minutes of any merge to `main`. A retired `TOOLS.md` left in a deploy
dir is archived and removed by the same pipeline (#1135).

The pipeline is operator-owned but agent-readable:

- **Helper**: `scripts/openclaw/deploy/deploy_agent_prompts.py` (stdlib-only Python)
- **Systemd timer + service**: `scripts/openclaw/deploy/agent-prompt-sync.{timer,service}` (deployed to `~/.config/systemd/user/` on office2 as the `claude` user)
- **Audit log**: `/data/services/openclaw/deploy/agent-prompt-sync.jsonl` (append-only JSONL)
- **Operator runbook**: [`agent-prompt-sync-ops.md`](<./agent-prompt-sync-ops.md>)

**Implications for new-agent deployment**:

1. Manual `scp` of agent prompt files to the deploy dir is **no longer
   required** post-merge. The sync helper picks up the new files on its next
   tick (≤5 min).
2. Manual file copies remain as the **fallback** path when the helper is
   broken, being bootstrapped, or stopped (e.g., during incident response).
3. Slug → deploy-dir mapping is sourced from `service-inventory.json`
   `services[openclaw].agents.<slug>.workspace`. New agents must be registered
   there with both `source_in_repo` AND `workspace` populated before the sync
   helper will pick them up.
4. `HEARTBEAT.md`, `*.tmpl`, and `*.bak*` are explicitly excluded from sync —
   they live in the deploy dir but are not repo-sourced (or, for `*.tmpl`, are
   templates not intended for runtime). Any other non-prompt filename is excluded
   by the `IN_SCOPE_FILENAMES` allowlist ({AGENTS, IDENTITY, SOUL, USER}.md; `TOOLS.md` is in `RETIRED_FILENAMES`, #1135).
5. The sync helper does NOT restart openclaw. Prompt changes take effect at
   the agent's next session-init (next cron tick).

## Current agent layout

```
/data/services/openclaw/
├── inbox-agent/          ← felix-admin-capture
│   ├── AGENTS.md
│   ├── BOOTSTRAP.md
│   ├── HEARTBEAT.md
│   ├── IDENTITY.md
│   ├── SOUL.md
│   └── USER.md
├── habits-agent/         ← felix-admin-habits
│   ├── AGENTS.md
│   ├── BOOTSTRAP.md
│   ├── HEARTBEAT.md
│   ├── IDENTITY.md
│   ├── SOUL.md
│   └── USER.md
├── escalation-agent/     ← felix-admin-escalation
│   ├── AGENTS.md
│   ├── HEARTBEAT.md
│   ├── IDENTITY.md
│   ├── SOUL.md
│   └── USER.md
├── tasker-agent/         ← felix-admin-tasker
│   ├── AGENTS.md
│   ├── IDENTITY.md
│   └── SOUL.md
├── calendar-agent/       ← felix-admin-calendar (#579)
│   ├── AGENTS.md
│   ├── IDENTITY.md
│   ├── SOUL.md
│   └── USER.md
└── data/                 ← main agent workspace

~/.openclaw/
├── openclaw.json         ← agent list lives here
├── agents/
│   ├── main/agent/
│   ├── felix-admin-capture/agent/
│   ├── felix-admin-habits/agent/
│   ├── felix-admin-escalation/agent/
│   ├── felix-admin-tasker/agent/
│   └── felix-admin-calendar/agent/
├── skills/               ← shared skills (vikunja-api, whisper, etc.)
└── workspace/            ← factory defaults for UNconfigured agents — NOT inherited by the configured agents above (#553)
```

**Roster note:** `felix-doc-auditor` was refactored to a scripts-first Python
driver (#343) and is **suspended** as a live agent — it has no deployed workspace
here and is excluded from workspace validation. Its repo directory
(`scripts/openclaw/agents/felix-doc-auditor/`) is retained as history only. Re-add
it to the deployed roster only if it is reactivated as a live agent.

## Checklist for new agent deployment

Author each file to the
[OpenClaw Workspace Authoring Standard](<../design/openclaw-workspace-authoring-standard.md>),
then run `python3 -m scripts.openclaw.agents.validate_workspace --json` before deploy.

- [ ] Governance: add entry to `docs/constitution/agent-registry.json`
- [ ] Workspace: create `/data/services/openclaw/<agent-name>/`
- [ ] Workspace: create AGENTS.md with standing orders — role/authority, workflow, the enforceable privacy rule, and (if user-facing WhatsApp) the Output Discipline block
- [ ] Workspace: create SOUL.md with voice/stance only (one-line privacy stance, not the enforceable rule)
- [ ] Workspace: create IDENTITY.md with name, emoji, vibe (≤ ~10 lines)
- [ ] Workspace: put tool mechanics (paths, endpoints, API skills, date handling) in an AGENTS.md section — never a TOOLS.md (#1135); add the agent to `prompt_budgets.BUDGETS`
- [ ] Workspace: create USER.md if agent communicates with the user (filtered view, not a full profile)
- [ ] Validate: `python3 -m scripts.openclaw.agents.validate_workspace` passes for the new workspace
- [ ] Config: add agent entry to `~/.openclaw/openclaw.json`; if the agent's cron delivers by `announce`, also queue the tool-deny manifest (see "Announce agents: tool policy")
- [ ] Config: create `~/.openclaw/agents/<agent-id>/agent/` with auth-profiles.json
- [ ] Restart: `systemctl --user restart openclaw-gateway.service`
- [ ] Verify: `openclaw agents` shows the new agent with identity
- [ ] Architecture: update `docs/design/architecture/data/service-inventory.json` if needed

## DM-reply lifecycle troubleshooting

When inbound WhatsApp DMs are received but no reply is delivered, the
break is usually in the gateway's `embedded_run` lifecycle. Cron
`announce`-mode outbound (morning checkin, IDLE pings, periodic digests)
is a separate code path and will keep working even when DM-reply is
broken — that's the diagnostic giveaway. Added during mission
`restore-whatsapp-dm-reply-delivery-01KTVVHH` (#588) after WP01 traced
the bug shape to an `openclaw` 2026.5.28 lifecycle regression.

### Symptom signature

In `journalctl --user -u openclaw-gateway` for the affected DM window:

- `[whatsapp] Inbound message` fires for the DM (channel received it) ✓
- `Sent by <agent>:<model>` appears (agent's stdout marker per #561) ✓
- `[whatsapp] Sending message ->` is **MISSING** (channel-send never invoked) ✗
- After ~378 seconds: `[diagnostic] stuck session recovery: action=abort_embedded_run` ✗
- Adjacent downstream symptom: `[ws] ⇄ res ✗ sessions.resolve … errorCode=INVALID_REQUEST errorMessage=No session found: current`

The agent IS executing (its stdout reaches the journal) but the
gateway's `embedded_run` completion event (`embedded_run:ended`) is
never observed. Do not be fooled by the agent's `Sent by` line — that's
the AGENT'S stdout, not the GATEWAY'S delivery signal.

### Lifecycle contract reference

The `embedded_run` lifecycle contract lives in the mission folder during
the fix:
`kitty-specs/restore-whatsapp-dm-reply-delivery-01KTVVHH/contracts/embedded-run-lifecycle.md`
(carries through to its canonical home in `docs/design/architecture/`
post-mission). Two state markers (in vendored
`openclaw/dist/diagnostic-run-activity-*.js`):

- `embedded_run:started` — fires via `markDiagnosticEmbeddedRunStarted`
  when `setActiveEmbeddedRun` is called
- `embedded_run:ended` — fires via `markDiagnosticEmbeddedRunEnded` when
  `clearActiveEmbeddedRun` is called

Healthy runs see both. Broken runs see only `started`, then a
stuck-session recovery abort.

### Operator smoke command

> **⚠ Valid only for OpenClaw ≤2026.7.x.** From 2026.11.7 (#1122) the gateway no
> longer logs `Sending message` / `Sent message` at INFO, and inbound moved to
> `~/.openclaw/logs/openclaw-<date>.log`. So this command reports `send=0
> sent=0` even when Felix replies. On current releases use the DM smoke in
> [`openclaw-ecosystem-upgrade.md` step 6](<./openclaw-ecosystem-upgrade.md>).
> It counts inbound messages, finished WhatsApp agent runs and the delivery
> queue. The command below is kept for the historical #588 signature.

Send 5 DMs from the operator phone within a 5-minute window, note `T0`
(ISO timestamp at start), then run:

```bash
ssh office2-claude "journalctl --user -u openclaw-gateway --since '<T0>' --until '<T0+5min>' 2>/dev/null | awk '/\[whatsapp\] Inbound message/{i++} /\[whatsapp\] Sending message ->/{s++} /\[whatsapp\] Sent message /{sent++} /\[diagnostic\] stalled session/{stall++} /\[diagnostic\] stuck session recovery/{rec++} /sessions\.resolve.*INVALID_REQUEST.*current/{rf++} /truncating in injected context.*sessionKey=agent:main:/{trunc++} END{print \"inbound=\"i\" send=\"s\" sent=\"sent\" stall=\"stall\" recovery=\"rec\" resolve_fail_current=\"rf\" trunc_main=\"trunc}'"
```

Healthy output: `inbound=5 send=5 sent=5 stall=0 recovery=0 resolve_fail_current=0 trunc_main=0`.

Broken output (pre-fix observation): `inbound=5+ send=0 sent=0 stall=N recovery=>=1 resolve_fail_current=>=1 trunc_main=0`.

The canonical pattern reference is
`kitty-specs/restore-whatsapp-dm-reply-delivery-01KTVVHH/contracts/journal-event-assertions.md`.

### Investigation order if signature detected

Per `research.md` §4 + §5 D1 of the mission, in cost order:

1. **H6 — `openclaw` version**: confirm the **running** version with `openclaw gateway status --deep` (`Gateway version:`) or `/home/claude/.local/bin/openclaw --version` — bare `openclaw` is not on the non-login/systemd PATH after the #653 root-global removal. Lifecycle regression first surfaced on 2026.5.28; current running version is 2026.11.7 (2026-11-23, #1122). On 2026.11.7 also check `channels.whatsapp.selfChatMode` is `true`: with `false` the plugin silently drops every DM from Kent's own number.
2. **H5 — plugin install state**: `openclaw plugins list` — verify `@openclaw/whatsapp` is present and matches the running openclaw version (channels moved to external plugins in 2026.5.28 per `reference_openclaw_upgrade_gotchas`).
3. **H4 — config drift**: read `/home/claude/.openclaw/openclaw.json` `channels.whatsapp` + `session` blocks; compare against vendored docs for required-field deltas.
4. **H2 — vendored docs**: read `/home/claude/.local/lib/node_modules/openclaw/docs/{channels,gateway}/*.md` for any required field absent from our config (claude user-space install path since #653; the old root-global `/usr/lib/node_modules/openclaw` was removed 2026-07-19).
5. **H3 — AGENTS.md rollback probe**: try a `main/AGENTS.md` rollback to pre-#579 (fast-rollback probe; always restore current state before continuing).
6. **H1 escalation** — if all in-scope hypotheses fail, the bug is in vendored `openclaw/dist/`. File an internal tracking issue per FR-009. Do NOT patch vendored code.

### Cross-references

- Memory `reference_openclaw_dm_reply_lifecycle` — canonical bug signature + smoke command (in
  `/Users/kentgale/.claude/projects/-Users-kentgale-repos-kg-automation/memory/`)
- Memory `reference_openclaw_upgrade_gotchas` — channels-moved-to-plugins regression context for openclaw 2026.5.28
- `contracts/journal-event-assertions.md` — full POSIX-ERE pattern reference for SC-001..SC-007
- `docs/design/architecture/data/data-flows.json` (`flows[?name=whatsapp-dm-reply]`) — architectural data flow

## Cutover sequence for main-agent AGENTS.md changes (post-#374)

When changing `/data/services/openclaw/data/AGENTS.md` (the **main**
agent's standing orders — the file that governs verbatim pass-through
routing, etc.), active main-agent sessions keep their cached system
prompt and never see the new content. The new instructions only load on
the **next** session that starts. Use this five-step sequence to force
the new instructions live without restarting the OpenClaw gateway:

1. **Pull repo on office2** (refresh the canonical source):

   ```bash
   ssh office2-claude 'cd ~/kg-automation && git pull origin main'
   ```

2. **Deploy AGENTS.md** (overwrite the live workspace copy):

   ```bash
   ssh office2-claude 'cp ~/kg-automation/scripts/openclaw/agents/main/AGENTS.md /data/services/openclaw/data/AGENTS.md'
   ```

3. **Verify size budget** (effective budget ≤14000 raw source bytes —
   AGENTS.md inflates ~26% in the LLM's view per the rawChars
   measurement; budget exceeded means later instructions may be
   truncated):

   ```bash
   ssh office2-claude 'wc -c /data/services/openclaw/data/AGENTS.md'
   ```

   Output must be ≤14000.

4. **Rotate sessions** (force every active main-agent session to reset
   so the next invocation re-loads the freshly-deployed AGENTS.md):

   ```bash
   ssh office2-claude 'python3 ~/kg-automation/scripts/openclaw/helpers/rotate_main_session.py'
   ```

   Outputs a `SUMMARY:` line + the marker path under
   `~/.config/openclaw/main-rotation-<timestamp>.done`. Re-runs are
   naturally idempotent — each invocation produces a fresh timestamped
   marker and rotates only the sessions that have re-appeared since the
   last run. Add `--dry-run` first if you want to preview the impact.

5. **Smoke test** (send a known WhatsApp message; verify the verbatim
   text appears in the relevant sub-agent's session jsonl — replace
   `felix-admin-habits` with the actual delegated-to sub-agent and
   `<your verbatim phrase>` with a short unique substring of the test
   message):

   ```bash
   ssh office2-claude 'ls -t /home/claude/.openclaw/agents/felix-admin-habits/sessions/*.jsonl | head -1 | xargs grep "<your verbatim phrase>"'
   ```

   A non-empty grep match confirms the new pass-through behavior reached
   the downstream sub-agent.

**Cross-reference**: see
`kitty-specs/main-verbatim-passthrough-01KSATRP/spec.md` for the design
rationale (FR-005..FR-009, NFR-001, NFR-002, NFR-004) and
`kitty-specs/main-verbatim-passthrough-01KSATRP/contracts/rotation-helper.md`
for the rotation helper's CLI/API contract.
