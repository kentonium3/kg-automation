"""In-memory GitHub double that answers ``gh api -i`` invocations.

Plug it into the real client: ``GhClient(repo, runner=fake.run, sleep=fake.sleep,
clock=fake.clock)``, so tests exercise the real command construction, header
parsing, pagination, pacing and backoff with no network. Response bodies mirror
real ``gh api`` shapes (trimmed from ``GET repos/kentonium3/kg-automation/issues/1201``,
read-only, 2026-12-11).

Semantics modelled: label create/update/rename/delete (a rename moves the label
on every item and refuses when the target exists; a delete strips it from every
item), ``state=all`` issue listing with ``Link`` pagination, issue PATCH of the
full label set plus an optional ``type`` (rejected for pull requests, unknown
types, or labels that do not exist).

Fault injection, keyed by 1-based write ordinal (``self.write_count`` after the
increment): ``"error"`` (HTTP 500, not applied), ``"uncertain"`` (applied, then
the transport fails with no HTTP response), ``"crash"`` (raises ``SimulatedCrash``
before applying), ``"ratelimit"`` (HTTP 429 without ``Retry-After``, not applied;
repeat the entry for consecutive limits), ``"secondary"`` (HTTP 403 secondary
limit message), ``"timeout"`` (applied, then ``subprocess.TimeoutExpired`` is raised
as the real runner would on a hung ``gh``).
"""

from __future__ import annotations

import json
import re
import subprocess
import urllib.parse
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

ISSUE_TYPES = ("Task", "Bug", "Feature", "Documentation", "Research", "RFC", "Debt")

# Trimmed from a real response; values here are generic.
_LABEL_TEMPLATE: dict[str, Any] = {
    "id": 10651279722,
    "node_id": "LA_kwDOPzQt5s8AAAACet2hag",
    "url": "https://api.github.com/repos/{repo}/labels/{quoted}",
    "name": "",
    "color": "0e8a16",
    "default": False,
    "description": "",
}
_TYPE_TEMPLATE: dict[str, Any] = {
    "id": 953193764,
    "node_id": "IT_kwDOCuNl-8440JUk",
    "name": "",
    "description": "",
    "color": "yellow",
    "created_at": "2026-11-28T04:48:32Z",
    "updated_at": "2026-11-28T04:50:52Z",
    "is_enabled": True,
}


class SimulatedCrash(Exception):
    """Stands in for the process dying mid-run."""


@dataclass
class FakeItem:
    number: int
    labels: set[str]
    type: str | None = None
    state: str = "open"
    is_pr: bool = False
    title: str = "Fixture item"


@dataclass
class FakeGitHub:
    repo: str = "kentonium3/kg-automation"
    page_size: int = 7
    labels: dict[str, dict[str, str]] = field(default_factory=dict)
    items: dict[int, FakeItem] = field(default_factory=dict)
    faults: dict[int, list[str]] = field(default_factory=dict)
    now: float = 1_800_000_000.0
    sleeps: list[float] = field(default_factory=list)
    calls: list[tuple[str, str, Any]] = field(default_factory=list)
    writes: list[tuple[str, str, Any]] = field(default_factory=list)
    write_count: int = 0

    # -- builders ------------------------------------------------------------

    def add_label(self, name: str, color: str = "ededed", description: str = "") -> None:
        self.labels[name] = {"color": color, "description": description}

    def add_item(self, number: int, labels: Sequence[str], **kwargs: Any) -> FakeItem:
        for name in labels:
            if name not in self.labels:
                self.add_label(name)
        item = FakeItem(number=number, labels=set(labels), **kwargs)
        self.items[number] = item
        return item

    def fault(self, write_ordinal: int, kind: str) -> None:
        self.faults.setdefault(write_ordinal, []).append(kind)

    # -- clock -----------------------------------------------------------------

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    # -- runner ------------------------------------------------------------------

    def run(self, args: Sequence[str], stdin: bytes | None) -> tuple[int, bytes, bytes]:
        argv = list(args)
        assert argv[:3] == ["gh", "api", "-i"], argv
        method = argv[argv.index("--method") + 1]
        path = next(a for a in argv[3:] if a.startswith("repos/"))
        body = json.loads(stdin) if stdin else None
        assert ("--input" in argv) == (stdin is not None)
        self.calls.append((method, path, body))
        if method == "GET":
            return self._dispatch(method, path, body)
        self.write_count += 1
        pending = self.faults.get(self.write_count, [])
        kind = pending.pop(0) if pending else None
        if kind == "crash":
            raise SimulatedCrash(f"crash before write {self.write_count}")
        if kind == "ratelimit":
            self.write_count -= 1  # not applied: the retry reuses this ordinal
            return _http(429, {"message": "API rate limit exceeded"})
        if kind == "secondary":
            self.write_count -= 1
            return _http(403, {"message": "You have exceeded a secondary rate limit."})
        if kind == "error":
            return _http(500, {"message": "Server Error"})
        result = self._dispatch(method, path, body)
        if result[0] == 0:
            self.writes.append((method, path, body))
        if kind == "uncertain":
            return 1, b"", b"gh: connection reset by peer"
        if kind == "timeout":
            raise subprocess.TimeoutExpired(list(args), 180)
        return result

    # -- routing -------------------------------------------------------------------

    def _dispatch(self, method: str, path: str, body: Any) -> tuple[int, bytes, bytes]:
        parsed = urllib.parse.urlsplit(path)
        prefix = f"repos/{self.repo}/"
        assert parsed.path.startswith(prefix), path
        rest = parsed.path[len(prefix):]
        query = dict(urllib.parse.parse_qsl(parsed.query))
        if rest == "labels" and method == "GET":
            return self._page(path, [self._label_json(n) for n in sorted(self.labels)], query)
        if rest == "labels" and method == "POST":
            if body["name"] in self.labels:
                return _http(422, {"message": "Validation Failed"})
            self.labels[body["name"]] = {"color": body["color"], "description": body["description"]}
            return _http(201, self._label_json(body["name"]))
        match = re.fullmatch(r"labels/(.+)", rest)
        if match:
            return self._label_op(method, urllib.parse.unquote(match.group(1)), body)
        if rest == "issues" and method == "GET":
            assert query.get("state") == "all", query
            ordered = sorted(self.items.values(), key=lambda i: -i.number)
            return self._page(path, [self._item_json(i) for i in ordered], query)
        match = re.fullmatch(r"issues/(\d+)", rest)
        if match:
            item = self.items.get(int(match.group(1)))
            if item is None:
                return _http(404, {"message": "Not Found"})
            if method == "GET":
                return _http(200, self._item_json(item))
            if method == "PATCH":
                return self._patch_item(item, body)
        raise AssertionError(f"unrouted {method} {path}")

    def _label_op(self, method: str, name: str, body: Any) -> tuple[int, bytes, bytes]:
        if name not in self.labels:
            return _http(404, {"message": "Not Found"})
        if method == "DELETE":
            del self.labels[name]
            for item in self.items.values():
                item.labels.discard(name)
            return 0, b"HTTP/2.0 204 No Content\nContent-Length: 0\n\n", b""
        if method == "PATCH":
            meta = dict(self.labels[name])
            meta["color"] = body.get("color", meta["color"])
            meta["description"] = body.get("description", meta["description"])
            new_name = body.get("new_name", name)
            if new_name != name:
                if new_name in self.labels:
                    return _http(422, {"message": "Validation Failed"})
                del self.labels[name]
                for item in self.items.values():
                    if name in item.labels:
                        item.labels.discard(name)
                        item.labels.add(new_name)
            self.labels[new_name] = meta
            return _http(200, self._label_json(new_name))
        raise AssertionError(f"unrouted label {method}")

    def _patch_item(self, item: FakeItem, body: dict[str, Any]) -> tuple[int, bytes, bytes]:
        if "type" in body and (item.is_pr or body["type"] not in ISSUE_TYPES):
            return _http(422, {"message": "Validation Failed"})
        if "labels" in body:
            unknown = [n for n in body["labels"] if n not in self.labels]
            if unknown:
                return _http(422, {"message": f"unknown labels {unknown}"})
            item.labels = set(body["labels"])
        if "type" in body:
            item.type = body["type"]
        return _http(200, self._item_json(item))

    def _page(self, path: str, items: list[Any], query: dict[str, str]) -> tuple[int, bytes, bytes]:
        page = int(query.get("page", "1"))
        start = (page - 1) * self.page_size
        chunk = items[start:start + self.page_size]
        headers: dict[str, str] = {}
        if start + self.page_size < len(items):
            parsed = urllib.parse.urlsplit(path)
            nq = dict(query, page=str(page + 1))
            headers["Link"] = (
                f'<https://api.github.com/{parsed.path}?{urllib.parse.urlencode(nq)}>; rel="next"'
            )
        return _http(200, chunk, headers)

    def _label_json(self, name: str) -> dict[str, Any]:
        meta = self.labels[name]
        return dict(
            _LABEL_TEMPLATE,
            url=_LABEL_TEMPLATE["url"].format(repo=self.repo, quoted=urllib.parse.quote(name)),
            name=name, color=meta["color"], description=meta["description"],
        )

    def _item_json(self, item: FakeItem) -> dict[str, Any]:
        raw: dict[str, Any] = {
            "url": f"https://api.github.com/repos/{self.repo}/issues/{item.number}",
            "number": item.number,
            "title": item.title,
            "state": item.state,
            "state_reason": "completed" if item.state == "closed" else None,
            "labels": [self._label_json(n) for n in sorted(item.labels)],
            "type": dict(_TYPE_TEMPLATE, name=item.type) if item.type else None,
        }
        if item.is_pr:
            raw["pull_request"] = {
                "url": f"https://api.github.com/repos/{self.repo}/pulls/{item.number}",
            }
        return raw

    # -- views for assertions ---------------------------------------------------------

    def snapshot(self) -> dict[int, tuple[frozenset[str], str | None]]:
        return {n: (frozenset(i.labels), i.type) for n, i in self.items.items()}


def _http(status: int, body: Any, headers: dict[str, str] | None = None) -> tuple[int, bytes, bytes]:
    reason = {200: "OK", 201: "Created", 403: "Forbidden", 404: "Not Found",
              422: "Unprocessable Entity", 429: "Too Many Requests", 500: "Internal Server Error"}
    lines = [f"HTTP/2.0 {status} {reason.get(status, '')}", "Content-Type: application/json; charset=utf-8"]
    lines += [f"{k}: {v}" for k, v in (headers or {}).items()]
    text = "\n".join(lines) + "\n\n" + json.dumps(body)
    rc = 0 if status < 400 else 1
    return rc, text.encode(), (b"" if rc == 0 else f"gh: HTTP {status}".encode())
