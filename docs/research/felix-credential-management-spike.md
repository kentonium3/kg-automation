---
title: Felix credential-management design spike
doc_type: design
status: draft
audience: agents_and_humans
last_updated: '2026-12-03'
---

# Felix credential-management design spike

Tracking: [#1132](https://github.com/kentonium3/kg-automation/issues/1132).
**Proposal for operator review; implementation remains on hold.**

The operator requested a consistent, manageable credential approach for Felix and
companion apps, taking existing 1Password use into account. This spike inspected
tracked metadata and source at `d8f6f7e5a296cedf63b1cac46fed783b766d519e` and current
official product documentation on December 3, 2026. It did not access credential
values, a 1Password account, live auth stores, or office2. Product capabilities
below are documented upstream capabilities, not certification of the installed build.

## Recommended direction

Use **one credential lifecycle standard**, with a small set of delivery adapters:

- Retain 1Password as operator custody and recovery for static credentials.
- Accept the 1Password CLI for bounded attended use. Conditionally accept narrowly
  scoped machine retrieval, starting with isolated provisioning rather than giving
  general agent shells a personal vault session or broad service-account token.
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
  O[Operator: 1Password custody] --> P[Controlled provisioning and rotation]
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

## 1Password CLI: accept or reject by use case

| Use | Proposed decision | Merits and conditions |
|---|---|---|
| Attended development and operator provisioning | **Accept** desktop-integrated CLI | Fits existing custody with explicit human authentication/account selection. Limit the launched operation; avoid a general agent shell with broad signed-in account authority. |
| Isolated unattended provisioning on office2 | **Conditional acceptance; first machine pilot** | Read-only service identity, minimum vault/Environment access, protected bootstrap and tested reboot/recovery. The application receives its required key, not the provisioner's vault token. |
| Native OpenClaw runtime resolver using CLI | **Conditional alternative, not the first default** | Prefer the official integration if the installed build supports it and the service is entitled to the entire grant. Unlike provisioning-only delivery, this puts vault retrieval authority in the runtime; that blast radius must be explicit. |
| Broad personal-session or shared-agent-UID vault access | **Reject** | Expands a compromised shell's reach across unrelated secrets and undermines least privilege. |
| Connect as a standard new service | **Defer** | Adds API/sync containers, cache, credentials, patching and recovery. Revisit only for demonstrated retrieval volume or availability requirements. |
| Existing direct-provider CI federation | **Keep current approach** | Avoid introducing a static provider key and another dependency where federation already works. |
| Credential Broker | **Defer as baseline** | Current public preview has Business and organization-oriented integration constraints; it is not established as a fit for the existing personal-repository setup. |

The CLI's desktop integration supports attended authentication. `op run` supplies
resolved secrets through child-process environment variables; same-user processes
remain a threat. `op inject` produces a secret-bearing output file, and `op read`
can output a value. None is an agent-visible diagnostic or a general isolation
mechanism. Avoid secret-bearing command arguments and resolved files in repositories.
[Desktop integration](https://www.1password.dev/cli/app-integration),
[environment delivery](https://www.1password.dev/cli/secrets-environment-variables),
[configuration injection](https://www.1password.dev/cli/secrets-config-files).

Machine grants are scoped to supported vaults/Environments rather than arbitrary
fields in a broad personal vault. Some built-in vaults are ineligible; scope changes
require replacement accounts. Confirm plan, permissions and current quotas before
relying on them. A narrow runtime access boundary may need a small dedicated vault
or Environment; approving that boundary is separate from reorganizing existing
accounts. If unavailable, use attended provisioning rather than widening access.
[Service-account constraints](https://www.1password.dev/service-accounts/get-started),
[rate limits](https://www.1password.dev/service-accounts/rate-limits).

Bootstrap is itself a credential. Record its owner, reachable secrets, storage,
rotation and recovery. Exclude it from application/tool environments unless the
application is deliberately the scoped resolver. A replacement route must work
without using the revoked bootstrap token to fetch its own replacement.
[Service-account management](https://www.1password.dev/service-accounts/manage-service-accounts).
Connect and Broker add their own bootstrap dependencies; Broker's current GitHub
setup includes an integration key, so describe its actual contract rather than
calling it universally secretless.
[Connect](https://www.1password.dev/connect/concepts),
[Broker setup](https://www.1password.dev/brokered-access).

## Shared lifecycle and runtime adapters

Extend the existing manifest when implementing; keep it metadata-only. Each logical
credential needs an owner, issuer, authorized consumers/operations, intended authority,
single lifecycle writer, delivery adapter, expiry/revocation policy, verification
probe, recovery route and last verified date. Distinguish machine bootstrap grants
from delivered app keys. Keep private vault coordinates in restricted configuration;
publish logical identifiers and operating contracts, never secret values.

For static keys, the proposed desired-value authority is one named 1Password record;
the issuing provider determines whether that key is valid. Runtime files/stores are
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
| OpenClaw supported static inputs | Native SecretRefs and supported provider integration; verify exact installed surfaces, precedence and reload behavior first. No manual SQLite edits. |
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

Current upstream OpenClaw documents an official CLI-backed 1Password integration.
Its reference resolution and auth operations must be verified against the installed
artifact. Preserve its supported owner-specific failure behavior; do not add a
silent fallback to older plaintext when a reference fails. Refreshing OAuth state
is outside read-only SecretRef resolution.
[Integration](https://docs.openclaw.ai/gateway/secrets/integration-examples),
[operations](https://docs.openclaw.ai/gateway/secrets/operations).

Keep native application account constraints explicit. In particular, the accepted
Vikunja shared-account visibility decision in [ADR-0007](../design/architecture/adr/0007-retire-vikunja-felix-bot.md)
must be checked before any identity split. Secret storage changes do not repair
object permissions or create per-agent API attribution.

## Rotation, recovery and availability

Use one recorded sequence: **issue → stage → deliver → activate → verify → revoke
old → retire residue**. Start with operator-controlled provider issuance and
custody updates; a read-only delivery account does not need write access merely
to automate distribution. Future automation needs a separately authorized writer.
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
revocation and restore rules. Do not assume a Connect cache guarantees offline
reboot or that an old key is safe after revocation. Avoid vault calls on hot request
paths when the supported consumer already caches an activated version.

Recovery must be available independently of the failed host/bootstrap grant.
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

1. **Metadata-only reconciliation:** verify deployed consumers/UIDs, actual tool
   provenance, reference support, writers, reload semantics and stale inventory
   entries. Confirm 1Password plan/access options without exporting vault contents.
2. **Disposable-credential pilot:** one low-impact consumer, attended CLI first;
   then test an isolated read-only service identity if the access boundary exists.
   Exercise wrong-identity refusal, same-user exposure, bootstrap replacement,
   reboot/source outage and a failed rotation. No real values enter agent context.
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
cannot fetch credentials or replace its loader; child tools do not inherit vault
bootstrap access; old writers cannot resurrect plaintext; every consumer uses the
new version; revoked credentials fail; recovery works independently; and upgrades
preserve references and audit cleanliness. A referenced config alone is insufficient.

The operator decisions are the acceptable host/agent trust boundary, which first
consumer to pilot, whether a sufficiently narrow 1Password machine grant is available,
and cold-start/outage requirements. Broader vault cleanup remains a separate issue.
No production migration or credential-value test was performed in this spike.
