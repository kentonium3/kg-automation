---
title: Priority catalog capacity rationale
doc_type: design
status: draft
last_updated: '2026-12-02'
---

# REASONS Canvas

## Requirements

Accept the existing sixteen priority labels unchanged and cap the catalog at twenty.
Keep malformed-policy refusals. The operator requested practical enrollment with
existing label schemes and no additional hardening.

## Entities

Priority catalog; trusted policy; existing label name and description.

## Approach

One fixed bound change, preceded by actual-catalog and same-fixture boundary tests.
Reject dropping labels, migrations, an unlimited bound or a new configuration field.

## Structure

Existing policy.py validator and test_policy.py; no new component or dependency.

## Operations

Validate trusted input as before; the parent owns publication and live enrollment.

## Norms

Preserve every catalog name and description; maintain the existing policy shape.

## Safeguards

Twenty remains inclusive; twenty-one and malformed input are refused. No network,
model, issue-writing, authentication, workflow activation or grouping behavior changes.
