---
title: Physical Topology
doc_type: reference
status: approved
---

# Physical Topology

Authoritative data: [`data/hardware-inventory.json`](<./data/hardware-inventory.json>), [`data/network-topology.json`](<./data/network-topology.json>)

## Hosts

### office2 — Always-On Hub

| Attribute | Value |
|-----------|-------|
| Hardware | Dell XPS 8700 |
| CPU | Intel Core i7-4790 @ 3.60GHz |
| RAM | 32 GB |
| GPU | NVIDIA GeForce GTX 1060 6GB (Pascal GP106, compute 6.1) — driver 535.288.01, CUDA 12.2 |
| OS | Ubuntu 24.04 LTS (kernel 6.8.0-111-generic) |
| Local IP | 192.168.1.158 (wired `enp3s0`). A DHCP reservation on the Fios G1100 router (entry `office2-ethernet`, MAC `34:17:eb:ca:86:99`), not host-static; re-create it after a router swap or reset, or a NIC change (#1202). |
| Wi-Fi IP | 192.168.1.157 (`wlp4s0`, dynamic). Kept on to reach a printer on another floor; never a service target. |
| Tailscale IP | 100.92.197.90 |
| Role | Always-on hub — runs all services |

**Storage:**

| Mount | Device | Size | Purpose |
|-------|--------|------|---------|
| `/` | LVM (SSD) | 98 GB | OS and home directories |
| `/data` | `/dev/sda1` (HDD) | 2.7 TB | Services, transcripts, application data |
| `/mnt/backups` | `/dev/sdg1` | 916 GB | Restic backup repositories: office2's `restic-repo`, and office4's under `office4/repo` (#913) |

**BIOS / firmware:**

| Setting | Value | Notes |
|---------|-------|-------|
| BIOS version | A13 (2018-06-13) | Final firmware Dell shipped for the XPS 8700; no further updates expected |
| AC power restoration | Power on | Auto-recovers after power outages — important for "always-on hub" role (set 2026-05-08 after a Detroit outage took the server offline for two days) |
| Primary display | PCIe / discrete GPU | GTX 1060 drives the console |
| Secure boot | Enabled | Canonical-signed nvidia driver works without MOK enrollment |
| Console resolution | 800x600 (firmware ceiling) | UEFI hands the kernel a low-res framebuffer at POST and it cannot be overridden in OS — see issue #191 |

### office4 — Development Machine

| Attribute | Value |
|-----------|-------|
| Hardware | Framework Desktop (AMD Ryzen AI Max 300 Series) |
| OS | Linux Mint 22.3 (Ubuntu 24.04 noble base) |
| Local IP | 192.168.1.97 |
| Tailscale IP | 100.112.83.28 |
| Role | Kent's primary development machine — **attended**, unmanaged peer |

office4 is always-on, but that is **not** what makes office2 the hub. The axis is
attendedness: office2 runs unwatched, office4 runs where Kent is working. office4 is
therefore **not a managed host** — it runs no registered service, is not a felix-deployer
target, and has no `claude` or `codex` Unix user. See
[ADR-0008](<./adr/0008-three-machine-model.md>) for the decision, the placement test for
new workloads, and the constraints that follow.

**Backup (#913, live since 2026-12-03).** office4 backs up `/home/kgale` nightly to office2's backup drive
(`/mnt/backups/office4/repo`) over the **LAN**, as the jailed SFTP account `office4-backup` on
office2's sshd. The job is installed by hand on office4 and observed from office2 by the
canary; see [office4-backup-ops](<../../runbooks/office4-backup-ops.md>).

### MacBook Pro — Authoring Endpoint

| Attribute | Value |
|-----------|-------|
| Tailscale IP | 100.71.19.66 |
| Role | Authoring, interaction, SSH to office2 |

### iPhone 14 Pro Max — Mobile

| Attribute | Value |
|-----------|-------|
| Tailscale IP | 100.109.208.6 |
| Role | Mobile capture (Wispr Flow), task monitoring (Vikunja web UI), emergency SSH access via Termius |
| SSH client | Termius mobile (free plan), two host entries: `kgale` and `claude` users, both via Tailscale → office2 sshd. See [phone-termius-setup runbook](<../../runbooks/phone-termius-setup.md>) |

## Power Protection

Since 2026-12-17, office2, office3, office4, the Fios router and the Netgear GS116 switch
are all plugged into one UPS (authoritative record: `power_protection` in
[`data/hardware-inventory.json`](<./data/hardware-inventory.json>)).

| Attribute | Value |
|-----------|-------|
| Device | APC Back-UPS Pro BN1500M2 |
| Capacity | 1500 VA / 900 W (APC's rating; not measured) |
| Purchased / installed | 2026-12-16 / 2026-12-17 |
| Outlet assignment | Battery-backed: the three computers, the router and the switch. Surge-only: the monitors, deliberately, so the battery keeps services running while Kent is remote rather than powering screens |
| Internet during an outage | The Verizon fiber NID has its own battery, so the WAN link should hold through a short outage |
| Host signalling | office4 only (since 2026-12-23): NUT upsmon shuts office4 down cleanly at low battery (10% or 120 s left), then tells the UPS to cut output 20 s later so everything power-cycles. office2 and office3 get no signal and lose power uncleanly at that point; ordered shutdown of all hosts is #1184 phase 2 |
| Runtime | UPS estimate about 40–60 min at observed loads; no measured discharge test yet |

The serial number and vendor registration are kept off this public repo.
The first power cycle onto the UPS exposed the backup-drive boot hang fixed in #1242.

## Network

All inter-device communication uses **Tailscale**. **No service is exposed to the public
internet** — effective when deploy manifest 0030 and its operator script apply: the one
exception, the spec-kitty-qa `qa-dispatch-webhook` behind Tailscale Funnel on `:8443`
(live 2026-08-04..2026-09-08, #886), was retired by mission
`qa-pipeline-decommission-01M219TT` (#970), which turns the Funnel off. Every service is
tailnet-only. No port forwarding or NAT traversal outside Tailscale. (This paragraph
asserted no public exposure until 2026-08-22 — corrected per #886 while the Funnel was
live — and returned to zero public exposure per #970.)

**Tailscale Serve**: Port 443 on the `tailscale0` interface proxies to `100.92.197.90:3456` (Vikunja). TLS is terminated by Tailscale with auto-provisioned Let's Encrypt certificates. Access to
this `:443` Serve is tailnet-only. (A separate Funnel on `:8443` →
`127.0.0.1:3457` was public-internet reachable 2026-08-04..2026-09-08 for the
`qa-dispatch-webhook`; retired by #970 — the operator script turns it off, leaving
this `:443` Serve as the only Tailscale-fronted listener.)

**SSH access:**
- Agents: `ssh office2-claude` (claude user, no sudo)
- Kent (Mac): `ssh office2-kgale` (kgale user, sudo available)
- Kent (phone, Termius): two host entries, both via Tailscale → office2 sshd — `kgale` for general ops + `claude` for `gog-reauth` and other claude-user tasks. Termius SSH ID public key is in both users' `~/.ssh/authorized_keys`. Setup procedure: [phone-termius-setup runbook](<../../runbooks/phone-termius-setup.md>).
- Host aliases defined in `~/.ssh/config` on Mac
- office4's backup job: `Host office2-backup` (office4 `~/.ssh/config`) → `192.168.1.158:22` as `office4-backup`, LAN only, SFTP-only and chroot-jailed by an sshd `Match` drop-in. Not a login for people or agents, and not in the Tailscale SSH ACL (#913; [network-topology.json](<./data/network-topology.json>) `lan_sftp_paths`)
- **Tailscale SSH is enabled on office2 and office4** (`tailscale up --ssh`; confirmed via `tailscale debug prefs` showing `RunSSH: true` on both hosts — office4 since 2026-08-29, #932, so the two hosts use one mechanism). tailscaled intercepts incoming SSH on port 22 of the Tailscale IP and, with `action: "accept"`, **terminates** the connection and authorises it on tailnet device identity. It does **not** pass through to sshd, and `authorized_keys` is never consulted on this path — which is why `PermitRootLogin no` in `sshd_config` did not prevent root logins until `root` was removed from the ACL's `users` list (#931, #932). Current ACL: `action: "accept"`, `src: autogroup:member` → `dst: autogroup:self`, `users: ["kgale", "claude", "codex"]`. The change from `check` to `accept` is documented in [ADR-0004](<./adr/0004-tailscale-ssh-with-accept-acl.md>). The LAN path (192.168.1.158 for office2) bypasses Tailscale SSH entirely and still enforces `authorized_keys`; see [security-posture § SSH access](<./security-posture.md>).
  - **Corrected 2026-09-11 (#972).** This bullet previously carried three stale claims: that Tailscale SSH was office2-only with office4 at `"RunSSH": false`; that the `accept` action passes the connection through to sshd; and the pre-#932 users list `autogroup:nonroot, root`. `data/network-topology.json` is authoritative on all three.

## Service Dependencies

See [Service Dependencies Diagram](<./service-dependencies.view.md>) for a visual map of how services on office2 depend on each other. This diagram is derived from the `dependencies` field in `data/service-inventory.json` and is used during change control pre-flight assessment to determine blast radius.
