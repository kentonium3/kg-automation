---
tags: [issue-queue, automation]
---
# Operator Quickstart (planned interface)

The implementation will expose collect, infer, preview and apply through `python -m scripts.issue_queue`. These commands do not exist yet. Tests use recording transports; live inference requires federation configuration and live writer requires a scoped GitHub token.

1. Review trusted repository JSON policy and its taxonomy against live GitHub metadata.
2. Pin the reusable workflow/runtime to reviewed shared commit; place caller and policy only in the target repository.
3. Configure Anthropic GitHub Actions federation limited to the exact pilot/main/workflow; store only the nonsecret IDs as repository variables.
4. Inspect existing Actions settings; contain inherited workflows before enabling the new caller.
5. Run manual preview, inspect privately, apply a small bounded pilot, and read back issue metadata and comments independently.
6. Repeat unchanged run; verify no new comments/parents. Verify event and scheduled wiring, then record the observed outcomes privately.
7. Pause by disabling the caller workflow, canceling active/pending runs, waiting for them to finish and reading back partial operations. Review receipts before manually restoring metadata; never delete user comments or close issues as rollback.

See plan.md for acceptance and boundaries. Enrollment of additional repositories is a later decision.
