---
affected_files: []
cycle_number: 1
mission_slug: gmail-helper-inference-seam-01M9WC1X
reproduction_command:
reviewed_at: '2026-12-15T18:47:29Z'
reviewer_agent: codex
wp_id: WP03
---

# WP03 review — cycle 1 (Codex GPT-6, read-only, 2026-12-15) — REJECT

- [MAJOR] scripts/google/gmail_helper.py:390 — **Label mutations bypass the no-untrash restriction.** For a message carrying `TRASH`, `label --id m_plain --remove TRASH` returns 0 and dispatches `messages.modify` with `removeLabelIds=["TRASH"]`. Adding `TRASH` likewise bypasses the dedicated trash command. Both requests were reproduced against the recording fake; Google documents `TRASH` as manually applicable through message label modifications. Reject resolved `TRASH` additions/removals in `label`, and add regression tests asserting zero writes. [Gmail label semantics](https://developers.google.com/workspace/gmail/api/guides/labels)

- [MAJOR] tests/google/test_gmail_no_send.py:70 — **The AST guard misses forbidden calls through aliases.** A temporary copy of `gmail_transport.py` containing:
  ```python
  from builtins import getattr as pick

  def bypass(svc):
      return pick(svc.users().messages(), "".join(("se", "nd")))(
          userId="me", body={}
      ).execute()
  ```
  produced `scan(...) == []` and executed the fake service’s `send` method. The filename-wide exemptions at lines 101–106 also let a planted `threads().modify(...).execute()` pass. Thus forbidden functionality can appear without failing the security test. Resolve or reject accessor aliases, restrict client traversal to the actual dispatch boundary, and add these plants as positive controls.


## Orchestrator notes (felix-lead)
- Labels: `label` must refuse (usage error, fixed code `system_label_forbidden`, exit 2, zero writes) any add or remove that resolves to the system labels TRASH, SPAM, DRAFT or SENT. Trash goes only through the trash command; nothing untrashes. INBOX/UNREAD/STARRED/IMPORTANT stay allowed. Tests: add TRASH, remove TRASH, add SPAM, by name and by ID, each with zero modify/batchModify calls, plus a positive control that a user label still writes.
- AST guard: the threat model is a future change (human or agent) adding a forbidden call by accident or carelessly, not a determined adversary. Still close the reported holes: (a) forbid `getattr`/`setattr`/`attrgetter`/`methodcaller` entirely in gmail_* modules (and any import from `builtins`, `operator`, `functools`) except a literal-name allowlist if genuinely needed; (b) replace the filename-wide exemptions with a node-scoped exemption: `.users()` traversal and `.execute()` are allowed only inside the single dispatch function in gmail_transport, identified by name, and that function's method names must come from the transport allowlist. Add both reported plants (builtins alias + join, threads().modify in transport outside the dispatch function) as positive controls.
- Defence in depth (required): the transport dispatch must check, at runtime, that the resource/method pair is in its allowlist before building the request, and raise `ForbiddenGmailCall` otherwise; test it with a direct call.
- State the threat model in the no-send test module docstring.
- Everything else passed; touch nothing else.
