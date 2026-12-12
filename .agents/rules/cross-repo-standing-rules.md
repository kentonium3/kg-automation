# Cross-Repo Standing Rules

Universal agent rules that apply in EVERY repo, not just kg-automation. Imported into the
global `~/.claude/CLAUDE.md` via `@` so it loads in every session. Keep this short and
imperative — the always-on behavioral layer, not a template library. Longer templates and
protocols are linked, not inlined.

## Public repository actions — scoped autonomy

**Updated by Kent 2026-11-30.** This replaces the 2026-09-27 blanket exact-copy
approval gate. Agents are trusted to perform routine repository maintenance and
publish evidence-backed technical communication within the authorized work.

- **No per-action copy approval is required** for routine issue and PR comments
  or descriptions, issue classification and prioritization, duplicate and related-issue
  links, symptom-tracking parent issues, or investigated technical reports. This includes
  public output from authorized queue-maintenance automations in their enrolled repos.
  Authorization covers the relevant communication as well as the administrative action.
- **Investigate before reporting a new defect.** Perform root-cause analysis, verify the
  finding against the relevant current source/build, and search open and closed issues
  before filing. State what was reproduced or otherwise verified, distinguish a
  suspected cause from a confirmed one, and disclose unperformed checks. A plausible
  model explanation alone is not a verified bug report.
- **Be concise, useful and accountable.** Explain actions with supporting evidence or
  classification rationale. Preserve material uncertainty, follow repository etiquette,
  avoid duplicate reports and repetitive comments, and update an existing bot-owned
  review when appropriate. Symptom grouping does not establish a common root cause.
- **Escalate decisions beyond the authorized scope.** Obtain Kent's approval before
  making commitments on his or someone else's behalf, changing product or organizational
  policy, disclosing sensitive information, or publishing allegations or contentious
  nontechnical statements. Ask when the authority for an action is genuinely unclear;
  ordinary public visibility is not itself a reason to stop.
- **Other controls remain in force:** evidence and deduplication procedures, truthful
  attribution, account/hat boundaries, confidentiality, repository permissions, and
  workflow, merge and deployment requirements. Never claim Kent reviewed or approved
  particular copy when he did not. Record standing authorization honestly when needed.
- Older references to **Kent's personal exact-copy gate** in his instructions or reporting
  runbooks defer to this rule for the trusted actions above. An independent maintainer
  or team approval requirement still applies; do not silently treat it as waived.
- Kent-only tracking records continue without copy review. The no-`@mentions` rule for
  local tracking records below remains in force.

## Local tracking tickets
- No `@mentions` in local/internal tracking records (kg-automation issues, memories, notes).
  Name people without the `@` so a local record never notifies them.

## Stop-and-capture on unexpected spec-kitty behavior (HIGH-STAKES)
- STOP on **ANY** unexpected spec-kitty (or sibling-tooling) workflow behavior and surface it
  to Kent, **even if you could work around it.** Non-exhaustive triggers:
  - **missing or inconsistent state/status** (an artifact, token, or record that should exist
    doesn't, or disagrees with itself);
  - **authority confusion** — which checkout / branch / actor owns a step (the coordination
    split-authority class: primary vs coord vs lane worktree);
  - **source or location errors** — wrong path, file, or checkout;
  - **ambiguous direction that forces retries or redos** to get a command to do the right thing;
  - **permissions issues**;
  - **unexpected git conditions** — branch, worktree, index, or stale-state anomalies (e.g. a
    merge that lands but leaves the checkout needing manual git surgery);
  - a command that fails, blocks, or produces unexpected output; a gate that won't pass.
  Capture the exact error + command sequence with the surfaced report.
- **The trigger is "having to overcome an unexpected condition," not "being unable to."**
  Silently working around a resolvable anomaly is prohibited: it destroys the evidence that is
  the only way spec-kitty gets better. This is NOT narrowed by auto-drive — auto-drive removes
  per-step approval, never the duty to surface unexpected conditions.
- **Exception — the named spec-kitty mission-running repo set** (`kg-automation`, `spec-kitty`,
  `spec-kitty-analyzer`, `spec-kitty-saas`, `spec-kitty-telescope`, `vikunja-harness`): the
  **Spec-Kitty workflow-fault detour protocol** (below) supersedes the *stop-and-ask-how-to-proceed*
  step. There you still fully **capture** the evidence (diagnose + file or update the upstream
  issue). Publish trusted technical reports under the scoped-autonomy rule above; run the
  detour **autonomously** and halt for an approval decision only when that rule requires it
  or there is **no pre-known workaround**. This narrows *where you must halt* — never the duty to
  preserve evidence, and never the ban on silent (improvised) workarounds.
- **Happy-path decisions *within* the prescribed path are fine** and do NOT trigger a stop:
  authoring spec/plan/tasks/matrix artifacts through the workflow, and committing
  workflow-generated status files from the primary checkout, are expected parts of the flow.

## Spec-Kitty build identification — the version string identifies NOTHING (HIGH-STAKES)
- **Never** use a version string to say which spec-kitty build or which repository line is installed —
  not `spec-kitty --version`, not `pyproject.toml`, not `.kittify/metadata.yaml`, not a PyPI listing,
  not a project `CLAUDE.md` orientation banner. Two installs both reporting `3.2.6rc2` were **323
  commits apart**. Identify the build from its provenance record and cite the tuple: **line, SHA, how
  it got here**.
- **We are always ahead of the last official release; that is the steady state, not an exception.**
  The installed build matches a published release on exactly one day — release day, when we
  deliberately run the release-path upgrade *as a test of the release path*. "Version is X, therefore
  build is Y" is wrong on every other day.
- **Numbers do not identify a line.** Multiple spec-kitty lines with disjoint history publish
  overlapping numbers; a cross-repo `compare` between them returns 404, not a distance. Resolve by SHA
  lookup in each repo — HTTP 422 "No commit found" is the test for absence.
- `spec-kitty upgrade`, and plain `pipx upgrade` / `uv tool upgrade`, follow the semver path and **fail
  silently** — a pin plus `--force` is mandatory, and a successful-looking run is not evidence the
  build moved.
- Full procedure (installer paths, the three provenance cases, line resolution):
  `~/repos/kg-automation/docs/runbooks/spec-kitty-upgrade.md`. Also asserted in
  `~/.claude/CLAUDE.md`. If that runbook's paths do not match the machine you are on, **that is the
  bug — fix the runbook**; never fall back to `--version`.

## Spec-Kitty (and sibling tooling) issue reporting — SINGLE-TRACK
- Moved home 2026-12-11 (#1216): the procedure was copied from spec-kitty-qa, whose originals remain there unchanged.
- **Single-track since 2026-09-28. Do NOT create `kentonium3/kg-automation` tracking issues for
  spec-kitty defects**, and do not keep a local mirror of an upstream issue. File upstream
  directly. Existing kg-automation spec-kitty issues stay as history only; do not add to them.
- The ONE canonical procedure: `~/repos/kg-automation/docs/runbooks/spec-kitty-bug-reporting.md`
  (dedup → intent check → evidence-backed draft → authorized filing → register), with templates
  `~/repos/kg-automation/docs/diagnostics/spec-kitty-{bug-report-external,upstream-comment}-template.md`.
  Do NOT file upstream ad-hoc. Reports are filed as an outside user of the open-source project
  (no team labels or triage; see the runbook).
- `~/repos/kg-automation/docs/runbooks/spec-kitty-bug-reporting.md` and
  `spec-kitty-workflow-fault-protocol.md` are canonical again since 2026-12-11 (#1216).
  ⛔ The old dual-track model (internal tracker issue, then a slim external report generated from it)
  stays gone: it caused a measured failure on 2026-10-20 (a session created a local tracker issue).
- Workarounds are recorded in the registry `~/repos/kg-automation/docs/diagnostics/spec-kitty-issues.md`
  (a row per open upstream issue that needs one). The registry is reference for agents, not
  team-facing copy: commit and merge rows without Kent's review (Kent, 2026-11-29).
- kg-automation's own non-spec-kitty work still uses the `.github/ISSUE_TEMPLATE/` forms (bug /
  feature / infra / docs-debt / research / rfc).

## Spec-kitty workflow-fault detour protocol (named repo set)
- **Applies in:** `kg-automation`, `spec-kitty`, `spec-kitty-analyzer`, `spec-kitty-saas`,
  `spec-kitty-telescope`, `vikunja-harness`. On ANY unexpected spec-kitty (or sibling-tooling)
  workflow fault in these repos, run the protocol
  `~/repos/kg-automation/docs/runbooks/spec-kitty-workflow-fault-protocol.md` **autonomously** —
  do NOT stop to ask how to proceed when a workaround is pre-known. Evidence-preservation is
  unchanged (met by diagnose+track, not by halting).
  1. **Stop the failing action and fully diagnose the root cause** while evidence is fresh (exact
     command+error, state, code inspection); note the spec-kitty build.
  2. **Registry check** — read `~/repos/kg-automation/docs/diagnostics/spec-kitty-issues.md`. If the symptom
     is there, apply its workaround (step 4). ⛔ **No kg-automation tracking issue** (single-track;
     see *issue reporting* above).
  3. **Upstream — dedup, then one of exactly three dispositions.** Search the upstream queue,
     **open AND closed**:
     - **no match** → **open a new issue**;
     - **open match** → **add a recurrence comment** to it;
     - **closed match** → ⛔ **open a NEW issue that REFERENCES the closed one. Never comment on a
       closed issue** — a comment there is not seen or processed. Write the reference so GitHub
       actually links it, and say in the summary which closed issue's acceptance no longer holds.
     ⛔ **Never `@mention` a maintainer.** (A stale copy of this rule instructed one; on
     2026-09-28 that notified spec-kitty's CEO, two levels above the actual maintainer, and could
     not be recalled.)
     **Publish the investigated report or recurrence comment under the scoped-autonomy rule
     above. Exact-copy sign-off is not required for these trusted technical reports. Preserve
     the canonical runbook's deduplication, intent, evidence and attribution requirements;
     escalate any independent team approval requirement or action outside the authorized scope.**
     ⚠ **Canonical procedure lives in ONE place:**
     `kg-automation/docs/runbooks/spec-kitty-bug-reporting.md`. Follow it, not a local copy.
  4. **Known workaround** (documented in the registry `kg-automation/docs/diagnostics/spec-kitty-issues.md` /
     an upstream issue / memory) → apply it and continue. An **improvised** workaround is NOT "known" — improvising is
     a prohibited silent workaround → treat as step 5.
  5. **No known workaround → [STOP: present continue-with-a-manual-step vs abandon-mission.]**
- The approval stops in this set are decisions outside the scoped-autonomy rule (3), any
  independent team approval requirement, and the no-workaround decision (5). Outside the set,
  the general stop-and-capture rule (stop + surface) applies. Full
  protocol: `kg-automation/docs/runbooks/spec-kitty-workflow-fault-protocol.md`; workarounds
  registry: `kg-automation/docs/diagnostics/spec-kitty-issues.md`.
