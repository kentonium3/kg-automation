---
title: Repository Governance
doc_type: runbook
status: approved
owners: [kent@intentional.biz]
last_validated: 2026-04-07
last_updated: '2026-12-11'
revision: v2.1
audience: agents_and_humans
---

# Repository governance

This page defines how changes land in kg-automation, how issues are
tracked, and how the repository is organized for both humans and AI
agents.

## Git workflow

- **Default branch**: `main`
- **Push model**: Push directly to `main` for routine changes. Feature
  branches are used for complex multi-step work via spec-kitty (worktrees
  and lane branches are managed automatically).
- **Conventional commits**: `feat:`, `fix:`, `docs:`, `chore:`, `ci:`,
  `refactor:`
- **CI**: Docs CI validates on every push to main (frontmatter, secrets
  scan). A pre-commit hook runs `validate_docs.py` locally before each
  commit.

## Feature development

All features are implemented through spec-kitty:

```text
specify -> plan -> tasks -> implement -> review -> merge
```

Spec-kitty manages worktrees, branches, and lane-based merges. Do not
create feature branches manually — the workflow handles this.

See `CLAUDE.md` for the session initialization and issue queue query
pattern. Feature specs live in the GitHub issue queue — use
`gh issue list` to find the next work item.

## Issue management

Issues are tracked on GitHub using a structured label taxonomy,
milestones, and a project board.

### Label taxonomy

Issues receive exactly one priority label, one or more area/ labels
(domain), and a native issue type (Bug, Feature, Task, Documentation,
Research, RFC, Debt) that carries the kind. Optional `status/*` and `spec/*`
labels record disposition and spec-kitty readiness. The full scheme, with
the retired-label mapping, is the
[GitHub Label Taxonomy](label-taxonomy.md) reference
(authoritative data: `docs/design/architecture/data/label-taxonomy.json`).

**Priority labels (triage gate)**

| Label | Meaning |
|-------|---------|
| P0 | Critical, blocking active work. Fix now. |
| P1 | Planned for the current cycle. |
| P2 | Backlog, after the current cycle. |
| P3 | Low priority, someday. |

New issues carry `status/needs-triage` until a priority is assigned.

**Area labels (domain)**

| Label | Scope |
|-------|-------|
| area/infrastructure | office2, Docker, Tailscale, networking, hardware, credentials, monitoring |
| area/security | Hardening, audit, access control, fail2ban, UFW |
| area/felix-core | Constitution, agent registry, operating modes, ClawHub |
| area/ea | Executive Assistant capability |
| area/task-intel | Vikunja, task enrichment, escalation engine |
| area/content | Copy, graphics, video, transcription shared services |
| area/docs | Documentation architecture, MkDocs, Obsidian sync |
| area/biz-ops | Intentional LLC, CT acquisition, metalbox |

### Milestones

Milestones represent capability clusters on the Felix roadmap:

- **Platform-Production-Ready** — office2 stable, security hardened,
  GPU inference operational
- **Felix-Intelligence-Layer** — task enrichment, escalation engine
- **EA-Calendaring** — calendar management
- **EA-Voice** — conversational voice interaction
- **EA-InboxManagement** — email triage and priority alerts
- **EA-OutcomePlanning** — weekly planning against goals
- **EA-Coaching** — behavioral intervention
- **Felix-DeepResearch** — autonomous research
- **Intentional-LLC-Operational** — client pipeline and tooling
- **Acquisition-Research-Active** — CT acquisition workflow

### Project board

The **Felix Roadmap** project
(https://github.com/users/kentonium3/projects/1) provides three views:

- **Board** — columns by Phase (matches milestones)
- **Table** — sorted by priority
- **Roadmap** — timeline by milestone

Custom fields: **Domain** (matches area/ labels), **Phase** (matches
milestones).

### Creating issues

```bash
gh issue create --repo kentonium3/kg-automation \
  --title "<Type>: <Short description>" \
  --label "<P-label>,<area-label>" \
  --milestone "<Milestone>"
```

After creation, add to the project:

```bash
GITHUB_TOKEN= gh project item-add 1 --owner kentonium3 \
  --url <issue-url>
```

Note: **All `gh project` commands require the `GITHUB_TOKEN=` prefix.**
Claude Code injects a `GITHUB_TOKEN` env var at session start with
`repo` scope only — it lacks `project` and `workflow` scopes. The
`GITHUB_TOKEN=` prefix clears it for that command, causing `gh` to
fall through to the keyring token (from `gh auth login`) which has
the required scopes. This applies to `gh project list`, `gh project
item-add`, `gh project view`, and all other `gh project` subcommands.

### Using issue templates

GitHub issue templates are available at `.github/ISSUE_TEMPLATE/`:
- `feature.md` — new capabilities (software-dev missions)
- `research.md` — investigations that must complete before a feature can be specced
- `bug.md` — defects and incorrect behavior
- `rfc.md` — design proposals and decisions
- `infra.md` — infrastructure changes with risk tier classification
- `docs-debt.md` — documentation gaps or outdated content

Templates are applied automatically when creating issues via the
GitHub UI at: https://github.com/kentonium3/kg-automation/issues/new/choose

When creating issues via `gh` CLI, the template body must be provided
manually using `--body-file` or `--body`.

## Continuous Integration

The Docs CI workflow validates on every push to main:

1. YAML frontmatter on all docs (required: `title`, `doc_type`, `status`)
2. Enum validation (`doc_type`, `status`, `level`, `audience` against
   `docs/design/standards/allowed-values.json`)
3. Secret pattern scan (AWS keys, GitHub tokens, private keys)

A pre-commit hook runs the same validation locally before each commit.

See `docs/runbooks/ci-handbook.md` for details.

## Secrets and sensitive data

- Never commit credentials. Use references or the office2 credential
  store (`/data/services/openclaw/secrets/`).
- A **local pre-commit hook** (`tooling/hooks/pre-commit`, installed via
  `scripts/install-hooks.sh`) runs the staged-content secret scanner
  before every commit. Patterns: `AIzaSy...` (Google), `ghp_` /
  `gho_` / `github_pat_` (GitHub), `sk-` / `sk-ant-` (OpenAI /
  Anthropic), `AKIA` / `ASIA` (AWS), Slack tokens, PEM private keys.
  A blocked commit prints the offending file:line.
- The scanner also runs in full-tree mode as part of
  `python3 tooling/scripts/validate_docs.py` (no `--staged` flag).
- See `docs/design/architecture/data/credential-manifest.json` for the
  full credential inventory.

### New-clone setup

After cloning kg-automation on a new machine:

```bash
cd kg-automation
scripts/install-hooks.sh
```

The hook lives at `.git/hooks/pre-commit` (per-clone, not tracked by
git). The source-of-truth is `tooling/hooks/pre-commit` (tracked).
Re-run `scripts/install-hooks.sh` after pulling any update to the hook
source.

## AI agent rules

- Agents push directly to `main` for routine changes (same as humans).
- Feature work uses spec-kitty workflows (worktrees, lane branches).
- Before changing deployed services, service config, schedules,
  credentials, network paths, persistent state, scripts, agent prompts, or
  operational docs, agents classify the change using
  `docs/design/architecture/data/change-risk-taxonomy.json` and follow the
  Tier 0-4 protocol in `CLAUDE.md` and `docs/design/architecture/change-control.md`.
- Never edit `.env` files, commit secrets, force push, or `rm -rf`.
- Never modify `.github/workflows/` without explicit instruction.
- On a spec-kitty workflow fault: capture the evidence, diagnose, check the backlog, work around
  safely and record it, park the upstream draft for Kent, and continue. Stop only on material
  loss of work. Rule: `.agents/rules/cross-repo-standing-rules.md` § "Spec-kitty workflow faults"
  (#1285).

## Governance framework

Felix agents operate under a formal governance framework:

| Document | Path |
|----------|------|
| Felix Constitution | `docs/constitution/FELIX-CONSTITUTION.md` |
| Agent Registry | `docs/constitution/AGENT-REGISTRY.md` |
| Governance Runbook | `docs/runbooks/felix-governance.md` |
| Change Control | `docs/design/architecture/change-control.md` |
| Risk Register | `docs/archive/risk-register.md` *(archived — now tracked in GitHub issues)* |

All agents start at Assisted (Level 1) and require explicit promotion.
