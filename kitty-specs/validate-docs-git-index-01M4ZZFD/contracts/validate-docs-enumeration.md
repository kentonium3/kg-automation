# Contract: validate_docs enumeration

## 1. `validate_docs.py` command line (unchanged surface, defined exit codes)

Invocation is unchanged: `python tooling/scripts/validate_docs.py`, run with the repository root as the current directory. It is called by `.githooks/pre-commit` and by Docs CI. `--staged` (secret-scan-only mode) is unchanged and out of scope.

| Exit | Meaning | stdout/stderr |
|---|---|---|
| 0 | Listing succeeded; no blocking findings | `validate_docs: OK` (current text, unchanged) |
| 1 | Listing succeeded; at least one blocking finding | findings, as today |
| 2 | Cannot enumerate tracked Markdown (git missing or erroring, empty listing, an undecodable name, not inside a work tree) **or nothing left to judge** after the existence filter, scope and the decision re-admission | one line on stderr naming the cause, starting `validate_docs: cannot enumerate --` |
| 2 | Existing fatal configuration errors (policy or taxonomy) | unchanged |

**Ordering rule**: a listing failure, or an empty judged set, is detected and reported before any frontmatter finding or OK output, so exit 2 can never follow partial results. Enumeration runs at the frontmatter scan, **after** the `--staged` dispatch, so `--staged` never depends on it.

**Root**: the validator keeps judging the work tree at the current directory (`ROOT = Path('.')`).

**Completeness limits**: absent (sparse) files are not judged; submodule contents are not judged; a linked worktree judges its own index. See `research.md` §R-10.

## 2. Shared lister (`tooling/scripts/repo_files.py`)

```python
def tracked_markdown(root: Path) -> list[Path]:
    """Root-relative paths of the .md files in the git index of the work tree at `root`.

    Index entries missing from the working tree are dropped. Raises RuntimeError
    when git cannot be run, exits non-zero, lists no Markdown inside a work tree,
    or prints a name that is not valid UTF-8 (strict decode, never replacement).
    Never falls back to walking the tree, and never returns [] on failure.
    Order is git's (sorted by path); paths are root-relative.
    """
```

- **Callers**: `check_doc_links.repo_markdown_files(root)`, which applies `is_excluded_content` on top and otherwise behaves as today, and `validate_docs.py`'s frontmatter scan, which applies its scope exclusions and the decision-document special case on top.
- **No policy inside**: the lister applies no directory exclusions of its own; scope belongs to the callers.
- **Import**: `check_doc_links.py` puts its own directory on `sys.path` before importing `repo_files`, as `validate_docs.py` does for `doc_taxonomy`, so both direct execution and the tests' `spec_from_file_location` loader resolve it.
- **Checker behaviour preserved**: ordering, root-relative paths, `is_excluded_content`, `RuntimeError` text and CLI exit codes are unchanged. The only deliberate change is strict decoding of names.
- **Name**: `repo_files.tracked_markdown` is the planned name; implementation may adjust it if a conflicting name exists, but there must be exactly one listing implementation (C-004).
