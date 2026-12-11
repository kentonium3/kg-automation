"""Retired-label guard (FR-014, NFR-005): no live file names a retired label.

Scans every tracked text file except the historical and guard-exempt globs in
``label-taxonomy.json`` and ``.kittify/**``. A hit is a retired label name
(``taxonomy.retired_names()`` plus the never-existing ``area/escalation``)
appearing as a label token: ``P2-bug`` counts, ``P2-bugfix`` does not.

The positive control drives the same scanner over a planted tree, so a
scanner that silently matches nothing fails here instead of passing.
"""

from __future__ import annotations

import re
import subprocess
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from scripts.repo_labels import taxonomy

REPO_ROOT = taxonomy.REPO_ROOT
EXTRA_RETIRED = ("area/escalation",)  # applied by hard_fail.py, never existed (#1201 R10)
ALWAYS_SKIPPED = (".kittify/**",)
_SNIFF_BYTES = 8192


@dataclass(frozen=True)
class Hit:
    path: str
    line: int
    name: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.name}"


def retired_tokens(tax: taxonomy.Taxonomy | None = None) -> tuple[str, ...]:
    tax = tax if tax is not None else taxonomy.load()
    return tuple(sorted(tax.retired_names() | set(EXTRA_RETIRED)))


def build_pattern(names: Iterable[str]) -> re.Pattern[str]:
    """Match any name as a whole label token.

    The apostrophe in ``won't fix`` also matches a typographic one. Longest
    names first so ``P3 - feature`` wins over any shorter overlap.
    """
    alternatives = []
    for name in sorted(names, key=len, reverse=True):
        alternatives.append(re.escape(name).replace("'", "['’]"))
    return re.compile(
        r"(?<![A-Za-z0-9_/-])(" + "|".join(alternatives) + r")(?![A-Za-z0-9_-])"
    )


def scan_text(text: str, pattern: re.Pattern[str]) -> list[tuple[int, str]]:
    return [
        (number, match.group(1))
        for number, line in enumerate(text.splitlines(), start=1)
        for match in pattern.finditer(line)
    ]


def _read_text(path: Path) -> str | None:
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if b"\0" in raw[:_SNIFF_BYTES]:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def scan(
    root: Path,
    paths: Iterable[str],
    tax: taxonomy.Taxonomy,
    pattern: re.Pattern[str],
) -> list[Hit]:
    hits: list[Hit] = []
    for rel in paths:
        if (
            tax.is_historical(rel)
            or tax.is_guard_exempt(rel)
            or taxonomy._matches_any(rel, ALWAYS_SKIPPED)
        ):
            continue
        text = _read_text(root / rel)
        if text is None:
            continue
        hits.extend(Hit(rel, line, name) for line, name in scan_text(text, pattern))
    return hits


def tracked_files(root: Path) -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True
    ).stdout
    return [p for p in out.decode("utf-8").split("\0") if p]


def test_no_live_file_names_a_retired_label() -> None:
    tax = taxonomy.load()
    pattern = build_pattern(retired_tokens(tax))
    started = time.monotonic()
    hits = scan(REPO_ROOT, tracked_files(REPO_ROOT), tax, pattern)
    elapsed = time.monotonic() - started
    assert not hits, "retired label names in live files:\n" + "\n".join(map(str, hits))
    assert elapsed < 10, f"guard took {elapsed:.1f}s (NFR-005 budget 10s)"


def test_positive_control_reports_planted_names(tmp_path: Path) -> None:
    tax = taxonomy.load()
    pattern = build_pattern(retired_tokens(tax))
    planted = {
        "docs/runbooks/live-one.md": "Apply `P1-feature` when ready.\n",
        "scripts/live_two.py": 'LABELS = ["status:blocked"]\n',
        "scripts/live_three.py": 'LABEL = "area/escalation"\n',
        "docs/runbooks/live-four.md": "Closed as won’t fix.\n",
        "docs/runbooks/not-a-label.md": "P2-bugfix release and P1-features list.\n",
        "docs/diagnostics/old-incident.md": "We applied P1-feature here.\n",
        "kitty-specs/some-mission/spec.md": "spec: ready\n",
        "docs/design/architecture/data/label-taxonomy.json": '{"P2-bug": {}}\n',
        "docs/runbooks/label-taxonomy.md": "| `P2-bug` | `P2` | Bug |\n",
        ".kittify/memory/note.md": "P2-debt\n",
        "assets/blob.bin": "P1-bug\0binary",
    }
    for rel, text in planted.items():
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    hits = scan(tmp_path, planted, tax, pattern)

    assert {(h.path, h.name) for h in hits} == {
        ("docs/runbooks/live-one.md", "P1-feature"),
        ("scripts/live_two.py", "status:blocked"),
        ("scripts/live_three.py", "area/escalation"),
        ("docs/runbooks/live-four.md", "won’t fix"),
    }
    assert all(h.line == 1 for h in hits)


def test_pattern_covers_every_retired_name() -> None:
    tax = taxonomy.load()
    pattern = build_pattern(retired_tokens(tax))
    for name in retired_tokens(tax):
        assert scan_text(f"label {name}.", pattern) == [(1, name)], name
    for live in tax.labels:
        assert scan_text(f"label {live}.", pattern) == [], live
