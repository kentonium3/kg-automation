# Explicit user workflow-timing exception

Date: 2026-12-01. Authority: Kent, relayed by the parent orchestrator after the
concrete offline code/advisory package was completed.

Exact user instruction:

> Yes, approve the timing exception. Complete review, publish with automation disabled, run the live canaries, then enable agent-bus only if they pass. Keep wider rollout on hold.

This supersedes ONLY the real-successful-runner-before-for_review timing in
[spec-kitty-implement/SKILL.md](/home/kgale/repos/local-agent-bus/.agents/skills/spec-kitty-implement/SKILL.md:383)
for the current gated queue work. It permits normal formal independent review and
canonical acceptance/consolidation before publication with automation disabled.
Actual live canaries must pass before agent-bus activation. Wider rollout stays held.

The strict actual-default-branch guard, immutable source/policy provenance,
credential/scopes, validation and all operational safeguards remain unchanged.
No skipped/failed feature-branch run is called successful. No runner evidence is
fabricated. Root owns publication/CI, final external provider pin, live canaries and
activation; this child performs no remote/live actions.

Concrete code reviewed before this decision:
`73ba286badb10ad237a58c6232b60582d9d306d5`; full382 tests and offline quality/schema
checks passed. Clearly advisory review found no material issues; see
[offline package](wp02-offline-advisory.md). Formal WP02 review follows this explicit
decision. This exception is not a blanket skill change or approval of future work.
