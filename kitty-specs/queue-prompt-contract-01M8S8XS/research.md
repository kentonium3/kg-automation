# Evidence and decisions

Captured public preview 46697865427 retained proposal_text_invalid/classify evidence.
Its rationale is 416 characters, begins issue:59, and separately cites issue:59 and
event evidence in its evidence array. The unchanged URI/scheme guard matches the
prefix; replacing only that reference with ordinary prose makes the same rationale
pass offline. This establishes the captured response's rejection cause only.

Classifier says “Cite issue:N” without naming its field. Organizer duplicate
citation and grouping instructions have analogous ambiguity. Clarify all three
producers; retain validator, model/CLI/writer/policy/schema unchanged. No dependency
or auth decisions, retries or response repair. The exact source evidence remains
at /tmp/agent-bus-preview-46697865427/rejected/rejected-proposal.json; tests copy only
the public application rationale into neutral fixtures, never provider/token data.

Testing uses production prompt preparation and validator/infer interfaces with
injected transport. Prompt payload contract controls must fail before prompt edits;
captured bad rationale remains rejected after the fix. Test-only prose counterpart
is evidence of valid instructions, not production output normalization.

Readonly post-plan review accepted one correction: use the exact captured pair
for rationale fields, and a separate under-120-character summary pair differing
only issue:59 -> Issue 59. Otherwise the summary length guard would mask the
scheme guard. No other material findings.
