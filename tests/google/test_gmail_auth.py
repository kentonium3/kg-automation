"""Unit tests for ``scripts.google.gmail_auth`` (mission gmail-helper WP01).

CI-safe: fake ``google.*`` modules are injected into ``sys.modules`` (same
approach as ``test_calendar_auth``). Only ``tmp_path`` fakes are used; no real
credential is read and nothing touches the network.
"""
from __future__ import annotations

import importlib
import json
import logging
import os
import stat
import sys
import traceback
import types
from pathlib import Path

import pytest

MARKER = "SECRET-MARKER-7f3a"
GMAIL = "https://www.googleapis.com/auth/gmail.modify"


class _RefreshError(Exception):
    pass


class _TransportError(Exception):
    pass


class _FakeRequest:
    pass


class _FakeCredentials:
    """Builds itself from the token JSON file so tests control state via file."""

    refresh_exc: Exception | None = None
    refresh_calls = 0

    def __init__(self, data: dict) -> None:
        self._data = data
        self.valid = bool(data.get("valid"))
        self.expired = bool(data.get("expired"))
        self.refresh_token = data.get("refresh_token")

    def refresh(self, request: object) -> None:
        type(self).refresh_calls += 1
        if type(self).refresh_exc is not None:
            raise type(self).refresh_exc
        self.valid, self.expired = True, False
        self._data["valid"], self._data["expired"] = True, False

    def to_json(self) -> str:
        return json.dumps(self._data)

    @classmethod
    def from_authorized_user_file(cls, filename, scopes=None):
        return cls(json.loads(Path(filename).read_text()))


def _install_fake_google(monkeypatch: pytest.MonkeyPatch) -> None:
    mods = {
        "google": types.ModuleType("google"),
        "google.oauth2": types.ModuleType("google.oauth2"),
        "google.oauth2.credentials": types.ModuleType("google.oauth2.credentials"),
        "google.auth": types.ModuleType("google.auth"),
        "google.auth.transport": types.ModuleType("google.auth.transport"),
        "google.auth.transport.requests": types.ModuleType("google.auth.transport.requests"),
    }
    mods["google.oauth2.credentials"].Credentials = _FakeCredentials
    mods["google.auth.transport.requests"].Request = _FakeRequest
    for name, mod in mods.items():
        monkeypatch.setitem(sys.modules, name, mod)


@pytest.fixture()
def ga(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    _install_fake_google(monkeypatch)
    monkeypatch.setenv("FELIX_GOOGLE_DIR", str(tmp_path))
    _FakeCredentials.refresh_exc = None
    _FakeCredentials.refresh_calls = 0
    module = importlib.import_module("scripts.google.gmail_auth")
    return importlib.reload(module)


def _seed(ga, tmp_path: Path, **overrides) -> Path:
    data = {
        "valid": True,
        "expired": False,
        "refresh_token": f"rt-{MARKER}",
        "scopes": [GMAIL],
    }
    data.update(overrides)
    tok = tmp_path / "personal" / "gmail-token.json"
    tok.parent.mkdir(parents=True, exist_ok=True)
    tok.write_text(json.dumps(data))
    return tok


def _expired(ga, tmp_path, **kw) -> Path:
    return _seed(ga, tmp_path, valid=False, expired=True, **kw)


# --- T001: allowlist, paths, errors ---------------------------------------


def test_allowlist_is_exactly_personal(ga):
    assert ga.ALLOWED_ACCOUNTS == frozenset({"personal"})
    assert ga.check_account("personal") == "personal"


def _install_fs_spy(monkeypatch, ga) -> list[str]:
    """Record any filesystem access or base-path construction."""
    calls: list[str] = []

    def wrap(owner, name):
        orig = getattr(owner, name)

        def spy(*a, **k):
            calls.append(name)
            return orig(*a, **k)

        monkeypatch.setattr(owner, name, spy)

    for name in ("stat", "exists", "is_dir", "iterdir", "read_text", "open", "mkdir"):
        wrap(Path, name)
    for name in ("open", "stat", "listdir", "scandir", "replace"):
        wrap(os, name)
    wrap(ga, "_google_dir")
    return calls


def test_fs_spy_positive_control(ga, tmp_path, monkeypatch):
    """The spy must detect access when an allowed account is processed."""
    _seed(ga, tmp_path)
    calls = _install_fs_spy(monkeypatch, ga)
    ga.load_credentials("personal")
    assert calls, "spy failed to detect filesystem access / path construction"
    calls.clear()
    ga.credential_dir("personal")
    assert calls == ["_google_dir"]


@pytest.mark.parametrize(
    "bad", ["intentional", "spec-kitty", "pointerhealth", "Personal", "personal ", ""]
)
def test_other_accounts_refused_before_any_file_access(ga, tmp_path, monkeypatch, bad):
    calls = _install_fs_spy(monkeypatch, ga)
    with pytest.raises(ga.GmailUsageError) as ei:
        ga.load_credentials(bad)
    assert ei.value.exit_code == 2
    assert ei.value.code == "account_not_allowed"
    for fn in (ga.credential_dir, ga.token_path, ga.client_secret_path, ga.expected_address):
        with pytest.raises(ga.GmailUsageError):
            fn(bad)
    assert calls == []  # no listing, reading, stat, or base-path construction


def test_token_filename_and_client_secret_shared(ga, tmp_path):
    assert ga.token_path() == tmp_path / "personal" / "gmail-token.json"
    assert ga.client_secret_path() == tmp_path / "personal" / "client_secret.json"


def test_error_exit_codes(ga):
    assert ga.GmailUsageError.exit_code == 2
    assert ga.GmailAuthError.exit_code == 3
    assert ga.GmailOperationalError.exit_code == 1
    assert ga.GmailDependencyError.exit_code == 1


def _spy_reads(monkeypatch) -> list[str]:
    """Record every path opened/read through Path, os.open or builtins.open."""
    import builtins

    reads: list[str] = []
    orig_read_text, orig_path_open = Path.read_text, Path.open
    orig_os_open, orig_open = os.open, builtins.open

    monkeypatch.setattr(
        Path, "read_text", lambda self, *a, **k: (reads.append(str(self)), orig_read_text(self, *a, **k))[1]
    )
    monkeypatch.setattr(
        Path, "open", lambda self, *a, **k: (reads.append(str(self)), orig_path_open(self, *a, **k))[1]
    )
    monkeypatch.setattr(
        os, "open", lambda p, *a, **k: (reads.append(str(p)), orig_os_open(p, *a, **k))[1]
    )
    monkeypatch.setattr(
        builtins, "open", lambda p, *a, **k: (reads.append(str(p)), orig_open(p, *a, **k))[1]
    )
    return reads


def _touches_calendar_token(reads: list[str]) -> bool:
    return any(Path(r).name == "token.json" for r in reads)


def test_calendar_token_never_read_or_written(ga, tmp_path, monkeypatch):
    cal = tmp_path / "personal" / "token.json"
    cal.parent.mkdir(parents=True)
    cal.write_text("CAL-ORIGINAL")
    _expired(ga, tmp_path)
    reads = _spy_reads(monkeypatch)
    ga.load_credentials()
    assert reads, "spy saw no reads at all"
    assert not _touches_calendar_token(reads)
    assert cal.read_text() == "CAL-ORIGINAL"


def test_calendar_token_spy_positive_control(ga, tmp_path, monkeypatch):
    """A load that also reads calendar's token.json must be detected."""
    cal = tmp_path / "personal" / "token.json"
    cal.parent.mkdir(parents=True)
    cal.write_text("CAL-ORIGINAL")
    _seed(ga, tmp_path)
    reads = _spy_reads(monkeypatch)
    real = ga.load_credentials

    def guilty(*a, **k):
        ga.credential_dir().joinpath("token.json").read_text()
        return real(*a, **k)

    guilty()
    assert _touches_calendar_token(reads)


def test_missing_gmail_token_does_not_fall_back_to_calendar(ga, tmp_path):
    cal = tmp_path / "personal" / "token.json"
    cal.parent.mkdir(parents=True)
    cal.write_text("CAL-ORIGINAL")
    with pytest.raises(ga.GmailAuthError) as ei:
        ga.load_credentials()
    assert ei.value.code == "token_missing"


# --- T002: load / refresh --------------------------------------------------


def test_missing_token(ga):
    with pytest.raises(ga.GmailAuthError) as ei:
        ga.load_credentials()
    assert (ei.value.code, ei.value.exit_code) == ("token_missing", 3)


def test_valid_token_no_refresh_no_write(ga, tmp_path):
    tok = _seed(ga, tmp_path)
    before = tok.stat().st_mtime_ns
    ga.load_credentials()
    assert _FakeCredentials.refresh_calls == 0
    assert tok.stat().st_mtime_ns == before
    assert not list(tok.parent.glob("*.tmp"))


def test_expired_refreshes_once_and_writes_0600(ga, tmp_path):
    tok = _expired(ga, tmp_path)
    tok.chmod(0o644)
    creds = ga.load_credentials()
    assert creds.valid
    assert _FakeCredentials.refresh_calls == 1
    assert stat.S_IMODE(tok.stat().st_mode) == 0o600
    assert json.loads(tok.read_text())["valid"] is True
    assert not list(tok.parent.glob("*.tmp"))


def test_other_process_refreshed_while_waiting_on_lock(ga, tmp_path, monkeypatch):
    tok = _expired(ga, tmp_path)
    real = ga._acquire_lock

    def acquire_then_other_process_refreshes(path):
        fd = real(path)
        _seed(ga, tmp_path)  # another process wrote a fresh token
        return fd

    monkeypatch.setattr(ga, "_acquire_lock", acquire_then_other_process_refreshes)
    creds = ga.load_credentials()
    assert creds.valid
    assert _FakeCredentials.refresh_calls == 0


def test_lock_timeout_is_operational(ga, tmp_path, monkeypatch):
    import fcntl

    _expired(ga, tmp_path)
    monkeypatch.setattr(ga, "_LOCK_WAIT_SECONDS", 0.0)
    holder = open(tmp_path / "personal" / "gmail-token.json.lock", "w")
    fcntl.flock(holder, fcntl.LOCK_EX)
    try:
        with pytest.raises(ga.GmailOperationalError) as ei:
            ga.load_credentials()
    finally:
        holder.close()
    assert (ei.value.code, ei.value.exit_code) == ("token_lock_timeout", 1)


def test_expired_without_refresh_token_is_auth_dead(ga, tmp_path):
    _expired(ga, tmp_path, refresh_token=None)
    with pytest.raises(ga.GmailAuthError):
        ga.load_credentials()


def test_unreadable_token_is_auth_error(ga, tmp_path):
    tok = _seed(ga, tmp_path)
    tok.write_text("not json")
    with pytest.raises(ga.GmailAuthError) as ei:
        ga.load_credentials()
    assert ei.value.code == "token_unreadable" or ei.value.code == "scope_mismatch"


def test_no_consent_flow_in_module(ga):
    src = Path(ga.__file__).read_text()
    assert "InstalledAppFlow" not in src
    assert "run_local_server" not in src


# --- T003: scope check -----------------------------------------------------


@pytest.mark.parametrize(
    "scopes",
    [
        ["https://mail.google.com/"],
        ["https://www.googleapis.com/auth/gmail.readonly"],
        [GMAIL, "https://www.googleapis.com/auth/gmail.readonly"],
        [],
        None,
    ],
)
def test_scope_must_be_exactly_gmail_modify(ga, tmp_path, scopes):
    _seed(ga, tmp_path, scopes=scopes)
    with pytest.raises(ga.GmailAuthError) as ei:
        ga.load_credentials()
    assert (ei.value.code, ei.value.exit_code) == ("scope_mismatch", 3)


def test_scope_string_form_accepted(ga, tmp_path):
    _seed(ga, tmp_path, scopes=None, scope=GMAIL)
    assert ga.load_credentials().valid


def test_scope_mismatch_checked_even_when_expired(ga, tmp_path):
    _expired(ga, tmp_path, scopes=["https://mail.google.com/"])
    with pytest.raises(ga.GmailAuthError) as ei:
        ga.load_credentials()
    assert ei.value.code == "scope_mismatch"
    assert _FakeCredentials.refresh_calls == 0


def test_expected_address(ga, tmp_path):
    d = tmp_path / "personal"
    d.mkdir()
    with pytest.raises(ga.GmailAuthError) as ei:
        ga.expected_address()
    assert ei.value.code == "address_unconfigured"
    (d / "gmail-address.txt").write_text("  Someone@Example.COM \n")
    assert ga.expected_address() == "someone@example.com"
    (d / "gmail-address.txt").write_text("\n")
    with pytest.raises(ga.GmailAuthError):
        ga.expected_address()


# --- T004: classification --------------------------------------------------


def test_invalid_grant_is_auth_dead(ga, tmp_path):
    _expired(ga, tmp_path)
    _FakeCredentials.refresh_exc = _RefreshError(
        f"invalid_grant: {MARKER}", {"error": "invalid_grant"}
    )
    with pytest.raises(ga.GmailAuthError) as ei:
        ga.load_credentials()
    assert (ei.value.code, ei.value.exit_code) == ("token_revoked", 3)


def test_connection_error_is_operational(ga, tmp_path):
    _expired(ga, tmp_path)
    _FakeCredentials.refresh_exc = ConnectionError(MARKER)
    with pytest.raises(ga.GmailOperationalError) as ei:
        ga.load_credentials()
    assert (ei.value.code, ei.value.exit_code) == ("refresh_failed_transient", 1)


def test_transport_error_is_operational(ga):
    err = ga.classify_refresh_error(_TransportError(MARKER))
    assert isinstance(err, ga.GmailOperationalError)
    assert err.code == "refresh_failed_unknown"  # unknown class name: not guessed


def test_unknown_refresh_failure_is_operational(ga):
    err = ga.classify_refresh_error(ValueError(MARKER))
    assert (err.code, err.exit_code) == ("refresh_failed_unknown", 1)


def test_unauthorized_client_and_401_are_auth_dead(ga):
    assert isinstance(ga.classify_refresh_error(_RefreshError({"error": "unauthorized_client"})), ga.GmailAuthError)
    exc = _RefreshError("x")
    exc.response = types.SimpleNamespace(status=401)  # type: ignore[attr-defined]
    assert isinstance(ga.classify_refresh_error(exc), ga.GmailAuthError)


def test_transient_via_cause_and_5xx(ga):
    exc = _RefreshError("wrapped")
    exc.__cause__ = ConnectionError("x")
    assert ga.classify_refresh_error(exc).code == "refresh_failed_transient"
    exc2 = _RefreshError("srv")
    exc2.response = types.SimpleNamespace(status=503)  # type: ignore[attr-defined]
    assert ga.classify_refresh_error(exc2).code == "refresh_failed_transient"


@pytest.mark.parametrize(
    ("status", "reason", "auth_dead"),
    [
        (401, None, True),
        (403, "authError", True),
        (403, "rateLimitExceeded", False),
        (403, None, False),
        (429, None, False),
        (500, None, False),
        (503, None, False),
        (404, None, False),
    ],
)
def test_classify_http_status(ga, status, reason, auth_dead):
    err = ga.classify_http_status(status, reason)
    assert isinstance(err, ga.GmailAuthError) is auth_dead
    assert err.exit_code == (3 if auth_dead else 1)


def test_write_failure_is_operational_and_cleans_temp(ga, tmp_path, monkeypatch):
    tok = _expired(ga, tmp_path)

    def boom(*a, **k):
        raise OSError(MARKER)

    monkeypatch.setattr(ga.os, "replace", boom)
    with pytest.raises(ga.GmailOperationalError) as ei:
        ga.load_credentials()
    assert ei.value.code == "token_write_failed"
    assert MARKER not in str(ei.value)
    assert not list(tok.parent.glob("*.tmp"))


# --- Dependencies ----------------------------------------------------------


def test_missing_google_libraries(ga, monkeypatch, tmp_path):
    _seed(ga, tmp_path)
    monkeypatch.setitem(sys.modules, "google.oauth2.credentials", None)
    with pytest.raises(ga.GmailDependencyError) as ei:
        ga.load_credentials()
    assert ei.value.exit_code == 1


# --- Secret hygiene --------------------------------------------------------


def test_marker_never_leaks(ga, tmp_path, caplog, capsys):
    tok = _expired(ga, tmp_path)
    assert MARKER in tok.read_text()  # positive control: marker is in the file
    caplog.set_level(logging.DEBUG)
    failures = [
        _RefreshError(f"invalid_grant {MARKER}", {"error": "invalid_grant"}),
        ConnectionError(MARKER),
        ValueError(MARKER),
    ]
    for exc in failures:
        _FakeCredentials.refresh_exc = exc
        with pytest.raises(ga._GmailError) as ei:
            ga.load_credentials()
        assert MARKER not in str(ei.value)
        assert MARKER not in repr(ei.value)
        assert MARKER not in repr(ei.value.args)
    _FakeCredentials.refresh_exc = None
    ga.load_credentials()
    out = capsys.readouterr()
    assert MARKER not in caplog.text
    assert MARKER not in out.out + out.err


# --- Sanitized errors: no chains, no marker in tracebacks ------------------


def _formatted(exc: BaseException) -> str:
    return "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))


def _scenario_refresh(kind):
    def run(ga, tmp_path, monkeypatch):
        _expired(ga, tmp_path)
        _FakeCredentials.refresh_exc = {
            "grant": _RefreshError(f"invalid_grant {MARKER}", {"error": "invalid_grant"}),
            "conn": ConnectionError(MARKER),
            "other": ValueError(MARKER),
        }[kind]
        return ga.load_credentials

    return run


def _scenario_unreadable(ga, tmp_path, monkeypatch):
    _seed(ga, tmp_path)

    def boom(cls, *a, **k):
        raise ValueError(f"parse failure {MARKER}")

    monkeypatch.setattr(_FakeCredentials, "from_authorized_user_file", classmethod(boom))
    return ga.load_credentials


def _scenario_write(ga, tmp_path, monkeypatch):
    _expired(ga, tmp_path)
    monkeypatch.setattr(ga.os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError(MARKER)))
    return ga.load_credentials


def _scenario_libs(ga, tmp_path, monkeypatch):
    _seed(ga, tmp_path)
    monkeypatch.setitem(sys.modules, "google.oauth2.credentials", None)
    return ga.load_credentials


def _scenario_lock_open(ga, tmp_path, monkeypatch):
    _expired(ga, tmp_path)
    real = os.open

    def fake(path, *a, **k):
        if str(path).endswith(".lock"):
            raise OSError(MARKER)
        return real(path, *a, **k)

    monkeypatch.setattr(ga.os, "open", fake)
    return ga.load_credentials


def _scenario_address(ga, tmp_path, monkeypatch):
    (tmp_path / "personal").mkdir()
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: (_ for _ in ()).throw(OSError(MARKER)))
    return ga.expected_address


@pytest.mark.parametrize(
    "scenario",
    [
        _scenario_refresh("grant"),
        _scenario_refresh("conn"),
        _scenario_refresh("other"),
        _scenario_unreadable,
        _scenario_write,
        _scenario_libs,
        _scenario_lock_open,
        _scenario_address,
    ],
)
def test_errors_have_no_chain_and_no_marker_in_traceback(ga, tmp_path, monkeypatch, scenario):
    fn = scenario(ga, tmp_path, monkeypatch)
    with pytest.raises(ga._GmailError) as ei:
        fn()
    exc = ei.value
    assert exc.__cause__ is None
    assert exc.__context__ is None
    assert MARKER not in _formatted(exc)
    assert MARKER not in str(exc)


def test_unreadable_token_maps_to_token_unreadable(ga, tmp_path, monkeypatch):
    fn = _scenario_unreadable(ga, tmp_path, monkeypatch)
    with pytest.raises(ga.GmailAuthError) as ei:
        fn()
    assert ei.value.code == "token_unreadable"


def test_lock_open_failure_is_token_lock_failed(ga, tmp_path, monkeypatch):
    fn = _scenario_lock_open(ga, tmp_path, monkeypatch)
    with pytest.raises(ga.GmailOperationalError) as ei:
        fn()
    assert (ei.value.code, ei.value.exit_code) == ("token_lock_failed", 1)


def test_flock_oserror_is_token_lock_failed(ga, tmp_path, monkeypatch):
    _expired(ga, tmp_path)

    def boom(fd, op):
        raise OSError(MARKER)

    monkeypatch.setattr(ga.fcntl, "flock", boom)
    with pytest.raises(ga.GmailOperationalError) as ei:
        ga.load_credentials()
    assert ei.value.code == "token_lock_failed"
    assert ei.value.__context__ is None


# --- Real google-auth RefreshError shapes ----------------------------------
# google-auth 2.x ``google/oauth2/_client.py::_handle_error_response`` raises
# ``RefreshError(error_details, response_data, retryable=...)`` with
# error_details = "<error>: <error_description>" and response_data the decoded
# JSON body. It does NOT preserve the HTTP status, so the OAuth error code is
# the only signal. (Verified against the installed google-auth source.)


@pytest.mark.parametrize(
    ("body", "dead"),
    [
        ({"error": "invalid_client", "error_description": "Unauthorized"}, True),
        ({"error": "invalid_grant", "error_description": "Token has been expired or revoked."}, True),
        ({"error": "unauthorized_client", "error_description": "x"}, True),
        ({"error": "temporarily_unavailable", "error_description": "later"}, False),
    ],
)
def test_real_google_auth_refresh_error_shape(ga, body, dead):
    exc = _RefreshError(f"{body['error']}: {body['error_description']}", body)
    err = ga.classify_refresh_error(exc)
    assert isinstance(err, ga.GmailAuthError) is dead
    assert err.exit_code == (3 if dead else 1)


def test_real_shape_through_load_credentials_is_exit_3(ga, tmp_path):
    _expired(ga, tmp_path)
    body = {"error": "invalid_client", "error_description": "Unauthorized"}
    _FakeCredentials.refresh_exc = _RefreshError("invalid_client: Unauthorized", body)
    with pytest.raises(ga.GmailAuthError) as ei:
        ga.load_credentials()
    assert (ei.value.code, ei.value.exit_code) == ("token_revoked", 3)


# --- HTTP status preservation (cycle 2) ------------------------------------


class _FakeResponse:
    def __init__(self, status: int, body: dict) -> None:
        self.status = status
        self.data = json.dumps(body).encode()


def _refresh_via_status(ga, status, body):
    """Run the status wrapper + classifier over a RefreshError built the way
    google-auth builds it, after a fake transport returned ``status``."""
    inner = lambda **kw: _FakeResponse(status, body)  # noqa: E731
    req = ga._StatusRecordingRequest(inner)
    req(method="POST", url="u", headers={}, body=b"")
    exc = _RefreshError(f"{body.get('error')}: x", body)
    return ga.classify_refresh_error(exc, req.last_status)


@pytest.mark.parametrize(
    ("status", "body", "dead"),
    [
        (401, {"error": "unauthorized"}, True),
        (401, {"error": "invalid_client"}, True),
        (400, {"error": "invalid_grant"}, True),
        (503, {"error": "backend_error"}, False),
        (429, {"error": "rate_limit"}, False),
        (400, {"error": "bad_request"}, False),
    ],
)
def test_status_recorded_at_transport_boundary(ga, status, body, dead):
    err = _refresh_via_status(ga, status, body)
    assert isinstance(err, ga.GmailAuthError) is dead
    assert err.exit_code == (3 if dead else 1)


def test_non_int_status_ignored(ga):
    req = ga._StatusRecordingRequest(lambda **kw: types.SimpleNamespace(status="401"))
    req()
    assert req.last_status is None


def test_load_credentials_passes_status_wrapper_to_refresh(ga, tmp_path, monkeypatch):
    """End to end: refresh gets the wrapper; a 401 recorded there is exit 3."""
    _expired(ga, tmp_path)

    def refresh(self, request):
        assert isinstance(request, ga._StatusRecordingRequest)
        request._inner = lambda **kw: _FakeResponse(401, {"error": "unauthorized"})
        request(method="POST")
        raise _RefreshError("unauthorized: x", {"error": "unauthorized"})

    monkeypatch.setattr(_FakeCredentials, "refresh", refresh)
    with pytest.raises(ga.GmailAuthError) as ei:
        ga.load_credentials()
    assert (ei.value.code, ei.value.exit_code) == ("token_revoked", 3)


def test_real_google_auth_token_endpoint_path(ga):
    """Drive google-auth's real token-endpoint code if importable."""
    gam = "/home/kgale/.local/share/uv/tools/gam7/lib/python3.13/site-packages"
    py = Path("/home/kgale/.local/share/uv/tools/gam7/bin/python")
    if not py.exists():
        pytest.skip("google-auth source not available")
    import subprocess

    code = (
        "import sys, json; sys.path.insert(0, %r)\n"
        "from google.oauth2 import _client\n"
        "class R:\n"
        "    def __init__(s, st, b): s.status=st; s.data=json.dumps(b).encode()\n"
        "out=[]\n"
        "for st, body in ((401, {'error':'unauthorized'}), (400, {'error':'invalid_grant'}), (503, {'error':'x'})):\n"
        "    try:\n"
        "        _client._token_endpoint_request(lambda **k: R(st, body), 'u', {}, can_retry=False)\n"
        "    except Exception as e:\n"
        "        out.append((st, type(e).__name__, repr(e.args)))\n"
        "print(json.dumps(out))\n" % gam
    )
    proc = subprocess.run([str(py), "-I", "-c", code], capture_output=True, text=True)
    if proc.returncode != 0:
        pytest.skip("google-auth not importable here")
    results = json.loads(proc.stdout)
    _assert_three_refresh_errors(results)
    for st, name, args in results:
        assert name == "RefreshError"
        # status is NOT in the exception args: the wrapper is required
        assert str(st) not in args


def _assert_three_refresh_errors(results) -> None:
    """Guard against a vacuous pass (e.g. the endpoint call being a no-op)."""
    assert [r[0] for r in results] == [401, 400, 503]


def test_vacuous_google_auth_result_is_rejected():
    with pytest.raises(AssertionError):
        _assert_three_refresh_errors([])


# --- Lock release failures (cycle 2) ---------------------------------------


def test_lock_release_failure_is_typed(ga, tmp_path, monkeypatch):
    _expired(ga, tmp_path)
    real = ga.fcntl.flock

    def flock(fd, op):
        if op == ga.fcntl.LOCK_UN:
            raise OSError(MARKER)
        return real(fd, op)

    monkeypatch.setattr(ga.fcntl, "flock", flock)
    with pytest.raises(ga.GmailOperationalError) as ei:
        ga.load_credentials()
    assert (ei.value.code, ei.value.exit_code) == ("token_lock_release_failed", 1)
    assert ei.value.__context__ is None and ei.value.__cause__ is None
    assert MARKER not in _formatted(ei.value)


def test_lock_close_failure_is_typed(ga, tmp_path, monkeypatch):
    _expired(ga, tmp_path)
    real = ga.os.close
    state = {"n": 0}

    def close(fd):
        real(fd)
        state["n"] += 1
        raise OSError(MARKER)

    monkeypatch.setattr(ga.os, "close", close)
    with pytest.raises(ga.GmailOperationalError) as ei:
        ga.load_credentials()
    assert ei.value.code == "token_lock_release_failed"


def test_primary_error_wins_over_release_failure(ga, tmp_path, monkeypatch):
    _expired(ga, tmp_path)
    _FakeCredentials.refresh_exc = _RefreshError("invalid_grant", {"error": "invalid_grant"})
    real = ga.fcntl.flock

    def flock(fd, op):
        if op == ga.fcntl.LOCK_UN:
            raise OSError(MARKER)
        return real(fd, op)

    monkeypatch.setattr(ga.fcntl, "flock", flock)
    with pytest.raises(ga.GmailAuthError) as ei:
        ga.load_credentials()
    assert ei.value.code == "token_revoked"
    assert MARKER not in _formatted(ei.value)
