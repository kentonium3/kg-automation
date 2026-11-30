---
title: Diagnostics evidence and decisions
doc_type: research
status: approved
---
# Evidence and decisions
Run 46536792690 passed collection, runtime identity and artifact integrity checks, then emitted only InferenceError with calls=0/unknown_calls=0. Independent issue readback confirmed unchanged timestamp and metadata. Exact snapshot offline preparation was valid: classify5904 and organize80488 characters below150000. Authentication success is unverified; no specific provider defect is claimed.

Decision: fixed allowlisted codes, not raw messages or provider payloads. Rationale: arbitrary exception strings are not a confidentiality boundary. Rejected: printing full exceptions, debug HTTP bodies, disabling claims, broadening scope or making repeated blind requests. No dependency or API change; current fixed source is sufficient to design diagnostics. The user approved this narrow scope explicitly.

Independent Reviewer Renata design review approved with emission-time validation, exact integer HTTP range, distinct token validation categories, hostile transport/JSON fixtures and preserved accounting. All accepted into plan. No contested findings.

Plain Codex post-plan review reproduced `RecursionError` on a 200001-byte nested JSON response below the existing response cap. Current parser, inference and CLI do not catch it. Accepted finding: fixed invalid-JSON conversion at the parsing boundary and CLI regressions both before and after a Messages attempt, preserving zero/unknown-call metrics. This finding does not establish the cause of the hosted pilot failure. The plan now explicitly covers it.

Documentation map reviewed for runbook-modified. Existing issue queue runbook, architecture JSON/narrative and CLI reference are the relevant surfaces. INDEX/portal/roadmap already link the same existing capability and need review but no new entry.
