#!/usr/bin/env python3
"""Deploy entrypoint — install the /data mount guard user units (#1196, WP03).

Tier 3 (user units under the ``claude`` account; no Tier 0/1/2 action).

What it installs, all derived from ``scripts/office2/data_mount_policy.json`` so
the deploy and the WP02 ratchet cannot disagree:

* every ``hold`` unit (first ``ExecStartPre=`` is the ``require-data-mount``
  guard), every ``stand_down`` emitter (``ConditionPathIsMountPoint=/data``) and
  ``felix-data-mount-check.service`` into ``~/.config/systemd/user/`` with
  action ``none``;
* each ``dropins`` file (today the gateway's ``data-mount.conf``) into
  ``~/.config/systemd/user/<unit>.d/`` with action ``none``;
* ``felix-data-mount-check.timer`` with action ``enable-now``.

NOTHING IS RESTARTED. Oneshots take the new definition at their next timer
start; restarting ``felix-deployer.service`` from inside its own run would kill
this deploy; restarting ``openclaw-gateway.service`` is a Felix outage, and the
drop-in applies at its next start (``daemon-reload`` is enough for ``systemctl
show`` to reflect it). The only unit acted on is the new timer.

A deploy must never cause a page. ``/data`` must be mounted before anything is
installed: enabling the timer runs the boot check at once (``OnStartupSec=60s``
is long past on a running host), and with ``/data`` absent that check alerts.

Order: preflight (user, then ``/data`` mounted) → load and validate the sources
→ snapshot gateway/held state → install services, drop-in, timer → verify the
LOADED state, each check reported individually, failing at the end if any did:

1. every deployed file is byte-equal to its source (``converged``);
2. held units: loaded first ``ExecStartPre`` is the guard, ``NeedDaemonReload=no``,
   ``FragmentPath`` is the installed file;
3. gateway: the guard is its first loaded ``ExecStartPre``, ``data-mount.conf``
   is in ``DropInPaths``, ``NeedDaemonReload=no``;
4. emitters: the loaded fragment has ``ConditionPathIsMountPoint=/data`` in
   ``[Unit]`` (systemd 255 prints ``Conditions=[unprintable]``, so the loaded
   fragment is read after confirming ``NeedDaemonReload=no``);
5. timer enabled and active; the boot-check status file records this boot with
   ``mounted: true, decided: true, attempts: 0, alerted: false`` (bounded poll;
   if the timer did not fire, the check service is started once, after
   re-checking ``/data``). A ``mounted: false`` record fails LOUDLY;
6. the gateway keeps its ``ActiveState`` and ``MainPID``; no held unit that was
   active before is inactive after.

⚠ Never wrap a command here in ``ssh office2-claude '...'``: this runs ON
office2 and loopback SSH fails.

Usage:
    scripts/deploy/deploy-data-mount-guard-units.py --dry-run
    scripts/deploy/deploy-data-mount-guard-units.py --apply
Exit: 0 ok, 1 failure, 2 usage.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO_ROOT))

from scripts.deploy.lib import userunits
from scripts.deploy.lib.timer_units import directives, persistent_on_monotonic
from scripts.office2 import data_mount_check as dmc

Runner = Callable[[list[str]], "tuple[int, str, str]"]

POLICY_PATH = _REPO_ROOT / "scripts" / "office2" / "data_mount_policy.json"
_EXPECTED_USER = "claude"
_EXPECTED_HOME = Path("/home/claude")
UNIT_DIR = _EXPECTED_HOME / ".config" / "systemd" / "user"
DEPLOY_ROOT = _EXPECTED_HOME / "kg-automation"
GUARD_REL = "scripts/office2/require-data-mount"
CHECK_SERVICE = "felix-data-mount-check.service"
CHECK_TIMER_REL = "scripts/office2/felix-data-mount-check.timer"
GATEWAY = "openclaw-gateway.service"
MOUNTPOINT = dmc.DEFAULT_MOUNTPOINT
MOUNT_CONDITION = ("Unit", "ConditionPathIsMountPoint", "/data")

STATUS_WAIT_S = 120  # total bound on waiting for the boot check's record
TIMER_FIRE_WAIT_S = 30  # after this, start the check service once ourselves
STATUS_POLL_S = 5
# ``systemctl --user start`` of the oneshot check blocks until the check exits.
# /data is re-checked as mounted just before, so the check should finish in
# seconds; this bound stops a wedged start from hanging the deployer tick.
FALLBACK_START_TIMEOUT_S = 180
RC_TIMEOUT = 124  # what _run returns when its timeout expires (coreutils timeout(1) convention)

__all__ = ["Plan", "PlanError", "directives", "load_plan", "main", "source_problems"]


def _emit(event: str, **fields: object) -> None:
    print(json.dumps({"event": event, **fields}, sort_keys=True, default=str), flush=True)


def _run(argv: list[str], *, timeout_s: float | None = None) -> tuple[int, str, str]:
    """Run *argv*; with *timeout_s*, a timeout returns ``RC_TIMEOUT`` instead of raising."""
    try:
        p = subprocess.run(argv, capture_output=True, text=True, check=False, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return RC_TIMEOUT, "", f"timed out after {timeout_s}s"
    return p.returncode, p.stdout.strip(), p.stderr.strip()


class _BoundedRunner(Protocol):
    """A :data:`Runner` that also takes a per-call timeout (``_run`` and the test fakes)."""

    def __call__(self, argv: list[str], *, timeout_s: float | None = None) -> tuple[int, str, str]: ...


def status_path() -> Path:
    """The boot check's status file (resolved at call time, under ``$HOME``)."""
    return dmc.default_status_path()


# --- plan (sources derived from the policy) ---------------------------------------


class PlanError(ValueError):
    """The policy cannot be turned into an unambiguous set of repo sources."""


@dataclass(frozen=True)
class Plan:
    services: tuple[Path, ...]
    held: tuple[str, ...]
    stand_down: tuple[str, ...]
    dropins: tuple[tuple[str, Path], ...]
    timer: Path
    guard: str
    repo_root: Path

    def check_service(self) -> Path:
        return next(p for p in self.services if p.name == CHECK_SERVICE)


def _tracked_services(root: Path) -> list[str]:
    out = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", "*.service"],
                         capture_output=True, text=True, check=True).stdout
    return [p for p in out.split("\0") if p]


def load_plan(policy_path: Path = POLICY_PATH, repo_root: Path = _REPO_ROOT, *,
              ls_files: Callable[[Path], Sequence[str]] = _tracked_services) -> Plan:
    """Resolve every policy name to exactly one tracked user-unit source."""
    try:
        policy: dict[str, Any] = json.loads(Path(policy_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PlanError(f"cannot read policy {policy_path}: {exc}") from exc
    not_user = set(policy.get("not_user_units", {}))
    tracked = [p for p in ls_files(repo_root) if p.endswith(".service") and p not in not_user]
    hold = tuple(policy.get("hold", []))
    stand_down = tuple(policy.get("stand_down", []))
    if CHECK_SERVICE not in policy.get("exempt", {}):
        raise PlanError(f"{CHECK_SERVICE} is not listed in the policy's exempt units")

    services: list[Path] = []
    for name in (*hold, *stand_down, CHECK_SERVICE):
        matches = sorted(p for p in tracked if Path(p).name == name)
        if len(matches) != 1:
            raise PlanError(f"{name}: {len(matches)} tracked unit files match (want exactly 1): {matches}")
        services.append(Path(repo_root) / matches[0])

    dropins: list[tuple[str, Path]] = []
    for unit, rel in policy.get("dropins", {}).items():
        src = Path(repo_root) / rel
        if not src.is_file():
            raise PlanError(f"dropins {unit}: {rel} does not exist")
        if src.parent.name != f"{unit}.d":
            raise PlanError(f"dropins {unit}: {rel} is not under {unit}.d/")
        dropins.append((unit, src))

    timer = Path(repo_root) / CHECK_TIMER_REL
    if not timer.is_file():
        raise PlanError(f"{CHECK_TIMER_REL} does not exist")
    return Plan(services=tuple(services), held=hold, stand_down=stand_down, dropins=tuple(dropins),
                timer=timer, guard=str(policy.get("guard", "")), repo_root=Path(repo_root))


def _service_exec_start_pre(text: str) -> list[str]:
    return [v for s, k, v in directives(text) if s == "Service" and k == "ExecStartPre"]


def _has_mount_condition(text: str) -> bool:
    return MOUNT_CONDITION in directives(text)


def source_problems(plan: Plan) -> list[str]:
    """Re-check the repo sources before copying anything (WP02's ratchet is a
    test, not runtime code; this is the minimal runtime equivalent)."""
    problems: list[str] = []
    want_guard = str(DEPLOY_ROOT / GUARD_REL)
    if plan.guard != want_guard:
        problems.append(f"policy guard {plan.guard!r} is not {want_guard!r}")
    guard_src = plan.repo_root / GUARD_REL
    if not (guard_src.is_file() and os.access(guard_src, os.X_OK)):
        problems.append(f"guard script {GUARD_REL} missing or not executable")
    by_name = {p.name: p for p in plan.services}
    for name in plan.held:
        pres = _service_exec_start_pre(by_name[name].read_text(encoding="utf-8"))
        if not pres or pres[0] != plan.guard:
            problems.append(f"{name}: first [Service] ExecStartPre= is {pres[0] if pres else None!r}, not the guard")
    for name in plan.stand_down:
        if not _has_mount_condition(by_name[name].read_text(encoding="utf-8")):
            problems.append(f"{name}: lacks ConditionPathIsMountPoint=/data in [Unit]")
    check_text = plan.check_service().read_text(encoding="utf-8")
    if _service_exec_start_pre(check_text) or _has_mount_condition(check_text):
        problems.append(f"{CHECK_SERVICE}: the boot check must carry no /data directive")
    for unit, src in plan.dropins:
        pres = _service_exec_start_pre(src.read_text(encoding="utf-8"))
        if not pres or pres[0] != plan.guard:
            problems.append(f"{unit} drop-in {src.name}: first ExecStartPre= is not the guard")
    timer_text = plan.timer.read_text(encoding="utf-8")
    if "Timer" not in {s for s, _, _ in directives(timer_text)}:
        problems.append(f"{plan.timer.name}: no [Timer] section")
    if persistent_on_monotonic(timer_text):
        problems.append(f"{plan.timer.name}: sets Persistent= on a monotonic timer (#1062)")
    return problems


# --- loaded-state helpers -----------------------------------------------------------

_PATH_RE = re.compile(r"path=(\S+)")


def _show(unit: str, props: Sequence[str], run: Runner) -> tuple[dict[str, str], list[str], str | None]:
    """``systemctl --user show``: (props, every ExecStartPre entry, error)."""
    rc, out, err = run(["systemctl", "--user", "show", unit, *[f"-p{p}" for p in props]])
    if rc != 0:
        return {}, [], f"systemctl show {unit} failed rc={rc}: {err[:500]}"
    pres = [line.partition("=")[2] for line in out.splitlines() if line.startswith("ExecStartPre=")]
    return userunits.parse_show(out), pres, None


def _first_pre_is_guard(pres: list[str], guard: str) -> bool:
    if not pres:
        return False
    m = _PATH_RE.search(pres[0])
    return m is not None and m.group(1) == guard


def _verify_held(name: str, guard: str, run: Runner) -> list[str]:
    props, pres, err = _show(name, ("ExecStartPre", "NeedDaemonReload", "FragmentPath"), run)
    if err:
        return [err]
    problems = []
    if not _first_pre_is_guard(pres, guard):
        problems.append(f"loaded first ExecStartPre is {pres[0] if pres else None!r}, not the guard")
    if props.get("NeedDaemonReload") != "no":
        problems.append(f"NeedDaemonReload={props.get('NeedDaemonReload')!r}, want 'no'")
    if props.get("FragmentPath") != str(UNIT_DIR / name):
        problems.append(f"FragmentPath={props.get('FragmentPath')!r}, want {str(UNIT_DIR / name)!r}")
    return problems


def _verify_dropin_unit(unit: str, dropin: Path, guard: str, run: Runner) -> list[str]:
    props, pres, err = _show(unit, ("ExecStartPre", "NeedDaemonReload", "DropInPaths"), run)
    if err:
        return [err]
    problems = []
    want = str(UNIT_DIR / f"{unit}.d" / dropin.name)
    if want not in props.get("DropInPaths", "").split():
        problems.append(f"DropInPaths={props.get('DropInPaths')!r} lacks {want}")
    if not _first_pre_is_guard(pres, guard):
        problems.append(f"loaded first ExecStartPre is {pres[0] if pres else None!r}, not the guard")
    if props.get("NeedDaemonReload") != "no":
        problems.append(f"NeedDaemonReload={props.get('NeedDaemonReload')!r}, want 'no'")
    return problems


def _condition_in_loaded_fragment(_props: dict[str, str], texts: list[str]) -> list[str]:
    if not texts or not _has_mount_condition(texts[0]):
        return ["loaded fragment lacks ConditionPathIsMountPoint=/data in [Unit]"]
    return []


def _snapshot(units: Sequence[str], run: Runner) -> dict[str, dict[str, str]]:
    snap = {}
    for unit in units:
        props, _pres, err = _show(unit, ("ActiveState", "MainPID"), run)
        snap[unit] = props if not err else {"error": err}
    return snap


def _wait_for_status(run: _BoundedRunner, sleep: Callable[[float], None], monotonic: Callable[[], float],
                     is_mount: Callable[[Path], bool], boot: str) -> list[str]:
    """Poll for this boot's record; start the check once if the timer did not fire."""
    path = status_path()
    start = monotonic()
    deadline = start + STATUS_WAIT_S
    started = False
    while True:
        rec = dmc.read_status(path)
        if rec is not None and rec.boot_id == boot:
            if not rec.mounted:
                _emit("DATA_NOT_MOUNTED", severity="critical", status_file=str(path), record=rec.to_dict(),
                      message="the boot check recorded /data NOT mounted; investigate, do not mask")
                return [f"DATA_NOT_MOUNTED: {path} records mounted=false for this boot"]
            if rec.decided and rec.attempts == 0 and not rec.alerted:
                _emit("boot_check_ok", status_file=str(path), record=rec.to_dict())
                return []
            return [f"unexpected boot-check record for this boot: {rec.to_dict()}"]
        now = monotonic()
        if not started and now >= start + TIMER_FIRE_WAIT_S:
            started = True
            if not is_mount(MOUNTPOINT):
                _emit("DATA_NOT_MOUNTED", severity="critical",
                      message=f"{MOUNTPOINT} is no longer mounted; not starting the check (it would page)")
                return [f"DATA_NOT_MOUNTED: {MOUNTPOINT} vanished before the fallback start"]
            _emit("timer_did_not_fire", action=f"starting {CHECK_SERVICE} once")
            rc, _out, err = run(["systemctl", "--user", "start", CHECK_SERVICE],
                                timeout_s=FALLBACK_START_TIMEOUT_S)
            if rc == RC_TIMEOUT:
                _emit("fallback_start_timeout", severity="error", unit=CHECK_SERVICE,
                      timeout_s=FALLBACK_START_TIMEOUT_S,
                      message=f"systemctl --user start {CHECK_SERVICE} did not return; deploy fails")
                return [f"start {CHECK_SERVICE} timed out after {FALLBACK_START_TIMEOUT_S}s"]
            if rc != 0:
                return [f"start {CHECK_SERVICE} failed rc={rc}: {err[:500]}"]
            continue
        if now >= deadline:
            return [f"no boot-check record for boot {boot} at {path} after {STATUS_WAIT_S}s"
                    + (f" (found boot {rec.boot_id})" if rec is not None else "")]
        sleep(STATUS_POLL_S)


# --- steps ---------------------------------------------------------------------------


def _preflight(is_mount: Callable[[Path], bool]) -> Plan | None:
    pre = userunits.preflight_user(expected_user=_EXPECTED_USER, expected_home=_EXPECTED_HOME)
    if not pre.ok:
        _emit("preflight_failed",
              reason="user units install under $HOME; refusing to install as the wrong user", **pre.details)
        return None
    _emit("preflight_ok", user=pre.details["euid_user"], home=pre.details["home"])
    if not is_mount(MOUNTPOINT):
        _emit("preflight_failed", error_code="DATA_NOT_MOUNTED",
              reason=f"{MOUNTPOINT} is not mounted; enabling the boot check now would page. Refusing.")
        return None
    try:
        plan = load_plan()
    except PlanError as exc:
        _emit("plan_invalid", error=str(exc))
        return None
    problems = source_problems(plan)
    if problems:
        _emit("source_rejected", problems=problems)
        return None
    return plan


def _sets(plan: Plan) -> list[tuple[str, tuple[Path, ...], Path, str]]:
    """(label, sources, unit_dir, action) in install order."""
    out = [("services", plan.services, UNIT_DIR, "none")]
    out += [("gateway-dropin" if unit == GATEWAY else f"dropin:{unit}", (src,), UNIT_DIR / f"{unit}.d", "none")
            for unit, src in plan.dropins]
    out.append(("timer", (plan.timer,), UNIT_DIR, "enable-now"))
    return out


def _dry_run(is_mount: Callable[[Path], bool] = os.path.ismount, run: Runner | None = None) -> int:
    del run  # a dry run never calls systemctl
    plan = _preflight(is_mount)
    if plan is None:
        return 1
    for label, sources, unit_dir, action in _sets(plan):
        res = userunits.plan_install(sources, unit_dir)
        for unit in res.details["units"]:
            d = unit["differs"]
            _emit("would_install", set=label, action=action, unit=unit["name"], src=unit["src"],
                  dst=unit["dst"], currently_differs=("unreadable" if d is None else d))
        _emit("would_run", argv=["systemctl", "--user", "daemon-reload"])
    _emit("would_run", argv=["systemctl", "--user", "enable", "--now", plan.timer.name])
    _emit("never_restarted", units=[*plan.held, *plan.stand_down, CHECK_SERVICE, *[u for u, _ in plan.dropins]])
    _emit("would_verify", checks=[
        "converged: deployed bytes equal repo bytes for every set",
        "held units: loaded first ExecStartPre is the guard, NeedDaemonReload=no",
        "drop-in units: DropInPaths includes the drop-in, guard first, NeedDaemonReload=no",
        "emitters: loaded fragment has ConditionPathIsMountPoint=/data, NeedDaemonReload=no",
        f"timer: enabled + active; {status_path()} records this boot mounted=true, attempts=0, alerted=false",
        "gateway ActiveState and MainPID unchanged",
    ])
    _emit("dry_run_complete")
    return 0


def _apply(run: _BoundedRunner = _run, sleep: Callable[[float], None] = time.sleep,
           monotonic: Callable[[], float] = time.monotonic,
           is_mount: Callable[[Path], bool] = os.path.ismount,
           boot_id: Callable[[], str] = dmc.read_boot_id) -> int:
    plan = _preflight(is_mount)
    if plan is None:
        return 1
    watched = [GATEWAY, *plan.held]
    before = _snapshot(watched, run)
    _emit("state_before", units=before)

    failed: dict[str, list[str]] = {}

    def progress(event: str, **f: object) -> None:
        _emit(f"unit_{event}", **f)

    for label, sources, unit_dir, action in _sets(plan):
        res = userunits.apply_units(sources, unit_dir, action=action, run=run, progress=progress)
        code = res.details.get("error_code")
        if code in {"SOURCE_MISSING", "COPY_FAILED", "DAEMON_RELOAD_FAILED"}:
            _emit("apply_failed", set=label, error_code=code, summary=res.summary,
                  details={k: v for k, v in res.details.items() if k != "units"})
            return 1
        for name, why in res.details.get("failed", {}).items():
            failed.setdefault(name, []).extend(why)
        _emit("set_applied", set=label, action=action, ok=res.ok, summary=res.summary)

    # 1. convergence
    for label, sources, unit_dir, _action in _sets(plan):
        conv = userunits.converged(sources, unit_dir)
        for unit in conv.details.get("units", []):
            if unit["differs"] is not False:
                failed.setdefault(unit["name"], []).append(
                    "deployed copy unreadable" if unit["differs"] is None else f"deployed copy differs ({label})")

    def record(name: str, problems: list[str]) -> None:
        if problems:
            failed.setdefault(name, []).extend(problems)
            _emit("verify_failed", unit=name, problems=problems)
        else:
            _emit("verify_ok", unit=name)

    # 2. held units, 3. drop-in units
    for name in plan.held:
        record(name, _verify_held(name, plan.guard, run))
    for unit, src in plan.dropins:
        record(unit, _verify_dropin_unit(unit, src, plan.guard, run))
    # 4. emitters (Condition read from the loaded fragment) and the check service
    for name in plan.stand_down:
        res = userunits.verify_unit(name, run, unit_dir=UNIT_DIR, expect={"NeedDaemonReload": "no"},
                                    extra_check=_condition_in_loaded_fragment)
        record(name, [] if res.ok else list(res.details.get("problems", [res.summary])))
    res = userunits.verify_unit(CHECK_SERVICE, run, unit_dir=UNIT_DIR, expect={"NeedDaemonReload": "no"})
    record(CHECK_SERVICE, [] if res.ok else list(res.details.get("problems", [res.summary])))
    # 5. timer, then the live proof
    res = userunits.verify_unit(plan.timer.name, run, unit_dir=UNIT_DIR,
                                expect={"UnitFileState": "enabled", "ActiveState": "active",
                                        "NeedDaemonReload": "no"})
    record(plan.timer.name, [] if res.ok else list(res.details.get("problems", [res.summary])))
    record("boot-check-status", _wait_for_status(run, sleep, monotonic, is_mount, boot_id()))
    # 6. nothing was bounced
    after = _snapshot(watched, run)
    _emit("state_after", units=after)
    gw_b, gw_a = before.get(GATEWAY, {}), after.get(GATEWAY, {})
    gw_problems = []
    if gw_a.get("ActiveState") != gw_b.get("ActiveState"):
        gw_problems.append(f"gateway ActiveState {gw_b.get('ActiveState')!r} -> {gw_a.get('ActiveState')!r}")
    if gw_b.get("ActiveState") == "active" and gw_a.get("MainPID") != gw_b.get("MainPID"):
        gw_problems.append(f"gateway MainPID {gw_b.get('MainPID')!r} -> {gw_a.get('MainPID')!r} (restarted)")
    record(f"{GATEWAY} (not bounced)", gw_problems)
    for name in plan.held:
        if before.get(name, {}).get("ActiveState") == "active" and after.get(name, {}).get("ActiveState") != "active":
            record(f"{name} (not bounced)", ["was active before the deploy, is not after"])

    if failed:
        _emit("apply_failed", failed=failed)
        return 1
    _emit("apply_complete", installed=[p.name for _l, srcs, _d, _a in _sets(plan) for p in srcs])
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    return _dry_run() if args.dry_run else _apply()


if __name__ == "__main__":
    sys.exit(main())
