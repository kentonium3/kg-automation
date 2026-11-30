---
tags: [issue-queue, automation]
---
# Data Model

## RepositoryPolicy
Version, exact repository identity, managed type names and label catalogs, priority descriptions, triage and hold labels, authenticated bot identity, model ID, processing limits and grouping threshold. JSON data only. Reject unknown keys, invalid identity, intersecting classifier/priority namespaces, missing live labels/types and unsafe limits. Policy source SHA is authoritative collector metadata, never model-generated.

## IssueSnapshot
Repository, number, database ID, node ID, state, title/body, complete bounded comments with author identity, labels/type, parent/subissues, evidence completeness, source fingerprint, and collection revision. Context includes bounded open and recent-closed candidates with explicit coverage. PRs are rejected. Fingerprint excludes own receipt narrative to avoid feedback loops but includes human changes and managed metadata.

## Proposal
Version, mode (classify/organize/group), target IDs, cited evidence IDs, classifier type/nonpriority labels or abstention, organizer priority/duplicate IDs or abstention, grouping parent/member IDs or proposed neutral summary, bounded rationale and usage. It has no arbitrary endpoint, URL, repository, credential, shell or replacement-parent field. Models cannot provide ownership receipts or override trusted policy.

## Receipt
Versioned marker, authenticated bot author, source semantic fingerprint, completed operation IDs, previous and applied managed values, group membership key, short rationale and workflow run reference. Marker alone proves nothing. An existing human priority is protected without an authenticated prior matching receipt; later divergence is a human override. Agent comments are updated only when authored by expected bot and marker/version/schema match.

## State transitions and failure
Collected -> inferred -> locally validated -> fresh-checked -> partially applied -> readback verified -> receipt recorded. Any failure is visible and stops dependent operations; removed triage is the final classifier mutation only after successful metadata readback. External operations are nontransactional. Resume checks live state and operation IDs, not assumed rollback. Parent creation recovery discovers authenticated deterministic group marker before attempting creation. Existing parent membership never gets replaced.

## Review corrections
IssueSnapshot includes complete bounded label actor events and an event watermark; incomplete history blocks ownership-sensitive mutation. Human label removal is sticky ownership even if the label is absent or later restored to the same value. Explicit operator takeover verifies actor repository permission and records a new receipt.
Receipt includes pending/completed/reconciliation-needed state, operation IDs and expected before/after values. It is persisted and read back before the first metadata write. Recovery compares live state, event actors and pending intent; ambiguity halts for manual reconciliation. Parent creation reservations and stable markers prevent blind create retries. Grouping receipts record completed grouping operations for replay safety. Scheduling is external: weekly/manual explicit group mode; daily catchup handles per-issue work only.
