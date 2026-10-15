# Quickstart: Validate docs from the git index

Run from the repository root. On Windows, use the repo venv at `.venv/Scripts/python.exe` (on Linux/macOS, `.venv/bin/python`).

## Tests

```bash
.venv/Scripts/python.exe -m pytest -q tests/tooling/test_doc_links.py tests/tooling/test_validate_docs_portal_drift.py tests/tooling/test_validate_docs_enumeration.py
```

All must pass on Windows (office3) and in Linux CI (NFR-001). Baseline before the change: `test_doc_links.py` and `test_validate_docs_portal_drift.py`, 18 passed.

## Live verification (integration gate, form (a))

```bash
python tooling/scripts/validate_docs.py; echo "exit=$?"     # expect: validate_docs: OK, exit=0
bash .githooks/pre-commit; echo "exit=$?"                    # expect: all three validators pass, exit=0, under 5 s
```

## FR-004 file-set comparison

Re-run the R-3 method (`research.md`) on the changed code. The judged set must still be the 136 files measured on 2026-10-15, give or take files added to or removed from the index since then. Report any difference.

## SC-001 spot check (the original outage)

```bash
mkdir -p dist/probe && printf '# no frontmatter\n' > dist/probe/x.md   # dist/ is gitignored
python tooling/scripts/validate_docs.py; echo "exit=$?"                 # expect exit=0, no finding for dist/
rm -rf dist/probe
```

## After consolidate

`spec-kitty consolidate` lands on `fix/validate-docs-git-index`. Then run `git status` and apply the sparse-checkout staleness recovery if phantom deletions appear (charter, Branch Strategy). Landing on `main` is a separate merge of `fix/validate-docs-git-index` into `main`.
