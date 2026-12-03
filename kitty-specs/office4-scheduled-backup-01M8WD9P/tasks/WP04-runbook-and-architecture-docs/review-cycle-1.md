---
affected_files: []
cycle_number: 1
mission_slug: office4-scheduled-backup-01M8WD9P
reproduction_command:
reviewed_at: '2026-12-02T23:59:57Z'
reviewer_agent: claude:claude-fable-5-2:reviewer-renata
wp_id: WP04
---

# WP04 review, cycle 1 — changes requested

Reviewer: reviewer-renata on claude-fable-5-2 (implementer: Claude Opus 5.5), 2026-12-02.
Range e77d159edaec..53099825d00d. `validate_docs.py`: OK. `validate_architecture_data.py`: OK (0 findings).

Most of the work is accurate. I checked the runbook line by line against
`scripts/office4/backup/*`, `scripts/office2/office4-backup-access/*`, the
`office4-restic-backup` inventory entry and `verify-office4-backup-observed.py`. Paths, flags,
modes, the 8 verifier checks, ledger thresholds, cause codes, rotation steps and both
office4-lost restore paths match the code. No secret values, no @mentions, no baseline-reset
instruction, no claim that Kent approved copy. Design doc: a diff against
`origin/feat/913-office4-restic-backup` shows only frontmatter plus the added v0.3 block. The
five out-of-owned-files edits are justified by signal-to-doc-map and are correct
(`192.168.1.97` and `/etc/restic/office4-password root:kgale 640` confirmed on office4).

Implementer flag (a): the step-6 command works as written. I ran
`verify-office4-backup-observed.py --apply --inventory <copy with status active>` in the lane:
it passes checks 1 and 2 and stops at "state file is missing" (expected off office2). Accepted.

Three fixes are required. All are small.

**Issue 1 (runbook step 7 — states automation that does not exist).** The runbook says "The
verification manifest then runs `verify-office4-backup-observed.py --apply` on office2". No
manifest exists in the repo (`deploys/queued` has none; the WP02 prompt says it is deliberately
not created and that the lead queues `deploys/queued/office4-backup-observed.yaml` at
activation). Followed as written, the verification never runs and nobody is told. Fix: make
queuing that manifest an explicit action in step 7 (same commit as the `planned`→`active` flip,
or the next one), name the file, and say how to confirm it applied (`deploys/applied/`).

**Issue 2 (runbook step 6 — expected values are wrong on the interim snapshot's own day).**
Step 6 expects `snapshot_count` at least 2 and the verifier to print `healthy`. The producer
runs `forget --group-by host --keep-daily 7 … --prune` before it measures the count, and
`--keep-daily` keeps one snapshot per calendar day. If the first run happens on the same local
day as the interim snapshot `dcea691c` (2026-12-02, the date the runbook itself gives as
current), the interim snapshot is forgotten, the count is 1, and the canary reads the
`snapshot_count` rule as failed. This is derived from the script and restic's documented
retention behaviour; I did not run it against the repository. Fix: add a sentence to step 6
saying so, and that the entry must not be activated (step 7) until a run on a later day brings
the count to 2.

**Issue 3 (ADR-0008 decision-log row — implementer flag (b)).** The row is open, dated and
labelled agent-authored, which is the right mechanism (there is an erratum-row precedent), and
its substance is defensible: the ADR says inventory contents are evidence, not the definition
of managed status. But "the decision above is unchanged" overstates. The ADR body says office4
"is deliberately absent from `service-inventory.json`" and, under *Revisiting this*, "The
`service-inventory.json` exclusion is a decision … it starts by authoring a new ADR". A
`host: office4` row now exists, so those two sentences no longer hold as written. Fix: keep the
row, but (i) name those two sentences as now qualified by this entry, (ii) limit "unchanged" to
the managed-host decision (no deployer target, no agent users, no manifest), and (iii) say that
whether this needs a superseding ADR is Kent's decision and is open, instead of asserting
consistency on his behalf. Do not edit the ADR body.

**Minor (fix while there, not blocking on their own):**
- Step 3: the two `sudo bash setup-office4-backup-account.sh …` lines are relative. Add a `cd`
  to the directory for option A and option B, or use the full path, so Kent's root command is
  copy-paste exact.
- Step 3 option B: `scp … office2-kgale:` must be run by Kent. Say so; agents never use the
  `office2-kgale` alias.
- "What one run does" item 1: "Any failure exits 2" is not true of `restic unlock`, whose
  failure is only logged.
- `security-posture.md` monitoring gap: "Creating them raised no drift and needed no baseline
  reset" is past tense for something not yet done. Use the present tense.

Anti-pattern checklist: 1 dead code N/A (docs only); 2 synthetic fixture N/A; 3 silent empty
return N/A; 4 FR coverage N/A for tests (FR-011/FR-014 are documentation; restore evidence is
quickstart step 8); 5 frozen surface PASS; 6 locked decision PASS (no baseline reset, no
tailnet path); 7 shared-file ownership PASS (five outside files listed with rationale in the
commit; `service-inventory.md` is the markdown view of WP02's JSON entry); 8 production
fragility N/A.
