import json
import traceback
from datetime import datetime, timedelta, timezone

import pytest

from scripts.common.alert_bus.model import AlertResult
from scripts.common.inference.alerts import (
    AlertMarkers,
    budget_alert,
    budget_key,
    failure_alert,
    failure_key,
)

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
MARK = "SECRET-BODY-MARKER"


class Emitter:
    def __init__(self, *results):
        self.results = list(results)
        self.alerts = []

    def __call__(self, alert):
        self.alerts.append(alert)
        r = self.results.pop(0) if self.results else AlertResult(ok=True)
        if isinstance(r, Exception):
            raise r
        return r


def refuse(m, em, now=NOW):
    return m.maybe_alert(budget_key("email"), lambda: budget_alert("email", 3.0, 3.0), em, now)


def test_first_refusal_emits_once_then_noop(tmp_path):
    m, em = AlertMarkers(tmp_path), Emitter()
    assert refuse(m, em) == "delivered"
    assert refuse(m, em) == "skipped" and refuse(m, em) == "skipped"
    assert len(em.alerts) == 1
    a = em.alerts[0]
    assert (a.source, a.title, a.severity.name) == ("inference-budget", "Inference budget reached", "WARN")
    marker = m.marker("budget:email", NOW)
    assert marker["delivered"] is True and marker["attempts"] == 1 and marker["last_attempt_at"].endswith("Z")


def test_undelivered_retried_up_to_three(tmp_path):
    m = AlertMarkers(tmp_path)
    em = Emitter(*[AlertResult(ok=False, reason="CURL_CONNECT")] * 5)
    assert [refuse(m, em) for _ in range(5)] == ["failed", "failed", "failed", "skipped", "skipped"]
    assert len(em.alerts) == 3
    assert m.marker("budget:email", NOW) == {**m.marker("budget:email", NOW), "attempts": 3, "delivered": False}


def test_retry_then_delivered_stops(tmp_path):
    m = AlertMarkers(tmp_path)
    em = Emitter(AlertResult(ok=False), AlertResult(ok=True))
    assert [refuse(m, em) for _ in range(3)] == ["failed", "delivered", "skipped"]
    assert len(em.alerts) == 2


def test_new_utc_day_resets(tmp_path):
    m, em = AlertMarkers(tmp_path), Emitter()
    assert refuse(m, em) == "delivered"
    assert refuse(m, em, NOW + timedelta(days=1)) == "delivered"
    assert len(em.alerts) == 2


def test_emit_exception_counts_as_attempt_and_does_not_raise(tmp_path):
    m = AlertMarkers(tmp_path)
    em = Emitter(RuntimeError(MARK), RuntimeError(MARK), RuntimeError(MARK), RuntimeError(MARK))
    assert [refuse(m, em) for _ in range(4)] == ["failed", "failed", "failed", "skipped"]
    assert len(em.alerts) == 3
    assert MARK not in json.dumps(m._read(tmp_path / "alerts" / "2026-12-15.json"))


def test_build_exception_counts_as_attempt(tmp_path):
    m, em = AlertMarkers(tmp_path), Emitter()

    def boom():
        raise ValueError("x")

    assert m.maybe_alert("failure:email.classify", boom, em, NOW) == "failed"
    assert em.alerts == [] and m.marker("failure:email.classify", NOW)["attempts"] == 1


def test_failure_alerts_keyed_per_function(tmp_path):
    m, em = AlertMarkers(tmp_path), Emitter()
    for fn in ("email.classify", "email.extract", "email.classify"):
        m.maybe_alert(failure_key(fn), lambda fn=fn: failure_alert(fn, "timeout"), em, NOW)
    assert [a.description for a in em.alerts] == [
        "Function email.classify failed: timeout.", "Function email.extract failed: timeout."]
    assert em.alerts[0].source == "inference-failure"


def test_alert_text_has_no_content(tmp_path):
    free = "secret body, marker!"
    ok = budget_alert("email", 1.0, 3.0)  # positive control: valid inputs build
    assert ok.title
    for bad in (lambda: failure_alert("email.classify", MARK), lambda: failure_alert(free, "timeout"),
                lambda: budget_alert(free, 1.0, 3.0), lambda: budget_alert("email", float("nan"), 3.0),
                lambda: failure_key(free), lambda: budget_key("a b")):
        with pytest.raises(ValueError) as exc:
            bad()
        assert MARK not in str(exc.value) and free not in str(exc.value)
    a = budget_alert("email", 2.999, 3.0)
    assert a.description == "Budget group email: spent $3.00 of $3.00 daily cap." and not a.details


@pytest.mark.parametrize("damage", ["{broken", "[]", '{"budget:email": 3}', '{"free text key": {}}', ""])
def test_corrupt_marker_fails_closed_and_is_not_overwritten(tmp_path, damage):
    m = AlertMarkers(tmp_path)
    clean = Emitter()
    assert refuse(m, clean) == "delivered"  # positive control: clean state delivers
    path = tmp_path / "alerts" / "2026-12-15.json"
    path.write_text(damage)
    em = Emitter()
    assert [refuse(m, em) for _ in range(4)] == ["error"] * 4
    assert em.alerts == [] and path.read_text() == damage
    assert refuse(m, em, NOW + timedelta(days=1)) == "delivered"  # next day starts fresh


def test_unreadable_marker_fails_closed(tmp_path):
    m = AlertMarkers(tmp_path)
    (tmp_path / "alerts").mkdir()
    (tmp_path / "alerts" / "2026-12-15.json").mkdir()  # a directory: read raises OSError
    em = Emitter()
    assert refuse(m, em) == "error" and em.alerts == []


@pytest.mark.parametrize("key", ["secret subject and email body", "budget:", "failure:Email", "budget:a b",
                                 "budget:email\n", "", "other:email"])
def test_unrecognised_key_writes_nothing(tmp_path, key):
    m, em = AlertMarkers(tmp_path), Emitter()
    ok = m.maybe_alert("budget:email", lambda: budget_alert("email", 1.0, 3.0), em, NOW)
    assert ok == "delivered"  # positive control
    before = (tmp_path / "alerts" / "2026-12-15.json").read_text()
    assert m.maybe_alert(key, lambda: budget_alert("email", 1.0, 3.0), em, NOW) == "error"
    assert (tmp_path / "alerts" / "2026-12-15.json").read_text() == before
    assert len(em.alerts) == 1 and "secret" not in before


def test_unwritable_state_returns_error_without_raising(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    m, em = AlertMarkers(blocker), Emitter()  # alerts dir cannot be created under a file
    assert refuse(m, em) == "error" and em.alerts == []
    assert "Traceback" not in "".join(traceback.format_exc())


GOOD = {"attempts": 1, "delivered": True, "last_attempt_at": "2026-12-15T12:00:00.000000Z"}
BAD_ENTRIES = [
    {},
    {k: v for k, v in GOOD.items() if k != "attempts"},
    {k: v for k, v in GOOD.items() if k != "delivered"},
    {k: v for k, v in GOOD.items() if k != "last_attempt_at"},
    {**GOOD, "extra": 1},
    {**GOOD, "attempts": -1},
    {**GOOD, "attempts": 4},
    {**GOOD, "attempts": 10**400},
    {**GOOD, "attempts": "1"},
    {**GOOD, "attempts": 1.0},
    {**GOOD, "attempts": True},
    {**GOOD, "attempts": None},
    {**GOOD, "delivered": "true"},
    {**GOOD, "delivered": 1},
    {**GOOD, "delivered": None},
    {**GOOD, "last_attempt_at": None},
    {**GOOD, "last_attempt_at": 5},
    {**GOOD, "last_attempt_at": "yesterday"},
    {**GOOD, "last_attempt_at": "2026-12-15T12:00:00+00:00"},
    {**GOOD, "last_attempt_at": "2026-12-15T12:00:00Z\n"},
    {**GOOD, "last_attempt_at": "2026-12-14T12:00:00.000000Z"},
    {**GOOD, "last_attempt_at": "2026-12-15T25:00:00.000000Z"},
    {**GOOD, "last_attempt_at": "2026-02-30T12:00:00.000000Z"},
    "x",
    [],
    None,
]


def test_good_entry_shape_is_honoured(tmp_path):
    """Positive control: a hand-written valid entry is accepted (delivered -> skipped)."""
    (tmp_path / "alerts").mkdir()
    (tmp_path / "alerts" / "2026-12-15.json").write_text(json.dumps({"budget:email": GOOD}))
    em = Emitter()
    assert refuse(AlertMarkers(tmp_path), em) == "skipped" and em.alerts == []
    # and a clean state really does deliver
    assert refuse(AlertMarkers(tmp_path / "clean"), Emitter()) == "delivered"


@pytest.mark.parametrize("entry", BAD_ENTRIES, ids=[repr(e)[:60] for e in BAD_ENTRIES])
def test_damaged_marker_entry_fails_closed(tmp_path, entry):
    m = AlertMarkers(tmp_path)
    assert refuse(m, Emitter()) == "delivered"  # real file written by the code
    path = tmp_path / "alerts" / "2026-12-15.json"
    written = json.loads(path.read_text())["budget:email"]
    assert set(written) == set(GOOD)  # the code writes exactly the closed shape
    damaged = json.dumps({"budget:email": entry})
    path.write_text(damaged)
    em = Emitter()
    assert [refuse(m, em) for _ in range(3)] == ["error"] * 3
    assert em.alerts == [] and path.read_text() == damaged
    # another key in the same damaged file is also suppressed; next day is clean
    assert m.maybe_alert("failure:email.classify", lambda: failure_alert("email.classify", "timeout"),
                         em, NOW) == "error"
    assert refuse(m, em, NOW + timedelta(days=1)) == "delivered"
