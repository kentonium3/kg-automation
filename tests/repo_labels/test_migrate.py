"""End-to-end tests for ``python3 -m scripts.repo_labels.migrate`` against the in-memory fake.

No network: the real ``GhClient`` runs with ``FakeGitHub.run`` as its ``gh`` runner.
"""

from __future__ import annotations

import io
import json
import re
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from scripts.repo_labels import migrate, taxonomy
from scripts.repo_labels.github import Backoff, GhClient
from tests.repo_labels.fake_github import FakeGitHub, SimulatedCrash

TAX = taxonomy.load()
TOKEN_SHAPE = re.compile(r"gh[pousr]_[A-Za-z0-9]|github_pat_|[Bb]earer |Authorization")


class Ticker:
    """Deterministic wall clock for log/record timestamps: one second per call."""

    def __init__(self) -> None:
        self.t = datetime(2026, 12, 12, tzinfo=UTC)

    def __call__(self) -> datetime:
        self.t += timedelta(seconds=1)
        return self.t


def old_repo() -> FakeGitHub:
    """A fixture repository on the old scheme (~20 items)."""
    fake = FakeGitHub()
    for name, spec in TAX.labels.items():
        if name not in {new for _, new in TAX.rename_pairs()} and spec.axis in {"area", "tracking"} or name == "duplicate":
            fake.add_label(name, spec.color, spec.description)
    for name in TAX.retired:
        fake.add_label(name, "123456", f"old label {name}")
    add = fake.add_item
    add(1, ["P2-bug", "area/tooling"])                                  # untyped -> Bug
    add(2, ["P1-feature"], type="Feature")                              # typed, matching
    add(3, ["P1-feature", "P2-bug"])                                    # double priority, ambiguous type
    add(4, ["P3-candidate", "status:triage"])                           # two sources, one target
    add(5, ["P2-debt"], state="closed")                                 # closed, untyped -> Debt
    add(6, ["P1-infra", "area/infrastructure"], is_pr=True)             # PR: labels only
    add(7, ["P0-infra"], type="Bug")                                    # type disagrees: keep Bug
    add(8, ["spec: ready", "P1-feature"])                               # renamed + per-item
    add(9, ["status:blocked", "P2-rfc"], type="RFC")
    add(10, ["won't fix"], state="closed")                              # rename only: not in plan
    add(11, ["area/docs"])                                              # untouched
    add(12, ["P3 - feature"])
    add(13, ["P0-bug", "ci-failing"])
    add(14, ["P1-debt"], state="closed", type="Debt")
    add(15, ["P2-infra", "spec: brief"])
    add(16, ["P1-rfc"], type="RFC")
    add(17, ["P2-feature", "spec: brief"], is_pr=True, state="closed")
    add(18, ["P3-debt", "status:judgment-required"])
    add(19, ["status:in-progress"])                                     # rename only
    add(20, ["P3-bug", "P3-candidate"], state="closed")
    add(21, [])
    return fake


class Harness:
    def __init__(self, fake: FakeGitHub, tmp: Path, backoff: Backoff | None = None) -> None:
        self.fake = fake
        self.tmp = tmp
        self.now = Ticker()
        self.backoff = backoff
        self.plan = tmp / "plan.json"
        self.log = tmp / "change-log.jsonl"
        self.verified = tmp / "verified.json"

    def factory(self, repo: str, min_interval: float) -> GhClient:
        assert repo == self.fake.repo, f"client built for {repo}, fake serves {self.fake.repo}"
        return GhClient(repo, runner=self.fake.run, min_interval=min_interval,
                        sleep=self.fake.sleep, clock=self.fake.clock, backoff=self.backoff)

    def run(self, *argv: str) -> tuple[int, dict[str, Any]]:
        buf = io.StringIO()
        code = migrate.main(list(argv), client_factory=self.factory, now=self.now, stdout=buf)
        return code, json.loads(buf.getvalue())

    def create(self) -> tuple[int, dict[str, Any]]:
        return self.run("create-labels", "--log", str(self.log))

    def rename(self) -> tuple[int, dict[str, Any]]:
        return self.run("rename-labels", "--log", str(self.log))

    def make_plan(self) -> tuple[int, dict[str, Any]]:
        return self.run("plan", "--out", str(self.plan))

    def apply(self, interval: str = "0") -> tuple[int, dict[str, Any]]:
        return self.run("apply", "--plan", str(self.plan), "--log", str(self.log),
                        "--min-interval", interval)

    def verify(self) -> tuple[int, dict[str, Any]]:
        return self.run("verify", "--plan", str(self.plan), "--out", str(self.verified))

    def delete(self) -> tuple[int, dict[str, Any]]:
        return self.run("delete-retired", "--verified", str(self.verified), "--log", str(self.log))

    def prepared(self) -> Harness:
        assert self.create()[0] == 0
        assert self.rename()[0] == 0
        assert self.make_plan()[0] == 0
        self.fake.sleeps.clear()  # create/rename pacing is not under test here
        return self

    def fault(self, nth_apply_write: int, kind: str) -> None:
        """Inject a fault on the nth write from now (1-based)."""
        self.fake.fault(self.fake.write_count + nth_apply_write, kind)

    def plan_doc(self) -> dict[str, Any]:
        return json.loads(self.plan.read_text())

    def log_lines(self) -> list[dict[str, Any]]:
        return [json.loads(x) for x in self.log.read_text().splitlines() if x.strip()]


@pytest.fixture
def h(tmp_path: Path) -> Harness:
    return Harness(old_repo(), tmp_path)


def old_priority_counts(fake: FakeGitHub) -> dict[str, int]:
    counts = dict.fromkeys(TAX.priority_labels(), 0)
    for item in fake.items.values():
        found = set()
        for name in item.labels:
            entry = TAX.retired.get(name)
            if entry:
                found |= {t for t in entry.to if t in counts}
        for p in found:
            counts[p] += 1
    return counts


def new_priority_counts(fake: FakeGitHub) -> dict[str, int]:
    return {p: sum(1 for i in fake.items.values() if p in i.labels) for p in TAX.priority_labels()}


def patches(fake: FakeGitHub) -> dict[int, list[dict[str, Any]]]:
    out: dict[int, list[dict[str, Any]]] = {}
    for method, path, body in fake.writes:
        m = re.fullmatch(r"repos/[^/]+/[^/]+/issues/(\d+)", path)
        if method == "PATCH" and m:
            out.setdefault(int(m.group(1)), []).append(body)
    return out


# --------------------------------------------------------------------------- #
# Happy path
# --------------------------------------------------------------------------- #


def test_full_happy_path(h: Harness) -> None:
    fake = h.fake
    before_counts = old_priority_counts(fake)
    original = fake.snapshot()

    code, out = h.create()
    assert code == 0
    assert sorted(out["created"]) == ["P0", "P1", "P2", "P3", "status/deferred", "status/needs-triage"]

    code, out = h.rename()
    assert code == 0 and len(out["renamed"]) == 7
    assert fake.items[8].labels >= {"spec/ready"} and "spec: ready" not in fake.labels
    assert fake.labels["wontfix"]["color"] == TAX.labels["wontfix"].color

    code, out = h.make_plan()
    assert code == 0
    plan = h.plan_doc()
    numbers = [p["number"] for p in plan["items"]]
    assert numbers == sorted(numbers)
    assert 10 not in numbers and 11 not in numbers and 19 not in numbers and 21 not in numbers
    assert plan["missing_target_labels"] == []
    assert plan["priority_counts"]["before"] == plan["priority_counts"]["after"] == before_counts

    code, out = h.apply()
    assert code == 0, out
    assert out["done"] == len(numbers) and out["writes"] == len(numbers)

    code, out = h.verify()
    assert code == 0, out
    assert json.loads(h.verified.read_text())["passed"] is True

    code, out = h.delete()
    assert code == 0, out
    assert set(out["deleted"]) == {n for n, r in TAX.retired.items() if not r.rename}
    assert set(fake.labels) == set(TAX.labels)

    # NFR-001: per-priority counts equal before vs after.
    assert new_priority_counts(fake) == before_counts
    # Mapped outcomes.
    assert fake.items[1].labels == {"P2", "area/tooling"} and fake.items[1].type == "Bug"
    assert fake.items[3].labels == {"P1", "P2"} and fake.items[3].type is None
    assert fake.items[4].labels == {"status/needs-triage"}
    assert fake.items[5].type == "Debt" and fake.items[5].state == "closed"
    assert fake.items[6].type is None and fake.items[6].labels == {"P1", "area/infrastructure"}
    assert fake.items[7].type == "Bug" and fake.items[7].labels == {"P0"}
    assert fake.items[8].labels == {"P1", "spec/ready"} and fake.items[8].type == "Feature"
    assert fake.items[10].labels == {"wontfix"}
    assert fake.items[11].labels == original[11][0]
    assert fake.items[20].labels == {"P3", "status/needs-triage"} and fake.items[20].type == "Bug"


def test_plan_conflicts_and_types(h: Harness) -> None:
    h.prepared()
    items = {p["number"]: p for p in h.plan_doc()["items"]}
    assert [c["code"] for c in items[3]["conflicts"]] == ["priority_conflict", "type_ambiguous"]
    assert items[7]["conflicts"] == [
        {"code": "type_disagrees", "detail": {"existing": "Bug", "implied": ["Task"]}}
    ]
    assert items[7]["after"]["type"] == "Bug"
    assert items[6]["kind"] == "pull" and items[6]["after"]["type"] is None
    assert items[1]["after"] == {"labels": ["P2", "area/tooling"], "type": "Bug"}
    totals = h.plan_doc()["totals"]
    assert totals["conflicts"] == {"priority_conflict": 1, "type_ambiguous": 1, "type_disagrees": 1}
    assert totals["pulls"] == 2


def test_prs_never_get_a_type_and_existing_types_never_overwritten(h: Harness) -> None:
    h.prepared()
    typed_before = {n: i.type for n, i in h.fake.items.items() if i.type}
    assert h.apply()[0] == 0
    sent = patches(h.fake)
    for n in (6, 17):
        assert all("type" not in body for body in sent[n])
    for n, t in typed_before.items():
        assert h.fake.items[n].type == t
        assert all("type" not in body for body in sent.get(n, []))


def test_dry_run_writes_nothing(h: Harness) -> None:
    before = h.fake.snapshot()
    labels = dict(h.fake.labels)
    code, out = h.make_plan()
    assert code == 0
    assert h.fake.write_count == 0 and h.fake.writes == []
    assert h.fake.snapshot() == before and h.fake.labels == labels
    assert out["totals"]["items"] == len(h.plan_doc()["items"])
    # Before create/rename, the plan names labels that do not exist yet.
    assert "P2" in out["missing_target_labels"]


def test_plan_is_deterministic_apart_from_timestamp(h: Harness) -> None:
    h.prepared()
    first = h.plan_doc()
    h.make_plan()
    second = h.plan_doc()
    first.pop("generated_at")
    second.pop("generated_at")
    assert first == second


def test_apply_refuses_when_target_labels_missing(h: Harness) -> None:
    h.make_plan()  # before create-labels / rename-labels
    code, out = h.apply()
    assert code == 1 and "do not exist" in out["refused"]
    assert h.fake.write_count == 0


def test_apply_consumes_saved_plan_not_a_recomputation(h: Harness) -> None:
    h.prepared()
    # An item gains a retired label after the plan: apply must not touch it.
    h.fake.items[11].labels.add("P2-bug")
    assert h.apply()[0] == 0
    assert 11 not in patches(h.fake)
    assert h.verify()[0] == 1  # verify's retired scan catches the late arrival


# --------------------------------------------------------------------------- #
# Idempotence, resume, uncertainty, drift
# --------------------------------------------------------------------------- #


def test_second_apply_makes_zero_writes(h: Harness) -> None:
    h.prepared()
    assert h.apply()[0] == 0
    writes = h.fake.write_count
    code, out = h.apply()
    assert code == 0
    assert out["writes"] == 0 and out["already"] == out["items"]
    assert h.fake.write_count == writes


def test_create_and_rename_are_idempotent(h: Harness) -> None:
    h.create()
    h.rename()
    writes = h.fake.write_count
    assert h.create()[1]["changes"] == 0
    code, out = h.rename()
    assert code == 0 and out["renamed"] == [] and len(out["already"]) == 7
    assert h.fake.write_count == writes


def test_create_labels_updates_drifted_metadata_and_never_deletes(h: Harness) -> None:
    h.fake.labels["area/docs"]["description"] = "stale"
    count = len(h.fake.labels)
    code, out = h.create()
    assert code == 0 and out["updated"] == ["area/docs"]
    assert h.fake.labels["area/docs"]["description"] == TAX.labels["area/docs"].description
    assert len(h.fake.labels) == count + 6


def test_rename_falls_back_per_item_when_both_exist(h: Harness) -> None:
    h.fake.add_label("status/blocked", "6e7781", "x")
    code, out = h.rename()
    assert code == 0, out
    assert out["fallback_per_item"] == [["status:blocked", "status/blocked"]]
    assert "status:blocked" in h.fake.labels  # not renamed: items migrate per item
    assert h.fake.labels["status/blocked"] == {
        "color": TAX.labels["status/blocked"].color,
        "description": TAX.labels["status/blocked"].description,
    }
    assert len(out["renamed"]) == 6
    rename_lines = [ln for ln in h.log_lines() if ln.get("op") == "rename" and ln["phase"] == "done"]
    assert len(rename_lines) == 6
    assert all(ln["before"]["color"] and ln["after"]["name"] for ln in rename_lines)
    updates = [ln for ln in h.log_lines() if ln.get("op") == "update"]
    assert [ln["phase"] for ln in updates] == ["intent", "done"]
    assert updates[0]["before"] == {"name": "status/blocked", "color": "6e7781", "description": "x"}
    # A rerun changes nothing further and still reports the pair.
    writes = h.fake.write_count
    code, out = h.rename()
    assert code == 0 and out["fallback_per_item"] == [["status:blocked", "status/blocked"]]
    assert h.fake.write_count == writes


def test_both_exist_rollout_window_end_to_end(h: Harness) -> None:
    """A filer's REST POST created ``spec/brief`` before rename-labels ran."""
    fake = h.fake
    fake.add_label("spec/brief")  # REST issue creation: default colour, no description
    fake.add_item(30, ["spec/brief", "P2-feature"])
    assert h.create()[0] == 0
    code, out = h.rename()
    assert code == 0, out
    assert out["fallback_per_item"] == [["spec: brief", "spec/brief"]]
    assert fake.labels["spec/brief"]["color"] == TAX.labels["spec/brief"].color
    carriers = sorted(n for n, i in fake.items.items() if "spec: brief" in i.labels)
    assert carriers == [15, 17]
    assert h.make_plan()[0] == 0
    planned = {p["number"]: p for p in h.plan_doc()["items"]}
    for number in carriers:
        assert "spec: brief" in planned[number]["before"]["labels"]
        assert "spec/brief" in planned[number]["after"]["labels"]
        assert "spec: brief" not in planned[number]["after"]["labels"]
    assert h.apply()[0] == 0
    assert h.verify()[0] == 0
    code, out = h.delete()
    assert code == 0, out
    assert "spec: brief" in out["deleted"]
    assert "spec: brief" not in fake.labels
    assert fake.items[15].labels == {"P2", "spec/brief"}
    assert fake.items[30].labels == {"P2", "spec/brief"}


def test_crash_mid_apply_then_resume(h: Harness) -> None:
    h.prepared()
    total = len(h.plan_doc()["items"])
    h.fault(4, "crash")
    with pytest.raises(SimulatedCrash):
        h.apply()
    assert len(patches(h.fake)) == 3
    code, out = h.apply()
    assert code == 0, out
    assert out["already"] == 3 and out["done"] == total - 3
    assert all(len(bodies) == 1 for bodies in patches(h.fake).values())
    assert h.verify()[0] == 0


def test_uncertain_write_resolved_by_reread(h: Harness) -> None:
    h.prepared()
    h.fault(2, "uncertain")  # applied server-side, then the transport fails
    code, out = h.apply()
    assert code == 0, out
    assert out["uncertain"] == 0 and out["done"] == out["items"]
    confirmed = [ln for ln in h.log_lines() if ln.get("phase") == "done" and ln.get("reason")]
    assert len(confirmed) == 1 and "confirmed after" in confirmed[0]["reason"]


def test_failed_write_not_applied_is_retried(h: Harness) -> None:
    h.prepared()
    h.fault(1, "error")  # HTTP 500, nothing applied: re-read equals before -> retry
    code, out = h.apply()
    assert code == 0, out
    first = h.plan_doc()["items"][0]["number"]
    assert out["writes"] == out["items"] + 1
    assert len(patches(h.fake)[first]) == 1


def test_drift_is_skipped_and_reported(h: Harness) -> None:
    h.prepared()
    h.fake.items[1].labels.add("area/docs")  # someone edited it after the plan
    code, out = h.apply()
    assert code == 1
    assert out["drift"] == 1 and out["drift_numbers"] == [1]
    assert h.fake.items[1].labels == {"P2-bug", "area/tooling", "area/docs"}
    assert 1 not in patches(h.fake)
    drift = [ln for ln in h.log_lines() if ln.get("reason") == "drift"]
    assert drift[0]["current"]["labels"] == ["P2-bug", "area/docs", "area/tooling"]
    code, out = h.verify()
    assert code == 1 and out["failures"] >= 1


def test_429_backoff_without_retry_after(h: Harness) -> None:
    h.prepared()
    h.fault(2, "ratelimit")
    h.fault(2, "ratelimit")
    code, out = h.apply()
    assert code == 0, out
    assert h.fake.sleeps == [30.0, 60.0]
    assert out["done"] == out["items"]


def test_rate_limit_exhausted_stops_cleanly_and_resumes(tmp_path: Path) -> None:
    h = Harness(old_repo(), tmp_path, backoff=Backoff(retries=2))
    h.prepared()
    for _ in range(3):
        h.fault(3, "ratelimit")
    code, out = h.apply()
    assert code == 1
    assert out["stopped"] == "rate_limit_exhausted" and out["resumable"] is True
    assert out["done"] == 2 and out["remaining"] == out["items"] - 2
    code, out = h.apply()
    assert code == 0 and out["already"] == 2
    assert h.verify()[0] == 0


def test_apply_paces_writes(h: Harness) -> None:
    h.prepared()
    code, out = h.apply(interval="2")
    assert code == 0
    assert h.fake.sleeps == [2.0] * (out["writes"] - 1)


# --------------------------------------------------------------------------- #
# delete-retired guards
# --------------------------------------------------------------------------- #


def _applied_and_verified(h: Harness) -> None:
    h.prepared()
    assert h.apply()[0] == 0
    assert h.verify()[0] == 0


def test_delete_refuses_without_passing_verification(h: Harness) -> None:
    h.prepared()
    assert h.apply()[0] == 0
    code, out = h.delete()  # no record file
    assert code == 1 and "cannot read" in out["refused"]
    h.verified.write_text(json.dumps({"passed": False}))
    code, out = h.delete()
    assert code == 1 and "did not pass" in out["refused"]
    assert all(name in h.fake.labels for name in TAX.retired if not TAX.retired[name].rename)


def test_delete_refuses_stale_verification(h: Harness) -> None:
    _applied_and_verified(h)
    # A late filer re-adds an old label; a later apply write postdates the record.
    h.fake.items[1].labels = {"P2-bug", "area/tooling"}
    h.fake.items[1].type = None
    assert h.apply()[0] == 0
    code, out = h.delete()
    assert code == 1 and "older than the last apply" in out["refused"]


def test_delete_refuses_digest_mismatch(h: Harness) -> None:
    _applied_and_verified(h)
    record = json.loads(h.verified.read_text())
    record["plan_digest"] = "0" * 64
    h.verified.write_text(json.dumps(record))
    code, out = h.delete()
    assert code == 1 and "different plan" in out["refused"]


def test_delete_refuses_leftover_retired_label(h: Harness) -> None:
    _applied_and_verified(h)
    h.fake.items[11].labels.add("P3-debt")
    code, out = h.delete()
    assert code == 1 and "[11]" in out["refused"]
    assert "P3-debt" in h.fake.labels


def test_delete_logs_label_metadata(h: Harness) -> None:
    _applied_and_verified(h)
    assert h.delete()[0] == 0
    deletes = [ln for ln in h.log_lines() if ln.get("op") == "delete" and ln["phase"] == "intent"]
    assert len([ln for ln in h.log_lines() if ln.get("op") == "delete" and ln["phase"] == "done"]) == len(deletes)
    assert {d["before"]["name"] for d in deletes} == {n for n, r in TAX.retired.items() if not r.rename}
    assert all(d["before"]["color"] == "123456" and d["before"]["description"] for d in deletes)


# --------------------------------------------------------------------------- #
# Change log hygiene and CLI surface
# --------------------------------------------------------------------------- #


def test_change_log_records_every_item_change_and_no_tokens(h: Harness) -> None:
    _applied_and_verified(h)
    h.delete()
    text = h.log.read_text()
    assert not TOKEN_SHAPE.search(text)
    done = {ln["number"]: ln for ln in h.log_lines() if ln.get("phase") == "done" and "number" in ln}
    for entry in h.plan_doc()["items"]:
        line = done[entry["number"]]
        assert line["before"] == entry["before"] and line["after"] == entry["after"]
    intents = [ln for ln in h.log_lines() if ln.get("phase") == "intent" and "number" in ln]
    assert len(intents) == len(done)


def test_help_and_usage_errors() -> None:
    with pytest.raises(SystemExit) as exc:
        migrate.main(["--help"], stdout=io.StringIO())
    assert exc.value.code == 0
    with pytest.raises(SystemExit) as exc:
        migrate.main(["apply"], stdout=io.StringIO())
    assert exc.value.code == 2


def test_bad_taxonomy_is_a_usage_error(tmp_path: Path) -> None:
    bad = tmp_path / "t.json"
    bad.write_text("{}")
    buf = io.StringIO()
    never: Callable[[str, float], Any] = lambda repo, mi: pytest.fail("no client expected")
    code = migrate.main(["--taxonomy", str(bad), "plan", "--out", str(tmp_path / "p.json")],
                        client_factory=never, stdout=buf)
    assert code == 2 and "missing required field" in json.loads(buf.getvalue())["error"]


def test_uncertain_write_in_unknown_state_stops_the_run(h: Harness) -> None:
    h.prepared()
    target = h.plan_doc()["items"][1]["number"]

    class Garbling(GhClient):
        def patch_issue(self, number: int, labels: Any, type: str | None = None) -> None:
            if number == target:
                h.fake.items[number].labels = {"area/docs"}  # neither before nor after
                raise migrate.GhError("connection reset")
            super().patch_issue(number, labels, type=type)

    def factory(repo: str, mi: float) -> GhClient:
        return Garbling(repo, runner=h.fake.run, min_interval=mi, sleep=h.fake.sleep, clock=h.fake.clock)

    buf = io.StringIO()
    code = migrate.main(["apply", "--plan", str(h.plan), "--log", str(h.log), "--min-interval", "0"],
                        client_factory=factory, now=h.now, stdout=buf)
    out = json.loads(buf.getvalue())
    assert code == 1
    assert out["stopped"] == "uncertain" and out["done"] == 1 and out["uncertain"] == 1
    uncertain = [ln for ln in h.log_lines() if ln.get("phase") == "uncertain"]
    assert uncertain[0]["number"] == target and uncertain[0]["current"]["labels"] == ["area/docs"]


# --------------------------------------------------------------------------- #
# Cycle-1 review findings (Codex, 2026-12-11)
# --------------------------------------------------------------------------- #


def test_create_labels_requires_a_log(h: Harness) -> None:
    with pytest.raises(SystemExit) as exc:
        migrate.main(["create-labels"], client_factory=h.factory, stdout=io.StringIO())
    assert exc.value.code == 2
    assert h.fake.write_count == 0


@pytest.mark.parametrize("command", ["create-labels", "rename-labels", "apply", "delete-retired"])
def test_every_mutating_command_requires_log(command: str) -> None:
    parser = migrate.build_parser()
    log_action = next(
        a for sub in parser._subparsers._group_actions  # type: ignore[union-attr]
        for name, p in sub.choices.items() if name == command
        for a in p._actions if a.dest == "log"
    )
    assert log_action.required is True


def test_create_labels_logs_intent_before_each_write(h: Harness) -> None:
    h.fake.labels["area/docs"]["description"] = "stale"
    h.fake.fault(1, "crash")  # first write never happens; process dies
    with pytest.raises(SimulatedCrash):
        h.create()
    lines = h.log_lines()
    assert len(lines) == 1 and lines[0]["phase"] == "intent"
    assert lines[0]["op"] in {"create", "update"}
    code, _ = h.create()
    assert code == 0
    ops = [(ln["op"], ln["phase"]) for ln in h.log_lines()]
    assert ops.count(("create", "done")) == 6 and ops.count(("update", "done")) == 1
    update = next(ln for ln in h.log_lines() if ln["op"] == "update" and ln["phase"] == "intent")
    assert update["before"]["description"] == "stale"


def test_rename_logs_original_metadata_before_the_write(h: Harness) -> None:
    h.fake.fault(1, "crash")
    with pytest.raises(SimulatedCrash):
        h.rename()
    lines = h.log_lines()
    assert len(lines) == 1
    assert lines[0]["op"] == "rename" and lines[0]["phase"] == "intent"
    assert lines[0]["before"] == {"name": "spec: brief", "color": "123456",
                                  "description": "old label spec: brief"}


def test_uncertain_rename_resolved_by_rereading_labels(h: Harness) -> None:
    h.fake.fault(1, "uncertain")  # applied server-side, response lost
    code, out = h.rename()
    assert code == 0, out
    assert len(out["renamed"]) == 7
    first = [ln for ln in h.log_lines() if ln.get("before", {}) and ln["before"]["name"] == "spec: brief"]
    assert [ln["phase"] for ln in first] == ["intent", "done"]
    assert "confirmed" in first[1]["reason"]


def test_rename_timeout_is_resolved_too(h: Harness) -> None:
    h.fake.fault(2, "timeout")
    code, out = h.rename()
    assert code == 0, out
    assert len(out["renamed"]) == 7


def test_apply_timeout_is_recovered_by_reread(h: Harness) -> None:
    h.prepared()
    h.fault(2, "timeout")  # PATCH applied, then gh hangs past its timeout
    code, out = h.apply()
    assert code == 0, out
    assert out["done"] == out["items"] and out["uncertain"] == 0
    confirmed = [ln for ln in h.log_lines() if ln.get("phase") == "done" and ln.get("reason")]
    assert len(confirmed) == 1 and "timed out" in confirmed[0]["reason"]


def test_apply_timeout_on_reread_stops_resumably(h: Harness) -> None:
    h.prepared()
    target = h.plan_doc()["items"][0]["number"]

    writes_before = h.fake.write_count

    def hung_reads(args: Any, stdin: bytes | None) -> tuple[int, bytes, bytes]:
        # After the first apply write, gh hangs on re-reading that issue.
        if (h.fake.write_count > writes_before and "GET" in args
                and any(a.endswith(f"/issues/{target}") for a in args)):
            raise subprocess.TimeoutExpired(list(args), 180)
        return h.fake.run(args, stdin)

    def factory(repo: str, mi: float) -> GhClient:
        return GhClient(repo, runner=hung_reads, min_interval=mi, sleep=h.fake.sleep, clock=h.fake.clock)

    buf = io.StringIO()
    code = migrate.main(["apply", "--plan", str(h.plan), "--log", str(h.log), "--min-interval", "0"],
                        client_factory=factory, now=h.now, stdout=buf)
    out = json.loads(buf.getvalue())
    assert code == 1 and out["stopped"] == "uncertain" and out["resumable"] is True
    assert h.log_lines()[-1]["op"] == "apply-end"


def test_records_carry_repository_identity(h: Harness) -> None:
    _applied_and_verified(h)
    assert h.plan_doc()["repo"] == h.fake.repo
    assert json.loads(h.verified.read_text())["repo"] == h.fake.repo
    start = next(ln for ln in h.log_lines() if ln.get("op") == "apply-start")
    assert start["repo"] == h.fake.repo


def test_delete_refuses_artifacts_from_another_repository(h: Harness, tmp_path: Path) -> None:
    _applied_and_verified(h)
    other = FakeGitHub(repo="someone/else")
    other.add_label("P2-bug", "123456", "old")
    oh = Harness(other, tmp_path)  # same plan/log/verified paths
    code, out = oh.run("--repo", "someone/else", "delete-retired",
                       "--verified", str(h.verified), "--log", str(h.log))
    assert code == 1 and "someone/else" in out["refused"]
    assert "P2-bug" in other.labels and other.write_count == 0


def test_delete_refuses_record_without_repository(h: Harness) -> None:
    _applied_and_verified(h)
    record = json.loads(h.verified.read_text())
    del record["repo"]
    h.verified.write_text(json.dumps(record))
    code, out = h.delete()
    assert code == 1 and "repository" in out["refused"]


def test_verify_refuses_plan_for_another_repository(h: Harness, tmp_path: Path) -> None:
    h.prepared()
    other = Harness(FakeGitHub(repo="someone/else"), tmp_path)
    code, out = other.run("--repo", "someone/else", "verify", "--plan", str(h.plan),
                          "--out", str(tmp_path / "v2.json"))
    assert code == 1 and "someone/else" in out["refused"]
    code, out = other.run("--repo", "someone/else", "apply", "--plan", str(h.plan),
                          "--log", str(tmp_path / "l2.jsonl"))
    assert code == 1 and other.fake.write_count == 0


# --------------------------------------------------------------------------- #
# delete-retired is resumable and idempotent (post-merge fix A)
# --------------------------------------------------------------------------- #


def test_delete_rerun_is_idempotent_without_fresh_verify(h: Harness) -> None:
    _applied_and_verified(h)
    code, out = h.delete()
    assert code == 0, out
    writes = h.fake.write_count
    code, out = h.delete()  # identical rerun, same verification record
    assert code == 0, out
    assert out["deleted"] == []
    assert h.fake.write_count == writes


def test_delete_resumes_after_failure_mid_deletion(h: Harness) -> None:
    _applied_and_verified(h)
    retired_present = sorted(n for n in h.fake.labels if n in TAX.retired_names())
    assert len(retired_present) > 3
    h.fault(3, "error")  # third label deletion fails (HTTP 500, not applied)
    code, out = h.delete()
    assert code == 1 and "error" in out
    assert sum(1 for n in h.fake.labels if n in TAX.retired_names()) == len(retired_present) - 2
    code, out = h.delete()  # resume with the same verification record
    assert code == 0, out
    assert len(out["deleted"]) == len(retired_present) - 2
    assert not set(h.fake.labels) & TAX.retired_names()
