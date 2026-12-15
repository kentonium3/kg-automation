---
title: Gmail Helper and Inference Seam Operations
doc_type: runbook
status: approved
owners: ["@kentonium3"]
last_updated: '2026-12-15'
updated_by: 'gmail-helper-inference-seam-01M9WC1X (#1225, mission 1 of the email capability)'
audience: agents_and_humans
tags: [1225, 680, 699]
---

# Gmail Helper and Inference Seam Operations

## Purpose

Mission 1 of the Felix email capability (#1225) ships two building blocks on office2. It ships no schedule, no triage and no agent wiring; mission 2 is the first caller.

- **Gmail helper**: `scripts/google/gmail_helper.py`, a deterministic CLI for Kent's personal mailbox.
- **Inference seam**: `scripts/common/inference/`, a provider-neutral way to call an LLM by function name, with a daily spend cap, a reservation journal and a decided/undecided envelope.

**Security property.** The Gmail helper and the inference seam expose no send, draft, reply or permanent-delete path. The Gmail token is used only by the helper. No email content is logged or persisted by the helper, the seam or the journal. Helper stdout is caller data: whoever runs `list` or `read` must not write it to a file or log.

## What exists

| Piece | Where |
|---|---|
| Venv (exact pins, below) | `/data/services/openclaw/felix-email/venv` |
| Helper | `scripts/google/gmail_{auth,transport,body,helper}.py` |
| Seam | `scripts/common/inference/` (config: `functions.yaml`, override with `FELIX_INFERENCE_CONFIG`) |
| Journal | `/data/services/openclaw/state/inference/journal/<YYYY-MM-DD>.jsonl` (UTC day, kept 365 days) |
| Alert markers | `/data/services/openclaw/state/inference/alerts/<YYYY-MM-DD>.json` (kept 30 days) |
| Gmail token | `/home/claude/.config/felix/google/personal/gmail-token.json` (0600) |
| Mailbox address | `/home/claude/.config/felix/google/personal/gmail-address.txt` |
| Shared OAuth client | `/home/claude/.config/felix/google/personal/client_secret.json` (GCP project `felix-personal`, same file the calendar helper uses) |
| Email Anthropic key | `/data/services/openclaw/secrets/anthropic-email` (0600) |
| Liveness probe | `felix-google-personal-gmail` in `credential-manifest.json`, shipped `enabled: false` |

All commands run from the checkout with the venv interpreter:

```bash
cd /home/claude/kg-automation
V=/data/services/openclaw/felix-email/venv/bin/python
```

### Alert configuration for manual runs

Budget and failure alerts go through the alert bus, which needs `FELIX_ALERT_NTFY_TOPIC`. A shell started over SSH does not have it. Without it the bus returns `NTFY_MISSING_TOPIC`, no alert is delivered, and the marker files record a spent delivery attempt (up to three) for an alert nobody received. Load the canonical env-file (path from `docs/runbooks/alerting.md`) before any manual run that can call the seam (`smoke`, or any helper-driven classification):

```bash
set -a && . /home/claude/.config/felix/alert-bus/env && set +a
```

Never `cat`, `echo` or `env | grep` the file or the variable: the topic is the secret that identifies the alert thread. Check only that it loaded: `[ -n "$FELIX_ALERT_NTFY_TOPIC" ] && echo topic-loaded`.

Every future launcher of the seam (systemd unit, cron wrapper, agent runner) must load the same file, with `EnvironmentFile=-/home/claude/.config/felix/alert-bus/env` in a unit or the `scripts/common/alert_bus.sh` shim, which sources it. A launcher that does not will silently lose budget and failure alerts.

Verify delivery from the same shell: `python3 -m scripts.common.alert_bus self-test` exits 0 and the alert arrives on the canonical ntfy thread (see `docs/runbooks/alerting.md`, "Durable ledger"). A non-zero exit or a `NTFY_MISSING_TOPIC` reason means the env-file did not load.

### Helper commands

`$V -m scripts.google.gmail_helper [--account personal] [--json] [--dry-run] <command>`, or `--self-check`.

| Command | What it does |
|---|---|
| `--self-check` | Loads and refreshes the token, checks the exact scope and that the mailbox profile matches `gmail-address.txt`. Last line `SUMMARY: op=self-check status=ok account=personal`. |
| `list [--query Q] [--max N] [--page-token T] [--threads]` | Message (or thread) references: ids, headers, labels. Default query `in:inbox`, max 50 (1 to 500). |
| `read --id ID [--max-bytes N]` | One message as plain text, at most 65536 bytes; the summary reports `truncated` and `full_size_bytes`. |
| `label --id ID... [--add L ...] [--remove L ...] [--create-missing]` | Adds or removes labels. System labels `TRASH`, `SPAM`, `DRAFT` and `SENT` are refused (`system_label_forbidden`). `--create-missing` creates a missing user label. |
| `archive --id ID...` | Removes `INBOX`. |
| `trash --id ID...` | Moves to Trash, which is recoverable. This is the only removal path; there is no permanent delete. |

Mutations take message ids only (no thread mutation), at most 1000 ids per call, and honour `--dry-run`, which reports `dry_run: true` and changes nothing. stdout is an optional sorted-key JSON line followed by one `SUMMARY:` line; stderr carries only `ERROR: <fixed code>`.

**Exit codes** (`gmail_helper.EXIT_CODE_MAP` is authoritative): `0` ok; `1` operational (missing Google libraries, rate limit 429, 5xx, network, transient refresh failure, token write or lock failure); `2` usage (including `account_not_allowed`, `label_not_found`, `system_label_forbidden`); `3` auth dead (`token_missing`, `token_unreadable`, `scope_mismatch`, `token_revoked`, `refresh_failed_auth`, `address_unconfigured`, `account_mismatch`, `unauthorized`). Only the `personal` account is allowed.

### Seam commands

`$V -m scripts.common.inference [--config PATH] <command>`; output is counts, identifiers, enums and money, never keys or content.

| Command | What it does |
|---|---|
| `validate-config` | Validates `functions.yaml`. Prints `SUMMARY: functions=N providers=M`; exits 2 with `ERROR:` lines otherwise. |
| `smoke` | One real call of function `smoke.echo` on a fixed synthetic input in the `smoke` budget group. Prints `SUMMARY: op=smoke outcome=decided`. |
| `spend [--date D] [--group G] [--json]` | Per-function calls, tokens and cost, and per-group spent, cap and remaining for a UTC day. |
| `undecided [--from D] [--to D] [--function F] [--reason R] [--model M] [--json]` | Undecided records (reason codes, function, model, `subject_ref`), never content. |

Behaviour worth knowing:

- Callers name a function; `functions.yaml` chooses provider, model, timeout and budget group. Decision functions return a decided or undecided envelope. A caller must take no mail action on anything but `Decided` (undecided, failed and refused all mean leave the message alone). The seam never follows `escalate_to` itself.
- Each attempt reserves its maximum cost in the journal under one `fcntl` lock before dispatch, so concurrent callers cannot overshoot the cap. Admission is fail-closed: a full budget, a lock timeout or a journal write failure refuses the call. The whole call is bounded by a deadline of 2 x the function timeout + 10 s.
- Anthropic structured output uses the native JSON schema mode; a schema outside its subset falls back to a single tool the model is instructed to call. The seam validates the reply either way, with one retry.
- Budget alerts go through `scripts.common.alert_bus` at WARN, at most once per group per UTC day, and failure alerts at most once per function per day. Alert text has identifiers and numbers only. Each marker records attempts (max 3) and whether it was delivered, and is closed-schema checked, so a corrupt marker fails closed.
- Journal entries come from a closed field allowlist (ids, enums, timestamps, pattern-checked references, token counts and cost), so prompt, reply, subject and body text cannot be written.
- Default prices and the `email` cap ($3.00 per UTC day) are in `functions.yaml`; the `smoke` group is capped at $0.05. Both use `/data/services/openclaw/secrets/anthropic-email`. The shared key `.../secrets/anthropic` is refused for these groups (`key_shared_forbidden`).

### Pinned dependencies

Recorded in `scripts/deploy/deploy-felix-email-foundations.py` (`PINS`) and here; a test keeps them equal. They deliberately stay out of `requirements.txt`.

| Pin | Note |
|---|---|
| `google-api-python-client==2.198.0` | same as the calendar helper |
| `google-auth==2.55.2` | same as the calendar helper |
| `google-auth-oauthlib==1.4.0` | same as the calendar helper |
| `anthropic==0.125.0` | newest 0.x; inside `requirements.txt`'s `>=0.103,<1.0` |
| `jsonschema==4.26.0` | latest 4.x |
| `httpx==0.28.1` | version the suite ran against |
| `pyyaml==6.0.3` | version the suite ran against |

## Deploy

`deploys/queued/0053-felix-email-foundations.yaml` (Tier 2) is applied by felix-deployer after the mission merges to `main` with Kent's go-ahead. It builds the venv, checks imports and versions, creates the state directories (0750) and runs `validate-config`. It never touches credentials. Dry run (any machine, no effects): `scripts/deploy/deploy-felix-email-foundations.py --dry-run`.

No rebaseline is expected: no audited file changes, and the manifest's own surface (`deploy-pipeline`) has no baselines.

## Provisioning (Kent only)

Agents never create accounts or keys and never read, print, copy or move the token or the key.

1. **Gmail API.** In the Google Cloud console, project `felix-personal`, enable the Gmail API if it is not already enabled.
2. **Consent on the Mac.** Run this once locally, with the `felix-personal` Desktop client file. It requests the `gmail.modify` scope only and writes the token with mode 0600; it prints nothing secret. It is not part of the repo helper, which never runs a consent flow.

   ```python
   import os
   from google_auth_oauthlib.flow import InstalledAppFlow

   SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]
   flow = InstalledAppFlow.from_client_secrets_file("client_secret.json", SCOPES)
   creds = flow.run_local_server(port=0)
   fd = os.open("gmail-token.json", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
   with os.fdopen(fd, "w") as f:
       f.write(creds.to_json())
   ```

   Sign in as the personal mailbox. The file must be named `gmail-token.json`, never `token.json` (the calendar token).
3. **Stage the token on office2** (same directory as the calendar token, mode 0600, owner claude):

   ```bash
   scp gmail-token.json office2-claude:/home/claude/.config/felix/google/personal/gmail-token.json
   ```

   ```bash
   ssh office2-claude 'chmod 600 /home/claude/.config/felix/google/personal/gmail-token.json'
   ```

   Then delete the Mac copy.
4. **Mailbox address.** The helper compares the token's real profile address with this file and refuses a mismatch. As claude on office2, write the personal address (one line) to `/home/claude/.config/felix/google/personal/gmail-address.txt`, mode 0600.
5. **Anthropic workspace, key, limit.** In the Anthropic console create workspace `felix-email`, set a console spend limit on it, and create an API key in it (record the key name in `credential-manifest.json` under `anthropic-api-key-email`). Never put this key on the Mac or office4.
6. **Stage the key on office2.** As claude, with the value typed at a silent prompt so it never reaches history, a command line or a log:

   ```bash
   umask 077
   read -rs EMAILKEY
   printf '%s' "$EMAILKEY" > /data/services/openclaw/secrets/anthropic-email
   unset EMAILKEY
   chmod 600 /data/services/openclaw/secrets/anthropic-email
   ```

## Verification (after deploy and provisioning)

Read-only for mail. Do not persist any JSON output.

```bash
$V -m scripts.google.gmail_helper --self-check --account personal; echo $?
$V -m scripts.google.gmail_helper list --query in:inbox --max 5 | tail -1
$V -m scripts.common.inference smoke
$V -m scripts.common.inference spend --json
```

Expected: `0`; a `SUMMARY: op=list count=5 ...` line (keep only that line); `SUMMARY: op=smoke outcome=decided`; the smoke call visible with its cost. Content check: `grep -c SMOKE-MARKER-0000 /data/services/openclaw/state/inference/journal/$(date -u +%F).jsonl` must print `0`. Modify commands may only be run live with `--dry-run`, reporting `dry_run: true` and no changes.

## Enable the liveness probe

Only after `--self-check` exits 0: in a follow-up commit set `"enabled": true` in the `liveness_probe` of `felix-google-personal-gmail` in `docs/design/architecture/data/credential-manifest.json`. While it is `false` the 6-hourly probe skips it; enabling it earlier would report the credential dead every 6 hours. Then confirm:

```bash
python3 -m scripts.security.credential_health_check --manifest docs/design/architecture/data/credential-manifest.json --liveness-only
```

## Operations

- **Spend and cap.** `spend` shows today; `--date` and `--group` narrow it. The `email` cap is `budgets.email.daily_cap_usd` in `scripts/common/inference/functions.yaml`; change it in a reviewed commit, not in place on office2. Cost uses the per-model price table there, which needs a refresh when Anthropic prices change. Each attempt reserves against the whole request (prompt, schema and adapter text, one token per byte as a ceiling), so a large schema reserves more; schemas over 32 KiB are rejected (`schema_too_large`). Budget refusals cost nothing and show as `REFUSED function=... n=...` lines (`refusals` in `--json`).
- **Undecided records.** `undecided --from 2026-12-01 --to 2026-12-15` lists reason codes by function and model.
- **Alerts.** Budget and failure alerts arrive through the alert bus. Marker files in `.../inference/alerts/` show attempts and delivery; they hold no content.
- **Auth dead (exit 3).** `refresh_failed_auth`, `token_revoked`, `scope_mismatch` and `unauthorized` mean re-run provisioning step 2 and 3 on the Mac. office2 never runs a consent flow. `refresh_failed_transient` or `refresh_failed_unknown` exit 1 and usually clear on retry.

## Rotation

- **Gmail token.** Repeat provisioning steps 2 and 3, then `--self-check`. The calendar token is separate and untouched.
- **Email key.** Create a new key in workspace `felix-email`, repeat step 6, run `smoke`, then revoke the old key in the console, and update `credential-manifest.json`.

## Rollback

Routine rollback never revokes the Google grant (see Compromise response for why). Kent runs the credential steps.

1. Disable the probe: set `"enabled": false` in `liveness_probe` of `felix-google-personal-gmail` in `docs/design/architecture/data/credential-manifest.json` (or revert the manifest entries), so it does not alert dead once the token is gone.
2. Move the credentials aside as `claude` on office2 (keeps them recoverable; do not read them):

   ```bash
   mkdir -p ~/gmail-rollback && chmod 700 ~/gmail-rollback
   mv /home/claude/.config/felix/google/personal/gmail-token.json /home/claude/.config/felix/google/personal/gmail-address.txt ~/gmail-rollback/
   mv /data/services/openclaw/secrets/anthropic-email ~/gmail-rollback/
   ```

   The calendar `token.json` and `client_secret.json` stay where they are.
3. Revert the deploy: `git revert` the mission merge. To also remove the runtime: `rm -rf /data/services/openclaw/felix-email` and, if wanted, `rm -rf /data/services/openclaw/state/inference` (counts and identifiers only).
4. When the moved files are no longer wanted, delete `~/gmail-rollback`. The Anthropic key can be revoked in the console on its own; that does not affect Calendar.

## Compromise response (Kent only)

Use this only if the Gmail token is believed leaked, never as part of routine rollback.

**Revoking the Google grant also kills Calendar and Sheets.** The Gmail token and the calendar token come from the same OAuth client in the same Google Cloud project, and Google revokes a grant at myaccount.google.com/permissions project-wide across scopes. After revoking, the calendar helper, the time-log Sheets helper and the calendar liveness probe all fail with exit 3 until they are re-consented.

1. Revoke the grant at myaccount.google.com/permissions (the `felix-personal` app), and move the Gmail token and `gmail-address.txt` off office2 as in Rollback step 2.
2. Re-consent Calendar and Sheets: on the Mac, run the interactive consent for the `felix-personal` client with both scopes (`calendar.events` and `spreadsheets`), as in [`calendar-helper-ops.md`](<./calendar-helper-ops.md>) and [`timelog.md`](<./timelog.md>). Stage the new `token.json` to office2 at `/home/claude/.config/felix/google/personal/token.json`, mode 0600.
3. Verify: `/data/services/openclaw/felix-calendar/venv/bin/python -m scripts.google.calendar_helper --self-check --account personal` and the same for `scripts.google.sheets_helper` both exit 0, then confirm the calendar liveness probe is alive.
4. If Gmail is to continue, repeat Provisioning steps 2 to 4 for a fresh Gmail token and run `--self-check`.
5. If the Anthropic key may also be exposed, revoke it in the console and repeat Provisioning steps 5 and 6.

## Security notes

- There is no send, draft, reply or permanent-delete code path. The helper has a single transport boundary with an allowlist, enforced by tests that carry positive controls.
- The Gmail token is read only by `gmail_auth`, used by the helper. Nothing else in the repo opens it. A token for any other mailbox is rejected.
- The seam sends prompt text, which may be email content, to the Anthropic API (permitted for the personal account by #1225). It does not keep it: the journal and alert markers are content-free by construction.
- `gog` still holds Gmail access for `main`'s ad hoc lookups. It stays active, and liveness-skipped, until it is replaced after mission 2 (#680).
