#!/usr/bin/env python3
"""Row-for-row registry check: copy == 0edd8a27 rows (+ link rewrites) + the 68bad769 #7993 row."""
import argparse, re, subprocess, sys
from collections import Counter
from pathlib import Path

QA = Path.home() / "repos/spec-kitty-qa"
COPY = "docs/diagnostics/spec-kitty-issues.md"


def show(rev: str) -> str:
    return subprocess.run(["git", "-C", str(QA), "show", f"{rev}:docs/spec-kitty-issues.md"],
                          check=True, capture_output=True, text=True).stdout


def rows(text: str) -> Counter:
    out: Counter = Counter()
    lines = [l for l in text.splitlines() if l.startswith("|")]
    for i, l in enumerate(lines):
        cells = [re.sub(r"\s+", " ", c).strip() for c in l.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
            continue  # separator
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if re.fullmatch(r"[|\s:-]+", nxt) and "---" in nxt:
            continue  # header row (followed by separator)
        out["|".join(cells)] += 1
    return out


def rewrites(copy: str) -> list[tuple[str, str]]:
    note = " ".join(l.lstrip("> ") for l in copy.splitlines() if l.startswith(">"))
    tail = note.split("**Link rewrites:**", 1)[1]
    return re.findall(r"`([^`]+)`\s*→\s*`([^`]+)`", tail)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--copy", default=COPY)
    copy_text = Path(ap.parse_args().copy).read_text()
    src_text = show("0edd8a27")
    for old, new in rewrites(copy_text):
        src_text = src_text.replace(old, new)
    src, local = rows(src_text), rows(show("68bad769"))
    extra = Counter({r: n for r, n in local.items() if "spec-kitty/spec-kitty#7993" in r})
    if sum(extra.values()) != 1:
        print(f"expected exactly one #7993 row in 68bad769, found {sum(extra.values())}")
        return 1
    want, got = src + extra, rows(copy_text)
    for label, diff in (("MISSING from copy", want - got), ("UNEXPECTED in copy", got - want)):
        for r, n in diff.items():
            print(f"{label} (x{n}): {r[:160]}")
    ok = want == got
    print(f"source rows={sum(src.values())} +1 #7993 = {sum(want.values())}; copy rows={sum(got.values())}; "
          f"{'MATCH' if ok else 'MISMATCH'}")
    return 0 if ok else 1


sys.exit(main())
