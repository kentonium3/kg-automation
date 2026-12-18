---
id: research-1246-calendar-patterns
doc_type: research
title: "#1246 Appendix C: calendar tooling, assistant patterns and cost"
status: draft
level: 2
owners: [kent]
last_validated: 2026-12-18
version: 0.1
---

> Raw findings from one research pass for #1246, kept as evidence. The synthesis and recommendations are in [README.md](<./README.md>); where the two differ, the README (which re-checked the key claims) wins.

# Calendar tooling and cost-effective EA patterns: research findings (slice: calendar + EA architecture/cost)

Researched 2026-12-18 by researcher-robbie (read-only). Primary sources were checked live where marked **[V]** (verified: fetched page, PyPI JSON or GitHub API today). **[C]** = a claim from a secondary or vendor source that I did not independently verify. **[E]** = my own estimate or inference.

## Summary (10 lines)

1. **Agenda and conflict detection: build, don't adopt.** The existing `scripts/google/calendar_helper.py` already uses `google-api-python-client` with `singleEvents=True`. That means Google expands recurrences on the server, so no RRULE library is needed for the Google path. Agenda plus conflicts is roughly 100–200 lines of deterministic Python.
2. No library gives the conflict rules Felix needs: ignore declined, transparent ("free"), cancelled and working-location events, and treat tentative events as soft conflicts. gcalcli's "conflicts" works by search term, and gcsa has no conflict logic. Encode those rules yourself and test them.
3. **Email to event: use a three-layer funnel.** (a) Google already turns invites and schema.org reservations into events. (b) Parse `.ics` / `text/calendar` parts deterministically with `icalendar`. (c) Use the LLM only for free-text mentions, with schema output and a deterministic validator, and Kent approves every proposal.
4. I found no open-source "meeting request detector" with published accuracy, and no benchmark for time-zone or relative-date extraction from email. Plan on a human-approval gate plus your own labelled sample.
5. **No open-source scheduling assistant is relevant.** Cal.com went closed-source in April 2026. Its open fork, Cal.diy (MIT), is a booking-page tool. Reclaim and Motion are closed SaaS, and I found no open-source auto-scheduler.
6. **Pricing (verified today):** Claude Haiku 5.5 costs $0.10 input / $0.50 output per MTok, $0.01 for cache reads, and 50% less on the Batch API. Haiku 4.5 costs $1 / $5, **ten times more**. Some kg-automation code still pins `claude-haiku-4-5`.
7. **Cost model for 100–200 emails/day:** Haiku 5.5 on every message is about $1.50–4.50/month. Rules or Gmail categories first, then Haiku, is about $0.40–1.50/month. On Haiku 4.5 those become about $15–45 and $4–14/month.
8. At Haiku 5.5 prices the API bill for mail plus calendar is small enough that **cost alone does not justify a local model.** A local model is justified by privacy, offline operation, or other workloads. The tiered design, though, is cheap insurance against price changes.
9. **Hidden cost risk:** Haiku 5.5 runs adaptive thinking by default (effort `medium`), and thinking tokens are billed as output. For classification, set `effort: low` or turn thinking off (allowed at effort `high` or below), or output cost can multiply.
10. **Privacy note:** the Batch API is *not* ZDR-eligible (29-day retention). For personal email, decide deliberately whether batching's 50% saving (about $0.50/month here) is worth it.

---

## 1. Calendar libraries and tools

| Tool | Latest (PyPI) | License | Health (GitHub API, 2026-12-18) | Relevance to Felix |
|---|---|---|---|---|
| **google-api-python-client** | 2.204.1 (2026-12-10) | Apache-2.0 | Google-maintained | **Already in use** (`scripts/google/calendar_helper.py`). It is the right base. |
| **gcsa** (Google Calendar Simple API) | 2.7.0 (2026-07-14) | MIT | 683 stars, 6 open issues, last push 2026-07-14 | An object wrapper with nice recurrence builders (`Recurrence.rule`). It has no conflict logic. Adding it would replace working code for little gain. **Skip.** |
| **gcalcli** | 4.5.1 (**2024-10-04**) | MIT | 3.8k stars, 178 open issues, **last push 2025-10-25** | A CLI with `agenda` and a search-term `conflicts` command. Maintenance has slowed (14 months without a release). It is a human CLI, not a library, and needs its own OAuth client. **Skip.** |
| **googleworkspace/cli (`gws`)** | npm | Apache-2.0 | 32.8k stars, last push 2026-12-15 | A community Node CLI with `calendar +agenda` and `+insert` and JSON output. Its README now points to Google's **official `gwscli`**. **Skip**: it adds a Node runtime and a second OAuth surface. |
| **Official Google Workspace CLI `gwscli`** | npm `@googleworkspace/gwscli` (Node 22+) | — | Google-supported; parts marked "Experimental" | Has calendar `list_events`, `search_events`, `suggest_time`, create/update/respond/delete, JSON output, embedded agent skills, and human-in-the-loop prompts for sensitive actions. It supports a personal (consumer) account mode. **Worth watching, not adopting now.** Felix's design already has deterministic Python helpers, and `gwscli` is an agent-driven tool surface, which is the opposite of the allowlist design. |
| **caldav** (python) | 3.7.0 (2026-10-29) | GPL-3.0-or-later OR Apache-2.0 | 415 stars, very active | Only relevant if Felix ever leaves Google, for example for Nextcloud or Fastmail. Google's CalDAV endpoint exists but is second-class. **Not needed.** |
| **khal / vdirsyncer** | 0.14.1 (2026-08) / 0.21.0 (2026-09) | MIT / BSD-3 | 3.1k and 1.9k stars, active, but 283 and 230 open issues | A local-first CLI calendar plus a sync engine. Using them would add a sync layer and a local vdir copy with conflict states to manage. **Not recommended**; a direct API is simpler. |
| **icalendar** | 7.3.3 (2026-12-08) | BSD-2-Clause | 1.2k stars, very active (moved to the PyCalendar org) | **Adopt** for parsing `.ics` attachments and `text/calendar` invite parts in email. |
| **recurring-ical-events** | 3.10.3 (2026-12-09) | **LGPL-3.0-or-later** | 122 stars, active | Expands RRULE, RDATE, EXDATE and RECURRENCE-ID overrides for icalendar objects (events, todos, journals, alarms) [V, from the docs landing page; detailed API not fetched]. **Adopt only if** Felix must expand recurrences from an `.ics` file, for example an invite carrying an RRULE, to check conflicts before it is on Google. LGPL is fine for an unmodified library import in a personal system. |
| **x-wr-timezone** | 3.0.0 (2026-12-09) | LGPL-3.0 | same org | Fixes feeds that use the non-standard `X-WR-TIMEZONE`. Useful only for subscribed feeds. |
| **python-dateutil** (`rrule`) | 4.0.0 (2026-11-01) | BSD-3 / Apache | 2.65k stars, 534 open issues | Low-level RRULE engine. Not needed when Google expands recurrences on the server. |
| **ics** (ics.py) | 0.7.3 (2026-04) | Apache-2.0 | — | Simpler alternative to icalendar, with weaker recurrence support [C]. Prefer icalendar. |
| **ical** (allenporter) | 14.4.0 (2026-12-13) | Apache-2.0 | 50 stars, active (Home Assistant's calendar library) | A typed alternative with its own recurrence support. Viable, but it has a much smaller ecosystem than icalendar. |

### Google Calendar API facts that matter for agenda and conflicts [V]

Source: https://developers.google.com/workspace/calendar/api/v3/reference/events/list

- `singleEvents=true` expands recurring events into instances. `orderBy=startTime` is allowed **only** with `singleEvents=true`.
- `timeMin` filters on an event's **end** time and `timeMax` on its **start** time, both exclusive and both RFC3339 with an offset. Events that overlap the window edges are therefore included, which is what an agenda wants.
- `eventTypes` filter values: `default`, `birthday`, `focusTime`, `fromGmail`, `outOfOffice`, `workingLocation`.
- `maxResults` defaults to 250 and is capped at 2500 per page, so paginate.
- `showDeleted` defaults to false (cancelled instances are hidden).

Source: https://developers.google.com/workspace/calendar/api/v3/reference/freebusy/query

`freeBusy.query` returns busy intervals (start inclusive, end exclusive) for up to 50 calendars. It does **not** return event identity, and the docs do **not** say which events count as busy (transparency, declined, tentative). It is good for a quick "is this proposed slot free?" check before proposing an extracted event. It is **not** good for an explanatory conflict report ("X overlaps Y").

Source: https://developers.google.com/workspace/calendar/api/guides/event-types and the [Workspace Updates post of 2024-05](https://workspaceupdates.googleblog.com/2024/05/google-calendar-api-event-type-fromgmail.html)

Events Google auto-creates from Gmail are readable through `eventTypes=fromGmail`. They **cannot be created through the API**, only partially patched (reminders, visibility, attendees, status). Since May 2024, filtering on `default` excludes them.

### Which tools help with conflict detection and agenda?

- **Agenda:** `events.list(singleEvents=True, orderBy="startTime", timeMin, timeMax)` across Kent's calendars is the entire data fetch. Rendering is deterministic. No library adds value. **[E]**
- **Conflicts:** no library encodes the policy. Recommended deterministic rules **[E]**:
  - drop events with `status=cancelled`;
  - drop `transparency=transparent` (shown as "free");
  - drop events where Kent's own attendee entry has `responseStatus=declined`;
  - drop or ignore `workingLocation` and `birthday`;
  - handle all-day events separately (usually not conflicts);
  - mark `tentative` or `needsAction` as soft conflicts;
  - treat `outOfOffice` as a hard block.
  - Then run an interval sweep over the sorted instances.

  This is O(n log n) and trivially testable. A prior-art reference in TypeScript is `nspady/google-calendar-mcp` (MIT, 1.2k stars, active; it advertises "cross-account conflicts" and free/busy). Read it for edge cases; don't adopt it, because it is an MCP tool surface.

## 2. Email to event extraction

### Layer A: things Google already does (free and deterministic)

- **Calendar invitations:** Google Calendar's "Add invitations to my calendar" setting (options include "only if the sender is known") already puts invites on the calendar. Invites from unknown senders appear only after acceptance. [V: https://support.google.com/calendar/answer/13159188, via search summary] The practical consequence is that **the LLM should never be the path for real invites**. Felix should read invites from the calendar, where they appear as `needsAction`, and only nudge Kent to RSVP.
- **schema.org email markup:** senders who embed markup (flights, hotels, restaurants, event tickets) get "highlights", and Calendar can auto-add these events. [V: https://developers.google.com/workspace/gmail/markup/overview] Third-party clients cannot read Google's extraction directly. The resulting calendar events, however, are readable as `fromGmail` (see above). **Dedupe every LLM proposal against existing `fromGmail` and `default` events** in the same time window before showing it to Kent.

### Layer B: deterministic `.ics` / `text/calendar` parsing

Invite emails carry a `text/calendar` MIME part (iTIP `METHOD:REQUEST`, `CANCEL` or `REPLY`) and often an `.ics` attachment. Parse these with `icalendar` and dedupe on `UID` and `SEQUENCE`. A `CANCEL` should map to "flag the existing event", never to "create". If an RRULE is present, `recurring-ical-events` can expand it for a conflict pre-check. No LLM is needed. **[E; iTIP is RFC 5546]**

### Layer C: LLM extraction for free text only

What exists [C, from search; none verified in depth]:

- **llmgcalparse** (PyPI, MIT): free text to event fields through any OpenAI-compatible LLM, with a user-in-the-loop edit step.
- **eventcatcher**: a Chrome extension; email to JSON to a GCal link.
- **calendar-ai-bot**: SES plus Lambda plus OpenAI.
- Zapier and n8n templates, and an n8n plus gpt-4o-mini dev.to write-up.

None is a maintained library worth depending on. The universal pattern is: **LLM returns ISO-8601 with an explicit offset or IANA zone, then a human confirms.** Commercial tools (Taskade, Mail2Cal) also tell users to confirm time zones, which signals that this step is known to be error-prone.

**Accuracy evidence:** I found **no** published benchmark for email date, time or time-zone extraction. The academic temporal-reasoning benchmarks (TRAVELER arXiv 2505.01325, GeoTemp arXiv 2506.03984, an ICL temporal-normalization paper arXiv 2404.07775, EvoCal's self-reported "only GPT-4 crossed 95%") are not transferable. **Unverified; treat as a gap.**

**Known practical failure modes to design for [E, consistent with the sources above]:**

1. **Relative dates** ("next Friday", "tomorrow") must be anchored to the email's `Date:` header, not to when processing runs. Pass the anchor timestamp explicitly and have the *validator* do the arithmetic. Ask the LLM to return either an absolute date or a structured relative expression plus the quoted evidence, never both silently.
2. **Time zones:** sender zone and Kent's zone differ, and the "ET"/"EST" ambiguity and DST transitions cause errors. The schema should require an IANA zone or `unknown`; `unknown` means default to `America/New_York` (the helper's `DEFAULT_TIMEZONE`) and flag it in the proposal.
3. **Quoted or forwarded threads** contain old dates. Strip quoted text before extraction (the Gmail body helper exists) and prefer the newest message.
4. **Tentative language** ("pencil in", "maybe", "TBD", "let's find a time") should produce `status: tentative` or `needs_time`, never a confirmed event.
5. **Recurring phrasing** ("every other Tuesday"): in v1, propose only the first occurrence and flag "recurring?" for Kent. The helper already rejects single-occurrence edits of series.
6. **Reschedules and cancellations** are updates to an existing event, not creations. This needs a match step against existing events (title similarity plus time window).
7. **Marketing newsletters listing events** cause false positives. Gate extraction behind the classifier (only `personal` or `actionable` mail), not on all mail.
8. **Multiple events per email:** the schema must be an array.

**Recommended extraction schema (sketch) [E]:**

```
events: [{title, start_local, end_local | duration_min, tz_iana | "unknown", all_day,
          certainty: confirmed|tentative|proposal, recurrence_hint | null,
          location | null, evidence_quote, source_msg_id}]
```

The deterministic validator rejects any event that is in the past, has an end before its start, or has a missing date, and runs a `freeBusy` pre-check before proposing.

## 3. Scheduling assistants

- **Cal.com:** on 2026-04-15 (v6.4) the production codebase went private. The public repo was renamed `calcom/cal.diy` and **relicensed from AGPL-3.0 to MIT**, with enterprise features (SSO, org controls, workflows, insights) removed. The README recommends it for personal, non-production use. [V: GitHub API shows `calcom/cal.com` redirecting to `calcom/cal.diy`, MIT, 50.9k stars, last push 2026-11-13; context from https://cal.com/blog/cal-diy-open-source-to-closed-source and https://alternativeto.net/news/2026/4/cal-com-is-going-closed-source-with-a-major-shift-in-its-license-strategy/]
  - **Relevance to Kent:** only if he wants public booking links. It does nothing for agenda, conflicts or email-to-event, and it is a heavy stack (Next.js, Postgres). **Not relevant.**
- **Reclaim, Motion, Morgen, Sunsama, SkedPal:** closed, hosted SaaS. Vendor blogs report that Clockwise shut down on 2026-03-27 after a Salesforce acquisition [C, vendor-sourced]. **I found no open-source, self-hosted auto-scheduler** (one that places tasks and meetings on the calendar).
- **Open-source AI email or calendar agents:**
  - **Inbox Zero** (`elie222/inbox-zero`): **AGPL-3.0** [V, LICENSE file], 13.4k stars, last push 2026-12-18. Has AI rules, cold-email blocker, bulk unsubscribe, meeting briefs and Ollama support (`utils/llms/ollama-guidance.ts` exists). Needs Next.js, Node 24, Postgres and Redis. Its architecture is "LLM applies the rules you wrote in English", so it acts directly, which conflicts with Felix's "LLM classifies, code acts from an allowlist" rule. **Use as reference** (its prompt and rule patterns, and `pricing.generated.ts` cost tracking), not as a dependency.
  - **MCP servers** (`taylorwilsdon/google_workspace_mcp` MIT 3.7k stars; `nspady/google-calendar-mcp` MIT 1.2k; `GongRzhe/Gmail-MCP-Server`, last push 2025-08, stale): agent-driven tool surfaces. They are the wrong shape for allowlisted, timer-driven helpers.
- **Verdict for a single user who wants agenda, conflicts and proposed events:** nothing to adopt. The value is in deterministic glue around the Google API that Felix already has.

## 4. Practical EA architecture patterns and costs

### Pattern: tiered funnel (rules first, LLM last)

1. **Tier 0, Gmail server-side (free):** Gmail's category system labels (`CATEGORY_PROMOTIONS`, `CATEGORY_SOCIAL`, `CATEGORY_UPDATES`, `CATEGORY_FORUMS`, `CATEGORY_PERSONAL`) are readable through the API [V: https://developers.google.com/workspace/gmail/api/guides/labels]. Kent's own Gmail filters also apply. Google publishes **no accuracy figure** for categories (I found none). Treat them as a strong signal, not ground truth. Note that labels live on messages, and a thread's labels are the union across its messages [V].
2. **Tier 1, deterministic header rules (free):** `List-Unsubscribe`, `List-Id`, `Precedence: bulk`, sender and domain allow and deny lists, Gmail's `IMPORTANT` and `STARRED` labels, "Kent has replied in this thread". The promo-prune job needs no LLM. A query such as `category:promotions older_than:30d -is:starred -is:important -label:<keep>` plus a sender allowlist is enough. **[E]**
3. **Tier 2, LLM classification** on what is left, with a small fixed label set and schema output.
4. **Tier 3, LLM extraction** (tasks, events) only for messages that Tier 2 marked actionable or event-candidate.
5. **Digest:** one LLM call per day over the structured Tier 2 and 3 outputs, not over raw bodies.

Real-world corroboration (thin):

- A Rundown community post ("Let Gmail Do the Filtering", author Ran Shinar, Dec 1, year not shown) built a Gmail filter from six high-precision keywords, validated on a 500-email sample (126 flagged as important), so the assistant reads only one label. Lessons: intuitive keywords failed ("appointment"), "payment" over-matched, and programmatic filter creation was unavailable to that author. Cost savings were claimed but **not quantified**. [V that the post says this: https://app.therundown.ai/community/posts/328e7910-4f74-4c99-b646-63df9bc0235a]
- Tom Tunguz (2026-05-14) puts frontier-model AI email at **$22–130/month raw** (middle case $26), with smaller models **10–20x cheaper**, local inference at about $0 marginal, and rules plus model matching at **up to 100x cheaper**. His assumptions (emails/day, tokens) are not stated in the page text. [V: https://tomtunguz.com/cost-of-ai-email/]
- I found **no credible first-hand HN thread** with measured personal-assistant costs or maintenance war stories. That remains a gap. Most "experience" content is vendor marketing (NeatMail, Fyxer, Gmelius).

### Anthropic pricing as of 2026-12-18 [V: https://platform.claude.com/docs/en/about-claude/pricing]

| Model | Input | 5m cache write | Cache read | Output | Batch input / output |
|---|---|---|---|---|---|
| **Claude Haiku 5.5** (prompts ≤100k) | $0.10 | $0.125 | $0.01 | $0.50 | $0.05 / $0.25 |
| Claude Haiku 5.5 (prompts >100k) | $0.50 | $0.625 | $0.05 | $2.50 | $0.25 / $1.25 |
| Claude Haiku 4.5 | $1.00 | $1.25 | $0.10 | $5.00 | $0.50 / $2.50 |
| Claude Sonnet 5.5 (reference) | $2.00 | $2.50 | $0.10 | $10.00 | $1 / $5 |

All prices are USD per MTok. Other details that bear on the design:

- **Discounts stack:** cache multipliers stack with the Batch discount [V].
- **Minimum cacheable prefix:** 512 tokens on Haiku 5.5 but **4096 on Haiku 4.5**, so a 2k-token classifier prompt will **not** cache on 4.5. [V via Anthropic's claude-api skill reference, `shared/prompt-caching.md`]
- **Tokenizer:** Claude 4.7+ and newer models (so Haiku 5.5) produce about 30% more tokens for the same text than older models [V, pricing page FAQ].
- **Batches:** most complete within 1 hour, they expire at 24 hours, and results are kept 29 days. The feature is **not ZDR-eligible**. For batches, use the 1-hour cache TTL. [V: https://platform.claude.com/docs/en/build-with-claude/batch-processing]
- **Haiku 5.5 thinking:** adaptive thinking is on by default with default effort `medium`. `thinking: {type: "disabled"}` is accepted only at effort `high` or below. Assistant prefill returns a 400, and `budget_tokens` returns a 400. Thinking tokens bill as output. [V via the claude-api skill model table, cached 2026-11-03] **Action:** set `output_config.effort: "low"` or disable thinking for classification, and measure `usage.output_tokens`.
- **Repo observation [V, grep]:** `scripts/issue_queue/model.py` uses `claude-haiku-5-5`. `scripts/doc_audit/judgment/*` and `scripts/security/anthropic_verify/core.py` pin `claude-haiku-4-5*`. If the #1225 inference seam defaults to 4.5, it pays 10x.

### Monthly cost model, about 100–200 inbound emails/day [E]

Assumptions:

- 3,000–6,000 emails/month (4,500 midpoint).
- Classification prompt: about 2,000 tokens of stable system prompt plus schema (cacheable), about 2,000 tokens of variable email (headers plus truncated, quote-stripped body), and about 200 output tokens of JSON.
- Thinking is off or at low effort. If left at default `medium`, add 200–1,000 output tokens per call, up to **3x the output cost**.
- Extraction pass on about 5% of mail: about 3k in, 400 out.
- Daily digest: one call of about 10k in, 1.5k out.
- Calendar agenda and conflicts are deterministic, so $0 LLM.

**(a) LLM on every message**

| | Haiku 5.5, no cache | Haiku 5.5, cached prefix | Haiku 5.5, cached + Batch | Haiku 4.5 (prefix too short to cache) | Haiku 4.5 + Batch |
|---|---|---|---|---|---|
| Per email | $0.00050 | $0.00032 | ~$0.00017 | $0.0050 | $0.0025 |
| ×3,000 | $1.50 | $0.96 | $0.51 | $15.00 | $7.50 |
| ×4,500 | $2.25 | $1.44 | $0.77 | $22.50 | $11.25 |
| ×6,000 | $3.00 | $1.92 | $1.02 | $30.00 | $15.00 |
| + extraction and digest | +~$0.10 | +~$0.10 | +~$0.05 | +~$1.50 | +~$0.75 |

**Realistic range: Haiku 5.5 about $1–3.50/month; Haiku 4.5 about $8–32/month.** Leaving thinking at defaults could push Haiku 5.5 to about $3–8.

**(b) Gmail categories and header rules first, LLM for the rest**

Assume Tiers 0 and 1 settle 60–75% of mail (promotions, social, bulk or `List-Unsubscribe` mail, known senders) **[E]; measure Kent's real split in week 1.** The LLM then sees about 750–2,400 messages/month.

- Haiku 5.5 cached: **about $0.25–0.80/month** (+$0.10 for extraction and digest). Total **about $0.40–1.00**.
- Haiku 4.5: **about $4–12/month**. Total **about $5–14**.

**(c) Local model** (Framework Desktop / Ryzen AI Max+ 395)

- **Marginal token cost:** $0.
- **Throughput:** community benchmarks of Qwen3-30B-A3B (MoE, Q4) on Strix Halo report about **600–1,170 tok/s prompt processing** (pp512) and about **66–100 tok/s generation**, varying with backend (Vulkan or ROCm), quantization and flash-attention settings. [C: https://github.com/visorcraft/strix-halo-llm-perf, https://community.frame.work/t/amd-strix-halo-ryzen-ai-max-395-gpu-llm-performance-tests/72521; not reproduced] At about 4k in and 200 out, that is roughly 5–10 s per email, or **about 15–30 min of GPU time per day** for 150 emails. **[E]**
- **Electricity [E, unverified wattages]:** about 0.1 kW × 0.4 h/day is about 1.2 kWh/month for inference, plus idle draw for an always-on box. That idle draw dominates, at roughly 10–20 W × 730 h, about 7–15 kWh. Total **about $1.50–3.50/month at $0.15–0.20/kWh**. Hardware capital cost is excluded; it is the dominant cost unless the box exists for other reasons.
- **Model choice:** no rigorous email-specific benchmark exists. Secondary sources favour **Qwen3 (4B–14B; 30B-A3B MoE where speed allows)**, with Gemma as the comparison candidate. Larger models (about 27–32B) hold schema accuracy on nested schemas better. [C: https://bestllmfor.com/best/structured-data-extraction-json/ (methodology unverified), https://wingillis.github.io/posts/2025-02-17-email-categorization, https://huggingface.co/datasets/LemOneLabs/OMNIX_Benchmarks_Latest] Use schema-constrained decoding: Ollama `format` with a JSON schema, or llama.cpp grammar/`json_schema`.
- **Conclusion [E]:** at Haiku 5.5 prices, option (c) costs **about the same or more** than option (b) in electricity alone, before hardware and maintenance. Local is justified by **privacy** (email bodies never leave the house), independence from vendor pricing, or the box serving other workloads. It is not justified by cost.

### Maintenance-pain signals (from sources and the project's own history)

- OAuth token expiry and `invalid_grant`. The helper already has exit code 3 for auth failures, which is the main recurring breakage for Gmail and Calendar bots. **[E]**
- Prompt drift as mail patterns change. Mitigate with a small labelled regression set (about 100–200 of Kent's emails) run on any model or prompt change. This is also how to choose between Haiku and a local model. **[E]**
- Vendor dependency churn: Cal.com relicensing, Clockwise shutting down, and gcalcli's maintenance slowdown, all within 2026. This argues for a thin dependency surface (the Google client plus icalendar). **[V/C as cited above]**

## 5. Build or adopt

| Capability | Recommendation | Dependencies | Notes |
|---|---|---|---|
| **Daily agenda** | **Build** (thin) on the existing `calendar_helper.py` | google-api-python-client (have it) | `events.list(singleEvents, orderBy=startTime)` over all of Kent's calendars. Paginate. Render deterministically. No LLM; an optional one-line LLM "summary" is not worth the variance. |
| **Conflict detection** | **Build** deterministic rules plus a tested interval sweep | none new | Encode the declined, transparent, cancelled, workingLocation, all-day and tentative policy (§1). Use `freeBusy.query` only as a pre-check for proposed slots. Borrow edge cases from `nspady/google-calendar-mcp`. |
| **Email to event (invites)** | **Adopt Google's behaviour** | none | Rely on "Add invitations to my calendar". Felix surfaces `needsAction` invites in the agenda; it does not re-extract them. |
| **Email to event (.ics / text/calendar)** | **Adopt a library** | `icalendar` (BSD-2); optionally `recurring-ical-events` (LGPL) | Deterministic parse. Dedupe on UID and SEQUENCE. A CANCEL flags the existing event. |
| **Email to event (free text)** | **Build** an LLM extraction step behind the seam, with a deterministic validator and Kent's approval | the existing inference seam | Run only on mail Tier 2 marked event-candidate. Use the array schema with certainty and evidence. Dedupe against `fromGmail`/`default` events and run the freeBusy pre-check before proposing. |
| **Promo prune (30 days)** | **Build**: a Gmail query plus allowlist, no LLM | gmail helper (have it) | Never trash starred, important or allowlisted mail, or threads with Kent's replies. Move to Trash (Gmail empties Trash after 30 days), which gives a second undo window. |
| **Classifier model** | **Haiku 5.5** behind the seam, at low effort or with thinking off; evaluate a local Qwen3 against the same labelled set | — | Fix any `claude-haiku-4-5` defaults in new code paths. Measure before choosing local. |
| **Full EA apps** (Inbox Zero, Cal.diy, MCP servers, `gwscli`) | **Do not adopt** | — | They clash with the "LLM classifies, code acts" design and add heavy stacks. Use them as references only. |

## Gaps and things I could not verify

- Gmail category accuracy (no public data).
- Any email-specific benchmark for event and time-zone extraction.
- The detailed recurring-ical-events API and limitations (only the docs landing page was fetched).
- Strix Halo power draw and Framework Desktop price.
- First-hand HN or forum maintenance reports.
- Whether `freeBusy` treats tentative or declined events as busy (the docs are silent; probe it live with a test event).
- Clockwise's shutdown date comes from vendor blogs only.
