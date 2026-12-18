"""Bounded tests: terminal safety and the real disposable native-crypto exercise."""
import importlib.util
import os
from pathlib import Path
import pty
import select
import signal
import sys
import time
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/security/credential_pilot.py"
spec = importlib.util.spec_from_file_location("credential_pilot", SCRIPT)
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)


def terminal_run(value):
    child, terminal = pty.fork()
    if child == 0:
        os.execl(sys.executable, sys.executable, str(SCRIPT))
    output, status, sent = b"", None, False
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if select.select([terminal], [], [], 0.05)[0]:
                try:
                    output += os.read(terminal, 4096)
                except OSError:
                    pass
            if not sent and b"Disposable value: " in output:
                os.write(terminal, value + b"\n")
                sent = True
            ended, observed = os.waitpid(child, os.WNOHANG)
            if ended:
                status = observed
                break
        if status is None:
            raise AssertionError("terminal child exceeded timeout")
        return os.waitstatus_to_exitcode(status), output
    finally:
        if status is None:
            os.kill(child, signal.SIGKILL)
            os.waitpid(child, 0)
        os.close(terminal)


class TerminalTests(unittest.TestCase):
    def test_nonterminal_refused(self):
        import subprocess
        result = subprocess.run([sys.executable, str(SCRIPT)], input=b"felix-pilot-only:discard\n", capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(b"discard", result.stdout + result.stderr)

    def test_real_terminal_input_is_hidden_and_unprefixed_value_refused(self):
        status, output = terminal_run(b"never-echo-this-value")
        self.assertNotEqual(status, 0)
        self.assertNotIn(b"never-echo-this-value", output)
        self.assertIn(b"disposable_prefix_required", output)

    def test_cleanup_on_failure(self):
        location = None
        with self.assertRaises(RuntimeError):
            with pilot.DisposableStore() as store:
                location = store.root
                raise RuntimeError("synthetic")
        self.assertFalse(location.exists())


@unittest.skipUnless(os.environ.get("FELIX_RUN_NATIVE_PILOT") == "1", "explicit native namespace pilot required")
class NativePilotTests(unittest.TestCase):
    def test_complete_native_pilot_via_hidden_terminal(self):
        value = b"felix-pilot-only:synthetic-terminal-entry"
        status, output = terminal_run(value)
        self.assertEqual(status, 0, output)
        self.assertNotIn(value, output)
        for check in pilot.CHECKS + ("disposable_cleanup",):
            self.assertIn(f"PASS: {check}".encode(), output)

    def test_native_crypto_failure_checks_and_cleanup(self):
        value = b"felix-pilot-only:synthetic-not-a-real-credential"
        with pilot.DisposableStore() as store:
            location = store.root
            checks = store.exercise(value)
            self.assertEqual(checks, pilot.CHECKS)
            for path in location.rglob("*"):
                if path.is_file():
                    self.assertNotIn(value, path.read_bytes())
                    self.assertIn(path.stat().st_mode & 0o777, (0o400, 0o600))
        self.assertFalse(location.exists())


if __name__ == "__main__":
    unittest.main()
