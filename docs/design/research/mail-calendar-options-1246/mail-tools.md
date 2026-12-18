---
id: research-1246-mail-tools
doc_type: research
title: "#1246 Appendix A: open-source mail tools and AI email assistants"
status: draft
level: 2
owners: [kent]
last_validated: 2026-12-18
version: 0.1
---

> Raw findings from one research pass for #1246, kept as evidence. The synthesis and recommendations are in [README.md](<./README.md>); where the two differ, the README (which re-checked the key claims) wins.

# Open-source mail-processing tools and AI email assistants: survey for Felix

Researched 2026-12-18 by researcher-robbie (Claude Opus 5.5). Read-only desk research. GitHub figures come from `gh api` on 2026-12-18. Vendor docs were fetched the same day. Anything not checked against a primary source is marked **UNVERIFIED**.

## Summary

1. **No open-source tool replaces the Python helper Felix already has.** The only mature open-source AI inbox manager is **Inbox Zero** (13.4k stars, commits daily). It is a full Next.js/Postgres/Redis product with its own rule engine. Felix would have to run a second application, not call a library. Its license is AGPL-3.0 plus custom terms.
2. **Zero (Mail-0)** is an email client, not a triage engine, and activity has slowed (12 commits since June 2026). Every other AI triage repository found has fewer than about 150 stars and is effectively one person's project. Borrow ideas from them, not code.
3. **Deterministic tools already cover most of the mission at zero LLM cost.** Gmail's own `CATEGORY_PROMOTIONS` label plus an `older_than:30d` query handles promo pruning. Gmail server-side filters, managed as code with **gmailctl** (2.2k stars, MIT, active), handle sender and list labelling. Gmail's built-in Manage subscriptions page (launched July 2025) handles unsubscribing.
4. **The model is only needed for "is this actionable, and what is the task?" and for digest prose.** Every surveyed tool that does actionable-item extraction is either a product feature or a toy. No library for it exists.
5. **Security finding (verified on the API reference pages): `gmail.modify` lets the token SEND mail.** Felix's "never sends" rule is enforced only by code today. Google's reference pages for `messages.modify` and `batchModify` now list a scope, `gmail.modify.restricted`, that `messages.send` does not accept. It is missing from the scopes table and its behaviour is **UNVERIFIED**. A live probe is worth doing.
6. **Cost:** Haiku 4.5 costs about $0.0012 per message for classification, and Haiku 5.5 about $0.00012 (both assume about 800 input and 80 output tokens). At 100 messages a day with a deterministic pre-filter, that is cents per month. Cost does not decide the architecture.
7. **Recommendation: build** the classification and actionable-item-to-task loop, which is what Felix already has. **Adopt** Gmail categories, Gmail filters through gmailctl, and Gmail's Manage subscriptions. **Borrow** Inbox Zero's prompt-hardening, cold-email and digest patterns, and the rules-first cost cascade from mmornati/ai-email-assistant.

## Comparison table

Stars, last commit and license are from `gh api` on 2026-12-18. Contributor counts are approximate (paginated count with `anon=1`).

| Tool | Kind | Stars | Last commit / release | License | Contributors | LLM? | Headless / library? | No-send possible? |
|---|---|---|---|---|---|---|---|---|
| [elie222/inbox-zero](https://github.com/elie222/inbox-zero) | AI assistant app (TS, Next.js) | 13,404 | 2026-12-18 / desktop-v0.1.32 2026-12-02 | AGPL-3.0 + custom terms | ~100 | Yes; Anthropic, Ollama and OpenAI-compatible endpoints supported | No library. REST API (rules, stats, unsubscribe), npm CLI, MCP server | Yes, by configuration: `NEXT_PUBLIC_EMAIL_SEND_ENABLED=false`, auto-draft off |
| [Mail-0/Zero](https://github.com/Mail-0/Zero) | AI email client | 10,929 | 2026-11-15 / v0.1 2025-07-18 | MIT | ~130 | Yes (agent features) | No; it is a client app on Cloudflare Workers and Durable Objects | Not designed for it |
| [mbrt/gmailctl](https://github.com/mbrt/gmailctl) | Gmail filters as code (Go) | 2,221 | 2026-12-13 / v0.13.0 2026-09-28 | MIT | ~40 | No | Yes: CLI with diff, test and apply | N/A (settings scope only) |
| [pimalaya/himalaya](https://github.com/pimalaya/himalaya) | Mail CLI (Rust), JSON output | 7,884 | 2026-11-28 / v3.0.0 2026-11-26 | Apache-2.0 | ~72 | No | Yes: CLI with JSON output and Gmail API backend | Read and label work without send config |
| [lefcha/imapfilter](https://github.com/lefcha/imapfilter) | IMAP filtering in Lua | 946 | v2.8.7 2026-11-16 | MIT | ~7 | No | Yes | Yes (IMAP only) |
| [gauteh/lieer](https://github.com/gauteh/lieer) + [notmuch](https://notmuchmail.org) + [afew](https://github.com/afewmail/afew) | Local maildir with tag sync | 664 / — / 342 | 2026-12-05 / afew 4.0.0 2026-07-16 | GPL-family / ISC | ~49 / ~76 | No (afew is rule-based) | Yes | Yes |
| [jeremyephron/simplegmail](https://github.com/jeremyephron/simplegmail) | Python Gmail wrapper | 411 | v5.0.0 2026-08-17 | MIT | ~9 | No | Library | Requests `gmail.modify` (which can send) |
| [asweigart/ezgmail](https://github.com/asweigart/ezgmail) | Python Gmail wrapper | 275 | 2024-12-03 | GPL-3.0 | ~7 | No | Library | Stale; send-oriented |
| [ikvk/imap_tools](https://github.com/ikvk/imap_tools) | Python IMAP library | 853 | v1.17.2 2026-12-09 | Apache-2.0 | ~18 | No | Library | Yes |
| [mailgun/talon](https://github.com/mailgun/talon) | Quote and signature stripping | 1,352 | pushed 2026-10-15 | Apache-2.0 | — | No (ML signature model) | Library | N/A |
| [googleworkspace/cli](https://github.com/googleworkspace/cli) (`gws`) | Community Workspace CLI | 32,821 | 2026-12-15 / v0.22.5 2026-03-31 | Apache-2.0 | ~45 | No | CLI | Uses whatever scopes you grant |
| Google `gwscli` ([docs](https://developers.google.com/workspace/guides/workspace-cli)) | **Official** Workspace CLI (new) | n/a | not stated | not stated | — | No | CLI; Gmail labels, filters, trash | Has send; scope-dependent |
| [steipete/gogcli](https://github.com/steipete/gogcli) ("gog") | Google CLI used by OpenClaw | 8,669 | 2026-12-18 / v0.49.0 2026-12-09 | MIT | ~165 | No | CLI | Scope-dependent |
| [Lakshay1509/NeatMail](https://github.com/Lakshay1509/NeatMail) | AI "promise tracker" SaaS, self-hostable | 147 | 2026-12-10 | NOASSERTION | ~2 | OpenAI | App | Drafts follow-ups |
| [mmornati/ai-email-assistant](https://github.com/mmornati/ai-email-assistant) | Rules first, then a small model, then Google Tasks | 1 | 2026-12-05 | MIT | 1 | Claude Code / Copilot CLI as classifier | Scripts | Triage only |
| [aziruhq/aziru](https://github.com/aziruhq/aziru) | AI triage app, read-only stance | 10 | 2026-10-06 | AGPL-3.0 | — | Ollama and others | App (Node, Postgres, Redis) | Claims never sends |
| [brosequist/gmail-cleanup-agent](https://github.com/brosequist/gmail-cleanup-agent) | Backlog keep-or-trash classifier | 0 | 2026-10-10 | MIT | 1 | Ollama, Haiku and others | Script | Yes |

## Per-tool notes

### 1. Open-source AI email assistants

**Inbox Zero (elie222/inbox-zero)**: the only serious candidate.
- **Features** ([README](https://github.com/elie222/inbox-zero), [docs/essentials](https://github.com/elie222/inbox-zero/tree/main/docs/essentials)): plain-English rules that the AI matches. Rule actions are Label, Archive, Draft reply, Forward, Mark read, Mark spam, Call webhook and Delayed actions (1 minute to 90 days). It also has a bulk unsubscriber, bulk archiver, "deep clean", cold-email blocker, Reply Zero (to-reply tracking), digest, analytics, calendar integration, a meeting recorder, and Slack and Telegram channels. The scope has grown into a whole Superhuman/Fyxer competitor.
- **Architecture:** Next.js app plus PostgreSQL, Redis (HTTP Redis and BullMQ), and Google Pub/Sub push notifications for real-time mail. Self-hosting uses `npx @inbox-zero/cli setup` with Docker and Node 24+ ([self-hosting](https://docs.getinboxzero.com/hosting/quick-start)). It needs your own Google OAuth client in an External app in Testing mode, which shows an unverified-app warning ([google-oauth.mdx](https://github.com/elie222/inbox-zero/blob/main/docs/hosting/google-oauth.mdx)).
- **OAuth scopes:** core scopes are `gmail.modify` and `gmail.settings.basic`. Contacts, Calendar and Drive scopes are optional.
- **LLM providers** (verified in [apps/web/.env.example](https://github.com/elie222/inbox-zero/blob/main/apps/web/.env.example) and [llm-setup.mdx](https://github.com/elie222/inbox-zero/blob/main/docs/hosting/llm-setup.mdx)): Anthropic, OpenAI, Azure, Azure Foundry, Gemini, Vertex, Bedrock, OpenRouter, AI Gateway, **Ollama**, and **OpenAI-compatible** endpoints (LM Studio, vLLM, LiteLLM). Models are set per tier: `DEFAULT_LLMS`, `ECONOMY_LLMS`, `NANO_LLMS`, `CHAT_LLMS` and `DRAFT_LLMS`. The example config also points to an optional "decision model" from a third party (`typesafe/jev-*`) for rule matching and cold-email detection.
- **Headless use:** there is no embeddable library. Three outside interfaces exist:
  - REST API with scoped keys: `RULES_READ/WRITE`, `STATS_READ`, `SENDERS_UNSUBSCRIBE` ([api intro](https://github.com/elie222/inbox-zero/blob/main/docs/api-reference/introduction.mdx)). It must be switched on with `NEXT_PUBLIC_EXTERNAL_API_ENABLED=true`.
  - npm CLI `@inbox-zero/api`.
  - MCP server, off by default.
  
  Classification itself only runs inside the app's own pipeline.
- **No-send mode:** `NEXT_PUBLIC_EMAIL_SEND_ENABLED=false` removes sending from MCP and, per the docs, rules should have auto-drafting turned off ([mcp.mdx](https://github.com/elie222/inbox-zero/blob/main/docs/api-reference/mcp.mdx)). **UNVERIFIED:** whether that flag hard-blocks every send path in the rule engine (forward, reply), or only the MCP and UI paths.
- **Digest:** in the hosted product, the digest is labelled "Plus plan or higher" ([email-digest.mdx](https://github.com/elie222/inbox-zero/blob/main/docs/essentials/email-digest.mdx)). It is delivered by email, Slack, Teams or Telegram. **UNVERIFIED:** whether a self-hosted instance gates it, and whether email delivery goes through the user's Gmail or a transactional provider.
- **Webhook to Vikunja:** "Call webhook" POSTs JSON (thread and message ids, subject, from) with a 1 s timeout and no retries ([call-webhook.mdx](https://github.com/elie222/inbox-zero/blob/main/docs/essentials/call-webhook.mdx)). It **blocks private and Tailscale (100.64/10) addresses** unless `WEBHOOK_ALLOW_PRIVATE_IPS=true` ([env.ts](https://github.com/elie222/inbox-zero/blob/main/apps/web/env.ts)). The payload carries no extracted task text, so creating a Vikunja task would still need Felix-side code.
- **Prompt injection:** there is an explicit hardening layer, [`utils/ai/security.ts`](https://github.com/elie222/inbox-zero/blob/main/apps/web/utils/ai/security.ts). It wraps untrusted content with "treat as evidence, not instructions" text at none, compact or full levels, and has security eval tests (`__tests__/eval/prompt-security-core-paths.test.ts`). These are prompt-level mitigations only. The real protection is the action allowlist, which in Inbox Zero includes Forward and Draft.
- **License:** AGPL-3.0 with added terms. There is a commercial-monetisation restriction, and organisations with 5 or more business users need an enterprise license. Personal use is exempt ([LICENSE](https://github.com/elie222/inbox-zero/blob/main/LICENSE)). Note that custom terms on top of AGPL make it not OSI-open-source in the strict sense.
- **Health:** very active. 75 commits in December 2026 alone, daily commits, about 100 contributors, and a funded company behind it (Inbox Zero Inc.).
- **Fit for Felix:** poor as an adoption target. It duplicates Felix's own seam, store and action layer. It adds two stateful services and a Node 24 app to office2. Its rule engine lets the LLM choose actions, which breaks the rule that the model only classifies. Excellent as a **reference implementation** to borrow from.

**Zero / 0.email (Mail-0/Zero)**: an open-source Gmail-alternative *client* with AI agents ([README](https://github.com/Mail-0/Zero)). It runs on Next.js and Postgres and syncs mail into Cloudflare Durable Objects and R2. Its last release is v0.1 (July 2025). Twelve commits since June 2026, several titled "stuff", the latest on 2026-11-15. The recent "Keiki" assistant work adds Face ID approval for write tools. It offers no triage library and no no-send mode. **Not relevant** to a headless, timer-driven assistant.

**Long tail (2026 projects found by GitHub search).** All have fewer than about 150 stars and one or two authors, so treat them as design notes, not dependencies:
- **NeatMail.** Tracks "promises" (commitments made to or by you) and files them under a Follow-up label. This is the closest conceptual match to "actionable item to task". It is a SaaS company with a self-host option, OpenAI-based, and its license is not asserted.
- **mmornati/ai-email-assistant.** Its architecture is almost identical to Felix's intended design: Gmail rules first, a same-day cache, a small model only for human mail the rules cannot place, escalation to a stronger model when the small one is unsure, then a Google Task with a thread link. Completing the task tidies the thread, and empty runs cost $0 ([README](https://github.com/mmornati/ai-email-assistant)). One star. **Worth reading its `docs/costs.md` and `how-it-works.md` for patterns.**
- **aziru.** Takes a read-only stance ("never sends or mutates mail"), uses Ollama qwen3 with embeddings for sorting, and runs on Node, Postgres and Redis.
- **brosequist/gmail-cleanup-agent.** A backlog keep-or-trash tool with an LLM-proof sender whitelist, dry-run by default, and reliance on the 30-day trash for reversibility. The author reports roughly $130 to run 313k emails through Haiku 4.5, about $0.0004 per email using only sender, subject and snippet. That is the author's claim.
- **n8n templates** (for example [n8n workflow 13463](https://n8n.io/workflows/13463)). Ollama labelling workflows. Only useful if Kent wanted to run n8n, which would be another service.

### 2. Rule-based and classic tools (zero LLM cost)

**Gmail's built-in categorisation.** `CATEGORY_PERSONAL`, `CATEGORY_SOCIAL`, `CATEGORY_PROMOTIONS`, `CATEGORY_UPDATES` and `CATEGORY_FORUMS` are system labels that the API can read and apply ([labels guide](https://developers.google.com/workspace/gmail/api/guides/labels)).
- `messages.list` with `q="category:promotions older_than:30d"` followed by trashing returns exactly the promo-pruning set, with no model involved.
- **UNVERIFIED:** whether Gmail still assigns CATEGORY_* labels when the inbox tabs are turned off in the UI. Check on Kent's account before relying on it.

**Gmail filters API** (`users.settings.filters`, [guide](https://developers.google.com/workspace/gmail/api/guides/filter_settings)).
- Criteria: from, to, subject, query and negatedQuery (full Gmail search syntax), hasAttachment, and size.
- Actions: add or remove labels (including TRASH, IMPORTANT, STARRED, archive and mark-read) and forward.
- Only one user label per filter in the raw API. Requires `gmail.settings.basic`.
- Filters run server-side, instantly, on *incoming* mail. Retroactive application is a web-UI checkbox, not an API action. **UNVERIFIED** in Google's docs; it is gmailctl's documented behaviour.
- Per the gmailctl README, there is a 1,500-character limit per filter.

**gmailctl (mbrt/gmailctl).** Declarative Jsonnet config for Gmail filters and labels, with `diff`, `test` (unit tests for filters) and `apply`. It works around the one-label limit by expanding rules into several filters, and it can force a category such as `category: 'promotions'` ([README](https://github.com/mbrt/gmailctl)). Go binary, MIT, last release v0.13.0 on 2026-09-28, commits on 2026-12-13, 2.2k stars, about 40 contributors.
- **This is the zero-cost, zero-latency labelling layer** for anything that can be decided from sender, list-id or subject.
- It fits Felix's discipline well: version-controlled config plus a CI-testable `gmailctl test`.
- It needs the `gmail.settings.basic` and `gmail.labels` scopes on its own OAuth token, separate from the helper's.

**Google Apps Script** (GmailApp on a time trigger). Free and runs inside Google. Consumer quotas ([quotas](https://developers.google.com/apps-script/guides/services/quotas)):

| Quota | Consumer limit |
|---|---|
| Email read/write (not sending) | 20,000 per day |
| Runtime per execution | 6 minutes |
| Total trigger runtime | 90 minutes per day |
| Triggers per user per script | 20 |
| URL Fetch calls | 20,000 per day |

  It could handle promo pruning and labelling with no office2 code at all. Downsides:
  - Code lives outside the repo and CI unless clasp is used.
  - It is a second runtime to monitor.
  - Calling Vikunja would need a public endpoint, because Vikunja is reachable only over Tailscale.
  
  It is not a good fit with Felix's observability rules.

**imapfilter.** Lua-scripted IMAP filtering, still maintained: v2.8.7 on 2026-11-16 fixed buffer overflows on malicious server responses ([NEWS](https://github.com/lefcha/imapfilter/blob/master/NEWS)), and it has an OAuth2 example. Gmail over IMAP means app passwords or XOAUTH2, and Gmail labels map awkwardly onto IMAP folders. It offers nothing the Gmail API helper does not already do better.

**Sieve.** Gmail does not support Sieve or ManageSieve. himalaya exposes ManageSieve for *other* providers. Not applicable.

**notmuch + lieer + afew.** lieer syncs Gmail into a local maildir and maps labels to notmuch tags both ways. By default it ignores CATEGORY_* labels ([lieer README](https://github.com/gauteh/lieer)). afew runs rule-based tagging (spam, lists, killed threads, sent mail) in notmuch's post-new hook. It is powerful and battle-tested, but it means keeping a **full local copy of the mailbox** on office2. That is a new data-at-rest liability and an operational surface, and it buys nothing here because the Gmail API gives search and labels server-side.

**himalaya (pimalaya/himalaya v3.0.0, 2026-11-26).** Rust mail CLI. v3 puts the Gmail API first, and every command has JSON output with a published JSON schema, "for scripts, frontends and agents" ([README](https://github.com/pimalaya/himalaya)). It is useful for ad-hoc inspection by a human or agent. Felix does not need it, because its Python helper already does this.

**Workspace CLIs.**
- `gws` (community, 32.8k stars) is now pointing users to Google's **official `gwscli`**. The official CLI supports consumer Gmail in "personal mode", covers labels, filters and trash, and is explicitly "built for AI agents" ([Google docs](https://developers.google.com/workspace/guides/workspace-cli)). Its license and release date are not stated, and Google warns its interfaces may change.
- `gogcli` ("gog", 8.7k stars, v0.49.0 on 2026-12-09) is the tool Kent experimented with, and it is very active.
- **Change since Kent's gog experiment:** Google now ships an official agent-oriented CLI.
- For Felix's deterministic Python helpers, a CLI is a subprocess layer that adds nothing over the API client, and it tends to come with broad scopes and send capability.

**Unsubscribe.**
- *Gmail's own Manage subscriptions* page launched July 2025 on web, Android and iOS for personal accounts. Gmail sends the unsubscribe request for you and shows how often each sender has mailed you ([Workspace Updates](https://workspaceupdates.googleblog.com/2025/07/manage-email-subscriptions-in-gmail.html), [Google blog](https://blog.google/products/gmail/new-manage-subscriptions-unsubscribe/)). There is no API for it; it is a human-in-the-loop UI.
- *RFC 8058 one-click unsubscribe* ([RFC](https://www.rfc-editor.org/rfc/rfc8058.html)): POST `List-Unsubscribe=One-Click` to the HTTPS URI. The message needs a valid DKIM signature covering both headers, and the request must carry no cookies or auth. The receiver **"must not send the POST without user consent"**, and a hostile sender can point the URI anywhere. An automated agent unsubscribing is therefore a deliberate SSRF-style outbound request driven by attacker-controlled content.
- Automated unsubscribe conflicts with Felix's never-send spirit: a mailto unsubscribe *is* sending.
- The GitHub unsubscribe tools found are all 0-star scripts.

### 3. Python libraries

- **google-api-python-client** ([repo](https://github.com/googleapis/google-api-python-client)). Apache-2.0, 9k stars, pushed 2026-12-15. This is the canonical client and what the existing helper should keep using.
- **simplegmail** ([repo](https://github.com/jeremyephron/simplegmail)). v5.0.0 (2026-08-17) was a breaking hardening release: correct parsing of externally stored bodies and base64url, plus stricter query and label validation. Its default scopes are `gmail.modify` and `gmail.settings.basic` (from `simplegmail/gmail.py`). It is a convenience layer with about 9 contributors and offers nothing Felix lacks. Its v5 changelog is a good checklist of parsing edge cases to test the native helper against.
- **ezgmail.** Last commit December 2024, GPL-3.0. Avoid.
- **imap_tools.** Good IMAP library, active, but IMAP is the wrong path for Gmail here.
- **Body handling:**
  - stdlib `email` with `policy.default` is enough for MIME.
  - `mailgun/talon` (Apache-2.0, pushed 2026-10-15) strips quoted replies and signatures, which reduces tokens and the injection surface before the model sees the text.
  - `mail-parser-reply` (MIT, last push 2025-12-01) does the same, more lightly.
  - `html2text` is GPL-3.0, so watch the licence if code is ever distributed.
  - BeautifulSoup `get_text()` is a permissive alternative.
- **Newsletter and promo detection without ML:**
  - Gmail `CATEGORY_PROMOTIONS` and `CATEGORY_UPDATES` labels.
  - The `List-Unsubscribe`, `List-Id` and `Precedence: bulk` headers.
  - Common ESP header signatures (`X-Mailgun-*`, `X-SG-*` and similar).
  
  This is all deterministic header logic. No library is needed or worth adding.
- **Actionable-item extraction.** No maintained open-source library exists. Every implementation found is a prompt inside an app: Inbox Zero's Reply Zero, NeatMail's promise tracker, mmornati's request-to-Google-Task step. This is the part Felix has to own.

### 4. Security posture and OAuth scopes (cross-cutting)

- **`gmail.modify` includes send.** Google's scope table describes it as "Read, compose, and send emails", Restricted tier ([scopes](https://developers.google.com/workspace/gmail/api/auth/scopes)). `messages.send` accepts `gmail.modify` ([send ref](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/send)). A leaked or misused Felix token can therefore send mail. The "never sends" guarantee currently rests on code review and the action allowlist.
- **`gmail.modify` cannot permanently delete.** `batchDelete` requires `https://mail.google.com/` ([batchDelete ref](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/batchDelete)), so trashing is the worst case, and trash is reversible for 30 days. Keep it that way.
- **Possible new narrower scope (UNVERIFIED).**
  - The reference pages for `messages.modify` and `messages.batchModify` list `gmail.modify.restricted` as an accepted scope.
  - `messages.send`, `messages.trash`, `messages.get`, `messages.list`, `threads.modify` and `drafts.create` do **not** list it (pages fetched 2026-12-18).
  - The scopes table does not list it.
  - If it can be granted, a token with `gmail.readonly` + `gmail.modify.restricted` + `gmail.labels` might read, label and trash (by adding the TRASH label) **without send capability**. That would turn "never sends" from a code promise into a token property.
  - **Recommend a live probe:** request the scope on a test consent and check that `send` returns 403.
- **Refresh-token expiry.** An External OAuth app in **Testing** status gets refresh tokens that expire after 7 days (unless it asks only for basic profile scopes). Gmail-scoped tokens are also revoked when the password changes, and after 6 months unused ([OAuth2 docs](https://developers.google.com/identity/protocols/oauth2)). Every self-hosted tool hits this, including Inbox Zero, which tells users to stay unverified in Testing mode. Felix's helper needs either an app in Production status (unverified, with a warning screen, acceptable for a single user) or a liveness alarm. **UNVERIFIED:** whether Kent's existing client is in Production.
- **Prompt injection.** None of the surveyed tools does more than prompt-level "treat as data" text; Inbox Zero's is the most explicit. Felix's design is structurally stronger than any of them:
  - the model only classifies;
  - output is schema-validated;
  - deterministic code acts from an allowlist with no send, forward, draft or delete.
  
  Additional mitigations to borrow:
  - strip quotes and signatures (talon) and cap the bytes sent to the model;
  - never derive a URL to fetch from model output or the mail body (this rules out automated unsubscribe POSTs);
  - put a sender allowlist that the LLM cannot override ahead of any trash action (brosequist pattern);
  - make promo trashing purely deterministic, with no model vote.

### 5. Rough LLM cost per message

Prices come from [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing), fetched 2026-12-18:

| Model | Input per MTok | Output per MTok | Batch API |
|---|---|---|---|
| Haiku 4.5 | $1 | $5 | −50% |
| Haiku 5.5 (prompts ≤100k tokens) | $0.10 | $0.50 | −50% |

Prompt caching on the static system prompt cuts input cost further.

Assume about 800 input tokens (headers, snippet, trimmed body, cached rubric) and 80 output tokens (JSON):

| Model | Per message | 100 msgs/day, 40% reach model (~1,200/month) |
|---|---|---|
| Haiku 4.5 | ~$0.0012 | ~$1.40/month |
| Haiku 5.5 | ~$0.00012 | ~$0.15/month |

Ollama on local hardware costs electricity only. The digest is one call a day, about $0.001 to $0.01. **Cost is negligible either way.** The pre-filter matters for latency, privacy (fewer bodies leave the box) and injection surface more than for money.

## Which of our functions each covers

| Function | Gmail categories | gmailctl / filters API | Apps Script | Inbox Zero | Gmail Manage subscriptions | lieer+afew | Small AI repos |
|---|---|---|---|---|---|---|---|
| Label and categorise | Partial (5 fixed tabs) | **Yes** for sender, list or subject rules (no LLM) | Yes | Yes (LLM) | — | Yes (local tags) | Yes (LLM) |
| Promo older than 30d to Trash | **Yes** (`category:promotions older_than:30d`) | No (filters act on incoming mail only) | Yes | Partial (bulk archiver / deep clean; delayed actions) | — | Possible | Some |
| Actionable item to Vikunja task | — | — | Only via public endpoint | Partial: webhook with ids only; private-IP block must be overridden; no extracted task text | — | — | Pattern only (mmornati → Google Tasks) |
| Daily digest | — | — | Could email itself (that is sending) | Yes (digest feature; plan-gated on hosted) | — | — | Some |
| Unsubscribe | — | — | — | Yes (bulk unsubscriber; API endpoint) | **Yes, human-in-the-loop, free** | — | 0-star scripts |

## Build / adopt / borrow assessment

| Function | Verdict | Reasoning |
|---|---|---|
| **Labelling** | **Adopt + build.** Adopt Gmail categories and gmailctl-managed filters for everything decidable from sender, list or subject; build only the LLM classifier for the remainder | gmailctl gives free, instant, server-side, testable rules kept in git. The LLM handles only mail that rules cannot place (mmornati's cascade). Watch the one-user-label-per-filter limit (gmailctl expands rules to work around it) and that filters apply only to incoming mail. |
| **Promo pruning** | **Build (trivial, deterministic), no LLM** | One `messages.list` query (`category:promotions older_than:30d -is:starred -label:<keep>`) plus `batchModify` (1,000 ids per call) or `messages.trash`, behind a sender allowlist that wins over everything. Nothing to adopt; Apps Script would be a second runtime. Verify categories are assigned on Kent's account. |
| **Actionable item to task** | **Build** (borrow prompts and patterns from Inbox Zero's Reply Zero, NeatMail's promise tracking and mmornati's task-with-thread-link and close-loop) | No library exists. Inbox Zero's webhook carries no task content and blocks Tailscale addresses by default. This is Felix's core value and matches the existing seam, schema validation and Vikunja client. |
| **Digest** | **Build** (borrow Inbox Zero's "digest = rules feeding a scheduled summary" model) | Rendering is deterministic from the day's classification records plus an optional single LLM summary call. Deliver through Felix's existing channel (WhatsApp or ntfy), **not** by emailing it, which would be sending. |
| **Unsubscribe** | **Adopt Gmail's Manage subscriptions (human clicks); do not automate** | RFC 8058 says the POST needs user consent. Automated POSTs to attacker-chosen URLs are an SSRF and injection risk, and mailto unsubscribes are sending. Felix may *list* candidate senders in the digest (deterministic List-Unsubscribe header plus volume); Kent clicks. Inbox Zero's unsubscribe API exists, but adopting the whole stack for it is not justified. |

**Overall:** do not adopt Inbox Zero, Zero or any of the small AI repos as a runtime. Add **gmailctl** as a cheap deterministic layer. It needs a separate token with only `gmail.settings.basic` and `gmail.labels`, which keeps scopes split. Investigate `gmail.modify.restricted` as a possible way to remove send capability from Felix's token. Keep the existing native helper as the action layer.

## Open items / could not verify

- `gmail.modify.restricted`: whether it can be granted, what it covers, and whether TRASH via `batchModify` works under it. It is not documented in the scopes table.
- Whether Gmail assigns CATEGORY_* labels when the inbox tabs are disabled.
- Whether Inbox Zero's `NEXT_PUBLIC_EMAIL_SEND_ENABLED=false` blocks rule-engine forward and reply, and whether the digest is plan-gated when self-hosted.
- Whether filters created through the API ever apply retroactively (the docs are silent).
- Official `gwscli` license and release date (not stated on Google's page).
- Contributor counts are approximate. Star counts are not a quality signal for the 0–150-star repos.
