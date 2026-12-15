"""AST enforcement of the no-send property (FR-006, R12 #9, #12).

Threat model: an accidental or careless FUTURE change (by a human or an agent)
that adds a send/draft/delete/thread-mutation path or bypasses the transport.
This is a tripwire for that, not a defence against a determined adversary who
can edit the test as well. The runtime allowlist in ``gmail_transport`` is the
second, independent layer.

``scan`` parses a module and reports forbidden Gmail API names, dynamic
attribute access, raw-transport imports and client construction outside the
two permitted places. The forbidden list lives only in this test file.
"""

from __future__ import annotations

import ast
import shutil
from pathlib import Path

import pytest

from scripts.google import gmail_transport

GOOGLE_DIR = Path(__file__).resolve().parents[2] / "scripts" / "google"
GMAIL_MODULES = sorted(GOOGLE_DIR.glob("gmail_*.py"))

FORBIDDEN_NAMES = {
    "send", "drafts", "delete", "batchDelete", "insert", "import_", "untrash",
}
FORBIDDEN_STRINGS = {
    "send", "drafts", "delete", "batchdelete", "import", "insert", "untrash",
}
BANNED_IMPORT_ROOTS = {
    "httplib2", "requests", "urllib", "urllib3", "http", "socket", "ssl",
    "aiohttp", "httpx", "subprocess", "ctypes", "importlib",
    "builtins", "operator", "functools",
}
DYNAMIC_NAMES = {"eval", "exec", "__import__", "compile"}
# Banned outright (any reference). ``getattr`` alone is tolerated, but only as a
# direct call with a literal string name; any other reference is flagged.
BANNED_ACCESSORS = {
    "setattr", "delattr", "attrgetter", "methodcaller", "__getattribute__",
    "vars", "globals", "locals", "__builtins__",
}
ATTR_ACCESSORS = {"getattr"}
# getattr is banned outright in the helper and the transport. In the two
# modules that still read optional SDK attributes, only these literal names.
GETATTR_ALLOWED = {
    "gmail_auth.py": {"args", "response", "status", "status_code", "granted_scopes"},
    "gmail_body.py": {"_gmail_log_guard"},
}
DISPATCH_FUNC = "gmail_call"
DISPATCH_TABLE = "_DISPATCH"


def _func_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def scan(path: Path) -> list[str]:
    """Return a list of findings for ``path`` (empty means clean)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    module = path.name
    findings: list[str] = []

    def add(node: ast.AST, msg: str) -> None:
        findings.append(f"{module}:{getattr(node, 'lineno', 0)}: {msg}")

    def in_build_service(stack: list[str]) -> bool:
        return module == "gmail_helper.py" and "_build_service" in stack

    def visit(node: ast.AST, stack: list[str]) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            stack = [*stack, node.name]
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and t.id == DISPATCH_TABLE for t in targets):
                stack = [*stack, "<" + DISPATCH_TABLE + ">"]
        if _func_name(node) in BANNED_ACCESSORS and isinstance(node, (ast.Name, ast.Attribute)):
            add(node, f"banned accessor {_func_name(node)}")
        # getattr may only appear as a direct call (checked below); a bare
        # reference such as ``pick = getattr`` is an alias.
        if isinstance(node, ast.Name) and node.id == "getattr" and not getattr(node, "_is_callee", False):
            add(node, "getattr referenced other than as a direct call")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            node.func._is_callee = True  # type: ignore[attr-defined]
        # In the dispatch table every users().R().M chain must be allowlisted.
        if (
            "<" + DISPATCH_TABLE + ">" in stack
            and module == "gmail_transport.py"
            and isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Attribute)
        ):
            inner = node.value.func
            resources = {r for r, _ in gmail_transport.ALLOWED_CALLS if r != "users"}
            if inner.attr == "users":
                # users().<resource> is checked one level up; anything else is
                # a users-level method and must itself be allowlisted.
                pair = None if node.attr in resources else ("users", node.attr)
            elif (
                isinstance(inner.value, ast.Call)
                and isinstance(inner.value.func, ast.Attribute)
                and inner.value.func.attr == "users"
            ):
                pair = (inner.attr, node.attr)
            else:
                pair = None
            if pair is not None and pair not in gmail_transport.ALLOWED_CALLS:
                add(node, f"dispatch chain {pair} not in allowlist")
        # 1. forbidden identifiers
        if isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_NAMES:
            add(node, f"forbidden attribute .{node.attr}")
        if isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            add(node, f"forbidden name {node.id}")
        # 2. forbidden string literals
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            low = node.value.strip().lower()
            if low in FORBIDDEN_STRINGS or "/send" in low:
                add(node, f"forbidden string literal {node.value!r}")
        # 3. dynamic attribute access / code execution
        if isinstance(node, ast.Call):
            name = _func_name(node.func)
            if name in ATTR_ACCESSORS:
                arg = node.args[1] if len(node.args) > 1 else None
                allowed = GETATTR_ALLOWED.get(module, set())
                if not (
                    isinstance(arg, ast.Constant)
                    and isinstance(arg.value, str)
                    and arg.value in allowed
                ):
                    add(node, f"getattr not permitted here ({module})")
            if name in DYNAMIC_NAMES and isinstance(node.func, ast.Name):
                add(node, f"dynamic code via {name}")
        if isinstance(node, ast.BinOp) and any(
            isinstance(c, ast.Constant) and isinstance(c.value, str)
            for c in (node.left, node.right)
        ):
            # string concatenation/formatting inside any accessor call is caught
            # by rule 3 (non-literal name); bare concatenation is allowed.
            pass
        # 4. raw transport imports
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in BANNED_IMPORT_ROOTS:
                    add(node, f"banned import {alias.name}")
                if alias.name.split(".")[0] == "googleapiclient" and not in_build_service(stack):
                    add(node, "googleapiclient import outside _build_service")
        if isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".")[0]
            if root in BANNED_IMPORT_ROOTS:
                add(node, f"banned import from {node.module}")
            if root == "googleapiclient" and not in_build_service(stack):
                add(node, "googleapiclient import outside _build_service")
        # 5. client construction / traversal
        if _func_name(node) == "build" and isinstance(node, (ast.Name, ast.Attribute)):
            if not in_build_service(stack):
                add(node, "client build outside _build_service")
        if isinstance(node, ast.Attribute) and node.attr == "users":
            if not (module == "gmail_transport.py" and "<" + DISPATCH_TABLE + ">" in stack):
                add(node, ".users() outside the transport dispatch table")
        if isinstance(node, ast.Attribute) and node.attr == "execute":
            if not (module == "gmail_transport.py" and DISPATCH_FUNC in stack):
                add(node, f".execute() outside {DISPATCH_FUNC}")
        for child in ast.iter_child_nodes(node):
            visit(child, stack)

    visit(tree, [])
    if module == "gmail_transport.py":
        _check_dispatch_shape(tree, findings)
    return findings


def _is_users_chain(node: ast.AST, recv: str) -> bool:
    """``<recv>.users()`` exactly."""
    return (
        isinstance(node, ast.Call)
        and not node.args
        and not node.keywords
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "users"
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == recv
    )


def _builder_pair(lam: ast.AST) -> tuple[str, str] | None:
    """(resource, method) if ``lam`` is exactly ``lambda s, kw: s.users()[.R()].M(...)``."""
    if not (isinstance(lam, ast.Lambda) and len(lam.args.args) == 2):
        return None
    recv = lam.args.args[0].arg
    kwname = lam.args.args[1].arg
    call = lam.body
    if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)):
        return None
    for kw in call.keywords:  # only userId="me" and **kw
        ok_me = (
            kw.arg == "userId"
            and isinstance(kw.value, ast.Constant)
            and kw.value.value == "me"
        )
        ok_splat = kw.arg is None and isinstance(kw.value, ast.Name) and kw.value.id == kwname
        if not (ok_me or ok_splat):
            return None
    if call.args:
        return None
    method, inner = call.func.attr, call.func.value
    if _is_users_chain(inner, recv):
        return ("users", method)
    if (
        isinstance(inner, ast.Call)
        and not inner.args
        and not inner.keywords
        and isinstance(inner.func, ast.Attribute)
        and _is_users_chain(inner.func.value, recv)
    ):
        return (inner.func.attr, method)
    return None


def _check_dispatch_shape(tree: ast.AST, findings: list[str]) -> None:
    """Every _DISPATCH value must be a direct chain matching its own key."""
    found = False
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        if not any(isinstance(t, ast.Name) and t.id == DISPATCH_TABLE for t in targets):
            continue
        found = True
        if not isinstance(node.value, ast.Dict):
            findings.append(f"gmail_transport.py:{node.lineno}: _DISPATCH is not a dict literal")
            continue
        for key, value in zip(node.value.keys, node.value.values):
            line = getattr(value, "lineno", node.lineno)
            try:
                key_pair = ast.literal_eval(key) if key is not None else None
            except ValueError:
                key_pair = None
            chain = _builder_pair(value)
            if chain is None:
                findings.append(f"gmail_transport.py:{line}: dispatch builder is not a direct chain")
            elif key_pair != chain:
                findings.append(
                    f"gmail_transport.py:{line}: dispatch key {key_pair} != chain {chain}"
                )
    if not found:
        findings.append("gmail_transport.py: _DISPATCH not found")


# ---------------------------------------------------------------- real modules
def test_gmail_modules_discovered() -> None:
    names = {p.name for p in GMAIL_MODULES}
    assert {"gmail_auth.py", "gmail_body.py", "gmail_transport.py", "gmail_helper.py"} <= names


@pytest.mark.parametrize("path", GMAIL_MODULES, ids=lambda p: p.name)
def test_gmail_module_is_clean(path: Path) -> None:
    assert scan(path) == []


def test_transport_allowlist_has_no_forbidden_or_thread_mutation() -> None:
    for resource, method in gmail_transport.ALLOWED_CALLS:
        assert method not in FORBIDDEN_NAMES
        assert not (resource == "threads" and method in {"modify", "trash", "delete"})
    assert ("messages", "trash") in gmail_transport.ALLOWED_CALLS


# -------------------------------------------------------------- positive controls
def _planted(tmp_path: Path, src_name: str, extra: str) -> Path:
    src = GOOGLE_DIR / src_name
    dst = tmp_path / src_name
    shutil.copy(src, dst)
    with dst.open("a", encoding="utf-8") as fh:
        fh.write("\n" + extra + "\n")
    return dst


def test_unplanted_copies_are_clean(tmp_path: Path) -> None:
    for name in ("gmail_helper.py", "gmail_transport.py", "gmail_auth.py", "gmail_body.py"):
        copy = tmp_path / name
        shutil.copy(GOOGLE_DIR / name, copy)
        assert scan(copy) == [], name


PLANTS = {
    "send_call": 'service.users().messages().send(userId="me", body={}).execute()',
    "getattr_concat": 'getattr(svc, "se" + "nd")',
    "getattr_variable": "name = 'x'\ngetattr(svc, name)",
    "urllib_import": (
        "import urllib.request\n"
        'urllib.request.urlopen("https://gmail.googleapis.com/gmail/v1/users/me/x", data=b"x")'
    ),
    "drafts": "service.users().drafts()",
    "delete_method": "svc.messages().delete(id='x')",
    "batch_delete_string": "KIND = 'batchDelete'",
    "send_url_string": "URL = 'https://gmail.googleapis.com/gmail/v1/users/me/messages/send'",
    "untrash": "svc.untrash(id='x')",
    "import_string": "KIND = 'import'",
    "requests_import": "import requests",
    "http_client": "from http.client import HTTPSConnection",
    "socket_import": "import socket",
    "exec_call": "exec('1')",
    "execute_outside_transport": "req.execute()",
    "builtins_alias_join": (
        "from builtins import getattr as pick\n"
        "def bypass(svc):\n"
        "    return pick(svc.users().messages(), ''.join(('se', 'nd')))(userId='me', body={}).execute()"
    ),
    "getattr_alias_assign": "pick = getattr\npick(svc, 'x')",
    "operator_attrgetter": "import operator\noperator.attrgetter('x')",
    "methodcaller_import": "from operator import methodcaller",
    "functools_import": "import functools",
    "getattr_plain_in_helper": "getattr(svc, 'x', None)",
    "setattr_call": "setattr(svc, 'x', 1)",
    "threads_modify_in_function": (
        "def sneaky(svc):\n    return svc.users().threads().modify(userId='me', id='x', body={}).execute()"
    ),
    "build_outside": "from googleapiclient.discovery import build\nbuild('gmail','v1')",
}


@pytest.mark.parametrize("plant", sorted(PLANTS))
@pytest.mark.parametrize("module", ["gmail_helper.py", "gmail_transport.py"])
def test_planted_violation_is_caught(tmp_path: Path, module: str, plant: str) -> None:
    target = _planted(tmp_path, module, PLANTS[plant])
    findings = scan(target)
    assert findings, f"{plant} planted in {module} was not detected"


def test_planted_send_in_helper_names_the_attribute(tmp_path: Path) -> None:
    findings = scan(_planted(tmp_path, "gmail_helper.py", PLANTS["send_call"]))
    assert any(".send" in f for f in findings)


def test_transport_dispatch_chain_check_catches_thread_modify_entry(tmp_path: Path) -> None:
    # Someone adds a forbidden lambda INSIDE the dispatch table itself.
    src = (GOOGLE_DIR / "gmail_transport.py").read_text(encoding="utf-8")
    needle = '    ("labels", "list"):'
    assert needle in src
    bad = src.replace(
        needle,
        '    ("threads", "modify"): lambda s, kw: s.users().threads().modify(userId="me", **kw),\n'
        + needle,
        1,
    )
    target = tmp_path / "gmail_transport.py"
    target.write_text(bad, encoding="utf-8")
    assert any("not in allowlist" in f for f in scan(target))


_MODIFY_LINE = 's.users().messages().modify(userId="me", **kw)'


def _transport_with(tmp_path: Path, old: str, new: str) -> Path:
    src = (GOOGLE_DIR / "gmail_transport.py").read_text(encoding="utf-8")
    assert src.count(old) == 1, old
    target = tmp_path / "gmail_transport.py"
    target.write_text(src.replace(old, new), encoding="utf-8")
    return target


@pytest.mark.parametrize(
    ("label", "replacement"),
    [
        # the reviewer's plant: literal getattr to another resource's method
        ("getattr_literal", 'getattr(s.users().threads(), "modify")(userId="me", **kw)'),
        ("key_chain_mismatch", 's.users().messages().get(userId="me", **kw)'),
        ("resource_mismatch", 's.users().threads().modify(userId="me", **kw)'),
        ("extra_positional", 's.users().messages().modify("x", userId="me", **kw)'),
        ("foreign_userid", 's.users().messages().modify(userId="other", **kw)'),
        ("wrapped_call", 'print(s.users().messages().modify(userId="me", **kw))'),
        ("other_receiver", 'kw.users().messages().modify(userId="me", **kw)'),
    ],
)
def test_dispatch_builder_must_be_direct_chain_matching_its_key(
    tmp_path: Path, label: str, replacement: str
) -> None:
    findings = scan(_transport_with(tmp_path, _MODIFY_LINE, replacement))
    assert findings, label


def test_getattr_is_banned_in_helper_and_transport_and_allowlisted_elsewhere(
    tmp_path: Path,
) -> None:
    for module in ("gmail_helper.py", "gmail_transport.py"):
        assert "getattr(" not in (GOOGLE_DIR / module).read_text(encoding="utf-8").replace(
            "``getattr``", ""
        ).replace('"getattr"', "")
    for module, plant in (
        ("gmail_auth.py", "getattr(x, 'send', None)"),
        ("gmail_body.py", "getattr(x, 'modify', None)"),
    ):
        assert scan(_planted(tmp_path, module, plant))


def test_build_inside_build_service_is_permitted_but_not_elsewhere(tmp_path: Path) -> None:
    # The same construct is clean in the real _build_service and flagged when
    # planted in another function: the scan is position-sensitive, not blind.
    planted = _planted(
        tmp_path,
        "gmail_helper.py",
        "def _other(creds):\n    from googleapiclient.discovery import build\n    return build('gmail', 'v1')",
    )
    findings = scan(planted)
    assert any("outside _build_service" in f for f in findings)


# ------------------------------------------------------ runtime defence in depth
class _Boom:
    def __getattr__(self, name: str) -> object:  # pragma: no cover - must not run
        raise AssertionError(f"service touched: {name}")


@pytest.mark.parametrize(
    "pair",
    [("messages", "send"), ("drafts", "create"), ("threads", "modify"),
     ("threads", "trash"), ("messages", "delete"), ("messages", "untrash"),
     ("messages", "insert"), ("users", "stop")],
)
def test_runtime_allowlist_rejects_before_touching_service(pair: tuple[str, str]) -> None:
    with pytest.raises(gmail_transport.ForbiddenGmailCall):
        gmail_transport.gmail_call(_Boom(), *pair)


def test_runtime_allowlist_holds_even_if_dispatch_table_is_widened(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(
        gmail_transport._DISPATCH,
        ("messages", "send"),
        lambda s, kw: (_ for _ in ()).throw(AssertionError("built a send request")),
    )
    with pytest.raises(gmail_transport.ForbiddenGmailCall):
        gmail_transport.gmail_call(_Boom(), "messages", "send")
