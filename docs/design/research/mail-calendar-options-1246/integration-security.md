---
id: research-1246-integration-security
doc_type: research
title: "#1246 Appendix B: integration layer, OAuth and security"
status: draft
level: 2
owners: [kent]
last_validated: 2026-12-18
version: 0.1
---

> Raw findings from one research pass for #1246, kept as evidence. The synthesis and recommendations are in [README.md](<./README.md>); where the two differ, the README (which re-checked the key claims) wins.

# Felix Gmail/Calendar: integration layer, agent tooling, security

Researcher: researcher-robbie (Claude Opus 5.5), 2026-12-18. Read-only web research. Every claim marked **[V]** was read on the cited primary page today. **[S]** means a secondary source or a project README making a claim about Google. **[U]** means I could not verify it.

## Summary (10 lines)

1. **The biggest finding is new and comes from Google.** On 2026-11-24 Google added the *Workspace AI Tools Addendum* to the Google APIs Terms of Service. From **2027-02-01**, any tool that "is or is driven by an AI Agent" must reach Workspace data through Google's own MCP servers or `gwscli`, not the REST APIs directly [V]. Enforcement works by capping direct REST calls from agents at Standard-tier quotas [V].
2. Google's first-party **Gmail and Calendar MCP servers are GA**, free at the Standard tier (5,000 requests/day/project/product), and work for personal Google accounts [V]. Their `/mcp/v1self` endpoint **exposes no send, reply or forward tools** [V].
3. **Personal mode** is a new Google Auth Platform option. It gives a single-user OAuth client with no verification, no CASA and no unverified-app screen [V]. That it also removes the 7-day testing token expiry is reported by third parties only [U].
4. Gmail has **no scope that allows trash but forbids send**. `gmail.modify` itself permits sending [V]. "Never send" can only be enforced in code or by the MCP endpoint, never by the OAuth scope.
5. The **gog/gogcli maintainer says gog "cannot be maintained"** under the new rules for agent use [S, project README]. Retire it.
6. Claude's Gmail and Calendar connectors are interactive features of claude.ai and Claude Desktop only, with no documented headless path [V]. The Messages API MCP connector could call Google's MCP server, but that hands tool choice to the LLM and is not ZDR-eligible [V].
7. Community MCP servers: `taylorwilsdon/google_workspace_mcp` is active (MIT, 2.10.2 released 2026-12-13) [V]. GongRzhe's Gmail MCP server was archived on 2026-03-03 [V]. Neither adds anything Felix needs over Google's own server.
8. Email prompt injection is now proven in the field: EchoLeak (CVE-2025-32711) and the 0DIN attack on Gemini's Gmail summaries. Felix's existing design (classifier only, allowlisted deterministic actions, no network tools for the model) is the recommended *action-selector / plan-then-execute* pattern [V].
9. **Recommendation:** keep the native helper architecture. Put the Google transport behind the helper's interface, and plan to move the Gmail transport from REST to Google's Gmail MCP endpoint `/mcp/v1self`, with deterministic Python as the MCP client, before 2027-02-01. Do not adopt an LLM-driven MCP agent.
10. **OAuth path:** recreate the client in Personal mode, re-consent once, and confirm in a live check that the refresh token outlives 7 days. Fallback: an External app set to "In production" while unverified (personal use, under 100 users). IMAP with an app password still works but is a worse choice.

---

## 1. MCP servers for Gmail and Calendar

### Google first-party: Workspace MCP servers (GA)
- **Timeline [V]:** public developer preview from 2026-05-01 ([Workspace Updates, May 2026](https://workspaceupdates.googleblog.com/2026/05/agent-tools-and-security-updates-for-workspace-developers.html)). GA, with the `gwscli` CLI and standardized usage tiers, from 2026-11-24 ([Workspace Updates, Nov 2026](https://workspaceupdates.googleblog.com/2026/11/mcp-servers-cli-standardized-usage-tiers-now-available.html)).
- **Endpoints and auth [V]:** remote Streamable HTTP endpoints with OAuth 2.0, a static client ID (no Dynamic Client Registration), and 3-legged user clients marked "Use this client for an AI-powered agent". `tools/list` needs no authentication; `tools/call` does ([configure-mcp-servers](https://developers.google.com/workspace/guides/configure-mcp-servers)). The hostnames `gmailmcp.googleapis.com` and `calendarmcp.googleapis.com` come from secondary sources [S].
- **Scopes [V]:**
  - Gmail: `gmail.readonly`, `gmail.compose`, `gmail.modify`, and `gmail.settings.basic` (filters only).
  - Calendar: `calendar.calendarlist.readonly`, `calendar.events.freebusy`, `calendar.events.readonly`, `calendar.events`.
- **Gmail tools [V]** ([mcp-server-tools](https://developers.google.com/workspace/guides/mcp-server-tools)):
  - Read: `search_threads`, `get_message`, `get_thread`, `list_labels`, `list_filters`, `list_drafts`, `get_draft`.
  - Write on both endpoints: `create_label`, `update_label`, `label_message`/`label_thread`, `unlabel_*`, `update_message_labels`, `trash_message`/`trash_thread`, `untrash_*`, spam marking, `create_filter`, `create_draft`, `update_draft`.
  - Write on `/mcp/v1` only: `send_message`, `reply`, `forward`, `apply_sensitive_*_label`.
  - **So `/mcp/v1self` covers every mail operation Felix needs and cannot send.** It can still create drafts, which Felix's policy forbids, so a client-side allowlist is still needed.
  - No batch-modify tool is listed. Each message is a separate call.
- **Calendar tools [V]:** `list_calendars`, `list_events`, `search_events`, `get_event`, `suggest_time`, `create_event`, `update_event`, `respond_to_event`, and `delete_event` (`/mcp/v1` only).
- **Restriction [V]:** Google's page documents no per-tool allowlist. The controls are scope selection, which servers you enable, the endpoint (`/mcp/v1self` versus `/mcp/v1`), and form-elicitation approval prompts for sensitive tools on `/mcp/v1`. Known issue: "Saved approvals expire after 90 days."
- **Quota and cost [V]** ([quota-usage-tiers](https://developers.google.com/workspace/guides/quota-usage-tiers)):
  - Standard tier: "up to 5,000 requests per day, per project, per product", plus per-minute limits. Some tools count as multiple requests. Standard tier "never produces a charge."
  - Scaled tier MCP billing starts 2027-04-01.
  - Felix impact: daily triage fits easily. A one-off backlog purge of thousands of old promotions would exceed 5,000 calls/day if done per message, so spread it over several days or run it as a non-agent REST script (see §5).
- **Personal accounts [V]:** "Personal mode … works only for your Google Account and doesn't require app verification." `gwscli` docs say it is designed for "individual developers on a personal Google Account". Chat write and directory search are Workspace-only.

### Google `gwscli` (official CLI)
- **[V]** ([workspace-cli](https://developers.google.com/workspace/guides/workspace-cli)):
  - Installs via npm `@googleworkspace/gwscli` or a binary; the license is not stated.
  - Supports Personal mode and scoped, incremental sign-in (`--bundle=readonly`, per-command scopes).
  - No built-in command denylist. `gwscli commands` emits read/write annotations so a caller can build its own allowlist.
  - Unattended use: never run `auth login` (it blocks). Supply `GWSCLI_OAUTH_TOKEN`, in which case the CLI "doesn't prompt for consent or refresh tokens" and the caller must refresh.
  - One account per OS user.

### Community servers
| Project | License | Health (2026-12-18) | Send restrictable? | Notes |
|---|---|---|---|---|
| [taylorwilsdon/google_workspace_mcp](https://github.com/taylorwilsdon/google_workspace_mcp) | MIT [V] | ~3.7k stars; PyPI `workspace-mcp` 2.10.2 on 2026-12-13, five releases in three weeks [V] ([PyPI](https://pypi.org/project/workspace-mcp/)) | Yes: `--read-only`, `--permissions`, `--disabled-tools`, tool tiers [V] | Calls Google REST, so from 2027-02-01 agent use falls under the addendum. README notes agentic OAuth client settings "can't be changed on existing clients after November 12, 2026" [S]. |
| [GongRzhe/Gmail-MCP-Server](https://github.com/GongRzhe/Gmail-MCP-Server) | MIT [V] | **Archived 2026-03-03** [V] | Has send and delete tools | Do not use. |
| LangChain `GmailToolkit` ([docs](https://docs.langchain.com/oss/python/integrations/tools/google_gmail)) | MIT | Maintained | Includes `GmailSendMessage`; you must filter tools yourself [V] | A framework dependency for what is about five API calls. |

## 2. Anthropic first-party options
- **Claude Gmail and Calendar connectors [V]** ([help article](https://support.claude.com/en/articles/10166901-use-google-workspace-connectors.md)):
  - Available in claude.ai and Claude Desktop, including consumer plans.
  - Gmail can search, read, draft, manage labels and threads, and also "send, reply to, and forward" with approval by default.
  - "Claude only accesses your data when you explicitly ask." No API, Claude Code or scheduled-task path is documented.
  - Anthropic says it does not train on connector data.
  - Developer-doc pages describe the connectors as read-only, which contradicts the help article [S]. Treat capabilities as varying by surface and version.
  - **Not usable for an unattended timer job.**
- **Messages API MCP connector [V]** ([docs](https://platform.claude.com/docs/en/agents-and-tools/mcp-connector)):
  - Beta header `mcp-client-2025-11-20`. Remote HTTP/SSE servers only.
  - Supports a per-tool allowlist or denylist (`mcp_toolset` with `enabled: false` by default).
  - The caller passes `authorization_token` and must handle OAuth refresh itself.
  - **ZDR: "not-eligible."**
  - Technically, Haiku could call Google's Gmail MCP directly. That makes the LLM the actor, which breaks Felix's "LLM only classifies" rule, and every mail body would pass through a non-ZDR path. Not recommended.
  - The Claude Tag admin page documents server-side Google access only for Workspace domain-wide delegation, which does not apply to consumer Gmail [S].
- **Cost:** connectors come with a subscription; the MCP connector is billed as normal API tokens. Neither saves anything over Felix's own metered Haiku classification.

## 3. Other agent and workflow platforms
- **n8n, self-hosted** ([Gmail node](https://docs.n8n.io/integrations/builtin/app-nodes/n8n-nodes-base.gmail)):
  - Gmail and Calendar nodes, both usable as AI-agent tools. Needs your own Google OAuth client, so it hits the same 7-day trap [V].
  - License: Sustainable Use License, which is source-available, not OSI open source. This is from memory [U].
  - Adds a Node service, a database, a UI-authored workflow store and an upgrade cadence. Its AI-agent nodes encourage the LLM-drives-tools pattern.
  - From 2027-02-01, its "AI Agent + Gmail tool" usage is squarely the addendum's target.
  - Net: more to maintain than a 300-line helper, with less testability and no schema-validated, allowlisted action layer out of the box.
- **Home Assistant** ([google_mail](https://www.home-assistant.io/integrations/google_mail/)): the documented actions are things like set-vacation, plus send/draft in older docs [V/S]. No triage features. Not a fit.
- **Zapier, Make and similar SaaS:** your mail would go through a third party's infrastructure, costs are per task, and they are subject to the same addendum. Not evaluated in depth; poor fit with the privacy posture.
- **LangChain and LlamaIndex:** thin wrappers over the same REST API (see §1). No value over the existing helper.
- **Verdict:** for a single user with a fixed verb set (label, trash, create task, digest), a small typed Python helper remains the most maintainable and testable option. Platforms add surface area without removing any hard problem, since OAuth, quota, injection and the addendum all remain.

## 4. OpenClaw `gog` skill (current state)
- The skill wraps `gogcli` (`gog` binary, [gogcli.sh](https://gogcli.sh)) for Gmail, Calendar, Drive, Contacts, Sheets and Docs. Its SKILL.md in openclaw 2026.11.13 shows Gmail search, send, drafts and reply, and Calendar create and update [V] ([unpkg](https://unpkg.com/openclaw@2026.11.13/skills/gog/SKILL.md)).
- From the gogcli README [V] ([README](https://cdn.jsdelivr.net/gh/steipete/gogcli@main/README.md)):
  - MIT license.
  - Gmail scopes: `gmail.modify` + `gmail.settings.basic` + `gmail.settings.sharing`. Calendar is full `calendar`.
  - Safety flags now exist: `--readonly`, `--enable-commands-exact`, `--gmail-no-send`, `--wrap-untrusted`, and build-time safety profiles. `gog mcp` is "read-only by default".
  - Latest release seen: v0.48.0 on 2026-11-05 [S] (newreleases.io mirror).
- **The README's own statement:** "From February 1, 2027, any tool that is or is driven by an AI Agent … must reach Workspace data through a Google MCP server … Under these rules, gog cannot be maintained … An agent running gog against a real account is an agent-driven tool calling REST." Running gog by hand or from non-AI scripts is "not affected."
- **Conclusion:** finish disabling gog for Felix and revoke its OAuth grant at myaccount.google.com → Security → Third-party access.

## 5. OAuth reality for one personal @gmail.com account (late 2026)
- **Testing status:** an External app in Testing gets refresh tokens that expire in 7 days unless the only scopes requested are profile/email [V] ([OAuth2 doc](https://developers.google.com/identity/protocols/oauth2#expiration)).
- **Other expiry causes [V]:** six months unused; time-based access granted by the user; the 100-tokens-per-account-per-client limit (the oldest token is silently revoked); a password change on scopes that include Gmail.
- **Ways to avoid verification [V]** ([when verification is not needed](https://support.google.com/cloud/answer/13464323)):
  1. **Personal mode:** "If you are the only user of your app, you can create your project and OAuth client in Personal mode". It shows no unverified-app screen. The choice is one-time and cannot be converted to External or Internal.
  2. **Limited audience (under 100 users):** usable unverified behind a click-through unverified-app screen.
  3. Testing/development mode: the 100-user cap and the 7-day expiry apply.
- **Restricted scopes:** `gmail.modify`, `gmail.readonly`, `gmail.metadata` and `gmail.compose` are restricted. `gmail.labels` is non-sensitive. **`gmail.modify` = "read, compose, and send"** [V] ([Gmail scopes](https://developers.google.com/workspace/gmail/api/auth/scopes)).
  - Full verification of a restricted scope requires a CASA security assessment, revalidated every year [V] ([security assessment](https://support.google.com/cloud/answer/13465431)). The cost is not stated on Google's page; third-party assessors historically charged a few hundred to several thousand USD [U].
  - **None of this applies to Personal mode or an unverified personal-use app.**
- **Token lifetime in Personal mode:** third parties say the 7-day limit does not apply [S] ([quest#326](https://github.com/electric-capital/quest/issues/326)). Google's expiry page does not mention Personal mode [U]. **This needs a live check:** issue the token, then confirm a refresh still works on day 8 or later.
- **"In production" while unverified:** forum moderators consistently say the 7-day expiry stops once the app is in production and the token is re-issued [S]. The user sees the unverified-app screen once. Under Google's own personal-use exemption, this is allowed.
- **The addendum overlay:** the addendum and quota page never mention consumer accounts or Personal mode [V, absence]. The internal-use exemption is for Workspace organizations only [V]. Whether a Personal-mode, classify-then-act pipeline "is driven by an AI model" is **unresolved**.
  - The enforcement is a quota cap. Gmail REST allows 6,000 units/min/user, and `messages.modify` costs 5 units [V] ([Gmail quota](https://developers.google.com/workspace/gmail/api/reference/quota)). So the *technical* effect on Felix's volume is likely nil.
  - The *contractual* obligation ("must use a Google MCP") is the real exposure. The addendum also bans training on user data, caps retention of "Google Technical Information" at 30 days, and requires deleting data after access is revoked [V] ([addendum](https://workspace.google.com/terms/ai-tools/)).
- **IMAP + app password:**
  - App passwords still exist and require 2-Step Verification. The option may be missing under Advanced Protection or security-key-only 2SV. A password change revokes them. No deprecation is announced, but Google says they "aren't recommended" [V] ([app passwords](https://support.google.com/accounts/answer/185833)). Basic-auth "less secure apps" access ended in 2024–2025 [S].
  - Downsides: an app password grants **full mailbox access including SMTP send**, the coarsest credential available. Gmail labels behave as IMAP folders. It works against Felix's no-send principle.
  - Whether IMAP access by an AI-driven tool escapes the addendum is unclear. Its definition of "access point" is broad, so do not assume it does [U].
  - Not recommended except as an emergency fallback.

## 6. Security: LLM agents processing email
- **Incidents:**
  - **EchoLeak, CVE-2025-32711 (June 2025):** zero-click exfiltration from Microsoft 365 Copilot triggered by a received email; patched server-side [S] ([Sentra](https://sentra.io/blog/copilot-echoleak-prompt-injection)).
  - **0DIN, July 2025:** hidden white-on-white HTML made Gemini's "summarize this email" output a fake security alert with a phone number. No links or attachments were needed [S] ([BleepingComputer](https://www.bleepingcomputer.com/news/security/google-gemini-flaw-hijacks-email-summaries-for-phishing/)).
  - Google's response describes layered defenses: injection classifiers, Safe Browsing URL redaction, user confirmation ([Google blog, 2025-06-13](https://blog.google/security/mitigating-prompt-injection-attacks/)).
  - 2026 follow-ons, all exfiltration via injected content [S, not checked against NVD]: Reprompt (CVE-2026-24307) and SearchLeak (CVE-2026-42824) against Copilot, "Claudy Day" against Claude.ai (Oasis, March 2026), ForcedLeak against Salesforce Agentforce.
- **Frameworks:**
  - **Lethal trifecta** = private data + untrusted content + external communication ([Willison, 2025-06-16](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/)) [V]. Felix's mail classifier has the first two by necessity, so it **must never have the third**: no send, no web fetch, no URL rendering, no tool calls.
  - **Design Patterns for Securing LLM Agents** (Beurer-Kellner, Tramèr et al., [arXiv 2506.08837](https://arxiv.org/abs/2506.08837), June 2025) [V]: "once an LLM agent has ingested untrusted input, it must be constrained so that it is impossible for that input to trigger side effects." Felix maps onto two of its patterns. *Action-selector* means the model picks from a fixed menu and gets no feedback. *Dual-LLM/quarantine* means the quarantined model reads mail and emits only typed data.
  - **CaMeL** (DeepMind, [arXiv 2503.18813](https://arxiv.org/abs/2503.18813)) [V]: a privileged planner plus a quarantined parser with capability and provenance tracking. It solves 77% of AgentDojo tasks with provable policy guarantees, against 84% undefended. Its caveat is that the quarantined model can still be fooled into producing *wrong values*. For Felix that means misclassification, not unauthorized action.
- **Controls for Felix's design:**
  1. The classifier gets no tools and no network access. Its output is a closed enum plus bounded strings, validated by JSON schema. Reject anything else.
  2. Actions are a deterministic allowlist: `{add_label ∈ known set, trash (only if category=promo AND age>30d checked in code from the message date, not from the model), create_task}`. **The trash precondition must be computed in code, never accepted from the model.**
  3. Never expose send, draft or forward anywhere in the code path. Add a test that fails if any `send`/`drafts`/`forward` method or the `gmail.send` scope appears. Because `gmail.modify` can send, this code-level guard is the only real barrier. If you move to Google MCP, use `/mcp/v1self` plus a client-side tool allowlist that also excludes `create_draft`/`update_draft`.
  4. Task text and digest text derived from mail are untrusted output. Strip or escape URLs and phone numbers in the digest, or render them inert, which is the 0DIN lesson. Never auto-follow links.
  5. Pre-process HTML to text and drop hidden or zero-size text before classification, per 0DIN's advice.
  6. Trash is reversible for 30 days; permanent deletion is not. Never request `https://mail.google.com/`.
  7. Rate-limit and alarm on anomalies: count trash actions per run, and abort above a threshold.
  8. For a local model later: the same contract holds. A local model removes the third-party data-flow concern but not the injection concern.

---

## Assessment

### What Felix's integration layer should be
**Keep the native helper architecture: a deterministic, typed Python helper that is the only Google client, with the LLM as a pure classifier.** No surveyed tool offers anything Felix's verb set needs that the helper lacks, and every LLM-drives-tools product (n8n AI nodes, LangChain toolkits, community MCP servers, the Claude connectors, the Messages API MCP connector) breaks the design's central security property.

Two adjustments driven by the 2027-02-01 addendum:
1. **Make the transport swappable.** Behind the helper's interface (`list`, `get`, `label`, `trash`), add a second backend that is a deterministic MCP client of Google's Gmail MCP server at `/mcp/v1self`. The official `mcp` Python SDK supports Streamable HTTP with a bearer token. This satisfies "must use a Google MCP" literally, keeps the LLM out of tool selection, and has Google enforce no-send at the endpoint. Calendar can follow the same pattern, possibly reusing the in-house calendar helper.
2. **Decide the compliance posture before 2027-02-01.** This is Kent's call, and it should be explicit:
   - A: treat Felix as AI-driven and switch Gmail and Calendar to MCP. Lowest contractual risk.
   - B: argue that deterministic code performs every API call so REST is acceptable. Technically harmless at Felix's volume, but the addendum's wording ("driven by … an AI model", no obfuscation) makes this a weak reading.
   - My lean is A for routine triage. A one-off human-run REST script for the initial backlog purge (batchModify, no model involved) is the only case the gog README describes as "not affected".

Retire gog completely and revoke its grant.

### Sustainable OAuth path for an unattended personal-Gmail job
1. Create a **Personal-mode** project and OAuth client in Google Auth Platform. If using MCP, enable the Gmail and Calendar MCP servers and tick "AI-powered agent" on the client.
2. Request the minimal scopes: `gmail.modify` (needed for trash and labels; it cannot be avoided) and Calendar `calendar.events` or narrower.
3. Consent once from a browser using a port-forwarded localhost callback, and store the refresh token in Felix's secret store.
4. **Verify longevity live:** the refresh must succeed at day 8 or later. Add a liveness probe and alarm on `invalid_grant`. The existing generic credential-liveness probe pattern fits.
5. Fallback if Personal mode's token lifetime turns out to be short: an External app set to "In production" while unverified, under the personal-use exemption, with a re-issued token.
6. Avoid creating more than about 100 tokens per client, and never let the token sit unused for six months.

### Open items / could not verify
- Personal-mode refresh-token lifetime (official docs are silent).
- Whether the addendum binds consumer and Personal-mode users, and how Google classifies an agent (likely the client flag; undocumented).
- `gwscli` license.
- CASA cost (moot for Personal mode).
- n8n license wording (from memory).
- The 2026 CVE details (secondary sources only).
- The exact Gmail MCP hostnames (secondary).
