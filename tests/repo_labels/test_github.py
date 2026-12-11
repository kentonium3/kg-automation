"""Tests for scripts.repo_labels.github: command construction, parsing, pacing, backoff."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Sequence
from typing import Any

import pytest

from scripts.repo_labels.github import (
    Backoff,
    GhClient,
    GhError,
    GhTransportError,
    Pacer,
    RateLimitExhausted,
    parse_include_output,
    redact,
)
from tests.repo_labels.fake_github import FakeGitHub


class ScriptedRunner:
    """Returns canned ``gh api -i`` outputs in order and records every call."""

    def __init__(self, responses: list[tuple[int, bytes, bytes]]) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[list[str], bytes | None]] = []

    def __call__(self, args: Sequence[str], stdin: bytes | None) -> tuple[int, bytes, bytes]:
        self.calls.append((list(args), stdin))
        return self.responses.pop(0)


def http(status: int, body: Any = None, headers: dict[str, str] | None = None) -> tuple[int, bytes, bytes]:
    lines = [f"HTTP/2.0 {status} X"] + [f"{k}: {v}" for k, v in (headers or {}).items()]
    text = "\r\n".join(lines) + "\r\n\r\n" + ("" if body is None else json.dumps(body))
    return (0 if status < 400 else 1), text.encode(), b""


class Clock:
    def __init__(self) -> None:
        self.now = 1_000.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def client(runner: ScriptedRunner, clock: Clock, **kwargs: Any) -> GhClient:
    return GhClient("o/r", runner=runner, sleep=clock.sleep, clock=clock, **kwargs)


def test_command_construction_uses_arg_list_and_stdin_for_body() -> None:
    clock = Clock()
    runner = ScriptedRunner([http(200, {"number": 5, "labels": [], "state": "open"})])
    client(runner, clock, min_interval=0).patch_issue(5, ["P2", "area/docs"], type="Bug")
    args, stdin = runner.calls[0]
    assert args[:5] == ["gh", "api", "-i", "--method", "PATCH"]
    assert "repos/o/r/issues/5" in args
    assert args[-2:] == ["--input", "-"]
    assert json.loads(stdin or b"") == {"labels": ["P2", "area/docs"], "type": "Bug"}
    assert not any("token" in a.lower() for a in args)


def test_patch_without_type_omits_type() -> None:
    runner = ScriptedRunner([http(200, {})])
    client(runner, Clock(), min_interval=0).patch_issue(7, ["P1"])
    assert json.loads(runner.calls[0][1] or b"") == {"labels": ["P1"]}


def test_label_names_are_url_quoted() -> None:
    runner = ScriptedRunner([http(200, {}), http(204)])
    gh = client(runner, Clock(), min_interval=0)
    gh.update_label("won't fix", new_name="wontfix")
    gh.delete_label("spec: ready")
    assert "repos/o/r/labels/won%27t%20fix" in runner.calls[0][0]
    assert "repos/o/r/labels/spec%3A%20ready" in runner.calls[1][0]
    assert runner.calls[1][1] is None


def test_get_requests_have_no_body() -> None:
    runner = ScriptedRunner([http(200, {"number": 1, "labels": [{"name": "P1"}], "state": "open",
                                         "type": {"name": "Bug"}})])
    item = client(runner, Clock()).get_issue(1)
    assert (item.kind, item.labels, item.type) == ("issue", frozenset({"P1"}), "Bug")
    assert "--input" not in runner.calls[0][0]


def test_parse_include_output_handles_crlf_and_empty_body() -> None:
    resp = parse_include_output(http(204, None, {"X-Ratelimit-Remaining": "10"})[1])
    assert resp is not None and resp.status == 204 and resp.body is None
    assert resp.headers["x-ratelimit-remaining"] == "10"
    assert parse_include_output(b"gh: not logged in") is None


def test_transport_failure_raises_without_status() -> None:
    runner = ScriptedRunner([(1, b"", b"gh: connection reset")])
    with pytest.raises(GhError) as exc:
        client(runner, Clock()).get_issue(1)
    assert exc.value.status is None


def test_http_error_raises_with_status() -> None:
    runner = ScriptedRunner([http(404, {"message": "Not Found"})])
    with pytest.raises(GhError) as exc:
        client(runner, Clock()).get_issue(1)
    assert exc.value.status == 404


def test_backoff_schedule_without_retry_after_is_exponential_and_capped() -> None:
    b = Backoff()
    assert [b.delay(i, {}, 0.0) for i in range(7)] == [30, 60, 120, 240, 480, 900, 900]


def test_backoff_honours_retry_after_and_reset() -> None:
    b = Backoff()
    assert b.delay(3, {"retry-after": "12"}, 0.0) == 12.0
    assert b.delay(0, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1100"}, 1000.0) == 101.0
    assert b.delay(0, {"retry-after": "99999"}, 0.0) == 900.0


def test_429_without_retry_after_backs_off_then_succeeds() -> None:
    clock = Clock()
    runner = ScriptedRunner([http(429, {"message": "slow down"}), http(429, {}), http(200, {})])
    client(runner, clock, min_interval=0).create_label("P1", "d93f0b", "x")
    assert clock.sleeps == [30.0, 60.0]
    assert len(runner.calls) == 3


def test_secondary_limit_403_is_retried() -> None:
    clock = Clock()
    runner = ScriptedRunner([
        http(403, {"message": "You have exceeded a secondary rate limit."}),
        http(200, {}),
    ])
    client(runner, clock, min_interval=0).create_label("P1", "d93f0b", "x")
    assert clock.sleeps == [30.0]


def test_plain_403_is_not_retried() -> None:
    runner = ScriptedRunner([http(403, {"message": "Resource not accessible by integration"})])
    with pytest.raises(GhError) as exc:
        client(runner, Clock(), min_interval=0).create_label("P1", "d93f0b", "x")
    assert not isinstance(exc.value, RateLimitExhausted)


def test_bounded_retries_raise_rate_limit_exhausted() -> None:
    clock = Clock()
    runner = ScriptedRunner([http(429, {})] * 3)
    gh = client(runner, clock, min_interval=0, backoff=Backoff(retries=2))
    with pytest.raises(RateLimitExhausted):
        gh.create_label("P1", "d93f0b", "x")
    assert len(runner.calls) == 3
    assert clock.sleeps == [30.0, 60.0]


def test_pacer_enforces_min_interval_between_writes_only() -> None:
    clock = Clock()
    runner = ScriptedRunner([http(200, {}), http(200, {"number": 1, "labels": [], "state": "open"}),
                             http(200, {})])
    gh = client(runner, clock, min_interval=2.0)
    gh.create_label("a", "000000", "x")
    gh.get_issue(1)
    gh.create_label("b", "000000", "x")
    assert clock.sleeps == [2.0]


def test_pacer_does_not_sleep_when_interval_elapsed() -> None:
    clock = Clock()
    pacer = Pacer(2.0, sleep=clock.sleep, clock=clock)
    pacer.wait()
    clock.now += 5
    pacer.wait()
    assert clock.sleeps == []


def test_pagination_is_exhaustive_and_marks_pull_requests() -> None:
    fake = FakeGitHub(page_size=3)
    for n in range(1, 11):
        fake.add_item(n, ["P2-bug"], is_pr=(n % 4 == 0))
    gh = GhClient(fake.repo, runner=fake.run, sleep=fake.sleep, clock=fake.clock)
    items = list(gh.iter_issues())
    assert sorted(i.number for i in items) == list(range(1, 11))
    assert {i.number for i in items if i.kind == "pull"} == {4, 8}
    assert sum(1 for c in fake.calls if c[0] == "GET") == 4


def test_pagination_rejects_foreign_link() -> None:
    runner = ScriptedRunner([http(200, [], {"Link": '<https://evil.example/x>; rel="next"'})])
    with pytest.raises(GhError):
        list(client(runner, Clock()).iter_issues())


def test_redact_removes_token_shapes() -> None:
    text = "failed ghp_abcdefghijklmnopqrstuvwxyz0123 and Bearer abcdefghijklmnop"
    out = redact(text)
    assert "ghp_" not in out and "abcdefghijklmnop" not in out


def test_invalid_repository_rejected() -> None:
    with pytest.raises(ValueError):
        GhClient("not a repo")


@pytest.mark.parametrize("exc", [subprocess.TimeoutExpired(["gh"], 180), FileNotFoundError("gh"),
                                 PermissionError("gh")])
def test_runner_exceptions_become_transport_errors(exc: BaseException) -> None:
    def runner(args: Sequence[str], stdin: bytes | None) -> tuple[int, bytes, bytes]:
        raise exc

    with pytest.raises(GhTransportError) as caught:
        GhClient("o/r", runner=runner, min_interval=0).patch_issue(1, ["P1"])
    assert isinstance(caught.value, GhError) and caught.value.status is None
