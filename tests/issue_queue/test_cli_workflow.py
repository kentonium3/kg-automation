"""Hosted CLI contracts using the real collector, inference and writer interfaces."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile
from typing import Any, cast

import pytest

from scripts.issue_queue import __main__ as cli
from scripts.issue_queue import model as model_module
from scripts.issue_queue.model import InferenceError
from scripts.issue_queue.proposals import ProposalError
from tests.issue_queue.test_inference import HTTP, classifier, organizer
from tests.issue_queue.test_writer import API, group, receipt


@pytest.mark.parametrize("stage", ["classify", "organize", "group"])
def test_prose_refusal_isolates_issue_with_exact_usage_and_neutral_writer_success(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    stage: str,
) -> None:
    api = API(3 if stage == "group" else 1)
    snapshot, output, rejected = (
        tmp_path / "snapshot.json",
        tmp_path / "bundle.json",
        tmp_path / "rejected.json",
    )
    collect_args = [
        "collect",
        "--repository",
        "example/project",
        "--mode",
        "group" if stage == "group" else "event",
        "--runtime-revision",
        "b" * 40,
        "--output",
        str(snapshot),
    ]
    if stage != "group":
        collect_args += ["--issue", "1"]
    assert cli.main(collect_args, github_request=api) == 0
    capsys.readouterr()
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    bad = "CANARYPRIVATE Reports share symptoms without asserting a common root cause."
    good = "CANARYPRIVATE Reports share the observed symptom."

    def outputs(text: str) -> list[dict[str, Any]]:
        if stage == "group":
            return [{"groups": [group(parent=None) | {"rationale": text}]}]
        classification = classifier(
            evidence=["issue:1"], rationale=text if stage == "classify" else good
        )
        organization = organizer(
            evidence=["issue:1"], rationale=text if stage == "organize" else good
        )
        if text == bad:
            return [classification, classification] if stage == "classify" else [classification, organization, organization]
        return [classification, organization]

    actual_writer = getattr(cli, "apply")

    def forbidden_writer(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("rejected inference must not invoke writer")

    monkeypatch.setattr(cli, "apply", forbidden_writer)
    request = HTTP(outputs(bad))
    infer_args = ["infer", "--snapshot", str(snapshot), "--output", str(output)]
    assert (
        cli.main(
            [*infer_args, "--failure-output", str(rejected)], inference_request=request
        )
        == (1 if stage == "group" else 0)
    )
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    calls = {"classify": 2, "organize": 3, "group": 1}[stage]
    if stage == "group":
        assert result["error_code"] == "proposal_text_invalid" and result["error_stage"] == stage
        assert not output.exists()
    else:
        assert result["status"] == "partial" and result["rejected"] == 1 and result["processed"] == 0
        assert json.loads(output.read_text())["rejections"] == [
            {"issue": 1, "error_code": "proposal_text_invalid", "stage": stage}
        ]
    assert result["usage"]["calls"] == calls and result["usage"]["unknown_calls"] == 0
    assert (
        result["usage"]["input_tokens"] == 100 * calls
        and result["usage"]["output_tokens"] == 50 * calls
    )
    assert (
        len([call for call in request.calls if call[1].endswith("/v1/messages")])
        == calls
    )
    assert not api.writes
    artifact = json.loads(rejected.read_bytes())
    if stage != "group":
        assert artifact["version"] == 2 and artifact["untrusted"] is True
        assert len(artifact["failures"]) == 1
        artifact = artifact["failures"][0]
    assert (
        artifact["untrusted"] is True
        and artifact["error_code"] == "proposal_text_invalid"
    )
    assert bad in rejected.read_text() and len(rejected.read_bytes()) <= 65536
    assert all(
        "CANARYPRIVATE" not in surface and "Traceback" not in surface
        for surface in (captured.out, captured.err, summary.read_text())
    )
    monkeypatch.setattr(cli, "apply", actual_writer)
    if stage != "group":
        assert cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(output)],
            github_request=api,
        ) == 1
        assert not api.writes
    assert cli.main(infer_args, inference_request=HTTP(outputs(good))) == 0
    validated = json.loads(output.read_text())
    assert good in json.dumps(validated)
    writer_args = ["--snapshot", str(snapshot), "--bundle", str(output)]
    assert cli.main(["preview", *writer_args], github_request=api) == 0
    assert not api.writes
    assert cli.main(["apply", *writer_args], github_request=api) == 0
    saved = receipt(api, kind="group" if stage == "group" else "issue")
    assert (
        saved[
            "rationale"
            if stage == "group"
            else "classification_rationale"
            if stage == "classify"
            else "organization_rationale"
        ]
        == good
    )
    if stage == "group":
        assert api.parents == {1: 4, 2: 4, 3: 4}
    else:
        assert api.issues[1]["type"] == {"name": "Bug"}


@pytest.mark.parametrize(
    ("outputs", "code", "stage", "calls"),
    [
        (
            [classifier(rationale="CANARY_PRIVATE_" + "x" * 501)],
            "proposal_text_invalid",
            "classify",
            1,
        ),
        (
            [classifier(evidence=["issue:999"])],
            "proposal_evidence_invalid",
            "classify",
            1,
        ),
        (
            [classifier(labels=["unapproved"])],
            "classifier_labels_invalid",
            "classify",
            1,
        ),
        (
            [
                classifier(evidence=["issue:1"]),
                organizer(
                    evidence=["issue:1"],
                    duplicates=[
                        {
                            "issue": 1,
                            "rationale": "Same symptom",
                            "evidence": ["issue:1"],
                        }
                    ],
                ),
            ],
            "duplicate_relationship_invalid",
            "organize",
            2,
        ),
    ],
)
def test_rejected_application_evidence_is_separate_and_public_metadata_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    outputs: list[dict[str, Any]],
    code: str,
    stage: str,
    calls: int,
) -> None:
    api = API()
    snapshot, _, _ = pipeline(tmp_path, api)
    capsys.readouterr()
    summary = tmp_path / "summary"
    command_output = tmp_path / "github-output"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setenv("GITHUB_OUTPUT", str(command_output))
    artifact, validated = tmp_path / "rejected.json", tmp_path / "new-bundle.json"
    # The final invalid output is regenerated once, never repaired in place.
    http = HTTP([*outputs, copy.deepcopy(outputs[-1])])
    assert (
        cli.main(
            [
                "infer",
                "--snapshot",
                str(snapshot),
                "--output",
                str(validated),
                "--failure-output",
                str(artifact),
            ],
            inference_request=http,
            github_request=api,
        )
        == 0
    )
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    calls += 1
    assert result["status"] == "partial" and result["rejected"] == 1
    bundle = json.loads(validated.read_text())
    assert bundle["decisions"] == [] and bundle["rejections"] == [
        {"issue": 1, "error_code": code, "stage": stage}
    ]
    assert result["usage"]["calls"] == calls
    assert result["usage"]["input_tokens"] == 100 * calls
    assert result["usage"]["output_tokens"] == 50 * calls
    assert result["usage"]["unknown_calls"] == 0
    assert not api.writes
    evidence = json.loads(artifact.read_bytes())
    assert evidence["version"] == 2 and evidence["untrusted"] is True
    assert len(evidence["failures"]) == 1
    evidence = evidence["failures"][0]
    assert evidence["error_code"] == code and evidence["error_stage"] == stage
    assert evidence["targets"] == [1]
    assert len(artifact.read_bytes()) <= 65536
    assert artifact.stat().st_mode & 0o777 == 0o600
    assert command_output.read_text() == "failure_evidence=true\n"
    for surface in (captured.out, captured.err, summary.read_text()):
        assert "CANARY_PRIVATE" not in surface and "Traceback" not in surface
    assert len([c for c in http.calls if c[1].endswith("/v1/messages")]) == calls


def test_valid_inference_does_not_create_failure_evidence(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    snapshot, _, _ = pipeline(tmp_path, API())
    capsys.readouterr()
    artifact, validated = tmp_path / "rejected.json", tmp_path / "new-bundle.json"
    assert (
        cli.main(
            [
                "infer",
                "--snapshot",
                str(snapshot),
                "--output",
                str(validated),
                "--failure-output",
                str(artifact),
            ],
            inference_request=HTTP(
                [classifier(evidence=["issue:1"]), organizer(evidence=["issue:1"])]
            ),
        )
        == 0
    )
    assert validated.exists() and not artifact.exists()


@pytest.mark.parametrize(
    "kind",
    [
        "snapshot",
        "validated",
        "summary",
        "command",
        "env",
        "path",
        "existing",
        "hardlink",
        "symlink",
        "ancestor",
        "device",
    ],
)
def test_failure_destination_rejected_before_paid_inference(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    kind: str,
) -> None:
    snapshot, _, _ = pipeline(tmp_path, API())
    capsys.readouterr()
    validated = tmp_path / "new-bundle.json"
    protected = tmp_path / "protected"
    protected.write_text("preserve me")
    destination = protected
    if kind == "snapshot":
        destination = snapshot
    elif kind == "validated":
        destination = validated
    elif kind in {"summary", "command", "env", "path"}:
        destination = tmp_path / "public-channel"
        monkeypatch.setenv(
            {
                "summary": "GITHUB_STEP_SUMMARY",
                "command": "GITHUB_OUTPUT",
                "env": "GITHUB_ENV",
                "path": "GITHUB_PATH",
            }[kind],
            str(destination),
        )
    elif kind == "symlink":
        destination = tmp_path / "link"
        destination.symlink_to(protected)
    elif kind == "hardlink":
        destination = tmp_path / "hardlink"
        destination.hardlink_to(protected)
    elif kind == "ancestor":
        link = tmp_path / "dirlink"
        link.symlink_to(tmp_path, target_is_directory=True)
        destination = link / "new-evidence"
    elif kind == "device":
        destination = Path("/dev/stdout")
    http = HTTP([])
    assert (
        cli.main(
            [
                "infer",
                "--snapshot",
                str(snapshot),
                "--output",
                str(validated),
                "--failure-output",
                str(destination),
            ],
            inference_request=http,
        )
        == 1
    )
    result = json.loads(capsys.readouterr().out)
    assert result["new_model_calls"] == 0 and not http.calls
    assert protected.read_text() == "preserve me"


def test_proposal_metadata_and_capture_failure_cannot_leak_or_erase_usage(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    snapshot, _, _ = pipeline(tmp_path, API())
    capsys.readouterr()
    error = ProposalError("CANARY_PRIVATE_EXCEPTION")
    error.__dict__.update(
        diagnostic_code=["CANARY_PRIVATE"],
        diagnostic_stage={"CANARY_PRIVATE": 1},
        usage={
            "calls": 1,
            "input_tokens": 100,
            "output_tokens": 50,
            "input_characters": 1000,
            "unknown_calls": 0,
            "per_call": [{"input_tokens": 100, "output_tokens": 50}],
        },
    )

    def fail(*args: Any, **kwargs: Any) -> Any:
        raise error

    monkeypatch.setattr(cli, "infer", fail)
    assert (
        cli.main(
            ["infer", "--snapshot", str(snapshot), "--output", str(tmp_path / "unused")]
        )
        == 1
    )
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert (
        result["error_code"] == "proposal_validation_failed"
        and result["error_stage"] == "validation"
    )
    assert result["usage"]["input_tokens"] == 100
    assert "CANARY_PRIVATE" not in captured.out + captured.err


@pytest.mark.parametrize("failure", ["capture", "write"])
def test_optional_diagnostic_failure_preserves_primary_usage(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    failure: str,
) -> None:
    snapshot, _, _ = pipeline(tmp_path, API())
    capsys.readouterr()
    if failure == "capture":

        def broken(*args: Any, **kwargs: Any) -> None:
            raise RuntimeError("CANARY_PRIVATE_CAPTURE")

        monkeypatch.setattr(model_module, "_capture_proposal_failure", broken)
    else:
        # Optional diagnostics report a failed write without affecting bundle I/O.
        monkeypatch.setattr(cli, "_diagnostic_write", lambda *args, **kwargs: False)
    validated, artifact = tmp_path / "new.json", tmp_path / "rejected.json"
    command_output = tmp_path / "github-output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(command_output))
    assert (
        cli.main(
            [
                "infer",
                "--snapshot",
                str(snapshot),
                "--output",
                str(validated),
                "--failure-output",
                str(artifact),
            ],
            inference_request=HTTP([classifier(rationale="x" * 501)] * 2),
        )
        == 0
    )
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert result["status"] == "partial" and result["rejected"] == 1
    assert json.loads(validated.read_text())["rejections"] == [
        {"issue": 1, "error_code": "proposal_text_invalid", "stage": "classify"}
    ]
    assert result["usage"]["calls"] == 2 and result["usage"]["input_tokens"] == 200
    assert result["usage"]["unknown_calls"] == 0
    assert not artifact.exists()
    assert not command_output.exists()
    assert "CANARY_PRIVATE" not in captured.out + captured.err


@pytest.mark.parametrize(
    "value",
    [
        {"rationale": {"access_token": "CANARY_PRIVATE_CREDENTIAL"}},
        {"extra": {"headers": "CANARY_PRIVATE_PROVIDER"}},
        {"labels": [{"authorization": "CANARY_PRIVATE_AUTH"}]},
    ],
)
def test_rejected_typed_projection_excludes_unknown_and_wrong_type_subtrees(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    value: dict[str, Any],
) -> None:
    snapshot, _, _ = pipeline(tmp_path, API())
    capsys.readouterr()
    artifact = tmp_path / "rejected.json"
    assert (
        cli.main(
            [
                "infer",
                "--snapshot",
                str(snapshot),
                "--output",
                str(tmp_path / "new.json"),
                "--failure-output",
                str(artifact),
            ],
            inference_request=HTTP([classifier(evidence=["issue:1"], **value)] * 2),
        )
        == 0
    )
    raw = artifact.read_text()
    assert (
        "CANARY_PRIVATE" not in raw
        and "access_token" not in raw
        and "headers" not in raw
    )
    envelope = json.loads(raw)
    assert envelope["version"] == 2 and envelope["untrusted"] is True
    assert len(envelope["failures"]) == 1 and envelope["failures"][0]["omissions"]


def test_group_rejection_captures_group_stage_without_writer(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    api = API(4)
    snapshot, validated, artifact = (
        tmp_path / "snapshot.json",
        tmp_path / "new.json",
        tmp_path / "rejected.json",
    )
    assert (
        cli.main(
            [
                "collect",
                "--repository",
                "example/project",
                "--mode",
                "group",
                "--runtime-revision",
                "b" * 40,
                "--output",
                str(snapshot),
            ],
            github_request=api,
        )
        == 0
    )
    capsys.readouterr()
    assert (
        cli.main(
            [
                "infer",
                "--snapshot",
                str(snapshot),
                "--output",
                str(validated),
                "--failure-output",
                str(artifact),
            ],
            inference_request=HTTP([{"groups": [group(members=[1, 1, 2])]}]),
            github_request=api,
        )
        == 1
    )
    result = json.loads(capsys.readouterr().out)
    assert (
        result["error_code"] == "group_membership_invalid"
        and result["error_stage"] == "group"
    )
    assert result["usage"]["calls"] == 1
    assert json.loads(artifact.read_bytes())["error_stage"] == "group"
    assert not validated.exists() and not api.writes


@pytest.mark.parametrize("stage", ["oidc", "federation", "messages"])
@pytest.mark.parametrize(
    "failure",
    ["http", "transport", "json", "duplicate-json", "deep-json", "oversize", "object"],
)
def test_inference_diagnostics_preserve_confidentiality_and_accounting(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    stage: str,
    failure: str,
) -> None:
    api = API()
    snapshot, _, _ = pipeline(tmp_path, api)  # Same-fixture success control.
    capsys.readouterr()
    summary_path = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_path))
    sentinel = "CANARY_PRIVATE_credential_body_header_exception"
    endpoints = {
        "oidc": ".actions.githubusercontent.com/",
        "federation": "/v1/oauth/token",
        "messages": "/v1/messages",
    }

    class Failed(HTTP):
        def __call__(
            self,
            method: str,
            url: str,
            headers: dict[str, str],
            payload: bytes | None,
            timeout: float,
        ) -> tuple[int, dict[str, str], bytes]:
            if endpoints[stage] not in url:
                return super().__call__(method, url, headers, payload, timeout)
            if failure == "transport":
                raise RuntimeError(sentinel)
            raw = {
                "http": json.dumps({"error": sentinel}).encode(),
                "json": ("{" + sentinel).encode(),
                "duplicate-json": json.dumps({"secret": sentinel})[:-1].encode()
                + b',"secret":"duplicate"}',
                "deep-json": b"[" * 100000 + b"0" + b"]" * 100000,
                "oversize": (sentinel + "x" * 2_000_001).encode(),
                "object": json.dumps([sentinel]).encode(),
            }[failure]
            return 401 if failure == "http" else 200, {"Private": sentinel}, raw

    output = tmp_path / "failed-proposal.json"
    assert (
        cli.main(
            ["infer", "--snapshot", str(snapshot), "--output", str(output)],
            inference_request=Failed(),
        )
        == 1
    )
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    suffix = {
        "http": "http_failed",
        "transport": "transport_failed",
        "json": "response_json_invalid",
        "duplicate-json": "response_json_invalid",
        "deep-json": "response_json_invalid",
        "oversize": "response_too_large",
        "object": "response_invalid",
    }[failure]
    assert result["error_code"] == f"{stage}_{suffix}"
    assert result["error_stage"] == stage
    if failure == "http":
        assert result["http_status"] == 401
    else:
        assert "http_status" not in result
    calls = int(stage == "messages")
    assert result["new_model_calls"] == result["usage"]["calls"] == calls
    assert result["usage"]["unknown_calls"] == calls
    assert result["cost"]["estimated_usd"] == (None if calls else "0")
    assert not output.exists()
    assert api.writes == []
    summary = summary_path.read_text()
    assert result["error_code"] in summary and f"stage: {stage}" in summary
    for surface in (captured.out, captured.err, summary):
        assert sentinel not in surface and "Traceback" not in surface
        assert "sk-ant-oat01-fixture" not in surface
        assert "https://api.anthropic.com/v1/oauth/token" not in surface


@pytest.mark.parametrize(
    ("code", "status", "expected_code", "expected_status"),
    [
        ("PRIVATE_CODE", 401, "inference_failed", None),
        (["PRIVATE_CODE"], 401, "inference_failed", None),
        (None, 401, "inference_failed", None),
        ("federation_http_failed", True, "federation_http_failed", None),
        ("federation_http_failed", 600, "federation_http_failed", None),
        ("federation_http_failed", "401", "federation_http_failed", None),
        ("federation_http_failed", 401, "federation_http_failed", 401),
        ("federation_scope_invalid", 401, "federation_scope_invalid", None),
    ],
)
def test_cli_revalidates_mutable_diagnostics_at_emission(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    code: Any,
    status: Any,
    expected_code: str,
    expected_status: int | None,
) -> None:
    snapshot, _, _ = pipeline(tmp_path, API())
    capsys.readouterr()
    summary_path = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_path))
    error = InferenceError("CANARY_PRIVATE_EXCEPTION")
    error.__dict__.update(
        diagnostic_code=code, http_status=status, error_stage="CANARY_PRIVATE_STAGE"
    )

    def fail(*args: Any, **kwargs: Any) -> Any:
        raise error

    monkeypatch.setattr(cli, "infer", fail)
    assert (
        cli.main(
            ["infer", "--snapshot", str(snapshot), "--output", str(tmp_path / "unused")]
        )
        == 1
    )
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert result["error_code"] == expected_code
    assert result["error_stage"] == (
        "inference" if expected_code == "inference_failed" else "federation"
    )
    assert result.get("http_status") == expected_status
    assert ("http_status" in result) == (expected_status is not None)
    for surface in (captured.out, captured.err, summary_path.read_text()):
        assert "CANARY_PRIVATE" not in surface and "PRIVATE_CODE" not in surface


@pytest.fixture(autouse=True)
def environment(monkeypatch: pytest.MonkeyPatch) -> None:
    values = {
        "GITHUB_TOKEN": "private-fake-repository-token",
        "GITHUB_REPOSITORY": "example/project",
        "GITHUB_ACTOR": "operator",
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REF": "refs/heads/main",
        "ACTIONS_ID_TOKEN_REQUEST_URL": "https://vstoken.actions.githubusercontent.com/job/oidctoken?api-version=2",
        "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "fake-oidc-request-token",
        "ANTHROPIC_ORGANIZATION_ID": "00000000-0000-0000-0000-000000000001",
        "ANTHROPIC_FEDERATION_RULE_ID": "fdrl_fake12345678",
        "ANTHROPIC_SERVICE_ACCOUNT_ID": "svac_fake12345678",
        "ANTHROPIC_EXPECTED_SCOPE": "workspace:developer",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    for key in (
        "ANTHROPIC_WORKSPACE_ID",
        "GITHUB_OUTPUT",
        "GITHUB_STEP_SUMMARY",
        "GITHUB_ACTIONS",
        "GITHUB_RUN_ID",
        "GITHUB_RUN_ATTEMPT",
        "ISSUE_QUEUE_RUNTIME_SHA",
        "ISSUE_QUEUE_WORKFLOW_REPOSITORY",
    ):
        monkeypatch.delenv(key, raising=False)


def hosted(
    monkeypatch: pytest.MonkeyPatch, run: str = "123", attempt: str = "1"
) -> None:
    for key, value in {
        "GITHUB_ACTIONS": "true",
        "GITHUB_RUN_ID": run,
        "GITHUB_RUN_ATTEMPT": attempt,
        "ISSUE_QUEUE_RUNTIME_SHA": "b" * 40,
        "ISSUE_QUEUE_WORKFLOW_REPOSITORY": "kentonium3/kg-automation",
    }.items():
        monkeypatch.setenv(key, value)


def pipeline(
    tmp_path: Path, api: API, *, takeover: bool = False, issue_number: int = 1
) -> tuple[Path, Path, list[str]]:
    snapshot = tmp_path / "snapshot.json"
    bundle = tmp_path / "proposal.json"
    flags = ["--takeover"] if takeover else []
    assert (
        cli.main(
            [
                "collect",
                "--repository",
                "example/project",
                "--mode",
                "event",
                "--issue",
                str(issue_number),
                "--runtime-revision",
                "b" * 40,
                "--output",
                str(snapshot),
                *flags,
            ],
            github_request=api,
        )
        == 0
    )
    model = HTTP(
        [
            classifier(evidence=[f"issue:{issue_number}"]),
            organizer(evidence=[f"issue:{issue_number}"]),
        ]
    )
    assert (
        cli.main(
            ["infer", "--snapshot", str(snapshot), "--output", str(bundle), *flags],
            inference_request=model,
        )
        == 0
    )
    return snapshot, bundle, flags


def test_cli_manual_batch_preview_digest_and_mismatch_are_metadata_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    api = API(2)
    snapshot, proposal = tmp_path / "snapshot.json", tmp_path / "proposal.json"
    assert (
        cli.main(
            [
                "collect",
                "--repository",
                "example/project",
                "--mode",
                "catchup",
                "--issues",
                "2, 1",
                "--runtime-revision",
                "b" * 40,
                "--output",
                str(snapshot),
            ],
            github_request=api,
        )
        == 0
    )
    assert [
        i["number"] for i in json.loads(snapshot.read_text())["snapshot"]["targets"]
    ] == [2, 1]
    # Distinct target evidence on the actual inference path.
    outputs = [
        out
        for n in (2, 1)
        for out in [
            classifier(evidence=[f"issue:{n}"]),
            organizer(evidence=[f"issue:{n}"]),
        ]
    ]
    assert (
        cli.main(
            ["infer", "--snapshot", str(snapshot), "--output", str(proposal)],
            inference_request=HTTP(outputs),
        )
        == 0
    )
    capsys.readouterr()
    summary, command_output = tmp_path / "summary", tmp_path / "outputs"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setenv("GITHUB_OUTPUT", str(command_output))
    args = ["--snapshot", str(snapshot), "--bundle", str(proposal)]
    assert cli.main(["preview", *args], github_request=api) == 0
    digest = json.loads(capsys.readouterr().out)["actions_digest"]
    assert (
        len(digest) == 64
        and digest in summary.read_text()
        and f"actions_digest={digest}" in command_output.read_text()
    )
    altered = json.loads(proposal.read_text())
    altered["decisions"][-1]["classifier"]["type"] = "Feature"
    proposal.write_text(json.dumps(altered))
    assert (
        cli.main(
            ["apply", *args, "--expected-actions-digest", digest], github_request=api
        )
        == 1
    )
    failure = json.loads(capsys.readouterr().out)
    assert (
        failure["actions_digest_mismatch"] is True
        and failure["actions_digest"] != digest
    )
    assert not api.writes and failure["new_model_calls"] == 0
    altered["decisions"][-1]["classifier"]["type"] = "Bug"
    proposal.write_text(json.dumps(altered))
    assert (
        cli.main(
            ["apply", *args, "--expected-actions-digest", digest], github_request=api
        )
        == 0
    )


@pytest.mark.parametrize(
    "value", ["", "1,,2", "0", "1,1", "1,01", "1\t,2", "１,2", "1,", "9" * 1025]
)
def test_cli_invalid_csv_fails_before_policy_or_issue_requests(
    tmp_path: Path, value: str
) -> None:
    def forbidden(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("invalid format must not reach network")

    with pytest.raises(SystemExit):
        cli.main(
            [
                "collect",
                "--repository",
                "example/project",
                "--issues",
                value,
                "--output",
                str(tmp_path / "unused"),
            ],
            github_request=forbidden,
        )


@pytest.mark.parametrize("control", ["issues", "digest"])
def test_hosted_automatic_events_cannot_use_manual_controls(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    control: str,
) -> None:
    hosted(monkeypatch)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "issues")
    flag = (
        ["--issues", "1"]
        if control == "issues"
        else ["--expected-actions-digest", "a" * 64]
    )

    def forbidden(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("nonmanual control must not reach network")

    assert (
        cli.main(
            [
                "collect",
                "--repository",
                "example/project",
                "--output",
                str(tmp_path / "unused"),
                *flag,
            ],
            github_request=forbidden,
        )
        == 1
    )
    assert json.loads(capsys.readouterr().out)["new_model_calls"] == 0


@pytest.mark.parametrize(
    "value", ["a" * 63, "A" * 64, "CANARY_PRIVATE\ncommand=bad", "a" * 65]
)
def test_malformed_expected_digest_is_rejected_before_paid_or_collection_work(
    tmp_path: Path, value: str
) -> None:
    def forbidden(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("malformed guard must not reach network")

    with pytest.raises(SystemExit):
        cli.main(
            [
                "collect",
                "--repository",
                "example/project",
                "--output",
                str(tmp_path / "unused"),
                "--expected-actions-digest",
                value,
            ],
            github_request=forbidden,
        )


def test_cli_does_not_emit_hostile_writer_digest_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from scripts.issue_queue.writer import WriterError

    snapshot, proposal, _ = pipeline(tmp_path, API())
    capsys.readouterr()
    summary = tmp_path / "summary"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

    def rejected(*args: Any, **kwargs: Any) -> Any:
        raise WriterError(
            "CANARY_PRIVATE",
            {
                "actions_digest": "CANARY_PRIVATE",
                "actions_digest_mismatch": "true",
                "usage": {
                    "calls": 1,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "input_characters": 100,
                    "unknown_calls": 1,
                    "per_call": [],
                },
            },
        )

    monkeypatch.setattr(cli, "apply", rejected)
    assert (
        cli.main(["apply", "--snapshot", str(snapshot), "--bundle", str(proposal)]) == 1
    )
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert "actions_digest" not in result and "actions_digest_mismatch" not in result
    assert (
        result["usage"]["unknown_calls"] == 1
        and result["cost"]["estimated_usd"] is None
    )
    assert "CANARY_PRIVATE" not in captured.out + captured.err + summary.read_text()


def test_cli_preview_apply_and_replay_use_real_production_interfaces(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    api = API()
    snapshot, bundle, flags = pipeline(tmp_path, api)
    assert (
        cli.main(
            ["preview", "--snapshot", str(snapshot), "--bundle", str(bundle), *flags],
            github_request=api,
        )
        == 0
    )
    assert api.writes == []
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle), *flags],
            github_request=api,
        )
        == 0
    )
    assert api.issues[1]["type"]["name"] == "Bug"
    assert "P2" in {x["name"] for x in api.issues[1]["labels"]}
    assert "needs-triage" not in {x["name"] for x in api.issues[1]["labels"]}
    writes = len(api.writes)
    model = HTTP([])
    assert (
        cli.main(
            [
                "collect",
                "--repository",
                "example/project",
                "--mode",
                "event",
                "--issue",
                "1",
                "--runtime-revision",
                "b" * 40,
                "--output",
                str(snapshot),
            ],
            github_request=api,
        )
        == 0
    )
    assert (
        cli.main(
            ["infer", "--snapshot", str(snapshot), "--output", str(bundle)],
            inference_request=model,
        )
        == 0
    )
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)],
            github_request=api,
        )
        == 0
    )
    assert model.calls == []
    assert len(api.writes) == writes
    for line in capsys.readouterr().out.splitlines():
        summary = json.loads(line)
        assert "PRIVATE" not in line and "private-fake" not in line
        assert isinstance(summary["status"], str)


@pytest.mark.parametrize(
    "change",
    [
        None,
        "member",
        "member-comment",
        "other-target",
        "candidate",
        "new-report",
        "policy",
        "parent-link",
        "parent-purpose",
    ],
)
def test_group_cli_skips_unchanged_inference_but_reconsiders_new_context(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: str | None,
) -> None:
    api = API(5)
    api.issues[5]["state"] = "closed"  # comparison context outside selected targets
    snapshot, bundle = tmp_path / "snapshot.json", tmp_path / "bundle.json"

    def collect_group() -> None:
        assert (
            cli.main(
                [
                    "collect",
                    "--repository",
                    "example/project",
                    "--mode",
                    "group",
                    "--runtime-revision",
                    "b" * 40,
                    "--output",
                    str(snapshot),
                ],
                github_request=api,
            )
            == 0
        )

    collect_group()
    initial = HTTP([{"groups": [group()]}])
    assert (
        cli.main(
            ["infer", "--snapshot", str(snapshot), "--output", str(bundle)],
            inference_request=initial,
        )
        == 0
    )
    assert json.loads(bundle.read_text())["usage"]["calls"] == 1
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)],
            github_request=api,
        )
        == 0
    )
    assert api.parents == {1: 6, 2: 6, 3: 6}
    # Trusted receipt/provenance edits and their incidental native timestamps
    # are not new symptom evidence, including timestamps in the parent's children.
    row = receipt(api, kind="group")
    context = {
        "repository": "example/project",
        "workflow_repository": "kentonium3/kg-automation",
        "workflow_revision": "b" * 40,
        "run_id": 50,
        "run_attempt": 1,
    }
    row["provenance"] = {"origin": context, "resumptions": [{**context, "run_id": 60}]}
    api.comments[1][0]["body"] = (
        "<!-- issue-queue:v1\n"
        + json.dumps(row)
        + "\n-->\nAuthenticated receipt update."
    )
    api.issues[1]["updated_at"] = "2026-11-30T18:00:00Z"
    before = len(api.writes)
    if change == "member":
        api.issues[2]["body"] = "The shortcut now also fails on the current build."
    elif change == "member-comment":
        api.comments[2].append(
            {
                "id": 9999,
                "body": "A maintainer supplies additional symptom evidence.",
                "user": {"login": "maintainer", "type": "User"},
                "created_at": "2026-11-30T18:00:00Z",
            }
        )
    elif change == "other-target":
        api.issues[4]["body"] = "New visible symptoms on another selected report."
    elif change == "candidate":
        api.issues[5]["body"] = "The closed comparison was resolved differently."
    elif change == "new-report":
        api.add_issue(7)
    elif change == "policy":
        api.policy["labels"]["area/ui"] = "New reviewed classification meaning."
    elif change == "parent-link":
        api.parents.pop(2)
    elif change == "parent-purpose":
        api.issues[6]["body"] = "Repurposed tracking issue."
    else:
        for key in list(os.environ):
            if key.startswith(("ANTHROPIC_", "ACTIONS_ID_TOKEN_")):
                monkeypatch.delenv(key)
    collect_group()
    handoff = json.loads(snapshot.read_text())["snapshot"]
    from scripts.issue_queue.writer import needs_apply

    assert needs_apply(handoff, api.policy) is (change is not None)
    model = HTTP([{"groups": []}])
    assert (
        cli.main(
            ["infer", "--snapshot", str(snapshot), "--output", str(bundle)],
            inference_request=model,
        )
        == 0
    )
    assert json.loads(bundle.read_text())["usage"]["calls"] == int(change is not None)
    assert bool(model.calls) is (change is not None)
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)],
            github_request=api,
        )
        == 0
    )
    assert len(api.writes) == before


@pytest.mark.parametrize(
    "change",
    [
        None,
        "selected-body",
        "selected-comment",
        "selected-history",
        "candidate-body",
        "candidate-timestamp",
    ],
)
def test_group_cli_receipt_only_selected_candidate_edits_skip_two_replays(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: str | None,
) -> None:
    api = API(5)
    api.issues[5]["state"] = "closed"
    snapshot, bundle, _ = pipeline(tmp_path, api, issue_number=4)
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)],
            github_request=api,
        )
        == 0
    )

    def collect_group() -> None:
        assert (
            cli.main(
                [
                    "collect",
                    "--repository",
                    "example/project",
                    "--mode",
                    "group",
                    "--runtime-revision",
                    "b" * 40,
                    "--output",
                    str(snapshot),
                ],
                github_request=api,
            )
            == 0
        )

    collect_group()
    assert (
        cli.main(
            ["infer", "--snapshot", str(snapshot), "--output", str(bundle)],
            inference_request=HTTP([{"groups": [group()]}]),
        )
        == 0
    )
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)],
            github_request=api,
        )
        == 0
    )
    original = api.snapshot("group", None)
    assert {i["number"] for i in original["targets"]} == {1, 2, 3, 4, 6}
    # Issue 4 is selected full evidence, but not a group member or its parent.
    api.comments[4][0]["body"] += "\nAuthenticated administrative receipt edit."
    api.issues[4]["updated_at"] = "2026-11-30T18:00:00Z"
    fresh = api.snapshot("group", None)
    assert {i["number"]: i["fingerprint"] for i in fresh["targets"]} == {
        i["number"]: i["fingerprint"] for i in original["targets"]
    }
    if change == "selected-body":
        api.issues[4]["body"] = "Substantive new symptoms on the selected report."
    elif change == "selected-comment":
        api.comments[4].append(
            {
                "id": 9999,
                "body": "Additional human symptom evidence.",
                "user": {"login": "maintainer", "type": "User"},
                "created_at": "2026-11-30T18:00:00Z",
            }
        )
    elif change == "selected-history":
        api.label(4, "P1", actor="maintainer")
        api.label(4, "P1", actor="maintainer", remove=True)
    elif change == "candidate-body":
        api.issues[5]["body"] = "New context on a summary-only comparison."
    elif change == "candidate-timestamp":
        api.issues[5]["updated_at"] = "2026-11-30T18:00:00Z"
    else:
        for key in list(os.environ):
            if key.startswith(("ANTHROPIC_", "ACTIONS_ID_TOKEN_")):
                monkeypatch.delenv(key)
    before = len(api.writes)
    for _ in range(2 if change is None else 1):
        collect_group()
        from scripts.issue_queue.writer import needs_apply

        assert needs_apply(
            json.loads(snapshot.read_text())["snapshot"], api.policy
        ) is (change is not None)
        model = HTTP([{"groups": []}])
        assert (
            cli.main(
                ["infer", "--snapshot", str(snapshot), "--output", str(bundle)],
                inference_request=model,
            )
            == 0
        )
        assert json.loads(bundle.read_text())["usage"]["calls"] == int(
            change is not None
        )
        assert bool(model.calls) is (change is not None)
        assert (
            cli.main(
                ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)],
                github_request=api,
            )
            == 0
        )
        assert len(api.writes) == before


def test_cli_marks_no_work_in_actions_outputs_and_writes_safe_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = API(count=0)
    outputs, summary = tmp_path / "outputs", tmp_path / "summary"
    monkeypatch.setenv("GITHUB_OUTPUT", str(outputs))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert (
        cli.main(
            [
                "collect",
                "--repository",
                "example/project",
                "--runtime-revision",
                "b" * 40,
                "--output",
                str(tmp_path / "snapshot.json"),
            ],
            github_request=api,
        )
        == 0
    )
    assert "needs_apply=false" in outputs.read_text()
    assert "needs_inference=false" in outputs.read_text()
    assert "Estimated" in summary.read_text()
    assert api.writes == []


def test_cli_cost_uses_per_call_whole_call_tier_and_reports_unknown() -> None:
    usage = {
        "calls": 2,
        "input_tokens": 110001,
        "output_tokens": 2000,
        "input_characters": 10,
        "unknown_calls": 0,
        "per_call": [
            {"input_tokens": 10000, "output_tokens": 1000},
            {"input_tokens": 100001, "output_tokens": 1000},
        ],
    }
    out = cli.estimate_cost(usage, "claude-haiku-5-5")
    assert out["estimated_usd"] == "0.0540005"
    partial = copy.deepcopy(usage)
    partial["unknown_calls"] = 1
    partial["calls"] = 3
    assert cli.estimate_cost(partial, "claude-haiku-5-5")["estimated_usd"] is None
    assert cli.estimate_cost(usage, "unpriced-model")["estimated_usd"] is None


def test_hosted_cli_receipt_binds_original_handoff_and_resumption_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hosted(monkeypatch)
    api = API()
    api.issues[1]["body"] += " Claimed run URL: https://attacker.invalid/run."
    snapshot, bundle, _ = pipeline(tmp_path, api)
    handoff = json.loads(snapshot.read_text())
    expected = {
        "repository": "example/project",
        "workflow_repository": "kentonium3/kg-automation",
        "workflow_revision": "b" * 40,
        "run_id": 123,
        "run_attempt": 1,
    }
    assert handoff["provenance"] == expected
    api.fail_completed_receipt = True
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)],
            github_request=api,
        )
        == 1
    )
    assert receipt(api)["provenance"] == {"origin": expected, "resumptions": []}
    initial = json.loads(
        api.writes[0][2]["body"].removeprefix("<!-- issue-queue:v1\n").split("\n-->")[0]
    )
    assert (
        initial["status"] == "pending" and initial["provenance"]["origin"] == expected
    )
    assert api.writes[0][:2] == ("POST", "/issues/1/comments")
    assert initial["provenance"] == {"origin": expected, "resumptions": []}
    visible = api.comments[1][0]["body"].partition("\n-->\n")[2]
    assert "Origin run" not in visible and "actions/runs/123" not in visible
    assert "attacker.invalid" not in api.comments[1][0]["body"]
    writes = len(api.writes)
    hosted(monkeypatch, run="111", attempt="2")  # encounter order need not be numeric
    # A different run cannot consume the previous run's collection handoff.
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)],
            github_request=api,
        )
        == 1
    )
    assert len(api.writes) == writes
    pipeline(
        tmp_path, api
    )  # fresh original snapshot: pending-only infer makes zero calls
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)],
            github_request=api,
        )
        == 0
    )
    lineage = receipt(api)["provenance"]
    assert lineage["origin"] == expected
    assert lineage["resumptions"] == [{**expected, "run_id": 111, "run_attempt": 2}]
    visible = api.comments[1][0]["body"].partition("\n-->\n")[2]
    assert "Origin run" not in visible and "Latest resumption" not in visible
    writes = len(api.writes)
    hosted(monkeypatch, run="124")
    for key in list(os.environ):
        if key.startswith(("ANTHROPIC_", "ACTIONS_ID_TOKEN_")):
            monkeypatch.delenv(key)
    pipeline(tmp_path, api)
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)],
            github_request=api,
        )
        == 0
    )
    assert len(api.writes) == writes and receipt(api)["provenance"] == lineage


def test_hosted_cli_model_bundle_cannot_supply_run_provenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hosted(monkeypatch)
    api = API()
    snapshot, bundle, _ = pipeline(tmp_path, api)
    value = json.loads(bundle.read_text())
    value["provenance"] = {"run_url": "https://attacker.invalid/run"}
    bundle.write_text(json.dumps(value))
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)],
            github_request=api,
        )
        == 1
    )
    assert api.writes == []


@pytest.mark.parametrize(
    "field,value",
    [
        ("GITHUB_RUN_ID", "https://attacker.invalid/run"),
        ("GITHUB_RUN_ATTEMPT", "0"),
        ("ISSUE_QUEUE_RUNTIME_SHA", "c" * 40),
        ("ISSUE_QUEUE_WORKFLOW_REPOSITORY", "attacker/runtime"),
    ],
)
def test_hosted_cli_rejects_missing_or_contradictory_runtime_context_before_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str, value: str
) -> None:
    hosted(monkeypatch)
    api = API()
    snapshot, bundle, _ = pipeline(tmp_path, api)
    monkeypatch.setenv(field, value)
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)],
            github_request=api,
        )
        == 1
    )
    assert api.writes == []
    monkeypatch.delenv(field)
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)],
            github_request=api,
        )
        == 1
    )
    assert api.writes == []


@pytest.mark.parametrize(
    "field,value",
    [
        ("run_url", "https://attacker.invalid/run"),
        ("run_id", "123"),
        ("run_attempt", True),
        ("run_id", 123.0),
    ],
)
def test_hosted_cli_rejects_forged_handoff_provenance_and_collection_revision(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    field: str,
    value: Any,
) -> None:
    hosted(monkeypatch)
    api = API()
    snapshot, bundle, _ = pipeline(tmp_path, api)
    handoff = json.loads(snapshot.read_text())
    handoff["provenance"][field] = value
    snapshot.write_text(json.dumps(handoff))
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)],
            github_request=api,
        )
        == 1
    )
    assert (
        cli.main(
            [
                "collect",
                "--repository",
                "example/project",
                "--runtime-revision",
                "c" * 40,
                "--output",
                str(snapshot),
            ],
            github_request=api,
        )
        == 1
    )
    assert api.writes == []


def test_optional_summary_io_failure_does_not_mask_sanitized_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "PRIVATE" / "missing"))
    assert (
        cli.main(
            [
                "infer",
                "--snapshot",
                str(tmp_path / "absent"),
                "--output",
                str(tmp_path / "out"),
            ]
        )
        == 1
    )
    captured = capsys.readouterr()
    assert json.loads(captured.out)["status"] == "failed"
    assert "summary unavailable" in captured.err
    assert "PRIVATE" not in captured.err and "Traceback" not in captured.err


def test_cli_pending_only_retry_keeps_original_context_and_needs_no_provider_auth(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    api = API()
    snapshot, bundle, _ = pipeline(tmp_path, api)
    api.fail_completed_receipt = True
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)],
            github_request=api,
        )
        == 1
    )
    failure = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert failure["uncertain_outcome"] is True
    assert failure["verified_operations"] > 0
    assert failure["changed"] == 0 and failure["failed"] == 1
    assert failure["usage"]["calls"] == 2
    assert failure["new_model_calls"] == 0
    assert failure["cost"]["estimated_usd"] is not None
    # The writer fixture simulates a lost final receipt update, not a durable failure.
    api.fail_completed_receipt = False
    assert (
        cli.main(
            [
                "collect",
                "--repository",
                "example/project",
                "--mode",
                "event",
                "--issue",
                "1",
                "--runtime-revision",
                "b" * 40,
                "--output",
                str(snapshot),
            ],
            github_request=api,
        )
        == 0
    )
    original = json.loads(snapshot.read_text())["snapshot"]
    assert original["targets"]  # original retained for pending reconciliation
    for key in list(os.environ):
        if key.startswith(("ANTHROPIC_", "ACTIONS_ID_TOKEN_")):
            monkeypatch.delenv(key)
    model = HTTP([])
    assert (
        cli.main(
            ["infer", "--snapshot", str(snapshot), "--output", str(bundle)],
            inference_request=model,
        )
        == 0
    )
    assert model.calls == [] and json.loads(bundle.read_text())["usage"]["calls"] == 0
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)],
            github_request=api,
        )
        == 0
    )
    resumed = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert resumed["resumed"] == 1 and len(api.comments[1]) == 1


def test_cli_inference_failure_retains_safe_usage_without_raw_response(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    api = API()
    snap = tmp_path / "snapshot.json"
    assert (
        cli.main(
            [
                "collect",
                "--repository",
                "example/project",
                "--mode",
                "event",
                "--issue",
                "1",
                "--runtime-revision",
                "b" * 40,
                "--output",
                str(snap),
            ],
            github_request=api,
        )
        == 0
    )
    bad = HTTP()
    bad.fail = "/v1/messages"
    assert (
        cli.main(
            [
                "infer",
                "--snapshot",
                str(snap),
                "--output",
                str(tmp_path / "proposal.json"),
            ],
            inference_request=bad,
        )
        == 1
    )
    out = capsys.readouterr().out.splitlines()[-1]
    result = json.loads(out)
    assert result["status"] == "failed"
    assert result["usage"]["unknown_calls"] > 0
    assert result["cost"]["estimated_usd"] is None
    assert "PRIVATE" not in out and "sk-ant" not in out
    assert api.writes == []


def test_cli_takeover_requires_dispatch_and_consistent_handoff(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = API()
    monkeypatch.setenv("GITHUB_EVENT_NAME", "issues")
    assert (
        cli.main(
            [
                "collect",
                "--repository",
                "example/project",
                "--takeover",
                "--output",
                str(tmp_path / "a"),
            ],
            github_request=api,
        )
        == 1
    )
    assert api.writes == []
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    snapshot, bundle, _ = pipeline(tmp_path, api, takeover=True)
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)],
            github_request=api,
        )
        == 1
    )
    assert api.writes == []
    assert (
        cli.main(
            [
                "apply",
                "--snapshot",
                str(snapshot),
                "--bundle",
                str(bundle),
                "--takeover",
            ],
            github_request=api,
        )
        == 0
    )


def test_cli_rejects_wrong_repository_and_tampered_handoff_before_writes(
    tmp_path: Path,
) -> None:
    api = API()
    assert (
        cli.main(
            [
                "collect",
                "--repository",
                "example/other",
                "--output",
                str(tmp_path / "x"),
            ],
            github_request=api,
        )
        == 1
    )
    snapshot, bundle, flags = pipeline(tmp_path, api)
    data = json.loads(snapshot.read_text())
    data["unexpected"] = "PRIVATE DATA"
    snapshot.write_text(json.dumps(data))
    assert (
        cli.main(
            ["apply", "--snapshot", str(snapshot), "--bundle", str(bundle), *flags],
            github_request=api,
        )
        == 1
    )
    assert api.writes == []


def test_runtime_artifact_layout_runs_module_from_fresh_directory(
    tmp_path: Path,
) -> None:
    root = Path(__file__).resolve().parents[2] / "scripts" / "issue_queue"
    archive = tmp_path / "runtime.zip"
    with zipfile.ZipFile(archive, "w") as zipped:
        for path in root.rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                zipped.write(path, path.relative_to(root))
    package = tmp_path / "runtime" / "scripts" / "issue_queue"
    with zipfile.ZipFile(archive) as zipped:
        zipped.extractall(package)
    clean = {
        k: v for k, v in os.environ.items() if k not in {"PYTHONPATH", "VIRTUAL_ENV"}
    }
    result = subprocess.run(
        [sys.executable, "-m", "scripts.issue_queue", "--help"],
        cwd=tmp_path / "runtime",
        env=clean,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "collect" in result.stdout and "apply" in result.stdout


def workflow() -> dict[str, Any]:
    import yaml  # type: ignore[import-untyped]  # Test-only YAML parser.

    root = Path(__file__).resolve().parents[2]
    return cast(
        dict[str, Any],
        yaml.safe_load(
            (root / ".github/workflows/issue-queue-reusable.yml").read_text()
        ),
    )


def test_workflow_keeps_credentials_and_artifacts_in_their_assigned_jobs() -> None:
    document = workflow()
    jobs = document["jobs"]
    assert set(jobs) == {"collect", "infer", "apply"}
    assert jobs["collect"]["permissions"] == {"contents": "read", "issues": "read"}
    assert jobs["infer"]["permissions"] == {"id-token": "write"}
    assert jobs["apply"]["permissions"] == {"contents": "read", "issues": "write"}
    assert sum(job["timeout-minutes"] for job in jobs.values()) <= 15
    assert document["concurrency"]["queue"] == "max"
    assert document["concurrency"]["cancel-in-progress"] is False
    checkout = next(
        s for s in jobs["collect"]["steps"] if "actions/checkout@" in s.get("uses", "")
    )
    assert checkout["with"]["repository"] == "kentonium3/kg-automation"
    assert checkout["with"]["ref"] == "${{ job.workflow_sha }}"
    assert checkout["with"]["persist-credentials"] is False
    for name, job in jobs.items():
        text = json.dumps(job)
        assert "secrets: inherit" not in text
        if name == "infer":
            assert "GITHUB_TOKEN" not in text and "actions/checkout@" not in text
        for step in job["steps"]:
            if "python -m scripts.issue_queue" in step.get("run", ""):
                assert (
                    step["env"]["ISSUE_QUEUE_RUNTIME_SHA"] == "${{ job.workflow_sha }}"
                )
                assert (
                    step["env"]["ISSUE_QUEUE_WORKFLOW_REPOSITORY"]
                    == "${{ job.workflow_repository }}"
                )
            if "uses" in step:
                assert len(step["uses"].rsplit("@", 1)[1]) == 40
            if "actions/download-artifact@" in step.get("uses", ""):
                assert "artifact-ids" in step["with"]
                assert step["with"]["digest-mismatch"] == "error"
                assert "github-token" not in step["with"]


def test_real_runtime_provenance_step_rejects_tampered_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import shutil

    document = workflow()
    root = Path(__file__).resolve().parents[2] / "scripts/issue_queue"
    package = tmp_path / "scripts/issue_queue"
    shutil.copytree(
        root, package, ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("WORKFLOW_SHA", "b" * 40)
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **kw: "b" * 40 + "\n")
    generate = next(
        s["run"]
        for s in document["jobs"]["collect"]["steps"]
        if s.get("name") == "Record reviewed runtime provenance"
    )
    code = generate.split("\n", 1)[1].rsplit("PY", 1)[0]
    exec(compile(code, "workflow-runtime-provenance", "exec"), {})
    (tmp_path / "runtime/scripts").mkdir(parents=True)
    shutil.move(str(package), str(tmp_path / "runtime/scripts/issue_queue"))
    verify = next(
        s["run"]
        for s in document["jobs"]["infer"]["steps"]
        if s.get("name") == "Verify runtime against shared workflow revision"
    )
    code = verify.split("\n", 1)[1].rsplit("PY", 1)[0]
    exec(compile(code, "workflow-runtime-verify", "exec"), {})
    model = tmp_path / "runtime/scripts/issue_queue/model.py"
    previous = model.read_text()
    model.write_text(previous + "\n# tampered\n")
    with pytest.raises(SystemExit, match="digest mismatch"):
        exec(compile(code, "workflow-runtime-verify", "exec"), {})
    model.write_text(previous)
    exec(compile(code, "workflow-runtime-verify", "exec"), {})
