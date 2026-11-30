---
title: Issue queue runtime
doc_type: reference
status: approved
last_updated: '2026-11-30'
---

# Issue queue runtime

Standard-library Python 3.12 runtime for the two administrative agents. Enrollment
is explicit per repository. The fixed policy path is `.github/issue-queue.json`;
the policy is plain JSON, never imported or executed. See the
[operator runbook](../../docs/runbooks/issue-queue-agents.md) for enrollment,
credential boundaries, recovery and rollout gates.

Run from the repository root (or the extracted trusted runtime root):

```sh
python -m scripts.issue_queue collect --repository OWNER/REPO --mode catchup --runtime-revision FULL_SHARED_SHA --output private/snapshot.json
python -m scripts.issue_queue infer --snapshot private/snapshot.json --output private/proposals.json
python -m scripts.issue_queue preview --snapshot private/snapshot.json --bundle private/proposals.json
python -m scripts.issue_queue apply --snapshot private/snapshot.json --bundle private/proposals.json
```

`collect` needs a repository-scoped `GITHUB_TOKEN` with contents/issue read access.
`infer` needs GitHub Actions OIDC request variables plus the Anthropic federation
configuration; it receives no GitHub repository token. `preview`/`apply` use a
repository token; writes need issue write access. These commands do not acquire
interactive credentials. No runtime packages need installing.

Modes: `event --issue NUMBER` handles one issue, `catchup` handles a bounded
rotating queue, and `group` explicitly considers symptom groups of at least
three issues. Use `--takeover` consistently at every stage only on an authenticated
manual workflow dispatch. Human hold labels remain absolute. The writer performs
the live permission check before manual takeover writes.

The snapshot file wraps the original snapshot, policy/runtime revisions, actor,
takeover flag and trusted hosted run provenance. In Actions, the CLI derives run
ID/attempt from GitHub context and checks the shared revision/repository supplied
directly by the verified workflow. Later jobs require an exact handoff/context
match. The writer receives that context separately from model proposals.
Inference derives the eligible view; apply receives the
original snapshot so pending writes can be reconciled. Completed unchanged work
is filtered before inference. Pending-only recovery produces an empty inference
bundle without provider authentication or paid requests.

Hosted receipts persist the current intent's immutable origin (repository,
shared workflow repository/revision, run ID/attempt) before mutations. Up to 16
distinct resumption attempts are retained in encounter order and saved/read back
before further mutations. Run IDs need not increase. Missing/contradictory context,
unknown pending origins or exhausted history fail before further writes. New
decisions after completed work start a fresh origin/recovery budget. Prior intent
versions follow GitHub comment-history retention; this is not a permanent audit
archive. Local transport fixtures/CLI calls do not assert hosted provenance.

Commands emit aggregate JSON and, in Actions, a step summary. They do not print
issue bodies, prompts, responses, credentials or exception payloads. Exit 1 means
the command did not complete; errors retain safe counters and usage when known.
`argparse` reports invalid command syntax with exit 2. Cost estimates are per
model call, dated, and distinguish unknown usage. Apply/preview repeat the bundle
usage for traceability; add only `new_model_calls` across jobs when counting calls.

Development checks:

```sh
python -m pytest tests/issue_queue
ruff check scripts/issue_queue tests/issue_queue
mypy --strict --explicit-package-bases scripts/issue_queue tests/issue_queue
python -m compileall -q scripts/issue_queue
```

Tests use injected HTTP transports and neutral fixtures. They exercise the CLI,
archive layout, provenance checks, failure summaries and permission boundaries;
they do not substitute for the live federation and write canaries.

Operators can validate a trusted local enrollment file before publishing it using
the supported Python API from the shared runtime checkout:

```python
from scripts.issue_queue.policy import load_policy

policy = load_policy("/path/to/enrolled-repo/.github/issue-queue.json")
```

`load_policy` bounds the file and validates its JSON taxonomy and limits. The
operator establishes trust in the local path. Hosted collection obtains policy
from the enrolled repository's resolved default-branch revision.
