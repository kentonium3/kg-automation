#!/usr/bin/env python3
"""Fragment check: every `](path#frag)` link in the seven copies and their inbound linkers resolves."""
import re, subprocess, sys
from pathlib import Path

COPIES = [f"docs/runbooks/spec-kitty-{n}.md" for n in ("bug-reporting", "workflow-fault-protocol", "upgrade", "implementations")] + \
         [f"docs/diagnostics/spec-kitty-{n}.md" for n in ("issues", "bug-report-external-template", "upstream-comment-template")]
LINK = re.compile(r"\]\(<?([^)>\s]*)#([^)>\s]+)>?(?:\s+\"[^\"]*\")?\)")


def slug(h: str) -> str:
    h = h.strip().lower()
    return re.sub(r"[^a-z0-9 _-]", "", h).replace(" ", "-")


def body(path: Path):
    fence = False
    for n, line in enumerate(path.read_text().splitlines(), 1):
        if re.match(r"\s*(```|~~~)", line):
            fence = not fence
        elif not fence:
            yield n, line


def slugs(path: Path) -> set[str]:
    seen: dict[str, int] = {}
    out = set()
    for _, line in body(path):
        m = re.match(r"#{1,6}\s+(.*?)\s*#*\s*$", line)
        if m:
            s = slug(m[1]); k = seen.get(s, 0); seen[s] = k + 1
            out.add(s if k == 0 else f"{s}-{k}")
    return out


def main(argv: list[str]) -> int:
    files = set(COPIES)
    extra = [argv[i + 1] for i, a in enumerate(argv) if a == "--extra"]
    names = [Path(c).name for c in COPIES]
    g = subprocess.run(["git", "grep", "-l", "-F", *sum((["-e", n] for n in names), []), "--", ".", ":!kitty-specs", ":!docs/archive"],
                       capture_output=True, text=True)
    if g.returncode not in (0, 1):  # 1 = no matches; anything else is a git error, not a pass
        print(f"git grep failed ({g.returncode}): {g.stderr.strip()}", file=sys.stderr)
        return 2
    hits = g.stdout.split()
    files = sorted({str(f) for f in files} | set(hits) | set(extra))
    misses = []
    for f in files:
        p = Path(f)
        for n, line in body(p):
            line = re.sub(r"`[^`]*`", "", line)
            for m in LINK.finditer(line):
                tgt, frag = m[1], m[2]
                if re.match(r"[a-z][a-z0-9+.-]*:", tgt):
                    continue
                t = p if not tgt else (p.parent / tgt.split("?")[0]).resolve()
                if t.suffix != ".md" and tgt:
                    continue
                if not t.exists() or frag.lower() not in slugs(t):
                    misses.append(f"{f}:{n} -> {tgt}#{frag}")
    for m in misses:
        print(m)
    return 1 if misses else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
