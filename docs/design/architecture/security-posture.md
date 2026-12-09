---
title: Security Posture
doc_type: reference
status: approved
tags: [1146, 152, 575, 913]
---

# Security Posture

## GitHub-hosted issue queue boundary

The [issue queue integration](issue-queue-agents.md) runs on ephemeral GitHub
runners; live canaries are pending. Collect has repository read access, infer has
OIDC access without a repository token, and apply has issue write access without
provider authority. The immutable shared workflow source and hashed runtime
artifact are verified before execution; exact same-run artifact IDs and fatal
digest mismatch checks prevent inference from replacing executable code.
Private issue context stays in one-day artifacts; logs expose aggregate counters
and sanitized numeric usage only. Strict policy and live-state guards constrain
writes, and authenticated receipts preserve incomplete intents for review.

Anthropic federation uses one dedicated workspace with an explicitly accepted
developer scope where inference-only scope is unavailable; org admin is
prohibited. No static key, office2 ingress/service, host audit baseline or host
backup change is introduced. Enrollment requires exact repository/default-branch
and pinned reusable-workflow trust plus live canaries. See the
[runbook](../../runbooks/issue-queue-agents.md) for pause, evidence preservation,
ambiguous pending-intent limitations and rollback.

## Network Security

- **Services bind to Tailscale IP** (`100.92.197.90`) unless fronted by Tailscale Serve, which allows `0.0.0.0` binding safely
- **ZERO services are exposed to the public internet** — effective when deploy manifest
  `deploys/queued/0030-qa-pipeline-decommission.yaml` and its operator script apply (this doc
  merges ahead of the deployer's tick; mission `qa-pipeline-decommission-01M219TT`, #970).
  The host's only public ingress — **Tailscale Funnel** on
  `https://office2.tail0f5f56.ts.net:8443` → `127.0.0.1:3457`, the spec-kitty-qa
  `qa-dispatch-webhook` (Linear dispatch, live 2026-08-04..2026-09-08, #886) — is retired:
  the webhook is stopped and removed, and Kent's root-only operator script turns Funnel off
  for `:8443` (the `:443` tailnet-only Serve to Vikunja is a different service and stays).
  Verification is the tri-state `verify.sh` contract; see
  [`qa-pipeline-decommission` runbook](<../../runbooks/qa-pipeline-decommission.md>).
  - Residue that survives the retirement: `office2.tail0f5f56.ts.net` remains resolvable in
    **public DNS** and recorded in **Certificate Transparency logs**, so the host is publicly
    nameable and the tailnet name externally enumerable. CT entries are permanent; turning
    Funnel off does not undo this.
  - History: this bullet read "No services exposed to the public internet (Tailscale Funnel
    is disabled)" and was false from 2026-08-04; corrected 2026-08-22 to record the one
    Funnel ingress; restored to zero-ingress 2026-09-08 by #970.
- Every service is tailnet-only
- No port forwarding or NAT traversal outside Tailscale
- **One LAN-only SSH path carries data (#913, 2026-12-02):** office4 (`192.168.1.97`) reaches
  office2's sshd on `192.168.1.158:22` as the jailed SFTP account `office4-backup` for its
  nightly restic backup. It is not a new port or listener (sshd on 22 already existed), and it
  is not on the tailnet. See *Service accounts* under the Agent Access Model. office2's
  `.158` is a router DHCP reservation, not host-static (#1202). The path stays on the LAN
  deliberately: moving it to the tailnet would put it behind Tailscale SSH, which ends the
  session itself, so sshd's `Match`/chroot jail would no longer apply.
- Docker's default networking bypasses iptables/ufw — explicit IP binding is the primary control for non-Serve services

**Tailscale Serve**: Vikunja is fronted by Tailscale Serve, which terminates TLS on port 443 and proxies to the container on localhost:3456. Certs are auto-provisioned from Let's Encrypt and auto-renewed. Access is tailnet-only.

**As of F003**: Transcribe API and OpenClaw bind exclusively to Tailscale IP. Vikunja binds to `0.0.0.0:3456` but is accessed via Tailscale Serve on HTTPS — direct port 3456 is not reachable from outside the host.

## Supply Chain

- Docker images pinned to specific version tags, never `latest`
- No LiteLLM or third-party API proxies — Anthropic API called direct
- No community OpenClaw skills without source review
- All Python dependencies reviewed before installation

## Agent Access Model

| User | Access | Sudo | Purpose |
|------|--------|------|---------|
| `claude` | `ssh office2-claude` (Mac), or `claude` host in Termius mobile | No | Agent operations — all automated actions. Humans connecting as `claude` is allowed for specific user-bound operations (e.g. `gog-reauth` weekly re-auth — see [phone-termius-setup runbook](<../../runbooks/phone-termius-setup.md>)) |
| `kgale` | `ssh office2-kgale` (Mac), or `kgale` host in Termius mobile | Yes | Human operations — sudo commands, initial setup, emergency ops |
| `codex` | `ssh office2-codex` (office4) | No | The OpenAI Codex CLI's counterpart to `claude`, so Codex actions on office2 are traceable to Codex and never borrow another account. Use is occasional. The repo-local Codex review checkpoints run on office4 and need no office2 access |

**Group memberships, and why** (#917, decided 2026-12-02):

| Account | Groups | Rationale |
|---|---|---|
| `claude` | `claude docker secondbrain felix` | Runs felix-deployer and the OpenClaw services, so it needs Docker and the `felix`-owned secrets directory (`/data/services/openclaw/secrets`, `drwxr-s--- claude:felix`) |
| `codex` | `codex users` | **Deliberately not in `felix` or `secondbrain`**, both removed 2026-12-02. The account was created on 2026-08-27 with `claude`'s groups copied minus `docker`. `felix` grants the OpenClaw secrets. `secondbrain`, despite its name, is `claude`'s general working group on office2: it grants group write on `/data/services` and `/mnt/backups`, plus OpenClaw state and transcripts. No Codex task needs either, so a narrower grant is added only if a need appears. **Deliberately not in `docker`**: Codex deploys through the manifest pipeline (`deploys/queued/` → merge → felix-deployer running as `claude`), which needs git, not office2 write access. |
| `kgale` | includes `sudo`, `docker`, `felix`, `secondbrain` | Human operator; has sudo |

**Service accounts (not agents)** (#913, office4-scheduled-backup-01M8WD9P):

| Account | Access | Sudo | Groups | Purpose |
|---|---|---|---|---|
| `office4-backup` | LAN only: `sftp` to `192.168.1.158:22` with one ed25519 key (`authorized_keys` in `/home/office4-backup/.ssh`, outside the jail). **Not in the Tailscale SSH ACL**, so it has no tailnet path | No | **None** (own group only) | office4's nightly restic backup. System account, `nologin` shell. The sshd drop-in `/etc/ssh/sshd_config.d/20-office4-backup.conf` forces `internal-sftp -u 0027`, chroots it to `/mnt/backups/office4`, and turns off TTYs and every kind of forwarding. Inside the jail it can write only `repo/` and `state/`. Kent creates it with `scripts/office2/office4-backup-access/setup-office4-backup-account.sh` (Tier 0); runbook [office4-backup-ops](<../../runbooks/office4-backup-ops.md>) |

It is not an agent account and no agent logs in as it: only office4's backup job uses it.
It must stay out of the tailnet ACL, because over the tailnet tailscaled would end the session
itself and sshd's jail would not apply.

**Backup drive ownership** (#913): the chroot requires root-owned, non-group-writable parents,
so the setup script changes `/mnt/backups` to `root:secondbrain 0750` (it is
`claude:secondbrain 0770` until Kent runs it; after that, `secondbrain` no longer grants group
write on `/mnt/backups` itself). `claude` keeps
traversal and read, and full write inside its own `/mnt/backups/restic-repo`, which is the only
place office2's backup writes. The jail is `/mnt/backups/office4` (`root:root 0755`), with
`repo/` (`office4-backup:office4-backup 0700`) and `state/` (`office4-backup:claude 2750`) so
the canary, running as `claude`, can read the uploaded record.

**Scope: this access model is office2's.** It is the only managed host, and the only
machine with a split human/agent user model. The tailnet has four devices — office2, office4,
the MacBook Pro and the iPhone — and the other three are unmanaged peers that run **no
office2-deployed service**. One office4 job is registered in `data/service-inventory.json`
(`office4-restic-backup`, #913): it is installed on office4 by hand and only *observed* from
office2 by the canary, so office4 stays an unmanaged peer. office4 in particular is
deliberately **kgale-only**: no `claude` or `codex` Unix user exists there, because the
office2 `claude` user earns its keep by being a remote actor on a host it does not live on,
and office4 inverts that premise. See [ADR-0008](<./adr/0008-three-machine-model.md>).

**"Unmanaged" governs deployment, not exposure.** office4 runs standard sshd on port 22 **and**
Tailscale SSH (`tailscale debug prefs` → `"RunSSH": true`, enabled 2026-08-29 by #932 so both
hosts use one mechanism). Both paths described below therefore apply to office4 as well as to
office2. Over the tailnet, membership alone grants a shell as `kgale` — the only account office4
has — with no key and no password. Over the LAN, `authorized_keys` still governs. Do not read
"unmanaged peer" as "no attack surface"; office4's sshd posture is tracked separately in #926.

> **Corrected 2026-09-11 (#972).** This paragraph previously said office4 does *not* run
> Tailscale SSH, citing `"RunSSH": false`. That was true when written and stopped being true on
> 2026-08-29. `data/network-topology.json` recorded the change; this document did not, so it
> understated who can reach office4 and how. Verified from office3 on 2026-09-11: a `BatchMode`
> login as `kgale` from a client with no private key and no `authorized_keys` entry succeeded,
> which is only possible if tailscaled terminates the connection.

**Agents must always use the claude user on office2.** The kgale account is for human use only by autonomous agents. Humans (Kent) may use either user depending on the task. This ensures all agent actions are traceable.

**Sudo escalation**: When a command requires sudo, agents stop and present the command to Kent for manual execution.

### SSH access to office2 — two *paths*, not two sequential gates

⚠️ This section previously described "two gates in sequence", with Tailscale SSH passing the
connection "through to sshd". **That is wrong for the tailnet path**, and the distinction is
material to anyone auditing who can reach this host. Corrected 2026-08-29 (#931).

There are two independent paths to office2's port 22, and they enforce *different* things:

**Path A — over the tailnet (`100.92.197.90:22`). Tailscale SSH terminates; keys are never consulted.**

tailscaled on office2 (`RunSSH: true`) intercepts the connection and authorises it against the
tailnet ACL. With `action: "accept"` the session is established **on tailnet device identity
alone** — it is not handed to sshd, and `~/.ssh/authorized_keys` plays no part. With `"check"`
it would require browser re-auth (incompatible with Termius mobile). See
[ADR-0004](<./adr/0004-tailscale-ssh-with-accept-acl.md>) for the decision rationale.

The current ACL is `src: autogroup:member` → `dst: autogroup:self`,
`users: ["kgale", "claude", "codex"]`.

Narrowed 2026-08-29 (#932). It previously read `users: [autogroup:nonroot, root]` — which
granted **root on office2 to any tailnet device, with no key and no password**. `PermitRootLogin
no` in `sshd_config` did not prevent it and never could: on path A the connection never reaches
sshd. Naming the accounts also scopes per host without device tagging, since office2 has exactly
these three and office4 has only `kgale`.

The removal is now asserted rather than assumed. The tailnet policy carries an `sshTests` block
(`"deny": ["root"]`), evaluated on every policy save, so reintroducing root fails the save. This
matters because the policy's other `tests` block **cannot** validate SSH rules — per Tailscale's
documentation `tests` covers network-level grants only.

> **Consequence, stated plainly: membership of the tailnet is equivalent to a shell on office2
> as `kgale`, `claude`, or `codex` — including the agent account — with no key and no
> password.** Adding any device to the tailnet grants that access immediately, with no
> key-provisioning step anywhere. This is deliberate (ADR-0004 chose `accept` over `check` so
> Termius mobile would work), and it is the reason tailnet membership is itself a security
> boundary. Root is no longer among the reachable accounts; the rest of the property stands.

Verified 2026-08-29 from office4, which at the time held **no SSH private key at all**:

```
$ ssh -o BatchMode=yes -o IdentitiesOnly=yes -i /nonexistent office2-claude 'whoami'
claude
```

**Path B — over the LAN (`192.168.1.158:22`). Real sshd; `authorized_keys` is enforced.**

This path bypasses Tailscale SSH entirely and behaves like ordinary OpenSSH: per-user
`~/.ssh/authorized_keys`, no tailnet ACL involved. The same command that succeeds on path A
fails here:

```
$ ssh -o BatchMode=yes -o IdentitiesOnly=yes -i /nonexistent claude@192.168.1.158 'whoami'
claude@192.168.1.158: Permission denied (publickey).
```

**Auditing implication.** Reading office2's `authorized_keys` files answers "who can reach this
host **over the LAN**". It does **not** answer "who can reach this host", because path A does
not consult them. To answer that question you must also read the tailnet ACL and the device
list in [`data/network-topology.json`](<./data/network-topology.json>).

**Unverified — Termius / iPhone.** The phone is a tailnet member, so path A's reasoning
*should* apply to it and its SSH ID would then be unnecessary. But #575 spent ~30 minutes
troubleshooting `authorized_keys` for Termius, which suggests path B semantics were in play.
This has **not** been re-tested since, and the two accounts are not reconciled. Treat the
Termius path as unconfirmed until someone checks it from the phone; see
[phone-termius-setup § Gotchas](<../../runbooks/phone-termius-setup.md>).

**SSH key rotation impact**: rotating a Mac-side SSH key affects **path B only**. Path A is
independent of SSH keys entirely. Termius mobile uses its own SSH ID, NOT any Mac key — the
2026-06-09 #575 rediscovery wasted ~30 min troubleshooting `authorized_keys` permissions before
noticing that distinction.

**ACL changes are tracked in [ADR-0004](<./adr/0004-tailscale-ssh-with-accept-acl.md>) § Decision log.** Any future change to the tailnet `ssh` rule (action, src/dst/users) must be recorded there, as an `amendment` row. (The older `§ ACL changes log` section in that ADR is frozen history and is no longer the write target — #987.) Undocumented changes are how the #575 docs-debt accumulated.

## Capability Deny for Announce Agents (#1146)

The delivery doctrine (#1143) tells the three announce agents (`felix-admin-capture`,
`-escalation`, `-habits`) never to send, route or record a result themselves: the
Gateway delivers their final reply. Prompt wording alone is not enforcement, so live
`openclaw.json` also sets `agents.entries.<id>.tools.deny = ["conversations_*",
"sessions_*", "message", "automations"]` for exactly those agents. This is defence in
depth behind the prompt: if the model ignores the doctrine, the send and automation
tools are absent from its effective catalog. `exec` and the runtime tools are
untouched. The `record_result` rule stays in force while
[openclaw/openclaw#206884](https://github.com/openclaw/openclaw/issues/206884) is open.
It is applied only through the deploy pipeline (Tier 2, manifest-driven; see
[deploy discipline](<../../runbooks/deploy/discipline.md#editing-openclawjson-through-a-manifest>)).

## Credential Security

- No credentials in committed files — ever
- Secrets stored on office2 filesystem (not in repo)
- Interactive auth for manual scripts; stored tokens for automated use
- See [Credentials and Secrets](<./credentials-and-secrets.md>) for the full manifest

## Privacy Boundaries

**Physical exclusion**: Kent's sensitive growth-work content (formerly the `04-Growth/_private` vault folder) lives in a separate Obsidian vault synced only to Kent's laptop and phone. office2 never joins that vault, and the old folder was deleted and verified absent from office2. The privacy boundary is enforced by **physical exclusion** — the content is never present on the machine Felix runs on — which supersedes the retired in-repo "never touch `_private`" apparatus (#848). Agents and scripts still never read, write, or log content outside the resolved inbox / permitted vault paths.

**Agent context ceiling**: Agents may read `03-Constitution/` docs only from the second brain. All other vault content is off-limits unless explicitly required by a skill definition.

## Policy Exceptions

Exceptions to architecture and security policies are documented here with rationale, scope, and expiration. Each exception must be approved by Kent and linked to the feature that introduced it.

| Constraint | Exception | Rationale | Scope | Expiration | Feature |
|------------|-----------|-----------|-------|------------|---------|
| Official API only (original F004 C-002) | OpenClaw's WhatsApp integration uses Baileys (unofficial WhatsApp Web protocol) | OpenClaw has no Meta Cloud API channel. Baileys is the only WhatsApp path available. | Personal single-user system at low message volume. Account ban risk understood and accepted. | No expiration — this is the native OpenClaw integration path. | F004 |

## Change Control Governance

Change control is governed by a five-tier risk taxonomy (`docs/design/architecture/data/change-risk-taxonomy.json`). Tier 0 (Host/Foundational) changes including UFW, iptables, and SSH configuration follow a Hard Lock protocol — AI agents generate scripts but never execute directly. Tier 1 changes require human approval before execution. See `docs/runbooks/governance/pre-flight-checklist.md` for the full pre-flight assessment and `docs/runbooks/governance/post-change-verification.md` for post-change health checks.

## Security Monitoring

| Check | Schedule | Script | Baselines |
|-------|----------|--------|-----------|
| Docker images | 3AM daily | `audit.sh` | `docker-images.txt` |
| Enabled services | 3AM daily | `audit.sh` | `enabled-services.txt` |
| Listening ports | 3AM daily | `audit.sh` | `listening-ports.txt` |
| SSH keys | 3AM daily | `audit.sh` | `ssh-keys.txt` |
| Crontabs | 3AM daily | `audit.sh` | `crontabs.txt` |
| Pip packages | 3AM daily | `audit.sh` | `pip-packages.txt` |
| Hosts file | 3AM daily | `audit.sh` | `hosts-hash.txt` |
| Python pth files | 3AM daily | `audit.sh` | `pth-files.txt` |

**Monitoring gap (#913):** `audit.sh` fingerprints none of `/etc/ssh/sshd_config.d/`,
`/etc/passwd` or group membership, and its `ssh-keys` check cannot read
`/home/office4-backup/.ssh` (home is `0750`). So nothing detects a change to the
`office4-backup` sshd drop-in, the account, or its authorized key. Creating them raises no drift
and needs no baseline reset (the mission merge records `Rebaseline: not required`). Closing
this gap would mean adding those paths to the audit, which is a separate change.

After deploying a new service, baselines must be reset. See [Security Baseline Operations](<../../runbooks/security-baseline-ops.md>) for the canonical procedure.

### Expected-drift push suppression (#862)

An audited-surface deploy that lands within seconds of an audit tick produces
**expected** drift that `felix-deployer` is already reconciling via its deferred-confirm
rebaseline. To keep the security push channel credible (no false pages for drift the
system already knows about), `audit.sh` consults a read-only helper
(`scripts/deploy/felix-deployer/expected_drift.py`) at **push time** and withholds the
push for baseline drift named in `felix-deployer`'s **fresh** pending-rebaseline token
(`/data/services/felix-deployer/state/rebaseline-pending.json`).

Invariants that keep this safe:

- **Detection is never suppressed** — every drift still emits its `[ALERT] <name>` line
  and the audit still exits `1`, so `felix-deployer`'s reconcile still detects the drift
  and stamps the new baseline. Only the human *push* is gated.
- **Read-only, one-directional** coupling — the audit only reads the token; it never
  writes `felix-deployer` state.
- **Short window** — suppression is bounded by a dedicated ~15-minute window
  (`AUDIT_SUPPRESS_WINDOW_SECONDS`), **not** `felix-deployer`'s 24 h stale threshold, so
  a lingering or maliciously planted token can never mute the channel for long.
- **Fail-safe** — a missing, malformed, stale, or unreadable token (or any helper error)
  suppresses nothing; the audit pages exactly as before.
- **Scoped to baseline drift** — IOC alerts and unexpected baseline drift always push.
- **Fresh deploys and held drift are suppressed only inside the window (#1164)** —
  while an audited deploy's pending rebaseline is fresh (younger than the
  confirmation window, with no episode open yet) or its unexpected drift is held
  inside the window, the audit withholds the push for baseline drift (IOC records
  always push). `felix-deployer`'s window alert (`unexpected_drift`) is the
  authority; pushes resume after the window. The fresh-token rule covers the first
  reconcile audit, which runs before the engine has opened an episode; it never
  covers a pinned baseline. A baseline
  `felix-deployer` holds as unexpected is recorded in the token's open episode
  (`episode_since_utc`, `episode_unexpected`) and in `pinned_unexpected`.
  `felix-deployer`'s reconcile runs this same audit every tick, so
  `expected_drift.py` withholds the push for the episode's baselines **only while the
  episode is inside the confirmation window** (`CONFIRM_WINDOW_SECONDS`, imported
  from `rebaseline.py`). Once the window has passed they push, alongside the
  deployer's own `unexpected_drift` alert. A malformed, future-dated or closed
  episode withholds nothing.
- **Pinned baselines are never suppressed as expected (#1164)** — `expected_drift.py`
  subtracts `pinned_unexpected` from the expected set, so a pinned baseline with no
  open episode still pages even if a later deploy declares it expected.
