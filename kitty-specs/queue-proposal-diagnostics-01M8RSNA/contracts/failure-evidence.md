# Failure evidence contract

`infer --failure-output PATH` opts into bounded application-proposal diagnostics.
PATH must be a new regular-file destination, with no symlink ancestors, distinct
from snapshot, validated --output, Actions command files and stdout/stderr device
paths. Check before inference; create exclusively mode0600. Public outputs expose
only fixed codes/stages, booleans and numeric accounting. The file is untrusted data,
is never executed/repaired, and is never accepted by preview/apply as a proposal.
Capture failure cannot turn the primary validation failure into success or erase usage.

Evidence uses mandatory stage-specific field/type projection: unknown keys and
wrong-type subtrees are omitted with fixed metadata. Accept exact built-in JSON
types only; depth8, nodes2048, arrays100, strings4096 characters and the entire
envelope65536 bytes are maxima checked before unbounded copying/serialization.

Hosted capture uploads a distinct artifact only on failed infer plus a fresh-file
indicator from that invocation, with retention-days1. No writer uses this artifact ID.
