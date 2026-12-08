.PHONY: docs-check diagrams-sync test shellcheck

PY ?= python

# Full doc validation — mirrors the Docs CI workflow
# (.github/workflows/docs-ci.yml). Run before pushing, or let the
# .githooks/pre-commit gate invoke the cost-scoped subset (see #678).
docs-check:
	$(PY) tooling/scripts/validate_docs.py
	$(PY) tooling/scripts/validate_architecture_data.py --strict
	$(PY) tooling/scripts/generate_doc_standards.py --check

diagrams-sync:
	$(PY) tooling/scripts/sync_mermaid_views.py --write
	$(PY) tooling/scripts/validate_docs.py

# Run the non-live pytest suite. `live_smoke`-marked tests skip cleanly
# unless LIVE_SMOKE_ENABLED=1; the global urlopen guard in tests/conftest.py
# blocks accidental HTTP, so this is safe to run on CI without secrets.
# docs/archive/ is excluded — its archived tests reference removed modules
# and only break collection.
test:
	$(PY) -m pytest -q --ignore=docs/archive

# Shellcheck gate with a shrinking debt list (#1198). Fails on any finding not
# in tooling/shellcheck-debt.txt, and on debt entries that got cleaner or went
# stale. Exits 2 if shellcheck is missing; it never skips. CI runs it in the
# `shellcheck` job of test-ci.yml with a pinned shellcheck. Deliberately not in
# docs-check or any git hook.
shellcheck:
	$(PY) tooling/scripts/check_shellcheck.py
