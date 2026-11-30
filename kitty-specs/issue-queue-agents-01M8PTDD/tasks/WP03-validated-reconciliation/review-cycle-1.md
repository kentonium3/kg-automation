---
affected_files: []
cycle_number: 1
mission_slug: issue-queue-agents-01M8PTDD
reproduction_command:
reviewed_at: '2026-11-30T19:38:49Z'
reviewer_agent: codex::reviewer-renata
wp_id: WP03
---

# WP03 review cycle1: recovery guards

High1 (independentArchitecture+Renata): _execute_group:783 lacks receipt.policy_hash==canonical_hash(policy) guard unlike_fresh_intent619. Existingfake reproduction leavespendinggroupafterfirstsubissuefailure,changespolicylabeldescription,recollectsvalidcurrentpolicy snapshot,emptyinferencebundle resumesoldgroup andadds3relationships. Rejectstale-policygroup atentry BEFOREdiscovery/save/create/link; requiremanualreconciliation. Pairunchangedpolicy recoverypositivewithchangedpolicyzerowrite refusal.

High2 (Renata): duplicatecandidate andexistingparent baselines checkedonlyfresh-plan paths (e.gwriter949); pendingresume928-931 bypassesboth. Publicapply/statefulfake:interruptissueupdate,editduplicatecandidatebody,resumepublishesstaledupe andcompletion. Interruptgroupbeforefirstlink,repurposeexistingparentbody,resumeaddsall3children underchangedparent. Persist relevant comparison/parentbaseline inauthenticatedintent and revalidate onrecovery beforedependentwrites/finalpublication. Missing/changed evidence meansreconciliation, notguessedcontinuation. Addsamefixtureunchanged/changed positiveandnegative controls, includingpendingold-schema missingbaseline ifitcouldotherwiseproceed.

128existingtests/Ruff/strictmypy independentlygreen. Otherpendingordering,stickyhumanpriority,holds/replay guardsstrong. Keepfixwithinwriter.py+test_writer.py; no broadrewrites/newAPIs/provider/adminscope. Scopeis existingauthoritativefreshness/recovery requirements. Reviewersmade no source/state/livechanges. Combinedrecommendationrequestchanges; REASONS safeguard_violation_blockuntilfixed.
