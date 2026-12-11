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
    assert on["workflow_dispatch"]["inputs"]["job"]["options"] == ["reconcile", "priority-backfill"]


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


# --------------------------------------------------------------------------- #
# priority-backfill (post-merge fix C)
# --------------------------------------------------------------------------- #

PROJECT_ID = "PVT_kwHOCuNl-84BT-na"
FIELD_ID = "PVTSSF_lAHOCuNl-84BT-nazhUrWLI"
OPTION = {"P1": "c5a90f0a", "P2": "ca2b4a3f", "P3": "b130af01", "none": "530664a5"}

# Fake GraphQL for both the event-driven sync (one issue by number) and the
# backfill (open issues, paginated 100 at a time). Project field values live
# on each issue as `option` (null = unset); `inProject` false = no item.
_PRIORITY_HARNESS = r"""
const fs = require('fs');
const { script, issues, numbers, env } = JSON.parse(fs.readFileSync(0, 'utf8'));
Object.assign(process.env, env);
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
const run = new AsyncFunction('github', 'context', 'core', script);
const updates = [];
const added = [];
const queries = [];
const item = i => ({ id: `ITEM_${i.number}`, project: { id: env.PROJECT_ID },
  fieldValues: { nodes: i.option == null ? [{}] : [
    { optionId: i.option, field: { id: env.FIELD_ID } }] } });
const shape = i => ({ id: `ISSUE_${i.number}`, number: i.number, state: i.state,
  labels: { nodes: i.labels.map(name => ({ name })) },
  projectItems: { nodes: i.inProject ? [item(i)] : [] } });
const github = { graphql: async (q, vars) => {
  queries.push(q);
  if (q.includes('updateProjectV2ItemFieldValue')) {
    updates.push({ itemId: vars.itemId, optionId: vars.optionId,
                   projectId: vars.projectId, fieldId: vars.fieldId });
    const i = issues.find(x => `ITEM_${x.number}` === vars.itemId);
    if (i) i.option = vars.optionId;
    return { updateProjectV2ItemFieldValue: { projectV2Item: { id: vars.itemId } } };
  }
  if (q.includes('addProjectV2ItemById')) {
    added.push(vars.contentId);
    return { addProjectV2ItemById: { item: { id: `ITEM_${vars.contentId.slice(6)}` } } };
  }
  if (q.includes('issue(number')) {
    return { repository: { issue: shape(issues.find(i => i.number === vars.number)) } };
  }
  if (q.includes('issues(')) {
    if (!/states:\s*OPEN/.test(q) && !(vars.states || []).includes('OPEN')) {
      throw new Error('backfill must query OPEN issues only');
    }
    const open = issues.filter(i => i.state === 'OPEN');
    const start = vars.cursor ? Number(vars.cursor) : 0;
    return { repository: { issues: {
      pageInfo: { hasNextPage: start + 100 < open.length, endCursor: String(start + 100) },
      nodes: open.slice(start, start + 100).map(shape) } } };
  }
  throw new Error('unrouted query: ' + q);
} };
const core = { info: () => {}, warning: () => {}, notice: () => {} };
(async () => {
  for (const n of numbers) {
    const context = { repo: { owner: 'o', repo: 'r' }, issue: { number: n } };
    await run(github, context, core);
  }
  process.stdout.write(JSON.stringify({ updates, added, issues, queries: queries.length }));
})().catch(e => { console.error(e); process.exit(1); });
"""


def _run_priority(script: str, issues: list[dict[str, Any]], numbers: list[int]) -> dict[str, Any]:
    assert _NODE is not None
    payload = json.dumps({"script": script, "issues": issues, "numbers": numbers,
                          "env": {"PROJECT_ID": PROJECT_ID, "FIELD_ID": FIELD_ID}})
    proc = subprocess.run([_NODE, "-e", _PRIORITY_HARNESS], input=payload, capture_output=True,
                          text=True, check=True, timeout=60)
    return json.loads(proc.stdout)  # type: ignore[no-any-return]


def _backfill_fixture() -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    for n in range(1, 61):  # P0: field must show the P1 option; many still show none
        issues.append({"number": n, "state": "OPEN", "labels": ["P0", "area/tooling"],
                       "inProject": True, "option": OPTION["none"] if n % 2 else OPTION["P1"]})
    for n in range(61, 121):  # P1 already in sync
        issues.append({"number": n, "state": "OPEN", "labels": ["P1"], "inProject": True,
                       "option": OPTION["P1"]})
    for n in range(121, 161):  # P3 labelled while the workflow was disabled
        issues.append({"number": n, "state": "OPEN", "labels": ["P3"], "inProject": True,
                       "option": OPTION["P2"]})
    for n in range(161, 191):  # no priority, field stale / unset
        issues.append({"number": n, "state": "OPEN", "labels": ["area/docs"], "inProject": True,
                       "option": OPTION["P2"] if n % 2 else None})
    issues.append({"number": 191, "state": "OPEN", "labels": ["P2", "P0", "P3"],
                   "inProject": True, "option": OPTION["P2"]})  # highest wins -> P1 option
    issues.append({"number": 192, "state": "OPEN", "labels": ["P2"], "inProject": False,
                   "option": None})  # not in the project: left alone, never added
    issues.append({"number": 193, "state": "CLOSED", "labels": ["P0"], "inProject": True,
                   "option": OPTION["none"]})  # closed: untouched
    return issues


def test_dispatch_offers_priority_backfill(workflow: dict[str, Any]) -> None:
    options = _triggers(workflow)["workflow_dispatch"]["inputs"]["job"]["options"]
    assert options == ["reconcile", "priority-backfill"]
    job = workflow["jobs"]["priority-backfill"]
    assert "workflow_dispatch" in job["if"] and "'priority-backfill'" in job["if"]
    assert "schedule" not in job["if"] and "'issues'" not in job["if"]
    step = job["steps"][0]
    assert step["with"]["github-token"] == "${{ secrets.PROJECT_SYNC_PAT }}"
    assert step["env"] == workflow["jobs"]["priority-field-sync"]["steps"][0]["env"]


def test_backfill_shares_the_event_sync_priority_mapping(workflow: dict[str, Any]) -> None:
    """The option table and the P0->P1 / highest-wins map are byte-identical."""
    def block(script: str) -> str:
        start = script.index("const OPTIONS = {")
        end = script.index("const projectId")
        return "\n".join(line.strip() for line in script[start:end].splitlines())

    assert block(_script(workflow, "priority-backfill")) == block(_script(workflow, "priority-field-sync"))


@pytest.mark.skipif(_NODE is None, reason="node is not installed")
def test_priority_backfill_sets_differing_values_for_open_issues(workflow: dict[str, Any]) -> None:
    issues = _backfill_fixture()
    out = _run_priority(_script(workflow, "priority-backfill"), issues, numbers=[0])
    got = {int(u["itemId"].removeprefix("ITEM_")): u["optionId"] for u in out["updates"]}
    expected = {n: OPTION["P1"] for n in range(1, 61, 2)}
    expected |= {n: OPTION["P3"] for n in range(121, 161)}
    expected |= {n: OPTION["none"] for n in range(161, 191)}
    expected[191] = OPTION["P1"]
    assert got == expected
    assert len(out["updates"]) == len(expected)  # each item written once
    assert all(u["projectId"] == PROJECT_ID and u["fieldId"] == FIELD_ID for u in out["updates"])
    assert out["added"] == []
    final = {i["number"]: i for i in out["issues"]}
    assert final[192]["option"] is None and final[193]["option"] == OPTION["none"]

    # Idempotent: a second run against the updated state writes nothing.
    again = _run_priority(_script(workflow, "priority-backfill"), out["issues"], numbers=[0])
    assert again["updates"] == []


@pytest.mark.skipif(_NODE is None, reason="node is not installed")
def test_priority_backfill_agrees_with_event_driven_sync(workflow: dict[str, Any]) -> None:
    issues = [i for i in _backfill_fixture() if i["state"] == "OPEN" and i["inProject"]]
    event = _run_priority(_script(workflow, "priority-field-sync"),
                          json.loads(json.dumps(issues)), numbers=[i["number"] for i in issues])
    backfill = _run_priority(_script(workflow, "priority-backfill"),
                             json.loads(json.dumps(issues)), numbers=[0])
    by_event = {i["number"]: i["option"] for i in event["issues"]}
    by_backfill = {i["number"]: i["option"] for i in backfill["issues"]}
    assert by_backfill == by_event


@pytest.mark.skipif(_NODE is None, reason="node is not installed")
def test_priority_backfill_is_bounded_to_ten_pages(workflow: dict[str, Any]) -> None:
    issues = [{"number": n, "state": "OPEN", "labels": ["P2"], "inProject": True,
               "option": OPTION["none"]} for n in range(1, 1101)]
    out = _run_priority(_script(workflow, "priority-backfill"), issues, numbers=[0])
    assert len(out["updates"]) == 1000
