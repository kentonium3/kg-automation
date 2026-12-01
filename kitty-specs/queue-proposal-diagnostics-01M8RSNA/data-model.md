# Diagnostic data model

Public failure fields: error_class, fixed error_code/error_stage, existing sanitized
usage/cost, and optional booleans describing evidence creation. No raw exception text.

Failure envelope: version1, explicitly untrusted purpose, normalized code/stage,
minimal numeric target IDs and permitted evidence identifiers, application proposal
or fixed omission reason. Maximum65536 UTF-8 bytes, bounded nesting/node count,
JSON scalars/containers only. No credentials/provider envelopes/HTTP metadata.

Lifecycle: parsed candidate -> unchanged validation -> success bundle OR failed
diagnostic envelope. The failed envelope never transitions into a validated bundle
and never supplies writer input. Failure file publication is fresh-invocation only.
