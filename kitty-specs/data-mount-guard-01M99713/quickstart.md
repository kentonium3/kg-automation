# Quickstart: data-mount-guard

## Agent side (automatic)
1. Merge to `main`. felix-deployer applies `deploys/queued/data-mount-guard-units.yaml` within 5 min.
2. Verify on office2:
   - `systemctl --user cat felix-canary.service | grep require-data-mount` (repeat for each held unit)
   - `systemctl --user list-timers felix-data-mount-check.timer`
   - `systemctl --user --failed` is empty
   - `python3 -m scripts.office2.data_mount_check --report` shows mounted with nothing held

## Kent side (Tier 0)
1. Make a fresh clone in `~kgale` at the merge commit.
2. `sudo bash scripts/system/data-mount-guard/setup-data-mount-guard.sh --dry-run`, then run it for real.
3. The agent archives and resets the security baselines (the out-of-band drop-in).

## Live drill (Kent, at a quiet time; no reboot)

A reboot with `data.mount` masked is **not** used: `/data` is a hard boot dependency, so that boot may go to emergency mode, which is a different failure (Codex post-plan finding 5).

1. Stop the dependents: `sudo systemctl stop docker.socket docker`, `systemctl --user stop openclaw-gateway` (as claude), then `sudo umount /data`.
2. Check:
   - `sudo touch /data/x` fails (EPERM);
   - `systemctl show docker -p BindsTo,RequiresMountsFor` lists `/data`. Do not `start docker` here: starting it pulls in `data.mount` and remounts `/data`, which is the intended automatic retry, not a hold;
   - `systemctl --user start felix-canary` (as claude) fails with `held: /data is not mounted`;
   - `python3 -m scripts.office2.data_mount_check --report` lists the held set;
   - `python3 -m scripts.office2.data_mount_check --ignore-boot-record` sends one page.
3. `sudo mount /data`, `sudo systemctl start docker`, `systemctl --user start openclaw-gateway`, then check health.
