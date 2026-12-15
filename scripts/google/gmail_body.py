"""Gmail message conversion: metadata reference and bounded plain text.

Pure functions over a ``users.messages.get`` payload. Nothing here logs,
prints or embeds message content in an exception. Data returned from these
functions is caller data and must not be persisted by the caller (R12 #6).
"""

from __future__ import annotations

import base64
import binascii
import logging
import re
from html.parser import HTMLParser
from typing import Any, Final

MAX_BYTES_CEILING: Final[int] = 65536
_BLOCK_TAGS: Final[frozenset[str]] = frozenset(
    {"p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}
)
_SKIP_TAGS: Final[frozenset[str]] = frozenset({"script", "style"})
_CATEGORIES: Final[dict[str, str]] = {
    "CATEGORY_PERSONAL": "primary",
    "CATEGORY_PROMOTIONS": "promotions",
    "CATEGORY_SOCIAL": "social",
    "CATEGORY_UPDATES": "updates",
    "CATEGORY_FORUMS": "forums",
}


_LONE_SURROGATE = re.compile("[\ud800-\udfff]")


def _clean(text: str) -> str:
    """Replace lone surrogates (possible from e.g. UTF-7) with U+FFFD.

    Without this, ``text.encode("utf-8")`` raises UnicodeEncodeError whose
    ``.object`` and repr retain the message content.
    """
    return _LONE_SURROGATE.sub("\ufffd", text)


# ---------------------------------------------------------------- html -> text
class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._chunks: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP_TAGS:
            self._skip_depth += 1
        elif tag in _BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
        elif tag in _BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._chunks.append(data)

    def text(self) -> str:
        return "".join(self._chunks)


def _collapse_blank_lines(text: str) -> str:
    lines = [ln.rstrip() for ln in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def html_to_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    return _collapse_blank_lines(parser.text())


# ------------------------------------------------------------------ MIME walk
def _headers(part: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    for h in part.get("headers") or []:
        name = str(h.get("name", "")).lower()
        if name and name not in out:
            out[name] = _clean(str(h.get("value", "")))
    return out


def _charset(part: dict[str, Any]) -> str:
    match = re.search(r"charset\s*=\s*\"?([A-Za-z0-9_.:-]+)",
        _headers(part).get("content-type", ""),
        re.IGNORECASE,)
    return match.group(1) if match else "utf-8"


def _decode_part(part: dict[str, Any]) -> str:
    data = (part.get("body") or {}).get("data") or ""
    try:
        raw = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
    except (binascii.Error, ValueError):
        return ""
    try:
        return raw.decode(_charset(part), errors="replace")
    except LookupError:  # unknown charset name
        return raw.decode("utf-8", errors="replace")


def _find_part(part: dict[str, Any], mime: str) -> dict[str, Any] | None:
    if str(part.get("mimeType", "")).lower() == mime and (part.get("body") or {}).get("data"):
        return part
    for child in part.get("parts") or []:
        found = _find_part(child, mime)
        if found is not None:
            return found
    return None


def _extract_text(payload: dict[str, Any]) -> tuple[str, str]:
    plain = _find_part(payload, "text/plain")
    if plain is not None:
        return _clean(_decode_part(plain)), "text/plain"
    html = _find_part(payload, "text/html")
    if html is not None:
        return _clean(html_to_text(_clean(_decode_part(html)))), "text/html→text"
    return "", "none"


def _bounded(text: str, max_bytes: int) -> tuple[str, bool, int]:
    encoded = text.encode("utf-8")
    full = len(encoded)
    if full <= max_bytes:
        return text, False, full
    return encoded[:max_bytes].decode("utf-8", errors="ignore"), True, full


# ------------------------------------------------------------- public helpers
def message_ref(msg: dict[str, Any]) -> dict[str, Any]:
    """Metadata reference; works for format=metadata and format=full payloads."""
    headers = _headers(msg.get("payload") or {})
    label_ids = [str(x) for x in msg.get("labelIds") or []]
    category = next((_CATEGORIES[x] for x in label_ids if x in _CATEGORIES), None)
    return {
        "id": msg.get("id"),
        "thread_id": msg.get("threadId"),
        "from": headers.get("from"),
        "to": headers.get("to"),
        "subject": headers.get("subject"),
        "date": headers.get("date"),
        "label_ids": label_ids,
        "category": category,
        "has_list_unsubscribe": "list-unsubscribe" in headers,
    }


def read_result(msg: dict[str, Any], max_bytes: int = MAX_BYTES_CEILING) -> dict[str, Any]:
    """message_ref plus bounded text, truncated, full_size_bytes, source_format."""
    if not isinstance(max_bytes, int) or isinstance(max_bytes, bool) or not 1 <= max_bytes <= MAX_BYTES_CEILING:
        raise ValueError(f"max_bytes must be an integer in 1..{MAX_BYTES_CEILING}")
    text, source_format = _extract_text(msg.get("payload") or {})
    bounded, truncated, full = _bounded(text, max_bytes)
    result = message_ref(msg)
    result.update(
        {
            "text": bounded,
            "truncated": truncated,
            "full_size_bytes": full,
            "source_format": source_format,
        }
    )
    return result


# ---------------------------------------------------------------- log guard
_NOISY_LOGGERS: Final[tuple[str, ...]] = (
    "googleapiclient",
    "google_auth_httplib2",
    "urllib3",
    "httplib2",
)


def install_log_guard() -> None:
    """Cap SDK loggers at WARNING and neutralise every SDK log record.

    A logger-level filter would not cover child loggers created later (for
    example ``googleapiclient.discovery``), so the guard wraps the record
    factory. Every record from the named SDK logger families or their
    children is rewritten to a fixed message carrying only the logger name
    and level; ``args``, ``exc_info``, ``exc_text`` and ``stack_info`` are
    cleared so no formatter can print a response body. No length or newline
    heuristic is used. Idempotent.
    """
    for name in _NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    previous = logging.getLogRecordFactory()
    if getattr(previous, "_gmail_log_guard", False):
        return

    def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = previous(*args, **kwargs)
        if record.name.split(".", 1)[0] in _NOISY_LOGGERS:
            record.msg = f"<suppressed sdk log: {record.name} {record.levelname}>"
            record.args = None
            record.exc_info = None
            record.exc_text = None
            record.stack_info = None
        return record

    factory._gmail_log_guard = True  # type: ignore[attr-defined]
    logging.setLogRecordFactory(factory)
