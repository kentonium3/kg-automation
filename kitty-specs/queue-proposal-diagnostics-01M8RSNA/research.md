# Research and decisions

- Confirmed the paid pilot reached Messages and failed ProposalError after one
  known-usage response. Exact invalid field is unknown: Console has request metadata,
  not application response content. Preserve uncertainty; add evidence, do not repair.
- Existing validator messages are static, yet CLI prints only class. Fixed codes can
  describe existing predicates without reflecting any untrusted data into logs.
- Persist only parsed application evidence on validation failure, never provider HTTP
  response/headers/thinking or authentication material. Existing snapshot artifacts
  already contain issue context; diagnostics use the same readership boundary and
  one-day retention. Public repository readers can access public-run artifacts.
- Use standard library bounded JSON traversal and existing pinned upload action;
  no dependency decision or supply-chain change is needed.
- WIF rule workspace authorization and service-account workspace membership are
  independent. Console Add to workspace must grant Workspace Developer for Felix-test;
  explicit verified workspace ID is preferred. Check actual OIDC sub in provider
  history rather than assuming name-only GitHub subjects.
- Scope/phase confirmations were explicitly supplied earlier; parent authorized this
  full follow-up arc, while retaining hosted publication and retry responsibility.
- Mandatory readonly Codex post-plan review: accepted all three findings. Require
  typed field projection excluding unknown keys/wrong-type subtrees, reject aliases
  of public command files/device outputs before inference, and specify concrete
  depth8/node2048/array100/string4096/complete65536-byte bounds. Preserve the
  rejected field shape through fixed omission metadata rather than arbitrary data.
