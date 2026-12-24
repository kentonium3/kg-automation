---
title: Felix credential-management design spike
doc_type: design
status: draft
audience: agents_and_humans
last_updated: '2026-12-05'
---

# Felix credential-management design spike

Tracking: [#1132](https://github.com/kentonium3/kg-automation/issues/1132).
**Production activation remains on hold; bounded preparation is approved.**

**December 4 revision:** the operator does not authorize agent access to 1Password.
This supersedes the original CLI and machine-access recommendations. The completed
December 3 Op evidence is a historical snapshot; this document is the current proposal.

The operator requested a consistent, manageable credential approach for Felix and
companion apps, taking existing 1Password use into account. This spike inspected
tracked metadata and source at `d8f6f7e5a296cedf63b1cac46fed783b766d519e` and current
official product documentation on December 3, 2026. It did not access credential
values, a 1Password account, live auth stores, or office2. Product capabilities
below are documented upstream capabilities, not certification of the installed build.

## Recommended direction

Use **one credential lifecycle standard**, with a small set of delivery adapters:

- Retain 1Password exclusively for human-operated custody and recovery of static
  credentials. Agents and automated services receive no 1Password account access.
- Have the operator provision application-specific credentials through a protected
  transfer outside agent-controlled sessions. Agents can prepare instructions and
  verify redacted outcomes; they do not retrieve values from 1Password.
- Prefer short-lived workload identity where already supported, including the
  working GitHub-to-Anthropic federation. Keep native OAuth/session lifecycle owners.
- Deliver only each workload's required credentials through its approved native
  reference or service credential interface. Keep mutable auth state with its owner.
- Migrate provisioning, consumers, rotation, verification and recovery together.
  Reuse the manifest, health checks and deployment discipline already present.

This provides a common operating model without adding a new secrets server or
requiring an account-wide vault reorganization. Adopting the proposal does not
authorize live migrations, host permission changes, or credential rotation.

## Evidence and the problem to solve

| Observed in tracked code or records | Design consequence |
|---|---|
| [Rotation](../../scripts/security/anthropic-rotate.sh#L247) writes the working key file, then copies its value into OpenClaw auth state. [Verification](../../scripts/security/anthropic_verify/core.py#L132) expects that topology; rollback restores older representations. | Adding a separate SecretRef authority alone leaves rotation, verification and rollback inconsistent. These form one migration unit. |
| The [manifest](../design/architecture/data/credential-manifest.json) spans static keys, OAuth state, native sessions, host credentials and ephemeral hosted identities. | Give each class an appropriate adapter under the shared lifecycle. |
| The [rotation runbook](../runbooks/credential-rotation-ops.md) already uses 1Password for operator preflight/recovery; the manifest also records developer runtime delivery and a backup-password recovery copy there. | Build on existing custody; first establish which records are authoritative and current. No assumption that every active value is already synchronized to 1Password. |
| [Service inventory](../design/architecture/data/service-inventory.json) records unrestricted host exec for OpenClaw agents. [Security posture](../design/architecture/security-posture.md#local-accounts) records Docker authority for the shared production identity. | A storage migration alone cannot supply isolation from that execution authority. |
| [The queue agents](../design/architecture/data/issue-queue-agents.json) already use provider federation with separate collection, inference and write permissions. | Preserve this demonstrated short-lived authentication path. |

Inventory reconciliation is a first implementation gate. Narrative docs still name
legacy auth JSON, the manifest/rotation code name per-agent SQLite, and #1132 records
a consolidated store. The gog entries contradict retirement notes. A habits helper
also reads the Anthropic key path outside the manifest's three named consumers
([source](../../scripts/habits/judgment/disambiguate_reply.py#L144)). Reconcile actual
consumers and provenance through a later metadata-only host audit; do not choose a
live path from a stale document or version label.

## Trust model

Protect against accidental disclosure through prompts, tool output, process
arguments, inherited environments, logs, generated config, backups and migration
residue; wrong-consumer access; credential drift; and failed rotation or recovery.

Treat the consuming application, its credential loader and the principals able to
replace their executable/configuration as trusted for the credentials they use.
Arbitrary code running with that authority can obtain or misuse those credentials.
Docker daemon control can modify the host filesystem; file permissions cannot
provide a boundary against it. [Docker security](https://docs.docker.com/engine/security/)

The target separates operator/provisioning authority, service identities and agent
tool execution. A service UID is insufficient if agent tools retain Docker access,
run as that UID, inherit the key, or can replace its loader. Effective isolation
requires closing those routes together. Start with existing supported sandbox and
permission mechanisms; validate them before claiming protection. Host/UID/Docker
changes remain operator-controlled Tier 0 work.

Secret references, encryption at rest and output masking reduce particular exposure
paths. They do not make arbitrary consuming code safe. Current OpenClaw explicitly
documents this distinction for SecretRefs and its runtime sentinels.
[OpenClaw runtime model](https://docs.openclaw.ai/gateway/secrets/runtime-model)

```mermaid
flowchart LR
  O[Human-only 1Password custody] --> P[Operator-performed protected transfer]
  P --> D[Per-service delivery adapter]
  D --> S[Authorized service identity]
  A[Agent tool identity] --> T[Permitted operations]
  T --> S
  G[GitHub job identity] --> F[Direct provider federation]
  F --> C[Scoped CI operation]
```

The arrows describe intended authority. Agent tools receive an operation interface,
not a general credential-export interface. Direct provider API requirements remain
in force; this proposal does not introduce a third-party model proxy.

## 1Password boundary: human use only

| Use | Proposed decision | Merits and conditions |
|---|---|---|
| Human storage, recovery and manual provisioning | **Retain** | The operator uses 1Password independently and transfers only the required application credential through an approved protected path. No CLI is required by this plan. |
| Agent CLI access, including an attended or desktop-authenticated session | **Excluded** | Human authentication or approval does not grant an agent permission to use the signed-in account. |
| Unattended retrieval, scoped service accounts and native OpenClaw 1Password providers | **Excluded** | The application and provisioner receive no vault tokens, signed-in sessions or 1Password retrieval authority. |
| Connect and Credential Broker | **Excluded from this plan** | They would still provide automated access to 1Password. No integration pilot is planned. |
| Existing direct-provider CI federation | **Keep current approach** | Avoid introducing a static provider key and another dependency where federation already works. |

Do not install, authenticate or invoke a 1Password integration on an agent's behalf,
expose an operator's unlocked session to agent tools, or grant access indirectly
through a browser, mounted vault, helper, proxy or token. A future proposal to change
this boundary requires a new explicit operator decision; it is not an implementation
option delegated to the agent.

The operator may choose their own personal 1Password tools, outside agent-controlled
sessions. Implementation instructions must provide a protected local entry path
that does not put values in chat, command arguments, logs or repository files.
Credentials needed by an application still reach that application's runtime. Its
same-identity and host-access risks remain subject to the trust model above;
removing vault access does not by itself isolate the application's own key.

## Shared lifecycle and runtime adapters

Extend the existing manifest when implementing; keep it metadata-only. Each logical
credential needs an owner, issuer, authorized consumers/operations, intended authority,
single lifecycle writer, delivery adapter, expiry/revocation policy, verification
probe, recovery route and last verified date. Record operator delivery separately
from application consumption. Agent-visible configuration contains logical
credential identifiers, without vault coordinates or retrieval authority; never
publish secret values.

For static keys, the operator maintains one authoritative 1Password record. The
issuing provider determines whether that key is valid. Runtime files/stores are
declared derived materializations, with one writer and version-aware verification.
Never independently edit multiple supposedly authoritative copies. Establish the
actual active value before promoting a stale recovery copy into authority.

Prefer distinct provider credentials per workload and environment where supported,
with documented exceptions for necessary sharing. Separate tokens can retain an
accepted application account identity; they need not create new Vikunja users.
This reduces the blast radius of one compromised runtime without reviving the
retired bot-account visibility problem.

| Credential class | Standard adapter |
|---|---|
| OpenClaw supported static inputs | Native local SecretRefs backed by operator-provisioned application credentials; verify exact installed surfaces, precedence and reload behavior first. No 1Password provider or manual SQLite edits. |
| Other office2 service static keys | Per-service credential files delivered by the service manager; prefer supported `LoadCredential`/encrypted-credential facilities. A root/system-managed boundary is distinct from the existing same-UID user service. |
| Environment-only clients | Narrow launch adapter as a documented compatibility exception; remove unrelated/bootstrap values from child environments and limit persistence and subprocess inheritance. |
| Google OAuth and other refreshing tokens | Native owner-managed mutable state, serialized/atomic refresh and attended re-consent. Do not repeatedly overwrite refreshed state with a static vault snapshot. |
| WhatsApp/native sessions, gh interactive auth, host identity | Retain native lifecycle and recovery operations; inventory permissions, revocation and backup needs. |
| GitHub/other capable CI providers | Short-lived workload identity with exact audience/subject/workflow constraints and separate resource authorization. Store remaining CI secrets only at the narrow required scope. |

systemd documents filesystem-delivered service credentials and warns about secret
environment inheritance. The service still receives usable plaintext, and the
service identity/root remain trusted; encrypted delivery does not protect against
arbitrary host control. Validate support on office2 before choosing directives.
[systemd credentials](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#Credentials).

Use only supported local SecretRef providers backed by operator-provisioned
application credentials; the OpenClaw 1Password integration is excluded. Verify
reference resolution and auth operations against the installed artifact. Preserve
supported owner-specific failure behavior; do not add a silent fallback to older
plaintext when a reference fails. Refreshing OAuth state is outside read-only
SecretRef resolution.
[operations](https://docs.openclaw.ai/gateway/secrets/operations).

Keep native application account constraints explicit. In particular, the accepted
Vikunja shared-account visibility decision in [ADR-0007](../design/architecture/adr/0007-retire-vikunja-felix-bot.md)
must be checked before any identity split. Secret storage changes do not repair
object permissions or create per-agent API attribution.

## Rotation, recovery and availability

Use one recorded sequence: **issue → stage → deliver → activate → verify → revoke
old → retire residue**. Start with operator-controlled provider issuance and
custody updates, followed by operator-performed protected delivery. Local activation
and redacted verification can be automated without 1Password access. Do not design
an automated vault writer or retrieval identity into this sequence.
Where providers support overlapping keys, retain a bounded overlap until every
registered consumer acknowledges the new version. Otherwise plan the outage or
separate identities explicitly. Verification checks the actual consuming adapter,
not just equality between two obsolete files.

Reuse credential-health and liveness contracts. Record redacted version/status and
the consumer check result; never log resolved values, HTTP authorization headers
or secret-bearing output. Check missing consumers and unauthorized copies after
upgrades. Masking and redacted probe output do not establish permanent audit logs;
vendor reporting/retention depends on plan and deployment.

Make outages explicit per consumer: running in-memory credentials can continue
while valid; cold-start/refetch and reload failures need a known outcome. Persisted
last-known-good material is an explicitly authorized derived copy, subject to expiry,
revocation and restore rules. Application startup and operation have no dependency
on 1Password availability. New provisioning or rotation may wait for the operator
to regain access. Do not treat an old credential as safe after revocation.

Recovery must be available independently of the failed host/application credential.
Prefer roll-forward; rollback may reuse an older credential only if still valid
and authorized. Suspected compromise forbids restoring that key. Encrypt backups,
restrict credential-bearing archives, assign a retention owner/deadline, and rotate
exposed/retired keys so old migration copies stop granting access. Preserve separate
Restic recovery custody; restoring data alone does not revalidate credentials.
Also confirm an operator-held recovery route for the 1Password account itself,
independent of that account being accessible. Use the account's supported recovery
method and protect any recovery material outside the vault it unlocks; a whole-vault
export or reorganization is not required. [1Password Emergency Kit guidance](https://support.1password.com/emergency-kit/).
These choices follow a lifecycle/least-privilege approach rather than a storage-only
cleanup. [OWASP secrets-management guidance](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html).

## Bounded next work and decision gates

### December 5 reconciliation

The operator returned the owner-run metadata report. Both auth databases remain
present, so their presence cannot select the active authority. Public research
downloaded, but did not install or execute, `openclaw@2026.11.7`, and verified the
tarball against npm's SHA-512 integrity metadata. Its bundled build record names
`e31bbf056de321127988ec5c1a36ff1b59297de0`; the publishing workflow's different
source SHA is not the bundled application's build identity. Installed equivalence
and the gateway's runtime binding remain unverified.

That build supports native file SecretRefs and `secrets apply` API-key targets;
the supported apply interface must handle auth storage and residue, rather than
manual SQL edits. Existing auth records can override a config-only reference.
See the [build-pinned apply contract](https://github.com/openclaw/openclaw/blob/e31bbf056de321127988ec5c1a36ff1b59297de0/docs/gateway/secrets-plan-contract.md).
Its native shared `store` is not encrypted at rest, so it does not satisfy the
approved encrypted-storage requirement. See the [build-pinned storage guide](https://github.com/openclaw/openclaw/blob/e31bbf056de321127988ec5c1a36ff1b59297de0/docs/gateway/secrets/secret-store-and-egress.md).

The [auth-path resolver](https://github.com/openclaw/openclaw/blob/e31bbf056de321127988ec5c1a36ff1b59297de0/src/agents/auth-profiles/path-resolve.ts)
selects the shared auth database using a nonsecret machine-state marker, not file
presence. A targeted operator check must return only its validated location enum
and compare two public installed-file hashes. Database errors are unknown, never
evidence of the legacy default. This check does not read credential rows, invoke
OpenClaw or resolve providers. Gateway selection is cached until restart, so the
on-disk marker cannot certify the live process's cache.

A candidate compatible delivery route is a system-managed credential holder with
`LoadCredentialEncrypted`, `User=claude`, `Type=oneshot`, `RemainAfterExit=yes`, and
a minimal `/usr/bin/true` command, exposing a native owner-readable runtime file
to the existing user gateway and helpers. This avoids granting them the root host
encryption key. It is a candidate, not an installed service or an approved unit.
Independent review requires a synthetic service test before adopting it: verify
cross-service visibility, replacement after holder restart, failure handling,
removal after stop and boot ordering. Filesystem namespace hardening can hide its
credential directory from other services; user/system service dependencies cannot
be assumed to cross managers. Coordinate readiness explicitly. The gateway has no
systemd reload action; use a verified native refresh or the approved restart window.
See [systemd 255 credential semantics](https://github.com/systemd/systemd/blob/v255/docs/CREDENTIALS.md).

### Approved scope and remaining gates

On December 4, the operator approved hidden terminal entry and protected encrypted
local storage, and authorized metadata inventory plus a disposable-credential
pilot. 1Password remains human-only. See the [measured inventory and its access gaps](felix-credential-metadata-inventory.md)
and [bounded pilot design](credential-pilot-design.md). The first proof exercises
native crypto and hidden entry in a disposable local namespace; it does not claim
to satisfy the later production identity, real reboot, or service-delivery gates.

The operator subsequently approved Anthropic as the first production credential
class, retention of the current runtime identity for the initial release, manual
recovery from human-held 1Password custody, and a short maintenance window. This
authorizes the metadata collector and further implementation preparation, stopping
at necessary operator actions. It does not grant agents 1Password access or
authority to execute privileged host setup. Current runtime/Docker authority over
application credentials is an explicitly accepted first-release limitation.


1. **Metadata-only reconciliation:** verify deployed consumers/UIDs, actual tool
   provenance, reference support, writers, reload semantics and stale inventory
   entries. No 1Password account inspection or machine-access entitlement is needed.
2. **Disposable-credential pilot:** one low-impact consumer with a synthetic value
   entered by the operator through the proposed protected local path. Exercise
   wrong-identity refusal, same-user exposure, reboot, missing local credentials
   and a failed rotation. No 1Password integration or real value enters agent context.
3. **Choose the isolation boundary and approve the delivery recipe:** distinguish
   hygiene improvements possible under current authority from actual isolation
   requiring host/deployment changes. Tier 0 steps remain operator-executed.
4. **Implement one complete lifecycle slice:** provisioner, consumer, rotation,
   verifier and rollback move together. For #1132 include every actual Anthropic
   consumer, not merely the historical three. Preserve accepted Vikunja identity
   and OAuth refresh behavior. Use Tier 2 backup and change-control gates.
5. **Expand by credential class:** update manifest/runbooks, use existing health
   checks, then quarantine legacy residue with a finite retention decision. Keep
   root-level recovery controls separate from general agents.

Before any live cutover, demonstrate with synthetic values that: the wrong runtime
cannot fetch application credentials or replace its loader; agents and runtimes
have no 1Password retrieval path; old writers cannot resurrect plaintext; every consumer uses the
new version; revoked credentials fail; recovery works independently; and upgrades
preserve references and audit cleanliness. A referenced config alone is insufficient.

The operator accepted the initial runtime trust boundary, Anthropic-first scope,
hidden manual entry, human-only 1Password recovery and a short maintenance window.
The exact supported delivery/reload recipe still depends on the owner-run metadata
collection; privileged host setup and real credential entry remain operator actions.
Agent access to 1Password is excluded and is not an open decision. Broader vault
cleanup remains separate. No production migration or real credential-value test
was performed in this spike.
