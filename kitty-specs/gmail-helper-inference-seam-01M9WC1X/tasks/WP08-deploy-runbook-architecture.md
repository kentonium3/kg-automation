---
work_package_id: WP08
title: Deploy, runbook and architecture data
dependencies:
- WP03
- WP07
requirement_refs:
- FR-009
- FR-021
- C-005
- C-006
- SC-001
- SC-005
- C-003
- C-004
planning_base_branch: feat/gmail-helper-inference-seam
merge_target_branch: feat/gmail-helper-inference-seam
branch_strategy: Planning artifacts for this mission were generated on feat/gmail-helper-inference-seam. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/gmail-helper-inference-seam unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-gmail-helper-inference-seam-01M9WC1X
base_commit: a2128356c96ca458527f58d84663979036e6f63c
created_at: '2026-12-15T19:13:48.177188+00:00'
subtasks:
- T038
- T039
- T040
- T041
- T042
- T043
phase: Phase 3 - Deploy and documentation
history:
- at: '2026-12-15T18:03:32Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: scripts/deploy/deploy-felix-email-foundations.py
create_intent:
- scripts/deploy/deploy-felix-email-foundations.py
- tests/deploy/test_deploy_felix_email_foundations.py
- docs/runbooks/gmail-helper-ops.md
execution_mode: code_change
model: claude-sonnet-5-5
owned_files:
- scripts/deploy/deploy-felix-email-foundations.py
- deploys/queued/*-felix-email-foundations.yaml
- tests/deploy/test_deploy_felix_email_foundations.py
- docs/runbooks/gmail-helper-ops.md
- docs/design/architecture/data/credential-manifest.json
- docs/design/architecture/data/data-flows.json
- docs/design/architecture/data/service-inventory.json
- docs/design/architecture/credentials-and-secrets.md
- docs/design/architecture/identity-model.md
- docs/design/architecture/data-flows.md
- docs/design/architecture/data-flows.view.md
- docs/design/architecture/service-inventory.md
- docs/design/architecture/service-dependencies.view.md
- docs/design/felix-capability-roadmap.md
- docs/INDEX.md
- docs/DEVELOPER_PORTAL.md
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP08 – Deploy, runbook and architecture data

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: `claude`

---

## ⚠️ IMPORTANT: Review Feedback

Check `review_ref` in the event log (`spec-kitty agent tasks status`). If this WP came back from review, every feedback item is your TODO list. Record changes with `spec-kitty agent tasks add-history WP08 --note "..."`.

---

## Objectives & Success Criteria

Make the mission deployable through the manifest pipeline and documented, **without** running anything on office2 (deploy happens after Kent's `feat → main` go-ahead):

- A deploy script that builds `/data/services/openclaw/felix-email/venv` with exact pins and creates the state dirs, idempotently.
- A queued manifest (Tier 2: Restic ≤ 24 h pre-gate).
- Kent's provisioning runbook: Gmail re-consent on the Mac, `gmail-address.txt`, the `felix-email` Anthropic workspace/key and console limit, enabling the probe, rollback.
- Architecture data: Gmail token and email key in the credential manifest (probe present but `enabled: false`), gog note reconciled (D9/R11), data flows, service inventory, markdown views, INDEX and portal.

Done when `pytest tests/deploy/test_deploy_felix_email_foundations.py`, the deploy-manifest schema tests, `python3 tooling/scripts/validate_architecture_data.py`, and the docs validators pass.

## Context & Constraints

- Read first: `plan.md` (D1, D3, D8, D9, IC-05, Charter Check), `quickstart.md`, `research.md` R3, R10, R11, `spec.md` C-005, C-006, Architecture Impact. Repo `CLAUDE.md` § Deploys to office2, Change Control Guardrails, Rebaseline obligation. `docs/runbooks/deploy/discipline.md`.
- **Model to copy**: `scripts/deploy/deploy-felix-calendar-helper.py` (gates `_gate_restic`, `_gate_provision_venv`, `_gate_verify_creds`, `_dry_run`, `_apply`, `main`) and its test `tests/deploy/test_deploy_felix_calendar_helper.py`, plus the applied manifest `deploys/applied/*felix-calendar-helper*.yaml`.
- **Differences from calendar**: no credential gate and no self-check in the deploy — the token and key don't exist yet at deploy time. Post-verification is: venv imports + versions, `python -m scripts.common.inference validate-config`, state dirs exist with the right modes. The helper self-check and smoke call are Kent-run steps in the runbook after provisioning.
- **Manifest number**: use the next free number after the highest in `deploys/applied/` and `deploys/queued/` at implement time (0053 at planning time — recheck).
- **Rebaseline**: none required (venv pins, no audited surface). Set `audited_surface: false` and say why in `notes`. Verify against `docs/design/architecture/data/audited-surfaces.json` that `scripts/deploy/deploy-*.py` is not itself audited; if it is, set `audited_surface: true` and add `expected_baselines` per the CLAUDE.md rule, and flag it in your handoff.
- Agents never read, print, copy or move secrets. The deploy script only checks presence/mode of directories it creates; it never opens the key or token.
- **Security property:** the Gmail helper and the inference seam expose no send, draft, reply or permanent-delete path; the Gmail token is used only by the helper; no email content is logged or persisted.

## Branch Strategy

- **Planning base branch**: `feat/gmail-helper-inference-seam`
- **Merge target branch**: `feat/gmail-helper-inference-seam`
- Implement: `spec-kitty agent action implement WP08 --agent claude --mission gmail-helper-inference-seam-01M9WC1X`.

## Subtasks & Detailed Guidance

### Subtask T038 – Deploy script

- `scripts/deploy/deploy-felix-email-foundations.py`, executable (`chmod +x`, and check `git ls-files -s` shows `100755` — `git add` can clobber modes).
- Pins (exact `==`, resolved at implement time and recorded in a constant + the runbook): `google-api-python-client==2.198.0`, `google-auth==2.55.2`, `google-auth-oauthlib==1.4.0` (calendar's pins), `anthropic==<latest within >=0.103,<1.0>`, `jsonschema==<latest 4.x>`, `httpx==<version anthropic pins compatibly>`, `pyyaml==<current>`. Verify each exists on PyPI.
- Gates: Restic ≤ 24 h (`scripts.deploy.lib.snapshot`) → provision venv with `~/.local/bin/uv venv --python 3.12` (guard: `uv venv` is not idempotent — skip creation if `bin/python` exists and the version matches) → `uv pip install --python <venv> <pins>` → import/version check → create `/data/services/openclaw/state/inference/{journal,alerts}` mode `0750` → `validate-config` with the venv python from the checkout `/home/claude/kg-automation`.
- `--dry-run` prints the plan with zero side effects; `--backup-confirmed` mirrors calendar. Halt-on-error with printed recovery steps; no auto-rollback.

### Subtask T039 – Manifest

- `deploys/queued/<NNNN>-felix-email-foundations.yaml`, `schema_version: v1`, `tier: 2`, `entrypoint: scripts/deploy/deploy-felix-email-foundations.py`, `mission_slug: gmail-helper-inference-seam-01M9WC1X`.
- `verification.pre`: `python3 -m scripts.deploy.lib.snapshot verify_restic_recent 24`; `test -f scripts/google/gmail_helper.py`; `test -f scripts/common/inference/seam.py`.
- `verification.post`: `cd /home/claude/kg-automation && /data/services/openclaw/felix-email/venv/bin/python -m scripts.common.inference validate-config`; a venv import check of `googleapiclient, anthropic, jsonschema, httpx, yaml`.
- `notes`: what it does, why Tier 2, why no rebaseline, that credentials are staged by Kent afterwards per the runbook, rollback.
- Validate with `deploys/schema/manifest-v1.schema.json` (the existing tests do this).

### Subtask T040 – Runbook `docs/runbooks/gmail-helper-ops.md`

Sections: Purpose; What exists (helper, seam, journal, CLIs, probe); **Provisioning (Kent only)** — (1) enable the Gmail API in GCP project `felix-personal` if needed; (2) on the Mac, run a one-off consent producing a `gmail.modify`-only token for the personal client and save it as `gmail-token.json` (provide the exact Python snippet using `InstalledAppFlow` with `SCOPES=["https://www.googleapis.com/auth/gmail.modify"]`, run locally by Kent — it is **not** in the repo helper); (3) copy to office2 `~/.config/felix/google/personal/gmail-token.json` mode 0600 as `claude`; (4) write `gmail-address.txt` with the personal address; (5) create Anthropic workspace `felix-email`, a key in it, a console spend limit; stage `/data/services/openclaw/secrets/anthropic-email` 0600 using `read -rs` (never echo/inline); **Verification** (quickstart's live commands, SUMMARY-only output, content check); **Enable the probe** (flip `enabled: true` in the credential manifest in a follow-up commit, after self-check exits 0); **Operations** (`spend`, `undecided`, reading alerts, raising the cap via `functions.yaml`); **Token or key rotation**; **Rollback** (remove token, address file, key file; revert the manifest; venv removal command); **Security notes** (no send path, token used only by the helper, stdout is caller data and must not be persisted; gog's Gmail access remains until retired after mission 2 — #680).

### Subtask T041 – Credential manifest

In `docs/design/architecture/data/credential-manifest.json` (follow the existing entry shape exactly; run the validator):
- New `felix-google-personal-gmail`: oauth token, scope `gmail.modify` only, storage path, `used_by` `scripts.google.gmail_helper` **only**, `liveness_probe` `{enabled: false, command: [felix-email venv python, -m, scripts.google.gmail_helper, --self-check, --account, personal], dead_exit_codes: [3], recovery_command: "see docs/runbooks/gmail-helper-ops.md", timeout_seconds: 20}` with a note that it is enabled after provisioning.
- New `anthropic-api-key-email`: file `/data/services/openclaw/secrets/anthropic-email`, workspace `felix-email`, console spend limit, `used_by` the inference seam's `email` and `smoke` budget groups, created by Kent.
- Reconcile gog (D9/R11): rewrite the `gog-credentials-keyring` `liveness_probe_removed` note's "gog is decommissioned" clause to say gog remains active for `main`'s ad hoc Gmail lookups until it is replaced after mission 2 (#680), still liveness-skipped; keep status `active`. Make the calendar entry's gog wording consistent.

### Subtask T042 – Data flows, inventory, views, navigation

- `data-flows.json`: Gmail API ↔ office2 `gmail_helper` (OAuth, personal account); office2 inference seam → Anthropic API (email workspace key) carrying email content for classification (personal account, permitted by #1225); state writes to the journal (no content).
- `service-inventory.json`: the felix-email venv, the state paths `/data/services/openclaw/state/inference/{journal,alerts}` with retention, the CLIs, the probe registration (disabled).
- Markdown views from the signal-to-doc map: `credentials-and-secrets.md`, `identity-model.md`, `data-flows.md`, `data-flows.view.md`, `service-inventory.md`, `service-dependencies.view.md`, `felix-capability-roadmap.md` (email capability: mission 1 built), `docs/INDEX.md` and `docs/DEVELOPER_PORTAL.md` (link the runbook). Network topology: no change (outbound HTTPS only) — do not edit it.

### Subtask T043 – Tests and validators

- `tests/deploy/test_deploy_felix_email_foundations.py` modelled on the calendar test: dry-run has zero side effects; gate order; venv idempotence; pins constant matches the runbook table; state dir modes; the script never opens paths under `secrets/` or `~/.config/felix/google` (patch `open`/`Path.read_text` and assert).
- Run: `python3 -m pytest -q tests/deploy`, `python3 tooling/scripts/validate_architecture_data.py`, and the repo docs checks (`python3 -m pytest -q tests/` subsets that cover docs/links; see `docs/runbooks` for the docs CI entry point, and the pre-commit hook runs `validate_docs`).

## Risks & Mitigations

- Enabling the probe before the token exists would alert as dead every 6 h — keep `enabled: false`.
- The `feat → main` merge adds a manifest and a credential: the lead must get Kent's go-ahead. Do not merge anything yourself.

## Review Guidance

- Deploy never touches secret contents; probe disabled; Tier 2 gate present.
- Architecture JSON validates; every doc target in the signal map is updated or explicitly unchanged with reason.
- Pins exact and recorded in one place plus the runbook.

## Activity Log

- 2026-12-15T18:03:32Z – system – Prompt created.
