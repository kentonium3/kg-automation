---
title: Priority catalog capacity model
doc_type: design
status: approved
last_updated: '2026-12-02'
---

# Existing policy data model

priority_labels remains the existing mapping from label names to descriptions.
The only changed invariant is its upper cardinality: twenty entries. The mapping
must still be nonempty, text must remain valid, managed sets must remain disjoint,
and referenced labels must exist in the policy catalog. No state, schema field,
identity or lifecycle is added.
