---
id: spec-kitty-workflow-fault-protocol
title: Spec-Kitty Workflow-Fault Detour Protocol
doc_type: runbook
level: howto
audience: agents_and_humans
status: active
owners: [kent]
last_validated: 2026-12-11
version: 3.0.0
---

# Spec-Kitty Workflow-Fault Detour Protocol

> **Provenance.** Copied 2026-12-11 from `spec-kitty/spec-kitty-qa`
> `docs/runbooks/spec-kitty-workflow-fault-protocol.md` at commit `0edd8a27` and rewritten for
> reporting as an outside user of the open-source project (kentonium3/kg-automation#1216). The
> spec-kitty-qa original is unchanged and is not maintained from here. **Link rewrites:**
> `../spec-kitty-issues.md` → `../diagnostics/spec-kitty-issues.md`. The named repo set follows
> `.agents/rules/cross-repo-standing-rules.md` and no longer includes `spec-kitty-qa`.
>
> **2026-12-12:** fixed the "pre-known" rule (step 2, step 4, STOP-B and the registry section): a row
> counts only when some authorized source (row, upstream issue, memory) gives an actual workaround for
> the implementation in use; STOP-B only when none does (post-merge review, two rounds). The source runbook carried this defect.

> **Scope:** spec-kitty and the repos that run missions with it. Third-party tooling is out of
> scope here. Filing mechanics live in [`spec-kitty-bug-reporting.md`](spec-kitty-bug-reporting.md).
> There is no internal mirror issue and no staging tracker: step 2 is a dedup step.

**What this is.** The canonical response to an unexpected spec-kitty **workflow fault** hit while
running a mission, so the detour runs **autonomously** without re-instruction, stopping only where
judgment beyond the authorized scope is genuinely required.

**When it triggers.** ANY unexpected spec-kitty workflow condition during a
mission: missing/inconsistent state; authority confusion (which checkout/branch/
actor owns a step); source/location errors; ambiguous direction forcing retries;
permissions issues; unexpected git conditions (branch/worktree/index/stale); a
command that fails/blocks/produces unexpected output; a gate that won't pass.
(Same trigger set as the "Stop-and-capture" standing rule — this protocol is
*how* you respond to it in the named repo set.)

**Where it applies.** The named repo set, exactly as in `.agents/rules/cross-repo-standing-rules.md`:
`kg-automation`, `spec-kitty`, `spec-kitty-analyzer`, `spec-kitty-saas`, `spec-kitty-telescope`
and `vikunja-harness`. Outside that set the general **stop-and-surface** rule applies — stop,
capture, escalate. If the two lists ever disagree, the standing rule wins; correct this copy.

## Autonomy contract

Run the steps below **autonomously**. The evidence-preservation duty is
**unchanged** — it is met by the diagnose+dedup steps (1–2), *not* by halting.
The **only** stops are:

- **[STOP-A]** a decision outside the scoped-autonomy rule in the standing rules (a commitment on
  someone's behalf, a policy change, a sensitive disclosure, an allegation or contentious
  statement), or an independent team approval requirement. Investigated technical reports and
  recurrence comments do **not** need per-action copy approval.
- **[STOP-B]** when there is **no pre-known workaround** — present continue-vs-abandon. A workaround
  is *pre-known* only when a register row, an upstream issue or a memory note gives an **actual
  workaround that applies to the implementation in use** (Python or Go). Check **all** of those
  sources (the row, the issue it cites, memory) before concluding there is none. A `None known` row,
  or one for the other implementation, is not a workaround by itself; **[STOP-B]** applies only when
  no source gives one.

Everything else proceeds without asking "how should I proceed."

> ⚠ **This protocol governs TOOLING FAULTS ONLY. It is not the whole autonomy story, and the other
> half is what usually ends an unattended run.**
>
> A **mission input question** — a design or scope decision — is not a workflow fault and never
> reaches `[STOP-B]`. The autonomous-run contract
> (`.agents/autopilot/felix-dev-autopilot-contract.md`) governs it, and its
> answer is neither "ask the operator" nor "decide it yourself":
>
> - **Pick the lightest vehicle you are confident needs no operator input.** *"If the agent is not
>   confident the fix needs no operator input, it does NOT start it — it surfaces the decision and
>   moves to the next queue item."*
> - **Blocked needing operator input mid-fix** → back the tree out to the last clean `main`, drop
>   the item, pick a different one. **Never leave a dirty tree or half-merged mission.**
> - **Surface genuine judgment calls in the running report rather than deciding unilaterally**
>   (non-negotiable #6). Surfacing is a *report entry*, not a blocking question.
> - At an ordinary implementation fork, prefer the **reversible / safe / minimal** option and log
>   the decision + rationale.
>
> **The run therefore never halts on a decision — it re-queues.** That only works if the queue has
> more items than the night can consume, so an overnight queue must be over-provisioned on purpose.

## Implementation selection

This detour applies whether the mission uses Python or Go. Capture the selected executable,
implementation, repository and source commit per [the selection guide](spec-kitty-implementations.md).
Both remain testable; do not apply a Python workaround to Go solely because the symptom matches.

## The protocol

### 1. Stop the failing action and fully diagnose the root cause
While the evidence exists and context is fresh. Capture the exact command +
error, the state (git/worktree/event-log/status), and read the tooling source if
needed. **No band-aid before the cause is understood.** Note the spec-kitty build
as **line + SHA** — never a version string, which identifies neither the build nor
the line. Resolve it per [`spec-kitty-upgrade.md`](spec-kitty-upgrade.md) §1a/§1b
(installer paths, the three provenance cases) and cite it per §1c, so recurrence can
be pinned to a build. Use `spec-kitty/spec-kitty` for Python or
`spec-kitty/spec-kitty-redesign` for Go. Product/planning defects keep their own trackers.
For Go, use the Go build record rather than the Python installer receipt.

### 2. Dedup — the register first, then the queue
**Before drafting anything.** Read [`../diagnostics/spec-kitty-issues.md`](../diagnostics/spec-kitty-issues.md).

- An *Expected symptoms* match ends the detour: no report and no workaround are due.
- A defect-row match makes the workaround pre-known, so step 4 applies, **only if** the row gives an
  actual workaround for the implementation in use. A `None known` row, or one for the other
  implementation, does not end the search: read the upstream issue it cites and any memory note
  too, and go to step 5 **[STOP-B]** only when none of the three gives an applicable workaround
  (the row still tells you the defect is already tracked). If every issue the row cites is closed, re-measure on the installed
  build before you rely on it.
- In either case, still search the queue below. The register does not catch duplicates.

The register is checked *first* because it is the only surface that says a symptom is **expected**
(a closed issue's fix can produce alarming output; only the register says "this is the fix").

Then search the upstream queue, open **and** closed:

```bash
SK_ISSUE_REPO=spec-kitty/spec-kitty-redesign  # Go; use spec-kitty/spec-kitty for Python
gh search issues --repo "$SK_ISSUE_REPO" --state open "<symptom keywords>"
gh search issues --repo "$SK_ISSUE_REPO" --state closed "<symptom keywords>"
```

Search both CLI trackers for shared symptoms, preserving each implementation's build identity.
Run the reporting runbook's intent check (`rg` over the selected implementation's tests: Python
`tests/`, Go `*_test.go`).

Classify: **none** → new report; **open match** → recurrence/persistence comment; **closed match** →
new issue referencing the closed one; **closed and what you see is the fix** → not a bug, record it
and stop. This follows reporting runbook v2.3 and supersedes any older closed-issue rule.

There is no staging tracker. If a finding needs investigation before it can be filed, keep the
working notes in the mission or in a local diagnostics file, not in a private tracker.

### 3. Draft the report the dedup classified
Per [`spec-kitty-bug-reporting.md`](spec-kitty-bug-reporting.md).

- **New** → the [external report template](../diagnostics/spec-kitty-bug-report-external-template.md).
  Root cause and suggested fix are welcome where you have them; offer them as analysis, not instruction.
- **Recurrence / persistence** → the [upstream comment template](../diagnostics/spec-kitty-upstream-comment-template.md).
  It mandates the 9-char build SHA (never a bare version) and the recurrence-vs-persistence framing.
- **Closed upstream issue** → a new report with a working `owner/repo#number` cross-reference
  naming the acceptance that no longer holds. Do not post a persistence/reopen comment and never
  `@mention` a maintainer.

Publish the investigated report or recurrence comment under the scoped-autonomy rule in
`.agents/rules/cross-repo-standing-rules.md`: **per-action copy approval is not required** for
trusted technical reports. **[STOP-A]** applies only to decisions beyond that scope or an
independent team approval requirement. Set no type, labels, priority, milestone or status when
filing (see the reporting runbook, *Filing as a user*).

*(Etiquette is unchanged: a pristine, high-diligence reproduction before any claim; the AI
attribution footer on every issue and comment, never claiming a human review that did not happen;
never link a private repository upstream.)*

### 4. Apply the known workaround
If a workaround is **pre-known** (an actual workaround, found in the register row, the upstream issue
it cites or a memory note, that applies to the implementation in use; `None known` does not count,
but check all three sources first) → **apply it and
continue the mission.**
Record what was applied, in the commit or the mission's running report. If the defect is open and
the workaround is not yet in the register, add a one-line row: symptom keywords, `owner/repo#n`, a
one-sentence workaround and a retirement condition you can test. Evidence goes in the upstream
issue.

### 5. No known workaround
**[STOP-B]** Present the options: **continue** the mission with a scoped manual step, or
**abandon** it. Include the diagnosis and why no workaround is known. Do **not** improvise one.

---

## Known-Workarounds Registry

The registry lives at [`../diagnostics/spec-kitty-issues.md`](../diagnostics/spec-kitty-issues.md),
so it can be read from any context and each row can carry a retirement condition.

That file is what makes step 4 autonomous: if the symptom has a row that gives an actual workaround
for the implementation in use, the workaround is pre-known and you apply it and continue. If the row
says `None known`, applies to the other implementation, or there is no row, check the upstream issue
and memory before deciding; if none of the sources gives an applicable workaround it is **[STOP-B]** — an improvised workaround is a
silent workaround and is prohibited.

## Cross-references
- Filing mechanics: [`spec-kitty-bug-reporting.md`](spec-kitty-bug-reporting.md).
- Workaround register: [`../diagnostics/spec-kitty-issues.md`](../diagnostics/spec-kitty-issues.md).
- The always-on directive that invokes this runbook: `.agents/rules/cross-repo-standing-rules.md` → "Spec-kitty workflow-fault detour protocol (named repo set)".
- Reconciled with (narrows, for the named set): the "Stop-and-capture on unexpected spec-kitty behavior" standing rule.
- Build identification and comparison for recurrence notes: [`spec-kitty-upgrade.md`](spec-kitty-upgrade.md)
  §0 rules, §1a/§1b/§1c, §2a — **the canonical source.** (Personal-tree memory about spec-kitty
  versions is pipx- and Mac-shaped and goes stale silently; do not use it to identify a build.)
