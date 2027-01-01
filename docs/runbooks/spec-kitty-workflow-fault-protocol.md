---
id: spec-kitty-workflow-fault-protocol
title: Spec-Kitty Workflow-Fault Detour Protocol
doc_type: runbook
level: howto
audience: agents_and_humans
status: active
owners: [kent]
last_validated: 2026-12-31
version: 4.0.0
---

# Spec-Kitty Workflow-Fault Detour Protocol

> **Provenance.** Copied 2026-12-11 from `spec-kitty/spec-kitty-qa`
> `docs/runbooks/spec-kitty-workflow-fault-protocol.md` at commit `0edd8a27` and rewritten for
> reporting as an outside user of the open-source project (kentonium3/kg-automation#1216). The
> spec-kitty-qa original is unchanged and is not maintained from here. **Link rewrites:**
> `../spec-kitty-issues.md` → `../diagnostics/spec-kitty-issues.md`. The scope follows
> `.agents/rules/cross-repo-standing-rules.md`: every repo where spec-kitty is used as a customer
> (ruling D1). Ruling D4 only leaves the spec-kitty-qa charter file unedited; it does not exempt
> that repo from this protocol.
>
> **2026-12-12:** fixed the "pre-known" rule (step 2, step 4, STOP-B and the registry section). Superseded
> on 2026-12-31: a workaround no longer has to be pre-known (see the changelog below).
>
> ⚠ **What reverses (2026-12-31, #1285).** Before 2026-12-31 the rule was to stop on every fault, or,
> in a named repo set, to halt at **[STOP-B]** when no workaround was pre-known; improvised workarounds
> were banned; and investigated reports were posted upstream without Kent's review. A session holding
> the old text will stall work and post reports Kent hasn't seen. Now: capture, diagnose, check the
> backlog, work around safely (your own workaround counts), record it, and **park** the upstream draft
> for Kent. **[STOP-B]** is now the material-loss stop.

> **Scope:** spec-kitty and the repos that run missions with it. Third-party tooling is out of
> scope here. Filing mechanics live in [`spec-kitty-bug-reporting.md`](spec-kitty-bug-reporting.md).
> There is no internal mirror issue and no staging tracker: step 2 is a dedup step.

**What this is.** The canonical response to an unexpected spec-kitty **workflow fault** hit while
running a mission, so the detour runs **autonomously** without re-instruction, and work continues.
The rule it implements is § "Spec-kitty workflow faults" in `.agents/rules/cross-repo-standing-rules.md`
(Kent, 2026-12-31, #1285); if the two ever disagree, the standing rule wins and this copy is corrected.

**When it triggers.** ANY unexpected spec-kitty workflow condition during a
mission: missing/inconsistent state; authority confusion (which checkout/branch/
actor owns a step); source/location errors; ambiguous direction forcing retries;
permissions issues; unexpected git conditions (branch/worktree/index/stale); a
command that fails/blocks/produces unexpected output; a gate that won't pass.
(Same trigger set as the standing rule — this protocol is *how* you respond to it.)

**Where it applies.** Every repo where spec-kitty is used as a customer (ruling D1, 2026-12-31). The
named repo set is retired. It does not cover contribution work on spec-kitty's own source, which has
its own carve-out in `~/.claude/CLAUDE.md`.

## Autonomy contract

Run the steps below **autonomously**. The evidence-preservation duty is
**unchanged** — it is met by capture, diagnosis and the parked draft (steps 1, 2 and 5), *not* by
halting. The **only** stops are:

- **[STOP-A]** a decision outside the scoped-autonomy rule in the standing rules (a commitment on
  someone's behalf, a policy change, a sensitive disclosure, an allegation or contentious
  statement), or an independent team approval requirement. This stop is unchanged.
- **[STOP-B] Material loss of work.** Stop for Kent only when **every** available workaround would
  lose committed or uncommitted work, rewrite pushed history, or destroy mission state or the fault
  evidence. Present the options with the evidence. Auto-drive does not change this.

The lack of a pre-known workaround is **no longer** a stop: work one out (step 3). Posting upstream
is not a stop either: the draft is parked and work continues (step 5).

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

### 1. Pause the failing action, capture the evidence and diagnose the root cause
Capture **before any workaround touches the state**, while the evidence exists and context is
fresh. Capture the exact command + error, the state (git/worktree/event-log/status), and read the tooling source if
needed. **No band-aid before the cause is understood.** Note the spec-kitty build
as **line + SHA** — never a version string, which identifies neither the build nor
the line. Resolve it per [`spec-kitty-upgrade.md`](spec-kitty-upgrade.md) §1a/§1b
(installer paths, the three provenance cases) and cite it per §1c, so recurrence can
be pinned to a build. Use `open-kitty/spec-kitty` for Python or
`spec-kitty/spec-kitty-redesign` for Go. Product/planning defects keep their own trackers.
For Go, use the Go build record rather than the Python installer receipt.

### 2. Dedup — the register first, then the queue
**Before drafting anything.** Read [`../diagnostics/spec-kitty-issues.md`](../diagnostics/spec-kitty-issues.md).

- An *Expected symptoms* match ends the detour: no report and no workaround are due.
- A defect-row match gives you a workaround to prefer in step 3 **if** the row gives an actual
  workaround for the implementation in use. A `None known` row, or one for the other
  implementation, does not end the search: read the upstream issue it cites and any memory note
  too. If none of them gives an applicable workaround, you work one out in step 3 (the row still
  tells you the defect is already tracked). If every issue the row cites is closed, re-measure on
  the installed build before you rely on it.
- In either case, still search the queue below. The register does not catch duplicates.

The register is checked *first* because it is the only surface that says a symptom is **expected**
(a closed issue's fix can produce alarming output; only the register says "this is the fix").

Then search the upstream queue, open **and** closed:

```bash
SK_ISSUE_REPO=spec-kitty/spec-kitty-redesign  # Go; use open-kitty/spec-kitty for Python
gh search issues --repo "$SK_ISSUE_REPO" --state open "<symptom keywords>"
gh search issues --repo "$SK_ISSUE_REPO" --state closed "<symptom keywords>"
```

Search both CLI trackers for shared symptoms, preserving each implementation's build identity.
Run the reporting runbook's intent check (`rg` over the selected implementation's tests: Python
`tests/`, Go `*_test.go`).

Classify: **none** → new report; **open match** → recurrence/persistence comment; **closed match** →
new issue referencing the closed one; **closed and what you see is the fix** → not a bug, record it
and end the detour. This follows reporting runbook v2.3 and supersedes any older closed-issue rule.

There is no staging tracker. If a finding needs investigation before it can be filed, keep the
working notes in the mission or in a local diagnostics file, not in a private tracker.

### 3. Choose a safe workaround and keep working
Prefer, in order:

1. a **register** workaround (an actual workaround for the implementation in use);
2. one **documented upstream** (the issue the row cites, or the issue you found in step 2), or in a
   memory note;
3. **a new one you work out yourself.** That is allowed since 2026-12-31 (#1285).

A workaround is **safe** when it loses no work and leaves the mission recoverable. A safe
workaround never bypasses a review, CI, acceptance or merge gate, never records a verdict that was
not earned, and never circumvents a permission denial or guard. If every
workaround you can find would lose work, rewrite pushed history, or destroy mission state or the
fault evidence, that is **[STOP-B]** (below). Otherwise apply it and **continue the mission**.

**Record what you did**, in the mission record (commit message or the mission's running report) and
in the register row. If the defect has no row yet, add one: symptom keywords, `owner/repo#n` (or the
parked draft's path until it is filed), a one-sentence workaround and a retirement condition you can
test. Working around a fault is expected; what stays prohibited is a **silent** workaround, one that
skips steps 1, 2 or 5, or goes unrecorded.

#### 3a. Hand-editing workflow state (ruling D2, last resort)
Hand-editing `status.events.jsonl`, `status.json` or `lanes.json` is **pre-approved only when it is
the only recovery option**, the alternative being to stall the work.

1. **Try a supported command first** — e.g. `spec-kitty agent tasks move-task <WP> --to <lane> --force
   --note "<reason>"` — and record why it could not recover the state.
2. **Preserve the actual pre-edit contents** in the fault record — a copy of each file or a patch
   that restores it. Hashes alone are not enough. A commit reference counts only when that commit
   holds the exact pre-edit bytes (the file is committed and unchanged since).
3. **`status.events.jsonl` — append only.** Add a new event; never edit or delete existing lines.
   Keep the reduction semantics: the log is reduced by sorting on `(lamport_clock, timestamp,
   event_id)`, not by file order, so give the new event a lamport clock above the current maximum
   for that WP, a current timestamp and a fresh `event_id`, with an actor that names you.
4. **`status.json` and `lanes.json` — snapshots.** Change only the fields that need it, and keep the
   result valid JSON (parse it after the edit).
5. **Verify and record.** Confirm the reduced view (`status.json`, or `spec-kitty agent tasks
   status`) shows the intended state, then record the diff in the fault record and in the parked
   draft (step 5), so Kent sees it when he reviews.

### 4. Draft the report the dedup classified
Per [`spec-kitty-bug-reporting.md`](spec-kitty-bug-reporting.md).

- **New** → the [external report template](../diagnostics/spec-kitty-bug-report-external-template.md).
  Root cause and suggested fix are welcome where you have them; offer them as analysis, not instruction.
- **Recurrence / persistence** → the [upstream comment template](../diagnostics/spec-kitty-upstream-comment-template.md).
  It mandates the 9-char build SHA (never a bare version) and the recurrence-vs-persistence framing.
- **Closed upstream issue** → a new report with a working `owner/repo#number` cross-reference
  naming the acceptance that no longer holds. Do not post a persistence/reopen comment and never
  `@mention` a maintainer.

Include the workaround you applied in step 3, and any D2 hand-edit with its before and after.

*(Etiquette is unchanged: a pristine, high-diligence reproduction before any claim; the AI
attribution footer on every issue and comment, never claiming a human review that did not happen;
never link a private repository upstream.)*

### 5. Park the draft for Kent's review
**Do not post.** For spec-kitty and sibling-tooling reports, this replaces the 2026-11-30
scoped-autonomy permission to publish without review (#1285).

1. Save the draft as `docs/diagnostics/spec-kitty-drafts/<YYYY-MM-DD>-<slug>.md` in kg-automation
   (see that directory's [README](../diagnostics/spec-kitty-drafts/README.md)). One file per report;
   a recurrence comment names the upstream issue it is for.
2. **Write it as public copy.** kg-automation is public, so a committed draft is visible before
   Kent reviews it: no secrets, no private repository names, paths or content. Keep the raw
   evidence in the mission record and summarise it in the draft.
3. Add or update the register row in [`../diagnostics/spec-kitty-issues.md`](../diagnostics/spec-kitty-issues.md)
   with the status **"draft parked for Kent's review"** and a link to the draft. Register rows need
   no review.
4. **Land them through a PR.** From any repo, commit the draft and the row on a separate
   kg-automation worktree and branch and open a PR; never push to `main`. The kg-automation lead
   merges it.
5. **Keep working** on your own task meanwhile. Kent reviews the parked queue when he chooses.
6. After Kent approves, file it per the reporting runbook (*Filing as a user*: set no type, labels,
   priority, milestone or status). In the same commit, update the row with the upstream
   `owner/repo#n`, remove the parked status, and delete the draft file.

**[STOP-A]** still applies to any decision beyond the scoped-autonomy rule or an independent team
approval requirement.

### [STOP-B] Material loss of work
Only when every available workaround would lose committed or uncommitted work, rewrite pushed
history, or destroy mission state or the fault evidence. Present the options (for example, a manual
step that loses the named work, or pausing the mission) with the diagnosis and the evidence. Do
not choose a lossy option yourself.

---

## Known-Workarounds Registry

The registry lives at [`../diagnostics/spec-kitty-issues.md`](../diagnostics/spec-kitty-issues.md),
so it can be read from any context and each row can carry a retirement condition.

Check it first (step 2) and prefer its workaround (step 3). If the row says `None known`, applies
to the other implementation, or there is no row, check the upstream issue and memory; if none of
them gives an applicable workaround, work one out yourself and record it in a row (step 3). Rows
also carry the status "draft parked for Kent's review" while a report waits in
`spec-kitty-drafts/` (step 5).

## Cross-references
- Filing mechanics: [`spec-kitty-bug-reporting.md`](spec-kitty-bug-reporting.md).
- Workaround register: [`../diagnostics/spec-kitty-issues.md`](../diagnostics/spec-kitty-issues.md).
- The always-on rule this runbook implements: `.agents/rules/cross-repo-standing-rules.md` →
  "Spec-kitty workflow faults: capture, work around, continue" (and "Spec-kitty upstream
  dispositions and the fault runbook").
- Parked drafts: [`../diagnostics/spec-kitty-drafts/`](../diagnostics/spec-kitty-drafts/README.md).
- Build identification and comparison for recurrence notes: [`spec-kitty-upgrade.md`](spec-kitty-upgrade.md)
  §0 rules, §1a/§1b/§1c, §2a — **the canonical source.** (Personal-tree memory about spec-kitty
  versions is pipx- and Mac-shaped and goes stale silently; do not use it to identify a build.)

## Changelog
- **4.0.0 (2026-12-31, #1285, Kent):** continue with a safe workaround, including one the agent works
  out itself, and record it; park upstream drafts in `docs/diagnostics/spec-kitty-drafts/` for Kent's
  review instead of posting; **[STOP-B]** is now material loss of work only; D2 hand-edit procedure
  added (step 3a); applies in every customer repo, named repo set retired. Steps reordered to
  capture/diagnose → dedup → workaround → draft → park.
- **3.0.0 (2026-12-11, #1216):** copied from spec-kitty-qa and rewritten for reporting as an outside user.
