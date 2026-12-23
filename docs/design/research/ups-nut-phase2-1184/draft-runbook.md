---
id: research-1184-ups-nut-draft-runbook
doc_type: research
title: "#1184 phase 2: first draft runbook (superseded; do not run)"
status: draft
level: 2
owners: [kent]
last_validated: 2026-12-23
version: 0.1
---

> ⛔ **Superseded draft; do not run.** Post-plan review on 2026-12-23 found
> blocking errors: the `offdelay` value is never used on this UPS, the
> secondary-wait premise is wrong, and the alert script bypasses the alert bus.
> It is kept as mission input only. See the [research brief](<./README.md>).


# UPS shutdown with NUT (office4 primary, office2 secondary)

The APC Back-UPS NS 1500M2 feeds office2, office3, office4, the Fios router
and the GS116 switch. Its USB cable goes to **office4**, which runs the NUT
driver, `upsd` and `upsmon` as the **primary**. This runbook adds:

1. **office4:** an earlier low-battery point, a longer output-cut delay,
   ntfy push alerts, and a LAN listener so office2 can follow the UPS.
2. **office2:** `nut-client` running `upsmon` as a **secondary**, so office2
   shuts down cleanly before the UPS cuts its output.

office3 (Windows) is out of scope and still takes the hard cut.

Every step needs sudo, so **Kent runs all of it**. Agents never run these
commands (Tier 0: UFW and system files). Do office4 first, on office4 itself.
Do office2 second, over `ssh office2-kgale` from the Mac.

## How the outage sequence works after this change

1. Mains fails. The UPS goes on battery (`OB`), and office4 sends an ntfy
   `ONBATT` push.
2. Runtime falls below **600 s** (or charge below 25 %). The driver raises
   low battery (`LB`) itself; the UPS's own LB flag is ignored (`ignorelb`).
3. office4's `upsmon` (primary) sets forced shutdown (FSD). office2's `upsmon`
   (secondary) sees FSD, logs out and shuts office2 down.
4. office4 waits up to `HOSTSYNC` (30 s) for office2 to log out, then shuts
   itself down.
5. After office4's OS halts, the `nutshutdown` hook tells the UPS to cut its
   output **60 s** later (`offdelay`). The extra time lets office2 finish
   stopping Docker and unmounting `/data`.
6. With output cut, every battery outlet loses power. When mains returns, the
   UPS restores output. office2's and office4's BIOS settings (power on after
   AC loss) boot both machines.

**Known risk, still unverified:** this UPS has no `shutdown.return` command,
so NUT 2.8.1 should fall back to `shutdown.reboot`, which turns the output off
and back on even if mains has already returned. If mains returns during step 3
or 4 and the UPS does not cycle, the halted hosts stay off until someone
presses the power button. Only the discharge test below proves this.

## Part A: office4 (run locally on office4)

### A1. Back up the current config

```bash
sudo cp -a /etc/nut /root/nut-backup-$(date +%Y%m%d)
```

### A2. Check for active lines that the next steps would duplicate

```bash
sudo grep -nE '^[[:space:]]*(LISTEN|NOTIFYCMD|NOTIFYFLAG|HOSTSYNC|offdelay|ondelay|ignorelb|override\.)' /etc/nut/upsd.conf /etc/nut/upsmon.conf /etc/nut/ups.conf
```

Expect no output. If anything prints, stop and edit that line instead of
appending a second one. (A duplicate `MONITOR` line caused ACCESS-DENIED on
2026-12-23.)

### A3. Driver: earlier low battery, longer cut delay

Append these lines to the `[apc]` section of `/etc/nut/ups.conf`. It is the
only section, so appending to the end of the file is fine; check with
`sudo tail -5 /etc/nut/ups.conf` first.

```bash
printf '  offdelay = 60\n  ondelay = 90\n  ignorelb\n  override.battery.charge.low = 25\n  override.battery.runtime.low = 600\n' | sudo tee -a /etc/nut/ups.conf
```

### A4. ntfy topic and alert script

Pick a private topic name: `felix-ups-` followed by random characters.
Subscribe to it in the ntfy app first. Keep the name off the repo; anyone who
knows it can read and post to the topic.

```bash
read -r TOPIC
printf '%s\n' "$TOPIC" | sudo tee /etc/nut/ntfy-topic >/dev/null
sudo chown root:nut /etc/nut/ntfy-topic && sudo chmod 0640 /etc/nut/ntfy-topic
unset TOPIC
```

Install the script from the repo checkout on office4:

```bash
sudo install -m 0755 -o root -g root scripts/system/ups/ups-ntfy /usr/local/sbin/ups-ntfy
```

### A5. upsmon: alerts and secondary wait

```bash
printf '\nNOTIFYCMD /usr/local/sbin/ups-ntfy\nNOTIFYFLAG ONLINE SYSLOG+EXEC\nNOTIFYFLAG ONBATT SYSLOG+EXEC\nNOTIFYFLAG LOWBATT SYSLOG+EXEC\nNOTIFYFLAG FSD SYSLOG+EXEC\nNOTIFYFLAG SHUTDOWN SYSLOG+EXEC\nNOTIFYFLAG COMMBAD SYSLOG+EXEC\nNOTIFYFLAG COMMOK SYSLOG+EXEC\nNOTIFYFLAG NOCOMM SYSLOG+EXEC\nNOTIFYFLAG REPLBATT SYSLOG+EXEC\nHOSTSYNC 30\n' | sudo tee -a /etc/nut/upsmon.conf
```

### A6. upsd: listen on the LAN, add the office2 user

Listen on loopback and office4's LAN address only, not on `0.0.0.0`.
Tailscale accepts tailnet traffic ahead of UFW, so a wildcard listener would
also be open to every tailnet device.

```bash
printf '\nLISTEN 127.0.0.1 3493\nLISTEN 192.168.1.97 3493\n' | sudo tee -a /etc/nut/upsd.conf
```

Make `upsd` wait for the LAN address at boot, or the second LISTEN fails:

```bash
sudo mkdir -p /etc/systemd/system/nut-server.service.d
printf '[Unit]\nWants=network-online.target\nAfter=network-online.target\n' | sudo tee /etc/systemd/system/nut-server.service.d/wait-online.conf
```

Create the office2 login. Generate a password, then type it at the silent
prompt. You will type it again on office2 in B3, so keep it in your password
manager.

```bash
read -rs P
printf '\n[office2]\n  password = %s\n  upsmon secondary\n' "$P" | sudo tee -a /etc/nut/upsd.users >/dev/null
unset P
```

### A7. Firewall: allow office2 only

```bash
sudo ufw status verbose | head -5
sudo ufw allow proto tcp from 192.168.1.158 to 192.168.1.97 port 3493 comment 'NUT upsd for office2'
```

The first command must show `Default: deny (incoming)`. If it doesn't, stop.

### A8. Restart and verify office4

```bash
sudo systemctl daemon-reload
sudo systemctl restart nut-driver@apc nut-server nut-monitor
upsc apc@localhost battery.runtime.low
upsc apc@localhost ups.delay.shutdown
ss -ltn | grep 3493
sudo -u nut NOTIFYTYPE=TEST UPSNAME=apc@localhost /usr/local/sbin/ups-ntfy "Test alert from office4"
journalctl -u nut-monitor -n 5 --no-pager
```

Expect `600`, `60`, two listeners (127.0.0.1 and 192.168.1.97), a push on
your phone, and no ACCESS-DENIED.

### A9. Router: reserve office4's address

office2 reaches office4 at 192.168.1.97. Add a DHCP reservation for office4
on the Fios router, the same way as office2's (#1202). If the address
changes, office2 loses the UPS and falls back to a hard cut.

## Part B: office2 (over `ssh office2-kgale`)

### B1. Check reachability first

```bash
nc -zv 192.168.1.97 3493
```

### B2. Install the client

```bash
sudo apt update && sudo apt install nut-client
sudo sed -i 's/^MODE=.*/MODE=netclient/' /etc/nut/nut.conf
grep '^MODE' /etc/nut/nut.conf
sudo grep -nE '^[[:space:]]*MONITOR' /etc/nut/upsmon.conf
```

Expect `MODE=netclient` and no active MONITOR line.

### B3. Monitor the UPS as a secondary

Type the same password as in A6:

```bash
read -rs P
printf '\nMONITOR apc@192.168.1.97 1 office2 %s secondary\n' "$P" | sudo tee -a /etc/nut/upsmon.conf >/dev/null
unset P
```

### B4. Enable and verify office2

```bash
sudo systemctl enable --now nut-monitor
upsc apc@192.168.1.97 ups.status
journalctl -u nut-monitor -n 5 --no-pager
```

Expect `OL` and a line naming `apc@192.168.1.97` as secondary, with no
ACCESS-DENIED. Then, on office4, `upsc -c apc@localhost` should list both
127.0.0.1 and 192.168.1.158.

### B5. Security monitor

This is an out-of-band change to office2, so the 03:00 security audit may
report drift for the NUT package and unit. If the drift covers only NUT
files, archive and reset the baselines per
[security-baseline-ops.md](<../../../runbooks/security-baseline-ops.md>). Anything else is
real drift: investigate it.

## Discharge test (when Kent is home)

Not yet run. Pull the UPS's wall plug and watch the ntfy pushes. Check:

1. `ONBATT` arrives, and both hosts stay up.
2. At about 600 s of runtime left, office2 shuts down, then office4. About
   60 s after office4 halts, the UPS cuts output.
3. Plug back in. Both hosts boot by themselves.
4. Repeat, but plug back in **while office4 is shutting down**. Both hosts
   must still come back, which proves that `shutdown.reboot` cycles the
   output.

Record the result on #1184.

## Rollback

- office4: `sudo rm -r /etc/nut && sudo cp -a /root/nut-backup-<date> /etc/nut`,
  remove the drop-in, `sudo ufw delete allow proto tcp from 192.168.1.158 to 192.168.1.97 port 3493`,
  then `daemon-reload` and restart the three units.
- office2: `sudo systemctl disable --now nut-monitor && sudo apt remove nut-client`.
