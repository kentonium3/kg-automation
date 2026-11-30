---
affected_files: []
cycle_number: 1
mission_slug: issue-queue-agents-01M8PTDD
reproduction_command:
reviewed_at: '2026-11-30T19:08:19Z'
reviewer_agent: codex::reviewer-renata
wp_id: WP02
---

# WP02 review cycle1: changes required

High: model.py:354 requires exactlyone textblock but documented Haiku5.5 default adaptive thinking may emit thinking/redacted_thinking blocks beforeJSONtext. Public infer with legitimate mixedblocks raises InferenceError. Safely discard permitted thinkingblocks while requiringexactlyoneJSONtext and rejectingtools/refusals/unknown blocks, or explicitlydisablethinking onlyifverifiedsupported. Prefer robust typedblock support for policy-selectedmodels; neverpersist/logthinkingcontent. Add meaningfulsamefixture response tests and keep refusals/exhaustionfailclosed.

Medium: proposals.py:37 rejectshttp(s)but accepts arbitraryMarkdownrelative/protocolrelative links e.g See [details](//attacker.example/report). Rejectmodelprose linksyntax/nonHTTPURLs and keepindependentwriter sanitation. Add allowedprose positive and forbiddenrelative/protocolrelative/otherURL scheme cases. Modeluses evidenceIDs field, not arbitrarygeneratedlinks.

Review independently75testspass, ruffstrictmypy green, othercredential/scope/retainedcomparison/refusal/emptyworkboundaries sound. Source independentReviewerRenata.

Integration requirement from accepted cost-monitoring steering: expose per-call numeric input/output token usage (bounded bymax_calls) or equivalent already-tiered aggregates so finalCLI can estimate costs correctly. Haiku5.5 prompts up100000tokens use$0.10input/$0.50output perMTok; over100000 use$0.50/$2.50 forwholecall. Aggregatetokensalone cannot distinguish this. Keep no prompt/response/privatecontent inmetrics. Update strictbundleusagevalidator andfixtures coherently. This implements previouslyplanned perrunestimatedcost visibility, not newbilling/adminscope.
