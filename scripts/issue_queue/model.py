"""Bounded, tool-free Anthropic inference with GitHub workload identity federation.

``infer(snapshot, policy, request=None)`` returns a version-1 proposal bundle;
``proposals.validate_bundle`` is the independent local output contract. The final
CLI must first call writer.eligible_snapshot for event/catchup work so unchanged
completed receipts are interpreted in one authoritative place. Group mode must
retain its complete member context, even when per-issue classification is current.
An empty eligible target list performs no credential acquisition or inference.
Usage includes bounded numeric per_call input/output token records for pricing
thresholds that apply to whole calls; thinking content is discarded, never returned.
No GitHub repository token is read. Injected transport has the GitHub Transport
signature, and receives only OIDC-request or short-lived provider credentials.
"""

from __future__ import annotations

import copy
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .github import Transport
from .policy import effective_target_limit, validate_policy
from .proposals import (
    ProposalError,
    capture_proposal_failure as _capture_proposal_failure,
    evidence_ids,
    output_schema,
    proposal_diagnostics,
    proposal_failure_evidence,
    validate_bundle,
    validate_classifier,
    validate_groups,
    validate_organizer,
    validate_snapshot,
)

MAX_RESPONSE_BYTES = 2_000_000
MAX_INFERENCE_SECONDS = 540.0
AUDIENCE = "https://api.anthropic.com"
OAUTH_URL = AUDIENCE + "/v1/oauth/token"
MESSAGES_URL = AUDIENCE + "/v1/messages"
DEFAULT_MODEL = "claude-haiku-5-5"
_DEFAULT_TYPE_DEFINITIONS = {
    "Bug": "An existing intended or documented contract is violated.",
    "Feature": "Adds or changes a user-facing capability.",
    "Documentation": "Documentation-only work without a product behavior change.",
    "Research": "Gathers evidence or measures behavior before choosing a remedy.",
    "RFC": "A concrete design or policy proposal presented for a decision.",
    "Debt": "Improves internal structure or maintainability while preserving intended behavior.",
}
WORKSPACE_SCOPES = {"workspace:inference", "workspace:developer"}
_HTTP_STAGES = {
    "GitHub OIDC": "oidc",
    "Anthropic federation": "federation",
    "Anthropic Messages": "messages",
}
_DIAGNOSTIC_STAGES = {
    "inference_failed": "inference",
    "oidc_endpoint_invalid": "oidc",
    "oidc_request_credential_invalid": "oidc",
    "oidc_identity_invalid": "oidc",
    "federation_config_invalid": "federation",
    "federation_token_type_invalid": "federation",
    "federation_scope_invalid": "federation",
    "federation_lifetime_invalid": "federation",
    "federation_access_credential_invalid": "federation",
    "federation_access_prefix_invalid": "federation",
    "messages_proposal_json_invalid": "messages",
    **{
        f"{stage}_{reason}": stage
        for stage in ("oidc", "federation", "messages")
        for reason in (
            "transport_failed",
            "http_failed",
            "response_too_large",
            "response_json_invalid",
            "response_invalid",
        )
    },
}


class InferenceError(RuntimeError):
    """Sanitized failure with optional known usage and unknown paid-call count."""

    usage: dict[str, Any] | None = None

    def __init__(
        self,
        message: str,
        *,
        code: str = "inference_failed",
        http_status: int | None = None,
    ) -> None:
        super().__init__(message)
        self.diagnostic_code = code
        self.http_status = http_status


def inference_diagnostics(error: InferenceError) -> dict[str, Any]:
    """Revalidate mutable metadata; never serialize exception/provider content."""
    code = error.__dict__.get("diagnostic_code")
    if type(code) is not str or code not in _DIAGNOSTIC_STAGES:
        code = "inference_failed"
    result: dict[str, Any] = {
        "error_code": code,
        "error_stage": _DIAGNOSTIC_STAGES[code],
    }
    status = error.__dict__.get("http_status")
    if code.endswith("_http_failed") and type(status) is int and 100 <= status <= 599:
        result["http_status"] = status
    return result


def _stage_code(stage: str, reason: str) -> str:
    prefix = _HTTP_STAGES.get(stage)
    code = f"{prefix}_{reason}"
    return code if code in _DIAGNOSTIC_STAGES else "inference_failed"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


def _transport(
    method: str,
    url: str,
    headers: dict[str, str],
    payload: bytes | None,
    timeout: float,
) -> tuple[int, Mapping[str, str], bytes]:
    request = urllib.request.Request(url, data=payload, headers=headers, method=method)
    try:
        with urllib.request.build_opener(_NoRedirect).open(
            request, timeout=timeout
        ) as response:
            return (
                response.status,
                dict(response.headers),
                response.read(MAX_RESPONSE_BYTES + 1),
            )
    except urllib.error.HTTPError as exc:
        return exc.code, {}, b""
    except (OSError, urllib.error.URLError, ValueError):
        raise InferenceError("Inference transport failed") from None


def _unique_pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in items:
        if key in result:
            raise ValueError("Duplicate JSON property")
        result[key] = value
    return result


def _invalid_constant(value: str) -> Any:
    raise ValueError("Non-finite JSON number")


def _json(raw: bytes | str, code: str = "inference_failed") -> Any:
    try:
        return json.loads(
            raw, object_pairs_hook=_unique_pairs, parse_constant=_invalid_constant
        )
    except (ValueError, UnicodeError, TypeError, RecursionError):
        raise InferenceError("Invalid structured inference JSON", code=code) from None


def _wire(value: Any) -> bytes:
    """Use exactly the encoding sent by the HTTP transport for size accounting."""
    return json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode()


def _credential(
    value: Any, label: str, maximum: int = 16384, *, code: str = "inference_failed"
) -> str:
    if (
        not isinstance(value, str)
        or not value
        or len(value) > maximum
        or any(ord(c) < 33 or ord(c) > 126 for c in value)
    ):
        raise InferenceError(f"Invalid {label}", code=code)
    return value


def _tagged_environment(name: str, prefix: str, optional: bool = False) -> str | None:
    value = os.environ.get(name)
    if optional and not value:
        return None
    if not isinstance(value, str) or not re.fullmatch(
        prefix + r"[A-Za-z0-9]{8,80}", value
    ):
        raise InferenceError(
            f"Missing or invalid {name}", code="federation_config_invalid"
        )
    return value


def _identity_url(value: str) -> str:
    try:
        parsed = urllib.parse.urlsplit(value)
        port = parsed.port
    except ValueError:
        raise InferenceError(
            "Invalid GitHub OIDC request endpoint", code="oidc_endpoint_invalid"
        ) from None
    host = parsed.hostname or ""
    if (
        parsed.scheme != "https"
        or not host.endswith(".actions.githubusercontent.com")
        or parsed.username is not None
        or parsed.password is not None
        or port not in {None, 443}
        or parsed.fragment
        or not parsed.path
        or any(ord(c) < 33 for c in value)
    ):
        raise InferenceError(
            "Untrusted GitHub OIDC request endpoint", code="oidc_endpoint_invalid"
        )
    params = [
        (key, val)
        for key, val in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        if key != "audience"
    ]
    params.append(("audience", AUDIENCE))
    return urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, urllib.parse.urlencode(params), "")
    )


class _Client:
    def __init__(self, policy: dict[str, Any], request: Transport | None) -> None:
        self.policy = policy
        self.request = request or _transport
        self.deadline = time.monotonic() + MAX_INFERENCE_SECONDS
        self.usage: dict[str, Any] = {
            "calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "input_characters": 0,
            "per_call": [],
            "unknown_calls": 0,
        }
        self._access_token = ""
        self._expires_at = 0.0

    def _http(
        self,
        stage: str,
        method: str,
        url: str,
        headers: dict[str, str],
        data: Any = None,
    ) -> dict[str, Any]:
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise InferenceError("Inference runtime budget exhausted")
        payload = _wire(data) if data is not None else None
        try:
            status, _, raw = self.request(
                method, url, headers, payload, min(30.0, remaining)
            )
        except Exception:
            raise InferenceError(
                f"{stage} transport failed", code=_stage_code(stage, "transport_failed")
            ) from None
        if type(status) is not int or not 200 <= status < 300:
            safe_status = (
                status if type(status) is int and 100 <= status <= 599 else "invalid"
            )
            raise InferenceError(
                f"{stage} HTTP {safe_status}",
                code=_stage_code(stage, "http_failed"),
                http_status=status if type(status) is int else None,
            )
        if not isinstance(raw, bytes) or len(raw) > MAX_RESPONSE_BYTES:
            raise InferenceError(
                f"{stage} response exceeds size budget",
                code=_stage_code(stage, "response_too_large"),
            )
        value = _json(raw, code=_stage_code(stage, "response_json_invalid"))
        if not isinstance(value, dict):
            raise InferenceError(
                f"Invalid {stage} response", code=_stage_code(stage, "response_invalid")
            )
        return value

    def _token(self) -> str:
        if self._access_token and self._expires_at - time.monotonic() > 35:
            return self._access_token
        # Request a fresh JWT for every exchange. A replayed JWT jti may be single-use.
        url = _identity_url(os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL", ""))
        request_token = _credential(
            os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN"),
            "GitHub OIDC request credential",
            code="oidc_request_credential_invalid",
        )
        organization = os.environ.get("ANTHROPIC_ORGANIZATION_ID", "")
        try:
            uuid.UUID(organization)
        except (ValueError, AttributeError):
            raise InferenceError(
                "Missing or invalid ANTHROPIC_ORGANIZATION_ID",
                code="federation_config_invalid",
            ) from None
        data: dict[str, Any] = {
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "federation_rule_id": _tagged_environment(
                "ANTHROPIC_FEDERATION_RULE_ID", "fdrl_"
            ),
            "organization_id": organization,
            "service_account_id": _tagged_environment(
                "ANTHROPIC_SERVICE_ACCOUNT_ID", "svac_"
            ),
        }
        workspace = _tagged_environment(
            "ANTHROPIC_WORKSPACE_ID", "wrkspc_", optional=True
        )
        if workspace is not None:
            data["workspace_id"] = workspace
        scope = os.environ.get("ANTHROPIC_EXPECTED_SCOPE", "workspace:inference")
        if scope not in WORKSPACE_SCOPES:
            raise InferenceError(
                "Invalid expected nonadministrative workspace scope",
                code="federation_config_invalid",
            )
        identity = self._http(
            "GitHub OIDC",
            "GET",
            url,
            {"Authorization": f"Bearer {request_token}", "Accept": "application/json"},
        )
        data["assertion"] = _credential(
            identity.get("value"), "GitHub identity token", code="oidc_identity_invalid"
        )
        acquired = time.monotonic()
        token = self._http(
            "Anthropic federation",
            "POST",
            OAUTH_URL,
            {"Content-Type": "application/json"},
            data,
        )
        expires = token.get("expires_in")
        if token.get("token_type") != "Bearer":
            raise InferenceError(
                "Unexpected federated token type", code="federation_token_type_invalid"
            )
        if token.get("scope") != scope:
            raise InferenceError(
                "Unexpected federated token scope or lifetime",
                code="federation_scope_invalid",
            )
        if type(expires) is not int or not 60 <= expires <= 600:
            raise InferenceError(
                "Unexpected federated token scope or lifetime",
                code="federation_lifetime_invalid",
            )
        access = _credential(
            token.get("access_token"),
            "Anthropic access token",
            code="federation_access_credential_invalid",
        )
        if not access.startswith("sk-ant-oat01-"):
            raise InferenceError(
                "Unexpected Anthropic access token",
                code="federation_access_prefix_invalid",
            )
        self._access_token = access
        self._expires_at = acquired + expires
        return access

    def prepare(
        self, mode: str, context: dict[str, Any]
    ) -> tuple[dict[str, Any], dict[str, Any], int]:
        """Bound real wire JSON, pruning closed then optional open comparisons.

        Active targets are irreducible. Omitted reports make the respective
        comparison coverage explicitly incomplete and cannot be cited by
        the proposal returned for this call. This pure preparation acquires no
        credentials and allows known oversized work to fail before paid calls.
        """
        bounded = copy.deepcopy(context)
        targets = bounded.get("targets", [])
        if "target" in bounded:
            targets = [bounded["target"]]
        target_ids = {target["number"] for target in targets}
        system = (
            Path(__file__).parent
            / "prompts"
            / {
                "classify": "classifier.md",
                "organize": "organizer.md",
                "group": "grouping.md",
            }[mode]
        ).read_text()
        if system.startswith("---\n"):
            system = system.split("---\n", 2)[2]
        body = {
            "model": self.policy["model"],
            "max_tokens": self.policy["limits"]["max_output_tokens"],
            "system": system,
            "messages": [
                {"role": "user", "content": json.dumps(context, ensure_ascii=True)}
            ],
            "output_config": {
                "format": {
                    "type": "json_schema",
                    "schema": output_schema(mode, self.policy),
                }
            },
        }
        while True:
            body["output_config"]["format"]["schema"] = output_schema(
                mode, self.policy, _context_evidence(mode, bounded)
            )
            body["messages"][0]["content"] = json.dumps(bounded, ensure_ascii=True)
            characters = len(_wire(body))
            if characters <= self.policy["limits"]["max_input_chars"]:
                return body, bounded, characters
            candidates = bounded.get("candidates", [])
            closed = [
                index
                for index, item in enumerate(candidates)
                if item.get("state") == "closed"
            ]
            # REST closed comparisons are newest first; timestamps also keep
            # trimming deterministic if input order differs. Unknown dates go first.
            if closed:
                optional = min(
                    closed,
                    key=lambda index: (
                        candidates[index].get("updated_at")
                        if isinstance(candidates[index].get("updated_at"), str)
                        else "",
                        -index,
                    ),
                )
            else:
                optional = next(
                    (
                        index
                        for index in range(len(candidates) - 1, -1, -1)
                        if candidates[index]["number"] not in target_ids
                    ),
                    None,
                )
            if optional is None:
                raise InferenceError("Active target evidence exceeds inference input budget")
            omitted = candidates.pop(optional)
            bounded["completeness"][omitted["state"]] = False

    def message(
        self, mode: str, context: dict[str, Any]
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        if self.usage["calls"] >= self.policy["limits"]["max_calls"]:
            raise InferenceError("Inference call budget exhausted")
        body, bounded, characters = self.prepare(mode, context)
        token = self._token()
        self.usage["calls"] += 1
        self.usage["unknown_calls"] += 1
        self.usage["input_characters"] += characters
        response = self._http(
            "Anthropic Messages",
            "POST",
            MESSAGES_URL,
            {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "anthropic-version": "2026-10-21",
            },
            body,
        )
        # Capture bounded reported usage before refusal/content/proposal checks.
        # A paid response that later fails validation still contributes to cost.
        usage = response.get("usage")
        if not isinstance(usage, dict):
            raise InferenceError("Missing Anthropic usage metrics")
        call_usage: dict[str, int] = {}
        for key, maximum in (
            ("input_tokens", 2_000_000),
            ("output_tokens", self.policy["limits"]["max_output_tokens"]),
        ):
            value = usage.get(key)
            if type(value) is not int or not 0 <= value <= maximum:
                raise InferenceError("Invalid Anthropic usage metrics")
            call_usage[key] = value
        for key, value in call_usage.items():
            self.usage[key] += value
        self.usage["per_call"].append(call_usage)
        self.usage["unknown_calls"] -= 1
        content = response.get("content")
        if response.get("stop_reason") != "end_turn" or not isinstance(content, list):
            raise InferenceError(
                "Anthropic response is refused, incomplete or unsupported"
            )
        texts: list[str] = []
        for block in content:
            if not isinstance(block, dict) or not isinstance(block.get("type"), str):
                raise InferenceError("Unsupported Anthropic content block")
            if block["type"] in {"thinking", "redacted_thinking"}:
                # These opaque blocks are never logged, persisted or returned.
                continue
            if block["type"] != "text" or not isinstance(block.get("text"), str):
                raise InferenceError("Unsupported Anthropic content block")
            texts.append(block["text"])
        if len(texts) != 1:
            raise InferenceError(
                "Anthropic response requires exactly one JSON text block"
            )
        output = _json(texts[0], code="messages_proposal_json_invalid")
        if not isinstance(output, dict):
            raise InferenceError("Structured proposal must be an object")
        return output, bounded


def _complete(issue: dict[str, Any], policy: dict[str, Any]) -> bool:
    return (
        policy["enabled"]
        and all(
            issue["complete"].get(k) is True
            for k in ("content", "comments", "events", "hierarchy")
        )
        and policy["hold_label"] not in issue["labels"]
    )


def capture_proposal_failure(
    error: ProposalError,
    stage: str,
    proposal: Any,
    targets: list[int],
    allowed_evidence: set[str],
) -> None:
    """Optional evidence must never mask the authoritative validation failure."""
    error.diagnostic_stage = stage
    try:
        _capture_proposal_failure(error, stage, proposal, targets, allowed_evidence)
    except Exception:
        # This isolated diagnostic operation has no authority/network effects.
        # Retain the primary error and paid usage even on unexpected capture bugs.
        error.__dict__.pop("failure_evidence", None)


def _view(issue: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in issue.items()
        if key not in {"fingerprint", "event_watermark"}
    }


def _classifier_context(
    issue: dict[str, Any], policy: dict[str, Any]
) -> dict[str, Any]:
    return {
        "types": policy["types"],
        "type_definitions": policy.get(
            "type_definitions",
            {
                name: _DEFAULT_TYPE_DEFINITIONS[name]
                for name in policy["types"]
                if name in _DEFAULT_TYPE_DEFINITIONS
            },
        ),
        "labels": {key: policy["labels"][key] for key in policy["classifier_labels"]},
        "target": _view(issue),
    }


def _context_evidence(mode: str, context: dict[str, Any]) -> set[str]:
    """Only identifiers present in the final, possibly pruned request."""
    targets = (
        context.get("targets", []) if mode == "group" else [context["target"]]
    )
    allowed: set[str] = set()
    for target in targets:
        allowed.update(evidence_ids(target))
    if mode != "classify":
        allowed.update(f"issue:{issue['number']}" for issue in context["candidates"])
    return allowed


def _organizer_context(
    issue: dict[str, Any], snapshot: dict[str, Any], policy: dict[str, Any]
) -> dict[str, Any]:
    return {
        "priority_rubric": policy["priority_labels"],
        "bot_login": policy["bot_login"],
        "target": _view(issue),
        "classification_is_projection": True,
        "candidates": snapshot["candidates"],
        "completeness": snapshot["completeness"],
    }


def _comparison_scope(
    snapshot: dict[str, Any], context: dict[str, Any]
) -> dict[str, Any]:
    """Validate link evidence against what this model call actually received."""
    return {
        **snapshot,
        "candidates": context["candidates"],
        "completeness": context["completeness"],
    }


def infer(
    snapshot: dict[str, Any],
    policy: dict[str, Any],
    request: Transport | None = None,
    *,
    failure_evidence: list[bytes] | None = None,
) -> dict[str, Any]:
    """Infer proposals only; never mutate GitHub, emit raw content or expose tokens.

    Callers filter unchanged completed event/catchup work through writer's strict
    eligibility helper first. Explicit group mode retains complete member context.
    Catchup never implies grouping: weekly/manual grouping is an explicit mode.
    Runtime is capped to nine minutes, requests to 30 seconds, and configured
    call/character/output budgets apply per request with bounded aggregate usage.
    Failures expose numeric-only error.usage; unknown_calls identifies attempts
    lacking valid API usage and must be reported as unknown cost, not free.
    """
    policy = validate_policy(policy)
    client = _Client(policy, request)
    try:
        validate_snapshot(snapshot, policy)
        eligible_count = sum(_complete(issue, policy) for issue in snapshot["targets"])
        if eligible_count > effective_target_limit(policy, snapshot["mode"]):
            raise InferenceError(
                "Eligible targets exceed mode-specific inference budget"
            )
        return _infer(snapshot, policy, client, failure_evidence)
    except (InferenceError, ProposalError) as error:
        # Metrics are numeric-only and defensively copied; provider content,
        # credentials and discarded thinking cannot escape through this field.
        error.usage = copy.deepcopy(client.usage)
        raise


def _infer(
    snapshot: dict[str, Any],
    policy: dict[str, Any],
    client: _Client,
    failure_evidence: list[bytes] | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "version": 1,
        "repository": snapshot["repository"],
        "policy_hash": snapshot["policy_hash"],
        "mode": snapshot["mode"],
        "decisions": [],
        "rejections": [],
        "groups": [],
        "usage": {
            "calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "input_characters": 0,
            "per_call": [],
            "unknown_calls": 0,
        },
        "grouping": {"status": "not_requested", "checked_at": snapshot["generated_at"]},
    }
    if snapshot["mode"] != "group":
        # The existing issue/open comparison context is already known. Reject
        # irreducibly oversized later-stage work before acquiring credentials.
        for issue in snapshot["targets"]:
            if _complete(issue, policy):
                client.prepare("classify", _classifier_context(issue, policy))
                client.prepare("organize", _organizer_context(issue, snapshot, policy))
    if snapshot["mode"] == "group":
        result["grouping"]["status"] = "skipped"
        targets = [i for i in snapshot["targets"] if _complete(i, policy)]
        if snapshot["targets"] and len(targets) != len(snapshot["targets"]):
            result["grouping"]["status"] = "incomplete"
        if len(targets) >= policy["limits"]["min_group_size"]:
            proposal, context = client.message(
                "group",
                {
                    "policy": {
                        "min_group_size": policy["limits"]["min_group_size"],
                        "max_groups": policy["limits"]["max_groups"],
                    },
                    "targets": [_view(i) for i in targets],
                    "candidates": snapshot["candidates"],
                    "completeness": snapshot["completeness"],
                },
            )
            if set(proposal) != {"groups"}:
                error = ProposalError("Unknown or missing grouping response fields")
                capture_proposal_failure(
                    error,
                    "group",
                    proposal,
                    [i["number"] for i in targets],
                    set().union(*(evidence_ids(i) for i in targets)),
                )
                raise error
            try:
                result["groups"] = validate_groups(
                    proposal["groups"], _comparison_scope(snapshot, context), policy
                )
            except ProposalError as error:
                capture_proposal_failure(
                    error,
                    "group",
                    proposal,
                    [i["number"] for i in targets],
                    set().union(*(evidence_ids(i) for i in targets))
                    | {f"issue:{i['number']}" for i in context["candidates"]},
                )
                raise
            result["grouping"]["status"] = "analyzed"
    else:
        for index, issue in enumerate(snapshot["targets"]):
            if not _complete(issue, policy):
                classification: dict[str, Any] = {
                    "abstain": True,
                    "type": None,
                    "labels": [],
                    "rationale": "Manual hold or incomplete collected evidence requires review.",
                    "evidence": [],
                }
                result["decisions"].append(
                    {
                        "issue": issue["number"],
                        "classifier": classification,
                        "organizer": None,
                    }
                )
                continue
            remaining = sum(
                _complete(item, policy) for item in snapshot["targets"][index + 1 :]
            )
            retried = False

            def generate(
                stage: str, request_context: dict[str, Any]
            ) -> dict[str, Any]:
                nonlocal retried
                while True:
                    proposal, actual = client.message(stage, request_context)
                    try:
                        return (
                            validate_classifier(proposal, issue, policy)
                            if stage == "classify"
                            else validate_organizer(
                                proposal,
                                issue,
                                _comparison_scope(snapshot, actual),
                                policy,
                            )
                        )
                    except ProposalError as error:
                        capture_proposal_failure(
                            error,
                            stage,
                            proposal,
                            [issue["number"]],
                            _context_evidence(stage, actual),
                        )
                        # Reserve remaining targets' classifier/organizer pairs
                        # plus this retry and any following organizer call.
                        needed = 2 * remaining + (2 if stage == "classify" else 1)
                        available = (
                            policy["limits"]["max_calls"] - client.usage["calls"]
                        )
                        if not retried and available >= needed:
                            retried = True
                            continue
                        raise

            try:
                classification = generate(
                    "classify", _classifier_context(issue, policy)
                )
                organization = None
                if not classification["abstain"]:
                    projected = copy.deepcopy(issue)
                    projected["type"] = classification["type"]
                    projected["labels"] = sorted(
                        (
                            set(issue["labels"])
                            - set(policy["classifier_labels"])
                            - {policy["triage_label"]}
                        )
                        | set(classification["labels"])
                    )
                    organization = generate(
                        "organize", _organizer_context(projected, snapshot, policy)
                    )
            except ProposalError as error:
                diagnostic = proposal_diagnostics(error)
                result["rejections"].append(
                    {
                        "issue": issue["number"],
                        "error_code": diagnostic["error_code"],
                        "stage": diagnostic["error_stage"],
                    }
                )
                evidence = proposal_failure_evidence(error)
                if failure_evidence is not None and evidence is not None:
                    failure_evidence.append(evidence)
                continue
            result["decisions"].append(
                {
                    "issue": issue["number"],
                    "classifier": classification,
                    "organizer": organization,
                }
            )
    result["usage"] = client.usage
    return validate_bundle(result, snapshot, policy)
