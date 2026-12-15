"""Personal-account Gmail credential loading for the Felix email helper.

Security property: the Gmail helper and the inference seam expose no send,
draft, reply or permanent-delete path; the Gmail token is used only by the
helper; no email content is logged or persisted.

This module is modelled on ``calendar_auth`` but is deliberately stricter:

- **Personal account only.** :data:`ALLOWED_ACCOUNTS` is a closed allowlist,
  checked before any path is built or any file is touched (FR-007).
- **Own token file.** ``gmail-token.json`` (never calendar's ``token.json``);
  ``client_secret.json`` is shared (plan D1).
- **Exact scope.** The granted scopes must equal ``{gmail.modify}``; anything
  else, including no scope information, is rejected (R12 #10).
- **No consent flow.** Load and refresh only; re-minting is a Mac-side
  operator step.
- **No secrets in errors.** Errors carry fixed codes; exception text from
  Google libraries is never interpolated (R12 #11, #16).

Google libraries are imported lazily so the module imports without them.
"""
from __future__ import annotations

import fcntl
import json
import os
import secrets
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover - typing only
    from google.oauth2.credentials import Credentials

__all__ = [
    "ALLOWED_ACCOUNTS",
    "CLIENT_SECRET_FILENAME",
    "DEFAULT_ACCOUNT",
    "GMAIL_SCOPE",
    "GmailAuthError",
    "GmailDependencyError",
    "GmailOperationalError",
    "GmailUsageError",
    "SCOPES",
    "TOKEN_FILENAME",
    "check_account",
    "classify_http_status",
    "classify_refresh_error",
    "client_secret_path",
    "credential_dir",
    "expected_address",
    "load_credentials",
    "token_path",
]

GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.modify"
SCOPES = (GMAIL_SCOPE,)
ALLOWED_ACCOUNTS = frozenset({"personal"})
DEFAULT_ACCOUNT = "personal"
TOKEN_FILENAME = "gmail-token.json"
CLIENT_SECRET_FILENAME = "client_secret.json"
ADDRESS_FILENAME = "gmail-address.txt"

DEFAULT_GOOGLE_DIR = Path.home() / ".config" / "felix" / "google"

_LOCK_WAIT_SECONDS = 10.0
_LOCK_POLL_SECONDS = 0.1


class _GmailError(Exception):
    """Base error: a fixed ``code`` and no interpolated exception text."""

    exit_code: int = 1

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class GmailUsageError(_GmailError):
    """Bad invocation, e.g. an account outside the allowlist (exit 2)."""

    exit_code = 2


class GmailAuthError(_GmailError):
    """Credential is dead or unusable; re-mint needed (exit 3)."""

    exit_code = 3


class GmailOperationalError(_GmailError):
    """Transient or environmental fault; the credential is not implicated (exit 1)."""

    exit_code = 1


class GmailDependencyError(_GmailError):
    """Google client libraries are missing from this interpreter (exit 1)."""

    exit_code = 1


def check_account(account: str) -> str:
    """Return ``account`` if it is on the allowlist, else raise a usage error."""
    if not isinstance(account, str) or account not in ALLOWED_ACCOUNTS:
        raise GmailUsageError("account_not_allowed")
    return account


def _google_dir() -> Path:
    """Credential home, honouring ``FELIX_GOOGLE_DIR`` (read at call time)."""
    override = os.environ.get("FELIX_GOOGLE_DIR")
    return Path(override) if override else DEFAULT_GOOGLE_DIR


def credential_dir(account: str = DEFAULT_ACCOUNT) -> Path:
    # Validate in its own statement: nothing path-related may be evaluated
    # for a refused account.
    account = check_account(account)
    return _google_dir() / account


def client_secret_path(account: str = DEFAULT_ACCOUNT) -> Path:
    return credential_dir(account) / CLIENT_SECRET_FILENAME


def token_path(account: str = DEFAULT_ACCOUNT) -> Path:
    return credential_dir(account) / TOKEN_FILENAME


def expected_address(account: str = DEFAULT_ACCOUNT) -> str:
    """Return the configured mailbox address (lower-cased) for ``account``.

    Read from ``gmail-address.txt`` beside the token; never hard-coded. WP03
    compares it with the token's actual profile address.
    """
    account = check_account(account)
    path = credential_dir(account) / ADDRESS_FILENAME
    text = ""
    try:
        text = path.read_text()
    except OSError:
        pass  # raised below, outside the handler, so no chained context
    lines = text.strip().splitlines()
    address = lines[0].strip().lower() if lines else ""
    if not address:
        raise GmailAuthError("address_unconfigured")
    return address


# --------------------------------------------------------------------------- #
# Error classification
# --------------------------------------------------------------------------- #

# google-auth builds token-endpoint failures as
# ``RefreshError(error_details_str, response_data_dict, retryable=...)`` in
# ``google/oauth2/_client.py::_handle_error_response`` (google-auth 2.x); the
# HTTP status is NOT preserved on the exception, so the OAuth ``error`` code in
# the args is the signal. ``invalid_client`` is what an HTTP 401 from a
# revoked/deleted OAuth client returns.
_AUTH_DEAD_MARKERS = ("invalid_grant", "unauthorized_client", "invalid_client")
_TRANSIENT_NAMES = frozenset(
    {"TransportError", "ConnectionError", "Timeout", "TimeoutError", "ReadTimeout",
     "ConnectTimeout", "ConnectionResetError", "OSError", "IOError"}
)


def _mro_names(exc: BaseException) -> set[str]:
    return {cls.__name__ for cls in type(exc).__mro__}


def _payload_indicates_auth_dead(exc: BaseException) -> bool:
    """Inspect structured args only; the result is a bool, never the text."""
    for arg in getattr(exc, "args", ()):
        if isinstance(arg, dict):
            blob = " ".join(str(v) for v in arg.values()).lower()
            if any(m in blob for m in _AUTH_DEAD_MARKERS):
                return True
        elif isinstance(arg, str):
            low = arg.lower()
            if any(m in low for m in _AUTH_DEAD_MARKERS):
                return True
    status = getattr(getattr(exc, "response", None), "status", None)
    if status is None:
        status = getattr(getattr(exc, "response", None), "status_code", None)
    return status == 401


def _is_transient(exc: BaseException | None) -> bool:
    seen = 0
    while exc is not None and seen < 5:
        if _mro_names(exc) & _TRANSIENT_NAMES:
            return True
        status = getattr(getattr(exc, "response", None), "status", None)
        if isinstance(status, int) and (status == 429 or status >= 500):
            return True
        exc = exc.__cause__ or exc.__context__
        seen += 1
    return False


def classify_refresh_error(
    exc: BaseException, http_status: int | None = None
) -> GmailAuthError | GmailOperationalError:
    """Map a refresh failure to an auth-dead or operational error.

    ``http_status`` is the last token-endpoint response status recorded by
    :class:`_StatusRecordingRequest` (google-auth drops it from the
    ``RefreshError``). A 401, or an auth-dead OAuth error, is auth-dead; a 429
    or 5xx, or a transport-level failure, is transient. Never includes
    ``str(exc)`` in the result.
    """
    if http_status == 401 or _payload_indicates_auth_dead(exc):
        return GmailAuthError("token_revoked")
    if isinstance(http_status, int) and (http_status == 429 or http_status >= 500):
        return GmailOperationalError("refresh_failed_transient")
    if _is_transient(exc):
        return GmailOperationalError("refresh_failed_transient")
    return GmailOperationalError("refresh_failed_unknown")


_AUTH_REASONS = frozenset(
    {"autherror", "invalid_grant", "unauthorized_client", "invalid_client"}
)


def classify_http_status(
    status: int, reason: str | None = None
) -> GmailAuthError | GmailOperationalError:
    """Map an API HTTP status to an error: 401 (and auth-reason 403) is dead."""
    if status == 401:
        return GmailAuthError("token_revoked")
    if status == 403 and reason is not None and reason.lower() in _AUTH_REASONS:
        return GmailAuthError("token_revoked")
    if status == 429 or status >= 500:
        return GmailOperationalError("api_transient")
    return GmailOperationalError("api_error")


# --------------------------------------------------------------------------- #
# Load / refresh
# --------------------------------------------------------------------------- #


class _StatusRecordingRequest:
    """Wrap a google-auth transport request and remember the last HTTP status.

    ``creds.refresh`` drops the status from the ``RefreshError`` it raises, so
    the status is captured here, at the transport boundary. Response bodies are
    never stored.
    """

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.last_status: int | None = None

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        response = self._inner(*args, **kwargs)
        status = getattr(response, "status", None)
        self.last_status = status if isinstance(status, int) else None
        return response


def _granted_scopes(creds: Any, path: Path) -> frozenset[str]:
    """Scopes actually granted: ``creds.granted_scopes``, else the token JSON."""
    granted = getattr(creds, "granted_scopes", None)
    if not granted:
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            return frozenset()
        raw = (data.get("scopes") or data.get("scope")) if isinstance(data, dict) else None
        if isinstance(raw, str):
            granted = raw.split()
        elif isinstance(raw, (list, tuple)):
            granted = [s for s in raw if isinstance(s, str)]
    return frozenset(granted or ())


def _check_scopes(creds: Any, path: Path) -> None:
    if _granted_scopes(creds, path) != frozenset(SCOPES):
        raise GmailAuthError("scope_mismatch")


def _read_creds(credentials_cls: Any, path: Path) -> Any:
    creds = None
    try:
        creds = credentials_cls.from_authorized_user_file(str(path), list(SCOPES))
    except (OSError, ValueError):
        pass  # raised below, outside the handler: no __context__ carrying text
    if creds is None:
        raise GmailAuthError("token_unreadable")
    _check_scopes(creds, path)
    return creds


def _write_token(creds: Any, path: Path) -> None:
    """Atomically write the token: unique 0600 O_EXCL temp file, fsync, replace."""
    tmp = path.with_name(f"{path.name}.{secrets.token_hex(8)}.tmp")
    failed = False
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write(creds.to_json())
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except OSError:
        failed = True
    finally:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass
        except OSError:  # pragma: no cover - best effort
            pass
    if failed:
        raise GmailOperationalError("token_write_failed")


def _acquire_lock(lock_file: Path) -> int:
    """Take an exclusive lock, polling up to the bounded wait."""
    fd = -1
    try:
        fd = os.open(lock_file, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError:
        pass
    if fd < 0:
        raise GmailOperationalError("token_lock_failed")
    deadline = time.monotonic() + _LOCK_WAIT_SECONDS
    outcome = ""
    while not outcome:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            outcome = "locked"
        except BlockingIOError:
            if time.monotonic() >= deadline:
                outcome = "timeout"
            else:
                time.sleep(_LOCK_POLL_SECONDS)
        except OSError:
            outcome = "failed"
    if outcome != "locked":
        os.close(fd)
        raise GmailOperationalError(
            "token_lock_timeout" if outcome == "timeout" else "token_lock_failed"
        )
    return fd


def load_credentials(account: str = DEFAULT_ACCOUNT) -> "Credentials":
    """Load (and if expired, refresh) the personal Gmail credentials.

    :raises GmailUsageError: account not on the allowlist (checked first).
    :raises GmailDependencyError: Google libraries unavailable.
    :raises GmailAuthError: token missing, unreadable, wrong scope or revoked.
    :raises GmailOperationalError: transient refresh or lock failure.
    """
    check_account(account)
    tok = token_path(account)

    Request: Any = None
    Credentials: Any = None
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
    except ImportError:
        pass  # raised below, outside the handler
    if Request is None or Credentials is None:
        raise GmailDependencyError("google_libraries_missing")

    if not tok.exists():
        raise GmailAuthError("token_missing")

    creds = _read_creds(Credentials, tok)
    if creds.valid:
        return creds
    if not (creds.expired and creds.refresh_token):
        raise GmailAuthError("refresh_failed_auth")

    lock_fd = _acquire_lock(tok.with_name(tok.name + ".lock"))
    try:
        creds = _refresh_locked(Credentials, Request, tok)
    finally:
        # Never raises: a primary failure in flight must win over a release
        # failure.
        release_failed = _release_lock(lock_fd)
    if release_failed:
        raise GmailOperationalError("token_lock_release_failed")
    return creds


def _release_lock(lock_fd: int) -> bool:
    """Unlock and close; return True if either step failed. Never raises."""
    failed = False
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_UN)
    except OSError:
        failed = True
    try:
        os.close(lock_fd)
    except OSError:
        failed = True
    return failed


def _refresh_locked(credentials_cls: Any, request_cls: Any, tok: Path) -> Any:
    # Another process may have refreshed while we waited for the lock.
    creds = _read_creds(credentials_cls, tok)
    if creds.valid:
        return creds
    if not creds.refresh_token:
        raise GmailAuthError("refresh_failed_auth")
    request = _StatusRecordingRequest(request_cls())
    refresh_error: GmailAuthError | GmailOperationalError | None = None
    try:
        creds.refresh(request)
    except Exception as exc:  # noqa: BLE001 - classified without leaking text
        refresh_error = classify_refresh_error(exc, request.last_status)
    if refresh_error is not None:
        raise refresh_error  # outside the handler: no __context__
    _check_scopes_after_refresh(creds, tok)
    _write_token(creds, tok)
    return creds


def _check_scopes_after_refresh(creds: Any, path: Path) -> None:
    """Re-check the scopes Google reports after a refresh (exact equality)."""
    granted = getattr(creds, "granted_scopes", None)
    if granted is not None and frozenset(granted) != frozenset(SCOPES):
        raise GmailAuthError("scope_mismatch")
