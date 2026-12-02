---
title: Bounded priority catalog evidence
doc_type: research
status: approved
last_updated: '2026-12-02'
---

# Evidence and decision

The operator requested preservation of existing label schemes. The public
repository's current priority catalog has sixteen entries, including combined
priority/work-category labels. policy.py rejects more than ten. Dropping entries
would prevent downstream priority detection from seeing all existing choices.

Decision: increase that fixed maximum to twenty. Retain names and descriptions,
schema and all other refusal rules. No new abstraction, configurable limit or
label migration is required. The only matching ten-limit claim found is the
production comparison, so no narrative source document requires synchronization.

The pure public validator is called by policy loading and existing runtime paths;
tests use that production entry point. This work requires no provider, network,
host service, package installation or repository mutation during verification.
