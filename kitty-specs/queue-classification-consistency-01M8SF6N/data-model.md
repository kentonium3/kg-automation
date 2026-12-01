# Data model

- type_definitions: optional trusted mapping, exact configured type keys when supplied;
  nonempty bounded descriptions. Absent field does not change normalized policy/hash.
- effective target cap: group max_targets; classification min(max_targets,max_calls//2).
- issues: manual bounded unique positive integer list, mutually exclusive singular issue.
- prepared row: existing pending/fresh issue/group intent with existing baseline and
  guards, created read-only; execution consumes this same row rather than replanning.
- action projection: version/repository/policy plus canonical effective intents and
  operation values; sorted sets, stable desired actions, new-parent payload bound.
- actions_digest: SHA256 lowercase64hex; expected_actions_digest optional same format;
  mismatch flag fixed boolean. No issue/model text or expected value in public metadata.

Lifecycle: collect bounded targets -> infer once -> validate -> prepare ALL rows
read-only -> compute/check digest -> execute existing guarded operations/receipts.
Guard refusal has no mutation. Post-check races retain existing partial-write/recovery
semantics. Unchanged collector no-op skips inference/writer entirely.
