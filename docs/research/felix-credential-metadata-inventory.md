---
title: Felix credential metadata inventory
doc_type: research
status: draft
audience: agents_and_humans
last_updated: '2026-12-05'
---

# Felix credential metadata inventory — December 4, 2026

## Owner-run follow-up — December 5

The operator returned the pinned collector's `felix-anthropic-metadata-v1` report
with collector UID 1001. These are operator-supplied observations, distinct from
the earlier Codex read-only inventory below. No credential values were supplied.

| Observation | Interpretation |
|---|---|
| Candidate 1 (`/home/claude/.local/bin/openclaw`) is a UID-1001 symlink; its discovered package declares `2026.11.7`, with no reported gitHead. Other four fixed candidates are absent. | A package is accessible through the expected local entry. This does not bind the running gateway to that artifact or establish a verified source commit. Symlink mode 0777 is not an ordinary credential-file mode finding. |
| Consolidated `.openclaw/state/openclaw.sqlite` and main-agent `.openclaw/agents/main/agent/openclaw-agent.sqlite` both exist, UID 1001/GID 1002, mode 0600. | Both candidate stores remain present; metadata cannot determine which supplies active Anthropic auth or establish schema/precedence. Do not delete either based on this report. |
| Shared Anthropic file and OpenClaw config exist, UID 1001/GID 1002, mode 0600. Main legacy `auth-profiles.json` is absent. | The shared-file delivery path still exists. Contents and effective configuration remain uninspected. |
| Gateway user unit is loaded, active/running, `CanReload=no`; its file is UID 1001/GID 1002, mode 0664. | The gateway is live and exposes no systemd reload action. This does not rule out a separate supported application reload interface. |
| Heartbeat timer is loaded, active/waiting; heartbeat service is loaded, inactive/dead. | This is consistent with a scheduled oneshot between runs; it is not evidence of a failed consumer. |
| Doc-auditor service and timer are loaded, inactive/dead. | Do not assume current consumption or retirement. Another scheduler may invoke the driver. |
| Rotation/verifier, doc-auditor driver/config and habits judgment paths exist under the service owner's checkout. | Candidate code is present; actual deployment, scheduling and consumer use are not established by presence. |

Next, reconcile the declared package's supported auth/reference interfaces using
public source without executing it. Request only the smallest remaining owner
confirmations needed to bind that analysis to the live runtime and active consumers.
The production migration hold remains until the supported lifecycle and service-level
synthetic tests are ready. 1Password stays human-only; there is no request for an
actual API key at this stage.

Tracked-source reconciliation adds two qualifications to the historical consumer
list. The service inventory already marks doc-auditor `suspended`, consistent with
the returned inactive timer; its drift-event entry points and future resumption
still need compatible delivery. Heartbeat's current tracked `gate.py` and `run.py`
use deterministic routing without a direct Anthropic call; escalations go through
the gateway. An active heartbeat timer therefore does not establish a separate
direct key consumer. Keep habits' judgment helper as a candidate until its enabled
path is confirmed. Do not carry the rotation script's historical "three consumers"
wording into the new lifecycle as a measured current topology.

## Earlier Codex inventory

This is a bounded, read-only deployed metadata inventory for #1132. It is not a
credential-value audit, proof of current SecretRef migration status, or a complete
consumer inventory. Production credential changes remain on hold. 1Password was
not accessed or invoked.

## Method and provenance

- Tracked manifest/source was inspected in the isolated clone at commit
  `d94dc17eb7a45e9d5de4b615f45c1b49c5aba32b`. The manifest contains 26 records plus
  one planned record, including retired and hosted identities; this is not an
  assertion of 26 active production secrets.
- Connected through the existing `office2-codex` SSH alias, with batch mode and
  strict host-key checking. The authenticated actor was `codex`, UID 1004, with
  `users` and `codex` groups. No other account, sudo, privilege change or remote
  write was used.
- Collected `id`, command availability, `systemd-creds --help`, `systemctl --version`,
  selected non-secret systemd properties, file/directory ownership and access-mode
  metadata, and process UID/name/cgroup membership. Process command lines and
  environments were not read. No credential-bearing file contents were opened.
- Raw JSON and probe source are under a private mode-0700 temporary directory;
  artifacts are mode 0600. The publishable findings here omit values, network
  addresses and process identifiers.

## Verified deployed facts

| Item | Metadata observation | Consequence |
|---|---|---|
| Service manager | systemd 255 (`255.4-1ubuntu8.19` package output); `systemd-creds` is installed. Its help lists encrypted credential operations but no `--user` mode. | Encrypted credential facilities exist, but an unprivileged user-mode pilot must not be assumed supported. |
| Root credential directories | `/etc/credstore` and `/etc/credstore.encrypted` both exist, owned by root, mode 0700; neither is readable/writable by the Codex account. | A protected system storage location exists. Its contents and actual consumers were not inspected. |
| systemd host credential key | `stat` of `/var/lib/systemd/credential.secret` returned absent. | Do not initialize it implicitly during an autonomous pilot. A host-key setup/encryption operation may be a host-state change requiring the operator. Absence does not prove that no other encryption mechanism is in use. |
| Shared OpenClaw secret directory | The directory is owned by `claude:felix`, mode 2750; Codex cannot traverse/read/write it. Individual tracked secret paths returned permission denied. | The Codex identity does not presently have direct file access. The active values, file modes and exact representation behind that boundary remain unverified. |
| Production home directory | `/home/claude` is owned by `claude:claude`, mode 0750, not accessible to Codex. | Auth-store, Google token, gog keyring, user-unit and environment-file metadata below it cannot be established through this identity. |
| Production identity privileges | Group membership confirms `claude` has `docker`, `felix` and `secondbrain`; Codex has none of those groups. The Docker socket is root:docker mode 0660 and inaccessible to Codex; Docker is active and its `dockerd` process UID is 0. | The documented identity asymmetry is live. Moving credential files alone will not isolate them from a principal controlling the privileged Docker daemon. |
| Gateway runtime identity | The `claude` user manager is active. Four live UID-1001 processes were observed in its `openclaw-gateway.service` cgroup. | The gateway is a live **user service under claude**. System-unit and Codex-own-user-unit lookups being not-found do not mean the gateway is down. |
| OpenClaw command provenance | `openclaw` was not on the Codex SSH PATH; the two checked global Node package locations were absent. | The running gateway's executable/package provenance and supported SecretRef interfaces remain unverified. No version/layout inference was made. |
| System-managed example | Ubuntu Pro's private directory is root-owned 0700; its apt auth file is root-owned 0600 and inaccessible to Codex. | Existing host-native secret ownership is a distinct lifecycle class that should not be replaced by a generic vault synchronization mechanism. |

The fixed path set yielded seven present metadata records, three absent paths and
25 permission-denied paths. **Denied is not missing, retired, safe or broken.**

## What remains unverified

1. The actual current Anthropic authority, active file copies, legacy/per-agent
   versus consolidated OpenClaw store layout, and current provider/reference
   configuration. The November plaintext audit remains historical evidence, not a
   fresh observation from this inventory.
2. Exact installed OpenClaw artifact provenance, reference-provider support and
   activation/reload semantics. The Codex account could not inspect the user-owned
   installation or its unit files.
3. The complete deployed consumer set. The tracked Anthropic file readers include
   gateway/doc-auditor/heartbeat plus a possible habits helper; presence in code
   does not establish active deployment. Intermittent helpers need an owner-level
   sanitized schedule/consumer export, not a process snapshot alone.
4. Whether gog is still used by any surface; current tracked retirement and active
   records contradict each other. Its private paths were not opened to resolve it.
5. Mutable Google OAuth state and accepted Vikunja runtime-token ownership remain
   documented but not freshly credential-tested. No API probes authenticated with
   these production credentials were performed.
6. The contents or use of the existing root credential directories, boot/reload
   behavior for an encrypted credential, recovery policy and authorized encryption
   key mechanism. No `setup`, `encrypt`, `decrypt`, service start/restart or host
   credential generation command was run.

## Implications for the disposable pilot

Use synthetic material only and an explicitly isolated location. A local pilot can
prove hidden input, ciphertext persistence, bounded delivery and failure handling;
it must not be described as proving separation from the same UID, Docker authority
or root. It also must not silently create the systemd host key or configure a
production consumer. Keep the distinction between a disposable demonstration and
the eventual operator-approved system credential implementation visible.

For the production slice, first obtain a narrowly sanitized metadata export under
the owner/operator's authority: actual consumer, UID, credential path/reference
type, lifecycle writer, loader permissions, package provenance and reload contract.
No values need appear in that export. Confirm that any chosen audit tool does not
resolve external providers before invoking it. Do not borrow another agent account
or grant Codex secret access merely to complete the inventory.

Then select the exact system credential mechanism and operator-only host steps,
and test reboot, missing/revoked credentials, loader replacement refusal and
recovery before changing real application credentials. The encrypted-directory
metadata supports investigation of this route; it does not by itself establish
the final security boundary.
