#!/usr/bin/env python3
"""Shellcheck gate with a shrinking debt list (kentonium3/kg-automation#1198).

Runs ``shellcheck -x -S warning -f gcc`` over every tracked shell script and
fails on any finding that is not recorded in ``tooling/shellcheck-debt.txt``.

The debt list is a ratchet, so it can only shrink:

* a script NOT in the debt list with findings fails the gate;
* a debt script that gained a code fails (a new finding);
* a debt script that lost a code, or is now clean, fails too, telling you to
  update or remove its entry, so a fix is recorded the moment it lands;
* a debt entry naming a path that is not a discovered script fails (stale).

Discovery is ``git ls-files -z``: any ``*.sh`` file, plus any file whose first
line is a shebang for sh, bash, dash or ksh (directly or via ``env``). Paths
under ``EXCLUDE_PREFIXES`` are skipped. Non-``.sh`` files with a zsh (or other
unsupported shell) shebang are skipped, because shellcheck cannot parse zsh.

Exit codes:
  0  gate passed (or ``--list``)
  1  gate failed: findings, ratchet violations, stale entries, a malformed debt
     file, or shellcheck behaving unexpectedly (bad exit code / unparseable output)
  2  shellcheck is not on PATH. The gate never skips.

Usage:
    python3 tooling/scripts/check_shellcheck.py           # run the gate
    python3 tooling/scripts/check_shellcheck.py --list    # show what is checked

CI: the ``shellcheck`` job in ``.github/workflows/test-ci.yml`` (pinned
shellcheck v0.9.0). Locally: ``make shellcheck``. Not in the pre-commit hook.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

REPO_ROOT = Path(__file__).resolve().parents[2]

DEBT_FILE = "tooling/shellcheck-debt.txt"

# Repo-relative POSIX prefixes never checked: spec-kitty-owned trees and docs
# (which hold illustrative snippets, not executed scripts).
EXCLUDE_PREFIXES: tuple[str, ...] = ("kitty-specs/", "docs/", ".kittify/")

# Shebang interpreters shellcheck supports.
SHELL_INTERPRETERS: frozenset[str] = frozenset({"sh", "bash", "dash", "ksh"})

# Shell-family interpreters shellcheck cannot parse. A non-.sh file with one of
# these shebangs is excluded and reported by --list.
UNSUPPORTED_SHELLS: frozenset[str] = frozenset({"zsh", "fish", "csh", "tcsh"})

SHELLCHECK_ARGS: tuple[str, ...] = ("-x", "-S", "warning", "-f", "gcc")

_RESOLVE_MSG = f"update or remove the entry in {DEBT_FILE} (clean at -S warning)"
_STALE_MSG = "stale entry — renamed or deleted? update the debt list"

_GCC_LINE = re.compile(
    r"^(?P<path>.+?):(?P<line>\d+):(?P<col>\d+): (?P<level>[a-z]+): "
    r"(?P<msg>.*) \[(?P<code>SC\d+)\]$"
)
_CODE = re.compile(r"^SC\d+$")


class GateError(Exception):
    """A hard gate failure: the gate cannot produce a trustworthy verdict."""


class ShellcheckMissing(Exception):
    """shellcheck is not on PATH (or could not be executed)."""


@dataclass(frozen=True)
class RunResult:
    returncode: int
    stdout: str
    stderr: str


Runner = Callable[[Sequence[str], Path], RunResult]
Which = Callable[[str], str | None]


def subprocess_runner(argv: Sequence[str], cwd: Path) -> RunResult:
    proc = subprocess.run(
        list(argv), cwd=cwd, capture_output=True, text=True, errors="replace", check=False
    )
    return RunResult(proc.returncode, proc.stdout, proc.stderr)


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    col: int
    level: str
    message: str
    code: str
    raw: str


@dataclass
class Discovery:
    scripts: list[str] = field(default_factory=list)
    excluded_by_interpreter: list[tuple[str, str]] = field(default_factory=list)


# ------------------------------------------------------------------ discovery


def shebang_interpreter(first_line: str) -> str | None:
    """Return the interpreter basename named by a shebang line, else None.

    Handles a UTF-8 BOM, a trailing CR, interpreter arguments
    (``#!/bin/bash -e``) and ``env`` with options / assignments / ``-S``
    (``#!/usr/bin/env -S bash -e``).
    """
    line = first_line.lstrip("\ufeff").rstrip("\r\n")
    if not line.startswith("#!"):
        return None
    tokens = line[2:].split()
    if not tokens:
        return None
    name = PurePosixPath(tokens[0]).name
    if name != "env":
        return name or None
    for tok in tokens[1:]:
        if tok.startswith("-") or ("=" in tok and not tok.startswith("/")):
            continue  # env option (incl. -S) or VAR=value assignment
        return PurePosixPath(tok).name or None
    return None


def _first_line(path: Path) -> str:
    try:
        with path.open("rb") as fh:
            head = fh.readline(512)
    except OSError:
        return ""
    return head.decode("utf-8", errors="replace")


def _normalise(rel: str) -> str:
    p = PurePosixPath(rel.replace("\\", "/"))
    return str(p)


def list_tracked(root: Path, runner: Runner) -> list[str]:
    res = runner(["git", "ls-files", "-z"], root)
    if res.returncode != 0:
        raise GateError(f"git ls-files failed (exit {res.returncode}): {res.stderr.strip()}")
    return [_normalise(p) for p in res.stdout.split("\0") if p]


def discover(root: Path, runner: Runner) -> Discovery:
    found = Discovery()
    for rel in sorted(set(list_tracked(root, runner))):
        if rel.startswith(EXCLUDE_PREFIXES):
            continue
        if rel.endswith(".sh"):
            found.scripts.append(rel)
            continue
        interp = shebang_interpreter(_first_line(root / rel))
        if interp in SHELL_INTERPRETERS:
            found.scripts.append(rel)
        elif interp in UNSUPPORTED_SHELLS:
            found.excluded_by_interpreter.append((rel, interp))
    return found


# ------------------------------------------------------------------ debt file


def parse_debt(text: str) -> dict[str, frozenset[str]]:
    """Parse ``path<TAB>SCcode[,SCcode...]`` lines; ``#`` comments and blanks skipped."""
    debt: dict[str, frozenset[str]] = {}
    for n, raw in enumerate(text.splitlines(), start=1):
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) != 2:
            raise GateError(f"{DEBT_FILE}:{n}: expected 'path<TAB>SCcode[,SCcode...]': {raw!r}")
        path, codes_field = _normalise(parts[0].strip()), parts[1].strip()
        codes = [c.strip() for c in codes_field.split(",")]
        if not codes_field or not all(_CODE.match(c) for c in codes):
            raise GateError(f"{DEBT_FILE}:{n}: bad code list {codes_field!r} (want SC1234[,SC5678])")
        if path in debt:
            raise GateError(f"{DEBT_FILE}:{n}: duplicate entry for {path}")
        debt[path] = frozenset(codes)
    return debt


def load_debt(root: Path) -> dict[str, frozenset[str]]:
    path = root / DEBT_FILE
    if not path.exists():
        return {}
    return parse_debt(path.read_text(encoding="utf-8"))


# ------------------------------------------------------------------ shellcheck


def parse_gcc_output(stdout: str) -> tuple[list[Finding], list[str]]:
    findings: list[Finding] = []
    unparsed: list[str] = []
    for line in stdout.splitlines():
        if not line.strip():
            continue
        m = _GCC_LINE.match(line)
        if m is None:
            unparsed.append(line)
            continue
        findings.append(
            Finding(
                path=m["path"],
                line=int(m["line"]),
                col=int(m["col"]),
                level=m["level"],
                message=m["msg"],
                code=m["code"],
                raw=line,
            )
        )
    return findings, unparsed


def _run_shellcheck(argv: Sequence[str], root: Path, runner: Runner) -> RunResult:
    try:
        return runner(argv, root)
    except OSError as exc:  # e.g. vanished between which() and exec
        raise ShellcheckMissing(f"cannot execute shellcheck: {exc}") from exc


def check_file(rel: str, root: Path, runner: Runner) -> list[Finding]:
    """Shellcheck one file. Returns findings; raises GateError on anything unexpected."""
    res = _run_shellcheck(["shellcheck", *SHELLCHECK_ARGS, rel], root, runner)
    findings, unparsed = parse_gcc_output(res.stdout)
    detail = (res.stdout + res.stderr).strip()
    if res.returncode == 0 and not res.stdout.strip():
        return []
    if res.returncode == 1 and findings and not unparsed:
        return findings
    raise GateError(
        f"{rel}: unexpected shellcheck result (exit {res.returncode}, "
        f"{len(findings)} parsed finding(s), {len(unparsed)} unparsed line(s)):\n{detail}"
    )


def shellcheck_version(root: Path, runner: Runner) -> str:
    res = _run_shellcheck(["shellcheck", "--version"], root, runner)
    if res.returncode != 0:
        raise GateError(
            f"shellcheck --version failed (exit {res.returncode}): "
            f"{(res.stdout + res.stderr).strip()}"
        )
    return res.stdout.strip()


# ------------------------------------------------------------------ gate logic


def evaluate(
    results: Mapping[str, list[Finding]], debt: Mapping[str, frozenset[str]]
) -> list[str]:
    """Compare per-file findings with the debt list; return failure messages.

    ``results`` has one key per discovered script. A debt path absent from
    ``results`` is a stale entry.
    """
    failures: list[str] = []
    for path in sorted(results):
        findings = results[path]
        got = frozenset(f.code for f in findings)
        if path not in debt:
            if findings:
                lines = "\n".join(f"  {f.raw}" for f in findings)
                failures.append(f"NEW FINDINGS in {path} (not in {DEBT_FILE}):\n{lines}")
            continue
        listed = debt[path]
        added = got - listed
        removed = listed - got
        if added:
            lines = "\n".join(f"  {f.raw}" for f in findings if f.code in added)
            failures.append(
                f"NEW FINDINGS in {path}: {', '.join(sorted(added))} not in its "
                f"debt entry ({', '.join(sorted(listed))}):\n{lines}"
            )
        if removed:
            what = (
                "now clean"
                if not got
                else f"no longer reports {', '.join(sorted(removed))}"
            )
            failures.append(f"IMPROVED {path}: {what} — {_RESOLVE_MSG}")
    for path in sorted(set(debt) - set(results)):
        failures.append(f"STALE {path}: {_STALE_MSG}")
    return failures


def _print_list(found: Discovery) -> None:
    print(f"Discovered {len(found.scripts)} shell script(s):")
    for rel in found.scripts:
        print(f"  {rel}")
    print(f"Excluded by interpreter ({len(found.excluded_by_interpreter)}):")
    for rel, interp in found.excluded_by_interpreter:
        print(f"  {rel} ({interp})")


def main(
    argv: Sequence[str] | None = None,
    *,
    root: Path | None = None,
    runner: Runner = subprocess_runner,
    which: Which = shutil.which,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--list", action="store_true", help="print discovered and excluded scripts, then exit"
    )
    args = parser.parse_args(argv)
    root = root if root is not None else REPO_ROOT

    try:
        found = discover(root, runner)
        if args.list:
            _print_list(found)
            return 0

        if which("shellcheck") is None:
            raise ShellcheckMissing("shellcheck is not on PATH")
        print(shellcheck_version(root, runner))

        debt = load_debt(root)
        results: dict[str, list[Finding]] = {}
        errors: list[str] = []
        errored: set[str] = set()
        for rel in found.scripts:
            try:
                results[rel] = check_file(rel, root, runner)
            except GateError as exc:
                errors.append(f"ERROR {exc}")
                errored.add(rel)
        # A file shellcheck could not judge already fails the gate; keep its
        # debt entry out of the ratchet so it is not also misreported as stale.
        failures = evaluate(results, {k: v for k, v in debt.items() if k not in errored})
    except ShellcheckMissing as exc:
        print(
            f"shellcheck gate: {exc}. Install shellcheck (CI pins v0.9.0); "
            "this gate never skips.",
            file=sys.stderr,
        )
        return 2
    except GateError as exc:
        print(f"shellcheck gate: FAIL — {exc}", file=sys.stderr)
        return 1

    problems = errors + failures
    for msg in problems:
        print(msg)
    status = "FAIL" if problems else "OK"
    print(
        f"shellcheck gate: {status} — {len(found.scripts)} scripts checked, "
        f"{len(debt)} debt entr{'y' if len(debt) == 1 else 'ies'}, "
        f"{len(problems)} problem(s)"
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
