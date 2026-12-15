---
affected_files: []
cycle_number: 1
mission_slug: gmail-helper-inference-seam-01M9WC1X
reproduction_command:
reviewed_at: '2026-12-15T19:48:14Z'
reviewer_agent: codex
wp_id: WP08
---

# WP08 review — cycle 1 (Codex GPT-6, read-only, 2026-12-15) — REJECT

- [MAJOR] `docs/runbooks/gmail-helper-ops.md:180` — Rollback revokes the Google grant shared with Calendar. Following this step invalidates Calendar credentials too: Google documents revocation as project-wide across scopes and clients. Remove grant revocation from routine email rollback, or explicitly include Calendar recovery in a coordinated revocation procedure. [Google documentation](https://developers.google.com/identity/protocols/oauth2/web-server#tokenrevoke)

- [MAJOR] `tests/deploy/test_deploy_felix_email_foundations.py:222` — The secret-read guard misses `Path.read_bytes()`/`Path.open()` and has no planted-read positive control. I injected an in-memory gate that read a synthetic file under `/dev/shm/.../secrets/`; this test still passed. Cover `io.open`/`Path.open` and low-level access, and add positive controls proving forbidden reads fail the guard. Subprocess reads also need coverage because `_run` is mocked.

- [MINOR] `docs/design/architecture/data/data-flows.json:2391` — “Pruned on every write” is false; the same claim appears at `service-inventory.json:4229`. `Journal._maybe_prune()` throttles pruning to once per hour per state directory. A probe performing two production appends observed one prune invocation. Document the throttle and best-effort retention behavior.


## Orchestrator notes (felix-lead)
- Rollback: remove Google grant revocation from routine email rollback. Routine rollback = disable the probe, remove/move the Gmail token file and gmail-address.txt (Kent), revert the deploy. Put revocation in a separate "compromise response" section that states plainly it also kills the Calendar grant (same OAuth client/project) and lists the Calendar re-consent steps, and is Kent-only.
- Secret-read guard: cover builtins.open, io.open, os.open, Path.open/read_text/read_bytes, and subprocess argv (assert no argv element references a secret path, since _run is mocked); add positive controls proving a planted read of a synthetic path under a `secrets/` dir fails the guard.
- Journal retention wording: "pruned at most once per hour per state directory on append (best effort); entries older than 365 days" — in data-flows.json, service-inventory.json and any markdown view/runbook that repeats it.
- Manifest, numbering, pins, disabled probe and baselines reasoning passed — touch nothing else.
