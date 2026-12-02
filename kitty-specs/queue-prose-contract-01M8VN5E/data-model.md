# Data contract

Model prose: original bounded single-line string, rationale<=500, summary<=120;
must satisfy existing proposal restrictions AND existing writer rendering unchanged.
Evidence IDs remain typed collected identifiers in evidence arrays, not prose.
Shared pure guard/renderer has no I/O and no authority; model validation returns
original input only. Writer exception/receipt structures and existing rendering
remain compatible. No new persisted fields, schema versions or migration.
Failure: existing ProposalError finite stage/code, numeric usage and bounded
separate rejected-proposal artifact; never official validated proposal path.
