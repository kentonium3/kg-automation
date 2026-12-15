"""Tests for the Gmail helper CLI. Fixtures only: no token, no network."""

from __future__ import annotations

import ast
import base64
import copy
import json
import logging
import subprocess
import sys
import traceback
from pathlib import Path
from typing import Any

import pytest

from scripts.google import gmail_auth, gmail_helper, gmail_transport
from scripts.google.gmail_transport import GmailApiError

FIX = Path(__file__).parent / "fixtures" / "gmail"
REPO = Path(__file__).resolve().parents[2]
MARKER = "CONTENT-MARKER-5d8e"
ADDRESS = "felix@example.invalid"
MODIFY_METHODS = {"modify", "batchModify", "trash", "create"}


def load(name: str) -> dict[str, Any]:
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def marker_message(msg_id: str = "m_marker") -> dict[str, Any]:
    msg = load("plain.json")
    msg["id"] = msg_id
    msg["snippet"] = MARKER
    for h in msg["payload"]["headers"]:
        if h["name"] == "Subject":
            h["value"] = f"Subject {MARKER}"
    data = base64.urlsafe_b64encode(f"body {MARKER}\n".encode()).decode()
    msg["payload"]["body"] = {"size": 30, "data": data}
    return msg


class _Req:
    def __init__(self, fn: Any) -> None:
        self._fn = fn

    def execute(self) -> Any:
        return self._fn()


class _Resource:
    def __init__(self, svc: "FakeGmail", name: str) -> None:
        self._svc = svc
        self._name = name

    def __getattr__(self, method: str) -> Any:
        def call(**kwargs: Any) -> _Req:
            return _Req(lambda: self._svc.handle(self._name, method, kwargs))

        return call


class FakeGmail:
    """Records (resource, method, kwargs) at execute time; mirrors Gmail shapes."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, Any]]] = []
        self.store: dict[str, dict[str, Any]] = {}
        self.label_store = [
            {"id": "INBOX", "name": "INBOX", "type": "system"},
            {"id": "TRASH", "name": "TRASH", "type": "system"},
            {"id": "Label_1", "name": "Receipts", "type": "user"},
        ]
        self.profile = {"emailAddress": ADDRESS, "messagesTotal": 3}
        self.fail: dict[tuple[str, str], Exception] = {}
        self.next_page: str | None = None

    def add(self, msg: dict[str, Any]) -> None:
        self.store[msg["id"]] = copy.deepcopy(msg)

    def users(self) -> "FakeGmail":
        return self

    def __getattr__(self, name: str) -> Any:
        if name in {"messages", "threads", "labels"}:
            return lambda: _Resource(self, name)
        raise AttributeError(name)

    def getProfile(self, **kw: Any) -> _Req:  # noqa: N802
        return _Req(lambda: self.handle("users", "getProfile", kw))

    def modify_calls(self) -> list[tuple[str, str, dict[str, Any]]]:
        return [c for c in self.calls if c[1] in MODIFY_METHODS]

    def handle(self, resource: str, method: str, kw: dict[str, Any]) -> Any:
        self.calls.append((resource, method, copy.deepcopy(kw)))
        err = self.fail.get((resource, method))
        if err is not None:
            raise err
        if (resource, method) == ("users", "getProfile"):
            return dict(self.profile)
        if (resource, method) == ("messages", "list"):
            out: dict[str, Any] = {
                "messages": [{"id": i, "threadId": "t" + i} for i in self.store],
                "resultSizeEstimate": len(self.store),
            }
            if self.next_page:
                out["nextPageToken"] = self.next_page
            return out
        if (resource, method) == ("threads", "list"):
            return {"threads": [{"id": "th1", "snippet": "synthetic"}]}
        if (resource, method) == ("threads", "get"):
            return {"id": "th1", "messages": [self.store[i] for i in self.store]}
        if (resource, method) == ("messages", "get"):
            msg = self.store.get(kw["id"])
            if msg is None:
                raise _http_error(404)
            if kw.get("format") == "minimal":
                return {
                    "id": msg["id"],
                    "threadId": msg.get("threadId"),
                    "labelIds": list(msg.get("labelIds", [])),
                }
            return copy.deepcopy(msg)
        if (resource, method) == ("messages", "modify"):
            self._apply([kw["id"]], kw["body"])
            return {"id": kw["id"]}
        if (resource, method) == ("messages", "batchModify"):
            self._apply(kw["body"]["ids"], kw["body"])
            return {}
        if (resource, method) == ("messages", "trash"):
            self._apply([kw["id"]], {"addLabelIds": ["TRASH"], "removeLabelIds": ["INBOX"]})
            return {"id": kw["id"]}
        if (resource, method) == ("labels", "list"):
            return {"labels": copy.deepcopy(self.label_store)}
        if (resource, method) == ("labels", "create"):
            lab = {"id": f"Label_{len(self.label_store) + 1}", "name": kw["body"]["name"]}
            self.label_store.append(lab)
            return lab
        raise AssertionError(f"unexpected call {resource}.{method}")

    def _apply(self, ids: list[str], body: dict[str, Any]) -> None:
        for i in ids:
            cur = set(self.store[i].get("labelIds", []))
            cur |= set(body.get("addLabelIds", []))
            cur -= set(body.get("removeLabelIds", []))
            self.store[i]["labelIds"] = sorted(cur)


class _Resp:
    def __init__(self, status: int) -> None:
        self.status = status


def _http_error(status: int) -> Exception:
    """Mirror googleapiclient.errors.HttpError: .resp.status, content bytes."""

    class HttpError(Exception):
        pass

    exc = HttpError(f"HttpError {status} {MARKER}")
    exc.resp = _Resp(status)  # type: ignore[attr-defined]
    exc.content = MARKER.encode()  # type: ignore[attr-defined]
    return exc


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeGmail:
    monkeypatch.setenv("FELIX_GOOGLE_DIR", str(tmp_path / "google"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    gmail_helper._VERIFIED.clear()
    svc = FakeGmail()
    svc.add(load("plain.json"))
    svc.add(load("metadata_only.json"))
    svc.add(marker_message())
    monkeypatch.setattr(gmail_auth, "load_credentials", lambda account="personal": object())
    monkeypatch.setattr(gmail_auth, "expected_address", lambda account="personal": ADDRESS)
    monkeypatch.setattr(gmail_helper, "_build_service", lambda creds: svc)
    yield svc
    gmail_helper._VERIFIED.clear()


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    rc = gmail_helper.main(list(argv))
    cap = capsys.readouterr()
    return rc, cap.out, cap.err


def summary_of(out: str) -> dict[str, str]:
    last = out.strip().splitlines()[-1]
    assert last.startswith("SUMMARY: ")
    return dict(p.split("=", 1) for p in last[len("SUMMARY: "):].split())


def json_of(out: str) -> dict[str, Any]:
    first = out.strip().splitlines()[0]
    return json.loads(first)  # type: ignore[no-any-return]


# ------------------------------------------------------------------ list/read
def test_list_json_and_paging(fake: FakeGmail, capsys: pytest.CaptureFixture[str]) -> None:
    fake.next_page = "PAGE2"
    rc, out, err = run(capsys, "--json", "list", "--max", "10", "--page-token", "P1")
    assert rc == 0 and err == ""
    payload = json_of(out)
    assert payload["status"] == "ok" and payload["next_page_token"] == "PAGE2"
    assert {i["id"] for i in payload["items"]} == {"m_plain", "m_meta", "m_marker"}
    assert summary_of(out) == {"op": "list", "count": "3", "next_page": "yes"}
    list_call = next(c for c in fake.calls if c[:2] == ("messages", "list"))
    assert {k: v for k, v in list_call[2].items() if k != "userId"} == {"q": "in:inbox", "maxResults": 10, "pageToken": "P1"}
    get_call = next(c for c in fake.calls if c[:2] == ("messages", "get"))
    assert get_call[2]["format"] == "metadata"
    assert "List-Unsubscribe" in get_call[2]["metadataHeaders"]


def test_list_last_page_and_threads(fake: FakeGmail, capsys: pytest.CaptureFixture[str]) -> None:
    rc, out, _ = run(capsys, "list", "--threads")
    assert rc == 0
    assert summary_of(out)["next_page"] == "no"
    assert any(c[:2] == ("threads", "list") for c in fake.calls)
    assert fake.modify_calls() == []


@pytest.mark.parametrize("bad", ["0", "501", "x"])
def test_list_max_out_of_range_is_usage(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str], bad: str
) -> None:
    rc, out, err = run(capsys, "list", "--max", bad)
    assert rc == 2 and err == "ERROR: usage_error\n"
    assert fake.calls == []


def test_read_truncation_flags(fake: FakeGmail, capsys: pytest.CaptureFixture[str]) -> None:
    fake.add({**load("big_plain.json"), "id": "m_big"})
    rc, out, _ = run(capsys, "--json", "read", "--id", "m_big", "--max-bytes", "100")
    assert rc == 0
    msg = json_of(out)["message"]
    assert msg["truncated"] is True and len(msg["text"].encode()) <= 100
    s = summary_of(out)
    assert s["op"] == "read" and s["truncated"] == "true" and s["id"] == "m_big"
    assert int(s["full_size_bytes"]) == msg["full_size_bytes"] > 100
    rc, out, _ = run(capsys, "--json", "read", "--id", "m_plain")
    assert json_of(out)["message"]["truncated"] is False


def test_read_without_json_prints_only_summary(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, out, _ = run(capsys, "read", "--id", "m_marker")
    assert rc == 0
    assert len(out.strip().splitlines()) == 1 and MARKER not in out


@pytest.mark.parametrize("bad", ["../x", "a b", "x;y", ""])
def test_message_id_shape_is_enforced(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str], bad: str
) -> None:
    rc, _, err = run(capsys, "read", "--id", bad)
    assert rc == 2 and err == "ERROR: usage_error\n"


# ------------------------------------------------------------------- modify
def test_label_is_idempotent(fake: FakeGmail, capsys: pytest.CaptureFixture[str]) -> None:
    rc, out, _ = run(capsys, "--json", "label", "--id", "m_plain", "--add", "Receipts")
    assert rc == 0
    assert json_of(out)["changed"] == ["m_plain"]
    assert [c[1] for c in fake.modify_calls()] == ["modify"]
    assert fake.modify_calls()[0][2]["body"] == {
        "addLabelIds": ["Label_1"],
        "removeLabelIds": [],
    }
    fake.calls.clear()
    rc, out, _ = run(capsys, "--json", "label", "--id", "m_plain", "--add", "Receipts")
    payload = json_of(out)
    assert payload["changed"] == [] and payload["unchanged"] == ["m_plain"]
    assert fake.modify_calls() == []
    assert summary_of(out)["unchanged"] == "1"


def test_label_remove_and_batch_grouping(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, out, _ = run(
        capsys, "--json", "label", "--id", "m_plain", "m_meta", "--add", "Receipts",
        "--remove", "INBOX",
    )
    assert rc == 0 and json_of(out)["changed"] == ["m_plain", "m_meta"]
    mods = fake.modify_calls()
    assert [c[1] for c in mods] == ["batchModify"]
    assert mods[0][2]["body"]["ids"] == ["m_plain", "m_meta"]
    assert "INBOX" not in fake.store["m_plain"]["labelIds"]


def test_label_missing_name_and_create_missing(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, _, err = run(capsys, "label", "--id", "m_plain", "--add", "Brand New")
    assert rc == 2 and err == "ERROR: label_not_found\n"
    assert fake.modify_calls() == []
    rc, out, _ = run(
        capsys, "--json", "label", "--id", "m_plain", "--add", "Brand New", "--create-missing"
    )
    assert rc == 0
    assert json_of(out)["created_labels"] == ["Brand New"]
    kinds = [c[1] for c in fake.modify_calls()]
    assert kinds == ["create", "modify"]
    assert fake.modify_calls()[1][2]["body"]["addLabelIds"] == ["Label_4"]


def test_label_requires_a_delta_and_rejects_overlap(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "label", "--id", "m_plain")[0] == 2
    assert run(capsys, "label", "--id", "m_plain", "--add", "Receipts", "--remove", "Receipts")[0] == 2
    assert fake.modify_calls() == []


@pytest.mark.parametrize("name", ["TRASH", "SPAM", "DRAFT", "SENT", "trash", "Spam"])
@pytest.mark.parametrize("flag", ["--add", "--remove"])
def test_label_refuses_system_labels_by_name_with_zero_writes(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str], flag: str, name: str
) -> None:
    fake.store["m_plain"]["labelIds"] = ["INBOX", "TRASH"]
    for extra in ([], ["--create-missing"], ["--dry-run"]):
        rc, out, err = run(capsys, "label", "--id", "m_plain", flag, name, *extra)
        assert rc == 2 and err == "ERROR: system_label_forbidden\n", (flag, name, extra)
        assert fake.modify_calls() == []
    assert fake.store["m_plain"]["labelIds"] == ["INBOX", "TRASH"]


def test_label_refuses_system_label_by_resolved_id(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str]
) -> None:
    # A user-named label whose resolved ID is a forbidden system ID.
    fake.label_store.append({"id": "TRASH", "name": "Bin", "type": "user"})
    fake.label_store.append({"id": "SPAM", "name": "Junk", "type": "user"})
    for flag, name in (("--add", "Bin"), ("--remove", "Bin"), ("--add", "Junk")):
        rc, _, err = run(capsys, "label", "--id", "m_plain", flag, name)
        assert rc == 2 and err == "ERROR: system_label_forbidden\n"
    assert fake.modify_calls() == []


def test_label_user_label_and_allowed_system_labels_still_write(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str]
) -> None:
    fake.label_store.append({"id": "STARRED", "name": "STARRED", "type": "system"})
    rc, _, _ = run(capsys, "label", "--id", "m_plain", "--add", "Receipts", "STARRED")
    assert rc == 0 and fake.modify_calls() != []
    assert {"Label_1", "STARRED"} <= set(fake.store["m_plain"]["labelIds"])
    fake.calls.clear()
    rc, _, _ = run(capsys, "label", "--id", "m_plain", "--remove", "INBOX")
    assert rc == 0 and [c[1] for c in fake.modify_calls()] == ["modify"]


def test_archive_and_trash_unchanged_detection(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str]
) -> None:
    fake.store["m_meta"]["labelIds"] = ["CATEGORY_UPDATES"]  # already archived
    rc, out, _ = run(capsys, "--json", "archive", "--id", "m_plain", "m_meta")
    payload = json_of(out)
    assert rc == 0 and payload["changed"] == ["m_plain"] and payload["unchanged"] == ["m_meta"]
    assert "created_labels" not in payload
    assert [c[1] for c in fake.modify_calls()] == ["modify"]

    fake.calls.clear()
    fake.store["m_marker"]["labelIds"] = ["TRASH"]
    rc, out, _ = run(capsys, "--json", "trash", "--id", "m_marker", "m_plain")
    payload = json_of(out)
    assert payload["changed"] == ["m_plain"] and payload["unchanged"] == ["m_marker"]
    trash_calls = [c for c in fake.calls if c[1] == "trash"]
    assert len(trash_calls) == 1 and trash_calls[0][2] == {"userId": "me", "id": "m_plain"}
    fake.calls.clear()
    run(capsys, "trash", "--id", "m_plain")
    assert fake.modify_calls() == []  # now already trashed


def test_missing_message_aborts_before_any_write(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, _, err = run(capsys, "archive", "--id", "m_plain", "m_nope")
    assert rc == 1 and err == "ERROR: not_found\n"
    assert fake.modify_calls() == []


@pytest.mark.parametrize(
    "argv",
    [
        ("label", "--id", "m_plain", "m_meta", "--add", "Receipts", "--remove", "INBOX"),
        ("label", "--id", "m_plain", "--add", "New One", "--create-missing"),
        ("archive", "--id", "m_plain", "m_meta"),
        ("trash", "--id", "m_plain", "m_meta"),
    ],
    ids=["label", "label-create", "archive", "trash"],
)
def test_dry_run_makes_zero_modify_calls_and_pair_makes_them(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str], argv: tuple[str, ...]
) -> None:
    cmd, rest = argv[0], argv[1:]
    rc, out, _ = run(capsys, "--json", "--dry-run", cmd, *rest)
    assert rc == 0
    payload = json_of(out)
    assert payload["dry_run"] is True and payload["changed"]
    assert summary_of(out)["dry_run"] == "true"
    assert fake.modify_calls() == []
    assert fake.store["m_plain"]["labelIds"] == load("plain.json")["labelIds"]
    # Paired non-dry-run: same fixture, same args, real modify calls.
    rc, out, _ = run(capsys, "--json", cmd, *rest)
    assert rc == 0 and json_of(out)["dry_run"] is False
    assert fake.modify_calls() != []


def test_dry_run_flag_position_independent(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, _, _ = run(capsys, "archive", "--id", "m_plain", "--dry-run")
    assert rc == 0 and fake.modify_calls() == []


# -------------------------------------------------------- account / self-check
def test_forbidden_account_exits_2_before_any_auth_call(
    fake: FakeGmail, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    touched: list[str] = []
    monkeypatch.setattr(gmail_auth, "load_credentials", lambda *a, **k: touched.append("load"))
    monkeypatch.setattr(gmail_auth, "expected_address", lambda *a, **k: touched.append("addr"))
    for argv in (
        ["--account", "work", "list"],
        ["list", "--account", "work"],
        ["--self-check", "--account", "work"],
    ):
        rc, out, err = run(capsys, *argv)
        assert rc == 2 and err == "ERROR: account_not_allowed\n", argv
    assert touched == [] and fake.calls == []


def test_account_check_is_called_from_cli_path(
    fake: FakeGmail, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: list[str] = []
    real = gmail_auth.check_account
    monkeypatch.setattr(gmail_auth, "check_account", lambda a: (seen.append(a), real(a))[1])
    run(capsys, "list")
    assert seen and seen[0] == "personal"


def test_self_check_ok_prints_one_fixed_line(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, out, err = run(capsys, "--self-check", "--account", "personal", "--json")
    assert rc == 0 and err == ""
    assert out == "SUMMARY: op=self-check status=ok account=personal\n"
    assert [c[:2] for c in fake.calls] == [("users", "getProfile")]


def test_profile_check_runs_for_every_command_before_use(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str]
) -> None:
    fake.profile = {"emailAddress": "someone.else@example.invalid"}
    for argv in (["list"], ["read", "--id", "m_plain"], ["archive", "--id", "m_plain"],
                 ["trash", "--id", "m_plain"], ["label", "--id", "m_plain", "--add", "Receipts"],
                 ["--self-check"]):
        gmail_helper._VERIFIED.clear()
        fake.calls.clear()
        rc, out, err = run(capsys, *argv)
        assert rc == 3 and err == "ERROR: account_mismatch\n", argv
        assert [c[:2] for c in fake.calls] == [("users", "getProfile")], argv
        assert out.strip() == f"SUMMARY: op={argv[0].lstrip('-')} status=auth_failed"


def test_profile_check_is_case_insensitive_and_cached(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str]
) -> None:
    fake.profile = {"emailAddress": ADDRESS.upper()}
    run(capsys, "list")
    run(capsys, "list")
    assert sum(1 for c in fake.calls if c[1] == "getProfile") == 1


def test_unconfigured_address_is_auth_dead(
    fake: FakeGmail, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def boom(account: str = "personal") -> str:
        raise gmail_auth.GmailAuthError("address_unconfigured")

    monkeypatch.setattr(gmail_auth, "expected_address", boom)
    rc, _, err = run(capsys, "--self-check")
    assert rc == 3 and err == "ERROR: address_unconfigured\n"
    assert fake.calls == []


@pytest.mark.parametrize(
    ("status", "rc", "code"),
    [(401, 3, "unauthorized"), (503, 1, "server_error"), (429, 1, "rate_limited"),
     (403, 1, "forbidden"), (500, 1, "server_error")],
)
def test_self_check_http_failures(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str], status: int, rc: int, code: str
) -> None:
    fake.fail[("users", "getProfile")] = _http_error(status)
    got, out, err = run(capsys, "--self-check")
    assert got == rc and err == f"ERROR: {code}\n"
    assert MARKER not in out + err


def test_missing_libraries_exit_1(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gmail_helper._VERIFIED.clear()
    monkeypatch.setattr(gmail_auth, "load_credentials", lambda a="personal": object())
    monkeypatch.setattr(gmail_auth, "expected_address", lambda a="personal": ADDRESS)
    monkeypatch.setitem(sys.modules, "googleapiclient", None)  # import raises ImportError
    monkeypatch.setitem(sys.modules, "googleapiclient.discovery", None)
    rc, _, err = run(capsys, "--self-check")
    assert rc == 1 and err == "ERROR: google_libraries_missing\n"


@pytest.mark.parametrize(
    ("classification", "rc"), [("auth_dead", 3), ("transient", 1)]
)
def test_refresh_failure_inside_execute_maps_by_classification(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str], classification: str, rc: int
) -> None:
    fake.fail[("messages", "list")] = GmailApiError(0, "refresh_failed", classification)
    got, out, err = run(capsys, "list")
    assert got == rc and err == "ERROR: refresh_failed\n"
    assert out.strip().startswith("SUMMARY: op=list status=")


def test_unexpected_exception_is_fixed_code_without_text(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str]
) -> None:
    fake.fail[("messages", "list")] = RuntimeError(f"boom {MARKER}")
    rc, out, err = run(capsys, "list")
    assert rc == 1 and err == "ERROR: internal_error\n"
    assert MARKER not in out + err


def test_forbidden_call_maps_to_exit_1(
    fake: FakeGmail, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def forbidden(*a: Any, **k: Any) -> Any:
        raise gmail_transport.ForbiddenGmailCall("messages", "send")

    monkeypatch.setattr(gmail_transport, "gmail_call", forbidden)
    rc, _, err = run(capsys, "list")
    assert rc == 1 and err == "ERROR: forbidden_call\n"


# ----------------------------------------------------------- exit-code map
def _auth_error_codes() -> set[str]:
    tree = ast.parse((REPO / "scripts/google/gmail_auth.py").read_text())
    codes: set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"GmailAuthError", "GmailOperationalError",
                                 "GmailDependencyError", "GmailUsageError"}
            and node.args
            and isinstance(node.args[0], ast.Constant)
        ):
            codes.add(node.args[0].value)
    return codes


def test_every_fixed_code_has_a_documented_exit_code() -> None:
    codes = _auth_error_codes() | set(gmail_transport.ERROR_CODES)
    assert len(codes) > 20  # the scan found the real codes, not an empty set
    missing = codes - set(gmail_helper.EXIT_CODE_MAP)
    assert not missing
    assert set(gmail_helper.EXIT_CODE_MAP.values()) <= {1, 2, 3}


def test_exit_code_map_agrees_with_error_classes() -> None:
    tree = ast.parse((REPO / "scripts/google/gmail_auth.py").read_text())
    by_class = {"GmailAuthError": 3, "GmailOperationalError": 1,
                "GmailDependencyError": 1, "GmailUsageError": 2}
    checked = 0
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in by_class and node.args
                and isinstance(node.args[0], ast.Constant)):
            code = node.args[0].value
            assert gmail_helper.EXIT_CODE_MAP[code] == by_class[node.func.id], code
            checked += 1
    assert checked > 10


def test_map_check_has_positive_control() -> None:
    reduced = dict(gmail_helper.EXIT_CODE_MAP)
    reduced.pop("network")
    assert (_auth_error_codes() | set(gmail_transport.ERROR_CODES)) - set(reduced)


@pytest.mark.parametrize("code", sorted(gmail_helper.EXIT_CODE_MAP))
def test_every_code_prints_as_error_line_with_mapped_exit(
    fake: FakeGmail, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], code: str
) -> None:
    expected = gmail_helper.EXIT_CODE_MAP[code]
    klass = {3: gmail_auth.GmailAuthError, 2: gmail_auth.GmailUsageError}.get(
        expected, gmail_auth.GmailOperationalError
    )

    def boom(*a: Any, **k: Any) -> Any:
        raise klass(code)

    monkeypatch.setattr(gmail_helper, "_dispatch", boom)
    rc, out, err = run(capsys, "list")
    assert rc == expected and err == f"ERROR: {code}\n"


# ----------------------------------------------------- classifier alignment
class RefreshError(Exception):
    pass


ALIGN_INPUTS = [
    ("invalid_grant", True), ("invalid_client", True), ("unauthorized_client", True),
    ("temporarily_unavailable", False), ("server_error", False),
    ("access_denied", False), ("invalid_request", False), ("", False),
]


@pytest.mark.parametrize(("oauth_code", "dead"), ALIGN_INPUTS)
def test_refresh_classifier_tables_stay_aligned(oauth_code: str, dead: bool) -> None:
    for exc in (
        RefreshError(f"{oauth_code}: some description", {"error": oauth_code}),
        RefreshError(f"{oauth_code}: some description"),
    ):
        auth_says_dead = isinstance(
            gmail_auth.classify_refresh_error(exc, None), gmail_auth.GmailAuthError
        )
        transport_says_dead = gmail_transport._classify_refresh_error(exc) == "auth_dead"
        assert auth_says_dead == transport_says_dead == dead, oauth_code


def test_refresh_tables_have_same_dead_set() -> None:
    assert gmail_transport._REFRESH_AUTH_DEAD == {
        "invalid_grant", "invalid_client", "unauthorized_client"
    }
    assert set(gmail_auth._AUTH_DEAD_MARKERS) == set(gmail_transport._REFRESH_AUTH_DEAD)


def test_alignment_with_real_sdk_refresh_error() -> None:
    errors = pytest.importorskip("google.auth.exceptions")
    for code, dead in ALIGN_INPUTS:
        exc = errors.RefreshError(f"{code}: d", {"error": code})
        assert gmail_transport._classify_failure(exc) == (
            0, "refresh_failed", "auth_dead" if dead else "transient"
        )
        assert isinstance(
            gmail_auth.classify_refresh_error(exc, None), gmail_auth.GmailAuthError
        ) == dead


# ------------------------------------------------------- live CLI entry point
def test_log_guard_is_installed_by_main(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str]
) -> None:
    previous = logging.getLogRecordFactory()
    logging.setLogRecordFactory(logging.LogRecord)  # un-guarded baseline
    try:
        assert not getattr(logging.getLogRecordFactory(), "_gmail_log_guard", False)
        run(capsys, "list")
        assert getattr(logging.getLogRecordFactory(), "_gmail_log_guard", False)
        rec = logging.getLogger("googleapiclient.discovery").makeRecord(
            "googleapiclient.discovery", logging.WARNING, "f", 1, f"body {MARKER}", (), None
        )
        assert MARKER not in rec.getMessage()
    finally:
        logging.setLogRecordFactory(previous)


def test_subprocess_forbidden_account_touches_nothing(tmp_path: Path) -> None:
    gdir = tmp_path / "google"
    proc = subprocess.run(
        [sys.executable, "-m", "scripts.google.gmail_helper", "--account", "work", "list"],
        cwd=REPO, capture_output=True, text=True, timeout=60,
        env={"PATH": "/usr/bin:/bin", "FELIX_GOOGLE_DIR": str(gdir), "HOME": str(tmp_path),
             "PYTHONPATH": str(REPO)},
    )
    assert proc.returncode == 2
    assert proc.stderr == "ERROR: account_not_allowed\n"
    assert proc.stdout == "SUMMARY: op=list status=usage_error\n"
    assert not gdir.exists()


def test_subprocess_self_check_without_token(tmp_path: Path) -> None:
    gdir = tmp_path / "google"
    (gdir / "personal").mkdir(parents=True)
    import os

    env = {**os.environ, "FELIX_GOOGLE_DIR": str(gdir), "HOME": str(tmp_path),
           "PYTHONPATH": os.pathsep.join([str(REPO), os.environ.get("PYTHONPATH", "")])}
    proc = subprocess.run(
        [sys.executable, "-m", "scripts.google.gmail_helper", "--self-check"],
        cwd=REPO, capture_output=True, text=True, timeout=60, env=env,
    )
    probe = subprocess.run(
        [sys.executable, "-c",
         "from google.auth.transport.requests import Request;"
         "from google.oauth2.credentials import Credentials"],
        capture_output=True, env=env, timeout=60,
    )
    have_libs = probe.returncode == 0
    if have_libs:
        assert (proc.returncode, proc.stderr) == (3, "ERROR: token_missing\n")
    else:
        assert (proc.returncode, proc.stderr) == (1, "ERROR: google_libraries_missing\n")
    assert list((gdir / "personal").iterdir()) == []


# --------------------------------------------------------- content-marker sweep
COMMANDS = [
    ["list"], ["--json", "list"], ["--json", "list", "--threads"],
    ["read", "--id", "m_marker"], ["--json", "read", "--id", "m_marker"],
    ["label", "--id", "m_marker", "--add", "Receipts"],
    ["--json", "archive", "--id", "m_marker"],
    ["--json", "--dry-run", "trash", "--id", "m_marker"],
    ["--self-check"],
]


@pytest.mark.parametrize("argv", COMMANDS, ids=lambda a: " ".join(a))
def test_content_marker_never_in_stderr_logs_or_summary(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture, argv: list[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    rc, out, err = run(capsys, *argv)
    assert rc == 0
    assert MARKER not in err
    assert MARKER not in caplog.text
    assert MARKER not in out.strip().splitlines()[-1]
    json_content = argv[:2] in (["--json", "list"], ["--json", "read"])
    for line in out.splitlines()[:-1]:
        assert json_content or MARKER not in line
    for line in out.splitlines():
        assert not line.startswith("ERROR")


def test_marker_positive_controls(fake: FakeGmail, capsys: pytest.CaptureFixture[str]) -> None:
    _, out, _ = run(capsys, "--json", "list")
    assert MARKER in out.splitlines()[0]
    _, out, _ = run(capsys, "--json", "read", "--id", "m_marker")
    assert MARKER in out.splitlines()[0]


@pytest.mark.parametrize("status", [401, 403, 404, 429, 500, 503])
def test_http_error_leaves_no_content_in_output_or_chain(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str], status: int
) -> None:
    fake.fail[("messages", "list")] = _http_error(status)
    rc, out, err = run(capsys, "--json", "list")
    assert rc in (1, 3) and MARKER not in out + err
    # The transport raises outside its except block: no chained exception.
    captured: list[BaseException] = []
    try:
        gmail_transport.gmail_call(fake, "messages", "list")
    except GmailApiError as exc:
        captured.append(exc)
    assert captured
    exc = captured[0]
    assert exc.__cause__ is None and exc.__context__ is None
    rendered = repr(exc) + str(exc) + "".join(traceback.format_exception(exc))
    assert MARKER not in rendered


def test_stderr_is_only_error_lines(
    fake: FakeGmail, capsys: pytest.CaptureFixture[str]
) -> None:
    for argv in (["list", "--max", "0"], ["--account", "x", "list"], ["bogus"], []):
        rc, out, err = run(capsys, *argv)
        assert rc == 2
        assert err.splitlines() and all(
            ln.startswith("ERROR: ") and ln[7:] in gmail_helper.EXIT_CODE_MAP
            for ln in err.splitlines()
        )
