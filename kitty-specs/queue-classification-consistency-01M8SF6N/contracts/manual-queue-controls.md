# Shared manual queue controls

Reusable workflow inputs:
- issues: string default empty, comma-separated positive IDs with optional spaces;
  <=1024 characters, unique, mutually exclusive issue, effective mode cap, manual only.
- expected_actions_digest: string default empty, otherwise64 lowercase hex; manual only.

CLI collect --issues forwards a validated list. preview/apply
--expected-actions-digest compares effective whole-batch prepared actions before all
receipt/issue writes. Outputs actions_digest and fixed actions_digest_mismatch on
refusal are metadata only. No cross-run artifact fetch/new permission/model retry.

Digest binds administrative effects and actual new-parent content; it excludes
non-operative explanatory receipt wording. Existing structured receipt rendering
and authority remain unchanged. Without the guard a preview workflow run is advisory
because a separate apply workflow run collects and infers again. The CLI apply
command consumes its supplied bundle and makes no model calls. Unchanged no-op
collection does not force writer work.
All live canaries/automatic activation are parent-owned; wider rollout stays held.
