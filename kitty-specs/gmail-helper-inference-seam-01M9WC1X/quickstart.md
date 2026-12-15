# Quickstart and verification: Gmail helper, inference seam and email spend cap

## Local (any dev machine, no credentials)

```bash
python3 -m pytest -q tests/google/test_gmail_auth.py tests/google/test_gmail_helper.py tests/google/test_gmail_no_send.py tests/common/inference
python3 -m scripts.common.inference validate-config        # exit 0, SUMMARY: functions=N providers=M
```

## Provisioning, done by Kent only (runbook `docs/runbooks/gmail-helper-ops.md`)

1. **Mint the Gmail token.** On the Mac, run the desktop OAuth consent for the `felix-personal` client with the `gmail.modify` scope only. The result is `gmail-token.json`.
2. **Install the Gmail token.** Place it at `/home/claude/.config/felix/google/personal/gmail-token.json` on office2, mode 0600, owner claude.
3. **Create the email key.** In the Anthropic console, create workspace `felix-email`, set its monthly spend limit, and create a key.
4. **Install the email key.** Place the key at `/data/services/openclaw/secrets/anthropic-email`, mode 0600, owner claude.

Agents never read, print or move these files.

## Deploy (felix-deployer, after the `feat → main` merge, which needs Kent's go-ahead)

The manifest `deploys/queued/<NNNN>-felix-email-foundations.yaml` runs in this order:
1. **Pre:** confirm a Restic backup under 24 h old.
2. **Build:** build the venv `/data/services/openclaw/felix-email/venv` with pinned packages.
3. **Verify:** check the imports and versions.
4. **State:** create `/data/services/openclaw/state/inference/{journal,alerts}`.
5. **Post:** run `validate-config` and confirm the import check passed.

## Live verification (after provisioning; read-only for mail)

```bash
V=/data/services/openclaw/felix-email/venv/bin/python
cd /home/claude/kg-automation
$V -m scripts.google.gmail_helper --self-check --account personal; echo $?        # 0
$V -m scripts.google.gmail_helper list --query in:inbox --max 5 | tail -1      # SUMMARY line only: count=5 (SC-001); do not persist the JSON
$V -m scripts.common.inference smoke                                           # one real call on a fixed synthetic input, smoke budget group
$V -m scripts.common.inference spend --json                                    # shows the smoke call with cost
python3 -m scripts.security.credential_health_check --manifest docs/design/architecture/data/credential-manifest.json --liveness-only   # gmail probe alive (SC-005), after the probe is enabled
```

- **Content check:** `grep` the day's journal file for the smoke input's marker string. Expect 0 hits (SC-006).
- **No mail changes:** no modify command is run live in this mission. Dry-run modify commands may be run live, and they must report `dry_run: true` with 0 changes made.
