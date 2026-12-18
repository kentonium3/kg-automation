#!/usr/bin/env python3
"""Disposable-only proof of native encrypted storage; never a provisioning tool.

Run interactively and enter a synthetic value beginning ``felix-pilot-only:``.
No production paths, keys, service operations, or 1Password integration exist here.
"""
from __future__ import annotations

import base64
import getpass
import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
import warnings

PREFIX = b"felix-pilot-only:"
NAME = "felix-disposable-key"
CHECKS = (
    "native_roundtrip", "fresh_process_read", "wrong_name_refused",
    "wrong_key_refused", "corruption_refused", "failed_replacement_preserved",
)


class PilotError(Exception):
    """Only fixed status identifiers may cross the output boundary."""


def _child_limits():
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
    resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


class DisposableStore:
    def __enter__(self):
        self._temporary = tempfile.TemporaryDirectory(prefix="felix-disposable-", dir="/tmp")
        self.root = Path(self._temporary.name)
        for name in ("key", "other-key", "work"):
            (self.root / name).mkdir(mode=0o700)
        machine_id = self.root / "machine-id"
        machine_id.touch(mode=0o600)
        machine_id.write_text(os.urandom(16).hex() + "\n")
        return self

    def __exit__(self, *exc):
        self._temporary.cleanup()

    def _call(self, operation, filename, *, value=None, name=NAME, other_key=False):
        # All writable mounts belong to this disposable directory. Never bind '/'.
        command = [
            "/usr/bin/bwrap", "--unshare-user", "--uid", "0", "--gid", "0",
            "--unshare-pid", "--unshare-net", "--unshare-ipc", "--unshare-uts",
            "--new-session", "--die-with-parent", "--clearenv",
            "--setenv", "PATH", "/usr/bin", "--ro-bind", "/usr", "/usr",
            "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
            "--symlink", "usr/lib64", "/lib64", "--proc", "/proc", "--dev", "/dev",
            "--tmpfs", "/tmp", "--dir", "/run", "--dir", "/etc",
            "--ro-bind", str(self.root / "machine-id"), "/etc/machine-id",
            "--dir", "/var", "--dir", "/var/lib",
            "--bind", str(self.root / ("other-key" if other_key else "key")), "/var/lib/systemd",
            "--bind", str(self.root / "work"), "/work", "--chdir", "/work",
            "/usr/bin/systemd-creds", "--with-key=host", f"--name={name}",
            operation,
        ]
        if operation == "encrypt":
            command += ["-", f"/work/{filename}"]
        else:
            command += [f"/work/{filename}", "-"]
        # Capture even native error output: it must never leak test data to logs.
        try:
            result = subprocess.run(command, input=value, capture_output=True,
                                    env={}, close_fds=True, timeout=15,
                                    preexec_fn=_child_limits)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise PilotError("native_tool_unavailable") from error
        return result

    def _read(self, filename, **options):
        result = self._call("decrypt", filename, **options)
        if result.returncode:
            raise PilotError("native_decrypt_failed")
        return result.stdout

    def replace(self, value, *, encrypt_name=NAME):
        candidate = self.root / "work/candidate.cred"
        try:
            result = self._call("encrypt", candidate.name, value=value, name=encrypt_name)
            if result.returncode:
                raise PilotError("native_encrypt_failed")
            candidate.chmod(0o600)
            if self._read(candidate.name) != value:
                raise PilotError("verification_failed")
            candidate.replace(self.root / "work/credential.cred")
        finally:
            candidate.unlink(missing_ok=True)

    def exercise(self, value):
        if not value.startswith(PREFIX) or len(value) > 4096:
            raise PilotError("disposable_prefix_required")
        self.replace(value)
        if self._read("credential.cred") != value:
            raise PilotError("roundtrip_failed")
        # Every decrypt invocation above and here is a newly spawned native process.
        if self._read("credential.cred") != value:
            raise PilotError("fresh_process_failed")
        if self._call("decrypt", "credential.cred", name="wrong-name").returncode == 0:
            raise PilotError("wrong_name_accepted")
        result = self._call("encrypt", "other.cred", value=PREFIX + b"other", other_key=True)
        if result.returncode:
            raise PilotError("alternate_key_setup_failed")
        if self._call("decrypt", "credential.cred", other_key=True).returncode == 0:
            raise PilotError("wrong_key_accepted")
        artifact = self.root / "work/credential.cred"
        binary = bytearray(base64.b64decode(artifact.read_bytes()))
        binary[-1] ^= 1
        corrupt = self.root / "work/corrupt.cred"
        corrupt.touch(mode=0o600)
        corrupt.write_bytes(base64.b64encode(binary))
        if self._call("decrypt", corrupt.name).returncode == 0:
            raise PilotError("corruption_accepted")
        before = artifact.read_bytes()
        try:
            self.replace(PREFIX + b"replacement", encrypt_name="wrong-name")
        except PilotError:
            pass
        else:
            raise PilotError("invalid_replacement_accepted")
        if artifact.read_bytes() != before or self._read(artifact.name) != value:
            raise PilotError("previous_artifact_lost")
        for path in self.root.rglob("*"):
            if path.is_file() and value in path.read_bytes():
                raise PilotError("plaintext_persisted")
        return CHECKS


def main():
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        print("FAIL: terminal_required", file=sys.stderr)
        return 1
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            value = getpass.getpass("Disposable value: ").encode()
        if not value.startswith(PREFIX) or len(value) > 4096:
            raise PilotError("disposable_prefix_required")
        with DisposableStore() as store:
            checks = store.exercise(value)
        for check in checks + ("disposable_cleanup",):
            print(f"PASS: {check}")
        return 0
    except (PilotError, getpass.GetPassWarning) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("FAIL: input_cancelled", file=sys.stderr)
        return 1
    except OSError:
        print("FAIL: disposable_storage_failed", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
