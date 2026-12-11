# Quickstart: repo-label-scheme-01M9K4R4

## Expected values after rollout

- `gh label list --repo kentonium3/kg-automation --search P` shows `P0`, `P1`, `P2`, `P3` and no `P1-feature`, `P2-bug`, … .
- `gh issue list --label P2 --state all` returns as many issues as carried any `P2-*` label before (dry-run before-count).
- `gh label list --search status/` shows `status/needs-triage`, `status/needs-decision`, `status/blocked`, `status/deferred`, `status/in-progress`.
- `gh label list --search spec/` shows `spec/brief`, `spec/pending`, `spec/ready`.

## Rollout commands

The sequence and its stops are in plan.md, Live rollout (revised 2026-12-11). Commands, in order, from the repo root on main:

```
python3 -m scripts.repo_labels.migrate create-labels
```
```
gh workflow disable "Spec Lifecycle Labels"
```
```
gh workflow disable "Issue queue administration"
```
(merge the PR; confirm office2 is at the merge SHA)
```
python3 -m scripts.repo_labels.migrate rename-labels --log <scratch>/label-migration.jsonl
```
```
python3 -m scripts.repo_labels.migrate plan --out <scratch>/label-plan.json
```
(Kent reviews the plan)
```
python3 -m scripts.repo_labels.migrate apply --plan <scratch>/label-plan.json --log <scratch>/label-migration.jsonl
```
```
python3 -m scripts.repo_labels.migrate verify --plan <scratch>/label-plan.json --out <scratch>/label-verify.json
```
```
python3 -m scripts.repo_labels.migrate delete-retired --verified <scratch>/label-verify.json --log <scratch>/label-migration.jsonl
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

## Probe (SC-005)

Create a sandbox issue of type Feature with `spec/brief`, add `P1`: within one workflow run it has `spec/pending` and not `spec/brief`. Add `spec/ready`: `spec/pending` is removed. Close the sandbox issue.

## Rollback

Renames: rename each label back. Per-item changes: for each `done` item in the change log, restore `before` only if the item's current state still equals `after`; report the rest. Re-create deleted retired labels from the log's recorded name, colour and description first. Not automated.
