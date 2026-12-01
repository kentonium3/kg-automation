# Quickstart: verifying the confirmation window

## Local (no office2 access needed)

```bash
python3 -m pytest tests/deploy/test_rebaseline.py tests/deploy/test_tick_rebaseline.py -q
make test
python3 tooling/scripts/validate_docs.py
python3 tooling/scripts/validate_architecture_data.py
```

The key paired tests, all on the same fixtures:
- unexpected on tick 1 then expected-only on tick 2 → `completed`, **no** alert; **control:** the same unexpected set persisting past 900 s → exactly one `unexpected_drift` alert;
- set X held, then {X,Y}, then Y with no clean audit between → one episode, still alerts by the first tick at or after 15 minutes from X's first observation (the window never restarts; contract rev 2/3);
- restart mid-window: a persisted `held_since_utc` is honoured;
- an inconclusive audit mid-window → hold unchanged;
- an apply tick held → record unstamped and queued; the resolving tick stamps it `completed` with `held_then_cleared`.

## After deploy (office2, read-only)

```bash
ssh office2-claude 'grep rebaseline_ /data/services/felix-deployer/logs/$(date -u +%F).jsonl | tail'
```

At the next Vikunja cutover, expect:
- the ACTIVATE tick logs `unexpected_held`, with no ntfy alert;
- the next tick logs `completed`;
- `deploys/applied/NNNN-vikunja-release-activate.yaml` carries `rebaseline.outcome: completed` and `held_then_cleared: true`.

No manual reset is needed.
