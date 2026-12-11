# Contract: `python3 -m scripts.repo_labels.migrate`

*Revised 2026-12-11 after the Codex post-plan review (plan.md rulings 9–22).*

Global options: `--repo OWNER/NAME` (default from taxonomy), `--taxonomy PATH` (default `docs/design/architecture/data/label-taxonomy.json`).
Stdout: one JSON object per command (helper-script conventions). Exit 0 success, 1 refused or verification failed, 2 usage error.

| Command | Writes? | Behaviour |
|---|---|---|
| `create-labels --log FILE` | yes (additive) | Creates every taxonomy label that is neither present nor the target of a rename; updates description/colour of existing ones that differ. Never deletes. Idempotent. |
| `rename-labels --log FILE` | yes | Renames each one-to-one retired label (taxonomy `retired[*].rename: true`) to its target. Skips when the target already exists and the source is gone (rerun). If both exist (the target was created early, e.g. by a REST issue create): no rename; the target's colour/description is set from the taxonomy and the pair is reported `fallback_per_item`; `plan` migrates its items one by one. Logs name, colour, description before and after. |
| `plan --out FILE` | no | Dry run over every issue and PR (`state=all`, exhaustive pagination). Per item: `before` (labels, type), `after`, conflicts. Totals and per-priority before/after counts. The file is the reviewed artifact. |
| `apply --plan FILE --log FILE [--min-interval SECONDS]` | yes | Applies exactly the saved plan. Per item: re-reads current state; if it differs from `before`, skips and reports (`drift`); if it equals `after`, skips (`already`). Otherwise one `PATCH` with the full `after` label set and, for untyped issues only, `type`. Logs intent before the write and outcome after; an uncertain write is resolved by re-reading. Default interval 2 s; exponential backoff on 403/429 with or without `Retry-After`; bounded retries; resumable. |
| `verify --plan FILE --out FILE` | no | Per item: current labels and type equal the plan's `after`. Writes a verification record (time, plan digest, pass/fail, failures). Exit 1 on any failure. |
| `delete-retired --verified FILE --log FILE` | yes | Refuses (exit 1) unless the verification record passed, matches the plan digest and is newer than the last apply in the log; refuses if any item carries a retired label. Deletes each retired label that still exists, logging its metadata. |

PRs receive labels only, never a type. Authentication: Kent's existing `gh` session; no token is read, written or logged.

*Amended 2026-12-11 (post-merge reviews): `--log` is required by every mutating command; records carry `repo`; `delete-retired` checks freshness against apply records only, so it is resumable; `rename-labels` both-exist fallback as above.*
