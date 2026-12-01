# Complete consolidated-diff finding and correction

Initial reviewer: plain independent Codex, readonly and ephemeral.
Reviewed baseline: `86d9e0a112af8dda20b2f865cc17d96274b151a2`.
Reviewed tip: `4372accd` (canonical squash plus normal workflow bookkeeping).
Log: `/tmp/queue-consistency-complete-review.log`.
Verdict: changes requested, exactly one material P2; no other material findings.

## P2 — Group digest omitted per-member effective relationship outcomes

The digest at writer.py `_actions_digest` bound group member IDs and destination,
whereas `_execute_group` attaches currently unparented members and preserves
members' existing other parents. A fresh snapshot could therefore change the
actual attachment set without changing the expected digest.

The independent reviewer reproduced this through the production writer transport:
preview members 1,2,3 targeting parent4 while member1 belonged to parent5; remove
that existing relationship; collect a fresh snapshot and apply the same proposal
with the old digest. The digest matched and apply additionally attached member1
to parent4. Reverse changes and changes of preserved parent identity share the
same omitted-effect class.

Required correction: bind read-only prepared per-member attachment/preservation
outcomes, including preserved parent identities; execute the same reserved effects
under existing guards. Own partial attachment and validated lost-response parent
creation must preserve authenticated recovery with the original digest. Do not
hash mutable completion bookkeeping, rewrite existing parent ownership or migrate
receipt schemas merely to solve this omission.

This is the standing mandatory post-consolidation review-and-fix checkpoint,
performed before remote publication. The mission remains canonically consolidated;
no task state was reopened or manually rewritten. A follow-up correction commit
and independent complete-diff rereview will be recorded before handoff.

## Correction proof

Transient prepared `relationships` bind each member's reserved group outcome or
exact retained other-parent number. Unparented/already-at-group states normalize
to the same intended destination so authenticated own progress can resume. The
executor compares the same reserved outcome at the existing member-read seam;
unexpected parent transitions refuse rather than silently changing attachments.
Existing marker discovery and intended-parent checks resolve lost-response new
parents without adopting arbitrary parents. Receipt schema is unchanged.

Red `/tmp/queue-member-outcomes-red.log`: four failing controls before the fix,
two recovery-positive controls already passing. Final green
`/tmp/queue-member-outcomes-green.log`: **388 passed** (six cases added to 382).
Controls cover both directions between unparented and preserved-other-parent,
changed preserved parent ID, matching positives, a post-digest external transition,
and distinct hosted-origin/resumption recovery after lost parent creation or a
partial member-attachment response. Ruff, strict mypy across 13 files, docs, strict
architecture (zero findings), generated standards and whitespace checks passed.
Independent profile-loaded Reviewer Renata approved the correction, independently
passing six new controls, ten existing parent/recovery controls and two additional
in-memory transition probes. A low wording precision finding was closed without
runtime changes; see [fix review](post-consolidation-fix-review.md).

Final plain Codex complete-diff rereview approved all 43 changed files through
`6f3a26a501b82b11a550624de6e051a6dc27a87d`, no material findings. It independently
passed 37 focused in-memory checks/probes, including hosted pending-member drift
zero-write/no-lineage-save refusal and restored original-digest recovery. Log:
`/tmp/queue-consistency-complete-rereview.log`. **Finding closed.** Successful
runner/live canaries and conditional agent-bus-only activation remain parent gates.
