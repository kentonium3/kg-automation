"""Static checks on the label-driven workflows (FR-007-FR-009, NFR-004).

Behaviour is proven by the post-merge sandbox-issue probe (SC-005); these
checks pin the shape that probe depends on.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.repo_labels import taxonomy
from tests.repo_labels.test_retired_label_guard import (
    build_pattern,
    retired_tokens,
    scan_text,
)

WORKFLOWS = taxonomy.REPO_ROOT / ".github" / "workflows"
SPEC_LIFECYCLE = WORKFLOWS / "spec-lifecycle.yml"


@pytest.fixture(scope="module")
def workflow() -> dict[str, Any]:
    doc = yaml.safe_load(SPEC_LIFECYCLE.read_text(encoding="utf-8"))
    assert isinstance(doc, dict)
    return doc


def _triggers(doc: dict[str, Any]) -> dict[str, Any]:
    # PyYAML (YAML 1.1) reads the bare key `on` as boolean True.
    return doc.get("on", doc.get(True))  # type: ignore[call-overload,no-any-return]


def _script(doc: dict[str, Any], job: str) -> str:
    return "\n".join(
        step["with"]["script"] for step in doc["jobs"][job]["steps"] if "script" in step.get("with", {})
    )


def test_triggers_include_issue_events_schedule_and_dispatch(workflow: dict[str, Any]) -> None:
    on = _triggers(workflow)
    assert set(on["issues"]["types"]) == {"labeled", "unlabeled", "opened", "reopened"}
    assert on["schedule"]
    assert on["workflow_dispatch"]["inputs"]["job"]["options"] == ["reconcile"]


@pytest.mark.parametrize("job", ["priority-promotion", "reconcile"])
def test_promotion_reads_fresh_type_and_skips_closed(workflow: dict[str, Any], job: str) -> None:
    script = _script(workflow, job)
    state_check = "CLOSED" if job == "priority-promotion" else "'OPEN'"
    for needle in ("spec/pending", "spec/brief", "spec/ready", "issueType", state_check,
                   "'Feature'", "'Task'"):
        assert needle in script, (job, needle)
    assert "context.payload.issue.labels" not in script


def test_promotion_fires_on_plain_p1_p2(workflow: dict[str, Any]) -> None:
    condition = workflow["jobs"]["priority-promotion"]["if"]
    assert '["P1","P2"]' in condition
    assert "github.event_name == 'issues'" in condition


def test_reconcile_runs_on_schedule_and_dispatch(workflow: dict[str, Any]) -> None:
    condition = workflow["jobs"]["reconcile"]["if"]
    assert "schedule" in condition and "workflow_dispatch" in condition
    script = _script(workflow, "reconcile")
    assert "is:open" in script and "MAX_PROMOTIONS = 200" in script


_NODE = shutil.which("node")

# Runs the reconcile script against an in-memory issue set. The fake search
# returns every open P1/P2 issue (plus, deliberately, one stale CLOSED hit),
# 100 per page; addLabels/removeLabel mutate the set, as GitHub would.
_HARNESS = r"""
const fs = require('fs');
const { script, issues, runs } = JSON.parse(fs.readFileSync(0, 'utf8'));
const byNumber = new Map(issues.map(i => [i.number, i]));
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
const run = new AsyncFunction('github', 'context', 'core', script);
const github = {
  graphql: async (_q, vars) => {
    const hits = issues.filter(i =>
      (i.state === 'OPEN' || i.staleHit) && i.labels.some(l => l === 'P1' || l === 'P2'));
    const start = vars.cursor ? Number(vars.cursor) : 0;
    const page = hits.slice(start, start + 100);
    return { search: {
      pageInfo: { hasNextPage: start + 100 < hits.length, endCursor: String(start + 100) },
      nodes: page.map(i => ({ number: i.number, state: i.state,
        labels: { nodes: i.labels.map(name => ({ name })) },
        issueType: i.type ? { name: i.type } : null })),
    } };
  },
  rest: { issues: {
    addLabels: async ({ issue_number, labels }) => {
      const i = byNumber.get(issue_number);
      for (const l of labels) if (!i.labels.includes(l)) i.labels.push(l);
    },
    removeLabel: async ({ issue_number, name }) => {
      const i = byNumber.get(issue_number);
      i.labels = i.labels.filter(l => l !== name);
    },
  } },
};
const context = { repo: { owner: 'o', repo: 'r' } };
const core = { info: () => {} };
(async () => {
  const promotedPerRun = [];
  for (let r = 0; r < runs; r++) {
    const before = new Set(issues.filter(i => i.labels.includes('spec/pending')).map(i => i.number));
    await run(github, context, core);
    promotedPerRun.push(issues
      .filter(i => i.labels.includes('spec/pending') && !before.has(i.number))
      .map(i => i.number));
  }
  process.stdout.write(JSON.stringify({ promotedPerRun, issues }));
})().catch(e => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(_NODE is None, reason="node is not installed")
def test_reconcile_cap_counts_only_eligible_issues(workflow: dict[str, Any]) -> None:
    """Codex cycle-1 finding 2: 250 ineligible open P1/P2 issues sorted ahead
    of 201 eligible ones must not starve the eligible ones."""
    issues: list[dict[str, Any]] = []
    for n in range(1, 101):  # already promoted
        issues.append({"number": n, "state": "OPEN", "type": "Feature",
                       "labels": ["P1", "spec/pending"]})
    for n in range(101, 201):  # ineligible type
        issues.append({"number": n, "state": "OPEN", "type": "Bug", "labels": ["P2"]})
    for n in range(201, 226):  # already ready
        issues.append({"number": n, "state": "OPEN", "type": "Task",
                       "labels": ["P2", "spec/ready"]})
    for n in range(226, 251):  # untyped
        issues.append({"number": n, "state": "OPEN", "type": None, "labels": ["P1"]})
    issues.append({"number": 251, "state": "CLOSED", "staleHit": True, "type": "Feature",
                   "labels": ["P1", "spec/brief"]})
    eligible = list(range(300, 501))  # 201 eligible
    for n in eligible:
        issues.append({"number": n, "state": "OPEN", "type": "Feature" if n % 2 else "Task",
                       "labels": ["P1" if n % 3 else "P2", "spec/brief"]})

    payload = json.dumps({"script": _script(workflow, "reconcile"), "issues": issues, "runs": 2})
    proc = subprocess.run([_NODE, "-e", _HARNESS], input=payload, capture_output=True,
                          text=True, check=True, timeout=60)
    out = json.loads(proc.stdout)

    first, second = out["promotedPerRun"]
    assert len(first) == 200 and set(first) <= set(eligible)
    assert set(first) | set(second) == set(eligible)
    final = {i["number"]: i for i in out["issues"]}
    assert all("spec/brief" not in final[n]["labels"] for n in eligible)
    assert "spec/pending" not in final[251]["labels"]  # closed issue untouched
    for n in range(101, 251):
        assert "spec/pending" not in final[n]["labels"], n


def test_issue_event_jobs_never_run_on_schedule(workflow: dict[str, Any]) -> None:
    for job in ("priority-field-sync", "priority-promotion", "spec-ready-cleanup"):
        assert "github.event_name == 'issues'" in workflow["jobs"][job]["if"], job


def test_cleanup_and_field_sync_skip_closed(workflow: dict[str, Any]) -> None:
    for job in ("spec-ready-cleanup", "priority-field-sync"):
        script = _script(workflow, job)
        assert "CLOSED" in script and "context.payload.issue.labels" not in script, job
    assert "'spec/ready'" in workflow["jobs"]["spec-ready-cleanup"]["if"]


def test_priority_map_covers_p0_to_p3(workflow: dict[str, Any]) -> None:
    script = _script(workflow, "priority-field-sync")
    assert "['P0', 'P1']" in script
    for name in ("P1", "P2", "P3"):
        assert f"['{name}', '{name}']" in script
    assert '["P0","P1","P2","P3"]' in workflow["jobs"]["priority-field-sync"]["if"]


@pytest.mark.parametrize("path", sorted(WORKFLOWS.glob("*.yml")), ids=lambda p: p.name)
def test_no_retired_label_in_any_workflow(path: Path) -> None:
    pattern = build_pattern(retired_tokens())
    assert scan_text(path.read_text(encoding="utf-8"), pattern) == []


@pytest.mark.parametrize("name", ["doc-audit-weekly.yml", "doc-audit-trigger.yml"])
def test_doc_audit_files_debt_typed_p2(name: str) -> None:
    text = (WORKFLOWS / name).read_text(encoding="utf-8")
    assert "--type Debt" in text and "--label P2" in text.replace('"', "")
