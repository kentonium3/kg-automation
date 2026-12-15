---
affected_files: []
cycle_number: 2
mission_slug: gmail-helper-inference-seam-01M9WC1X
reproduction_command:
reviewed_at: '2026-12-15T18:52:58Z'
reviewer_agent: codex
wp_id: WP03
---

# WP03 review — cycle 2 (Codex GPT-6, read-only, 2026-12-15) — REJECT

- [MAJOR] tests/google/test_gmail_no_send.py:124 — Any literal `getattr` name is permitted, leaving the required narrow accessor restriction incomplete. In a temporary transport copy, replacing the `("messages", "modify")` builder with:
  ```python
  lambda s, kw: getattr(s.users().threads(), "modify")(userId="me", **kw)
  ```
  produced `scan(...) == []`. Calling `gmail_call(..., "messages", "modify", ...)` then executed **threads.modify**: the runtime guard checks the dispatch key, not the actual operation. A careless dispatch change can therefore escape both layers and affect an entire thread. Restrict literal accessors to the names and locations genuinely needed for error classification, and add this plant as a positive control.


## Orchestrator notes (felix-lead)
- Ban `getattr` entirely in gmail_helper.py and gmail_transport.py (any form, literal or not). Literal-name `getattr` stays allowed only in gmail_auth.py and gmail_body.py, and only for a literal-name allowlist of attribute names actually used there (enumerate them in the test; a name outside the list is flagged). Inside `_DISPATCH`, each builder must be a direct attribute chain `s.users().<resource>().<method>(...)` whose resource/method literally match its own dict key — the scan checks key == chain; any other builder shape is flagged.
- Add the reported plant (`getattr(s.users().threads(), "modify")` under the `("messages","modify")` key) and a key/chain mismatch plant (key messages.modify, chain threads().modify()) as positive controls.
- Last cycle (3 of 3) next; everything else passed — touch nothing else.
