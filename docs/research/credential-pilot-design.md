---
title: Disposable credential pilot design
doc_type: design
status: draft
audience: agents_and_humans
last_updated: '2026-12-04'
---

# Disposable credential pilot design

The operator approved inventory and a disposable pilot for [#1132](https://github.com/kentonium3/kg-automation/issues/1132),
using hidden terminal input and protected encrypted local storage. 1Password remains
human-only. Production migration and host-level changes remain outside this pilot.

Vehicle: bounded kitty-light proof of concept, with focused regression tests and
independent review. This is not a production credential-provisioning tool.

## Boundary and chosen mechanism

Use the installed `/usr/bin/systemd-creds`, explicitly selecting host-key encryption.
Do not use a null key, TPM access, a custom cipher, real credential files, or the
host's `/var/lib/systemd/credential.secret`. The installed tool lacks user-scoped
encryption. Its normal host-key operation can initialize a privileged system key,
so it must not run against the real host store.

Run the tool in an unprivileged bubblewrap user/mount/network namespace. The host's
credential directories, home directories and service data are not mounted. Mount
only read-only system binaries/libraries, a synthetic machine ID, and private
disposable working/key directories. Namespace UID 0 maps to the invoking ordinary
user; no sudo, real root identity or production service is involved. Clear inherited
environment variables. Use a new PID namespace with a fresh proc mount, a new
session, and parent-death termination; inherit only deliberate standard streams.
Encryption may create only the disposable namespace's key.

Accept only an explicitly disposable, prefixed test value through a real terminal
with echo disabled. Refuse non-terminal fallback and real-looking unprefixed input.
Never take the value through command arguments, environment variables or a plaintext
input file. Decryption output is consumed privately by the test verifier, never
printed or retained as a plaintext file. Report fixed status/case names only.

The scope is one transient directory under `/tmp`, mode 0700, with sensitive test
artifacts owner-only (0600, or systemd's stricter 0400 key mode). Remove it on
normal completion or handled exceptions. Abrupt process termination (including
SIGTERM, SIGHUP or SIGKILL) can leave the disposable directory for operator
cleanup; the pilot accepts synthetic values only. No persistent service, port,
network, timer, production credential, account, configuration or host-key change.

Pre-run sandbox record: local machine only, an isolated network namespace with
no ports or network traffic, private temporary work/key directories, no images.
Bound input to 4 KiB and each native subprocess to 15 seconds; apply a 256 MiB
address-space ceiling and 10-second CPU ceiling to child commands. Teardown is
the harness's `TemporaryDirectory` context cleanup on normal and exception paths;
no service or image teardown is needed. This is not an office2 deployment.

## Focused acceptance checks

- Hidden terminal entry does not echo the disposable value; non-terminal entry fails.
- Actual systemd encryption/decryption round-trips the value, while persisted files
  and public output contain no plaintext value.
- Fresh-process reads use the same encrypted artifact successfully.
- Wrong credential name, wrong disposable host key and corrupted ciphertext fail.
- A failed replacement leaves the previously verified artifact usable.
- Cleanup removes the disposable key, ciphertext and staging data on handled
  exception paths too; abrupt process termination is outside this check.

Use synthetic inputs only. These checks do not certify distinct service-UID
isolation, real reboot behavior, provider revocation, or production service-manager
delivery. Same-UID access to the test key is expected and must not be described as
agent isolation. Those boundaries need a later operator-controlled service pilot.

## Inventory and industry guidance

Collect live metadata as `office2-codex`: ownership/modes, accessible path presence,
service identity/cgroup and installed tool capabilities. Never read actual auth
stores, environment files, process arguments/environments or 1Password. Report
permission-denied paths as unverified rather than missing; retain uncertainty about
native providers and undocumented consumers.

The direction follows [OWASP lifecycle and least-privilege guidance](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html)
and the native [systemd credential facilities](https://www.freedesktop.org/software/systemd/man/latest/systemd-creds.html).
Manual provisioning is an operator-control trade-off, with rotation/recovery work
still required. Encryption alone cannot protect a credential from authorized
consuming code or host administration authority.
