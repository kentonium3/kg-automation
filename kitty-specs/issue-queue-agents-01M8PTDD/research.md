---
tags: [issue-queue, automation]
---
# Research: Shared administrative queue agents

## Verified environment
The shared repository already contains Python helpers but none supplies a universal issue-administration boundary. Existing doc-audit and OpenClaw helpers couple to domain-specific auth/config and should not be imported. The private pilot has native issue types available, heterogeneous labels and incomplete classification. Its Actions master switch is disabled while inherited upstream workflows include release and stale-closure behavior. They must remain disabled during enrollment. No inference secret existed at preflight; user selected Anthropic and is arranging federation configuration.

## Decisions
Use plain reusable Actions, two short prompts and a deterministic Python writer. Reject a general coding-agent runtime or gh-aw installation for this first administrative-only release: neither is required to classify bounded JSON, and both expand runtime/credential surfaces. No subscription-token extraction. Direct HTTPS avoids additional model SDK installation for this small API contract. Reevaluate only if a future research/repair agent needs tools.

Separate jobs by credentials. Inference receives issue data and GitHub OIDC identity authority but no GitHub repository write permission; writer receives scoped issue authority and no provider key. Reusable workflow token permissions cannot exceed the caller's grant. Pass the one named secret explicitly. Sources: [GitHub token](https://docs.github.com/en/actions/concepts/security/github_token), [reuse workflows](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows).

Use Anthropic structured outputs, output_config.format with json_schema, additionalProperties:false. API schema is a subset; local checks enforce maximum lengths, ranges, operation counts and array sizes. HTTP200 does not establish valid output: refusals and output exhaustion reject before writing. Resolve current supported model and immutable model ID from official catalog during implementation, then pin configuration; never invent a model ID. Source: [Anthropic structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs).

Existing issues can receive a native issue type using PATCH; discover repository-enabled types, not account administration endpoints. Readback is required because insufficient type authority can silently ignore a field. Sources: [enabled types](https://docs.github.com/en/rest/repos/issue-types), [update issue](https://docs.github.com/en/rest/issues/issues#update-an-issue).

Subissues use the child's database ID. GitHub permits broader parent replacement and cross-repository ownership than this pilot; this writer deliberately restricts same repository and no replacement. Check hierarchy cycles, depth and child capacity. Sources: [subissue API](https://docs.github.com/en/rest/issues/sub-issues), [hierarchy limits](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/adding-sub-issues).

Do not rely on metadata writes to trigger the second agent: GITHUB_TOKEN generally suppresses resulting workflow runs. Explicit chaining and daily catchup are required. Pin reusable workflows/actions, trust default-branch policy rather than submitted refs, and never interpolate issue content into shell. Source: [secure Actions use](https://docs.github.com/en/actions/reference/security/secure-use).

## Supply chain and review evidence
No new package dependency is yet selected; prefer stdlib API transport and existing pytest for tests. At implementation, pin every Actions SHA and any narrowly necessary Python dependency, inspect authoritative source/license/maintainer, verify package hashes and known advisories, and document results before installing. Do not install all root requirements on hosted jobs. The security-impacting dependency challenge is deferred until concrete SHAs/packages are selected, to be performed before claiming implementation readiness; mandatory independent post-plan Codex review still challenges this design now. This is a documented deferral, not a completed supply-chain pass.

## Remaining prerequisites
The provider key and documented scoped charter exception are required before activation. No private evidence may be copied into public artifacts. Scheduled configuration can be verified immediately, actual scheduled execution only after observation. No exhaustive deduplication claim is possible beyond bounded context.

## Findings disposition
Initial research findings accepted: separate credentials; API schema bounds checked locally; incomplete or exhausted model responses fail closed; native type PATCH readback; database IDs for children; immutable refs; inherited workflow containment. Evidence: plan architecture, collector, writer and live-pilot sections. Independent post-plan findings will be recorded here after review.

## Authentication amendment
User discovered and requested assessment of Anthropic federation while configuring authentication. Official GitHub Actions and WIF documentation confirms direct Claude API support. Recommend it for hosted jobs, eliminating long-lived Anthropic secrets. Exact-repository/main/owner trust and short lifetimes are required. Review the HTTP exchange contract before implementation. Documentation: https://platform.claude.com/docs/en/manage-claude/wif-providers/github-actions and https://platform.claude.com/docs/en/manage-claude/workload-identity-federation .

## Independent Codex review disposition
- High: human override history — accepted; plan Independent review corrections and data model Review corrections require complete actor events, sticky removal ownership and explicit takeover.
- High: durable partial-write intent — accepted; same sections require pending receipts before mutation and conservative reconciliation.
- Medium: disable does not cancel active jobs — accepted; pause now cancels/waits/readbacks.
- Medium: pending concurrency replacement — accepted; explicit weekly/manual grouping and native queue:max and visible manual retry contract.
No finding is dropped. Review evidence is retained outside the public repository with no private issue content.

## Focused architecture review disposition
High charter mismatch accepted: narrow charter amendment recognizes authenticated hosted administration traceability while preserving office2 execution identity. Medium auth drift accepted: canonical contract and plan now consistently use inference-only OIDC authority. Medium claim/scope weakness accepted: exact job_workflow_ref and repository/owner IDs plus explicit nonadministrative workspace scope are enrollment requirements. All findings dispositioned before tasks.

## Concrete model and Actions preflight
Researcher verified official Anthropic Haiku 5.5 model ID `claude-haiku-5-5` supports structured outputs and is intended for classification/routing. The model ID is a fixed snapshot per current versioning documentation; no dated suffix is invented. Sources: https://platform.claude.com/docs/en/models/haiku-5-5/overview and https://platform.claude.com/docs/en/about-claude/models/model-ids-and-versions . Actual pilot access is still unverified.

Official release refs resolved through GitHub API, 2026-11-30:
- actions/checkout v7.0.1: 3d3c42e5aac5ba805825da76410c181273ba90b1
- actions/setup-python v7.1.0: 6d4fd22b20465ccc0f7354476588e8df7c9ca0e0
- actions/upload-artifact v7.0.2: cf430e030ddbb5b0abf93d22962f4752f3646cd9
- actions/download-artifact v8.0.2: 9000827ccba6bdab643e8b6fd33ac0654aef8333
All four MIT, node24, trusted official actions owner; pinned action.yml inspected. No published repo advisories for first three. download-artifact GHSA-cxww-7g56-2vh6 affects >=4,<4.1.3; proposed8.0.2 is outside range. This is a published-advisory check, not exhaustive transitive dependency audit. Use current GitHub-hosted Ubuntu runner, no persistent checkout credential or cache. Sources: corresponding official github.com/actions/<action>/releases pages and https://github.com/actions/download-artifact/security/advisories/GHSA-cxww-7g56-2vh6 . No runtime Python packages required by direct-HTTP design. Test-only tools live in isolated temporary venv and are not hosted runtime dependencies.

## Live Console scope evidence and disposition
User screenshots expose only workspace:developer and org:admin. The pilot is explicitly configured for developer scope in one dedicated workspace, main/exact repository/owner and600seconds. This supersedes earlier inference-only setup language for this Console path; never assume org:admin is acceptable. Document the available scope truthfully. Official reference still documents inference: https://platform.claude.com/docs/en/manage-claude/wif-reference .

Focused architecture follow-up verified official GitHub job.workflow_sha and job.workflow_repository contexts identify the reusable workflow revision (not github.workflow_sha, which describes the caller). Hardcode/validate central repository and check out exact job.workflow_sha. Hand reviewed runtime to infer/apply through separate exact-ID same-run artifacts, with digest-mismatch:error; inference downloads no caller source or repo-read token. Infer uploads proposals only, never trusted runtime. Selected immutable official Actions pins passed the bounded supply-chain challenge; keep persist-credentials:false, no cache and fail closed on missing workflow identity. Source: https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#example-usage-of-job-context-workflow-identity .

## Native queue refinement disposition
Verified current GitHub.com concurrency queue:max retains up to100pending jobs/runs with cancel-in-progress:false. Accepted alternative to global grouping-anchor state: explicit weekly/manual group mode, daily per-issue catchup, visible retry for overflow/cancellation. This resolves ordinary pendingreplacement with less state. Source: https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency .

Cost steering: user accepted illustrative low-cost Haiku pricing but wants monitoring. Official model rate source is recorded above; workspace spend limits can be set in Console, avoiding an admin-credential dependency. Show numeric usage/estimated cost in workflow summary and distinguish estimate from invoice. Source: https://platform.claude.com/docs/en/manage-claude/workspaces .

## Implementation review dispositions

All confirmed findings below are accepted and resolved in code before the dependent package proceeds:

- WP01 pull-request scan starvation and double rotation: actual issue windows and deterministic continuation, with public collector regressions. Stable recent closed comparisons restored at `da9c72ae`; bounded optional closed-context trimming at `1d733cd9` preserves complete target evidence. Independent review approved; 29 collector tests.
- WP02 default thinking-response compatibility and model prose link bypasses: permitted thinking blocks are discarded, one JSON text block is required, unsupported blocks fail closed, and arbitrary Markdown/URI links are rejected. Resolved at `c3f12bb1` with 95 cumulative tests. Per-call numeric usage and unknown failed-call usage support truthful cost estimates without billing credentials.
- WP03 pending group policy identity: group recovery checks the authenticated intent's policy hash before discovery or writes. Resolved at `34a12fe5`; the architecture reviewer independently reran changed-policy refusal (zero writes) and unchanged-policy recovery controls.
- WP03 stale duplicate/existing-parent references: authenticated intents persist and revalidate relevant baselines before resumed writes or final publication. Resolved at `34a12fe5` with changed-body/conversation and missing-baseline controls.
- WP03 discovered new-parent adoption: intended type/labels and unchanged conversation/actor history are required before accepting a newly created or rediscovered parent's baseline. Resolved at `a80ed9fc`, with independent type, label, conversation and restored-metadata history controls for normal and lost-response creation paths. Independent review approved; 149 cumulative tests.

No confirmed finding was silently dropped. Hosted workflow provenance, final CLI wiring, repository CI and actual private canary results remain later verification stages; these offline results do not establish live success.
