#!/usr/bin/env python3
"""The Markdown files git tracks in a work tree -- one implementation, shared.

Both doc gates ask the same question first: "which Markdown files are repo
content?" `check_doc_links.py` and `validate_docs.py` each layer their own
scope policy on top of the answer; this module holds the answer itself, so it
cannot drift into separate copies (see #959, #963).

Why the index (`git ls-files --cached`) rather than a tree walk: the walk had
to be told what to ignore by a hand-maintained name list, and that list
drifted. It named neither `.codex-tmp-home/` (39 findings) nor `.kittify/`
(13), so a link scan on a developer machine reported 52 broken links that CI
could not see; and when spec-kitty 3.2.6 first projected tool surfaces into a
gitignored `dist/`, the frontmatter gate failed every commit on ~700 files that
could never be committed. The question "is this repo content?" already has an
authoritative answer in .gitignore; asking git removes the second, drifting
copy of it.

Deliberately NOT `--others --exclude-standard`. `--exclude-standard` also
consults `.git/info/exclude` and the user's global `core.excludesFile` --
per-clone state that is never committed (one clone measured 11 such entries) --
so including untracked files would reintroduce the per-machine variance this
module exists to remove. That reason stands on its own; an earlier draft also
cited "measured, --others adds zero files", which was measured on a clean tree
and so could not have come out any other way.

The trade this makes, stated because nothing else names it: the gates check
the INDEX, so a markdown file written but not yet `git add`-ed is not judged.
A problem in a brand-new doc surfaces once it is staged rather than the moment
it is saved. Staged is what a commit contains, so a pre-commit gate loses
nothing.

Names are decoded as strict UTF-8 -- the encoding git uses for paths on
Linux, macOS and Windows. A lossy decode would turn an undecodable name into a
path that does not exist, which the existence filter would then drop without a
word; failing loudly is the only honest answer (#963 post-plan review F8).
"""
from __future__ import annotations

import subprocess
from pathlib import Path


def tracked_markdown(root: Path) -> list[Path]:
    """Root-relative paths of the `.md` files in the git index of the work tree at `root`.

    Order is git's (sorted by path). Index entries whose working file is
    missing are dropped: there is nothing to read.

    Raises RuntimeError if git cannot be run, exits non-zero, prints a name that
    is not valid UTF-8, or lists no Markdown at all. It must not fall back to
    walking the tree -- that silently restores the phantom findings -- and must
    not return [] on failure, which would leave a caller unable to tell "nothing
    wrong" from "could not enumerate" (Engineering Principle 14).
    """
    try:
        proc = subprocess.run(
            ["git", "ls-files", "--cached", "-z", "--", "*.md"],
            cwd=root, capture_output=True, check=False,
        )
    except OSError as exc:  # git absent
        raise RuntimeError(f"cannot enumerate repo markdown in {root}: {exc}") from exc
    if proc.returncode != 0:
        raise RuntimeError(
            f"git ls-files failed in {root}: "
            f"{proc.stderr.decode('utf-8', 'replace').strip()}"
        )
    try:
        text = proc.stdout.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise RuntimeError(
            f"git ls-files printed a name that is not valid UTF-8 in {root}: {exc}"
        ) from exc
    names = [n for n in text.split("\0") if n]
    if not names:
        # `git ls-files` exits 0 with empty stdout inside a work tree whose index
        # holds no match -- so a bare returncode check would let a gate report
        # "verified clean" on a repo it never actually read. This repo can never
        # legitimately have zero tracked markdown, so treat it as a failed
        # enumeration rather than a clean result (Engineering Principle 14).
        raise RuntimeError(
            f"git ls-files returned no markdown in {root} -- refusing to report "
            "a clean scan for a repository that could not be enumerated"
        )
    # The index can name a file deleted from the working tree. It has no content
    # to read, so it is dropped here explicitly rather than left for each caller
    # to trip over.
    return [Path(n) for n in names if (root / n).is_file()]
