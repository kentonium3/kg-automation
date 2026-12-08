"""The shellcheck CI gate (#1198) and its shrinking debt list.

``tooling/scripts/check_shellcheck.py`` runs shellcheck over every tracked
shell script and fails on any finding not recorded in
``tooling/shellcheck-debt.txt``. The debt list is a ratchet: it may only
shrink. A debt entry whose file got cleaner, or whose file is gone, also fails,
so the list cannot quietly go stale.

Most tests inject a fake runner, so they run without shellcheck. The
integration tests at the bottom run the real binary. They skip when it is
absent, except under ``REQUIRE_SHELLCHECK=1`` (set by the CI ``shellcheck``
job), where a missing binary is a failure rather than a skip.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
_MODULE_PATH = REPO_ROOT / "tooling" / "scripts" / "check_shellcheck.py"


def _load():
    spec = importlib.util.spec_from_file_location("check_shellcheck", _MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    # dataclasses resolve annotations through sys.modules, so register first.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


cs = _load()

REQUIRE = os.environ.get("REQUIRE_SHELLCHECK") == "1"
HAVE_SHELLCHECK = shutil.which("shellcheck") is not None
needs_shellcheck = pytest.mark.skipif(
    not HAVE_SHELLCHECK and not REQUIRE,
    reason="shellcheck not on PATH (set REQUIRE_SHELLCHECK=1 to make this a failure)",
)


# ---------------------------------------------------------------- fake runner


class FakeRunner:
    """Answers ``git ls-files``, ``shellcheck --version`` and per-file checks."""

    def __init__(
        self,
        tracked: Sequence[str] = (),
        checks: dict[str, tuple[int, str, str]] | None = None,
        version: tuple[int, str, str] = (0, "ShellCheck\nversion: 0.9.0\n", ""),
    ) -> None:
        self.tracked = list(tracked)
        self.checks = checks or {}
        self.version = version
        self.calls: list[list[str]] = []

    def __call__(self, argv: Sequence[str], cwd: Path):
        argv = list(argv)
        self.calls.append(argv)
        if argv[:2] == ["git", "ls-files"]:
            return cs.RunResult(0, "".join(p + "\0" for p in self.tracked), "")
        if argv == ["shellcheck", "--version"]:
            return cs.RunResult(*self.version)
        if argv[0] == "shellcheck":
            return cs.RunResult(*self.checks.get(argv[-1], (0, "", "")))
        raise AssertionError(f"unexpected command: {argv}")


def _write(root: Path, rel: str, content: str | bytes) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        p.write_bytes(content)
    else:
        p.write_text(content, encoding="utf-8")


def _gcc(path: str, code: str, line: int = 3, level: str = "warning") -> str:
    return f"{path}:{line}:1: {level}: something is off [{code}]\n"


def _which_present(_: str) -> str:
    return "/usr/bin/shellcheck"


def _which_absent(_: str) -> None:
    return None


def _run_main(
    root: Path,
    runner: Callable,
    capsys: pytest.CaptureFixture[str],
    argv: Sequence[str] = (),
    which: Callable = _which_present,
) -> tuple[int, str]:
    rc = cs.main(list(argv), root=root, runner=runner, which=which)
    out = capsys.readouterr()
    return rc, out.out + out.err


# ----------------------------------------------------------------- constants


def test_exclude_prefixes_exact() -> None:
    assert cs.EXCLUDE_PREFIXES == ("kitty-specs/", "docs/", ".kittify/")


def test_shell_interpreters_exact() -> None:
    assert cs.SHELL_INTERPRETERS == frozenset({"sh", "bash", "dash", "ksh"})


# ------------------------------------------------------------ shebang parsing


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("#!/bin/bash", "bash"),
        ("#!/bin/sh", "sh"),
        ("#!/bin/dash", "dash"),
        ("#!/bin/ksh", "ksh"),
        ("#!/bin/bash -e", "bash"),
        ("#! /bin/bash", "bash"),
        ("#!/usr/bin/env bash", "bash"),
        ("#!/usr/bin/env sh", "sh"),
        ("#!/usr/bin/env -S bash -e", "bash"),
        ("#!/usr/bin/env -S bash", "bash"),
        ("#!/usr/bin/env -i FOO=1 bash", "bash"),
        ("\ufeff#!/bin/bash", "bash"),
        ("#!/bin/bash\r", "bash"),
        ("\ufeff#!/usr/bin/env bash\r", "bash"),
        ("#!/bin/zsh", "zsh"),
        ("#!/usr/bin/env zsh", "zsh"),
        ("#!/usr/bin/env python3", "python3"),
        ("#!/usr/bin/env", None),
        ("#!", None),
        ("", None),
        ("echo hi", None),
        ("# just a comment", None),
    ],
)
def test_shebang_interpreter(line: str, expected: str | None) -> None:
    assert cs.shebang_interpreter(line) == expected


# ------------------------------------------------------------------ discovery


def _discovery_tree(root: Path) -> list[str]:
    files = {
        "scripts/a.sh": "echo no shebang\n",
        "scripts/zsh-but-dot-sh.sh": "#!/bin/zsh\necho\n",
        "scripts/plain-bash": "#!/bin/bash\necho\n",
        "scripts/bash-e": "#!/bin/bash -e\necho\n",
        "scripts/env-bash": "#!/usr/bin/env bash\necho\n",
        "scripts/env-S": "#!/usr/bin/env -S bash -e\necho\n",
        "scripts/sh": "#!/bin/sh\necho\n",
        "scripts/dash": "#!/bin/dash\necho\n",
        "scripts/ksh": "#!/bin/ksh\necho\n",
        "scripts/bom": b"\xef\xbb\xbf#!/bin/bash\necho\n",
        "scripts/crlf": b"#!/bin/bash\r\necho\r\n",
        "scripts/zsh-tool": "#!/usr/bin/env zsh\necho\n",
        "scripts/py-tool": "#!/usr/bin/env python3\nprint()\n",
        "scripts/README": "hello\n",
        "scripts/binary": b"\x00\x01\x02\xff",
        "docs/runbooks/x.sh": "#!/bin/bash\n",
        "docs/y": "#!/bin/bash\n",
        "kitty-specs/m/z.sh": "#!/bin/bash\n",
        ".kittify/k.sh": "#!/bin/bash\n",
        "notdocs/n.sh": "#!/bin/bash\n",
    }
    for rel, content in files.items():
        _write(root, rel, content)
    return list(files)


def test_discovery_includes_shell_and_excludes_the_rest(tmp_path: Path) -> None:
    tracked = _discovery_tree(tmp_path)
    found = cs.discover(tmp_path, FakeRunner(tracked))
    assert found.scripts == sorted(
        [
            "notdocs/n.sh",
            "scripts/a.sh",
            "scripts/bash-e",
            "scripts/bom",
            "scripts/crlf",
            "scripts/dash",
            "scripts/env-S",
            "scripts/env-bash",
            "scripts/ksh",
            "scripts/plain-bash",
            "scripts/sh",
            "scripts/zsh-but-dot-sh.sh",
        ]
    )
    assert found.excluded_by_interpreter == [("scripts/zsh-tool", "zsh")]


def test_discovery_uses_git_ls_files_z(tmp_path: Path) -> None:
    runner = FakeRunner([])
    cs.discover(tmp_path, runner)
    assert runner.calls[0][:3] == ["git", "ls-files", "-z"]


def test_discovery_tolerates_tracked_but_missing_file(tmp_path: Path) -> None:
    # Deleted in the working tree but still in the index: not a script we can check.
    found = cs.discover(tmp_path, FakeRunner(["gone.sh", "gone-tool"]))
    assert found.scripts == ["gone.sh"]


def test_discovery_normalises_paths(tmp_path: Path) -> None:
    _write(tmp_path, "a/b.sh", "#!/bin/sh\n")
    found = cs.discover(tmp_path, FakeRunner(["./a/b.sh"]))
    assert found.scripts == ["a/b.sh"]


def test_git_ls_files_failure_is_hard_error(tmp_path: Path) -> None:
    def runner(argv, cwd):
        return cs.RunResult(128, "", "fatal: not a git repository")

    with pytest.raises(cs.GateError, match="not a git repository"):
        cs.discover(tmp_path, runner)


def test_list_mode_prints_scripts_then_interpreter_exclusions(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tracked = _discovery_tree(tmp_path)
    rc, out = _run_main(tmp_path, FakeRunner(tracked), capsys, ["--list"], _which_absent)
    assert rc == 0
    assert out.index("scripts/plain-bash") < out.index("scripts/zsh-tool")
    assert "scripts/py-tool" not in out
    assert "docs/y" not in out


# ------------------------------------------------------------------ debt file


def test_parse_debt() -> None:
    text = (
        "# header comment\n"
        "\n"
        "scripts/a.sh\tSC2034\n"
        "scripts/b.sh\tSC2034,SC2046\n"
        "  # indented comment\n"
    )
    assert cs.parse_debt(text) == {
        "scripts/a.sh": frozenset({"SC2034"}),
        "scripts/b.sh": frozenset({"SC2034", "SC2046"}),
    }


@pytest.mark.parametrize(
    "bad",
    [
        "scripts/a.sh SC2034\n",  # space, not tab
        "scripts/a.sh\n",  # no codes
        "scripts/a.sh\t\n",  # empty codes
        "scripts/a.sh\tSC2034\textra\n",
        "scripts/a.sh\t2034\n",
        "scripts/a.sh\tSC2034,,SC1\n",
        "scripts/a.sh\tSC1\nscripts/a.sh\tSC2\n",  # duplicate path
    ],
)
def test_parse_debt_rejects_malformed(bad: str) -> None:
    with pytest.raises(cs.GateError):
        cs.parse_debt(bad)


def test_repo_debt_file_parses_and_names_1199() -> None:
    text = (REPO_ROOT / "tooling" / "shellcheck-debt.txt").read_text(encoding="utf-8")
    assert "#1199" in text
    cs.parse_debt(text)  # parses; it may be empty once #1199 clears the last entry


def test_empty_debt_file_with_clean_tree_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The list is meant to shrink to nothing: an empty list is success."""
    _write(tmp_path, "a.sh", "#!/bin/sh\n")
    _write(tmp_path, cs.DEBT_FILE, "# all debt cleared (#1199)\n")
    rc, _ = _run_main(tmp_path, FakeRunner(["a.sh"]), capsys)
    assert rc == 0


def test_malformed_debt_file_fails_gate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(tmp_path, "a.sh", "#!/bin/sh\n")
    _write(tmp_path, cs.DEBT_FILE, "a.sh SC2034\n")
    rc, out = _run_main(tmp_path, FakeRunner(["a.sh"]), capsys)
    assert rc == 1
    assert "shellcheck-debt.txt" in out


# --------------------------------------------------------------- gcc parsing


def test_parse_gcc_output() -> None:
    out = _gcc("a.sh", "SC2034") + _gcc("lib/x.sh", "SC2046", line=9, level="error")
    findings, unparsed = cs.parse_gcc_output(out)
    assert [f.code for f in findings] == ["SC2034", "SC2046"]
    assert findings[1].path == "lib/x.sh"
    assert findings[1].line == 9
    assert unparsed == []


def test_parse_gcc_output_reports_unparsed() -> None:
    findings, unparsed = cs.parse_gcc_output("garbage line\n")
    assert findings == []
    assert unparsed == ["garbage line"]


# ------------------------------------------------- shellcheck exit-code paths


def test_check_file_command_shape(tmp_path: Path) -> None:
    runner = FakeRunner()
    cs.check_file("a.sh", tmp_path, runner)
    assert runner.calls[-1] == ["shellcheck", "-x", "-S", "warning", "-f", "gcc", "a.sh"]


def test_check_file_clean(tmp_path: Path) -> None:
    assert cs.check_file("a.sh", tmp_path, FakeRunner(checks={"a.sh": (0, "", "")})) == []


def test_check_file_findings(tmp_path: Path) -> None:
    runner = FakeRunner(checks={"a.sh": (1, _gcc("a.sh", "SC2034"), "")})
    assert [f.code for f in cs.check_file("a.sh", tmp_path, runner)] == ["SC2034"]


@pytest.mark.parametrize(
    "result",
    [
        (2, "", "a.sh: openBinaryFile: does not exist"),  # shellcheck usage/io error
        (3, "", "bad option"),
        (4, "", "bad option"),
        (-9, "", ""),  # killed by signal
        (1, "", ""),  # exit 1 but nothing parsed
        (1, "not gcc output\n", ""),  # exit 1 with unparseable output only
        (1, _gcc("a.sh", "SC2034") + "trailing junk\n", ""),  # partly unparseable
        (0, _gcc("a.sh", "SC2034"), ""),  # exit 0 but output
        (0, "stray text\n", ""),
    ],
)
def test_check_file_bad_exit_is_hard_failure(
    tmp_path: Path, result: tuple[int, str, str]
) -> None:
    runner = FakeRunner(checks={"a.sh": result})
    with pytest.raises(cs.GateError):
        cs.check_file("a.sh", tmp_path, runner)


def test_bad_exit_fails_gate_with_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(tmp_path, "a.sh", "#!/bin/sh\n")
    runner = FakeRunner(["a.sh"], checks={"a.sh": (2, "", "boom: does not exist")})
    rc, out = _run_main(tmp_path, runner, capsys)
    assert rc == 1
    assert "boom: does not exist" in out
    assert "a.sh" in out


def test_version_failure_is_hard_failure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = FakeRunner([], version=(1, "", "segfault"))
    rc, out = _run_main(tmp_path, runner, capsys)
    assert rc == 1
    assert "segfault" in out


# ---------------------------------------------------------------- gate logic


def _gate(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    checks: dict[str, tuple[int, str, str]],
    debt: str,
    tracked: Sequence[str] = ("a.sh", "b.sh"),
) -> tuple[int, str]:
    for rel in tracked:
        _write(tmp_path, rel, "#!/bin/bash\necho\n")
    _write(tmp_path, cs.DEBT_FILE, debt)
    return _run_main(tmp_path, FakeRunner(tracked, checks=checks), capsys)


def test_gate_passes_all_clean_and_prints_version(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, out = _gate(tmp_path, capsys, {}, "# none\n")
    assert rc == 0
    assert "version: 0.9.0" in out
    assert out.index("version: 0.9.0") < out.index("2 scripts checked")


def test_gate_passes_when_debt_matches(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    checks = {"a.sh": (1, _gcc("a.sh", "SC2034"), "")}
    rc, out = _gate(tmp_path, capsys, checks, "a.sh\tSC2034\n")
    assert rc == 0, out


def test_gate_fails_on_non_debt_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    checks = {"b.sh": (1, _gcc("b.sh", "SC2046", line=7), "")}
    rc, out = _gate(tmp_path, capsys, checks, "")
    assert rc == 1
    assert "b.sh:7:1: warning: something is off [SC2046]" in out


def test_gate_fails_when_debt_file_gains_a_code(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out_text = _gcc("a.sh", "SC2034") + _gcc("a.sh", "SC2086", line=11)
    rc, out = _gate(tmp_path, capsys, {"a.sh": (1, out_text, "")}, "a.sh\tSC2034\n")
    assert rc == 1
    assert "SC2086" in out
    assert "a.sh:11:1: warning: something is off [SC2086]" in out


def test_gate_fails_when_debt_file_loses_a_code(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, out = _gate(
        tmp_path, capsys, {"a.sh": (1, _gcc("a.sh", "SC2034"), "")}, "a.sh\tSC2034,SC2046\n"
    )
    assert rc == 1
    assert "SC2046" in out
    assert "update or remove the entry in tooling/shellcheck-debt.txt (clean at -S warning)" in out


def test_gate_fails_when_debt_file_is_now_clean(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, out = _gate(tmp_path, capsys, {}, "a.sh\tSC2034\n")
    assert rc == 1
    assert "a.sh" in out
    assert "update or remove the entry in tooling/shellcheck-debt.txt (clean at -S warning)" in out


def test_gate_fails_on_stale_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, out = _gate(tmp_path, capsys, {}, "renamed.sh\tSC2034\n")
    assert rc == 1
    assert "renamed.sh" in out
    assert "stale entry — renamed or deleted? update the debt list" in out


def test_gate_reports_every_failure_not_just_the_first(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    checks = {"b.sh": (1, _gcc("b.sh", "SC2046"), "")}
    rc, out = _gate(tmp_path, capsys, checks, "a.sh\tSC2034\ngone.sh\tSC1\n")
    assert rc == 1
    assert "b.sh" in out and "gone.sh" in out and "a.sh" in out


def test_evaluate_is_pure() -> None:
    f = cs.Finding("b.sh", 1, 1, "warning", "m", "SC2046", "b.sh:1:1: warning: m [SC2046]")
    failures = cs.evaluate(
        {"a.sh": [], "b.sh": [f]},
        {"a.sh": frozenset({"SC2034"}), "c.sh": frozenset({"SC1"})},
    )
    assert len(failures) == 3


def test_missing_shellcheck_exits_2_never_skips(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(tmp_path, "a.sh", "#!/bin/sh\n")
    runner = FakeRunner(["a.sh"])
    rc, out = _run_main(tmp_path, runner, capsys, which=_which_absent)
    assert rc == 2
    assert "shellcheck" in out and "PATH" in out
    assert not any(c[0] == "shellcheck" for c in runner.calls)


def test_runner_oserror_on_shellcheck_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def runner(argv, cwd):
        if argv[0] == "shellcheck":
            raise FileNotFoundError("shellcheck")
        return cs.RunResult(0, "", "")

    rc, _ = _run_main(tmp_path, runner, capsys)
    assert rc == 2


# --------------------------------------------------- real shellcheck (CI gate)


def test_require_shellcheck_means_present() -> None:
    if not REQUIRE:
        pytest.skip("REQUIRE_SHELLCHECK != 1")
    assert shutil.which("shellcheck") is not None, "REQUIRE_SHELLCHECK=1 but no shellcheck"


def _git_repo(root: Path, files: dict[str, str]) -> None:
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    for rel, content in files.items():
        _write(root, rel, content)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)


@needs_shellcheck
def test_real_shellcheck_fails_on_planted_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _git_repo(tmp_path, {"bad.sh": "#!/bin/bash\nunused=1\n", "good.sh": "#!/bin/bash\necho ok\n"})
    rc = cs.main([], root=tmp_path)
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "bad.sh" in out and "SC2034" in out


@needs_shellcheck
def test_real_shellcheck_passes_clean_tree(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _git_repo(tmp_path, {"good.sh": "#!/bin/bash\necho ok\n", "tool": "#!/bin/sh\necho hi\n"})
    rc = cs.main([], root=tmp_path)
    out = capsys.readouterr().out
    assert rc == 0, out


@needs_shellcheck
def test_real_shellcheck_planted_warning_listed_as_debt_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _git_repo(
        tmp_path,
        {
            "bad.sh": "#!/bin/bash\nunused=1\n",
            cs.DEBT_FILE: "# debt\nbad.sh\tSC2034\n",
        },
    )
    rc = cs.main([], root=tmp_path)
    out = capsys.readouterr().out
    assert rc == 0, out
