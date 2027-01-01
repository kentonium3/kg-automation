---
id: spec-kitty-bug-reporting
title: Spec-Kitty Bug Reporting
doc_type: runbook
level: howto
audience: agents_and_humans
status: active
owners: [kent]
last_validated: 2026-12-31
version: 3.1.0
---

# Spec-Kitty Bug Reporting

> **Provenance.** Copied 2026-12-11 from `spec-kitty/spec-kitty-qa`
> `docs/runbooks/spec-kitty-bug-reporting.md` at commit `0edd8a27` and rewritten for reporting as
> an outside user of the open-source project (kentonium3/kg-automation#1216). The spec-kitty-qa
> original is unchanged and is not maintained from here. **Link rewrites:**
> `../spec-kitty-issues.md` → `../diagnostics/spec-kitty-issues.md`;
> `../templates/` → `../diagnostics/spec-kitty-bug-report-external-template.md` and
> `../diagnostics/spec-kitty-upstream-comment-template.md`;
> `qa-verdict-writer.md` and `cli-qa.md` links removed together with the passages they served.
>
> **2026-12-12:** step 2a no longer says a defect-row match always means "apply the workaround";
> `None known` and other-implementation rows are not workarounds by themselves, but all sources are checked (post-merge review, with the
> fault-protocol fix). The source runbook carried this defect.
>
> **2026-12-31 (#1285, Kent):** step 4 is now **PARK** — drafts go to
> `docs/diagnostics/spec-kitty-drafts/` for Kent's review and are filed only after he approves.
> For spec-kitty and sibling-tooling reports this replaces the 2026-11-30 publish-without-review
> permission. A missing workaround no longer stops the mission; step 2a now points to the fault
> protocol's step 3 (work one out and record it). **What reverses:** a session holding the older
> text will post reports Kent hasn't seen.

> **Repointed 2026-12-15.** The Python CLI and the other open-source repositories moved to the
> `open-kitty` org; the `spec-kitty` org closes at the end of 2026. Three trackers named here did not
> move and close with it: `spec-kitty/spec-kitty-redesign` (Go CLI), `spec-kitty/spec-kitty-saas` and
> `spec-kitty/spec-kitty-planning`. Where Go, SaaS and planning defects are filed after that is not
> yet decided. `spec-kitty/spec-kitty-qa` did not move either. `gh search` does not resolve the old
> org names, so search under `open-kitty`. Dated notes and measurements keep the names they were
> written with.

How to report defects in **spec-kitty** to the upstream trackers as an **outside user** of the
open-source project: `open-kitty/spec-kitty` (Python CLI), `spec-kitty/spec-kitty-redesign`
(Go CLI), `spec-kitty/spec-kitty-saas` (the product) and `spec-kitty/spec-kitty-planning`
(planning).

**Posture.** The company behind spec-kitty has ceased operations; the project continues as open
source. Reports are filed as a user: no team label, priority, milestone or status is set, and there
is no QA queue or staging tracker. Everything the original runbook required *of a user* is kept:
verify before filing, run the intent check, deduplicate against open **and** closed issues, pin the
build, disclose AI authorship.

> **History.** The company-QA original reached v2.12 (2026-11-27). Its version notes recorded the
> rules this copy keeps, in short: the attribution footer is mandatory (v2.1); a closed match gets a
> **new issue** that references the closed one rather than a comment on it (v2.3); the register
> holds every open defect, with `None known` when there is no workaround (v2.11); and both CLI
> implementations are tracked separately (v2.12). The company-only mechanisms those notes also
> describe (team labels, QA outcome labels, a staging tracker, a QA verdict writer) are not part of
> this copy.

## Scope

**In scope:** defects in the spec-kitty CLI, its skills, its templates and its generated artifacts,
reported to `open-kitty/spec-kitty` for Python or `spec-kitty/spec-kitty-redesign` for Go.
Identify the actual executable and repository before deduplication or drafting, using
[Select and test Python or Go](spec-kitty-implementations.md). Search both trackers for shared
symptoms, but file against the implementation reproduced. If both are affected, carry evidence
for each; cross-link separate implementation fixes rather than automatically duplicating reports.

**Not in scope:** defects in the SaaS product (file those in
`spec-kitty/spec-kitty-saas`), planning-surface defects (file those in
`spec-kitty/spec-kitty-planning`), and any third-party tooling.

## Where things live

| Surface | Purpose |
|---|---|
| `open-kitty/spec-kitty` / `spec-kitty/spec-kitty-redesign` issues | **Python / Go CLI trackers.** Each CLI issue lives its lifecycle in the repository that owns its fix. Their siblings `spec-kitty/spec-kitty-saas` and `spec-kitty/spec-kitty-planning` do the same for the product and the planning surface. |
| [`docs/diagnostics/spec-kitty-issues.md`](../diagnostics/spec-kitty-issues.md) | **The workaround register.** What we do differently while an issue is open. Never duplicates upstream status. Canonical here; agents add and retire rows in this file. |
| [Bug report template](../diagnostics/spec-kitty-bug-report-external-template.md) and [comment template](../diagnostics/spec-kitty-upstream-comment-template.md) | The report and comment shapes. |

The register and the tracker answer different questions. The tracker answers *"is this fixed?"*
The register answers *"what do I have to do about it today?"* Those have different lifecycles — a
workaround outlives the fix, surviving until you run a release that consumes it.

## Lifecycle

```text
1. ENCOUNTER    An unexpected spec-kitty condition surfaces during work.
                Mid-mission? The workflow-fault detour protocol governs how you
                respond in the moment; this runbook governs the reporting.

2. DEDUP        ── REQUIRED, AND BEFORE YOU DRAFT ANYTHING ──
                a. Read docs/diagnostics/spec-kitty-issues.md. If the symptom
                   matches an Expected-symptoms row, you are done. If it matches
                   a defect row, note the workaround it gives for your
                   implementation; a `None known` row or one for the other
                   implementation is not enough by itself, so also note the
                   cited upstream issue and any memory note. Continue to 2b
                   either way: the workaround is chosen and applied only after
                   the backlog check (fault protocol, step 3; order: capture →
                   diagnose → register → upstream → workaround → draft/park).
                   If every issue that row cites is closed, re-measure on your
                   build before you trust the row (Retiring a row).
                b. Search the upstream queue, open AND closed:
                     gh search issues --repo <implementation-owner/repo> \
                       --state open "<symptom keywords>"
                     gh search issues --repo <implementation-owner/repo> \
                       --state closed "<symptom keywords>"
                   Use `open-kitty/spec-kitty` for Python or
                   `spec-kitty/spec-kitty-redesign` for Go. Search both for
                   shared CLI symptoms, and the relevant product/planning
                   tracker when ownership is unclear. Old links to transferred
                   repositories redirect; search the current names.
                   (Equivalent, one call:
                     gh issue list --repo <owner/repo> --state all \
                       --search "<symptom keywords>")
                c. Classify the result:
                     none            → new issue (step 3)
                     open match      → RECURRENCE comment
                     closed match    → NEW ISSUE that references the closed
                                       one — not a comment on it (see v2.3)
                     closed, and the behaviour you see IS the fix
                                     → not a bug; record it and stop

                d. ── INTENT CHECK — REQUIRED for any "they forgot / missed /
                   failed to X" finding ──
                   Search the IMPLEMENTATION'S OWN TESTS, in your local clone of
                   the repository you are about to report against, for the
                   mechanism you are about to say is missing:
                     rg -n -F -- '<mechanism>' ~/repos/spec-kitty/tests
                   For Go, from the matching Go checkout:
                     rg -n -F --glob '*_test.go' -- '<mechanism>' ~/repos/<go-checkout>
                   Use the code token (for example `verified=True`) as the
                   mechanism, and search the relevant symbols too. A no-match
                   result is not proof that intent is absent: read nearby
                   tests and comments as well.
                   Read every hit AND its docstring or Go test comments. A
                   behaviour pinned by a green test is a DECISION, not an
                   oversight, and filing it as one is the cry-wolf case. If it
                   is pinned, the finding does not die — it becomes "this
                   decision's premise has changed, here is why", which is a
                   different and better claim.
                   For a closed match (2c's new-issue case), also read what the
                   fix actually did (`git log -S`, the fix commit, its tests)
                   before saying what it missed. Closing the issue is not the
                   same as the condition holding — say which acceptance no
                   longer holds, and be explicit about which parts of your
                   finding are environment-specific rather than universal.

3. DRAFT        New issue      → docs/diagnostics/spec-kitty-bug-report-external-template.md
                Existing issue → docs/diagnostics/spec-kitty-upstream-comment-template.md
                Both mandate the 9-char build SHA. Neither carries a link to a
                private repository.
                ── The attribution footer is MANDATORY ──
                Every issue body and every comment ends with an AI-authorship
                disclosure (see Required evidence and the templates). It names
                the operator and the agent and model, and the date. It never
                claims that a human reviewed the copy unless that actually
                happened. Copy composed ad hoc instead of from the template
                still needs it — that is how it gets missed.

4. PARK, THEN   Do not post. Save the draft as
   FILE         docs/diagnostics/spec-kitty-drafts/<YYYY-MM-DD>-<slug>.md and
                mark its register row "draft parked for Kent's review"
                (#1285; this replaces the 2026-11-30 publish-without-review
                permission for spec-kitty and sibling-tooling reports). Keep
                working. Kent approves the draft; then file it:
                  gh issue create --repo <implementation-owner/repo> \
                    --title "[bug] <title>" --body-file <path>
                (Python: open-kitty/spec-kitty; Go: spec-kitty/spec-kitty-redesign;
                SaaS/planning keep their own repos; or `gh issue comment` for
                an existing one.) Set NO type, labels, priority, milestone or
                status — see Filing as a user, below. Then update the row with
                the owner/repo#number and clear the parked status. Escalate
                first for anything beyond the scoped-autonomy rule —
                commitments on someone's behalf, policy statements, sensitive
                disclosures, allegations.

5. REGISTER     Do this when you park, not after filing. For every OPEN
                defect, add a one-line row to
                docs/diagnostics/spec-kitty-issues.md. Give the symptom
                keywords, the reference as owner/repo#number (never a bare
                number; while parked, the draft's path), a one-sentence
                workaround and a retirement condition you can test.
                Evidence goes in the upstream issue, not in the row. With no workaround, write `None known` and what is safe
                to do meanwhile: a found defect with no workaround is
                information too.
```

### Why dedup is step 2 and not step 5

Because the cost of skipping it is paid in drafting, not in filing. A batch of fifteen findings
written up in August 2026 contained five issues that were already tracked, and one non-bug. The
upstream queue caught the five. The register caught one, the non-bug, which it already described
correctly. All of that was written before anyone checked. Dedup after drafting saves a bad filing;
dedup before drafting saves the draft. The queue is where duplicates are caught, so 2b is never
optional.

The register is checked *first* because it answers a question the queue cannot: whether the
symptom is expected (its *Expected symptoms* table). #2534 is closed and its fix produces an
alarming-looking warning; only the register says "this is the fix, ignore it."

### Why 2d exists, and why prose was not enough

"Don't file when the behaviour is a known fix working as designed" was already written down (see
*When to file*, below) — and it still failed, on 2026-08-16, in the most public way available.

A finding went to a **closed** upstream issue claiming an invitation-ownership predicate had
"forgotten" a `verified=True` filter. Every fact in it was true and reproduced live. But three
green tests in the product pinned that behaviour deliberately, and one of them
(`test_an_unverified_invited_address_can_still_accept`) argued against that exact fix **by name** —
*"Requiring a verified address is the obvious stricter fix and it is wrong"*. The fix for that
issue had also not touched the predicate at all: it moved *when* the grant happens. The comment
recommended, to the people who wrote it, the thing they had already considered and rejected in
writing. It had to be corrected the same day.

Dedup ran that day, correctly, and could not have caught it — **dedup asks whether something has
been REPORTED; it never asks whether it was DECIDED.** The implementation's own docstring was read
and quoted internally, and that was still not enough: a docstring tells you what the code does,
while the tests tell you what the authors intended and what they already ruled out.

The rule existed; what it lacked was a step you can *run*. Dedup is reliable because it has a
command and an output you can point at. 2d gives the intent check the same property. The cost of
skipping it is not a wasted draft — it is credibility with the people whose software is being
checked, and they get it back the moment they run their own suite and find a green test saying the
report is wrong.

**2d is one instance of a general rule**, and the general rule is worth knowing because it applies
long before you reach a filing: **measure, don't derive** — a claim about what the system does
requires a probe, not a reading. See `docs/design/engineering-principles.md`.

On 2026-08-24 two findings were filed in a private tracker *before* dedup ran, on the reasoning that
the repo was exempt from the copy gate. Both had root causes that measurement disproved. Any copy
gate governs whether the words are approved; **this runbook governs whether the finding is real**,
and skipping the second because the first does not apply is a category error. Run steps 2 and 2d
before filing anywhere.

⚠ **Write references so GitHub actually links them**, or the closed-match rule does not work.
GitHub autolinks a bare `#171` within the same repo and `owner/repo#171` across repos. An
abbreviated `planning#171` or `saas#403` is **plain text** — it does not link and it does not
create the cross-reference event on the target. Found 2026-09-13, when nine such references in a
freshly filed issue all failed to link and had to be corrected by editing posted public copy. The
register is not GitHub, so there `owner/repo#number` is required for a different reason: a bare
number resolves to nothing.

## Filing as a user

File with upstream's own bug template shape: the title prefix `[bug] ` and the template's sections,
**What happened / What you expected / Steps to reproduce / Environment / Logs / output**. The
[bug report template](../diagnostics/spec-kitty-bug-report-external-template.md) carries them.

**Set no type, labels, priority, milestone or status by CLI or API.** Classification belongs to the
maintainers.

**Why no labels.** Measured 2026-12-11: the operator's account still has maintain and triage
access on `spec-kitty/spec-kitty` and `spec-kitty/spec-kitty-open-packs`, left over from the
company era. Reporting as a user means not using it, and an outside contributor would not have it.
GitHub drops label and type arguments from users without triage, and `gh issue create` exits 0 when
it does, so the omission is also the only honest record of what a user's filing looks like. Upstream's
template sets the native Bug type when an issue is opened through the web form; filing from the CLI
leaves the type to the maintainers, who triage.

## Build-ID convention

State the implementation and repository as well as the source SHA. Python keeps the uv/pipx
probes below. Go uses its build record, embedded VCS revision where available and binary SHA256;
record the Go compiler and upstream parity pin separately. See
[build selection and provenance](spec-kitty-implementations.md#identify-and-select-a-build).
Never read the Python receipt to identify the active Go binary.

For example: `Spec Kitty Go <displayed version> (spec-kitty/spec-kitty-redesign, SHA <9char>,
binary SHA256 <hash>)`; for Python retain `spec-kitty-cli <version> (open-kitty/spec-kitty,
<development/maintenance ref or tag>, SHA <9char>)`.

Always identify the build by a **9-character short SHA**, not the version string alone — a version
such as `3.2.6` can be an in-development string that does not pin a build.

- **Off-`main` build:** `spec-kitty-cli X.Y.Z (main build, SHA <9char>)`
- **Released tag:** `spec-kitty-cli X.Y.Z (pinned tag SHA <9char>)`

```bash
# uv install (current toolchain). No `find-links` and no `direct_url.json` means a PyPI install.
cat ~/.local/share/uv/tools/spec-kitty-cli/uv-receipt.toml

# pipx install (legacy — this path no longer exists on a uv-managed machine)
python3 -c "import glob,json,os; \
p=glob.glob(os.path.expanduser('~/.local/pipx/venvs/spec-kitty-cli/lib/python*/site-packages/spec_kitty_cli-*.dist-info/direct_url.json')); \
print(json.load(open(p[0]))['vcs_info']['commit_id'][:9])"
```

⚠ **The version string alone is not a build identity.** The PyPI `spec-kitty-cli` and a source
build can carry the *same* version string while being different lineages, so
`spec-kitty --version` cannot tell them apart. In the receipt, a `[tool.options] find-links` pointing
at a local dist directory is a locally built asset pair; no `find-links` and no `direct_url.json` is a
PyPI install. Full procedure: [`spec-kitty-upgrade.md`](spec-kitty-upgrade.md).

*(The pipx command above was the only probe this runbook carried until 2026-09-04. On a uv-managed
machine `~/.local/pipx/venvs/spec-kitty-cli` does not exist and the glob raises `IndexError`.)*

The SHA is mandatory in every filed issue and every comment. A comment that renews a defect claim
without one cannot be acted on — a maintainer cannot tell recurrence from persistence.

**Recurrence vs persistence:**
- *Recurrence* — same build as the original report. "Still happens on the build you were told about."
- *Persistence* — newer build than the report or its fix. "Still happens on a build that should have fixed it." This is the stronger claim and the more useful one.

## When to file

**File when:**
- Behaviour contradicts documentation, help text, or a flag's own name
- A command silently corrupts, deletes or half-writes user-authored data
- The workflow reaches a state requiring manual recovery
- A behaviour required manual compensation across more than one session
- A gate reports a verdict it did not actually establish

**Don't file when:**
- It did not reproduce after investigation
- It was operator error — wrong flag, wrong directory, stale shell state
- It is a feature request; those go as proposals, not bug reports
- **The behaviour is a known fix working as designed** — check the register, and run the step-2d
  intent check. This bullet is the one that failed on 2026-08-16; it is not self-enforcing

## One issue, one addressable root cause

Maintainers and their automation consume the queue one ticket at a time: one issue, one branch, one
PR. That only works if each issue names **one addressable root cause**.

- **One session's findings are not one ticket.** A report that surfaces N independent defects —
  different root causes, different owners, different fixes — is N issues, filed separately. Do not
  fold distinct mechanisms into one ticket because they share a session, a stack, or a symptom
  header. ("Fixing A unmasked B" is two issues, not one.)
- **The inverse is also true:** N reports sharing *one* mechanism are one issue. If a cluster of
  symptoms traces to the same root cause, file one canonical issue and cross-reference the
  siblings in it, not fourteen near-identical tickets nobody will individually work.
- **The test is the fix, not the symptom.** Two findings belong on one ticket when a single change
  resolves both; they belong on separate tickets when each needs its own. If you cannot state the
  one fix that would close the issue, you have probably scoped it wrong — split or consolidate
  until you can.
- **Cross-link, don't merge.** Distinct defects that compound (one masks another, one is a
  follow-up to another) get separate issues that reference each other.

## Required evidence

Before a finding is filable:

- The **attribution footer** (see step 3). Non-negotiable: it is how a maintainer knows an agent
  drafted this. It states who authored the copy and does not claim a human review that did not happen.
- A reproduction path, even if not minimal
- Verbatim command output showing the unexpected behaviour
- The 9-char build SHA
- State evidence — `git diff`, event-log excerpt, file listing — where data was mutated
- Environment: OS/architecture, implementation and absolute executable path; Python runtime for
  Python, or compiler/build information and binary SHA256 for Go. Record both builds when comparing.
- A statement of what was reproduced or otherwise verified, a distinction between a suspected cause
  and a confirmed one, and any check that was not performed.

For a **persistence** claim, additionally: the build the issue was reported or fixed against, so
the comparison is explicit.

## Reporting stance

Report as a user who has read the source and wants the fix, not as an authority:

- **Root cause and suggested fix are welcome** where you have them. Reading the source to find that
  a guard tests `is None` and never receives `None` is a contribution, not presumption. A suggestion
  costs the maintainers nothing, because they accept, reject or modify it when they execute, while a
  root cause found and withheld costs them the diagnosis.
- **Never assign work or authority.** Say what is broken and what was observed; leave ownership,
  priority and milestones to the maintainers.
- **Never `@mention` a maintainer.** A cross-reference to a closed issue is the reopen signal; a
  mention only notifies people who may be several levels removed from the fix.
- **No "we" when it stands for a decision** — decisions belong to named people, and a collective
  "we" misattributes them.
- **Self-contained.** Never link a private repository; readers may lack access. Carry every
  load-bearing fact inline with `file:line`.
- **Forward-looking.** State what is true now and what would resolve it; do not narrate how
  understanding evolved.

## Cross-references

- Mid-mission response to a fault: [`spec-kitty-workflow-fault-protocol.md`](spec-kitty-workflow-fault-protocol.md)
- Selecting and testing Python or Go: [`spec-kitty-implementations.md`](spec-kitty-implementations.md)
- Build identification and upgrades: [`spec-kitty-upgrade.md`](spec-kitty-upgrade.md)
- The workaround register: [`../diagnostics/spec-kitty-issues.md`](../diagnostics/spec-kitty-issues.md)
- Templates: [bug report](../diagnostics/spec-kitty-bug-report-external-template.md), [comment](../diagnostics/spec-kitty-upstream-comment-template.md)
- Approval and autonomy rule: `.agents/rules/cross-repo-standing-rules.md` → "Public repository actions — scoped autonomy" (spec-kitty reports are its exception) and "Spec-kitty workflow faults"
- Parked drafts: [`../diagnostics/spec-kitty-drafts/`](../diagnostics/spec-kitty-drafts/README.md)
