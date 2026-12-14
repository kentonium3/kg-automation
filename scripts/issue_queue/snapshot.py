"""Public collection API, normalized evidence and deterministic freshness hashes.

``collect(github, policy, mode, issue_number=None)`` returns version/repository,
policy/hash, mode, targets, candidates, completeness and generated_at. Targets
contain complete flags independently for content, comments, events and hierarchy.
Incomplete history is visible and cannot establish priority ownership. Comments
and events use scalar ``author``/``actor`` login fields plus actor type and IDs.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from typing import Any

from .github import GitHub, GitHubError
from .policy import effective_target_limit, validate_policy

RECEIPT_PREFIX = "<!-- issue-queue:v1\n"
MODES = {"event", "catchup", "group", "preview", "apply"}


class CollectionError(ValueError):
    """Collection cannot provide safe, bounded issue evidence."""


def canonical_hash(value: Any) -> str:
    """Stable SHA256 of JSON content, never Python object identity."""
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode()
    ).hexdigest()


def owned_receipt(comment: dict[str, Any], bot_login: str) -> dict[str, Any] | None:
    """Recognize a versioned receipt only with the configured real bot author.

    Writer still validates its receipt-specific fields before trusting ownership.
    Receipt JSON sits in the initial HTML comment; narrative follows the marker.
    """
    if comment.get("author") != bot_login or comment.get("author_type") != "Bot":
        return None
    body = comment.get("body")
    if not isinstance(body, str) or not body.startswith(RECEIPT_PREFIX):
        return None
    marker, separator, _ = body[len(RECEIPT_PREFIX) :].partition("\n-->")
    if not separator or len(marker) > 30000:
        return None
    try:
        value = json.loads(marker)
    except (ValueError, UnicodeError):
        return None
    return (
        value
        if isinstance(value, dict)
        and type(value.get("version")) is int
        and value["version"] == 1
        else None
    )


def fingerprint(issue: dict[str, Any], bot_login: str) -> str:
    """Hash meaningful evidence; own receipt edits do not trigger inference loops."""
    comments = [
        c for c in issue.get("comments", []) if owned_receipt(c, bot_login) is None
    ]
    fields = {
        name: issue.get(name)
        for name in (
            "number",
            "id",
            "state",
            "title",
            "body",
            "labels",
            "type",
            "events",
            "parent",
            "ancestors",
            "subissues",
            "complete",
        )
    }
    fields["comments"] = comments
    return canonical_hash(fields)


def _summary(raw: dict[str, Any], repository: str) -> dict[str, Any]:
    if "pull_request" in raw:
        raise CollectionError("Pull requests are outside issue authority")
    number, database_id = raw.get("number"), raw.get("id")
    if (
        type(number) is not int
        or number <= 0
        or type(database_id) is not int
        or database_id <= 0
    ):
        raise CollectionError("Invalid issue identity")
    if raw.get("repository_url") != f"https://api.github.com/repos/{repository}":
        raise CollectionError("Issue outside enrolled repository")
    if raw.get("state") not in {"open", "closed"}:
        raise CollectionError("Invalid issue state")
    labels = raw.get("labels")
    if not isinstance(labels, list) or any(
        not isinstance(x, dict) or not isinstance(x.get("name"), str) for x in labels
    ):
        raise CollectionError("Invalid issue labels")
    native_type = raw.get("type")
    if native_type is not None and (
        not isinstance(native_type, dict)
        or not isinstance(native_type.get("name"), str)
    ):
        raise CollectionError("Invalid issue type")
    title, body = raw.get("title"), raw.get("body") or ""
    if not isinstance(title, str) or not isinstance(body, str):
        raise CollectionError("Invalid issue content")
    user = raw.get("user") or {}
    return {
        "number": number,
        "id": database_id,
        "node_id": raw.get("node_id"),
        "state": raw["state"],
        "title": title,
        "body": body,
        "labels": sorted({x["name"] for x in labels}),
        "type": native_type["name"] if native_type else None,
        "author": user.get("login"),
        "author_type": user.get("type"),
        "created_at": raw.get("created_at"),
        "updated_at": raw.get("updated_at"),
    }


def _comment(raw: dict[str, Any]) -> dict[str, Any]:
    user = raw.get("user") or {}
    if (
        type(raw.get("id")) is not int
        or not isinstance(raw.get("body"), str)
        or not isinstance(user.get("login"), str)
    ):
        raise CollectionError("Invalid comment evidence")
    return {
        "id": raw["id"],
        "body": raw["body"],
        "author": user["login"],
        "author_type": user.get("type"),
        "created_at": raw.get("created_at"),
        "updated_at": raw.get("updated_at"),
    }


def _event(raw: dict[str, Any]) -> dict[str, Any]:
    if type(raw.get("id")) is not int or not isinstance(raw.get("event"), str):
        raise CollectionError("Invalid actor event evidence")
    actor = raw.get("actor") or {}
    label = raw.get("label") or {}
    # Missing actor on label events is deliberately retained as unknown evidence.
    return {
        "id": raw["id"],
        "event": raw["event"],
        "actor": actor.get("login"),
        "actor_type": actor.get("type"),
        "label": label.get("name"),
        "created_at": raw.get("created_at"),
    }


def read_issue(github: GitHub, policy: dict[str, Any], number: int) -> dict[str, Any]:
    """Fetch full bounded target evidence; also used by fresh writer readback."""
    issue = _summary(github.get_issue(number), github.repository)
    limits = policy["limits"]
    comments = github.comments(number, limits["max_comments"])
    events = github.events(number, limits["max_events"])
    issue["comments"] = [_comment(c) for c in comments.items]
    issue["events"] = [_event(e) for e in events.items]
    issue["event_watermark"] = max((e["id"] for e in issue["events"]), default=0)
    issue["complete"] = {
        "comments": comments.complete,
        "events": events.complete,
        "hierarchy": True,
        "content": True,
    }
    if any(
        e["event"] in {"labeled", "unlabeled"}
        and (not e["actor"] or not e["created_at"] or not e["label"])
        for e in issue["events"]
    ):
        issue["complete"]["events"] = False
    ancestors: list[dict[str, Any]] = []
    current = number
    visited = {number}
    while True:
        try:
            parent = github.request("GET", f"{github.prefix}/issues/{current}/parent")
        except GitHubError as exc:
            if exc.status == 404:
                break
            raise
        if not isinstance(parent, dict):
            raise CollectionError("Invalid parent response")
        normalized = _summary(parent, github.repository)
        if normalized["number"] in visited:
            raise CollectionError("Issue hierarchy cycle")
        visited.add(normalized["number"])
        ancestors.append(normalized)
        if len(ancestors) >= 8:
            issue["complete"]["hierarchy"] = False
            break
        current = normalized["number"]
    children = github.paginate(f"{github.prefix}/issues/{number}/sub_issues", 100)
    issue["parent"] = ancestors[0] if ancestors else None
    issue["ancestors"] = ancestors
    issue["subissues"] = [
        _summary(child, github.repository) for child in children.items
    ]
    issue["complete"]["hierarchy"] = (
        issue["complete"]["hierarchy"] and children.complete
    )
    issue["fingerprint"] = fingerprint(issue, policy["bot_login"])
    return issue


def _catalog(github: GitHub, policy: dict[str, Any]) -> None:
    labels = github.paginate(github.prefix + "/labels", 1000)
    types = github.paginate(github.prefix + "/issue-types", 100)
    if not labels.complete or not types.complete:
        raise CollectionError("Incomplete repository taxonomy")
    names = {x.get("name") for x in labels.items}
    type_names = {x.get("name") for x in types.items}
    if not set(policy["labels"]) <= names or not set(policy["types"]) <= type_names:
        raise CollectionError("Configured labels or issue types are unavailable")


def collect(
    github: GitHub,
    policy: dict[str, Any],
    mode: str,
    issue_number: int | None = None,
    *,
    issue_numbers: list[int] | None = None,
) -> dict[str, Any]:
    """Collect bounded issue evidence under strict enrolled repository policy.

    ``group_due`` is a candidate signal; inference groups only in explicit group
    mode. Daily catchup handles per-issue work. Closed comparison covers the most
    recent bounded reports, explicitly not an exhaustive search.
    """
    policy = validate_policy(policy)
    if github.repository != policy["repository"]:
        raise CollectionError("Policy repository mismatch")
    if mode not in MODES or (
        issue_number is not None
        and (type(issue_number) is not int or issue_number <= 0)
    ):
        raise CollectionError("Invalid collection mode or issue number")
    if mode == "event" and issue_number is None:
        raise CollectionError("Event collection requires an issue number")
    target_cap = effective_target_limit(policy, mode)
    if issue_numbers is not None and (
        type(issue_numbers) is not list
        or not 1 <= len(issue_numbers) <= target_cap
        or any(type(n) is not int or n <= 0 for n in issue_numbers)
        or len(set(issue_numbers)) != len(issue_numbers)
        or issue_number is not None
        or mode == "event"
        or os.environ.get("GITHUB_ACTIONS") == "true"
        and os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"
    ):
        raise CollectionError("Invalid manual issue selection")
    now = datetime.now(timezone.utc)
    result: dict[str, Any] = {
        "version": 1,
        "repository": github.repository,
        "policy": policy,
        "policy_hash": canonical_hash(policy),
        "mode": mode,
        "targets": [],
        "candidates": [],
        "completeness": {"open": True, "closed": True},
        "generated_at": now.isoformat(),
        "comparison_window": "bounded open reports and most recently updated closed reports",
        "group_due": mode in {"group", "catchup"},
    }
    if not policy["enabled"]:
        return result
    if target_cap == 0:
        raise CollectionError("Insufficient classification call budget")
    _catalog(github, policy)
    cap = policy["limits"]["max_open"]
    opened = github.issue_window("open", cap, now.date().toordinal(), stride=target_cap)
    closed = github.issue_window("closed", cap, 0)
    result["scan"] = {"open": opened.scan, "closed": closed.scan}
    if (
        not opened.items
        and not opened.complete
        and issue_number is None
        and issue_numbers is None
    ):
        raise CollectionError(
            "Open issue scan budget exhausted; retry catchup after deterministic daily rotation"
        )
    open_issues = [
        _summary(raw, github.repository)
        for raw in opened.items
        if "pull_request" not in raw
    ]
    closed_issues = [
        _summary(raw, github.repository)
        for raw in closed.items
        if "pull_request" not in raw
    ]
    result["candidates"] = open_issues + closed_issues
    result["completeness"] = {"open": opened.complete, "closed": closed.complete}
    if issue_numbers is not None:
        target_numbers = issue_numbers
    elif issue_number is not None:
        target_numbers = [issue_number]
    else:
        # issue_window rotates at the target stride. Rotating again here can
        # alias with that window and permanently skip alternating reports.
        target_numbers = [x["number"] for x in open_issues][:target_cap]
    result["targets"] = [
        read_issue(github, policy, number) for number in target_numbers
    ]
    if any(x["state"] != "open" for x in result["targets"]):
        raise CollectionError("Closed issues are comparison context only")
    # Explicit target may have been outside the bounded candidate list; include it.
    candidate_ids = {x["number"] for x in result["candidates"]}
    for target in result["targets"]:
        if target["number"] not in candidate_ids:
            result["candidates"].append(
                {
                    k: v
                    for k, v in target.items()
                    if k
                    not in {
                        "comments",
                        "events",
                        "fingerprint",
                        "complete",
                        "parent",
                        "ancestors",
                        "subissues",
                        "event_watermark",
                    }
                }
            )
    target_ids = {target["number"] for target in result["targets"]}
    while (
        len(json.dumps(result, ensure_ascii=True)) > policy["limits"]["max_input_chars"]
    ):
        # Prefer dropping oldest closed comparisons, then optional open reports
        # from the end of the bounded window. Targets and their evidence stay
        # intact; omitted comparisons cannot be cited by later proposals.
        optional = next(
            (
                index
                for index in range(len(result["candidates"]) - 1, -1, -1)
                if result["candidates"][index]["state"] == "closed"
            ),
            None,
        )
        if optional is None:
            optional = next(
                (
                    index
                    for index in range(len(result["candidates"]) - 1, -1, -1)
                    if result["candidates"][index]["number"] not in target_ids
                ),
                None,
            )
        if optional is None:
            raise CollectionError("Issue context exceeds configured input budget")
        omitted = result["candidates"].pop(optional)
        result["completeness"][omitted["state"]] = False
        result["comparison_window"] = (
            "bounded open reports and most recently updated closed reports "
            "(optional comparisons omitted to fit input budget)"
        )
    return result
