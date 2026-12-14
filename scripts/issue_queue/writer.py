"""Deterministic issue reconciliation; the model never receives write authority.

``apply(github, policy, original_snapshot, bundle, preview=False, takeover=False,
actor=None, provenance=None)`` validates inference against ``eligible_snapshot`` while preserving
original pending receipts for independent recovery. ``needs_apply`` distinguishes
pending work from an unchanged/held queue. Both pure helpers accept the same
optional takeover flag used by the trusted manual caller.

Hosted provenance is derived independently of policy/model data, checked against
the verified workflow context, and saved in each intent before mutations. Pending
recovery retains immutable origin plus at most 16 distinct resumption contexts.

Receipts contain bounded operation intents before mutation. Unknown parent-create
outcomes are discovered by authenticated markers; they are never blindly retried.
GitHub metadata writes are not transactions: fresh reads, minimal endpoints and
conservative reconciliation reduce races, but cannot eliminate an external edit
between a read and its following write.
"""

from __future__ import annotations

import copy
import json
import os
import re
import urllib.parse
from typing import Any

from .github import GitHub, GitHubError
from .policy import validate_policy
from .prose import ProseError, render_prose
from .proposals import validate_bundle, validate_snapshot
from .snapshot import (
    RECEIPT_PREFIX,
    CollectionError,
    canonical_hash,
    fingerprint,
    owned_receipt,
    read_issue,
)

ISSUE_KEYS = {
    "provenance",
    "version",
    "kind",
    "status",
    "repository",
    "issue",
    "policy_hash",
    "source_fingerprint",
    "fingerprint",
    "evidence_hash",
    "event_watermark",
    "before",
    "operations",
    "completed",
    "priority_owned",
    "priority_value",
    "classification_rationale",
    "classified",
    "organization_rationale",
    "duplicates",
    "duplicate_baselines",
}
GROUP_KEYS = {
    "review_context",
    "provenance",
    "version",
    "kind",
    "status",
    "repository",
    "issue",
    "policy_hash",
    "key",
    "members",
    "parent",
    "parent_baseline",
    "summary",
    "rationale",
    "evidence_hashes",
    "event_watermarks",
    "completed",
    "create_attempted",
}
STATUSES = {"pending", "completed", "reconciliation_needed"}
HEX = re.compile(r"[0-9a-f]{64}\Z")
SHARED_REPOSITORY = "kentonium3/kg-automation"
MAX_RESUMPTIONS = 16
CONTEXT_KEYS = {
    "repository",
    "workflow_repository",
    "workflow_revision",
    "run_id",
    "run_attempt",
}


class WriterError(RuntimeError):
    """Sanitized failure with aggregate, content-free operation evidence."""

    def __init__(self, message: str, summary: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.summary = summary


def _context(value: Any, repository: str) -> dict[str, Any]:
    """Validate bounded identity fields; URLs and model/policy extensions are absent."""
    if (
        not isinstance(value, dict)
        or set(value) != CONTEXT_KEYS
        or value["repository"] != repository
        or value["workflow_repository"] != SHARED_REPOSITORY
        or not isinstance(value["workflow_revision"], str)
        or not re.fullmatch(r"[a-f0-9]{40}", value["workflow_revision"])
        or any(
            type(value[k]) is not int or not 0 < value[k] < 10**20
            for k in ("run_id", "run_attempt")
        )
    ):
        raise WriterError("Invalid hosted action provenance")
    return copy.deepcopy(value)


def hosted_provenance(
    repository: str, runtime_revision: str | None = None
) -> dict[str, Any] | None:
    """Derive hosted identity solely from GitHub context and verified runtime env.

    The workflow sets the two ISSUE_QUEUE variables directly from job.workflow_*
    after immutable checkout/artifact verification. Ordinary local callers do not
    assert a hosted identity. Hosted callers may not omit or contradict one.
    """
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return None
    run, attempt = (
        os.environ.get("GITHUB_RUN_ID", ""),
        os.environ.get("GITHUB_RUN_ATTEMPT", ""),
    )
    revision = os.environ.get("ISSUE_QUEUE_RUNTIME_SHA", "")
    if (
        os.environ.get("GITHUB_REPOSITORY") != repository
        or not re.fullmatch(r"[1-9][0-9]{0,19}", run)
        or not re.fullmatch(r"[1-9][0-9]{0,19}", attempt)
        or runtime_revision is not None
        and revision != runtime_revision
    ):
        raise WriterError("Missing or contradictory hosted action provenance")
    return _context(
        {
            "repository": repository,
            "workflow_repository": os.environ.get(
                "ISSUE_QUEUE_WORKFLOW_REPOSITORY", ""
            ),
            "workflow_revision": revision,
            "run_id": int(run),
            "run_attempt": int(attempt),
        },
        repository,
    )


def _validate_provenance(value: Any, repository: str) -> dict[str, Any] | None:
    if value is None:
        return (
            None  # supported local receipts; never adopted as a hosted pending origin
        )
    if not isinstance(value, dict) or set(value) != {"origin", "resumptions"}:
        raise WriterError("Invalid receipt provenance history")
    history = value["resumptions"]
    if not isinstance(history, list) or len(history) > MAX_RESUMPTIONS:
        raise WriterError("Receipt provenance history exceeds safe bound")
    rows = [_context(value["origin"], repository)] + [
        _context(x, repository) for x in history
    ]
    identities = [(x["run_id"], x["run_attempt"]) for x in rows]
    if len(identities) != len(set(identities)):
        raise WriterError("Duplicate or contradictory receipt run provenance")
    return {"origin": rows[0], "resumptions": rows[1:]}


def _lineage(
    previous: dict[str, Any] | None,
    current: dict[str, Any] | None,
    *,
    pending: bool = False,
) -> dict[str, Any] | None:
    # Completed work is a different logical intent. Do not consume a future
    # recovery budget on ordinary issue edits; prior versions follow GitHub's
    # comment-history retention rather than an unbounded audit-store contract.
    provenance = (
        previous.get("provenance")
        if previous and previous["status"] != "completed"
        else None
    )
    if provenance is None:
        if pending and current is not None:
            raise WriterError(
                "Pending origin lacks hosted provenance; manual reconciliation required"
            )
        return (
            {"origin": copy.deepcopy(current), "resumptions": []} if current else None
        )
    result: dict[str, Any] = copy.deepcopy(provenance)
    if current is None:
        raise WriterError("Hosted receipt cannot resume without hosted provenance")
    rows = [result["origin"], *result["resumptions"]]
    if rows[-1] == current:
        return result
    if any(
        (x["run_id"], x["run_attempt"]) == (current["run_id"], current["run_attempt"])
        for x in rows
    ):
        raise WriterError("Repeated or contradictory hosted run provenance")
    if len(result["resumptions"]) >= MAX_RESUMPTIONS:
        raise WriterError(
            "Receipt provenance history exhausted; manual reconciliation required"
        )
    result["resumptions"].append(copy.deepcopy(current))
    return result


def _run_url(context: dict[str, Any]) -> str:
    return f"https://github.com/{context['repository']}/actions/runs/{context['run_id']}/attempts/{context['run_attempt']}"


def _plain(value: Any, limit: int = 500) -> str:
    try:
        return render_prose(value, limit)
    except ProseError:
        raise WriterError("Unsafe administrative rationale") from None


def _integer(value: Any) -> bool:
    return type(value) is int and value > 0


def _hash(value: Any) -> bool:
    return isinstance(value, str) and bool(HEX.fullmatch(value))


def _complete(issue: dict[str, Any]) -> bool:
    return all(
        issue.get("complete", {}).get(k) is True
        for k in ("content", "comments", "events", "hierarchy")
    )


def _state(issue: dict[str, Any]) -> dict[str, Any]:
    return {"type": issue["type"], "labels": sorted(issue["labels"])}


def _evidence_hash(issue: dict[str, Any], bot: str, *, hierarchy: bool = True) -> str:
    fields = {
        k: issue.get(k) for k in ("number", "id", "state", "title", "body", "complete")
    }
    fields["comments"] = [
        c for c in issue.get("comments", []) if owned_receipt(c, bot) is None
    ]
    if hierarchy:
        fields.update({k: issue.get(k) for k in ("parent", "ancestors", "subissues")})
    return canonical_hash(fields)


def _priority_events(
    issue: dict[str, Any], policy: dict[str, Any], watermark: int
) -> bool:
    return any(
        e["id"] > watermark
        and e["event"] in {"labeled", "unlabeled"}
        and e.get("label") in policy["priority_labels"]
        and e.get("actor") != policy["bot_login"]
        for e in issue["events"]
    )


def _human_since(issue: dict[str, Any], bot: str, watermark: int) -> bool:
    return any(e["id"] > watermark and e.get("actor") != bot for e in issue["events"])


def _operation(kind: str, value: str, stage: str) -> dict[str, Any]:
    result = {"kind": kind, "value": value, "stage": stage}
    return {"id": canonical_hash(result), **result}


def _receipt_name(value: Any) -> bool:
    return (
        isinstance(value, str)
        and bool(value.strip())
        and len(value) <= 100
        and not any(ord(c) < 32 for c in value)
    )


def _valid_operation(
    op: Any, policy: dict[str, Any], *, historical: bool = False
) -> bool:
    if not isinstance(op, dict) or set(op) != {"id", "kind", "value", "stage"}:
        return False
    kind, value, stage = op["kind"], op["value"], op["stage"]
    if not all(isinstance(x, str) for x in (kind, value, stage)):
        return False
    if op != _operation(kind, value, stage):
        return False
    # Completed operations from another policy are audit history, never an
    # executable intent. Their vocabulary may have been retired, but their
    # bounded shape, hash, operation kinds and stage restrictions still apply.
    if historical:
        if not _receipt_name(value):
            return False
        if kind == "type":
            return stage == "classify"
        return kind in {"label_add", "label_remove"} and (
            stage in {"classify", "organize"}
            or stage == "triage" and kind == "label_remove"
        )
    if kind == "type":
        return stage == "classify" and value in policy["types"]
    if kind not in {"label_add", "label_remove"}:
        return False
    if stage == "classify":
        return value in policy["classifier_labels"]
    if stage == "organize":
        return value in policy["priority_labels"]
    return bool(
        stage == "triage" and kind == "label_remove" and value == policy["triage_label"]
    )


def _validate_receipt_fields(
    value: dict[str, Any], issue: int, policy: dict[str, Any]
) -> dict[str, Any]:
    value = copy.deepcopy(value)
    value.setdefault(
        "provenance", None
    )  # parse legacy local receipts without inventing an origin
    kind = value.get("kind")
    if kind == "group":
        value.setdefault("review_context", None)
    keys = ISSUE_KEYS if kind == "issue" else GROUP_KEYS if kind == "group" else set()
    if (
        not keys
        or set(value) != keys
        or type(value.get("version")) is not int
        or value["version"] != 1
        or value["status"] not in STATUSES
        or value["repository"] != policy["repository"]
        or value["issue"] != issue
        or not _integer(value["issue"])
        or not _hash(value["policy_hash"])
    ):
        raise WriterError("Invalid authenticated operation receipt")
    value["provenance"] = _validate_provenance(
        value["provenance"], policy["repository"]
    )
    if kind == "issue":
        historical = (
            value["status"] == "completed"
            and value["policy_hash"] != canonical_hash(policy)
        )
        if (
            not _hash(value["source_fingerprint"])
            or not _hash(value["evidence_hash"])
            or value["fingerprint"] != ""
            and not _hash(value["fingerprint"])
            or type(value["event_watermark"]) is not int
            or value["event_watermark"] < 0
            or type(value["priority_owned"]) is not bool
            or type(value["classified"]) is not bool
            or value["priority_value"] is not None
            and (
                not _receipt_name(value["priority_value"])
                or not historical
                and value["priority_value"] not in policy["priority_labels"]
            )
            or not isinstance(value["before"], dict)
            or set(value["before"]) != {"type", "labels"}
            or value["before"]["type"] is not None
            and not isinstance(value["before"]["type"], str)
            or not isinstance(value["before"]["labels"], list)
            or len(value["before"]["labels"]) > 1000
            or any(
                not isinstance(x, str) or not x or len(x) > 100
                for x in value["before"]["labels"]
            )
            or len(value["before"]["labels"]) != len(set(value["before"]["labels"]))
            or not isinstance(value["operations"], list)
            or len(value["operations"]) > 222
            or not all(
                _valid_operation(x, policy, historical=historical)
                for x in value["operations"]
            )
            or not isinstance(value["completed"], list)
            or value["completed"]
            != [x["id"] for x in value["operations"][: len(value["completed"])]]
            or len(value["completed"]) > len(value["operations"])
            or value["status"] == "completed"
            and (
                not _hash(value["fingerprint"])
                or len(value["completed"]) != len(value["operations"])
            )
            or not isinstance(value["duplicates"], list)
            or len(value["duplicates"]) > 10
        ):
            raise WriterError("Invalid authenticated issue receipt")
        if any(
            _plain(value[k]) != value[k]
            for k in ("classification_rationale", "organization_rationale")
        ):
            raise WriterError("Noncanonical issue receipt rationale")
        for item in value["duplicates"]:
            if (
                not isinstance(item, dict)
                or set(item) != {"issue", "rationale"}
                or not _integer(item["issue"])
                or item["issue"] == issue
            ):
                raise WriterError("Invalid duplicate receipt")
            if _plain(item["rationale"]) != item["rationale"]:
                raise WriterError("Noncanonical duplicate receipt rationale")
        if (
            not isinstance(value["duplicate_baselines"], dict)
            or set(value["duplicate_baselines"])
            != {str(x["issue"]) for x in value["duplicates"]}
            or not all(_hash(x) for x in value["duplicate_baselines"].values())
        ):
            raise WriterError("Invalid duplicate comparison baseline receipt")
        if len({x["id"] for x in value["operations"]}) != len(value["operations"]):
            raise WriterError("Duplicate receipt operations")
        stage_order = {"classify": 0, "organize": 1, "triage": 2}
        if [stage_order[x["stage"]] for x in value["operations"]] != sorted(
            stage_order[x["stage"]] for x in value["operations"]
        ):
            raise WriterError("Invalid operation stage order")
        type_positions = [
            i for i, x in enumerate(value["operations"]) if x["kind"] == "type"
        ]
        if type_positions not in ([], [0]):
            raise WriterError("Native type must be verified before label changes")
        stages = [x["stage"] for x in value["operations"]]
        if "triage" in stages and (
            stages[-1] != "triage" or stages.count("triage") != 1
        ):
            raise WriterError("Invalid triage operation order")
    else:
        members = value["members"]
        if (
            not isinstance(members, list)
            or not policy["limits"]["min_group_size"]
            <= len(members)
            <= policy["limits"]["max_targets"]
            or not all(_integer(x) for x in members)
            or members != sorted(set(members))
            or issue != members[0]
            or value["parent"] is not None
            and (not _integer(value["parent"]) or value["parent"] in members)
            or (value["parent"] is None and value["parent_baseline"] is not None)
            or (value["parent"] is not None and not _hash(value["parent_baseline"]))
            or value["key"]
            != canonical_hash({"repository": policy["repository"], "members": members})
            or type(value["create_attempted"]) is not bool
            or not isinstance(value["completed"], list)
            or not set(value["completed"]) <= set(members)
            or len(value["completed"]) != len(set(value["completed"]))
            or value["status"] == "completed"
            and (value["parent"] is None or set(value["completed"]) != set(members))
            or not isinstance(value["evidence_hashes"], dict)
            or set(value["evidence_hashes"]) != {str(x) for x in members}
            or not all(_hash(x) for x in value["evidence_hashes"].values())
            or not isinstance(value["event_watermarks"], dict)
            or set(value["event_watermarks"]) != {str(x) for x in members}
            or not all(
                type(x) is int and x >= 0 for x in value["event_watermarks"].values()
            )
        ):
            raise WriterError("Invalid authenticated group receipt")
        if (
            _plain(value["summary"], 120) != value["summary"]
            or _plain(value["rationale"]) != value["rationale"]
        ):
            raise WriterError("Noncanonical group receipt rationale")
        _validate_group_review(value["review_context"], value, policy)
    return copy.deepcopy(value)


def _validate_receipt(
    value: dict[str, Any], issue: int, policy: dict[str, Any]
) -> dict[str, Any]:
    try:
        return _validate_receipt_fields(value, issue, policy)
    except (TypeError, KeyError, ValueError):
        raise WriterError("Invalid authenticated operation receipt") from None


def _receipts(
    issue: dict[str, Any], policy: dict[str, Any]
) -> list[tuple[int, dict[str, Any]]]:
    rows: list[tuple[int, dict[str, Any]]] = []
    for comment in issue["comments"]:
        value = owned_receipt(comment, policy["bot_login"])
        if value is not None:
            rows.append(
                (comment["id"], _validate_receipt(value, issue["number"], policy))
            )
        elif (
            comment.get("author") == policy["bot_login"]
            and comment.get("author_type") == "Bot"
            and str(comment.get("body", "")).startswith(RECEIPT_PREFIX)
        ):
            raise WriterError(
                "Unparseable authenticated receipt requires reconciliation"
            )
    return rows


def _issue_receipt(
    issue: dict[str, Any], policy: dict[str, Any]
) -> tuple[int | None, dict[str, Any] | None]:
    rows = [
        (cid, row) for cid, row in _receipts(issue, policy) if row["kind"] == "issue"
    ]
    if len(rows) > 1:
        raise WriterError("Ambiguous authenticated issue receipts")
    return rows[0] if rows else (None, None)


def _group_hash(issue: dict[str, Any], bot: str) -> str:
    """Ignore receipt edits and their incidental timestamps in hierarchy summaries."""
    issue = copy.deepcopy(issue)
    if issue.get("parent"):
        issue["parent"].pop("updated_at", None)
    for key in ("ancestors", "subissues"):
        for summary in issue.get(key, []):
            summary.pop("updated_at", None)
    return fingerprint(issue, bot)


def _summary_hash(issue: dict[str, Any]) -> str:
    return canonical_hash(
        {
            k: issue.get(k)
            for k in (
                "number",
                "id",
                "node_id",
                "state",
                "title",
                "body",
                "labels",
                "type",
                "author",
                "author_type",
                "created_at",
                "updated_at",
            )
        }
    )


def _candidate_hash(snapshot: dict[str, Any], row: dict[str, Any]) -> str:
    # Complete selected targets have independent body/comment/history hashes.
    # Their receipt-only updated_at changes add no evidence. Summary-only
    # candidates retain the timestamp as a conservative change signal.
    complete_targets = {i["number"] for i in snapshot["targets"] if _complete(i)}
    excluded = {*row["members"], row["parent"]}
    return canonical_hash(
        sorted(
            (
                i["number"],
                _summary_hash(
                    {**i, "updated_at": None} if i["number"] in complete_targets else i
                ),
            )
            for i in snapshot["candidates"]
            if i["number"] not in excluded
        )
    )


def _validate_group_review(
    review: Any, row: dict[str, Any], policy: dict[str, Any]
) -> None:
    if review is None:
        return  # legacy receipt cannot establish reviewed context retrospectively
    if (
        not isinstance(review, dict)
        or set(review)
        != {
            "targets",
            "candidates",
            "completeness",
            "member_summaries",
            "parent",
            "parent_summary",
        }
        or not isinstance(review["targets"], dict)
        or not 1 <= len(review["targets"]) <= policy["limits"]["max_targets"]
        or not all(
            isinstance(k, str) and re.fullmatch(r"[1-9][0-9]*", k) and _hash(v)
            for k, v in review["targets"].items()
        )
        or not {str(n) for n in row["members"]} <= set(review["targets"])
        or not _hash(review["candidates"])
        or not isinstance(review["completeness"], dict)
        or set(review["completeness"]) != {"open", "closed"}
        or any(type(v) is not bool for v in review["completeness"].values())
        or not isinstance(review["member_summaries"], dict)
        or set(review["member_summaries"])
        not in (set(), {str(n) for n in row["members"]})
        or not all(_hash(v) for v in review["member_summaries"].values())
        or any(
            review[k] is not None and not _hash(review[k])
            for k in ("parent", "parent_summary")
        )
        or row["status"] == "completed"
        and (
            len(review["member_summaries"]) != len(row["members"])
            or any(not _hash(review[k]) for k in ("parent", "parent_summary"))
        )
    ):
        raise WriterError("Invalid completed grouping context")


def _new_group_review(
    snapshot: dict[str, Any], row: dict[str, Any], bot: str
) -> dict[str, Any]:
    return {
        "targets": {
            str(i["number"]): _group_hash(i, bot)
            for i in snapshot["targets"]
            if i["number"] != row["parent"]
        },
        "candidates": _candidate_hash(snapshot, row),
        "completeness": copy.deepcopy(snapshot["completeness"]),
        "member_summaries": {},
        "parent": None,
        "parent_summary": None,
    }


def _group_unchanged(
    snapshot: dict[str, Any], row: dict[str, Any], policy: dict[str, Any]
) -> bool:
    review = row["review_context"]
    if review is None or row["policy_hash"] != snapshot["policy_hash"]:
        return False
    targets = {i["number"]: i for i in snapshot["targets"]}
    known = {i["number"]: i for i in snapshot["candidates"]}
    known.update(targets)
    if (
        snapshot["completeness"] != review["completeness"]
        or _candidate_hash(snapshot, row) != review["candidates"]
        or row["parent"] not in known
        or any(
            str(n) not in review["targets"]
            or _group_hash(i, policy["bot_login"]) != review["targets"][str(n)]
            for n, i in targets.items()
            if n != row["parent"]
        )
        or any(
            n not in known
            or n not in targets
            and _summary_hash(known[n]) != review["member_summaries"][str(n)]
            for n in row["members"]
        )
    ):
        return False
    parent = known[row["parent"]]
    return bool(
        _group_hash(parent, policy["bot_login"]) == review["parent"]
        if row["parent"] in targets
        else _summary_hash(parent) == review["parent_summary"]
    )


def eligible_snapshot(
    snapshot: dict[str, Any], policy: dict[str, Any], *, takeover: bool = False,
    suppressed: set[int] | None = None,
) -> dict[str, Any]:
    """Filter paid inference targets without mutating original recovery evidence.

    Pending intents bypass fresh inference. Group mode keeps complete membership
    context; unchanged classification receipts do not hide possible group members.
    A completed group can suppress inference only for its recorded bounded target,
    candidate, policy and parent context. Uncollected conversation is not covered;
    actual actions still perform their live parent/recovery guards.
    A trusted manual takeover reconsiders completed work, but never a held issue.
    """
    policy = validate_policy(policy)
    validate_snapshot(snapshot, policy)
    out = copy.deepcopy(snapshot)
    if not policy["enabled"]:
        out["targets"] = []
        return out
    if snapshot["mode"] == "group":
        out["targets"] = [
            i for i in out["targets"] if policy["hold_label"] not in i["labels"]
        ]
        group_rows = [row for i in out["targets"] for _, row in _receipts(i, policy)]
        if (
            any(row["status"] != "completed" for row in group_rows)
            or not takeover
            and any(
                row["kind"] == "group" and _group_unchanged(out, row, policy)
                for row in group_rows
            )
        ):
            out["targets"] = []
        return out
    targets: list[dict[str, Any]] = []
    for issue in out["targets"]:
        if policy["hold_label"] in issue["labels"]:
            continue
        if not takeover and issue["number"] in (suppressed or set()):
            continue
        rows = _receipts(issue, policy)
        if any(row["status"] != "completed" for _, row in rows):
            continue
        _, previous = _issue_receipt(issue, policy)
        if (
            not takeover
            and previous
            and previous["policy_hash"] == out["policy_hash"]
            and previous["fingerprint"] == issue["fingerprint"]
        ):
            continue
        targets.append(issue)
    out["targets"] = targets
    return out


def needs_apply(
    snapshot: dict[str, Any], policy: dict[str, Any], *, takeover: bool = False,
    suppressed: set[int] | None = None,
) -> bool:
    """Whether a writer job is needed, including pending-only reconciliation."""
    policy = validate_policy(policy)
    validate_snapshot(snapshot, policy)
    if not policy["enabled"]:
        return False
    for issue in snapshot["targets"]:
        if policy["hold_label"] in issue["labels"]:
            continue
        if any(row["status"] != "completed" for _, row in _receipts(issue, policy)):
            return True
    if snapshot["mode"] == "group":
        return bool(
            sum(
                _complete(i) and policy["hold_label"] not in i["labels"]
                for i in eligible_snapshot(snapshot, policy, takeover=takeover, suppressed=suppressed)[
                    "targets"
                ]
            )
            >= policy["limits"]["min_group_size"]
        )
    return bool(eligible_snapshot(snapshot, policy, takeover=takeover, suppressed=suppressed)["targets"])


def _body(row: dict[str, Any], policy: dict[str, Any]) -> str:
    if row["kind"] == "issue":
        def display(name: Any) -> str:
            return re.sub(r"[@<>`\[\]\\]", "", str(name))

        sentences = []
        for stage, rationale in (
            ("classify", "classification_rationale"),
            ("organize", "organization_rationale"),
        ):
            operations = [op for op in row["operations"] if op["stage"] == stage]
            changes = []
            for kind, verb in (("label_add", "Added"), ("label_remove", "removed")):
                names = [display(op["value"]) for op in operations if op["kind"] == kind]
                if names:
                    changes.append(f"{verb} {', '.join(names)}")
            changes.extend(
                f"type {display(op['value'])}"
                for op in operations
                if op["kind"] == "type"
            )
            if changes:
                text = "; ".join(changes)
                sentences.append(f"{text[0].upper() + text[1:]} — {row[rationale]}")
        if any(op["stage"] == "triage" for op in row["operations"]):
            sentences.append(f"Removed {display(policy['triage_label'])} after classification.")
        if row["duplicates"]:
            sentences.extend(
                f"Related duplicate #{x['issue']} — {x['rationale']}"
                for x in row["duplicates"]
            )
        # This fallback is only for historical no-op receipts being recovered;
        # fresh no-op decisions never publish a receipt.
        narrative = " ".join(sentences) or "Review completed without metadata changes."
    else:
        parent = f"#{row['parent']}" if row["parent"] else "a neutral tracking parent"
        narrative = (
            f"Related reports grouped under {parent}: "
            + ", ".join(f"#{n}" for n in row["members"])
            + ". "
            + row["rationale"]
        )
    if row["status"] != "completed":
        narrative = "Queue maintenance pending verification."
    raw = json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    raw = raw.replace("<", "\\u003c").replace(">", "\\u003e")
    if len(raw) > 30000:
        raise WriterError("Operation receipt exceeds size budget")
    return str(RECEIPT_PREFIX + raw + "\n-->\n" + narrative)


def _save(
    github: GitHub, policy: dict[str, Any], row: dict[str, Any], comment_id: int | None
) -> int:
    _validate_receipt(row, row["issue"], policy)
    body = _body(row, policy)
    if comment_id is None:
        comments = github.comments(row["issue"], policy["limits"]["max_comments"])
        if (
            not comments.complete
            or len(comments.items) >= policy["limits"]["max_comments"]
        ):
            raise WriterError("Operation receipt budget exhausted")
        raw = github.request(
            "POST", f"{github.prefix}/issues/{row['issue']}/comments", {"body": body}
        )
        if not isinstance(raw, dict) or not _integer(raw.get("id")):
            raise WriterError(
                "Receipt creation response invalid; reconcile before retry"
            )
        comment_id = raw["id"]
    else:
        github.request(
            "PATCH", f"{github.prefix}/issues/comments/{comment_id}", {"body": body}
        )
    raw = github.request("GET", f"{github.prefix}/issues/comments/{comment_id}")
    if (
        not isinstance(raw, dict)
        or raw.get("body") != body
        or raw.get("user", {}).get("login") != policy["bot_login"]
        or raw.get("user", {}).get("type") != "Bot"
    ):
        raise WriterError("Receipt readback failed; reconciliation required")
    return comment_id


def _priority_owned(
    issue: dict[str, Any],
    policy: dict[str, Any],
    previous: dict[str, Any] | None,
    takeover: bool,
) -> bool:
    if not issue["complete"].get("events"):
        return False
    if takeover:
        return True
    current = sorted(set(issue["labels"]) & set(policy["priority_labels"]))
    if previous:
        return bool(
            previous["policy_hash"] == canonical_hash(policy)
            and previous["priority_owned"]
            and current
            == ([previous["priority_value"]] if previous["priority_value"] else [])
            and not _priority_events(issue, policy, previous["event_watermark"])
        )
    return not current and not _priority_events(issue, policy, 0)


def _plan_issue(
    issue: dict[str, Any],
    decision: dict[str, Any],
    policy: dict[str, Any],
    previous: dict[str, Any] | None,
    takeover: bool,
) -> dict[str, Any]:
    classification, organizer = decision["classifier"], decision["organizer"]
    operations: list[dict[str, Any]] = []
    labels = set(issue["labels"])
    owned = _priority_owned(issue, policy, previous, takeover)
    if not classification["abstain"]:
        if issue["type"] != classification["type"]:
            operations.append(_operation("type", classification["type"], "classify"))
        desired = set(classification["labels"])
        operations.extend(
            _operation("label_add", x, "classify") for x in sorted(desired - labels)
        )
        operations.extend(
            _operation("label_remove", x, "classify")
            for x in sorted((labels & set(policy["classifier_labels"])) - desired)
        )
        if organizer and not organizer["abstain"] and organizer["priority"] and owned:
            current = labels & set(policy["priority_labels"])
            operations.extend(
                _operation("label_remove", x, "organize")
                for x in sorted(current - {organizer["priority"]})
            )
            if organizer["priority"] not in current:
                operations.append(
                    _operation("label_add", organizer["priority"], "organize")
                )
        if policy["triage_label"] in labels:
            operations.append(
                _operation("label_remove", policy["triage_label"], "triage")
            )
    current_priority = sorted(labels & set(policy["priority_labels"]))
    priority_value = current_priority[0] if len(current_priority) == 1 else None
    if organizer and not organizer["abstain"] and organizer["priority"] and owned:
        priority_value = organizer["priority"]
    return {
        "version": 1,
        "kind": "issue",
        "provenance": None,
        "status": "pending",
        "repository": policy["repository"],
        "issue": issue["number"],
        "policy_hash": canonical_hash(policy),
        "source_fingerprint": issue["fingerprint"],
        "fingerprint": "",
        "evidence_hash": _evidence_hash(issue, policy["bot_login"]),
        "event_watermark": issue["event_watermark"],
        "before": _state(issue),
        "operations": operations,
        "completed": [],
        "priority_owned": owned,
        "priority_value": priority_value,
        "classification_rationale": _plain(classification["rationale"]),
        "classified": not classification["abstain"],
        "organization_rationale": _plain(organizer["rationale"])
        if organizer and owned
        else "Priority left unchanged."
        if not owned
        else "Priority review abstained.",
        "duplicate_baselines": {},
        "duplicates": [
            {"issue": x["issue"], "rationale": _plain(x["rationale"])}
            for x in (
                organizer["duplicates"]
                if organizer and not organizer["abstain"]
                else []
            )
        ],
    }


def _states(row: dict[str, Any]) -> list[dict[str, Any]]:
    state = copy.deepcopy(row["before"])
    result = [copy.deepcopy(state)]
    for op in row["operations"]:
        if op["kind"] == "type":
            state["type"] = op["value"]
        else:
            labels = set(state["labels"])
            if op["kind"] == "label_add":
                labels.add(op["value"])
            else:
                labels.discard(op["value"])
            state["labels"] = sorted(labels)
        result.append(copy.deepcopy(state))
    return result


def _fresh_intent(
    github: GitHub, policy: dict[str, Any], row: dict[str, Any]
) -> tuple[dict[str, Any], int]:
    issue = read_issue(github, policy, row["issue"])
    if (
        (row["operations"] and not _complete(issue))
        or policy["hold_label"] in issue["labels"]
        or row["policy_hash"] != canonical_hash(policy)
        or _evidence_hash(issue, policy["bot_login"]) != row["evidence_hash"]
        or _human_since(issue, policy["bot_login"], row["event_watermark"])
    ):
        raise WriterError("Pending intent needs manual reconciliation")
    states = _states(row)
    count = len(row["completed"])
    matches = [i for i, state in enumerate(states) if state == _state(issue)]
    if len(matches) != 1 or matches[0] not in {count, count + 1}:
        raise WriterError("Pending operation outcome needs manual reconciliation")
    return issue, matches[0]


def _execute_issue(
    github: GitHub,
    policy: dict[str, Any],
    row: dict[str, Any],
    comment_id: int,
    stats: dict[str, Any],
) -> dict[str, Any]:
    _verify_reserved_duplicates(github, policy, row)
    issue, observed = _fresh_intent(github, policy, row)
    if observed != len(row["completed"]):
        stats["verified_operations"] += observed - len(row["completed"])
        row["completed"] = [x["id"] for x in row["operations"][:observed]]
        _save(github, policy, row, comment_id)
    while len(row["completed"]) < len(row["operations"]):
        issue, observed = _fresh_intent(github, policy, row)
        if observed != len(row["completed"]):
            raise WriterError("Concurrent operation outcome requires reconciliation")
        op = row["operations"][observed]
        if op["kind"] == "type":
            github.request(
                "PATCH", f"{github.prefix}/issues/{row['issue']}", {"type": op["value"]}
            )
        elif op["kind"] == "label_add":
            github.request(
                "POST",
                f"{github.prefix}/issues/{row['issue']}/labels",
                {"labels": [op["value"]]},
            )
        else:
            github.request(
                "DELETE",
                f"{github.prefix}/issues/{row['issue']}/labels/{urllib.parse.quote(op['value'], safe='')}",
            )
        issue, observed_after = _fresh_intent(github, policy, row)
        if observed_after != observed + 1:
            raise WriterError(
                "Metadata readback failed; pending reconciliation required"
            )
        row["completed"].append(op["id"])
        stats["verified_operations"] += 1
        _save(github, policy, row, comment_id)
    issue, _ = _fresh_intent(github, policy, row)
    _verify_reserved_duplicates(github, policy, row)
    row["status"] = "completed"
    row["fingerprint"] = fingerprint(issue, policy["bot_login"])
    row["event_watermark"] = issue["event_watermark"]
    _save(github, policy, row, comment_id)
    return issue


def _policy_guard(github: GitHub, policy: dict[str, Any]) -> None:
    live, _ = github.load_default_policy()
    if canonical_hash(live) != canonical_hash(policy) or not live["enabled"]:
        raise WriterError("Trusted repository policy changed or is disabled")
    labels, types = (
        github.paginate(github.prefix + "/labels", 1000),
        github.paginate(github.prefix + "/issue-types", 100),
    )
    if (
        not labels.complete
        or not types.complete
        or not set(policy["labels"]) <= {x.get("name") for x in labels.items}
        or not set(policy["types"]) <= {x.get("name") for x in types.items}
    ):
        raise WriterError("Live repository taxonomy is incomplete or changed")


def _same_summary(current: dict[str, Any], original: dict[str, Any]) -> bool:
    return all(
        current.get(k) == original.get(k)
        for k in ("number", "id", "state", "title", "body", "labels", "type")
    )


def _comparison_hash(issue: dict[str, Any], bot: str) -> str:
    # Parent links/events legitimately change while grouping. Purpose, metadata
    # and non-receipt conversation remain bound to the reserved evidence.
    value = {
        k: issue.get(k)
        for k in (
            "number",
            "id",
            "state",
            "title",
            "body",
            "labels",
            "type",
            "complete",
        )
    }
    value["comments"] = [
        c for c in issue.get("comments", []) if owned_receipt(c, bot) is None
    ]
    return canonical_hash(value)


def _verify_reserved_duplicates(
    github: GitHub, policy: dict[str, Any], row: dict[str, Any]
) -> None:
    for item in row["duplicates"]:
        fresh = read_issue(github, policy, item["issue"])
        if _comparison_hash(fresh, policy["bot_login"]) != row[
            "duplicate_baselines"
        ].get(str(item["issue"])):
            raise WriterError(
                "Reserved duplicate comparison changed; reconciliation required"
            )


def _verify_duplicates(
    github: GitHub,
    policy: dict[str, Any],
    row: dict[str, Any],
    snapshot: dict[str, Any],
) -> None:
    known = {x["number"]: x for x in snapshot["candidates"] + snapshot["targets"]}
    for item in row["duplicates"]:
        fresh = read_issue(github, policy, item["issue"])
        if item["issue"] not in known or not _same_summary(fresh, known[item["issue"]]):
            raise WriterError("Duplicate comparison became stale")
        row["duplicate_baselines"][str(item["issue"])] = _comparison_hash(
            fresh, policy["bot_login"]
        )


def _group_marker(key: str) -> str:
    return "<!-- issue-queue-group:v1:" + key + " -->"


def _discover_parent(github: GitHub, policy: dict[str, Any], key: str) -> int | None:
    rows = github.issue_window("open", 200, 0)
    if not rows.complete:
        raise WriterError("Parent discovery incomplete; manual reconciliation required")
    matches = [
        x["number"]
        for x in rows.items
        if x.get("user", {}).get("login") == policy["bot_login"]
        and x.get("user", {}).get("type") == "Bot"
        and _group_marker(key) in (x.get("body") or "")
    ]
    if len(matches) > 1:
        raise WriterError("Multiple reserved parents require reconciliation")
    return matches[0] if matches else None


def _group_member(
    github: GitHub, policy: dict[str, Any], row: dict[str, Any], number: int
) -> dict[str, Any]:
    issue = read_issue(github, policy, number)
    if (
        not _complete(issue)
        or issue["state"] != "open"
        or policy["hold_label"] in issue["labels"]
        or issue["subissues"]
        or _evidence_hash(issue, policy["bot_login"], hierarchy=False)
        != row["evidence_hashes"][str(number)]
        or _human_since(
            issue, policy["bot_login"], row["event_watermarks"][str(number)]
        )
    ):
        raise WriterError("Group member changed; reconciliation required")
    return issue


def _group_parent(
    github: GitHub,
    policy: dict[str, Any],
    row: dict[str, Any],
    *,
    verify_baseline: bool = True,
) -> dict[str, Any]:
    parent = read_issue(github, policy, row["parent"])
    if (
        not _complete(parent)
        or parent["state"] != "open"
        or policy["hold_label"] in parent["labels"]
        or len(parent["ancestors"]) >= 7
    ):
        raise WriterError("Parent hierarchy is unavailable or too deep")
    if (
        verify_baseline
        and _comparison_hash(parent, policy["bot_login"]) != row["parent_baseline"]
    ):
        raise WriterError("Reserved parent comparison changed; reconciliation required")
    if set(row["members"]) & {x["number"] for x in parent["ancestors"]}:
        raise WriterError("Group hierarchy cycle refused")
    additions = sum(
        _group_member(github, policy, row, n)["parent"] is None for n in row["members"]
    )
    if len(parent["subissues"]) + additions > 100:
        raise WriterError("Parent child capacity exceeded")
    return parent


def _new_parent_data(row: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    body = (
        "Tracks reports with similar reported symptoms.\n\nReports: "
        + ", ".join(f"#{n}" for n in row["members"])
        + ".\n\n"
        + _group_marker(row["key"])
    )
    data: dict[str, Any] = {
        "title": "Related reports: " + row["summary"],
        "body": body,
        "labels": ["epic"] if "epic" in policy["classifier_labels"] else [],
    }
    if "Task" in policy["types"]:
        data["type"] = "Task"
    return data


def _reserved_new_parent(
    github: GitHub, policy: dict[str, Any], row: dict[str, Any]
) -> dict[str, Any]:
    parent = _group_parent(github, policy, row, verify_baseline=False)
    expected = _new_parent_data(row, policy)
    _receipts(parent, policy)
    if (
        parent.get("author") != policy["bot_login"]
        or parent.get("author_type") != "Bot"
        or any(parent[k] != expected[k] for k in ("title", "body"))
        or parent["labels"] != sorted(expected["labels"])
        or parent["type"] != expected.get("type")
        or any(
            owned_receipt(c, policy["bot_login"]) is None for c in parent["comments"]
        )
        or any(
            e.get("actor") != policy["bot_login"] or e.get("actor_type") != "Bot"
            for e in parent["events"]
        )
    ):
        raise WriterError("Reserved new parent changed; reconciliation required")
    return parent


def _pending_guard(
    github: GitHub, policy: dict[str, Any], row: dict[str, Any]
) -> dict[str, Any] | None:
    """The same read-only recovery checks for previews and resumption attribution.

    Discovery may identify a lost-response parent, but only a private row copy is
    used. No adoption, receipt updates, parent creation or issue mutations occur.
    """
    if row["kind"] == "issue":
        _verify_reserved_duplicates(github, policy, row)
        return _fresh_intent(github, policy, row)[0]
    if row["policy_hash"] != canonical_hash(policy):
        raise WriterError(
            "Pending group policy changed; manual reconciliation required"
        )
    members = [_group_member(github, policy, row, n) for n in row["members"]]
    if row["parent"] is not None:
        _group_parent(github, policy, row)
        return None
    discovered = _discover_parent(github, policy, row["key"])
    if discovered is not None:
        prospective = copy.deepcopy(row)
        prospective["parent"] = discovered
        _reserved_new_parent(github, policy, prospective)
    elif row["create_attempted"]:
        raise WriterError("Unknown parent creation outcome requires reconciliation")
    elif any(i["parent"] for i in members):
        raise WriterError("Existing parent context changed; reconciliation required")
    return None


def _execute_group(
    github: GitHub,
    policy: dict[str, Any],
    row: dict[str, Any],
    comment_id: int,
    stats: dict[str, Any],
    relationships: list[dict[str, Any]],
) -> None:
    if row["policy_hash"] != canonical_hash(policy):
        raise WriterError(
            "Pending group policy changed; manual reconciliation required"
        )
    members = [_group_member(github, policy, row, n) for n in row["members"]]
    if row["parent"] is None:
        existing = {x["parent"]["number"] for x in members if x["parent"]}
        discovered = _discover_parent(github, policy, row["key"])
        if discovered is not None:
            row["parent"] = discovered
        elif row["create_attempted"]:
            raise WriterError("Unknown parent creation outcome requires reconciliation")
        elif existing:
            # Known common parents are reserved before the initial intent. A
            # newly observed parent cannot supply a missing historical baseline.
            raise WriterError(
                "Existing parent context changed; reconciliation required"
            )
        else:
            row["create_attempted"] = True
            _save(github, policy, row, comment_id)
            created = github.request(
                "POST", github.prefix + "/issues", _new_parent_data(row, policy)
            )
            if not isinstance(created, dict) or not _integer(created.get("number")):
                raise WriterError(
                    "Unknown parent creation outcome requires reconciliation"
                )
            row["parent"] = created["number"]
        # A successful POST or matching creation marker does not authorize
        # adopting later edits. Validate the full intended initial state before
        # capturing a baseline, including history when values were restored.
        parent = _reserved_new_parent(github, policy, row)
        row["parent_baseline"] = _comparison_hash(parent, policy["bot_login"])
        _save(github, policy, row, comment_id)
    _group_parent(github, policy, row)
    reviewed_members: dict[int, tuple[str, str]] = {}
    reserved = {item["member"]: item for item in relationships}
    for number in row["members"]:
        issue = _group_member(github, policy, row, number)
        if _group_relationship(issue, row["parent"]) != reserved[number]:
            raise WriterError(
                "Prepared member relationship changed; reconciliation required"
            )
        if issue["parent"] is None:
            _group_parent(github, policy, row)
            github.request(
                "POST",
                f"{github.prefix}/issues/{row['parent']}/sub_issues",
                {"sub_issue_id": issue["id"], "replace_parent": False},
            )
            issue = _group_member(github, policy, row, number)
            if not issue["parent"] or issue["parent"]["number"] != row["parent"]:
                raise WriterError("Subissue readback requires reconciliation")
        # Existing other parents retain ownership. Fixed references in the
        # receipt create backlinks without rewriting those parent relationships.
        reviewed_members[number] = (
            _group_hash(issue, policy["bot_login"]),
            _summary_hash(issue),
        )
        if number not in row["completed"]:
            row["completed"].append(number)
            stats["verified_operations"] += 1
            _save(github, policy, row, comment_id)
    parent = _group_parent(github, policy, row)
    if row["review_context"] is not None:
        review = row["review_context"]
        for number, (evidence, summary) in reviewed_members.items():
            review["targets"][str(number)] = evidence
            review["member_summaries"][str(number)] = summary
        review["parent"] = _group_hash(parent, policy["bot_login"])
        review["parent_summary"] = _summary_hash(parent)
    row["status"] = "completed"
    _save(github, policy, row, comment_id)


def _plan_group(
    group: dict[str, Any], issues: dict[int, dict[str, Any]], policy: dict[str, Any]
) -> dict[str, Any]:
    members = sorted(group["members"])
    parent = group["parent"]
    existing = {issues[n]["parent"]["number"] for n in members if issues[n]["parent"]}
    if parent is None and len(existing) == 1:
        parent = existing.pop()
    return {
        "version": 1,
        "kind": "group",
        "review_context": None,
        "provenance": None,
        "status": "pending",
        "repository": policy["repository"],
        "issue": members[0],
        "policy_hash": canonical_hash(policy),
        "key": canonical_hash({"repository": policy["repository"], "members": members}),
        "members": members,
        "parent": parent,
        "parent_baseline": None,
        "summary": _plain(group["summary"], 120),
        "rationale": _plain(group["rationale"]),
        "evidence_hashes": {
            str(n): _evidence_hash(issues[n], policy["bot_login"], hierarchy=False)
            for n in members
        },
        "event_watermarks": {str(n): issues[n]["event_watermark"] for n in members},
        "completed": [],
        "create_attempted": False,
    }


def _group_relationship(
    issue: dict[str, Any], group_parent: int | None
) -> dict[str, Any]:
    """Final relationship: the reserved group, or an exact retained other parent.

    Already attached and not-yet-attached members share one outcome, so our own
    completed prefix is bookkeeping rather than a different reviewed effect.
    """
    current = issue["parent"]["number"] if issue["parent"] else None
    return {
        "member": issue["number"],
        "retained_parent": current
        if current is not None and current != group_parent
        else None,
    }


def _prepare_group_relationships(
    github: GitHub, policy: dict[str, Any], row: dict[str, Any]
) -> list[dict[str, Any]]:
    parent = row["parent"]
    if parent is None:
        discovered = _discover_parent(github, policy, row["key"])
        if discovered is not None:
            prospective = copy.deepcopy(row)
            prospective["parent"] = discovered
            _reserved_new_parent(github, policy, prospective)
            parent = discovered
    return [
        _group_relationship(_group_member(github, policy, row, number), parent)
        for number in sorted(row["members"])
    ]


def _actions_digest(
    policy: dict[str, Any], snapshot: dict[str, Any], prepared: list[dict[str, Any]]
) -> str:
    """Canonical effective effects, excluding explanatory receipt prose/bookkeeping."""
    effects: list[dict[str, Any]] = []
    managed = (
        set(policy["classifier_labels"])
        | set(policy["priority_labels"])
        | {policy["triage_label"]}
    )
    for item in prepared:
        row = item["row"]
        if row["kind"] == "issue":
            final = _states(row)[-1]
            effects.append(
                {
                    "kind": "issue",
                    "issue": row["issue"],
                    "classified": row["classified"],
                    "type": final["type"],
                    "labels": sorted(set(final["labels"]) & managed),
                    "operations": sorted(
                        (
                            {k: op[k] for k in ("kind", "value", "stage")}
                            for op in row["operations"]
                        ),
                        key=lambda op: (op["stage"], op["kind"], op["value"]),
                    ),
                    "duplicates": sorted(x["issue"] for x in row["duplicates"]),
                }
            )
        else:
            creation = row["parent"] is None or row["create_attempted"]
            effects.append(
                {
                    "kind": "group",
                    "members": sorted(row["members"]),
                    "parent": None if creation else row["parent"],
                    "new_parent": _new_parent_data(row, policy) if creation else None,
                    "relationships": item["relationships"],
                }
            )
    effects.sort(key=lambda value: canonical_hash(value))
    return canonical_hash(
        {
            "version": 1,
            "repository": policy["repository"],
            "policy_hash": canonical_hash(policy),
            "targets": sorted(x["number"] for x in snapshot["targets"]),
            "effects": effects,
        }
    )


def _advance_comparisons(
    completed: dict[str, Any],
    verified: dict[str, Any],
    later: list[dict[str, Any]],
    policy: dict[str, Any],
) -> None:
    """Advance only exact reservations for this batch's verified own mutation."""
    key = str(completed["row"]["issue"])
    for item in later:
        row = item["row"]
        if row["kind"] != "issue" or key not in row["duplicate_baselines"]:
            continue
        if row["duplicate_baselines"][key] != completed["comparison_before"]:
            raise WriterError("Conflicting prepared duplicate reservation")
        row["duplicate_baselines"][key] = _comparison_hash(
            verified, policy["bot_login"]
        )


def apply(
    github: GitHub,
    policy: dict[str, Any],
    snapshot: dict[str, Any],
    bundle: dict[str, Any],
    *,
    preview: bool = False,
    takeover: bool = False,
    actor: str | None = None,
    provenance: dict[str, Any] | None = None,
    expected_actions_digest: str = "",
    suppressed: set[int] | None = None,
) -> dict[str, Any]:
    """Apply bounded validated decisions, or preview with zero write endpoints.

    Always pass the original collection snapshot, including pending receipts.
    Inference receives ``eligible_snapshot(original, policy, takeover=...)``.
    Pending-only runs use the resulting empty valid bundle without model calls.
    Hosted callers must supply ``hosted_provenance(repository)`` separately from
    the bundle; it must match the current verified runtime/job context. Local
    callers explicitly leave provenance absent and cannot resume hosted intents.
    """
    policy = validate_policy(policy)
    if (
        type(expected_actions_digest) is not str
        or expected_actions_digest
        and not HEX.fullmatch(expected_actions_digest)
    ):
        raise WriterError("Invalid expected actions digest")
    if github.repository != policy["repository"]:
        raise WriterError("Writer repository mismatch")
    context = hosted_provenance(policy["repository"])
    if provenance is not None:
        _context(provenance, policy["repository"])
    if provenance != context:
        raise WriterError(
            "Writer hosted provenance does not match trusted runtime context"
        )
    eligible = eligible_snapshot(snapshot, policy, takeover=takeover, suppressed=suppressed)
    validated = validate_bundle(bundle, eligible, policy)
    result: dict[str, Any] = {
        "processed": 0,
        "changed": 0,
        "abstained": 0,
        "skipped_closed": 0,
        "failed": 0,
        "resumed": 0,
        "would_change": 0,
        "verified_operations": 0,
        "uncertain_outcome": False,
        "preview": preview,
        "usage": copy.deepcopy(validated["usage"]),
    }
    if not policy["enabled"]:
        return result
    try:
        _policy_guard(github, policy)
        if takeover:
            if not isinstance(actor, str) or not re.fullmatch(
                r"[A-Za-z0-9-]{1,39}", actor
            ):
                raise WriterError("Manual takeover requires a verified operator")
            permission = github.request(
                "GET", f"{github.prefix}/collaborators/{actor}/permission"
            )
            if not isinstance(permission, dict) or permission.get("permission") not in {
                "admin",
                "maintain",
                "write",
            }:
                raise WriterError("Manual takeover permission refused")
        pending_keys: set[str] = set()
        prepared: list[dict[str, Any]] = []
        for original in snapshot["targets"]:
            if policy["hold_label"] in original["labels"]:
                continue
            for cid, row in _receipts(original, policy):
                if row["status"] == "completed":
                    continue
                lineage = _lineage(row, context, pending=True)
                fresh = _pending_guard(github, policy, row)
                if row["kind"] == "group":
                    pending_keys.add(row["key"])
                    if row["create_attempted"] and row["parent"] is not None:
                        _reserved_new_parent(github, policy, row)
                changed_lineage = lineage != row["provenance"]
                row["provenance"] = lineage
                prepared.append(
                    {
                        "row": row,
                        "cid": cid,
                        "pending": True,
                        "lineage_changed": changed_lineage,
                        "comparison_before": _comparison_hash(
                            fresh, policy["bot_login"]
                        )
                        if fresh is not None
                        else None,
                        "relationships": _prepare_group_relationships(
                            github, policy, row
                        )
                        if row["kind"] == "group"
                        else None,
                    }
                )
        originals = {x["number"]: x for x in eligible["targets"]}
        for decision in validated["decisions"]:
            number = decision["issue"]
            original = originals[number]
            fresh = read_issue(github, policy, number)
            if fresh["fingerprint"] != original["fingerprint"]:
                if fresh["state"] == "closed" and decision["classifier"]["abstain"]:
                    # A validated classifier abstention has no organizer or
                    # metadata/link intent. Nothing can be applied or replayed.
                    # Keep receipt validation strict even on this no-write path.
                    _receipts(fresh, policy)
                    result["processed"] += 1
                    result["abstained"] += 1
                    result["skipped_closed"] += 1
                    continue
                raise WriterError("Collected issue is stale")
            result["processed"] += 1
            if policy["hold_label"] in fresh["labels"]:
                result["abstained"] += 1
                continue
            issue_cid, previous = _issue_receipt(fresh, policy)
            row = _plan_issue(fresh, decision, policy, previous, takeover)
            # No metadata/link change needs a public intent or completion comment.
            # Pending receipts were prepared above and still run their recovery path.
            if not row["operations"] and not row["duplicates"]:
                if not row["classified"]:
                    result["abstained"] += 1
                continue
            row["provenance"] = _lineage(previous, context)
            _verify_duplicates(github, policy, row, snapshot)
            prepared.append(
                {
                    "row": row,
                    "cid": issue_cid,
                    "pending": False,
                    "lineage_changed": False,
                    "comparison_before": _comparison_hash(fresh, policy["bot_login"]),
                }
            )
        for group in validated["groups"]:
            numbers = sorted(group["members"])
            key = canonical_hash(
                {"repository": policy["repository"], "members": numbers}
            )
            if key in pending_keys:
                continue
            issues = {n: read_issue(github, policy, n) for n in numbers}
            if any(
                issues[n]["fingerprint"] != originals[n]["fingerprint"] for n in numbers
            ):
                raise WriterError("Collected group is stale")
            anchor = issues[numbers[0]]
            old = [
                (cid, r)
                for cid, r in _receipts(anchor, policy)
                if r["kind"] == "group" and r["key"] == key
            ]
            if len(old) > 1:
                raise WriterError("Ambiguous group receipts require reconciliation")
            if old and old[0][1]["status"] == "completed":
                continue
            row = _plan_group(group, issues, policy)
            row["review_context"] = _new_group_review(
                eligible, row, policy["bot_login"]
            )
            row["provenance"] = _lineage(None, context)
            # Refuse structural errors before publishing even an intent comment.
            if row["parent"] is not None:
                parent = _group_parent(github, policy, row, verify_baseline=False)
                known = {
                    x["number"]: x for x in snapshot["candidates"] + snapshot["targets"]
                }
                for member in issues.values():
                    if member["parent"] and member["parent"]["number"] not in known:
                        known[member["parent"]["number"]] = member["parent"]
                if row["parent"] not in known or not _same_summary(
                    parent, known[row["parent"]]
                ):
                    raise WriterError("Collected parent is stale")
                row["parent_baseline"] = _comparison_hash(parent, policy["bot_login"])
            else:
                for n in numbers:
                    _group_member(github, policy, row, n)
            result["processed"] += 1
            prepared.append(
                {
                    "row": row,
                    "cid": old[0][0] if old else None,
                    "pending": False,
                    "lineage_changed": False,
                    "comparison_before": None,
                    "relationships": _prepare_group_relationships(github, policy, row),
                }
            )
        result["actions_digest"] = _actions_digest(policy, snapshot, prepared)
        if (
            expected_actions_digest
            and expected_actions_digest != result["actions_digest"]
        ):
            result["actions_digest_mismatch"] = True
            raise WriterError("Reviewed effective actions changed")
        if preview:
            result["would_change"] = len(prepared)
            return result
        for index, item in enumerate(prepared):
            row = item["row"]
            cid = item["cid"]
            if not item["pending"] or item["lineage_changed"]:
                cid = _save(github, policy, row, cid)
            if row["kind"] == "issue":
                verified = _execute_issue(github, policy, row, cid, result)
                _advance_comparisons(item, verified, prepared[index + 1 :], policy)
                if not row["classified"]:
                    result["abstained"] += 1
            else:
                _execute_group(github, policy, row, cid, result, item["relationships"])
            if item["pending"]:
                result["processed"] += 1
                result["resumed"] += 1
            result["changed"] += 1
    except (GitHubError, CollectionError, WriterError) as exc:
        result["failed"] += 1
        result["uncertain_outcome"] = isinstance(exc, GitHubError)
        message = (
            str(exc)
            if isinstance(exc, WriterError)
            else "GitHub operation failed; pending reconciliation may be required"
        )
        raise WriterError(message, copy.deepcopy(result)) from None
    return result
