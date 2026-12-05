---
title: Anthropic production metadata preflight
doc_type: runbook
status: draft
audience: agents_and_humans
last_updated: '2026-12-05'
---

# Anthropic production metadata preflight

Tracking: [#1132](https://github.com/kentonium3/kg-automation/issues/1132),
[PR #1180](https://github.com/kentonium3/kg-automation/pull/1180).

The operator approved Anthropic first, the current runtime identity for the initial
release, hidden input, encrypted local storage, manual recovery from human-only
1Password custody, and a short maintenance window. This step collects metadata
needed to prepare the production implementation. It does not activate it.

The operator completed this step and returned the UID-1001 report on December 5.
See the [owner-run findings](felix-credential-metadata-inventory.md#owner-run-follow-up--december-5).
The instructions below remain for reproducibility; no repeat collection is requested.

## Targeted auth-location check — December 5

The returned report confirms both auth stores exist. The release selects the
authority through the nonsecret `auth.sharedStore` machine-state marker; file
presence cannot establish it. This follow-up checks only that marker and two
public installed-file hashes. It does not query credential rows, invoke OpenClaw,
resolve providers, access 1Password, start services or change credential/config rows.

Unlike the completed stat-only check, this opens SQLite to select one metadata
row. Read-only SQLite can use WAL/shared-memory sidecars; this is not a promise
of zero filesystem effects. It deliberately avoids `immutable=1`, which could
ignore current WAL data. Errors and unexpected markers remain `unverified` and
block migration. The gateway caches its selection until restart; this result
describes disk state rather than its current process cache.

From your own terminal, connect with `ssh office2-kgale`, then run:

```sh
bash <<'SCRIPT'
set -euo pipefail
umask 077
metadata_dir="$(mktemp -d /tmp/felix-anthropic-auth.XXXXXX)"
curl --fail --silent --show-error --location --proto '=https' \
  'https://raw.githubusercontent.com/kentonium3/kg-automation/1be41cd9e18cbd7b2e71edebd617a722fa377cee/scripts/security/anthropic_auth_preflight.py' \
  --output "$metadata_dir/collector.py"
printf '%s  %s\n' 'd0dc5bae99d9c461b2bde3a1c70986313759efd582d5d87d1a371eebec6f64c0' "$metadata_dir/collector.py" \
  | sha256sum --check --status
sudo -u claude /usr/bin/env -i PATH=/usr/bin:/bin \
  /usr/bin/python3 -I - --collect \
  < "$metadata_dir/collector.py" > "$metadata_dir/report.json"
cat "$metadata_dir/report.json"
SCRIPT
```

Return the JSON, or the error if the block fails. If you know, also confirm whether
the gateway uses the standard local OpenClaw install and `.openclaw` state directory,
and whether the habits judgment helper is enabled. Say unknown rather than guessing;
do not paste unit files, command lines, environment values or config contents.

Six fixture tests passed and independent review approved the exact script and
tests. It has not been run by an agent against a live database or as the service
owner. Public-file hash matches establish only limited installed-file equivalence,
not live-process binding or a complete-package integrity audit. No API key is needed.

## Completed metadata-only check

From your own terminal, connect with `ssh office2-kgale`, then run the block below.
Your standing policy reserves the human account and privileged identity changes
for you; Codex must not run this step or borrow the service owner's account.

The script is pinned to reviewed commit
`bc1501a8d6e54d191597699021d599535a96a755` and verified before execution. The
operator shell opens the private script and report; neither needs public file
permissions. Python isolated mode excludes user-site and current-directory imports.
sudo may request your password in your own terminal. No API credential is requested.

```sh
bash <<'SCRIPT'
set -euo pipefail
umask 077
metadata_dir="$(mktemp -d /tmp/felix-anthropic-metadata.XXXXXX)"
curl --fail --silent --show-error --location --proto '=https' \
  'https://raw.githubusercontent.com/kentonium3/kg-automation/bc1501a8d6e54d191597699021d599535a96a755/scripts/security/anthropic_metadata.py' \
  --output "$metadata_dir/collector.py"
printf '%s  %s\n' '9d712b7a8e74998773346b4c33fce22f8c7576767d0ea1f7c22f431d0c551f80' "$metadata_dir/collector.py" \
  | sha256sum --check --status
sudo -u claude /usr/bin/env -i PATH=/usr/bin:/bin \
  /usr/bin/python3 -I - --collect \
  < "$metadata_dir/collector.py" > "$metadata_dir/report.json"
cat "$metadata_dir/report.json"
SCRIPT
```

Return the JSON output in this chat. If a command fails, return the error; do not
change permissions, run OpenClaw audit/doctor commands, or supply any API key to
complete this step. The private temporary directory retains the script/report for
inspection; it can be removed after the report has been reviewed.

## What this collects

- Fixed-path presence, file type, owner IDs, permission mode and collector access.
  Credential/config/auth files receive metadata checks only, never content reads.
- Finite, allowlisted state properties for the gateway and candidate helper units.
  No unit command lines, environment values, status text or raw diagnostics.
- Bounded selected fields from installed `openclaw` package manifests discovered
  through fixed executable candidates. No OpenClaw command is executed. Declared
  package provenance does not establish the live gateway's executable or source SHA.

The collector does not read credential values, auth schemas, process arguments or
environments, cron/config contents, or 1Password. It invokes no provider resolver,
network request, service action, credential-encryption command or host setup.

## Verification and remaining gate

Eight focused tests passed, including wrong-identity refusal, credential-file
content avoidance, denied-versus-absent distinction, package read/output limits,
and service-property filtering. Independent review approved the final script and
tests and the operator recipe. The operator performed the service-owner collection;
no agent execution as the service owner has occurred.

Review the report before selecting the exact production delivery/reload mechanism.
Presence alone does not prove active consumption; the complete consumer set,
supported reference interfaces, auth schema and runtime-to-package binding can
still require targeted owner confirmation. Keep unknowns explicit. Real credential
entry and privileged host setup remain later operator actions, after a reviewed
implementation and service-level synthetic test.
