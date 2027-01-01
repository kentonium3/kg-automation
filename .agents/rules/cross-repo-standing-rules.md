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
- **Exception — customer-use spec-kitty fault reports (Kent, 2026-12-31, #1285).**
  New issues and recurrence comments for spec-kitty or sibling-tooling faults hit while *using*
  spec-kitty as a customer are **not**
  published under this rule. They are parked in `kg-automation/docs/diagnostics/spec-kitty-drafts/`
  for Kent's review and posted only after he approves them (see § "Spec-kitty workflow faults"
  below). Contribution work on spec-kitty's own source keeps its own carve-out and is not
  affected. Everything else in this section is unchanged.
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
  runbooks defer to this rule for the trusted actions above, except spec-kitty and
  sibling-tooling upstream reports, which are parked for Kent's review (#1285). An independent
  maintainer or team approval requirement still applies; do not silently treat it as waived.
- Kent-only tracking records continue without copy review. The no-`@mentions` rule for
  local tracking records below remains in force.

## Local tracking tickets
- No `@mentions` in local/internal tracking records (kg-automation issues, memories, notes).
  Name people without the `@` so a local record never notifies them.

## Spec-kitty workflow faults: capture, work around, continue (Kent, 2026-12-31, #1285)

This applies in **every repo where spec-kitty is used as a customer**. The named-repo-set scoping is retired (ruling D1). It does not cover contribution work on spec-kitty's own source, which has its own carve-out.

On ANY unexpected spec-kitty (or sibling-tooling) workflow behaviour, do these steps in order. The trigger list is unchanged:
- missing or inconsistent state;
- authority confusion;
- source or location errors;
- ambiguous direction forcing retries;
- permissions issues;
- unexpected git conditions;
- a command that fails, blocks or produces unexpected output;
- a gate that won't pass.

1. **Capture the evidence first, before any workaround touches the state.** Record the exact command and error, the relevant state, and the build as line + SHA.
2. **Diagnose the root cause.**
3. **Check the backlog.** Read the workaround register, then search upstream, open AND closed. The disposition is one of:
   - no match → new issue;
   - open match → recurrence comment;
   - closed match → a new issue that references it. Never comment on a closed issue.
4. **Choose a safe workaround and keep working.** Prefer, in order:
   - a register workaround;
   - one documented upstream;
   - **a new one you work out yourself.** That is now allowed (Kent, 2026-12-31). A workaround is "safe" when it loses no work and leaves the mission recoverable. A safe workaround never bypasses a review, CI, acceptance or merge gate, never records a verdict that was not earned, and never circumvents a permission denial or guard.

   Record what you did in the mission record and in the register row. Working around a fault is expected. What stays prohibited is a *silent* workaround: one that skips steps 1–3 or 5, or goes unrecorded.
5. **Draft the upstream report and park it for Kent's review.** Use the existing templates. Save it as `kg-automation/docs/diagnostics/spec-kitty-drafts/<YYYY-MM-DD>-<slug>.md`, and add or update the register row with status "draft parked for Kent's review". Do not post. Kent reviews the parked queue when he chooses. **For spec-kitty and sibling-tooling reports, this replaces the 2026-11-30 scoped-autonomy permission to publish without review.** That rule still covers all other trusted technical communication. Register rows themselves still need no review.

**Stop for Kent only on material loss of work**: when every available workaround would lose committed or uncommitted work, rewrite pushed history, or destroy mission state or the fault evidence. Then present the options with the evidence. Auto-drive does not change this.

**Hand-editing workflow state (ruling D2).** Hand-editing `status.events.jsonl`, `status.json` or `lanes.json` is pre-approved **only when it is the only recovery option**, the alternative being to stall the work. Prefer a supported command first (e.g. `move-task --force` with a reason). If you hand-edit:
- `status.events.jsonl`: append a new event only, never edit or delete existing lines, and keep the event log's reduction semantics (lamport clock, timestamp, event_id);
- `status.json` and `lanes.json` (snapshots): change only the fields that need it, and keep the result valid JSON;
- preserve the actual pre-edit contents (a copy of the file or a patch), not only hashes; a commit reference counts only when that commit holds the exact pre-edit bytes;
- record the diff in the fault record and the parked draft, so Kent sees it when he reviews.

Everything kept for Kent elsewhere stays kept: Tier 0, credentials, force-push, pushes to `main`, and the delegated-authority list.

⚠ **What reverses (2026-12-31, #1285).** Before 2026-12-31 the rule was to stop on every fault,
or, in a named repo set, to halt when no workaround was pre-known; improvised workarounds were
banned; and investigated spec-kitty reports were posted upstream without Kent's review under the
2026-11-30 scoped-autonomy rule. A session holding the old text will stall work and post reports
Kent hasn't seen.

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
  (dedup → intent check → evidence-backed draft → park for Kent's review → file once approved →
  register), with templates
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

## Spec-kitty upstream dispositions and the fault runbook
- **Applies in every repo where spec-kitty is used as a customer** (the named repo set is retired,
  #1285). The full step-by-step procedure is
  `~/repos/kg-automation/docs/runbooks/spec-kitty-workflow-fault-protocol.md`; the rule itself is
  § "Spec-kitty workflow faults" above. ⛔ **No kg-automation tracking issue** (single-track; see
  *issue reporting* above).
- **Dedup, then one of exactly three dispositions.** Search the upstream queue, **open AND closed**:
  - **no match** → draft a **new issue**;
  - **open match** → draft a **recurrence comment** on it;
  - **closed match** → ⛔ draft a **NEW issue that REFERENCES the closed one. Never comment on a
    closed issue** — a comment there is not seen or processed. Write the reference so GitHub
    actually links it, and say in the summary which closed issue's acceptance no longer holds.
- ⛔ **Never `@mention` a maintainer.** (A stale copy of this rule instructed one; on
  2026-09-28 that notified spec-kitty's CEO, two levels above the actual maintainer, and could
  not be recalled.)
- **Park the draft; do not post it.** Save it under `kg-automation/docs/diagnostics/spec-kitty-drafts/`
  and mark the register row "draft parked for Kent's review". It is filed only after Kent approves
  it (#1285).
  - **kg-automation is public**, so a committed draft is visible before Kent reviews it. Write it as
    public copy: no secrets, no private repository names, paths or content. Keep the raw evidence in
    the mission record.
  - **Landing:** from any repo, land the draft and the register row through a separate
    kg-automation worktree and branch plus a PR, never a push to `main`. The kg-automation lead
    merges it; keep working on your own task meanwhile. Preserve the canonical runbook's deduplication, intent, evidence and attribution
  requirements. ⚠ **Canonical procedure lives in ONE place:**
  `kg-automation/docs/runbooks/spec-kitty-bug-reporting.md`. Follow it, not a local copy.
- The only stop for Kent is **material loss of work** (above). Decisions outside the
  scoped-autonomy rule and any independent team approval requirement still go to Kent as before.
  Workarounds registry: `kg-automation/docs/diagnostics/spec-kitty-issues.md`.
