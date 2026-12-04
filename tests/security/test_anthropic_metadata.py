"""Collector privacy contract, exercised entirely against fixtures and mocks."""
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/security/anthropic_metadata.py"
spec = importlib.util.spec_from_file_location("anthropic_metadata", SCRIPT)
collector = importlib.util.module_from_spec(spec)
spec.loader.exec_module(collector)


class MetadataTests(unittest.TestCase):
    def test_recorded_consolidated_auth_path(self):
        self.assertEqual(collector.PATHS["consolidated_auth_store"], Path("/home/claude/.openclaw/state/openclaw.sqlite"))

    def test_wrong_identity_refused_before_collection(self):
        output = io.StringIO()
        with patch("sys.argv", [str(SCRIPT), "--collect"]), patch.object(collector.pwd, "getpwuid") as owner, patch.object(collector, "collect", side_effect=AssertionError("collection attempted")), patch("sys.stdout", output):
            owner.return_value.pw_name = "codex"
            self.assertEqual(collector.main(), 1)
        self.assertEqual(json.loads(output.getvalue()), {"status": "refused", "reason": "claude_service_owner_required"})

    def test_metadata_never_opens_secret_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "secret"
            path.write_text("DO-NOT-READ")
            path.chmod(0o600)
            with patch("builtins.open", side_effect=AssertionError("content read")), patch.object(Path, "open", side_effect=AssertionError("content read")):
                result = collector.path_metadata(path)
            self.assertEqual(result["status"], "present")
            self.assertEqual(result["mode"], "0600")
            self.assertNotIn("DO-NOT-READ", json.dumps(result))

    def test_denied_and_absent_are_distinct(self):
        with patch.object(Path, "lstat", side_effect=PermissionError("PRIVATE-ERROR")):
            self.assertEqual(collector.path_metadata(Path("/unused")), {"status": "denied"})
        with patch.object(Path, "lstat", side_effect=FileNotFoundError()):
            self.assertEqual(collector.path_metadata(Path("/unused")), {"status": "absent"})

    def test_systemctl_allowlist_and_no_raw_output(self):
        completed = subprocess.CompletedProcess([], 0, "LoadState=loaded\nActiveState=active\nSubState=running\nCanReload=no\nEnvironment=LEAK\n", "PRIVATE-ERROR")
        with patch.object(collector.subprocess, "run", return_value=completed) as run:
            result = collector.unit_metadata("openclaw-gateway.service", 1001)
        self.assertEqual(result["active"], "active")
        self.assertNotIn("LEAK", json.dumps(result))
        command = run.call_args.args[0]
        self.assertEqual(command[:3], ["/usr/bin/systemctl", "--user", "show"])
        self.assertNotIn("Environment", command)
        self.assertEqual(run.call_args.kwargs["env"], {"PATH": "/usr/bin:/bin", "XDG_RUNTIME_DIR": "/run/user/1001"})

    def test_unknown_service_value_is_not_exported(self):
        completed = subprocess.CompletedProcess([], 0, "ActiveState=PRIVATE-VALUE\n", "")
        with patch.object(collector.subprocess, "run", return_value=completed):
            self.assertNotIn("PRIVATE-VALUE", json.dumps(collector.unit_metadata("openclaw-gateway.service", 1001)))

    def test_package_selected_metadata_only_without_cli_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            package = Path(directory) / "openclaw"
            package.mkdir()
            (package / "entry.mjs").touch()
            (package / "package.json").write_text(json.dumps({"name": "openclaw", "version": "2026.6.1", "gitHead": "a" * 40, "scripts": {"postinstall": "PRIVATE-VALUE"}}))
            with patch.object(collector.subprocess, "run", side_effect=AssertionError("CLI executed")):
                result = collector.package_metadata(package / "entry.mjs")
            self.assertEqual(result["version"], "2026.6.1")
            self.assertEqual(result["declared_git_head"], "a" * 40)
            self.assertNotIn("PRIVATE-VALUE", json.dumps(result))

    def test_package_symlink_refused_and_invalid_version_omitted(self):
        with tempfile.TemporaryDirectory() as directory:
            package = Path(directory) / "openclaw"
            package.mkdir()
            (package / "entry.mjs").touch()
            (package / "actual").write_text('{"name":"openclaw","version":"PRIVATE VALUE"}')
            (package / "package.json").symlink_to(package / "actual")
            self.assertEqual(collector.package_metadata(package / "entry.mjs")["status"], "unverified")


if __name__ == "__main__":
    unittest.main()
