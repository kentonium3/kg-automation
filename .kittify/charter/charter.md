---
tags: [162]
---

# Project Charter

<!-- Authoritative policy text for this project's governance. Edit directly: spec-kitty never overwrites this file, and `charter context` serves it to agents. It is the curated companion to the compiled `.kittify/charter/charter.yaml`, which `spec-kitty charter generate --no-from-interview` rebuilds from the activations in `.kittify/config.yaml`. (`charter sync` was removed in spec-kitty 4.0.0rc7.) -->

Generated: 2026-03-26T04:46:08Z (original)
Last amended: 2026-11-30 (narrow hosted repository-administration traceability amendment; earlier 2026-04-11 restoration retained)

## Intent

Drive accountable action on Kent's personal and business goals through always-on automation, frictionless capture, and proactive follow-up. Minimize context-switching cost; maximize time spent on high-value work; surface what needs attention before it's forgotten.

Deliver highly leveraged automation around business outcomes and operations acting as an extensible team of specialists to manage research, systems development, business development, administration, marketing, sales, service, communications, networking, accounting, and other business functions so Kent may focus time and attention on the highest value thinking and tasks.

Felix (this system) is not general-purpose automation. It is a personal operating system with a specific architecture centered on office2 (Ubuntu 24.04 LTS, Tailscale-accessible), OpenClaw as orchestration engine, Vikunja as task store and UI, and an Obsidian vault as the knowledge store. Every design decision should measurably support that operating model.

## Design Principle: Self-Documenting and Self-Discoverable

This system is built by a solo operator who sets direction and makes judgment calls but is not a system architect or software developer. Professional-grade design comes from AI systems with access to relevant models — Claude Code, Claude Desktop, and other AI agents that read the repo, reason about it, and implement what Kent directs. This development model only works if the system can explain itself.

**Self-documenting** means every design choice, operational constraint, and past decision is captured in the repo in a form that is both human-readable and machine-parseable. When an AI agent starts a fresh session with nothing but `git clone` and `CLAUDE.md`, it must be able to understand the system's architecture, current state, constraints, and open decisions within minutes — not hours of conversation. This is not optional polish; it is a hard prerequisite for the development model to function at all.

**Self-discoverable** means the system's structure actively guides exploration. An agent should not need to be told where to look — the documentation map (`docs/INDEX.md`), the architecture JSON store (`docs/design/architecture/data/`), the issue queue, the charter, the Felix Constitution, and `CLAUDE.md` itself form a network of cross-references that an unfamiliar agent can navigate to find what it needs. Dead-end paths (undocumented services, unregistered agents, config files with no rationale) are system defects, not acceptable shortcuts. If a component exists but can't be found by reading the repo, it effectively doesn't exist for development purposes.

**Why this matters:**

1. **Blind-spot compensation.** Kent sets direction but is not a system architect or software developer. The system must be clear enough that AI agents can identify design risks, catch inconsistencies, and propose improvements without being told what to look for. Complete docs with current rationale are how a non-expert operator gets expert-quality reasoning from AI partners.

2. **Continuity across sessions.** Every Claude Code session starts cold. There is no persistent memory beyond what the repo, `CLAUDE.md`, agent memory files, and the issue queue contain. Self-documentation turns disconnected sessions into a coherent, cumulative engineering effort.

3. **Leverage through delegation.** The business intent (see Intent above) is to build an extensible team of AI specialists. That team can only function if each specialist can orient itself quickly — finding the relevant architecture docs, service inventory, change-risk tier, deploy pattern, agent workspace layout, and Felix Constitution constraints without being hand-walked through it.

4. **Design quality by proxy.** When the system's docs are complete and accurate, AI agents can apply solid design principles (separation of concerns, defense in depth, fail-loud-not-silent, idempotency) because they have the context to reason about tradeoffs. When docs are incomplete or stale, agents make assumptions — and assumptions become integration bugs.

**All existing doc-sync rules, architecture JSON conventions, change-control protocols, and runbooks exist to serve this principle.** They are not bureaucratic overhead. They are the mechanism by which a non-architect operator gets architect-quality reasoning from AI partners.

**Rationale belongs in docs; decision history belongs in ADRs.** Current state and *why it works this way* must be visible in the repo. *How we got here* (which missions motivated a rule, what alternatives were considered) belongs in GitHub issues and Architecture Decision Records, referenced by number but not inlined. Keep the docs optimized for a cold-start reader who needs to act, not a historian who needs to reconstruct.

**Standing obligation:** Any work that creates a new service, agent, script, cron job, data flow, or operational pattern MUST leave behind enough documentation for a cold-start AI session to discover, understand, and safely modify it. "It works" is not sufficient; "it works and the next agent can find it, understand why, and change it safely" is the bar.

## Design Principles

Beyond the foundational *Self-Documenting and Self-Discoverable* principle above,
these design principles are evaluated during `/spec-kitty.plan`. A proposed design
should be assessable against each as **satisfies / violates / has tension with**.
They are the charter-active subset, adapted from the
[system-design-primer](https://github.com/donnemartin/system-design-primer) for a
single-server, solo-operator system; full rationale and the broader catalog live
in `docs/design/engineering-principles.md`. Large-scale distributed-systems
concepts (sharding, CDN, load balancing, multi-region replication) are out of
scope and must not be raised as objections.

1. **Separation of concerns (stochastic vs. deterministic split).** Mechanically
   verifiable work belongs in a tested helper/library; agent prompts are reserved
   for judgment, classification, and interpretation. *In practice:* every plan
   identifies which steps are deterministic (→ helper under `scripts/<domain>/`,
   per `docs/design/helper-script-conventions.md`) and which need an LLM.
   Reinforces DIRECTIVE_001 and engineering-principle #2.

2. **Idempotency.** Any operation that can be retried — cron runs, agent actions,
   deploy applies, task creation — must be safe to replay without duplicating or
   corrupting state. *In practice:* inbox/task creation checks for an existing
   record before inserting; Vikunja writes are read-modify-write (POST zeroes
   unstated fields); deploy applies are gated and re-runnable. A design that
   yields different state on a second identical run violates this.
   See engineering-principle #11.

3. **Graceful failure (degrade, don't cascade).** A failing agent, tool, or
   external dependency must fail loudly into a recoverable state, never silently
   corrupt data or take down adjacent components. *In practice:* every component
   exposes a state signal (`healthy/degraded/failed/stale/disabled/suspended`,
   engineering-principle #1); failures emit an observable signal (ntfy/last-tick)
   and leave prior good state intact. Fail-loud-not-silent.

4. **Observability before optimization.** Measure real workload and failure modes
   before adding routing, caching, parallelism, or scaling machinery. *In
   practice:* every new deployed component or scheduled job defines its health
   signal, failure observer, and response route *before* implementation
   (engineering-principle #9). Don't optimize a path whose cost or frequency is
   unmeasured.

5. **Asynchronism / decoupling.** Producers and consumers communicate through a
   durable queue or polled store, not tight synchronous coupling, so a slow or
   down component doesn't block the rest. *In practice:* inbox is file-queue +
   cron; Felix↔Vikunja sync is ~5-min polling, not webhooks; new agent-to-agent
   paths default to a queue/poll boundary. Grows in relevance as agents are added.
   See engineering-principle #12.

6. **Avoid single points of failure.** Identify the component whose loss stops the
   system and ensure a recovery path exists — for a single-host design that means
   backup + degraded-mode operation, not redundancy. *In practice:* Tier 2 changes
   require a Restic snapshot ≤24h; the daily audit and felix-deployer are the
   drift safety nets; document the recovery path for any new stateful dependency.
   See engineering-principle #13.

**Lower-relevance now (revisit if the substrate changes):** consistency patterns
and replication apply only if a second data store or sync layer is introduced.
Remaining primer topics (CAP theorem, load balancing, CDN, sharding) do not apply
to this single-server, Tailscale-internal, solo-operator context.

## Two Constitutions — Don't Conflate

This project has two distinct governance artifacts. Both exist intentionally:

| Artifact | Purpose | Location |
|---|---|---|
| **This charter** (`.kittify/charter/charter.md`) | spec-kitty workflow governance: testing, quality gates, branching, deploy constraints, change-risk tiers. Injected into agent prompts at every workflow step. | `.kittify/charter/charter.md` |
| **Felix Constitution** (`docs/constitution/FELIX-CONSTITUTION.md`) | Felix agent governance: autonomy levels, privacy boundaries, agent registry, "Constitutional Compliance" directives in func-specs. | `docs/constitution/FELIX-CONSTITUTION.md` |

Neither replaces the other. Spec-kitty cares about the charter; Felix agents care about the Felix Constitution. Changes to one do not automatically propagate to the other — verify both when a change touches both layers.

## Testing Standards

- **Doc validation (mandatory in CI)**: every push to `main` runs `python tooling/scripts/validate_docs.py` which enforces YAML frontmatter compliance + secret scan. Violations fail the build.
- **Python unit tests (pytest, scope-dependent)**: any non-trivial Python helper or script MUST ship with pytest coverage for its core behaviors before merge. Trivial one-shot scripts may ship without tests if their contract fits on one screen.
- **Test fixtures must mirror real inputs**: fixtures must be sampled from real file structures, not invented. If the code processes Obsidian vault files, the fixtures should come from actual vault files (e.g., with real frontmatter shapes, encoding, and whitespace patterns).
- **No formal coverage target yet**: pragma-driven. Add tests where the cost of a regression is high; skip where the behavior is obvious and one-shot.
- **No dead code (mandatory before `for_review`)**: a module with passing unit tests but no live callers is NOT implemented. Grep for callers; verify dead code does not ship.
- **Live-environment verification is required but feasibility-scaled (no staging)**: office2 is the only runtime — there is no staging environment, and deploy-pipeline code goes live only on felix-deployer's *post-merge* `git pull`. A pre-merge live smoke is therefore often impossible. The pre-merge bar is unit + contract tests + dry-run; the *live* verification of real service state is then a **post-merge operator canary** (defined in the mission, its outcome recorded). Do not block merge on a live smoke that cannot run pre-merge; do require the live verification to be defined and its result recorded (see Quality Gates).

## Quality Gates

- **CI validation passes** (`validate_docs.py`: frontmatter compliance + secret scan) on every push to `main`.
- **Self-review of diff** before push. Diff review catches accidental inclusion of unrelated changes, secrets, or scope creep.
- **Spec-kitty review phase** is the in-workflow quality gate for missions; use it rigorously, do not rubber-stamp.
- **Integration verification (no-staging-aware)**: any mission that touches deployed services MUST define an explicit integration verification that exercises real service state — but its *form follows feasibility*, because there is no staging environment (office2 is the only runtime; deploy-pipeline changes go live only on the post-merge felix-deployer pull). Acceptable forms, in preference order: (a) a pre-merge live exercise, when the code can safely run against real (ideally read-only) state before merge; (b) a **post-merge operator canary** against the live system, recorded as the mission's acceptance criterion in the merge record or closing issue. Unit/contract tests and dry-runs are necessary but not sufficient on their own — yet the gate is the *defined, recorded* live verification (pre- or post-merge), NOT a pre-merge live smoke that cannot run. A mission is not complete until its live verification has either passed or is recorded as an explicit, owned post-merge follow-up.

## Performance Benchmarks

- Inbox processing completes within 60 seconds of cron trigger.
- WhatsApp command responses within 10 seconds of inbound message.
- CI validation under 30 seconds end-to-end.
- Heartbeat schedules fire on time (no silent cron skips).
- **Empty-run inbox cost**: ≤500 agent `output_tokens` per cron run when the inbox has zero unprocessed files. The pre-scan helper pattern is authoritative; deviation requires a new mission.

## Branch Strategy

- **Solo maintainer project.** Push directly to `main` for routine changes. Use feature branches when genuinely useful (complex multi-step work, experiments, long-running parallel efforts).
- **No PR requirement.** Spec-kitty's review phase serves as the quality gate. When a change would benefit from a second perspective, use Claude Code or Claude Desktop as the architectural review partner before merging.
- **Conventional commits**: `feat:`, `fix:`, `docs:`, `chore:`, `ci:`, `refactor:`. Append `[doc-audit]` to maintenance commits that change behavior without going through the issue queue.
- **Merge commits, not PRs, for spec-kitty missions**: spec-kitty merges go directly to `main` as merge commits. Any GitHub Action that triggers on `pull_request` will not fire on these merges. Design automation triggers accordingly.
- **Sparse-checkout staleness recovery is mandatory after every `spec-kitty merge`**: phantom staged deletions appear after merge due to a known spec-kitty bug (Priivacy-ai/spec-kitty#588). Always run `git status` immediately after merge and apply the recovery recipe (unstage + checkout from HEAD) before any follow-up commits.

## Deployment Constraints

- **Production services run on office2** (Ubuntu 24.04 LTS). Mac is authoring only.
- **Target Linux by default.** All scripts and configs assume Linux unless explicitly noted. No Windows support. No Dropbox coordination.
- **Tailscale-only service exposure.** Vikunja, OpenClaw, and any other management port is Tailscale-internal. Never expose to the public internet.
- **Every deploy to office2 flows through the manifest discipline.** Create a deploy entry at `deploys/queued/<name>.yaml` referencing a script that uses the shared library at `scripts/deploy/lib/`. The `felix-deployer` applier on office2 picks up the manifest within 5 minutes of merge, applies the deploy through `lib.apply.dry_run_then_apply_gate`, and records the outcome under `deploys/applied/`. Tier 0 deploys are never executed via this pipeline — they remain manual via `ssh office2-kgale`. See `docs/runbooks/deploy/discipline.md` for the operational pattern, `scripts/deploy/lib/README.md` for the library API, and `deploys/schema/manifest-v1.schema.json` for the manifest schema. The grandfathered scripts in `scripts/deploy/deploy-{028,149,f013,f014,f026,felix-admin-calendar,restore-whatsapp-dm-reply-delivery}.sh` continue to work; sibling issue #548 handles their cleanup post-merge.
- **Deploy scripts follow the strict-order-of-operations safe-deploy pattern**: pre-flight (Restic age, reachability, source presence) → copy artifacts → verify artifacts → edit config (e.g., `openclaw cron edit`) → post-flight smoke test. Each step halts on error. Rollback is manual, not automatic; the wrapper prints recovery instructions.
- **No cron pause/resume required** if the deploy order is strict: artifacts first, then config. The worst-case mid-deploy cron fire runs legacy behavior harmlessly.
- **System crontab is never used** for openclaw-managed cron jobs. All cron operations go through `openclaw cron list/edit/run/runs`. Mixing the two causes silent failures (see kentonium3/kg-automation#162).
- **Deploy targets must match the real service paths**, not inferred paths. Always read `/home/claude/.openclaw/openclaw.json` for `workspace` and `agentDir` before committing to a target path. Repo-side `.tmpl` paths and office2-side workspace paths are often different.
- **Tier 2 pre-flight requires a Restic backup ≤24h old**. The `claude` user currently cannot query snapshots directly due to file permissions; operators can confirm via the backup log at `/data/services/backup/logs/backup-YYYY-MM-DD.log` and deploy wrappers should accept a `--backup-confirmed` operator-ack flag as an explicit attestation path.

## Change-Risk Taxonomy (Tier Protocol)

Every change is classified by a 5-tier risk model. Before editing or deploying, identify the tier and follow the protocol. Full definitions in `docs/design/architecture/data/change-risk-taxonomy.json` and `docs/runbooks/governance/pre-flight-checklist.md`.

| Tier | Scope | Required Protocol |
|---|---|---|
| **Tier 0** — Hard Lock | Host-level (UFW, iptables, sshd, sudoers, kernel params, chmod/chown on system files) | **Claude Code never executes directly.** Generate the script, present to Kent for manual `ssh office2-kgale` run. Absolute. Cannot be overridden. |
| **Tier 1** — Verification Required | Connectivity fabric (Tailscale, Docker networks, proxy/DNS, port bindings) | Confirm connectivity of all dependent services before AND after the change. Follow pre-flight + post-flight checklists. |
| **Tier 2** — Snapshot Required | Application state (DB schemas, service env files, Docker Compose, application config, openclaw cron payloads) | Confirm recent Restic snapshot ≤24h. Trigger one if missing. Follow Tier 2 checklist. |
| **Tier 3** — Standard | Logic/workflow (Python scripts, agent prompts, cron schedules) | Proceed with dry-run or sandbox validation. No pre-flight checklist. |
| **Tier 4** — Auto-Commit | Schema/metadata (CLAUDE.md, READMEs, comments, frontmatter, logging) | Full autonomy. No pre-flight or verification required. |

## Rebaseline Obligation (Audited Surfaces, #557)

Separate from the tier-based protocol above, **any** change that touches an **audited surface** triggers a rebaseline obligation: the security-monitor baselines on office2 must be reset after the change deploys, otherwise the daily 3 AM audit alerts as drift. This applies regardless of tier — a Tier 4 prompt edit that touches an OpenClaw agent's `AGENTS.md` triggers the same obligation as a Tier 2 docker-compose change.

**Authoritative list of audited surfaces**: `docs/design/architecture/data/audited-surfaces.json` (6 surface classes as of 2026-06-10: openclaw agent prompts, openclaw config, systemd user units + deploy scripts, Python dependency manifests, Docker stack files, committed SSH key material).

**Reset procedure**: `docs/runbooks/security-baseline-ops.md` (canonical command + verification).

**Mission-end obligation**: For any spec-kitty mission whose Architecture Impact section includes a change class that maps to an audited surface, the merge commit message (or a comment on the closing issue) must record one of:

- `Rebaseline: completed at <ISO-8601 UTC>` (manual reset, with verification output if practical), OR
- `Rebaseline: automated — felix-deployer (deferred-confirm) on the post-merge deploy` (pipeline-driven audited-surface changes, #618), OR
- `Rebaseline: not required — <one-line justification>` (e.g., "change is doc-only, no deployed-state effect"; or "only audited surface touched has no `affected_baselines`")

Missing or vague rebaseline notes are a spec-kitty review-cycle defect. The reviewer should reject with `--review-feedback-file` citing the missing record. The acceptance gate (`spec-kitty accept`) is a soft-reminder surface that flags this concern; the merge commit is the authoritative record.

**Pre-merge reminder surfaces** (informational, not a hard gate):

- `.github/workflows/audited-surface-reminder.yml` annotates PRs/pushes touching audited-surface paths with `::warning::`
- `tooling/scripts/check_audited_surface_drift.py` can be run locally before push or merge to preview the same warnings

**Happy path — pipeline-driven changes (automated, #618)**: for changes that deploy through the `deploys/queued/` manifest pipeline, felix-deployer rebaselines automatically and silently. It uses a deferred-confirm flow — it observes the committed audited-surface change on `git pull`, sets a pending token, and resets the baselines once the expected drift is confirmed by a read-only audit — then records the outcome (`rebaseline: completed / not_required / failed`) on the deploy record. The operator is NOT the load-bearing component on the happy path.

**Out-of-band exception — manual reset still required**: changes made directly on office2 that bypass the manifest pipeline are invisible to felix-deployer. The daily audit surfaces them as drift; the operator investigates and resets manually (canonical command above). A rebaseline that fails after a clean apply, or drift extending beyond the expected baselines, raises one ntfy alert for a human. Neither CI nor the charter performs the reset — on the happy path felix-deployer does; off it, the operator does.

## Governance Activation

This section describes the active doctrine; it does not set it. Since spec-kitty 4.0.0rc7, `charter.md` is display-only to the charter compiler. What is active comes from the `activated_*` lists in `.kittify/config.yaml`, compiled into `.kittify/charter/charter.yaml` by `spec-kitty charter generate --no-from-interview`. To change it, follow the Amendment Process below, and update this section to match.

As of 2026-10-14 (build `17f02e260`), the lists are pinned to the set the charter-pack cutover found in place. That set matched the released default list, with the retired `rtk-search-tooling` toolguide removed. They are pinned rather than left absent, so new built-ins added by future builds do not activate silently.

**Mission types:** software-dev, documentation, research, plan. The template set is `software-dev-default`, applied by the compiler as a fallback.

**Directives (19):**

| ID | Directive |
|---|---|
| 001 | Architectural Integrity Standard |
| 003 | Decision Documentation Requirement |
| 010 | Specification Fidelity Requirement |
| 018 | Doctrine Versioning Requirement |
| 024 | Locality of Change |
| 025 | Boy Scout Rule |
| 028 | Efficient Local Tooling |
| 029 | Agent Commit Signing Policy |
| 030 | Test and Typecheck Quality Gate |
| 031 | Context-Aware Design |
| 032 | Conceptual Alignment |
| 033 | Targeted Staging Policy |
| 034 | Test-First Development |
| 035 | Bulk Edit Occurrence Classification |
| 036 | Black-Box Integration Testing |
| 037 | Living Documentation Sync |
| 038 | Structured Prompt Change-Boundary |
| 039 | Lynn Cole Engineering Culture |
| 040 | Recurring-Bug Structural-Intervention Discipline |

**Paradigms (8):** Atomic Design, Behaviour-Driven Development, Brownfield Onboarding, C4 Incremental Detail Modeling, Deep Module Design, Domain-Driven Design, Specification by Example, Structured-Prompt-Driven Development.

**Also active:** 94 tactics, 9 styleguides, 9 toolguides, 13 procedures, 16 agent profiles and 17 mission step contracts. `.kittify/config.yaml` lists them, and `spec-kitty charter list` shows them by kind.

**Tools:** the compiler records `git` and `spec-kitty` and falls back to its runtime tool registry. The project also uses bash, docker, docker-compose, ssh, systemctl, gh, curl, tailscale, mermaid, openclaw, restic, rsync and jq; the full list is in the Policy Summary below.

## Policy Summary

- **Intent**: Drive accountable action on personal and business goals through always-on automation, frictionless capture, and proactive follow-up.
- **Languages/Frameworks**: Python 3.11+, Bash, Docker, YAML/Markdown docs. Vikunja REST API, Anthropic Claude API direct (no proxies), OpenClaw skills. Obsidian for knowledge store.
- **Testing**: doc validation via `validate_docs.py` in CI (mandatory); pytest for non-trivial Python helpers (encouraged, not enforced); integration verification before `for_review` (mandatory). Fixtures must mirror real inputs.
- **Quality Gates**: CI validation on every push; self-review of diff; spec-kitty review phase; mandatory integration gate for deployed services.
- **Review Policy**: solo maintainer, push directly to main. Use Claude Code or Claude Desktop as architectural partner for cross-cutting changes. No PR requirement.
- **Performance Targets**: inbox 60s, WhatsApp 10s, CI 30s, heartbeats on time, empty-run inbox ≤500 output tokens.
- **Deployment Constraints**: office2-only, Tailscale-only, deploy script required, strict-order-of-operations safe-deploy pattern, no system crontab, Tier 2 requires Restic ≤24h.
- **Documentation Policy**: YAML frontmatter required on all markdown; architecture decisions in `docs/design/`; feature specs via GitHub issues + spec-kitty missions (historical archive in `docs/func-spec/`); conventional commits; update docs when behavior changes; JSON files are authoritative, markdown views follow.
- **Risk Boundaries**: `~/second-brain/notes/04-Growth/_private/` is the constitutional hard limit — never read, written, referenced, or logged by any agent or script. No credentials in code or committed files. Anthropic API called direct. No community OpenClaw skills without source review. All services Tailscale-only. No untrusted code runs near credentials or personal data.
- **Amendment Process**: edit `charter.md` directly, commit and push; no regeneration is needed for prose. When the set of active doctrine changes, also run `spec-kitty charter generate --no-from-interview` to recompile `charter.yaml`, and confirm with `spec-kitty charter preflight`.
- **Exception Policy**: exceptions documented with rationale, scope, and expiration. Hard boundaries (privacy, credentials, agent traceability) cannot be excepted.

## Project Directives

1. **Apply the `DIRECTIVE_034` doctrine directive** (c4-incremental-detail-modeling) to planning and implementation. Stage spec → plan → research → data-model → tasks → implementation, each layer adding concrete detail to the layer above. Avoid premature detail; avoid terminal vagueness.

2. **Respect privacy and security hard boundaries.**
   - `~/second-brain/notes/04-Growth/_private/` is never read, written, referenced, or logged by any agent or script. No exceptions.
   - No credentials in code or committed files. Anthropic API called direct — no third-party proxies.
   - No community OpenClaw skills without source review.
   - All services Tailscale-only — never exposed to public internet.
   - No untrusted code executes near credentials or personal data.
   - The `claude` user on office2 does not have sudo. Tier 0 actions are operator-only.

3. **Keep documentation synchronized with workflow and behavior changes.**
   - Any feature that changes deployed services, credentials, data flows, or network topology MUST update the relevant files in `docs/design/architecture/` and `docs/design/architecture/data/` in the SAME commit.
   - This is not optional and not a separate task — it is a mandatory deliverable of every such mission.

4. **Follow documentation standards.**
   - Machine-readable files (JSON) are the authoritative record for operational data.
   - Narrative markdown documents provide context and rationale.
   - Diagrams (Mermaid `.view.md` files) are the preferred format for system structure, service dependencies, data flows, and network topology.
   - When machine-readable and narrative conflict, JSON wins.

5. **Every mission specification must include an explicit documentation-synchronization requirement** covering architecture JSON, markdown views, runbooks, INDEX, and roadmap status as applicable.

6. **Probe the real environment during design phase.**
   - During `/spec-kitty.specify` and `/spec-kitty.plan`, when an assumption touches "how office2 / OpenClaw / the vault actually behaves", run a cheap live probe before committing the assumption to the spec.
   - Load-bearing assumptions must be verified, not inferred from repo state or docs.
   - Budget design-phase research as real planning activity, not overhead.
   - Probe checklist: `openclaw cron list/edit --help`, `cat openclaw.json`, `ls -la <target>`, `touch <target>/.probe` for writability, `head <real-file> | od -c` for real byte patterns.
   - When probes reveal gaps in repo docs, flag them — file a fix in the same mission.

## Reference Index

| Reference ID | Kind | Summary | Local Doc |
|---|---|---|---|
| `USER:PROJECT_PROFILE` | user_profile | Project-specific interview answers captured for charter compilation. | `library/user-project-profile.md` |
| `PARADIGM:c4-incremental-detail-modeling` | paradigm | Stage design from high-level intent to concrete implementation, each layer adding detail to the previous. | `library/paradigm-c4-incremental-detail-modeling.md` |
| `DIRECTIVE:DIRECTIVE_034` | directive | Apply c4-incremental-detail-modeling to planning and implementation decisions. | `library/directive-034.md` |
| `TEMPLATE_SET:software-dev-default` | template_set | Build high-quality software with structured workflows and staged design detail. | `library/template-set-software-dev-default.md` |
| `STYLEGUIDE:python-implementation` | styleguide | Python implementation style for this project. | `library/styleguide-python-implementation.md` |
| `RUNBOOK:deployment` | runbook | Deploy script pattern, SSH host alias setup, per-resource deployment procedures for office2. | `docs/runbooks/deployment.md` |
| `RUNBOOK:pre-flight-checklist` | runbook | Tier-aware pre-flight checklist for all change-risk tiers. | `docs/runbooks/governance/pre-flight-checklist.md` |
| `RUNBOOK:post-change-verification` | runbook | Post-change verification steps by tier. | `docs/runbooks/governance/post-change-verification.md` |
| `DATA:change-risk-taxonomy` | data | Authoritative JSON definition of the 5-tier risk model. | `docs/design/architecture/data/change-risk-taxonomy.json` |
| `DOC:FELIX-CONSTITUTION` | companion_governance | Separate governance doc for Felix agent autonomy levels, privacy, directives. Not managed by spec-kitty. | `docs/constitution/FELIX-CONSTITUTION.md` |

## Amendment Process

1. Edit `.kittify/charter/charter.md` directly. spec-kitty reads this file as is and never overwrites it, so a prose change needs no regeneration step.
2. If the change alters which doctrine is active, change the activation lists in `.kittify/config.yaml` (or use `spec-kitty charter activate` / `deactivate`), then run `spec-kitty charter generate --no-from-interview` to recompile `.kittify/charter/charter.yaml`. ⚠ `generate` runs `git add` on `charter.md`, so commit or stash unrelated `charter.md` edits first.
3. Run `spec-kitty charter preflight`. It must report `passed: true`.
4. Review the diff, then commit and push.
5. Verify the new content is picked up by running `spec-kitty charter context --action specify --json` and inspecting the returned text.

If `charter generate` or `charter preflight` rejects the change (an unknown or retired artifact id, a schema violation), diagnose against the command's error message rather than fighting the tool. Prefer fixing the activation lists or the charter content over bypassing the check.

## Exception Policy

Exceptions to architecture and security policies must be documented with rationale, scope, and expiration. Record exceptions in `docs/design/architecture/security-posture.md` under "Policy Exceptions" and in the feature spec (or GitHub issue) that introduces them.

**Required fields for each exception:**
- **Constraint**: Which policy is being excepted.
- **Rationale**: Why the exception is necessary.
- **Scope**: What the exception covers and its boundaries.
- **Expiration**: When the exception expires, or "no expiration" with explicit justification.
- **Feature / Issue**: Which mission or issue introduced the exception.
- **Review trigger**: What condition should cause the exception to be re-evaluated.

**Hard boundaries (no exceptions):**
- Privacy boundary: `~/second-brain/notes/04-Growth/_private/` inviolable.
- Credential-in-code prohibition.
- Agent traceability: office2 agent execution must be traceable to the `claude` user on office2. User-authorized GitHub-hosted repository administration must instead be traceable to its authenticated GitHub bot identity, exact repository, immutable workflow revision and workflow run ID. Hosted authority is limited to explicitly enrolled repositories and approved administrative operations; this does not authorize office2 access or anonymous/unattributed actions. (Kent authorized the hosted queue-agent pilot, 2026-11-30; tracking issue #1158.)
- Tier 0 host-level changes: never executed directly by Claude Code regardless of urgency or explicit instruction.
