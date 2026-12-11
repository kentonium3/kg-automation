# Quickstart: repo-label-scheme-01M9K4R4

## Expected values after rollout

- `gh label list --repo kentonium3/kg-automation --search P` shows `P0`, `P1`, `P2`, `P3` and no `P1-feature`, `P2-bug`, … .
- `gh issue list --label P2 --state all` returns as many issues as carried any `P2-*` label before (dry-run before-count).
- `gh label list --search status/` shows `status/needs-triage`, `status/needs-decision`, `status/blocked`, `status/deferred`, `status/in-progress`.
- `gh label list --search spec/` shows `spec/brief`, `spec/pending`, `spec/ready`.

## Rollout commands

*Revised 2026-12-11 after the post-merge reviews (Codex full-diff review findings 1–3, 5; Sonnet mission review F1, F2). Supersedes the earlier list.*

Run by the lead from office4. `L` = a scratch directory outside the repo, e.g. `~/label-migration-2026-12`. Every mutating command takes `--log $L/label-migration.jsonl`.

**Before the merge, from a checkout of the reviewed `feat/repo-label-scheme` branch** (the module is not on main yet):
```
python3 -m scripts.repo_labels.migrate create-labels --log $L/label-migration.jsonl
```
```
gh workflow disable "Spec Lifecycle Labels"
```
```
gh workflow disable "Issue queue administration"
```
Make sure the office2 doc-auditor cannot run with a lock label that does not exist yet (Codex post-merge finding 1). As of 2026-12-11 it is **suspended** (timer disabled; doc-auditor-driver-ops.md § suspension), so there is nothing to pause. Check it and record the state:
```
ssh office2-claude 'systemctl --user is-enabled felix-doc-auditor.timer; systemctl --user is-active felix-doc-auditor.timer felix-doc-auditor.service'
```
The service must be inactive before the merge, whatever the timer's state (a disabled timer does not stop a tick already running; Codex recheck 2026-12-11). If the timer is active, stop it (`systemctl --user stop felix-doc-auditor.timer`) and restart it after the rename below. Then wait until `felix-doc-auditor.service` is not `active`. Never start a timer that was disabled before the rollout.

**Merge the PR.** Then immediately, from main:
```
python3 -m scripts.repo_labels.migrate rename-labels --log $L/label-migration.jsonl
```
A pair reported `fallback_per_item` (a Felix filer created the new label first) is fine: `plan` migrates those items one by one.

Confirm office2 has pulled the merge (felix-deployer tick, ≤ ~5 min; the checkout's HEAD equals the merge SHA) and agent-prompt-sync has run. If you stopped the doc-auditor timer above, start it again now; otherwise leave it as it was.
```
python3 -m scripts.repo_labels.migrate plan --out $L/label-plan.json
```
**Kent reviews the plan (C-001). Mandatory stop.**
```
python3 -m scripts.repo_labels.migrate apply --plan $L/label-plan.json --log $L/label-migration.jsonl
```
```
python3 -m scripts.repo_labels.migrate verify --plan $L/label-plan.json --out $L/label-verify.json
```
```
python3 -m scripts.repo_labels.migrate delete-retired --verified $L/label-verify.json --log $L/label-migration.jsonl
```
```
gh workflow enable "Spec Lifecycle Labels"
```
```
gh workflow enable "Issue queue administration"
```
```
gh workflow run "Spec Lifecycle Labels" -f job=reconcile
```
Roadmap backfill (issues changed while the workflow was off, and P0 issues now mapped to the field's P1 option; Codex post-merge finding 3):
```
gh workflow run "Spec Lifecycle Labels" -f job=priority-backfill
```

## Probe (SC-005)

*Extended 2026-12-11 (Sonnet mission review F2): the probe also proves that a Felix-style creation sets the issue type, since promotion depends on it.*

1. Create a sandbox issue the way the Felix filers do — `gh api -X POST repos/kentonium3/kg-automation/issues --input -` with `{"title": "[sandbox] label probe", "labels": ["spec/brief", "P1"], "type": "Feature"}`. Confirm `gh api repos/kentonium3/kg-automation/issues/<n> -q .type.name` prints `Feature`. If it is empty, the REST `type` field is not honoured: stop; the filers need the PATCH form.
2. Within one workflow run the issue has `spec/pending` and not `spec/brief`.
3. Add `spec/ready`: `spec/pending` is removed.
4. Close the sandbox issue (`gh issue close <n> --reason "not planned"`).

## Rollback

Renames: rename each label back. Per-item changes: for each `done` item in the change log, restore `before` only if the item's current state still equals `after`; report the rest. Re-create deleted retired labels from the log's recorded name, colour and description first. Not automated.
