---
id: spec-kitty-bug-report-external-template
title: Spec-Kitty Bug Report Template
doc_type: reference
level: reference
audience: agents_and_humans
status: active
owners: [kent]
last_validated: 2026-12-11
version: 3.0.0
---

# Spec-Kitty Bug Report Template

> **Provenance.** Copied 2026-12-11 from `spec-kitty/spec-kitty-qa`
> `docs/templates/spec-kitty-bug-report-external-template.md` at commit `0edd8a27` and rewritten
> for reporting as an outside user of the open-source project (kentonium3/kg-automation#1216). The
> spec-kitty-qa original is unchanged and is not maintained from here. **Link rewrites:**
> sibling template link `spec-kitty-upstream-comment-template.md` unchanged (same directory);
> `../runbooks/*` unchanged (valid from `docs/diagnostics/`).

The shape for a **new issue** on an upstream tracker: `spec-kitty/spec-kitty` (Python CLI),
`spec-kitty/spec-kitty-redesign` (Go CLI), `spec-kitty/spec-kitty-saas` (product), or
`spec-kitty/spec-kitty-planning` (planning). Use the bug-reporting runbook to select the current
target. For a comment on an *existing* issue, use
[`spec-kitty-upstream-comment-template.md`](./spec-kitty-upstream-comment-template.md) instead —
the choice between them is made by the dedup step in
[`../runbooks/spec-kitty-bug-reporting.md`](../runbooks/spec-kitty-bug-reporting.md).

> **History.** v2.5 (2026-11-27) supported Python and Go with separate build identities. v2.1
> (2026-08-16) restored the AI attribution footer, which an earlier version had dropped by
> accident. v2.0 (2026-08-11) made Suggested Fix welcome and made the build SHA mandatory in
> Environment. This copy (v3.0.0) reports as a user: it follows upstream's own bug-report shape and
> carries no approval line.

## Filing as a user

Upstream's bug template uses the title prefix `[bug] ` and these sections: **What happened**, **What
you expected**, **Steps to reproduce**, **Environment**, **Logs / output**. The body below carries
them, plus the optional Root Cause, Suggested Fix and Workaround sections. File with the `[bug] `
prefix and **set no type, labels, priority, milestone or status** by CLI or API; see
[*Filing as a user*](../runbooks/spec-kitty-bug-reporting.md#filing-as-a-user).

## What this includes, and why

| Section | Why |
|---|---|
| What happened | One paragraph. What breaks and why it matters. |
| What you expected | Per documentation, help text, a flag's own name, or the code's stated intent. |
| Steps to reproduce | Prerequisites / Steps. The minimum for a maintainer to see it. |
| Root Cause | **When known.** Reading the source to find the cause is a contribution, not presumption. |
| Suggested Fix | **When you have one.** Offered as analysis. Maintainers accept, reject or modify it at execution time, so a suggestion costs nothing — while a withheld root cause costs a diagnosis. |
| Workaround Applied | What was done to keep working. Signals real-world impact. |
| Environment | Including the **9-char build SHA**, without which recurrence cannot be told from persistence. |
| Logs / output | Verbatim. |

## What it deliberately omits

- **No private references.** Never link a private repository; readers may lack access. Carry every
  load-bearing fact inline with `file:line` instead.
- **No priority or status.** Those are the maintainers' to set.
- **No open questions or next steps.** Internal.
- **No frontmatter or dates.** The issue tracker has its own metadata.

## Voice

Report as a user who has read the source. State what is broken and what was observed; leave triage,
priority and ownership to the maintainers. Avoid "we" where it stands for a decision — decisions
belong to named people. Never `@mention` a maintainer. Stay forward-looking: what is true now and
what would resolve it, not how understanding evolved.

---

## Template body (copy below this line into the upstream issue)

Title: `[bug] {short title}`

## What happened

{One paragraph. What goes wrong and why it matters. 4-5 sentences max.}

## What you expected

{What should happen per documentation, command help, a flag's own name, or the code's stated intent.}

## Steps to reproduce

### Prerequisites

- `spec-kitty-cli {X.Y.Z} ({org}/{repo} main build, SHA {9char})` — or, for a locally built wheel,
  `spec-kitty-cli {X.Y.Z} (local wheel from {org}/{repo} main, SHA {9char})`.
  For Go use `Spec Kitty Go {displayed version} ({org}/{repo}, SHA {9char}, binary SHA256 {hash})`;
  for Python maintenance builds name the actual branch/tag instead of `main`.
- {Project state: stamped version, topology, anything that had to be true}
- {Workflow position required to hit the bug}

### Steps

```bash
{exact commands to reproduce}
```

## Logs / output

{What actually happens. Include command output verbatim.}

```text
{command output / error message}
```

## Root Cause

<!--
Include when known or strongly traced, and say whether it is confirmed or suspected. Cite source
with file:line. If the cause is genuinely unknown, omit the section rather than speculating — a
wrong theory costs a maintainer more than no theory.
-->

## Suggested Fix

<!--
Include when you have one. Offer it as analysis, not instruction: describe the shape of a fix and
what it would have to account for. If a prior fix left this gap, say which one and why it did not
reach here — that is often the most actionable sentence in the report.
-->

## Workaround Applied

<!--
What was done to keep working. Strip internal references — local issue numbers, mission slugs,
internal script names.

Good:  "Re-stamped the manifest hash to match the current charter, which the code's own comments
        describe as the spurious-staleness case."
Bad:   "Applied the fix from our local issue, tracked in the register."

If there is no workaround, say so. That is impact information.
-->

## Environment

- OS: {e.g., macOS Darwin 25.5.0}
- Implementation: {Python or Go}; executable: {absolute path}
- Runtime/build: {Python version, or Go compiler version and binary SHA256}
- Source: {owner/repo}, {full source commit}; install method: {uv/pipx/wheel/Go build/release archive}
- `spec-kitty-cli {X.Y.Z} ({org}/{repo} main build, SHA {9char})` — or, for a locally built wheel,
  `spec-kitty-cli {X.Y.Z} (local wheel from {org}/{repo} main, SHA {9char})`.
  For Go use `Spec Kitty Go {displayed version} ({org}/{repo}, SHA {9char}, binary SHA256 {hash})`;
  for Python maintenance builds name the actual branch/tag instead of `main`.

⚠ The bare version string is not an identifier — it moves with `main`, and two installs reporting
the same string can be hundreds of commits apart. The SHA is what pins the build.

⚠ **Name the implementation and repository, not just the SHA.** Python uses
`spec-kitty/spec-kitty`; Go uses `spec-kitty/spec-kitty-redesign`. Verify the source SHA exists in
the selected repository and binds to the installed artifact. For Go include the upstream Python
parity pin separately; it is not the Go source SHA. For a comparison, include a build record for
each implementation and equivalent starting project state. See the
[upgrade runbook](../runbooks/spec-kitty-upgrade.md) and
[implementation guide](../runbooks/spec-kitty-implementations.md).

**Verification stated:** {what was reproduced or otherwise verified; suspected vs confirmed cause; checks not performed}

---

**Authored by**: {agent — e.g. Claude Code (Claude Opus 5), Codex (gpt-5.5)} on behalf of {operator}, {YYYY-MM-DD}
**AI-drafted**: this report was drafted by an AI agent from a reproduction run on the build above. It has not been reviewed line by line by a human unless stated here.
