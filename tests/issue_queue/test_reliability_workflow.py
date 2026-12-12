"""End-to-end bounded rejection isolation and hosted checkpoint contracts."""

import json
from datetime import UTC, datetime
from pathlib import Path

from scripts.issue_queue import __main__ as cli
from scripts.issue_queue import snapshot as snapshots
from scripts.issue_queue.cooldown import empty_state, update_state
from tests.issue_queue.test_cli_workflow import environment  # noqa: F401
from tests.issue_queue.test_inference import HTTP, classifier, organizer
from tests.issue_queue.test_writer import API


def collect(api, path, state=None):
    args = ["collect", "--repository", "example/project", "--mode", "catchup",
            "--runtime-revision", "b" * 40, "--output", str(path)]
    if state:
        args += ["--failure-state", str(state)]
    return cli.main(args, github_request=api)


def test_rejected_sibling_does_not_discard_valid_work_and_is_cooled_down(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    # Even-ordinal day on purpose: the open window rotates by date ordinal and the
    # fake responses below are order-dependent, so an odd day flips the issues (#1212).
    pinned = datetime(2026, 12, 10, 18, tzinfo=UTC)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromtimestamp(pinned.timestamp(), tz=tz)

    monkeypatch.setattr(snapshots, "datetime", Clock)
    api = API(2)
    snapshot, bundle, state, rejected = [tmp_path / name for name in ("snapshot.json", "bundle.json", "state.json", "rejected.json")]
    assert collect(api, snapshot) == 0
    capsys.readouterr()
    bad = classifier(evidence=["issue:999"])
    request = HTTP([bad, bad, classifier(evidence=["issue:2"]), organizer(evidence=["issue:2"])])
    assert cli.main(["infer", "--snapshot", str(snapshot), "--output", str(bundle),
                     "--failure-output", str(rejected), "--failure-state-output", str(state)], inference_request=request) == 0
    assert json.loads(capsys.readouterr().out)["rejected"] == 1
    proposal = json.loads(bundle.read_text())
    assert [row["issue"] for row in proposal["decisions"]] == [2]
    assert proposal["rejections"] == [{"issue": 1, "stage": "classify", "error_code": "proposal_evidence_invalid"}]
    assert json.loads(rejected.read_text())["failures"][0]["targets"] == [1]
    assert cli.main(["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)], github_request=api) == 0
    assert api.comments[1] == [] and api.comments[2]
    capsys.readouterr()
    assert collect(api, tmp_path / "next.json", state) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["cooling_down"] == 1 and result["eligible"] == 0
    assert result["needs_apply"] is False
    # Explicit operator dispatch can reconsider the rejected issue immediately.
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    assert collect(api, tmp_path / "manual.json", state) == 0
    assert json.loads(capsys.readouterr().out)["eligible"] == 1
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    api.issues[1]["body"] += " New operator evidence."
    assert collect(api, tmp_path / "edited.json", state) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["eligible"] == 1 and result["cooling_down"] == 0


def test_all_rejected_is_not_success_or_completion_and_diagnostics_stay_private(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    api = API()
    snapshot, bundle, state, rejected = [tmp_path / name for name in ("snapshot.json", "bundle.json", "state.json", "rejected.json")]
    assert collect(api, snapshot) == 0
    capsys.readouterr()
    bad = classifier(rationale="PRIVATE_CANARY unsafe @mention")
    assert cli.main(["infer", "--snapshot", str(snapshot), "--output", str(bundle),
                     "--failure-output", str(rejected), "--failure-state-output", str(state)], inference_request=HTTP([bad, bad])) == 0
    assert "PRIVATE_CANARY" not in capsys.readouterr().out
    assert cli.main(["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)], github_request=api) == 1
    summary = json.loads(capsys.readouterr().out)
    assert summary["status"] == "failed" and summary["rejected"] == 1
    assert not api.writes and not api.comments[1]
    assert "PRIVATE_CANARY" not in state.read_text()
    assert state.stat().st_mode & 0o777 == 0o600
    assert rejected.stat().st_mode & 0o777 == 0o600


def test_pending_recovery_is_not_hidden_by_rejection_cooldown(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    api = API()
    snapshot, bundle = tmp_path / "snapshot.json", tmp_path / "bundle.json"
    assert collect(api, snapshot) == 0
    assert cli.main(["infer", "--snapshot", str(snapshot), "--output", str(bundle)], inference_request=HTTP([classifier(evidence=["issue:1"]), organizer(evidence=["issue:1"])])) == 0
    assert len(json.loads(bundle.read_text())["decisions"]) == 1
    api.fail_completed_receipt = True
    assert cli.main(["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)], github_request=api) == 1
    assert api.comments[1]
    api.fail_completed_receipt = False
    pending = tmp_path / "pending.json"
    assert collect(api, pending) == 0
    original = json.loads(pending.read_text())["snapshot"]
    state = tmp_path / "state.json"
    state.write_text(json.dumps(update_state(empty_state("example/project"), original,
        [{"issue": 1, "stage": "classify", "error_code": "proposal_text_invalid"}], [])))
    capsys.readouterr()
    recovery = tmp_path / "recovery.json"
    assert collect(api, recovery, state) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["cooling_down"] == 1 and summary["needs_apply"] is True
    assert summary["needs_inference"] is False
    empty = tmp_path / "empty.json"
    request = HTTP([])
    assert cli.main(["infer", "--snapshot", str(recovery), "--output", str(empty)], inference_request=request) == 0
    assert not request.calls
    capsys.readouterr()
    assert cli.main(["apply", "--snapshot", str(recovery), "--bundle", str(empty)], github_request=api) == 0
    assert json.loads(capsys.readouterr().out)["resumed"] == 1


def test_checkpoint_output_cannot_alias_original_evidence(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    api = API()
    snapshot = tmp_path / "snapshot.json"
    assert collect(api, snapshot) == 0
    original = snapshot.read_bytes()
    request = HTTP([])
    assert cli.main(["infer", "--snapshot", str(snapshot), "--output", str(tmp_path / "bundle.json"),
                     "--failure-state-output", str(snapshot)], inference_request=request) == 1
    assert not request.calls and snapshot.read_bytes() == original


def test_hosted_diagnostics_retention_and_cache_scope():
    workflow = Path(".github/workflows/issue-queue-reusable.yml").read_text()
    retention = [line.strip() for line in workflow.splitlines() if "retention-days:" in line]
    assert retention and all(line == "retention-days: 14" for line in retention)
    assert "github.repository_id }}-${{ job.workflow_sha }}-" in workflow
    assert "steps.inference.outputs.failure_evidence == 'true'" in workflow
    assert "Upload rejected application evidence including partial batches" in workflow
    assert "continue-on-error: true" in workflow  # cache availability is not authority


def test_closed_abstention_reports_successful_skip_in_cli_and_step_summary(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    api = API()
    snapshot, bundle = tmp_path / "snapshot.json", tmp_path / "bundle.json"
    assert collect(api, snapshot) == 0
    capsys.readouterr()
    request = HTTP([classifier(abstain=True, type=None, labels=[], evidence=[])])
    assert cli.main(["infer", "--snapshot", str(snapshot), "--output", str(bundle)], inference_request=request) == 0
    capsys.readouterr()
    api.issues[1]["state"] = "closed"
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert cli.main(["apply", "--snapshot", str(snapshot), "--bundle", str(bundle)], github_request=api) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "success" and result["skipped_closed"] == 1
    assert result["changed"] == result["failed"] == result["verified_operations"] == 0
    assert result["new_model_calls"] == 0
    assert "skipped_closed: 1" in summary.read_text()
    assert not api.writes and not api.comments[1]
