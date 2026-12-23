---
id: research-1184-ups-nut-phase2
doc_type: research
title: "#1184 phase 2: clean UPS shutdown for office2 (mission input)"
status: draft
level: 1
owners: [kent]
last_validated: 2026-12-23
version: 0.1
---

# Clean UPS shutdown for office2: mission input

**Issue:** kentonium3/kg-automation#1184, phase 2. **Prepared:** 2026-12-23.
This is input for a full spec-kitty mission, not a runbook. **Do not run any
step from it.** The mission starts when Kent is home (after 2027-01-04): it
needs his sudo on both hosts and a hands-on discharge test.

Sources:
- the first [draft runbook](<./draft-runbook.md>), superseded;
- two post-plan reviews of that draft (paula-patterns and debugger-debbie, Claude Sonnet 5.5, 2026-12-23);
- NUT 2.8.1 source read directly at tag `v2.8.1` (`drivers/apc-hid.c`, `drivers/usbhid-ups.c`, `drivers/dstate.c`, `drivers/main.c`, `clients/upsmon.c`, `server/upsd.c`), with the facts re-checked by a third reviewer (reviewer-renata, Claude Sonnet 5.5);
- read-only probes of office4 and office2.

## 1. Goal

When the UPS battery runs low, office2 shuts down **cleanly** (Docker, Postgres
and Vikunja, `/data`, the backup drive) before the UPS cuts its output. Every
host must still **come back by itself** when mains returns. Kent gets push
alerts through the outage.

office3 (Windows, unsupported) is out of scope and keeps taking a hard cut.

## 2. Current state (live since 2026-12-23)

- The UPS USB cable goes to **office4**. It runs NUT 2.8.1 with the driver,
  `upsd` and `upsmon` as **primary**, monitoring `apc@localhost`.
- At the UPS's own low-battery flag (10 % charge or 120 s runtime), office4
  shuts down cleanly. The systemd `nutshutdown` hook then has the UPS cut its
  output, which power-cycles every battery outlet.
- office2 gets no signal, so it is hard-cut at that moment. It boots again
  when output returns.
- There are no alerts: `upsmon` on office4 has no `NOTIFYCMD`.

## 3. Verified facts the design must respect

| # | Fact | How verified |
|---|------|--------------|
| F1 | This UPS (Back-UPS NS 1500M2) lists **no `shutdown.return`, `shutdown.stayoff` or `load.on.delay`**. It offers `load.off`, `load.off.delay`, `shutdown.reboot` and `shutdown.stop`. | `upscmd -l apc` on office4 |
| F2 | `upsdrv_shutdown` tries `shutdown.return`, then `shutdown.reboot`, then `load.off.delay`, each with no data. So this unit ends up on **`shutdown.reboot`**. | `usbhid-ups.c` lines 875–897 |
| F3 | With no data passed, `instcmd` uses the table default (`val = extradata ? extradata : hidups_item->dfl`). For `shutdown.reboot` that default is **"10"**. The real cut therefore comes about **10 s** after office4's hook runs. The `offdelay` and `ondelay` settings, and `ups.delay.shutdown` (shown as 20), do **not** apply to this path. | `apc-hid.c` lines 443/448/453; `usbhid-ups.c` instcmd line ~800 |
| F4 | A secondary's `upsmon` does not disconnect when it sees FSD. It runs its `SHUTDOWNCMD` and drops the connection only when the process stops (`upsmon_cleanup` → `drop_connection` → `upscli_disconnect`). That happens early in the host's shutdown. The primary's `sync_secondaries` waits until NUMLOGINS ≤ 1 or `HOSTSYNC` (default 15 s) runs out. **"Disconnected" does not mean "office2 has finished shutting down."** | `upsmon.c` lines 87, 969–1013 (NUMLOGINS check 989–1000), 1245–1270, 1936 |
| F5 | `upsd` logs a failed `LISTEN` bind ("not listening on …") and carries on. It exits only if the **first** `LISTEN` entry, in config order, failed to bind. With loopback first, a failed LAN bind is silent and office2 cannot connect. With the LAN address first, a failed bind stops `upsd` entirely, which takes down office4's own monitoring too. **`LISTEN` order is a design choice.** | `upsd.c` lines 226–248 (config order), 514–518, 899–902 |
| F6 | With `ignorelb`, the driver drops the UPS's own LB flag and appends LB itself whenever `battery.charge` < `battery.charge.low` or `battery.runtime` < `battery.runtime.low`. There is **no on-battery condition**, so LB can show while on mains. `upsmon` treats OB + LB as critical, so if on-mains runtime is near the threshold (for example while recharging after an outage), a brief outage becomes an immediate full shutdown. | `dstate.c` lines 1515–1553; `main.c` line 855 |
| F7 | office4 has `NetworkManager-wait-online.service` **enabled**, so `After=network-online.target` actually waits. | `systemctl is-enabled` on office4 |
| F8 | office2 reaches 192.168.1.97 over `enp3s0` from **src 192.168.1.158**, not over Wi-Fi. A UFW rule pinned to .158 matches. | `ip route get` on office2 |
| F9 | office2's Docker unit has `TimeoutStopUSec=1min 30s`. office2's NUT is not installed (`/etc/nut` is absent). | `systemctl show docker` on office2 |
| F10 | UPS-estimated runtime at current load is 2,427–3,789 s (about 40–63 min), with no discharge test yet. | `upsc` on office4, 12-18 to 12-23 |
| F11 | The repo's only sanctioned ntfy path is `scripts/common/alert_bus` (`emit --source --severity {info,warn,error,critical} --title --description`). Best-effort emits always exit 0. Its topic comes from `FELIX_ALERT_NTFY_TOPIC` in an env file. | `docs/runbooks/alerting.md`, `alert_bus.sh` |

## 4. Design direction (from the reviews)

1. **Wait for office2 before office4 halts.** Make office4's `SHUTDOWNCMD` a
   repo-owned wrapper. It waits until office2 is actually down (no ping or
   SSH answer, capped at about 180 s), then halts office4. The 10 s
   `shutdown.reboot` cut after that is then harmless (F3, F4).
2. **Trigger early enough.** The battery left at the trigger point must cover
   office2's measured shutdown time, office4's own shutdown, and the 10 s cut,
   with margin. Use `ignorelb` and `override.battery.runtime.low`, chosen from
   the measurements in §6, and keep on-mains runtime well above that
   threshold (F6, F10).
3. **office2 becomes a NUT `netclient` secondary** of `apc@192.168.1.97`,
   with a dedicated low-privilege `upsmon secondary` login.
4. **Listener locked to office2.** On office4, `LISTEN 127.0.0.1` and
   `LISTEN 192.168.1.97` only. A wildcard would also open it to every tailnet
   device, because Tailscale accepts that traffic ahead of UFW. Add a UFW allow
   from 192.168.1.158 only, plus a `network-online` drop-in. Reserve the
   office4 DHCP lease on the router **first** (F5, F7).
5. **Alerts via the alert bus, from office2.** office2's `upsmon` gets a
   `NOTIFYCMD` that calls `alert_bus` for ONBATT, ONLINE, LOWBATT, FSD,
   SHUTDOWN, COMMBAD and NOCOMM (F11). Open point D3: the hook runs as the
   `nut` user, which cannot read the claude-owned checkout or topic env file.
6. **Something watches the feed.** A canary probe on office2 checks
   `upsc apc@192.168.1.97 ups.status` and the configured thresholds, so a
   silently dead listener or a changed threshold is noticed (F5).
7. **Scripts, not pasted commands.** Use idempotent root-run setup scripts:
   `scripts/system/ups-nut/` for office2, `scripts/office4/ups/` for office4.
   Each has marker-delimited config blocks and a `--check` dry run. Kent runs
   them (Tier 0). Blind appends already caused one failure: the duplicate
   `MONITOR` line on 2026-12-23.
8. **Dry run before the real test.** Point `SHUTDOWNCMD` at a logger on both
   hosts, run `upsmon -c fsd`, and watch both journals. Afterwards, clear
   `/etc/killpower`: a stale flag makes the next ordinary reboot cut UPS power.

## 5. Decisions for Kent (at specify time)

- **D1. Primary host.** Keep office4 as primary (the cable is on the more
  expensive machine; Kent's choice, 2026-12-23) or move the cable to office2.
  Either way, record it in an ADR-0008 amendment, because office2, the managed
  host, now depends on office4, an unmanaged peer.
- **D2. Trigger point (proposed change; today's trigger is the UPS's own 10 % / 120 s flag).** A runtime threshold (for example 600–900 s), or a
  fixed "N minutes on battery". The fixed timer only works if the forced
  shutdown is sent to every host, so the UPS still power-cycles them all.
  Set it from the §6 measurements.
- **D3. How the `nut`-run hook reaches the alert bus on office2.** A small
  sudo rule to run `alert_bus.sh` as claude, a group-readable topic file, or a
  systemd path or socket handoff.
- **D4. Alerts from office4 too?** office2 cannot report anything after it
  has gone down. Is an office4 push for the final cut wanted? If so, it is a
  documented exception in `alerting.md`.
- **D5. Postgres shutdown.** Docker's default stop gives Postgres 10 s and
  then kills it, which means crash recovery at the next start. Consider
  `stop_grace_period` and `stop_signal` on the Postgres or Vikunja container.

## 6. Pre-mission checks (Kent, when convenient; none change anything)

1. **BIOS on office2 and office4: "Always On" / "Power On" after AC loss, not
   "Last State".** Under "Last State", a host that halted cleanly stays off.
   This also matters for today's live setup.
2. **DHCP reservation for office4 (192.168.1.97)** on the Fios router, like
   office2's (#1202).
3. **office2's real clean-shutdown time.** It needs root to read the system
   journal; the claude account sees only its own user journal. Run
   `sudo journalctl -b -1 -o short-iso | grep -E 'System is (powering down|rebooting)|Shutting down|Stopping docker' | head`,
   and compare the time with the last line of the boot,
   `sudo journalctl -b -1 -n 1 -o short-iso`.
4. Not a pre-mission check: timing a real `shutdown.reboot` countdown cuts
   power to everything on the UPS. It belongs in the mission's test plan, run
   in a maintenance window with the other hosts already down.

## 7. Mission scope checklist (from the paula-patterns review)

Code and config:
- office2 setup script;
- office4 setup script and config fragments;
- office4 `SHUTDOWNCMD` wait wrapper;
- office2 `NOTIFYCMD` hook;
- canary probe.

Architecture data, each with `last_updated` and `updated_by` bumped:
- `network-topology.json`: port 3493 on office4, LAN path, UFW rule;
- `credential-manifest.json`: the upsmon secondary login, plaintext on the LAN, mitigated by the source-pinned rule;
- `data-flows.json`: office4 upsd to office2 upsmon, and office2 to ntfy through the alert bus;
- `service-inventory.json`: `office4-nut-upsd` (following the `office4-restic-backup` precedent) and office2 `nut-monitor`;
- `hardware-inventory.json` `power_protection`, which must also correct the 20 s cut to about 10 s (F3);
- `audited-surfaces.json`: `system_scope_units` and `non_office2_units`.

Narrative views:
- `physical-topology.md`;
- `security-posture.md`;
- `credentials-and-secrets.md`;
- `identity-model.md`;
- `data-flows.md` and `data-flows.view.md`;
- `service-inventory.md` and `service-dependencies.view.md`;
- the ADR-0008 amendment;
- `felix-capability-roadmap.md`;
- `alerting.md`;
- `office2-os-maintenance.md`, cross-linked because `apt` now upgrades nut-client;
- a new runbook;
- `INDEX.md` and `DEVELOPER_PORTAL.md`.

Process:
- an out-of-band rebaseline on office2 (`enabled-services.txt` will drift);
- the merge commit records the `Rebaseline:` line.

Tests:
- setup scripts are idempotent (a second run changes nothing);
- the wrapper's wait loop is capped;
- the canary goes red on a dead listener;
- the hook always exits 0.

Live checks:
- the dry run (§4.8);
- a negative listener test (the Mac must fail `nc -zv 192.168.1.97 3493`);
- the discharge test, including restoring mains **during** office4's shutdown.

## 8. Related, owned elsewhere

agent-bus#354, a signal ingress for host services, owned by the agent-bus
lead. It would let `upsmon` tell every agent seat "on battery" and "shutdown
imminent", so each can reach a safe stop point. It is not built in
kg-automation. When it ships, the office2 hook from §4.5 is the natural
producer.
