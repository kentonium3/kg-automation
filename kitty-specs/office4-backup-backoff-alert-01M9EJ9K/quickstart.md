# Quickstart: verify the mission

## office4 (Kent; the lead may run the read-only `show` itself)

```bash
bash ~/repos/kg-automation/scripts/office4/backup/install-office4-backup.sh
```

```bash
systemctl --user show office4-backup.service -p RestartUSec,RestartSteps,RestartMaxDelayUSec,StartLimitBurst,StartLimitIntervalUSec
```

Expected values: `RestartUSec=15min`, `RestartSteps=4`, `RestartMaxDelayUSec=2h`, `StartLimitBurst=6`, `StartLimitIntervalUSec=22h 30min`.

After a night where every attempt failed, a manual run needs:

```bash
systemctl --user reset-failed office4-backup.service
```

## office2 (automatic, through the manifest)

felix-deployer applies `deploys/queued/<NNNN>-office4-backup-deadline.yaml`. Its verifier prints the judged night's verdict. After 09:00 ET the next day, the canary ledger shows an `office4-restic-backup-nightly` line with outcome `healthy`.

## Tests

```bash
python3 -m pytest tests/canary/test_deadline.py tests/canary/test_run.py tests/office4/backup/test_retry_schedule.py -q
```
