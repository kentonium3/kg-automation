# Quickstart: Validate docs from the git index

Run from the repository root. On Windows, use the repo venv at `.venv/Scripts/python.exe` (on Linux/macOS, `.venv/bin/python`).

## Tests

```bash
.venv/Scripts/python.exe -m pytest -q tests/tooling/test_doc_links.py tests/tooling/test_validate_docs_portal_drift.py tests/tooling/test_validate_docs_enumeration.py tests/docs_standards/
```

All must pass on Windows (office3) and in Linux CI (NFR-001). FR-006's positive control is `tests/docs_standards/test_validator_scoping.py::test_secret_scanning_still_covers_kitty_specs`.

## Live verification (integration gate, form (a))

```bash
python tooling/scripts/validate_docs.py; echo "exit=$?"     # expect: validate_docs: OK, exit=0
bash .githooks/pre-commit; echo "exit=$?"                    # expect: all three validators pass, exit=0, under 5 s
```

## FR-004 file-set comparison

Compare the changed validator's judged set against the frozen reference `research/baseline-judged-files.txt` (137 paths, measured before any change with `research/fileset_compare.py`). Account for any difference by files added to or removed from the index since then; report anything else.

## SC-001 spot check (the original outage)

```bash
# .tmp-home/ is gitignored but in NEITHER skip set, so this probe goes red before the change (`dist` is already skipped, so a dist probe is vacuous)
mkdir -p .tmp-home/probe && printf '# no frontmatter\n' > .tmp-home/probe/x.md
python tooling/scripts/validate_docs.py; echo "exit=$?"                 # after the change: exit=0, no finding for .tmp-home/
rm -rf .tmp-home/probe
```

## After consolidate

`spec-kitty consolidate` lands on `fix/validate-docs-git-index`. Then run `git status` and apply the sparse-checkout staleness recovery if phantom deletions appear (charter, Branch Strategy). Landing on `main` is a separate merge of `fix/validate-docs-git-index` into `main`.
