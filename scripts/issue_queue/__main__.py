"""Bounded hosted collect/infer/preview/apply entry point.

The collection handoff retains original recovery evidence. Inference receives
writer.eligible_snapshot; apply receives the original snapshot. Transport seams
are Python-only test arguments, never executable CLI hooks or policy fields.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from decimal import Decimal
from typing import Any

from .github import GitHub, GitHubError, Transport
from .model import InferenceError, infer, inference_diagnostics
from .policy import PolicyError, validate_policy, valid_repository
from .proposals import (
    ProposalError,
    proposal_diagnostics,
    proposal_failure_evidence,
    validate_bundle,
    validate_snapshot,
)
from .snapshot import CollectionError, collect
from .cooldown import sanitize_state, suppressed_targets, update_state
from .writer import (
    WriterError,
    apply,
    eligible_snapshot,
    hosted_provenance,
    needs_apply,
)

MAX_FILE_BYTES = 2_000_000
PRICING_DATE = "2026-11-30"
PRICING_URL = "https://platform.claude.com/docs/en/models/haiku-5-5/overview"
USAGE_FIELDS = {
    "calls",
    "input_tokens",
    "output_tokens",
    "input_characters",
    "unknown_calls",
    "per_call",
}


class CLIError(ValueError):
    """Invalid hosted handoff or command; source contents are never logged."""


def _empty_usage() -> dict[str, Any]:
    return {
        "calls": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "input_characters": 0,
        "unknown_calls": 0,
        "per_call": [],
    }


def _safe_usage(value: Any) -> dict[str, Any]:
    unknown = {**_empty_usage(), "calls": 1, "unknown_calls": 1}
    if not isinstance(value, dict) or set(value) != USAGE_FIELDS:
        return unknown
    result: dict[str, Any] = {}
    for key in USAGE_FIELDS - {"per_call"}:
        number = value[key]
        if type(number) is not int or not 0 <= number <= 100_000_000:
            return unknown
        result[key] = number
    records = value["per_call"]
    if not isinstance(records, list) or len(records) > 40:
        return unknown
    clean = []
    for record in records:
        if (
            not isinstance(record, dict)
            or set(record) != {"input_tokens", "output_tokens"}
            or any(
                type(n) is not int or not 0 <= n <= 2_000_000 for n in record.values()
            )
        ):
            return unknown
        clean.append(dict(record))
    if len(clean) + result["unknown_calls"] != result["calls"] or any(
        sum(r[k] for r in clean) != result[k] for k in ("input_tokens", "output_tokens")
    ):
        return unknown
    result["per_call"] = clean
    return result


def estimate_cost(usage: dict[str, Any], model: str) -> dict[str, Any]:
    """Estimate dated list-price inference cost; provider billing is authoritative.

    Haiku's long-context tier applies to the WHOLE call, including its output.
    Unobserved attempts or unpriced models never produce a complete-cost claim.
    """
    metrics = _safe_usage(usage)
    known = Decimal(0)
    priced = model == "claude-haiku-5-5"
    if priced:
        for record in metrics["per_call"]:
            input_rate, output_rate = (
                (Decimal("0.10"), Decimal("0.50"))
                if record["input_tokens"] <= 100_000
                else (Decimal("0.50"), Decimal("2.50"))
            )
            known += (
                Decimal(record["input_tokens"]) * input_rate
                + Decimal(record["output_tokens"]) * output_rate
            ) / Decimal(1_000_000)
    amount = format(known.normalize(), "f")
    return {
        "estimated_usd": amount if priced and metrics["unknown_calls"] == 0 else None,
        "known_estimated_usd": amount if priced else None,
        "unknown_calls": metrics["unknown_calls"],
        "pricing_as_of": PRICING_DATE,
        "pricing_source": PRICING_URL,
        "provider_billing_authoritative": True,
    }


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise CLIError("Duplicate handoff property")
        result[key] = value
    return result


def _constant(value: str) -> Any:
    raise CLIError("Nonfinite handoff number")


def _read(path: str) -> dict[str, Any]:
    file = Path(path)
    try:
        if (
            file.is_symlink()
            or not file.is_file()
            or file.stat().st_size > MAX_FILE_BYTES
        ):
            raise CLIError("Invalid bounded handoff file")
        value = json.loads(
            file.read_bytes(), object_pairs_hook=_pairs, parse_constant=_constant
        )
        if not isinstance(value, dict):
            raise CLIError("Handoff must be an object")
        return value
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError):
        raise CLIError("Cannot read bounded handoff JSON") from None


def _write(path: str, value: dict[str, Any]) -> None:
    data = json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode()
    if len(data) > MAX_FILE_BYTES:
        raise CLIError("Handoff exceeds file budget")
    destination = Path(path)
    temporary: str | None = None
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as file:
            temporary = file.name
            file.write(data)
        os.replace(temporary, destination)
    except OSError:
        raise CLIError("Cannot write bounded handoff JSON") from None
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def _failure_destination(path: str, snapshot: str, output: str) -> Path:
    """Require a new nonalias regular-file destination before any paid work."""
    destination = Path(path).absolute()
    for part in (destination, *destination.parents):
        if part.is_symlink():
            raise CLIError("Invalid diagnostic destination")
    resolved = destination.resolve()
    forbidden = [snapshot, output] + [
        value
        for key in ("GITHUB_STEP_SUMMARY", "GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_PATH")
        if (value := os.environ.get(key))
    ]
    if (
        destination.exists()
        or resolved in {Path(value).resolve() for value in forbidden}
        or any(resolved.is_relative_to(root) for root in ("/dev", "/proc", "/sys"))
    ):
        raise CLIError("Invalid diagnostic destination")
    return resolved


def _failure_write(destination: Path, error: ProposalError) -> bool:
    """Best-effort optional artifact; failure cannot mask usage or primary error."""
    data = proposal_failure_evidence(error)
    if data is None:
        return False
    return _diagnostic_write(destination, data)


def _diagnostic_write(destination: Path, data: bytes) -> bool:
    if len(data) > MAX_FILE_BYTES:
        return False
    created = False
    try:
        # Recheck ancestors immediately before exclusive creation; never overwrite
        # a prior artifact, command file or another invocation's evidence.
        for part in (destination, *destination.parents):
            if part.is_symlink():
                return False
        with open(
            destination, "xb", opener=lambda path, flags: os.open(path, flags, 0o600)
        ) as file:
            created = True
            file.write(data)
        return True
    except OSError:
        if created:
            try:
                destination.unlink()
            except OSError:
                pass
        return False


def _takeover(enabled: bool) -> str | None:
    if not enabled:
        return None
    actor = os.environ.get("GITHUB_ACTOR", "")
    if os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch" or not re.fullmatch(
        r"[A-Za-z0-9-]{1,39}", actor
    ):
        raise CLIError("Takeover requires trusted manual workflow dispatch")
    return actor


def _handoff(
    path: str, takeover: bool
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any] | None, dict[str, Any]]:
    value = _read(path)
    if (
        set(value) - {"failure_state"}
        != {
            "version",
            "policy_revision",
            "runtime_revision",
            "takeover",
            "actor",
            "snapshot",
            "provenance",
        }
        or type(value["version"]) is not int
        or value["version"] != 1
        or type(value["takeover"]) is not bool
        or value["takeover"] != takeover
        or value["actor"] != _takeover(takeover)
        or any(
            not isinstance(value[k], str) or not re.fullmatch(r"[a-f0-9]{40}", value[k])
            for k in ("policy_revision", "runtime_revision")
        )
        or not isinstance(value["snapshot"], dict)
    ):
        raise CLIError("Invalid trusted collection handoff")
    snapshot = value["snapshot"]
    raw_policy = snapshot.get("policy")
    if not isinstance(raw_policy, dict):
        raise CLIError("Missing trusted policy")
    policy = validate_policy(raw_policy)
    repository = os.environ.get("GITHUB_REPOSITORY")
    if repository and repository != policy["repository"]:
        raise CLIError("Handoff repository mismatch")
    validate_snapshot(snapshot, policy)
    provenance = hosted_provenance(policy["repository"], value["runtime_revision"])
    if (
        value["provenance"] != provenance
        or provenance is not None
        and any(
            type(value["provenance"][key]) is not type(expected)
            for key, expected in provenance.items()
        )
    ):
        raise CLIError("Collection handoff contradicts trusted hosted run context")
    state = sanitize_state(value.get("failure_state"), policy["repository"], snapshot["generated_at"])
    return snapshot, policy, provenance, state


def _suppressed(snapshot: dict[str, Any], state: dict[str, Any], takeover: bool) -> set[int]:
    if takeover or snapshot["mode"] == "group" or os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        return set()
    return suppressed_targets(state, snapshot)


def _cached_state(path: str | None, snapshot: dict[str, Any]) -> dict[str, Any]:
    value: Any = None
    if path:
        try:
            value = _read(path)
        except (CLIError, OSError, ValueError):
            pass
    return sanitize_state(value, snapshot["repository"], snapshot["generated_at"])


def _github(repository: str, request: Transport | None) -> GitHub:
    return GitHub(os.environ.get("GITHUB_TOKEN", ""), repository, request=request)


def _emit(summary: dict[str, Any]) -> None:
    print(json.dumps(summary, ensure_ascii=True, separators=(",", ":")))
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        cost = summary["cost"]
        amount = cost["estimated_usd"]
        estimated = (
            f"${amount}" if amount is not None else "unknown (see provider billing)"
        )
        counts = ", ".join(
            f"{key}: {summary[key]}"
            for key in (
                "processed",
                "changed",
                "abstained",
                "skipped_closed",
                "failed",
                "rejected",
                "cooling_down",
                "resumed",
                "would_change",
            )
            if key in summary
        )
        diagnostics = ""
        if "actions_digest" in summary:
            diagnostics = (
                f"Effective actions digest: `{summary['actions_digest']}`.\n\n"
            )
            if summary.get("actions_digest_mismatch") is True:
                diagnostics += (
                    "Reviewed effective actions changed; no writes performed.\n\n"
                )
        if "error_code" in summary:
            diagnostics = (
                f"Diagnostic: `{summary['error_code']}`; stage: {summary['error_stage']}"
                + (
                    f"; HTTP status: {summary['http_status']}"
                    if "http_status" in summary
                    else ""
                )
                + ".\n\n"
            )
        try:
            with open(path, "a", encoding="utf-8") as file:
                file.write(
                    f"### Issue queue: {summary['command']} — {summary['status']}\n\n"
                    f"{counts}\n\nBundle model calls: {summary['usage']['calls']}; "
                    f"input tokens: {summary['usage']['input_tokens']}; "
                    f"output tokens: {summary['usage']['output_tokens']}.\n\n"
                    f"{diagnostics}"
                    f"Estimated API cost: **{estimated}**; pricing {PRICING_DATE}. "
                    "Provider billing is authoritative; Actions runner usage is separate. "
                    "Writer summaries repeat the same proposal-bundle usage; do not add them "
                    "to the inference estimate. Preview/apply make no model calls.\n\n"
                )
        except OSError:
            # stdout already contains the authoritative sanitized result. A missing
            # optional summary surface must not mask it or expose a path traceback.
            print(
                "Issue queue step summary unavailable; see aggregate JSON log.",
                file=sys.stderr,
            )


def _outputs(values: dict[str, bool | str]) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            for key, value in values.items():
                file.write(
                    f"{key}={str(value).lower() if type(value) is bool else value}\n"
                )


def _digest_fields(value: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    digest = value.get("actions_digest")
    if type(digest) is str and re.fullmatch(r"[a-f0-9]{64}", digest):
        result["actions_digest"] = digest
        mismatch = value.get("actions_digest_mismatch")
        if type(mismatch) is bool:
            result["actions_digest_mismatch"] = mismatch
    return result


def _boundary_diagnostics(error: Exception, stage: str) -> dict[str, Any]:
    """Finite codes only; never publish exception text or source content."""
    if isinstance(error, CollectionError):
        code = {
            "Incomplete repository taxonomy": "collection_taxonomy_incomplete",
            "Configured labels or issue types are unavailable": "collection_taxonomy_unavailable",
            "Invalid comment evidence": "collection_comments_invalid",
            "Invalid actor event evidence": "collection_events_invalid",
            "Issue context exceeds configured input budget": "collection_budget_exceeded",
            "Issue hierarchy cycle": "collection_hierarchy_cycle",
        }.get(str(error), "collection_invalid")
    elif isinstance(error, GitHubError):
        code = "github_request_failed"
    elif isinstance(error, PolicyError):
        code = "policy_invalid"
    elif isinstance(error, WriterError):
        code = "writer_rejected"
    else:
        code = "command_invalid"
    result: dict[str, Any] = {"error_code": code, "error_stage": stage}
    if isinstance(error, GitHubError) and type(error.status) is int and 100 <= error.status <= 599:
        result["http_status"] = error.status
    return result


def _expected_digest(value: str) -> str:
    if value and not re.fullmatch(r"[a-f0-9]{64}", value):
        raise argparse.ArgumentTypeError(
            "Expected digest must be 64 lowercase hexadecimal characters"
        )
    return value


def _issues(value: str) -> list[int]:
    if (
        len(value) > 1024
        or not value.isascii()
        or not re.fullmatch(r"[ ]*[0-9]+(?:[ ]*,[ ]*[0-9]+)*[ ]*", value)
    ):
        raise argparse.ArgumentTypeError("Invalid bounded manual issue list")
    numbers = [int(item.strip()) for item in value.split(",")]
    if any(n <= 0 for n in numbers) or len(set(numbers)) != len(numbers):
        raise argparse.ArgumentTypeError("Invalid bounded manual issue list")
    return numbers


def _positive(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Issue must be a positive integer") from None
    if number <= 0:
        raise argparse.ArgumentTypeError("Issue must be a positive integer")
    return number


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Bounded administrative issue queue pipeline"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    collector = commands.add_parser(
        "collect", help="Collect trusted default-branch issue evidence"
    )
    collector.add_argument("--repository", required=True)
    collector.add_argument(
        "--mode", choices=("event", "catchup", "group"), default="catchup"
    )
    selection = collector.add_mutually_exclusive_group()
    selection.add_argument("--issue", type=_positive)
    selection.add_argument("--issues", type=_issues)
    collector.add_argument(
        "--expected-actions-digest", type=_expected_digest, default=""
    )
    collector.add_argument(
        "--runtime-revision", default=os.environ.get("ISSUE_QUEUE_RUNTIME_SHA", "")
    )
    collector.add_argument("--output", required=True)
    collector.add_argument("--failure-state")
    for name in ("infer", "preview", "apply"):
        sub = commands.add_parser(
            name, help=f"{name.title()} a bounded collected handoff"
        )
        sub.add_argument("--snapshot", required=True)
        sub.add_argument("--bundle", required=name != "infer")
        if name == "infer":
            sub.add_argument("--output", required=True)
            sub.add_argument("--failure-output")
            sub.add_argument("--failure-state-output")
        else:
            sub.add_argument(
                "--expected-actions-digest", type=_expected_digest, default=""
            )
    for command in commands.choices.values():
        command.add_argument("--takeover", action="store_true")
    return parser


def main(
    argv: list[str] | None = None,
    *,
    github_request: Transport | None = None,
    inference_request: Transport | None = None,
) -> int:
    """Run the public production path; injected transports are offline test seams."""
    args = _parser().parse_args(argv)
    usage, model = _empty_usage(), "claude-haiku-5-5"
    result: dict[str, Any] = {
        "command": args.command,
        "status": "success",
        "processed": 0,
    }
    failure_destination: Path | None = None
    state_destination: Path | None = None
    try:
        if (
            (
                args.command == "collect"
                and args.issues is not None
                or getattr(args, "expected_actions_digest", "")
            )
            and os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"
        ):
            raise CLIError("Explicit queue controls require manual workflow dispatch")
        if args.command == "infer" and args.failure_output:
            failure_destination = _failure_destination(
                args.failure_output, args.snapshot, args.output
            )
        if args.command == "infer" and args.failure_state_output:
            state_destination = _failure_destination(
                args.failure_state_output, args.snapshot, args.output
            )
            if state_destination == failure_destination:
                raise CLIError("Diagnostic destinations must differ")
        actor = _takeover(args.takeover)
        if args.command == "collect":
            if (
                not valid_repository(args.repository)
                or os.environ.get("GITHUB_REPOSITORY", args.repository)
                != args.repository
                or not re.fullmatch(r"[a-f0-9]{40}", args.runtime_revision)
            ):
                raise CLIError("Invalid caller repository or runtime revision")
            github = _github(args.repository, github_request)
            provenance = hosted_provenance(args.repository, args.runtime_revision)
            policy, revision = github.load_default_policy()
            if os.environ.get("GITHUB_ACTIONS") == "true":
                metadata = github.request("GET", github.prefix)
                if os.environ.get("GITHUB_REF") != "refs/heads/" + metadata.get(
                    "default_branch", ""
                ):
                    raise CLIError(
                        "Hosted queue calls require the current default branch"
                    )
            model = policy["model"]
            original = collect(
                github, policy, args.mode, args.issue, issue_numbers=args.issues
            )
            state = _cached_state(args.failure_state, original)
            suppressed = _suppressed(original, state, args.takeover)
            eligible = eligible_snapshot(original, policy, takeover=args.takeover, suppressed=suppressed)
            apply_needed = needs_apply(original, policy, takeover=args.takeover, suppressed=suppressed)
            inference_needed = bool(eligible["targets"]) and apply_needed
            _write(
                args.output,
                {
                    "version": 1,
                    "policy_revision": revision,
                    "runtime_revision": args.runtime_revision,
                    "takeover": args.takeover,
                    "actor": actor,
                    "snapshot": original,
                    "provenance": provenance,
                    "failure_state": state,
                },
            )
            _outputs({"needs_apply": apply_needed, "needs_inference": inference_needed})
            result.update(
                targets=len(original["targets"]),
                eligible=len(eligible["targets"]),
                needs_apply=apply_needed,
                needs_inference=inference_needed,
                cooling_down=len(suppressed),
            )
        else:
            original, policy, provenance, state = _handoff(args.snapshot, args.takeover)
            model = policy["model"]
            suppressed = _suppressed(original, state, args.takeover)
            eligible = eligible_snapshot(original, policy, takeover=args.takeover, suppressed=suppressed)
            if args.command == "infer":
                rejected_evidence: list[bytes] = []
                bundle = infer(eligible, policy, request=inference_request, failure_evidence=rejected_evidence)
                usage = _safe_usage(bundle["usage"])
                _write(args.output, bundle)
                rejections = bundle.get("rejections", [])
                if state_destination is not None:
                    _write(str(state_destination), update_state(state, eligible, rejections, {d["issue"] for d in bundle["decisions"]}))
                if rejected_evidence and failure_destination is not None:
                    data = json.dumps({"version": 2, "untrusted": True, "failures": [json.loads(item) for item in rejected_evidence]}, ensure_ascii=True).encode()
                    if _diagnostic_write(failure_destination, data):
                        _outputs({"failure_evidence": True})
                result.update(
                    processed=len(bundle["decisions"]), groups=len(bundle["groups"]), rejected=len(rejections),
                    status="partial" if rejections else "success",
                )
            else:
                bundle = validate_bundle(_read(args.bundle), eligible, policy)
                usage = _safe_usage(bundle["usage"])
                result.update(
                    apply(
                        _github(policy["repository"], github_request),
                        policy,
                        original,
                        bundle,
                        preview=args.command == "preview",
                        takeover=args.takeover,
                        actor=actor,
                        provenance=provenance,
                        expected_actions_digest=args.expected_actions_digest,
                        suppressed=suppressed,
                    )
                )
                rejected = len(bundle.get("rejections", []))
                result["rejected"] = rejected
                if rejected:
                    result["status"] = "partial" if bundle["decisions"] else "failed"
        result["usage"] = usage
        result["usage_origin"] = (
            "inference"
            if args.command == "infer"
            else "proposal"
            if args.command in {"apply", "preview"}
            else "none"
        )
        result["new_model_calls"] = usage["calls"] if args.command == "infer" else 0
        result["cost"] = estimate_cost(usage, model)
        result.update(_digest_fields(result))
        if "actions_digest" in result:
            _outputs({"actions_digest": result["actions_digest"]})
        _emit(result)
        return 1 if result["status"] == "failed" else 0
    except (
        CLIError,
        PolicyError,
        GitHubError,
        CollectionError,
        InferenceError,
        ProposalError,
        WriterError,
        OSError,
        ValueError,
        TypeError,
        KeyError,
    ) as exc:
        if isinstance(exc, WriterError) and exc.summary:
            for key in (
                "processed",
                "changed",
                "abstained",
                "skipped_closed",
                "failed",
                "resumed",
                "would_change",
                "verified_operations",
            ):
                value = exc.summary.get(key)
                if type(value) is int and value >= 0:
                    result[key] = value
            for flag in ("uncertain_outcome", "preview"):
                if type(exc.summary.get(flag)) is bool:
                    result[flag] = exc.summary[flag]
            result.update(_digest_fields(exc.summary))
            usage = _safe_usage(exc.summary.get("usage"))
        elif isinstance(exc, (InferenceError, ProposalError)) and exc.usage is not None:
            usage = _safe_usage(exc.usage)
        result.update(
            status="failed",
            failed=max(1, result.get("failed", 0)),
            error_class=type(exc).__name__,
            usage=usage,
            cost=estimate_cost(usage, model),
            usage_origin="inference"
            if args.command == "infer"
            else "proposal"
            if args.command in {"apply", "preview"}
            else "none",
            new_model_calls=usage["calls"] if args.command == "infer" else 0,
        )
        if isinstance(exc, InferenceError):
            result.update(inference_diagnostics(exc))
        elif isinstance(exc, ProposalError):
            result.update(proposal_diagnostics(exc))
            if failure_destination is not None and _failure_write(
                failure_destination, exc
            ):
                try:
                    _outputs({"failure_evidence": True})
                except OSError:
                    # Artifact still exists, but no fresh-upload signal was emitted.
                    pass
        else:
            result.update(_boundary_diagnostics(exc, args.command))
        if "actions_digest" in result:
            try:
                _outputs({"actions_digest": result["actions_digest"]})
            except OSError:
                pass
        _emit(result)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
