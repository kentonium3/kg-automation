"""Thin ``gh api`` client for the label migration: labels, issues and pacing.

Every call shells out to ``gh api -i`` (argument list, never a shell) and relies
on the caller's existing ``gh`` session; no token is read, passed, printed or
logged here. Writes are paced (``Pacer``) and rate-limit responses (403/429 and
secondary-limit messages) are retried with exponential backoff, honouring
``Retry-After`` and ``x-ratelimit-reset`` when present, up to a bounded number
of attempts, after which :class:`RateLimitExhausted` is raised.
"""

from __future__ import annotations

import json
import re
import subprocess
import time
import urllib.parse
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any

API_ROOT = "https://api.github.com/"
MAX_PAGES = 1000

#: ``runner(args, stdin_bytes) -> (returncode, stdout, stderr)``.
Runner = Callable[[Sequence[str], bytes | None], tuple[int, bytes, bytes]]

_SECRET = re.compile(
    r"(gh[pousr]_[A-Za-z0-9_]{10,}|github_pat_[A-Za-z0-9_]{10,}|(?i:bearer|token)\s+[A-Za-z0-9_.\-]{10,})"
)


def redact(text: str) -> str:
    """Remove anything shaped like a GitHub token from a message."""
    return _SECRET.sub("[redacted]", text)


class GhError(RuntimeError):
    """A ``gh api`` call failed. ``status`` is the HTTP status, or None for transport failure."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(redact(message))
        self.status = status


class GhTransportError(GhError):
    """``gh`` produced no HTTP response (timeout, missing binary, OS error, dropped
    connection). A write may or may not have reached GitHub: callers re-read."""

    def __init__(self, message: str) -> None:
        super().__init__(message, None)


class RateLimitExhausted(GhError):
    """Rate limited on every bounded retry; the caller should stop and resume later."""


@dataclass(frozen=True)
class Item:
    """An issue or pull request as the migration sees it."""

    number: int
    kind: str  # "issue" | "pull"
    state: str
    labels: frozenset[str]
    type: str | None

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> Item:
        issue_type = raw.get("type")
        return cls(
            number=int(raw["number"]),
            kind="pull" if raw.get("pull_request") is not None else "issue",
            state=str(raw.get("state", "")),
            labels=frozenset(lab["name"] for lab in raw.get("labels") or []),
            type=issue_type.get("name") if isinstance(issue_type, dict) else None,
        )


class Pacer:
    """Enforces a minimum interval between writes."""

    def __init__(
        self,
        min_interval: float = 2.0,
        *,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if min_interval < 0:
            raise ValueError("min_interval must be >= 0")
        self.min_interval = min_interval
        self._sleep = sleep
        self._clock = clock
        self._last: float | None = None

    def wait(self) -> None:
        if self._last is not None:
            remaining = self.min_interval - (self._clock() - self._last)
            if remaining > 0:
                self._sleep(remaining)
        self._last = self._clock()


@dataclass(frozen=True)
class Backoff:
    """Exponential backoff schedule for rate-limited calls."""

    base: float = 30.0
    cap: float = 900.0
    retries: int = 6

    def delay(self, attempt: int, headers: dict[str, str], now: float) -> float:
        """Seconds to wait before retry number ``attempt`` (0-based)."""
        retry_after = headers.get("retry-after")
        if retry_after is not None:
            try:
                return min(max(float(retry_after), 1.0), self.cap)
            except ValueError:
                pass
        if headers.get("x-ratelimit-remaining") == "0" and "x-ratelimit-reset" in headers:
            try:
                return min(max(float(headers["x-ratelimit-reset"]) - now + 1.0, 1.0), self.cap)
            except ValueError:
                pass
        return min(self.base * (2**attempt), self.cap)


def _default_runner(args: Sequence[str], stdin: bytes | None) -> tuple[int, bytes, bytes]:
    proc = subprocess.run(
        list(args), input=stdin, capture_output=True, check=False, timeout=180
    )
    return proc.returncode, proc.stdout, proc.stderr


@dataclass(frozen=True)
class Response:
    status: int
    headers: dict[str, str]
    body: Any


def parse_include_output(stdout: bytes) -> Response | None:
    """Parse ``gh api -i`` output (status line, headers, blank line, body)."""
    text = stdout.decode("utf-8", errors="replace")
    if not text.startswith("HTTP/"):
        return None
    head, sep, body = text.replace("\r\n", "\n").partition("\n\n")
    lines = head.split("\n")
    try:
        status = int(lines[0].split()[1])
    except (IndexError, ValueError):
        return None
    headers: dict[str, str] = {}
    for line in lines[1:]:
        key, colon, value = line.partition(":")
        if colon:
            headers[key.strip().lower()] = value.strip()
    parsed: Any = None
    if sep and body.strip():
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError:
            parsed = body
    return Response(status=status, headers=headers, body=parsed)


def _next_link(headers: dict[str, str]) -> str | None:
    for part in headers.get("link", "").split(","):
        match = re.match(r'\s*<([^>]+)>\s*;\s*rel="next"', part)
        if match:
            url = match.group(1)
            if not url.startswith(API_ROOT):
                raise GhError("pagination link outside api.github.com")
            return url[len(API_ROOT):]
    return None


def _is_rate_limited(resp: Response) -> bool:
    if resp.status == 429:
        return True
    if resp.status != 403:
        return False
    if resp.headers.get("x-ratelimit-remaining") == "0" or "retry-after" in resp.headers:
        return True
    message = resp.body.get("message", "") if isinstance(resp.body, dict) else str(resp.body or "")
    return "rate limit" in message.lower()


class GhClient:
    """Repository-scoped label and issue operations over ``gh api``."""

    def __init__(
        self,
        repo: str,
        *,
        runner: Runner | None = None,
        min_interval: float = 2.0,
        backoff: Backoff | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
            raise ValueError(f"invalid repository {repo!r}")
        self.repo = repo
        self._run = runner or _default_runner
        self._sleep = sleep
        self._clock = clock
        self.backoff = backoff or Backoff()
        self.pacer = Pacer(min_interval, sleep=sleep, clock=clock)

    # -- transport -------------------------------------------------------------

    def command(self, method: str, path: str, has_body: bool) -> list[str]:
        args = [
            "gh", "api", "-i", "--method", method,
            "-H", "Accept: application/vnd.github+json",
            "-H", "X-GitHub-Api-Version: 2022-11-28",
            path,
        ]
        if has_body:
            args += ["--input", "-"]
        return args

    def request(self, method: str, path: str, body: Any = None) -> Response:
        write = method != "GET"
        payload = None if body is None else json.dumps(body).encode()
        args = self.command(method, path, payload is not None)
        for attempt in range(self.backoff.retries + 1):
            if write:
                self.pacer.wait()
            try:
                rc, stdout, stderr = self._run(args, payload)
            except subprocess.TimeoutExpired as exc:
                raise GhTransportError(
                    f"gh api {method} {path} timed out after {exc.timeout}s"
                ) from None
            except OSError as exc:
                raise GhTransportError(
                    f"gh api {method} {path} could not run gh: {type(exc).__name__}"
                ) from None
            resp = parse_include_output(stdout)
            if resp is None:
                detail = stderr.decode("utf-8", errors="replace").strip()[:300]
                raise GhTransportError(f"gh api {method} {path} failed (exit {rc}): {detail}")
            if 200 <= resp.status < 300:
                return resp
            if _is_rate_limited(resp):
                if attempt >= self.backoff.retries:
                    break
                self._sleep(self.backoff.delay(attempt, resp.headers, self._clock()))
                continue
            message = resp.body.get("message", "") if isinstance(resp.body, dict) else ""
            raise GhError(f"gh api {method} {path}: HTTP {resp.status} {message}".rstrip(), resp.status)
        raise RateLimitExhausted(
            f"gh api {method} {path}: rate limited after {self.backoff.retries} retries", 429
        )

    def paginate(self, path: str) -> Iterator[dict[str, Any]]:
        """Follow ``Link: rel=next`` until exhausted (no page cap short of a cycle guard)."""
        current: str | None = path
        seen: set[str] = set()
        while current is not None:
            if current in seen or len(seen) >= MAX_PAGES:
                raise GhError(f"pagination did not terminate for {path}")
            seen.add(current)
            resp = self.request("GET", current)
            if not isinstance(resp.body, list):
                raise GhError(f"expected a JSON array from {current}")
            yield from resp.body
            current = _next_link(resp.headers)

    # -- labels ----------------------------------------------------------------

    def _label_path(self, name: str) -> str:
        return f"repos/{self.repo}/labels/{urllib.parse.quote(name, safe='')}"

    def list_labels(self) -> list[dict[str, str]]:
        return [
            {"name": raw["name"], "color": str(raw.get("color", "")).lower(),
             "description": raw.get("description") or ""}
            for raw in self.paginate(f"repos/{self.repo}/labels?per_page=100")
        ]

    def create_label(self, name: str, color: str, description: str) -> None:
        self.request("POST", f"repos/{self.repo}/labels",
                     {"name": name, "color": color, "description": description})

    def update_label(
        self,
        name: str,
        new_name: str | None = None,
        color: str | None = None,
        description: str | None = None,
    ) -> None:
        body: dict[str, str] = {}
        if new_name is not None:
            body["new_name"] = new_name
        if color is not None:
            body["color"] = color
        if description is not None:
            body["description"] = description
        self.request("PATCH", self._label_path(name), body)

    def delete_label(self, name: str) -> None:
        self.request("DELETE", self._label_path(name))

    # -- issues and pull requests -----------------------------------------------

    def iter_issues(self) -> Iterator[Item]:
        for raw in self.paginate(f"repos/{self.repo}/issues?state=all&per_page=100"):
            yield Item.from_api(raw)

    def get_issue(self, number: int) -> Item:
        resp = self.request("GET", f"repos/{self.repo}/issues/{int(number)}")
        if not isinstance(resp.body, dict):
            raise GhError(f"expected a JSON object for issue {number}")
        return Item.from_api(resp.body)

    def patch_issue(self, number: int, labels: Sequence[str], type: str | None = None) -> None:
        """One write: the full label set and, only when given, the issue type by name."""
        body: dict[str, Any] = {"labels": list(labels)}
        if type is not None:
            body["type"] = type
        self.request("PATCH", f"repos/{self.repo}/issues/{int(number)}", body)
