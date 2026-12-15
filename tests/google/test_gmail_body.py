"""Tests for Gmail body conversion, metadata extraction and the log guard."""

from __future__ import annotations

import base64
import json
import logging
from pathlib import Path
from typing import Any

import pytest

from scripts.google import gmail_body
from scripts.google.gmail_body import install_log_guard, message_ref, read_result

FIX = Path(__file__).parent / "fixtures" / "gmail"


def load(name: str) -> dict[str, Any]:
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def test_plain_message() -> None:
    r = read_result(load("plain.json"))
    assert r["text"] == "Hello synthetic body.\n"
    assert r["source_format"] == "text/plain"
    assert r["truncated"] is False
    assert r["full_size_bytes"] == len(r["text"].encode())


def test_plain_preferred_over_html() -> None:
    r = read_result(load("multipart_alternative.json"))
    assert r["text"] == "PLAIN VERSION"
    assert r["source_format"] == "text/plain"


def test_html_only_converted() -> None:
    r = read_result(load("html_only.json"))
    assert r["source_format"] == "text/html→text"
    text = r["text"]
    assert "SCRIPT-MARKER" not in text and "color:red" not in text
    assert "Fish & chips" in text and "&amp;" not in text
    assert "Second\nline" in text
    assert "one\n" in text and "two" in text
    assert "\n\n\n" not in text


def test_no_text_part() -> None:
    r = read_result(load("no_text.json"))
    assert (r["text"], r["source_format"], r["full_size_bytes"], r["truncated"]) == ("", "none", 0, False)


def test_charset_honoured() -> None:
    assert read_result(load("latin1_charset.json"))["text"] == "café crème"


def test_ceiling_cut_on_utf8_boundary() -> None:
    msg = load("big_plain.json")
    r = read_result(msg)  # default 65536
    full = 1 + 2 * 40000
    assert r["full_size_bytes"] == full and r["truncated"] is True
    # positive control: a naive byte cut at the ceiling really does split a glyph
    raw = ("A" + "é" * 40000).encode()
    with pytest.raises(UnicodeDecodeError):
        raw[:65536].decode("utf-8")
    encoded = r["text"].encode("utf-8")
    assert len(encoded) <= 65536
    assert encoded.decode("utf-8") == r["text"]
    assert len(encoded) == 65535  # backed off one byte to the boundary


@pytest.mark.parametrize("limit", [1, 2, 3, 100, 101])
def test_small_ceilings_never_exceed_and_stay_valid(limit: int) -> None:
    r = read_result(load("big_plain.json"), limit)
    assert len(r["text"].encode()) <= limit
    assert r["truncated"] is True


def test_exactly_at_ceiling_not_truncated() -> None:
    r = read_result(load("plain.json"), 22)
    assert r["full_size_bytes"] == 22 and r["truncated"] is False
    r = read_result(load("plain.json"), 21)
    assert r["truncated"] is True and r["full_size_bytes"] == 22


@pytest.mark.parametrize("bad", [0, -1, 65537, 1.5, True, None])
def test_max_bytes_out_of_range(bad: Any) -> None:
    with pytest.raises(ValueError):
        read_result(load("plain.json"), bad)


def test_message_ref_full_payload() -> None:
    ref = message_ref(load("multipart_alternative.json"))
    assert ref == {
        "id": "m_alt",
        "thread_id": "tm_alt",
        "from": "Example Sender <sender@example.invalid>",
        "to": "felix@example.invalid",
        "subject": "Synthetic subject",
        "date": "Mon, 15 Dec 2026 10:00:00 +0000",
        "label_ids": ["INBOX", "CATEGORY_PROMOTIONS"],
        "category": "promotions",
        "has_list_unsubscribe": True,
    }


def test_message_ref_metadata_only_case_insensitive_headers() -> None:
    ref = message_ref(load("metadata_only.json"))
    assert ref["from"] == "updates@example.invalid"
    assert ref["subject"] == "Metadata only"
    assert ref["category"] == "updates"
    assert ref["has_list_unsubscribe"] is True


def test_list_unsubscribe_absent_and_no_category() -> None:
    ref = message_ref(load("plain.json"))
    assert ref["has_list_unsubscribe"] is False
    assert ref["category"] is None


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("CATEGORY_PERSONAL", "primary"),
        ("CATEGORY_PROMOTIONS", "promotions"),
        ("CATEGORY_SOCIAL", "social"),
        ("CATEGORY_UPDATES", "updates"),
        ("CATEGORY_FORUMS", "forums"),
    ],
)
def test_category_derivation(label: str, expected: str) -> None:
    assert message_ref({"id": "x", "labelIds": ["INBOX", label]})["category"] == expected


def test_read_result_extends_message_ref() -> None:
    msg = load("plain.json")
    r = read_result(msg)
    assert {k: r[k] for k in message_ref(msg)} == message_ref(msg)


def test_bad_base64_yields_exactly_empty_text_with_valid_control() -> None:
    msg = load("plain.json")
    assert read_result(msg)["text"] == "Hello synthetic body.\n"  # valid control
    msg["payload"]["body"]["data"] = "A"  # impossible base64 length
    r = read_result(msg)
    assert r["text"] == ""
    assert r["full_size_bytes"] == 0 and r["truncated"] is False


def _utf7_message(text_b: bytes, charset: str = "utf-7", mime: str = "text/plain") -> dict[str, Any]:
    msg = load("plain.json")
    msg["payload"]["mimeType"] = mime
    msg["payload"]["headers"][-1]["value"] = f"{mime}; charset={charset}"
    msg["payload"]["body"]["data"] = base64.urlsafe_b64encode(text_b).decode().rstrip("=")
    return msg


def test_lone_surrogates_are_normalised_with_bounded_content_free_output() -> None:
    raw = b"CONTENT-MARKER-91c2+2AA-"  # UTF-7 lone high surrogate
    # positive control: the raw decode really yields a lone surrogate that breaks UTF-8 encoding
    decoded = raw.decode("utf-7", errors="replace")
    with pytest.raises(UnicodeEncodeError):
        decoded.encode("utf-8")
    for mime in ("text/plain", "text/html"):
        r = read_result(_utf7_message(raw if mime == "text/plain" else b"<p>" + raw + b"</p>", mime=mime))
        assert r["text"].startswith("CONTENT-MARKER-91c2\ufffd")
        assert r["source_format"] in {"text/plain", "text/html→text"}
        r["text"].encode("utf-8")  # must not raise
        assert r["full_size_bytes"] == len(r["text"].encode("utf-8"))
    # bounded: ceiling applies after normalisation and stays valid UTF-8
    r = read_result(_utf7_message(raw * 4000), 100)
    assert len(r["text"].encode("utf-8")) <= 100 and r["truncated"] is True


def test_surrogate_in_header_is_normalised() -> None:
    msg = load("plain.json")
    msg["payload"]["headers"][2]["value"] = "subj \ud800 end"
    assert message_ref(msg)["subject"] == "subj \ufffd end"
    json.dumps(message_ref(msg), ensure_ascii=False).encode("utf-8")


@pytest.mark.parametrize("param", ["CHARSET", "Charset", "charset", "CharSet"])
def test_charset_parameter_name_is_case_insensitive(param: str) -> None:
    msg = load("latin1_charset.json")
    msg["payload"]["headers"][-1]["value"] = f"text/plain; {param}=ISO-8859-1"
    assert read_result(msg)["text"] == "café crème"


def test_unknown_charset_falls_back_to_utf8() -> None:
    msg = load("plain.json")
    msg["payload"]["headers"][-1]["value"] = "text/plain; charset=bogus-9"
    assert read_result(msg)["text"] == "Hello synthetic body.\n"


def test_unpadded_urlsafe_base64_decodes() -> None:
    msg = load("plain.json")
    data = base64.urlsafe_b64encode("ab?>>".encode()).decode().rstrip("=")
    msg["payload"]["body"]["data"] = data
    assert read_result(msg)["text"] == "ab?>>"


# ---------------------------------------------------------------- log guard
SDK_MARKER = "CONTENT-MARKER-91c2"


class _Resp(dict):  # httplib2.Response shape: dict of headers plus .status
    def __init__(self, status: int) -> None:
        super().__init__({"status": str(status), "content-type": "application/json"})
        self.status = status
        self.reason = "Forbidden"


class _FakeHttp:
    """httplib2.Http shape: request(uri, method=, body=, headers=) -> (resp, content)."""

    def __init__(self, status: int, content: bytes) -> None:
        self._status, self._content = status, content

    def request(self, uri: str, method: str = "GET", body: Any = None, headers: Any = None,
                **kwargs: Any) -> tuple[_Resp, bytes]:
        return _Resp(self._status), self._content


@pytest.fixture(autouse=True)
def _restore_logging_state() -> Any:
    """install_log_guard is global; restore the factory and levels per test."""
    factory = logging.getLogRecordFactory()
    names = ("googleapiclient", "google_auth_httplib2", "urllib3", "httplib2")
    levels = {n: logging.getLogger(n).level for n in names}
    try:
        yield
    finally:
        logging.setLogRecordFactory(factory)
        for n, lvl in levels.items():
            logging.getLogger(n).setLevel(lvl)


@pytest.fixture
def formatted_output() -> Any:
    """A real Formatter-backed handler on the root logger; returns the stream."""
    import io

    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter("%(name)s %(levelname)s %(message)s"))
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    try:
        yield stream
    finally:
        root.removeHandler(handler)
        root.setLevel(old_level)


def _emit_like_sdk_failures(logger_name: str) -> None:
    lg = logging.getLogger(logger_name)
    body = f'{{"error": {{"errors": [{{"reason": "rateLimitExceeded", "message": "{SDK_MARKER}"}}]}}}}'
    lg.warning("Encountered 403 Forbidden with reason %r", SDK_MARKER)  # short, no newline
    lg.warning("response body: %s", body)
    try:
        raise RuntimeError(f"upstream said {SDK_MARKER}")
    except RuntimeError:
        lg.warning("request failed", exc_info=True)
        lg.exception("also failed")
    lg.warning("with stack", stack_info=True)
    lg.info("below the WARNING cap %s", SDK_MARKER)
    lg.debug("debug %s", SDK_MARKER)


@pytest.mark.parametrize(
    "name",
    ["googleapiclient", "googleapiclient.http", "googleapiclient.discovery_cache",
     "google_auth_httplib2", "urllib3.connectionpool", "httplib2"],
)
def test_log_guard_removes_every_content_path(name: str, formatted_output: Any) -> None:
    # positive control: without the guard the marker does reach the output
    _emit_like_sdk_failures(name)
    assert SDK_MARKER in formatted_output.getvalue()
    assert "Traceback" in formatted_output.getvalue()
    formatted_output.seek(0)
    formatted_output.truncate()

    install_log_guard()
    _emit_like_sdk_failures(name)
    out = formatted_output.getvalue()
    assert SDK_MARKER not in out
    assert "Traceback" not in out and "RuntimeError" not in out
    assert f"<suppressed sdk log: {name} WARNING>" in out
    assert out.count("\n") >= 4  # warnings, exception, stack_info still emit fixed lines
    assert " INFO " not in out and " DEBUG " not in out


def test_log_guard_through_real_googleapiclient_request(
    formatted_output: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    http_mod = pytest.importorskip("googleapiclient.http")
    errors_mod = pytest.importorskip("googleapiclient.errors")
    # the SDK logs the error "reason" from the body at WARNING
    body = f'{{"error": {{"errors": [{{"reason": "{SDK_MARKER}", "message": "m"}}]}}}}'.encode()

    def run() -> None:
        req = http_mod.HttpRequest(
            _FakeHttp(403, body), lambda resp, content: content,
            "https://gmail.example.invalid/gmail/v1/users/me/messages/x",
        )
        with pytest.raises(errors_mod.HttpError):
            req.execute(num_retries=1)

    monkeypatch.setattr("time.sleep", lambda *_: None)
    # positive control: unguarded, the SDK itself logs the marker
    run()
    unguarded = formatted_output.getvalue()
    install_log_guard()
    formatted_output.seek(0)
    formatted_output.truncate()
    run()
    assert SDK_MARKER not in formatted_output.getvalue()
    assert SDK_MARKER in unguarded  # positive control: the real SDK did log it


def test_log_guard_sets_warning_level_and_is_idempotent() -> None:
    install_log_guard()
    factory = logging.getLogRecordFactory()
    install_log_guard()
    assert logging.getLogRecordFactory() is factory
    for name in ("googleapiclient", "google_auth_httplib2", "urllib3", "httplib2"):
        assert logging.getLogger(name).level == logging.WARNING


def test_log_guard_leaves_other_loggers_alone() -> None:
    install_log_guard()
    rec = logging.getLogger("something.else").makeRecord(
        "something.else", logging.WARNING, __file__, 1, "x" * 500, (), None
    )
    assert rec.getMessage() == "x" * 500


def test_modules_do_not_print_or_log_content() -> None:
    for mod in (gmail_body, __import__("scripts.google.gmail_transport", fromlist=["x"])):
        src = Path(mod.__file__).read_text(encoding="utf-8")
        assert "print(" not in src
        for call in (".debug(", ".info(", ".warning(", ".error(", ".exception("):
            assert call not in src
