---
id: spec-kitty-upstream-comment-template
title: Spec-Kitty Upstream Issue Comment Template
doc_type: reference
level: reference
audience: agents_and_humans
status: active
owners: [kent]
last_validated: 2026-12-11
version: 3.0.0
---

# Spec-Kitty Upstream Issue Comment Template

> **Provenance.** Copied 2026-12-11 from `spec-kitty/spec-kitty-qa`
> `docs/templates/spec-kitty-upstream-comment-template.md` at commit `0edd8a27` and rewritten for
> reporting as an outside user of the open-source project (kentonium3/kg-automation#1216). The
> spec-kitty-qa original is unchanged and is not maintained from here. **Link rewrites:** sibling
> template links stay `./spec-kitty-…-template.md` (same directory); `../runbooks/*` unchanged
> (valid from `docs/diagnostics/`).

The shape for **commenting on an existing open issue** in `spec-kitty/spec-kitty` (Python) or
`spec-kitty/spec-kitty-redesign` (Go) (confirm the current name against
[`../runbooks/spec-kitty-bug-reporting.md`](../runbooks/spec-kitty-bug-reporting.md)) — as opposed to
filing a new one, which uses the
[bug report template](<./spec-kitty-bug-report-external-template.md>). The choice between them is
made by the dedup step in
[`../runbooks/spec-kitty-bug-reporting.md`](<../runbooks/spec-kitty-bug-reporting.md>).

Use this to confirm a bug still reproduces, supply a build identifier the original report lacked,
add fresh evidence, or answer a maintainer's question.

> **History.** v2.5 (2026-11-27) supported Python and Go. v2.3 (2026-09-13) took closed issues out
> of this template's scope: a closed match now gets a new issue referencing it, and "persistence"
> means a newer build, not a closed issue. v2.1 (2026-08-16) restored the AI attribution footer.
> This copy (v3.0.0) reports as a user: no team label or priority rights, no approval line.

## When to use this (vs. a new report)

| Situation | Use |
|---|---|
| A bug not reported before | [external bug-report template](<./spec-kitty-bug-report-external-template.md>) (file a new issue) |
| An open upstream issue still reproduces on your build | **this template** — recurrence/persistence comment |
| The original report gave only a bare version (no build SHA) and a maintainer needs the exact build | **this template** — supply the pinned build |
| New evidence, a cleaner repro, or a trace to add to an open issue | **this template** — evidence comment |
| A maintainer asked for next steps (e.g. a red-first failing-test PR) | **this template** — response comment |
| A **closed** upstream issue's condition no longer holds | **not this template** — file a new issue referencing it (bug-reporting runbook v2.3, step 2c) |

⚠ **"Persistence" here means a newer *build*, not a closed *issue*.** Recurrence and persistence
below are both build-freshness framings for a comment on an **open** issue. Commenting on a closed
issue was retired in bug-reporting runbook v2.3 — a closed match now gets a new issue that
references the closed one, written from the
[external bug-report template](<./spec-kitty-bug-report-external-template.md>).

## Why this template exists (2026-07-21)

An upstream maintainer pushed back on a comment that referenced a bare `3.2.6`: *"there is no
released 3.2.6 — 3.2.6 is the current in-development version string, so a bare version number
doesn't pin the build you hit."* A version string alone does not identify the build when the CLI is
built from `main` (which moves). Every comment that makes or renews a defect claim **must** pin the
build with a 9-char commit SHA and state whether it confirms recurrence on the *same* build or
persistence on a *newer* one. This template makes that non-negotiable.

## Non-negotiable: pin the build

Never reference a bare version number. State the exact build tested, using the
**Build-ID convention** from the reporting runbook (9-char short SHA):

- **Off-`main` build:** `spec-kitty-cli X.Y.Z (main build, SHA <9char>)` — e.g.
  `3.2.6 (main build, SHA 1cb51fb32)`. Note in prose that `X.Y.Z` may be an *in-development*
  string, so the SHA is the real identifier.
- **Released tag:** `spec-kitty-cli X.Y.Z (pinned tag SHA <9char>)`.

For Python resolve the installed commit from the uv/pipx receipt or local-wheel build record
using [the upgrade procedure](../runbooks/spec-kitty-upgrade.md#1-establish-what-is-installed--the-only-reliable-identifier).
For Go use the retained source/VCS revision and binary checksum per
[the implementation guide](../runbooks/spec-kitty-implementations.md#identify-and-select-a-build).
Never use the Python receipt to identify Go, or substitute an unrelated checkout's current HEAD.

Then say explicitly which of these the comment is:

- **Recurrence (same build)** — "still reproduces on the same build referenced above (`<SHA>`)."
- **Persistence (newer build)** — "still reproduces on a newer build (`<SHA>`), pulled `<date>`,
  which is ahead of the build in the original report."

If the issue you are commenting on gave only a bare version, open the comment by **supplying
the pinned build** the original report should have carried.

## What this template excludes (same discipline as the external report)

- No frontmatter (the tracker has its own metadata) and no internal frontmatter in the pasted comment
- No type, labels, priority, milestone or status — those are the maintainers' to set
- No **Suggested Fix / Proposed Remediation** — drop it; the maintainer knows their codebase
- No internal issue / mission / work-package numbers, helper-script names, or memory references
  (the footer identifies authorship only)
- No `@mention` of a maintainer

## What this template keeps

- A one-line statement of relationship to the issue (confirming / supplying build / adding evidence / responding)
- **Build tested** — pinned per the convention above, with recurrence-vs-persistence framing
- Reproduction **against the selected implementation's current development/maintenance target** — Prerequisites / Steps / Expected / Actual, output verbatim
- Response to the maintainer's direction — only if the comment answers a specific request; cite the
  issue's own *Suggested direction* and any referenced directive (e.g. `DIRECTIVE_041`), and link the
  red-first PR once it exists
- Environment
- **Attribution footer** — the same AI-authorship declaration as every upstream artifact

## Before posting

**Park it for Kent's review; do not post it yourself** (Kent, 2026-12-31, #1285). Save the comment
as `docs/diagnostics/spec-kitty-drafts/<YYYY-MM-DD>-<slug>.md`, name the upstream issue it is for,
and mark the register row "draft parked for Kent's review". It is posted only after Kent approves
it; for spec-kitty and sibling-tooling comments this replaces the 2026-11-30 publish-without-review
permission. The comment must state what was reproduced or verified and what was not checked, and
must never claim a human reviewed wording that was not reviewed. Escalate first for anything beyond
the scoped-autonomy rule in `.agents/rules/cross-repo-standing-rules.md` — a commitment on someone's
behalf, a policy statement, a sensitive disclosure.

⚠ **Do not comment on a CLOSED issue at all.** Bug-reporting runbook v2.3 retired that path: a
closed match whose condition no longer holds gets a **new issue referencing the closed one**, which
is more visible and keeps the history easier to follow. The cross-reference is the reopen signal, so
no maintainer `@mention` is used or needed.

---

## Template body (copy below this line into the upstream issue comment)

{One sentence naming what this comment is: e.g. "Confirming this still reproduces, and pinning the
build the original report was missing." Keep it to a line.}

## Build tested

- {Python or Go}, {owner/repo}, {development/maintenance ref or tag}, SHA {9char}.
- Displayed version: {X.Y.Z}; install method: {method}; Go binary SHA256: {hash, if Go}.
  The source SHA and artifact provenance identify the build; the version string does not.
- {Recurrence: "Same build referenced above." / Persistence: "Newer build than the original report;
  pulled {YYYY-MM-DD}, ahead of {prior SHA / bare version} cited earlier."}

## Reproduction against the current development/maintenance target

### Prerequisites

- {Preconditions: build SHA above, project state, topology — e.g. single_branch, lane-worktree cwd}
- {Workflow position / entry point required to hit the bug}

### Steps

```bash
{exact commands to reproduce, driving the real entry point named in the issue}
```

### Expected Behavior

{What should happen per documentation, command name, or the issue's own stated expectation.}

### Actual Behavior

{What actually happens. Include command output verbatim.}

```text
{command output / error message}
```

## Response to suggested direction

<!--
Optional — include only when the comment answers a maintainer's request or the issue's
"Suggested direction". Acknowledge it by name, cite any referenced directive (e.g.
DIRECTIVE_041), and state concretely what is being done. If the ask is a red-first failing-test
PR, describe the failing test (what entry point it drives, from what cwd/topology) and link the
PR once opened. Do NOT propose a fix to their internals here.
-->

## Environment

- OS: {e.g., macOS Darwin 25.5.0}
- Implementation: {Python or Go}; executable: {absolute path}
- Runtime/build: {Python version, or Go compiler version and binary SHA256}
- Source: {owner/repo}, {full source commit}; install method: {uv/pipx/wheel/Go build/release archive}
- {Python or Go} {displayed version} ({owner/repo}, SHA {9char}, {ref/tag})

**Verification stated:** {what was reproduced or otherwise verified; checks not performed}

---

**Authored by**: {agent — e.g. Claude Code (Claude Opus 5), Codex (gpt-5.5)} on behalf of {operator}, {YYYY-MM-DD}
**AI-drafted**: this comment was drafted by an AI agent from a reproduction run on the build above. It has not been reviewed line by line by a human unless stated here.
