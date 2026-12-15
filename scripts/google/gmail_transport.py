"""Single Gmail API transport boundary (R12 #9).

Every Gmail API call made by the helper goes through :func:`gmail_call`.
The allowlist is the dispatch table itself: there is no dynamic attribute lookup on a
caller-supplied name, so a method not listed here cannot be reached.

Deliberately absent: send, drafts, delete, batchDelete, insert, import,
untrash, and any thread mutation (R12 #12).

Errors carry fixed codes and an HTTP status only. Neither response bodies
nor exception text are ever copied into a raised error. Data returned by
:func:`gmail_call` is caller data and must not be persisted or logged
(R12 #6).

This module is dependency-free at import time: ``googleapiclient`` is never
imported here; the service object is built by the caller.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any, Final

ALLOWED_CALLS: Final[frozenset[tuple[str, str]]] = frozenset(
    {
        ("users", "getProfile"),
        ("messages", "list"),
        ("messages", "get"),
        ("messages", "modify"),
        ("messages", "batchModify"),
        ("messages", "trash"),
        ("threads", "list"),
        ("threads", "get"),
        ("labels", "list"),
        ("labels", "create"),
    }
)

ERROR_CODES: Final[frozenset[str]] = frozenset(
    {
        "unauthorized",
        "forbidden",
        "not_found",
        "rate_limited",
        "server_error",
        "bad_request",
        "network",
        "decode_error",
        "refresh_failed",
        "other",
    }
)


class ForbiddenGmailCall(Exception):
    """Raised for any (resource, method) pair outside the allowlist."""

    def __init__(self, resource: str, method: str) -> None:
        self.resource = str(resource)[:64]
        self.method = str(method)[:64]
        super().__init__(f"forbidden gmail call: {self.resource}.{self.method}")


class GmailApiError(Exception):
    """A Gmail API failure reduced to a status and a fixed code."""

    def __init__(self, status: int, code: str, classification: str | None = None) -> None:
        if code not in ERROR_CODES:
            code = "other"
        if classification not in (None, "auth_dead", "transient"):
            classification = None
        self.status = int(status)
        self.code = code
        # Only for code == "refresh_failed": "auth_dead" or "transient".
        self.classification = classification
        extra = f" classification={classification}" if classification else ""
        super().__init__(f"gmail api error: status={self.status} code={self.code}{extra}")


def _status_to_code(status: int) -> str:
    if status == 401:
        return "unauthorized"
    if status == 403:
        return "forbidden"
    if status == 404:
        return "not_found"
    if status == 429:
        return "rate_limited"
    if status >= 500:
        return "server_error"
    if 400 <= status < 500:
        return "bad_request"
    return "other"


_Kwargs = dict[str, Any]

# One entry per allowed pair. userId is fixed to "me"; a caller-supplied
# userId is dropped so the helper can only ever act on the token's own mailbox.
_DISPATCH: dict[tuple[str, str], Callable[[Any, _Kwargs], Any]] = {
    ("users", "getProfile"): lambda s, kw: s.users().getProfile(userId="me"),
    ("messages", "list"): lambda s, kw: s.users().messages().list(userId="me", **kw),
    ("messages", "get"): lambda s, kw: s.users().messages().get(userId="me", **kw),
    ("messages", "modify"): lambda s, kw: s.users().messages().modify(userId="me", **kw),
    ("messages", "batchModify"): lambda s, kw: s.users()
    .messages()
    .batchModify(userId="me", **kw),
    ("messages", "trash"): lambda s, kw: s.users().messages().trash(userId="me", **kw),
    ("threads", "list"): lambda s, kw: s.users().threads().list(userId="me", **kw),
    ("threads", "get"): lambda s, kw: s.users().threads().get(userId="me", **kw),
    ("labels", "list"): lambda s, kw: s.users().labels().list(userId="me", **kw),
    ("labels", "create"): lambda s, kw: s.users().labels().create(userId="me", **kw),
}

assert set(_DISPATCH) == ALLOWED_CALLS, "dispatch table must equal ALLOWED_CALLS"


def _module_roots(exc: BaseException) -> set[str]:
    return {(c.__module__ or "").split(".", 1)[0] for c in type(exc).__mro__}


# Duplicated from WP01's ``classify_refresh_error`` in scripts/google/gmail_auth.py
# (not imported: WP01 is built in parallel; WP03 adds a test that the two stay
# aligned). OAuth error codes meaning the credential itself is dead.
_REFRESH_AUTH_DEAD: Final[frozenset[str]] = frozenset(
    {"invalid_grant", "invalid_client", "unauthorized_client"}
)
_OAUTH_CODE_SHAPE = re.compile(r"[a-z][a-z_]{0,63}")


def _classify_refresh_error(exc: Exception) -> str:
    """Return "auth_dead" or "transient" for a google.auth RefreshError.

    Reads only the OAuth ``error`` code from the structured response
    (``args[1]["error"]``, or the ``code:`` prefix of a string message), and
    only if it has the shape of an OAuth code. Free text is never kept.
    """
    code: str | None = None
    args = exc.args
    if len(args) > 1 and isinstance(args[1], dict):
        value = args[1].get("error")
        if isinstance(value, str):
            code = value
    if code is None and args and isinstance(args[0], str):
        code = args[0].split(":", 1)[0].strip()
    if code is not None and _OAUTH_CODE_SHAPE.fullmatch(code) and code in _REFRESH_AUTH_DEAD:
        return "auth_dead"
    return "transient"  # includes temporarily_unavailable / retryable=True / unknown


def _resp_status(exc: Exception) -> Any:
    """``exc.resp.status`` if present, else None (no getattr in this module)."""
    status = None
    try:
        status = exc.resp.status  # type: ignore[attr-defined]
    except AttributeError:
        pass
    return status


def _classify_failure(exc: Exception) -> tuple[int, str, str | None] | None:
    """Reduce an SDK/transport exception to (status, code), or None if unknown.

    Looks only at the exception's type and ``resp.status``; never at its text
    or attributes that may hold response bytes.
    """
    status = _resp_status(exc)
    if isinstance(status, int) and not isinstance(status, bool):
        return status, _status_to_code(status), None
    # socket.*, ssl.SSLError, TimeoutError, ConnectionError are all OSError
    if isinstance(exc, OSError):
        return 0, "network", None
    roots = _module_roots(exc)
    if "httplib2" in roots:  # ServerNotFoundError, RedirectLimit, ...
        return 0, "network", None
    if isinstance(exc, ValueError):  # includes UnicodeDecodeError, JSON errors
        return 0, "decode_error", None
    if "google" in roots and type(exc).__name__ == "RefreshError":
        return 0, "refresh_failed", _classify_refresh_error(exc)
    if "google" in roots and type(exc).__name__ == "TransportError":
        return 0, "network", None
    if "googleapiclient" in roots:  # non-HTTP SDK errors (e.g. InvalidJsonError)
        return 0, "other", None
    return None


def gmail_call(service: Any, resource: str, method: str, **kwargs: Any) -> dict[str, Any]:
    """Execute one allowlisted Gmail API call and return its response dict."""
    # Defence in depth: check the allowlist itself, not only the dispatch table.
    builder = _DISPATCH.get((resource, method))
    if (resource, method) not in ALLOWED_CALLS or builder is None:
        raise ForbiddenGmailCall(resource, method)
    kwargs.pop("userId", None)

    failure: tuple[int, str, str | None] | None = None
    try:
        result = builder(service, kwargs).execute()
    except Exception as exc:  # noqa: BLE001 - reduced to a fixed code below
        failure = _classify_failure(exc)
        if failure is None:
            # Unrecognised type: a bug in our own code (for example a
            # TypeError from a bad kwarg, whose text names only argument
            # names), not an SDK or transport failure carrying response data.
            raise
    if failure is not None:
        # Raised outside the except block so no chained exception (and thus
        # no response body) is attached.
        raise GmailApiError(*failure)
    return result  # type: ignore[no-any-return]
