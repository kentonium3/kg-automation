# Contract: validate_docs enumeration

## 1. `validate_docs.py` command line (unchanged surface, defined exit codes)

Invocation is unchanged: `python tooling/scripts/validate_docs.py`, run with the repository root as the current directory. It is called by `.githooks/pre-commit` and by Docs CI. `--staged` (secret-scan-only mode) is unchanged and out of scope.

| Exit | Meaning | stdout/stderr |
|---|---|---|
| 0 | Listing succeeded; no blocking findings | `validate_docs: OK` (current text, unchanged) |
| 1 | Listing succeeded; at least one blocking finding | findings, as today |
| 2 | Cannot enumerate tracked Markdown (git missing or erroring, empty listing, not inside a work tree) | one line on stderr naming the cause, starting `validate_docs: cannot enumerate --` |
| 2 | Existing fatal configuration errors (policy or taxonomy) | unchanged |

**Ordering rule**: a listing failure is detected and reported before any frontmatter finding or OK output, so exit 2 can never follow partial results.

## 2. Shared lister (`tooling/scripts/repo_files.py`)

```python
def tracked_markdown(root: Path) -> list[Path]:
    """Root-relative paths of the .md files in the git index of the work tree at `root`.

    Index entries missing from the working tree are dropped. Raises RuntimeError
    when git cannot be run, exits non-zero, or lists no Markdown inside a work tree.
    Never falls back to walking the tree, and never returns [] on failure.
    """
```

- **Callers**: `check_doc_links.repo_markdown_files(root)`, which applies `is_excluded_content` on top and otherwise behaves as today, and `validate_docs.py`'s frontmatter scan, which applies its scope exclusions and the decision-document special case on top.
- **No policy inside**: the lister applies no directory exclusions of its own; scope belongs to the callers.
- **Name**: `repo_files.tracked_markdown` is the planned name; implementation may adjust it if a conflicting name exists, but there must be exactly one listing implementation (C-004).
