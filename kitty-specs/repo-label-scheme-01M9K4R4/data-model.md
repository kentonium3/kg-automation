# Data model: repo-label-scheme-01M9K4R4

## label-taxonomy.json (new, `docs/design/architecture/data/label-taxonomy.json`)

Authoritative. Read by `scripts/repo_labels/taxonomy.py`; validated there and by
`tooling/scripts/validate_architecture_data.py`'s generic JSON parse.

```json
{
  "schema_version": "1.0",
  "last_updated": "2026-12-11",
  "updated_by": "repo-label-scheme-01M9K4R4 (#1201)",
  "repository": "kentonium3/kg-automation",
  "axes": {
    "priority": "Exactly one per prioritised issue. Kind is the native issue type.",
    "status": "Optional disposition.",
    "spec": "spec-kitty readiness lifecycle.",
    "area": "Subsystem; one or more.",
    "closure": "Why an issue was closed without the work.",
    "tracking": "Automation and upstream tracking markers."
  },
  "labels": {
    "P0": {"axis": "priority", "description": "...", "color": "b60205"},
    "status/needs-triage": {"axis": "status", "description": "...", "color": "..."}
  },
  "retired": {
    "P2-bug": {"to": ["P2"], "type": "Bug", "rename": false},
    "P3-candidate": {"to": ["status/needs-triage"], "type": null, "rename": false},
    "spec: ready": {"to": ["spec/ready"], "type": null, "rename": true}
  },
  "historical_paths": ["kitty-specs/**", "docs/diagnostics/**"]
}
```

### Rules (enforced by the loader)

- Every `labels` entry has an `axis` from `axes`, a non-empty `description` (≤ 100 chars, GitHub's limit) and a 6-hex `color`.
- Every `retired[*].to` name is in `labels`; no retired name is also a live label.
- `retired[*].type` is null or one of the seven issue types.
- `rename: true` only when exactly one retired label maps to that target and `to` has one entry (in-place rename is safe); every other retired label is migrated per item.
- `priority` axis is exactly `P0`, `P1`, `P2`, `P3`.
- Live labels that are unchanged (`area/*`, `duplicate`, `audit-*`, `doc-audit`, `ci-failing`, `upstream-*`, `spec-kitty`) appear in `labels` with their current descriptions, so the file lists the whole live set.

## Migration change log (JSONL, operator path)

*Revised 2026-12-11 (Codex post-plan findings 4, 5).* One line per event:
- item write: `{"at", "number", "kind": "issue"|"pull", "phase": "intent"|"done"|"uncertain"|"skipped", "before": {"labels": [...], "type": str|null}, "after": {...}, "reason": str|null}`;
- label write: `{"at", "op": "create"|"rename"|"delete", "before": {"name","color","description"}|null, "after": {...}|null}`.
Never contains a token (C-007).

## Migration plan (dry-run output, the reviewed artifact)

`{"generated_at", "repo", "taxonomy_digest", "items": [{"number", "kind", "state", "before": {"labels", "type"}, "after": {"labels", "type"}, "conflicts": [...]}], "totals": {...}, "priority_counts": {"before": {...}, "after": {...}}}`. Its SHA-256 is the plan digest that `verify` and `delete-retired` check.

## Verification record

`{"at", "plan_digest", "passed": bool, "checked": int, "failures": [{"number", "expected", "actual"}]}`.

## State transitions (one issue)

```
carries retired labels ──apply (one PATCH: labels+type)──▶ equals plan.after ──verify──▶ verified
                                                         │
                     rerun: no-op ◀──────────────────────┘
retired label deletable ⇔ a passing verification record for this plan, newer than the last apply
```
