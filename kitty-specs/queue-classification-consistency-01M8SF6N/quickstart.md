# Local verification and parent handoff

Use existing /tmp/queue-agents-test-venv for full offline issue_queue tests, Ruff and
strict mypy. No real transport/model calls. Add red controls before each implementation.
Use actual writer/CLI paths for whole-batch mismatch/matching/protected-state tests.
Run relevant docs/architecture/generated checks, native independent reviews and full
acceptance/consolidation/readonly whole-diff review. Parent publishes final SHA,
updates exact caller/provider pin, runs duplicate/group canaries and alone enables
agent-bus automation when successful. No wider rollout or host/private harness work.
