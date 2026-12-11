---
title: Disposable credential pilot results
doc_type: research
status: draft
audience: agents_and_humans
last_updated: '2026-12-04'
---

# Disposable credential pilot results

Tracking: [#1132](https://github.com/kentonium3/kg-automation/issues/1132),
[PR #1180](https://github.com/kentonium3/kg-automation/pull/1180).
This records the approved synthetic pilot, not a production migration.
1Password remained human-only and was not accessed.

## Measured result

Five focused tests passed, including the two explicitly enabled native-crypto
tests. The test driver supplied synthetic input through a real pseudo-terminal;
no operator supplied a real credential. The local native tool was systemd 255
(`255.4-1ubuntu8.19`).

| Check | Result |
|---|---|
| Hidden input and refusal of non-terminal/unprefixed input | Passed; test value absent from terminal output. |
| Actual native encrypted storage and fresh-process decryption | Passed using `systemd-creds --with-key=host`, with a disposable namespace key. |
| Wrong name, wrong key and modified ciphertext | All refused. |
| Failed replacement | Previously verified artifact remained usable. |
| Persisted test files | No input plaintext found; files owner-only (0400 or 0600), private directories 0700. |
| Cleanup | Temporary state removed after success and an injected exception. |

The focused command was:

```sh
FELIX_RUN_NATIVE_PILOT=1 python3 -m unittest tests.security.test_credential_pilot -v
```

The native run required permission to create unprivileged namespaces outside the
execution sandbox. It used neither sudo nor host-root authority. The initial
sandbox probe was denied by its network-namespace restriction; the approved
unprivileged namespace run succeeded. Nothing was deployed to office2.

The default test invocation runs three terminal/cleanup tests and explicitly skips
the two native tests. A skipped native test is not evidence that encryption works.
Initial test failures caught native systemd's stricter 0400 key mode and an
alternate ciphertext created with the process's default mode; child umask 077 now
ensures private creation. No real credential or host key was involved.

## Repeating the demonstration

From an ordinary Linux terminal with bubblewrap, systemd-creds and unprivileged
user namespaces available:

```sh
python3 scripts/security/credential_pilot.py
```

Enter only a made-up value beginning `felix-pilot-only:`. The tool intentionally
deletes its test key and ciphertext on normal completion or handled exceptions.
Abrupt termination, including SIGTERM, SIGHUP or SIGKILL, can leave its private
`/tmp/felix-disposable-*` directory; the operator can remove that specific leftover
directory after confirming the pilot is no longer running. It contains only
synthetic test material. The tool is not a real credential installer
and must not be used to supply production credentials. A platform denying these
namespaces should fail rather than fall back to the real host store.

## Limits and next decision

This proves the bounded local mechanics: protected entry, native encryption,
integrity checks, replacement verification and cleanup. It does not prove service
delivery under a separate UID, actual reboot recovery, provider revocation,
protection from root/Docker authority, or durable recovery after losing a host key.
The invoking UID can access the disposable key; this is not an agent-isolation test.

The [live metadata inventory](felix-credential-metadata-inventory.md) confirms
protected paths that Codex cannot inspect. A sanitized owner/operator metadata
export is still needed before choosing a production consumer and delivery recipe.
Do not grant broader credential access merely to fill those inventory gaps.

Keep the #1132 production hold. The next production proposal must specify the
consumer identity, operator-only host setup, supported delivery/reload contract,
rotation owner and recovery method. Provisioning, consumers, rotation, verification
and rollback must move together. No 1Password integration is part of that work.
