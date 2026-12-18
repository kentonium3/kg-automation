---
id: research-1246-mail-calendar-options
doc_type: research
title: "#1246 — practical options for Felix's mail and calendar administration"
status: draft
level: 1
owners: [kent]
last_validated: 2026-12-18
version: 0.1
---

# Felix mail and calendar administration: build, adopt or borrow?

**Issue:** kentonium3/kg-automation#1246. **Researched:** 2026-12-18 in three
parallel passes (researcher-robbie on Claude Opus 5.5), with the load-bearing claims
re-checked against the primary pages by a separate fetch pass the same day. The raw
findings are the appendices: [A, mail tools](<./mail-tools.md>),
[B, integration and security](<./integration-security.md>) and
[C, calendar and cost](<./calendar-patterns.md>).

**Decisions are Kent's, after 2027-01-04.** This document recommends; it does not commit.

## The short answer

1. **No open-source product should replace Felix's own helpers.**
   - The one mature AI inbox manager, Inbox Zero (AGPL-3.0 plus extra terms, 13k stars, very active), is a whole application: Next.js, Postgres, Redis and Pub/Sub.
   - Its rule engine lets the model choose actions, including forward and draft. That breaks Felix's central safety rule: the model only classifies, and plain code acts from an allowlist.
   - Use it, and two small projects that share Felix's design, as **references to borrow from**.
2. **Most of your list needs no AI at all.** Gmail's own categories, mail headers and sender lists settle promotions, vendor folders, 30-day retention, watch lists and newsletter detection deterministically. The model is needed only to read meaning: what is being asked of you, what an offer or invoice says, and the time and date of a session.
3. **Cost is not a deciding factor.** On Claude Haiku 5.5 (the model the mission 1 seam already uses), 100–200 emails a day costs roughly **$0.40–1.00 a month** if rules go first, and about $1–3.50 if every message goes to the model. Haiku 4.5 would cost ten times as much. A local model is justified by privacy, not price.
4. **Two new Google facts change the plan, and both need your decision before mail work starts:**
   - **A new API rule.** From **2027-02-01**, Google's *Workspace AI Tools Addendum* requires tools that are, or are driven by, AI agents to reach Workspace data through Google's own MCP servers or CLI. See the next section.
   - **A new OAuth option.** Google's **Personal mode** gives a single-user OAuth client with no app verification and no unverified-app warning. It may end the 7-day token problem; this is not yet confirmed.
5. **gog should be retired completely.** Its own README now says it "cannot be maintained" for agent use under Google's new rules.

## Verified facts behind the recommendations

| Claim | Status (2026-12-18) | Source |
|---|---|---|
| Google *Workspace AI Tools Addendum*, last modified 2026-11-24: "The GWS Access Tool must use a Google MCP where the GWS Access Tool is or is driven by an AI Agent" | Confirmed | [addendum](https://workspace.google.com/terms/ai-tools/) |
| Takes effect **2027-02-01**; agents that "call Google Workspace REST APIs directly instead of MCP are limited to Standard Tier quotas"; "Internal agentic use cases aren't required to use MCP" | Confirmed (on the quota page, not the addendum) | [quota tiers](https://developers.google.com/workspace/guides/quota-usage-tiers) |
| The addendum defines AI agents as systems "that perform actions or tasks on your behalf in a supervised or autonomous manner". It says nothing about consumer @gmail.com accounts | Confirmed; consumer coverage **not stated** | addendum |
| Google's Gmail MCP server is GA; its `/mcp/v1self` endpoint has **no send, reply or forward tools** (it does have draft tools) | Confirmed | [Gmail MCP reference](https://developers.google.com/workspace/gmail/api/reference/mcp.md.txt), [configure](https://developers.google.com/workspace/guides/configure-mcp-servers) |
| Standard tier is free: 5,000 requests per day, per project, per product; "never produces a charge" | Confirmed | quota tiers |
| Personal mode: "restricted exclusively to the creator's Google Account, do not require verification, and do not display the 'unverified app' warning screen" | Confirmed | [Google Cloud help](https://support.google.com/cloud/answer/13464323) |
| Personal mode also removes the 7-day refresh-token expiry of Testing status | **Not confirmed** (third-party claim only) | — |
| `gmail.modify`, the scope mission 1 uses, permits **sending**: "Read, compose, and send emails" | Confirmed | [Gmail scopes](https://developers.google.com/workspace/gmail/api/auth/scopes) |
| A narrower `gmail.modify.restricted` scope exists | Exists, but documented for administrators using domain-wide delegation, so probably **not available** to a personal account | [batchModify](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/batchModify) |
| Haiku 5.5 costs $0.10 in / $0.50 out per million tokens; Haiku 4.5 costs $1 / $5; Batch API is 50% off | Confirmed | [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing) |

## Your requirements, mapped (Kent, 2026-12-18)

"Deterministic" means plain code with no model call. "Model" means a call through the
inference seam with schema-checked output. Every mail action remains deterministic code.

| # | Need | How it would work | Model? | Verdict |
|---|---|---|---|---|
| 1 | **Promotions into per-vendor folders; keep 30 days per vendor** | Select promotional mail from Gmail's `CATEGORY_PROMOTIONS` label plus bulk-mail headers (`List-Unsubscribe`, `List-Id`). Derive the vendor from the sender's domain and apply the label `Promotions/<Vendor>`, creating it the first time. Each day, move to Trash `label:Promotions/<Vendor> older_than:30d`, except starred mail and a keep-list. Trash stays recoverable for another 30 days. | No | **Build**, small. Optionally manage fixed sender-to-label rules as code with **gmailctl** (MIT, active), so labelling happens in Gmail as mail arrives. |
| 2 | **Vendor watch list: tell me what is offered** | Plain sender match against a watch-list file, then one model call per matched email to extract the offer (what, discount, expiry) into the digest. | Yes, small | **Build** |
| 3 | **Newsletters: digest with links to the full articles, and tell me it exists** | Detect newsletters from headers and a sender list. Article links come from the email's own HTML links (**deterministic**, never model-written), shown with their domain. The model writes a one-line summary per item. | Yes, for summaries | **Build.** **Decision needed** on delivery; see D3. |
| 4 | **Anything asking something of me or needing action** | Model classification on mail the rules did not settle, then a Vikunja task with a link to the Gmail thread, plus a mention in the digest. | Yes | **Build.** This is Felix's core value; no library exists. Borrow prompt patterns from Inbox Zero's Reply Zero and mmornati/ai-email-assistant. |
| 5 | **Billing notices to a billing agent; invoices also mean "you need to pay"** | Detect billing mail (sender list plus model), extract vendor, amount, due date and invoice-or-receipt, and hand a typed record to the billing helper (to be defined). For an invoice, add a "pay by" item to Vikunja and the digest. | Yes | **Build**, as its own mission once the billing agent is defined. **Safety:** invoice email is the commonest phishing lure, so Felix must never pass on a payment link from the email. It names the vendor and points you to the vendor's known site or your usual payment method. |
| 6 | **Schedule notices (bookings, confirmations, moves, cancellations; Fitness Together is one example) to the calendaring agent** | If the email has a calendar attachment, parse it with **icalendar** (no model). Otherwise the model extracts the event, and plain code validates it: date anchored to the email's own date, a time zone, end after start, not in the past. Check for duplicates and conflicts against the calendar, then hand it to the calendar helper. A cancellation or move updates the existing event; it never creates a new one. | Only for plain-text notices | **Build** (mission 3). **Decision needed** on whether events are added automatically or proposed; see D4. |
| 7 | **Org watch list: tell me when they write** | Plain sender or domain match, then a digest entry or an immediate alert. Optionally a model summary. | Optional | **Build**, small |
| — | **Unsubscribing** (not on your list, but every tool offers it) | Gmail's own *Manage subscriptions* page already does it with one click per sender. Automating it would mean Felix sending requests to addresses chosen by the sender, and a mailto unsubscribe *is* sending. | — | **Don't automate.** Felix can list candidate senders in the digest. |

**What gets borrowed:**
- From **Inbox Zero**: the prompt-hardening and digest patterns.
- From **mmornati/ai-email-assistant**: rules first, a cheap model next, a stronger model only when unsure, then a task linked to the thread.
- From **brosequist/gmail-cleanup-agent**: a keep-list the model cannot override, checked before any trash action.

## Integration layer

**Keep the native helper.** Every alternative surveyed (n8n, LangChain toolkits,
community MCP servers, Claude's own Gmail connector, the Messages API MCP connector)
hands tool choice to the model, adds a service to run, or both. Claude's Gmail and
Calendar connectors are also interactive only (claude.ai and Desktop), with no
documented unattended use.

**Make the Google connection swappable** behind the helper's existing interface
(list, get, label, trash). Today it uses the REST API. A second backend would be
plain Python acting as a client of Google's Gmail MCP server at `/mcp/v1self`. That
has two advantages:
- it literally satisfies "must use a Google MCP";
- Google itself enforces "no send" there, which no Gmail OAuth scope can do.

The model still never touches tools. Calendar can follow the same pattern.

## Decisions for Kent

**D1. Google's AI-tools rule (needed before 2027-02-01).**
- **A. (lean)** Treat Felix as AI-driven and move routine Gmail and Calendar access to Google's MCP endpoints, keeping deterministic Python as the client. This carries the lowest contractual risk, and Google then enforces no-send. A one-off backlog purge you run by hand, with no model involved, can still use REST.
- **B.** Keep REST, on the argument that plain code makes every call. Google's enforcement is a quota cap that Felix's volume would never hit, so the risk is contractual, not technical. The addendum's wording ("driven by an AI Agent") makes this a weak reading.
- Unknown either way: whether the addendum binds consumer @gmail.com accounts at all. Google's pages do not say.

**D2. OAuth setup.** Recreate the Google client in **Personal mode**, consent once, and confirm live that the token still refreshes on day 8 or later. If it does not, fall back to an External app set to "In production" while unverified (personal use). This changes mission 1's provisioning steps, so **do not provision mission 1 credentials until D1 and D2 are decided**. Either way, the existing credential health check should alarm on an `invalid_grant` refusal.

**D3. Digest delivery.** You asked for a "digest email", but the 2026-12-13 rules say Felix never sends.
- **A.** Deliver through Felix's existing channel (WhatsApp or ntfy), with the full digest as a note or page.
- **B.** Allow one narrow exception: a message to yourself only, with a fixed recipient enforced in code. Note this also requires a send-capable path, which D1-A otherwise rules out.
- **C.** Insert the digest into your own inbox as a message *from Felix to you* using Gmail's `messages.insert`. It appears in your inbox without being sent through mail servers. Whether this method is available on the MCP endpoint needs checking.

**D4. Schedule notices: add automatically or propose?**
- **A.** Add automatically for a sender allowlist (Fitness Together and similar), and propose for approval for everything else.
- **B.** Always propose.

Your description suggests A. The validator and duplicate check run in both cases.

**D5. Billing agent scope.** Where billed amounts are recorded (a ledger file, a Vikunja project, a spreadsheet) and what counts as "notify me to pay". This is best specified as its own mission after mission 2.

**D6. Model settings (no decision needed, recorded for the spec).** The seam already uses Haiku 5.5. It does not yet set a reasoning-effort level. Per Anthropic's model reference, Haiku 5.5 thinks by default and bills that thinking as output tokens. Mission 2 should set low effort (or turn thinking off) for classification, and check `usage.output_tokens` on the smoke call. The Batch API saves about $0.50 a month here but is not zero-data-retention eligible, so don't use it for mail.

## Effect on the planned missions

- **Mission 1 (#1225, shipped):** unchanged code. Before provisioning: D1, D2, and an added Personal-mode setup. If D1-A, add the MCP backend behind the helper interface.
- **Mission 2 (triage, #121/#122):** re-specify around requirements 1–4 and 7 above, and the digest decision (D3). Use a rules-first funnel: Gmail categories and headers, then sender lists, then the model. Before choosing thresholds, measure the real split on your mail in week one.
- **Mission 3 (calendar):** requirement 6, plus agenda and conflicts.
  - Agenda and conflict checks are deterministic code on the existing calendar helper: Google expands recurring events server-side, and the conflict rules (ignore declined, free, cancelled; treat tentative as soft) are ~150 lines with tests.
  - Real calendar invites are already added by Google Calendar's own setting; Felix only reminds you to respond.
- **New mission: billing (D5).**
- **Retire gog** (#680, #704): finish disabling it and revoke its Google grant.

## Safety controls carried into every mission

1. The classifier has no tools and no network access, and returns only schema-checked JSON.
2. The trash decision (promotion, older than 30 days, not kept) is computed in code from message metadata, never taken from the model.
3. A test fails the build if any send, draft or forward call or the `gmail.send` scope appears in Felix's mail code path.
4. Hidden HTML text is stripped before classification, and the email quotes and signatures are trimmed (fewer tokens, smaller attack surface).
5. Links, phone numbers and payment details in digests are never model-written. Payment links from billing mail are never passed on.
6. Each run has a cap on trash actions and alarms above it.
7. These controls follow the published "lethal trifecta" guidance and the action-selector and dual-LLM patterns. Real incidents in 2025–26, such as EchoLeak and hidden-text injection into Gmail summaries, show why.

## Open questions to settle by live test

- Personal-mode token lifetime (day-8 refresh).
- Whether Gmail still assigns category labels when inbox tabs are turned off on your account.
- Whether `messages.insert` (D3-C) is available on the MCP endpoint, or only on REST.
- How free/busy treats tentative and declined events.
