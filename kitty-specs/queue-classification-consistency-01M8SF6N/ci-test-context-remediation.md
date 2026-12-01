# CI collector test-context correction

Date: 2026-12-01. Post-consolidation CI follow-up; no DONE WP reopened.

Parent reported PR1169 failing both Python matrix jobs only in the two new
`test_mode_cap_bounds_default_collection_and_explicit_manual_targets` positive
cases. Hosted PR jobs set `GITHUB_ACTIONS=true` and
`GITHUB_EVENT_NAME=pull_request`; the production collector correctly refuses
manual selection outside workflow_dispatch. The tests had failed to establish
their intended local/manual execution context. This was a test-fixture defect,
not a production guard failure.

Red reproduction:

```sh
GITHUB_ACTIONS=true GITHUB_EVENT_NAME=pull_request \
  /tmp/queue-agents-test-venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/issue_queue/test_collection.py \
  -k test_mode_cap_bounds_default_collection_and_explicit_manual_targets
```

Result: exactly two failures at `CollectionError: Invalid manual issue selection`;
log `/tmp/queue-collector-ci-context-red.log`.

Only `tests/issue_queue/test_collection.py` changes: positives explicitly cover
local and hosted workflow_dispatch contexts with test-scoped monkeypatches;
valid manual selectors in hosted pull_request/schedule contexts explicitly refuse
before any collection reads, for both catchup and group. No blanket CI environment
clearing or runtime/workflow/policy guard changes.

Verification:

- Full queue suite under the exact hosted PR ambient context: **394 passed**,
  `/tmp/queue-collector-ci-context-green.log`.
- Full queue suite in normal ambient context: **394 passed**,
  `/tmp/queue-collector-local-context-green.log`.
- Ruff across queue source/tests and strict mypy across all eight queue source
  files pass; whitespace checks pass.
- Runtime/workflow/behavior-documentation trees remain identical to approved pin
  `8d9f00ef865ccd1f6999f29ed603415520450412`. Additive history is preserved;
  no squash/rebase, replacement pin or remote action is performed here.

Independent profile-loaded Reviewer Renata approved the readonly test diff with
no findings. It independently ran all eight targeted positive/negative cases
under each ambient pull_request and schedule context: **16 passes**. No files or
state were changed by that review. Parent
retains merge/activation holds pending all actual GitHub CI checks and live gates.
