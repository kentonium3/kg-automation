# Data Model: Spec-kitty bug reporting as a user

No runtime data. The entities are documents and their relationships.

| Entity | Identity | Rules |
|---|---|---|
| Source document | path in spec-kitty-qa at a commit | Read only (C-001). One of: bug-reporting runbook, fault protocol, upgrade runbook, implementations companion, external report template, upstream comment template, registry. |
| kg-automation copy | path in kg-automation | Carries a provenance note: source repo, source path, source commit, copy date (C-003). Valid kg-automation frontmatter. All relative links resolve. No company-QA requirement stated as current (NFR-003). |
| Registry row | upstream issue reference | Every source row present with its workaround text (NFR-002). Source rows = origin/main rows + the #7993 row from `68bad769`. |
| Live reference | path + line in kg-automation | Points at a kg-automation copy, never at a spec-kitty-qa procedure path (SC-001). |
| Historical mention | path in the C-002 set | Unchanged. |

## Mapping (source → copy)

| Source (spec-kitty-qa) | Copy (kg-automation) | Previous kg-automation state |
|---|---|---|
| `docs/runbooks/spec-kitty-bug-reporting.md` | `docs/runbooks/spec-kitty-bug-reporting.md` | retired pointer stub |
| `docs/runbooks/spec-kitty-workflow-fault-protocol.md` | `docs/runbooks/spec-kitty-workflow-fault-protocol.md` | retired pointer stub |
| `docs/runbooks/spec-kitty-upgrade.md` | `docs/runbooks/spec-kitty-upgrade.md` | absent |
| `docs/runbooks/spec-kitty-implementations.md` | `docs/runbooks/spec-kitty-implementations.md` | absent |
| `docs/templates/spec-kitty-bug-report-external-template.md` | `docs/diagnostics/spec-kitty-bug-report-external-template.md` | pointer stub |
| `docs/templates/spec-kitty-upstream-comment-template.md` | `docs/diagnostics/spec-kitty-upstream-comment-template.md` | pointer stub |
| `docs/spec-kitty-issues.md` | `docs/diagnostics/spec-kitty-issues.md` | absent |
| — | `docs/diagnostics/spec-kitty-bug-report-template.md` | pointer stub → removed |

## Rewrite classification (per passage in a copy)

| Class | Action |
|---|---|
| Company-QA requirement (`from:qa`, `status:triage`, `qa:failed`, team priority/milestone rights, team queue, QA pipeline, Slack/Linear routing) | remove |
| User rule (verify, dedup open+closed, closed-match → new referencing issue, no maintainer @mentions, attribution, provenance-not-version) | keep |
| History that explains a kept rule | keep, framed as history |
| Machine/hat fact (paths, installers, office hosts) | keep; correct only if wrong |
