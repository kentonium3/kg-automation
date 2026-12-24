"""Bounded public-artifact and non-secret auth-location preflight fixtures."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/security/anthropic_auth_preflight.py"
spec = importlib.util.spec_from_file_location("anthropic_auth_preflight", SCRIPT)
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)


class PreflightTests(unittest.TestCase):
    def fixture(self, directory, rows=()):
        path = Path(directory) / "state.sqlite"
        with contextlib.closing(sqlite3.connect(path)) as connection:
            connection.execute("CREATE TABLE config_machine_state (state_key TEXT, value_json TEXT)")
            connection.execute("CREATE TABLE credentials (value TEXT)")
            connection.execute("INSERT INTO credentials VALUES ('NEVER-SELECT-OR-PRINT')")
            connection.executemany("INSERT INTO config_machine_state VALUES ('auth.sharedStore', ?)", [(row,) for row in rows])
            connection.commit()
        return path

    def test_exact_marker_and_absence(self):
        for rows, expected in (([], "legacy-main"), (['{"location":"legacy-main"}'], "legacy-main"), (['{"location":"state-db"}'], "state-db")):
            with self.subTest(rows=rows), tempfile.TemporaryDirectory() as directory:
                self.assertEqual(preflight.auth_location(self.fixture(directory, rows)), expected)

    def test_invalid_duplicate_oversize_and_query_error_fail_closed(self):
        cases = ['not-json', '{"location":"other"}', '{"location":"state-db","extra":true}', '{"location":"state-db","location":"legacy-main"}', '["state-db"]', 'x' * 8192]
        for row in cases:
            with self.subTest(row=row[:30]), tempfile.TemporaryDirectory() as directory:
                self.assertEqual(preflight.auth_location(self.fixture(directory, [row])), "unverified")
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(preflight.auth_location(self.fixture(directory, ['{"location":"state-db"}'] * 2)), "unverified")
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "absent.sqlite"
            self.assertEqual(preflight.auth_location(missing), "unverified")
            self.assertFalse(missing.exists())
            missing.touch()
            self.assertEqual(preflight.auth_location(missing), "unverified")

    def test_only_marker_query_not_credential_table(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.fixture(directory, ['{"location":"state-db"}'])
            original, queries = sqlite3.connect, []
            def traced(*args, **kwargs):
                connection = original(*args, **kwargs)
                connection.set_trace_callback(queries.append)
                return connection
            with patch.object(preflight.sqlite3, "connect", side_effect=traced):
                result = preflight.auth_location(path)
        self.assertEqual(result, "state-db")
        selects = [query for query in queries if query.upper().startswith("SELECT")]
        self.assertEqual(len(selects), 1)
        self.assertIn("WHERE state_key = 'auth.sharedStore' LIMIT 2", selects[0])
        self.assertNotIn("credentials", " ".join(queries))

    def test_public_hash_is_bounded_regular_file_only(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "public-file"
            path.write_bytes(b"synthetic-public-artifact")
            import hashlib
            expected = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(preflight.artifact_match(path, expected), "match")
            self.assertEqual(preflight.artifact_match(path, "0" * 64), "unverified")
            link = Path(directory) / "link"
            link.symlink_to(path)
            self.assertEqual(preflight.artifact_match(link, expected), "unverified")
            self.assertEqual(preflight.artifact_match(path, expected, maximum=4), "unverified")

    def test_discovery_uses_fixed_entry_without_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            package = Path(directory) / "openclaw"
            package.mkdir()
            entry = package / "openclaw.mjs"
            entry.touch()
            link = Path(directory) / "entry"
            link.symlink_to(entry)
            self.assertEqual(preflight.package_root(link), package)

    def test_wrong_identity_refused_before_any_collection(self):
        output = io.StringIO()
        with patch("sys.argv", [str(SCRIPT), "--collect"]), patch.object(preflight.pwd, "getpwuid") as owner, patch.object(preflight, "collect", side_effect=AssertionError("collection attempted")), contextlib.redirect_stdout(output):
            owner.return_value.pw_name = "codex"
            self.assertEqual(preflight.main(), 1)
        self.assertEqual(json.loads(output.getvalue())["reason"], "claude_service_owner_required")


if __name__ == "__main__":
    unittest.main()
