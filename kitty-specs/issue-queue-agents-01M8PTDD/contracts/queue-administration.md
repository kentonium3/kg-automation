---
tags: [issue-queue, automation]
---
# Queue Administration Contract

## Commands
`collect`: trusted config plus target integer/mode -> versioned bounded snapshot; read-only GitHub access.
`infer`: snapshot -> strict classifier/organizer proposal; OIDC identity authority only. Missing work makes zero calls.
`preview`: policy+snapshot+proposal -> locally validated private diff and summary; no mutation.
`apply`: policy+snapshot+proposal -> bounded API operations and sanitized counts; requires live fresh reads, issue-write authority and independent readback.

## Workflow inputs
Mode event/catchup/group/preview/apply; optional positive issue number; configurable bounded pilot issue cap. Workflow and runtime SHA fixed in caller; policy path fixed and loaded from resolved default-branch SHA. Issue event bodies never become shell source. Nonsecret Anthropic organization, workspace, service-account and federation-rule IDs; infer-only id-token:write. Scope workspace:inference when available; the current Console pilot explicitly uses workspace:developer within one workspace because the UI exposes only developer/admin. Never org:admin. Trust exact caller repository/owner names and IDs, main ref, audience https://api.anthropic.com and reviewed reusable job_workflow_ref; deny mismatches. No static API key or inherited secret bundle.

## Allowed operations
Classify: PATCH native issue type; POST allowed nonpriority labels; DELETE obsolete managed labels; remove configured triage only after successful classification/readback; PATCH or POST own rationale receipt.
Organize: POST/DELETE managed priority labels subject to ownership; own duplicate-reference receipt. No closure.
Group: GET/discover existing parent; POST one neutral parent if needed; POST parent/subissues with child database ID and replace_parent:false. Cross-reference already-parented reports. Reject self/cycle/cross-repo/unknown target/PR.

All reads follow explicit pagination and context budgets. A proposal must be within trusted snapshot scope and all live guards, not just valid JSON. Reject stale snapshots, model refusal, truncated responses, unsupported schema, forged marker and incomplete evidence. API failure produces failure outcome and completed-operation receipt, not success. No arbitrary HTTP, executable hooks, assignment, root cause claim or close operation exists.

## Mode and cost refinement
Catchup does not run grouping. Only explicit weekly/manual group mode does so; no global grouping anchor or clock is required. Native concurrency queue:max retains up to100pending runs, with visible explicit retry after overflow/cancellation. Keep numeric input/output usage and estimated cost summary with model/rate-date provenance; no raw issue content or admin billing credential in logs.
