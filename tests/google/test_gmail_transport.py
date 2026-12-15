"""Tests for the Gmail transport boundary (allowlist, error mapping)."""

from __future__ import annotations

import traceback
from typing import Any

import pytest

from scripts.google import gmail_transport as gt
from scripts.google.gmail_transport import (
    ALLOWED_CALLS,
    ForbiddenGmailCall,
    GmailApiError,
    gmail_call,
)

MARKER = "CONTENT-MARKER-91c2"


class _Request:
    def __init__(self, svc: "FakeService", chain: str, kwargs: dict[str, Any]) -> None:
        self._svc, self._chain, self._kwargs = svc, chain, kwargs

    def execute(self) -> dict[str, Any]:
        self._svc.calls.append((self._chain, self._kwargs))
        if self._svc.raises is not None:
            raise self._svc.raises
        return {"ok": True}


class _Node:
    def __init__(self, svc: "FakeService", path: str) -> None:
        self._svc, self._path = svc, path

    def __getattr__(self, name: str) -> Any:
        self._svc.touched = True
        path = f"{self._path}.{name}"

        def call(*args: Any, **kwargs: Any) -> Any:
            if args:
                raise AssertionError("positional args not expected")
            # a leaf if kwargs were given or the name is an action; resources take no kwargs
            if kwargs or name in {"getProfile", "list", "get", "modify", "batchModify", "trash", "create"}:
                return _Request(self._svc, path, kwargs)
            return _Node(self._svc, path)

        return call


class FakeService:
    def __init__(self, raises: Exception | None = None) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.touched = False
        self.raises = raises

    def users(self) -> _Node:
        self.touched = True
        return _Node(self, "users")


EXPECTED_CHAINS = {
    ("users", "getProfile"): "users.getProfile",
    ("messages", "list"): "users.messages.list",
    ("messages", "get"): "users.messages.get",
    ("messages", "modify"): "users.messages.modify",
    ("messages", "batchModify"): "users.messages.batchModify",
    ("messages", "trash"): "users.messages.trash",
    ("threads", "list"): "users.threads.list",
    ("threads", "get"): "users.threads.get",
    ("labels", "list"): "users.labels.list",
    ("labels", "create"): "users.labels.create",
}


def test_allowlist_is_exactly_the_contract() -> None:
    assert ALLOWED_CALLS == frozenset(EXPECTED_CHAINS)


def test_dispatch_table_equals_allowlist() -> None:
    assert set(gt._DISPATCH) == ALLOWED_CALLS


@pytest.mark.parametrize("pair", sorted(EXPECTED_CHAINS))
def test_each_allowed_pair_dispatches_to_its_chain(pair: tuple[str, str]) -> None:
    svc = FakeService()
    result = gmail_call(svc, *pair, id="abc")
    assert result == {"ok": True}
    assert len(svc.calls) == 1
    chain, kwargs = svc.calls[0]
    assert chain == EXPECTED_CHAINS[pair]
    assert kwargs["userId"] == "me"
    if pair != ("users", "getProfile"):
        assert kwargs["id"] == "abc"


def test_caller_cannot_override_user_id() -> None:
    svc = FakeService()
    gmail_call(svc, "messages", "get", userId="someone@example.invalid", id="x")
    assert svc.calls[0][1]["userId"] == "me"


@pytest.mark.parametrize(
    "pair",
    [
        ("messages", "send"),
        ("drafts", "create"),
        ("messages", "delete"),
        ("messages", "batchDelete"),
        ("messages", "insert"),
        ("messages", "import"),
        ("messages", "untrash"),
        ("threads", "modify"),
        ("threads", "trash"),
        ("threads", "delete"),
        ("labels", "delete"),
        ("__class__", "__init__"),
    ],
)
def test_forbidden_pairs_raise_before_touching_service(pair: tuple[str, str]) -> None:
    svc = FakeService()
    with pytest.raises(ForbiddenGmailCall) as info:
        gmail_call(svc, *pair)
    assert svc.calls == []
    assert svc.touched is False
    assert info.value.resource == pair[0] and info.value.method == pair[1]


def test_forbidden_message_names_only_the_pair() -> None:
    with pytest.raises(ForbiddenGmailCall) as info:
        gmail_call(FakeService(), "messages", "send", body=MARKER)
    assert MARKER not in str(info.value)


class _FakeResp:
    def __init__(self, status: int) -> None:
        self.status = status


class FakeHttpError(Exception):
    """Duck-typed googleapiclient.errors.HttpError."""

    def __init__(self, status: int, content: bytes) -> None:
        super().__init__(f"<HttpError {status} returned \"{content.decode()}\">")
        self.resp = _FakeResp(status)
        self.content = content


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (400, "bad_request"),
        (401, "unauthorized"),
        (403, "forbidden"),
        (404, "not_found"),
        (429, "rate_limited"),
        (500, "server_error"),
        (503, "server_error"),
        (418, "bad_request"),
    ],
)
def test_http_errors_map_to_fixed_codes_without_content(status: int, code: str) -> None:
    body = f'{{"error": {{"message": "{MARKER}"}}}}'.encode()
    exc = FakeHttpError(status, body)
    # positive control: the marker really is in the fake response
    assert MARKER in str(exc) and MARKER.encode() in exc.content

    svc = FakeService(raises=exc)
    with pytest.raises(GmailApiError) as info:
        gmail_call(svc, "messages", "get", id="x")
    err = info.value
    assert (err.status, err.code) == (status, code)
    rendered = "".join(
        [str(err), repr(err), *traceback.format_exception(err), repr(err.args), repr(vars(err))]
    )
    assert MARKER not in rendered
    assert err.__cause__ is None and err.__context__ is None


def test_network_errors_map_to_network_code() -> None:
    svc = FakeService(raises=ConnectionResetError(f"reset {MARKER}"))
    with pytest.raises(GmailApiError) as info:
        gmail_call(svc, "labels", "list")
    assert (info.value.status, info.value.code) == (0, "network")
    assert MARKER not in "".join(traceback.format_exception(info.value))


def test_programming_errors_propagate() -> None:
    # A KeyError/TypeError from our own code cannot hold response data.
    svc = FakeService(raises=KeyError("boom"))
    with pytest.raises(KeyError):
        gmail_call(svc, "labels", "list")


def _assert_clean(err: GmailApiError) -> None:
    rendered = "".join(
        [str(err), repr(err), *traceback.format_exception(err), repr(err.args), repr(vars(err))]
    )
    assert MARKER not in rendered
    assert err.__cause__ is None and err.__context__ is None


def _class_in_module(name: str, module: str, base: type[Exception]) -> type[Exception]:
    cls = type(name, (base,), {})
    cls.__module__ = module
    return cls


def test_httplib2_style_errors_map_to_network() -> None:
    # Shape of httplib2.ServerNotFoundError (HttpLib2Error subclass); used when
    # httplib2 itself is not installed.
    base = _class_in_module("HttpLib2Error", "httplib2", Exception)
    exc = _class_in_module("ServerNotFoundError", "httplib2", base)(f"Unable to find {MARKER}")
    with pytest.raises(GmailApiError) as info:
        gmail_call(FakeService(raises=exc), "labels", "list")
    assert (info.value.status, info.value.code) == (0, "network")
    _assert_clean(info.value)


def test_real_httplib2_error_maps_to_network() -> None:
    httplib2 = pytest.importorskip("httplib2")
    exc = httplib2.ServerNotFoundError(f"Unable to find {MARKER}")
    with pytest.raises(GmailApiError) as info:
        gmail_call(FakeService(raises=exc), "labels", "list")
    assert (info.value.status, info.value.code) == (0, "network")
    _assert_clean(info.value)


@pytest.mark.parametrize(
    "exc",
    [
        TimeoutError(f"timed out {MARKER}"),
        __import__("socket").timeout(f"t {MARKER}"),
        __import__("ssl").SSLError(f"bad cert {MARKER}"),
        ConnectionRefusedError(f"refused {MARKER}"),
    ],
)
def test_socket_ssl_timeout_errors_map_to_network(exc: Exception) -> None:
    with pytest.raises(GmailApiError) as info:
        gmail_call(FakeService(raises=exc), "labels", "list")
    assert (info.value.status, info.value.code) == (0, "network")
    _assert_clean(info.value)


def test_response_decode_errors_map_to_decode_error() -> None:
    try:
        MARKER.encode().decode("utf-16")  # force a real UnicodeDecodeError holding bytes
        exc: Exception = ValueError("fallback")
    except UnicodeDecodeError as e:
        exc = e
    assert MARKER[:4].encode() in repr(exc).encode() or MARKER.encode() in exc.object  # type: ignore[attr-defined]
    for raised in (exc, ValueError(f"bad json {MARKER}")):
        with pytest.raises(GmailApiError) as info:
            gmail_call(FakeService(raises=raised), "labels", "list")
        assert (info.value.status, info.value.code) == (0, "decode_error")
        _assert_clean(info.value)


def test_googleapiclient_non_http_error_maps_to_other() -> None:
    cls = _class_in_module("InvalidJsonError", "googleapiclient.errors", Exception)
    with pytest.raises(GmailApiError) as info:
        gmail_call(FakeService(raises=cls(MARKER)), "labels", "list")
    assert (info.value.status, info.value.code) == (0, "other")
    _assert_clean(info.value)


def _refresh_error(cls: type[Exception], payload: dict[str, Any], retryable: bool) -> Exception:
    """Shape of google.oauth2._client._handle_error_response."""
    exc = cls(f"{payload['error']}: {payload.get('error_description')}", payload)
    exc._retryable = retryable  # type: ignore[attr-defined]
    return exc


def _refresh_classes() -> list[Any]:
    fake = _class_in_module("RefreshError", "google.auth.exceptions", Exception)
    classes = [pytest.param(fake, id="shape")]
    try:
        from google.auth import exceptions as ga  # type: ignore[import-not-found]

        classes.append(pytest.param(ga.RefreshError, id="real"))
    except ImportError:
        classes.append(pytest.param(None, id="real", marks=pytest.mark.skip(reason="google-auth absent")))
    return classes


@pytest.mark.parametrize("cls", _refresh_classes())
@pytest.mark.parametrize(
    ("payload", "retryable", "classification"),
    [
        ({"error": "invalid_grant", "error_description": f"Bad {MARKER}"}, False, "auth_dead"),
        ({"error": "invalid_client", "error_description": MARKER}, False, "auth_dead"),
        ({"error": "unauthorized_client", "error_description": MARKER}, False, "auth_dead"),
        ({"error": "temporarily_unavailable", "error_description": MARKER}, True, "transient"),
        ({"error": "server_error", "error_description": MARKER}, False, "transient"),
        ({"error": f"weird {MARKER}"}, False, "transient"),
    ],
)
def test_refresh_error_is_distinct_and_classified(
    cls: type[Exception], payload: dict[str, Any], retryable: bool, classification: str
) -> None:
    exc = _refresh_error(cls, payload, retryable)
    assert MARKER in str(exc) or "weird" in str(exc)  # positive control: content present
    with pytest.raises(GmailApiError) as info:
        gmail_call(FakeService(raises=exc), "messages", "get", id="x")
    err = info.value
    assert (err.status, err.code, err.classification) == (0, "refresh_failed", classification)
    assert err.status != 401
    _assert_clean(err)


def test_refresh_error_string_message_shape_classifies() -> None:
    cls = _class_in_module("RefreshError", "google.auth.exceptions", Exception)
    with pytest.raises(GmailApiError) as info:
        gmail_call(FakeService(raises=cls("invalid_grant: Token has been expired")), "labels", "list")
    assert info.value.classification == "auth_dead"
    with pytest.raises(GmailApiError) as info:
        gmail_call(FakeService(raises=cls("The credentials returned an error")), "labels", "list")
    assert info.value.classification == "transient"


def test_http_401_from_api_is_still_unauthorized_without_classification() -> None:
    with pytest.raises(GmailApiError) as info:
        gmail_call(FakeService(raises=FakeHttpError(401, b"x")), "labels", "list")
    assert (info.value.status, info.value.code, info.value.classification) == (401, "unauthorized", None)


def test_google_auth_transport_error_maps_to_network() -> None:
    transport = _class_in_module("TransportError", "google.auth.exceptions", Exception)
    with pytest.raises(GmailApiError) as info:
        gmail_call(FakeService(raises=transport(MARKER)), "labels", "list")
    assert (info.value.status, info.value.code) == (0, "network")
    _assert_clean(info.value)


def test_real_sdk_http_error_maps_and_hides_body() -> None:
    errors = pytest.importorskip("googleapiclient.errors")
    httplib2 = pytest.importorskip("httplib2")
    resp = httplib2.Response({"status": "403"})
    exc = errors.HttpError(resp, f'{{"error": {{"message": "{MARKER}"}}}}'.encode(), uri="https://x.invalid")
    assert MARKER in str(exc)  # positive control
    with pytest.raises(GmailApiError) as info:
        gmail_call(FakeService(raises=exc), "messages", "get", id="x")
    assert (info.value.status, info.value.code) == (403, "forbidden")
    _assert_clean(info.value)


def test_unknown_error_code_collapses_to_other() -> None:
    assert GmailApiError(302, "made_up").code == "other"


def test_module_is_dependency_free_at_import() -> None:
    src = open(gt.__file__, encoding="utf-8").read()
    assert "import googleapiclient" not in src and "from googleapiclient" not in src
    import ast

    for node in ast.walk(ast.parse(src)):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or "", *(a.name for a in node.names)]
        assert not any("gmail_auth" in n or n.startswith("googleapiclient") for n in names)
