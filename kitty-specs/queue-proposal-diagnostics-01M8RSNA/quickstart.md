# Verification

Run the existing offline issue-queue suite using `/tmp/queue-agents-test-venv/bin/python`
and injected transport fixtures; never dispatch a real workflow from this mission.
Production CLI tests invoke infer with optional separate --failure-output and check
metadata-only output, bounded evidence, nonzero exit and absence of validated bundle.
Run the same fixture with valid proposals to prove successful inference still works.

After local acceptance/consolidation, parent publishes the reviewed source, updates
the exact reusable workflow pin/provider claim, then performs a preview-only retry.
