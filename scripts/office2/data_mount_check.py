"""office2 /data boot check: one critical alert per boot when /data is not mounted (#1196).

Run once per boot by ``felix-data-mount-check.timer`` (claude user unit)::

    python3 -m scripts.office2.data_mount_check            # the boot check
    python3 -m scripts.office2.data_mount_check --dry-run  # decide and print; no emit, no write
    python3 -m scripts.office2.data_mount_check --report   # diagnostic; no emit, no write

Contract: ``kitty-specs/data-mount-guard-01M99713/contracts/boot-check.md``.

Behaviour, in short: a per-boot status record (keyed by the kernel ``boot_id``) makes
a decision terminal, so a boot is paged at most once. If ``/data`` is not a mount
point, the check emits one ``critical`` alert through the felix-alert bus and retries
until delivery is confirmed, the mount recovers, or the deadline runs out.

Per-attempt bound (T002 step 5): the bus already bounds one delivery attempt —
``delivery._SUBPROCESS_TIMEOUT`` (15 s) reaps curl, whose own ``--max-time`` is 10 s.
That equals :data:`DEFAULT_ATTEMPT_TIMEOUT_S`, so no worker thread is used; a test pins
the relationship so a later change to the bus fails loudly here.

The status file lives on the root filesystem and is refused if it would land under
the mountpoint being checked. The bus ledger for this check's alerts is routed beside
it (``<status dir>/alert-ledger``) so nothing is written under the mountpoint; see
:func:`choose_ledger_dir`. Stdlib only; office2 is python3-only.
"""

from __future__ import annotations

import argparse
import functools
import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from scripts.common.alert_bus.model import Alert, AlertResult, Severity

SCHEMA_VERSION = 1
DEFAULT_MOUNTPOINT = Path("/data")
BOOT_ID_PATH = Path("/proc/sys/kernel/random/boot_id")
DEFAULT_POLICY_PATH = Path(__file__).with_name("data_mount_policy.json")
RUNBOOK = "docs/runbooks/office2-os-maintenance.md"

DEFAULT_DEADLINE_S = 480.0
DEFAULT_RETRY_INTERVAL_S = 45.0
DEFAULT_ATTEMPT_TIMEOUT_S = 15.0
FINDMNT_TIMEOUT_S = 5
SYSTEMCTL_TIMEOUT_S = 10

EXIT_OK = 0
EXIT_UNCONFIRMED = 1
EXIT_REFUSED = 2

ALERT_SOURCE = "office2/data-mount-check"
ALERT_TITLE = "office2: /data not mounted after boot"
ALERT_DESCRIPTION = (
    "office2 booted without /data mounted. Services that depend on /data "
    "(docker and the claude user services) are held and will not start. "
    "The disk check log is the place to look: the fsck of /data usually failed or was killed."
)
ALERT_ACTION = (
    "1) As claude, from ~/kg-automation: "
    "python3 -m scripts.office2.data_mount_check --report  "
    "2) sudo journalctl -b -u 'systemd-fsck@*'  "
    f"3) Follow the /data section of {RUNBOOK}"
)

DOCKER_PROPS = ("ActiveState", "SubState", "Result", "BindsTo", "RequiresMountsFor")
HELD_PROPS = ("ActiveState", "SubState", "Result", "ExecMainStatus", "NRestarts")

Emitter = Callable[[Alert], AlertResult]
Runner = Callable[[list[str]], tuple[int, str, str]]


def _log(message: str) -> None:
    print(f"data_mount_check: {message}", file=sys.stderr)


# --------------------------------------------------------------- status record


class StatusPathError(ValueError):
    """The status path would land under the mountpoint being checked."""


@dataclass(frozen=True)
class BootCheckStatus:
    """Per-boot decision record (data-model.md ``BootCheckStatus``)."""

    boot_id: str
    checked_at_utc: str
    mounted: bool
    source: str | None
    alerted: bool
    attempts: int
    last_reason: str | None
    recovered: bool
    decided: bool
    schema_version: int = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True)

    @classmethod
    def from_json(cls, text: str) -> BootCheckStatus:
        """Parse *text*; raise ``ValueError`` on anything not a schema-1 record."""
        data = json.loads(text)
        if not isinstance(data, dict):
            raise TypeError("record is not a JSON object")
        if data.get("schema_version") != SCHEMA_VERSION:
            raise ValueError(f"unknown schema_version {data.get('schema_version')!r}")
        expected = {f.name for f in fields(cls)}
        if set(data) != expected:
            raise ValueError(f"fields {sorted(set(data) ^ expected)} missing or unexpected")
        types: dict[str, tuple[type, ...]] = {
            "boot_id": (str,),
            "checked_at_utc": (str,),
            "mounted": (bool,),
            "source": (str, type(None)),
            "alerted": (bool,),
            "attempts": (int,),
            "last_reason": (str, type(None)),
            "recovered": (bool,),
            "decided": (bool,),
            "schema_version": (int,),
        }
        for name, allowed in types.items():
            value = data[name]
            if not isinstance(value, allowed) or (
                bool not in allowed and isinstance(value, bool)
            ):
                raise ValueError(f"field {name!r} has the wrong type")
        return cls(**data)


def default_status_path() -> Path:
    """Status path under ``$HOME`` (the unit sets ``HOME`` explicitly), resolved at call time."""
    return Path.home() / ".local/state/felix/data-mount-check/last.json"


def read_boot_id(path: Path = BOOT_ID_PATH) -> str:
    return path.read_text().strip()


def read_status(path: Path) -> BootCheckStatus | None:
    """Return the record at *path*, or ``None`` when absent, unreadable or malformed."""
    try:
        text = path.read_text()
    except FileNotFoundError:
        return None
    except OSError as exc:
        _log(f"ignoring status file {path}: {exc}")
        return None
    try:
        return BootCheckStatus.from_json(text)
    except (ValueError, TypeError) as exc:
        _log(f"ignoring status file {path}: {exc}")
        return None


def _under(path: Path, mountpoint: Path) -> bool:
    resolved = path.resolve()
    mp = mountpoint.resolve()
    return resolved == mp or resolved.is_relative_to(mp)


def _check_status_path(path: Path, mountpoint: Path) -> None:
    if _under(path, mountpoint):
        raise StatusPathError(
            f"refusing status path {path} (resolves to {path.resolve()}): it is under the "
            f"mountpoint {mountpoint}"
        )


def write_status(path: Path, status: BootCheckStatus, *, mountpoint: Path) -> None:
    """Atomically write *status* to *path* (temp file + ``os.replace``).

    Raises :class:`StatusPathError` if *path* resolves under *mountpoint*; the
    status file must never land on the disk whose absence it records.
    """
    _check_status_path(path, mountpoint)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(status.to_json() + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


# ------------------------------------------------------------------- probes


def default_mount_source(mountpoint: Path) -> str | None:
    """Mount source from ``findmnt`` (informational only); ``None`` on any failure."""
    try:
        proc = subprocess.run(
            ["findmnt", "-n", "-o", "SOURCE", "--mountpoint", str(mountpoint)],
            check=False,
            capture_output=True,
            text=True,
            timeout=FINDMNT_TIMEOUT_S,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    source = proc.stdout.strip()
    return source if proc.returncode == 0 and source else None


def default_runner(argv: list[str]) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            argv, check=False, capture_output=True, text=True, timeout=SYSTEMCTL_TIMEOUT_S
        )
    except subprocess.TimeoutExpired:
        return 124, "", f"timed out after {SYSTEMCTL_TIMEOUT_S}s"
    except OSError as exc:
        return 127, "", f"{exc.__class__.__name__}: {exc}"
    return proc.returncode, proc.stdout, proc.stderr


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _iso_z(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# -------------------------------------------------------------------- alert


def build_alert(*, boot_id: str, checked_at_utc: str) -> Alert:
    return Alert(
        source=ALERT_SOURCE,
        severity=Severity.CRITICAL,
        title=ALERT_TITLE,
        description=ALERT_DESCRIPTION,
        action=ALERT_ACTION,
        details={"boot_id": boot_id, "checked_at_utc": checked_at_utc},
    )


LEDGER_ENV = "FELIX_ALERT_LEDGER_DIR"
LEDGER_SUBDIR = "alert-ledger"


def choose_ledger_dir(status_path: Path, mountpoint: Path) -> Path | None:
    """Where the bus ledger must go for this check; ``None`` means leave it alone.

    The bus's default ledger (``/data/services/alert-bus/ledger``) sits under the
    very mountpoint this check pages about. When ``/data`` is not mounted, a
    claude-writable leftover tree there would take JSONL onto the root fs: that
    breaks "never writes under the mountpoint" and later blocks the guard
    installer's empty-dir check. So:

    - unset ``FELIX_ALERT_LEDGER_DIR`` -> route to ``<status dir>/alert-ledger``
      (root fs; the status path is already refused if it lands under the mountpoint);
    - an operator-set value that resolves under the mountpoint -> override it the
      same way, because honouring it would recreate the defect;
    - an operator-set value outside the mountpoint -> respect it (``None``): the
      operator relocated the ledger deliberately and it is safe.
    """
    configured = os.environ.get(LEDGER_ENV, "").strip()
    if configured and not _under(Path(configured), mountpoint):
        return None
    return status_path.parent / LEDGER_SUBDIR


def _bus_emit(alert: Alert, *, ledger_dir: Path | None = None) -> AlertResult:
    """Emit through the bus; with *ledger_dir*, route its ledger there for this call only.

    ``FELIX_ALERT_LEDGER_DIR`` is set for the duration of the call and restored
    (or removed) afterwards. The check is single-threaded, so the process-wide
    env change cannot race another emitter.
    """
    from scripts.common.alert_bus import emit

    if ledger_dir is None:
        return emit(alert)
    previous = os.environ.get(LEDGER_ENV)
    os.environ[LEDGER_ENV] = str(ledger_dir)
    try:
        return emit(alert)
    finally:
        if previous is None:
            os.environ.pop(LEDGER_ENV, None)
        else:
            os.environ[LEDGER_ENV] = previous


def safe_emit(alert: Alert, emitter: Emitter | None = None) -> AlertResult:
    """Call the emitter; any exception becomes a failed result, never a crash."""
    try:
        return (emitter or _bus_emit)(alert)
    except Exception as exc:  # noqa: BLE001 — the check must never crash on the bus
        return AlertResult(ok=False, reason=f"EMIT_EXCEPTION:{exc.__class__.__name__}")


# ------------------------------------------------------------------- check


def run_check(
    *,
    mountpoint: Path = DEFAULT_MOUNTPOINT,
    status_path: Path | None = None,
    deadline_s: float = DEFAULT_DEADLINE_S,
    retry_interval_s: float = DEFAULT_RETRY_INTERVAL_S,
    attempt_timeout_s: float = DEFAULT_ATTEMPT_TIMEOUT_S,
    ignore_boot_record: bool = False,
    dry_run: bool = False,
    is_mount: Callable[[Path], bool] = os.path.ismount,
    mount_source: Callable[[Path], str | None] = default_mount_source,
    boot_id: Callable[[], str] = read_boot_id,
    now: Callable[[], datetime] = _utc_now,
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    emit: Emitter | None = None,
) -> tuple[BootCheckStatus, int]:
    """Decide this boot's /data state; return the final status and the exit code.

    Raises :class:`StatusPathError` (before probing or emitting) if *status_path*
    resolves under *mountpoint*.
    """
    start = monotonic()
    path = status_path if status_path is not None else default_status_path()
    _check_status_path(path, mountpoint)
    current_boot = boot_id()

    if not ignore_boot_record:
        prior = read_status(path)
        if prior is not None and prior.boot_id == current_boot and prior.decided:
            return prior, EXIT_OK

    checked_at = _iso_z(now())

    def record(status: BootCheckStatus) -> None:
        if dry_run:
            return
        try:
            write_status(path, status, mountpoint=mountpoint)
        except OSError as exc:
            # The page matters more than the record: keep going, say why.
            _log(f"could not write status to {path}: {exc}")

    if is_mount(mountpoint):
        status = BootCheckStatus(
            boot_id=current_boot,
            checked_at_utc=checked_at,
            mounted=True,
            source=mount_source(mountpoint),
            alerted=False,
            attempts=0,
            last_reason=None,
            recovered=False,
            decided=True,
        )
        record(status)
        return status, EXIT_OK

    status = BootCheckStatus(
        boot_id=current_boot,
        checked_at_utc=checked_at,
        mounted=False,
        source=None,
        alerted=False,
        attempts=0,
        last_reason=None,
        recovered=False,
        decided=False,
    )
    if dry_run:
        return status, EXIT_OK

    alert = build_alert(boot_id=current_boot, checked_at_utc=checked_at)
    if emit is None:
        emit = functools.partial(_bus_emit, ledger_dir=choose_ledger_dir(path, mountpoint))
    while True:
        if status.attempts > 0 and is_mount(mountpoint):
            status = replace(
                status,
                mounted=True,
                source=mount_source(mountpoint),
                recovered=True,
                decided=True,
            )
            record(status)
            return status, EXIT_OK

        result = safe_emit(alert, emit)
        status = replace(status, attempts=status.attempts + 1, last_reason=result.reason)
        if result.ok:
            status = replace(status, alerted=True, decided=True)
            record(status)
            return status, EXIT_OK
        record(status)

        # Remaining-budget bounding: the next attempt must start and finish
        # (attempt_timeout_s) inside the deadline (R8 row 4).
        elapsed = monotonic() - start
        if elapsed + retry_interval_s + attempt_timeout_s > deadline_s:
            break
        sleep(retry_interval_s)

    status = replace(status, decided=True)
    record(status)
    _log(f"alert not confirmed after {status.attempts} attempts: {status.last_reason}")
    return status, EXIT_UNCONFIRMED


# ------------------------------------------------------------------ report


def parse_show(text: str) -> dict[str, str]:
    """Parse ``systemctl show`` ``key=value`` lines."""
    props: dict[str, str] = {}
    for line in text.splitlines():
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        props[key.strip()] = value.strip()
    return props


def _mount_unit_name(mountpoint: Path) -> str:
    stripped = str(mountpoint).strip("/")
    return (stripped.replace("/", "-") or "-") + ".mount"


def _docker_state(run: Runner, mountpoint: Path) -> dict[str, Any]:
    argv = ["systemctl", "show", "docker.service"]
    for prop in DOCKER_PROPS:
        argv += ["-p", prop]
    rc, out, err = run(argv)
    if rc != 0:
        return {"guarded": None, "error": f"unavailable: rc={rc} {err.strip()}".strip()}
    props: dict[str, Any] = parse_show(out)
    guarded = str(mountpoint) in props.get("RequiresMountsFor", "").split() or (
        _mount_unit_name(mountpoint) in props.get("BindsTo", "").split()
    )
    props["guarded"] = guarded
    return props


def _load_policy(path: Path) -> tuple[list[str] | None, str | None]:
    """Return (units held by /data, None) or (None, reason)."""
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return None, f"{path} not found"
    except (OSError, ValueError) as exc:
        return None, f"{path}: {exc.__class__.__name__}: {exc}"
    if not isinstance(data, dict):
        return None, f"{path}: not a JSON object"
    hold = data.get("hold")
    dropins = data.get("dropins", {})
    if not isinstance(hold, list) or not all(isinstance(u, str) for u in hold):
        return None, f"{path}: 'hold' is not a list of unit names"
    if not isinstance(dropins, dict):
        return None, f"{path}: 'dropins' is not an object"
    units: list[str] = []
    for unit in [*hold, *dropins]:
        if unit not in units:
            units.append(unit)
    return units, None


def build_report(
    *,
    mountpoint: Path = DEFAULT_MOUNTPOINT,
    status_path: Path | None = None,
    policy_path: Path = DEFAULT_POLICY_PATH,
    run: Runner = default_runner,
    is_mount: Callable[[Path], bool] = os.path.ismount,
    mount_source: Callable[[Path], str | None] = default_mount_source,
) -> dict[str, Any]:
    """Read-only diagnostic: mount, docker and every held unit. Never emits or writes."""
    path = status_path if status_path is not None else default_status_path()
    mounted = is_mount(mountpoint)
    report: dict[str, Any] = {
        "mountpoint": str(mountpoint),
        "mounted": mounted,
        "source": mount_source(mountpoint) if mounted else None,
        "docker": _docker_state(run, mountpoint),
    }

    units, problem = _load_policy(policy_path)
    held: list[dict[str, Any]] = []
    if units is None:
        report["policy"] = f"unavailable: {problem}"
    else:
        report["policy"] = str(policy_path)
        for unit in units:
            argv = ["systemctl", "--user", "show", unit]
            for prop in HELD_PROPS:
                argv += ["-p", prop]
            rc, out, err = run(argv)
            entry: dict[str, Any] = {"unit": unit, "held_by_data": True}
            if rc == 0:
                props = parse_show(out)
                entry.update({p: props.get(p) for p in HELD_PROPS})
            else:
                entry["error"] = f"unavailable: rc={rc} {err.strip()}".strip()
            held.append(entry)
    report["held"] = held

    status = read_status(path)
    report["status_file"] = status.to_dict() if status is not None else None
    report["summary"] = _summary(report, units)
    return report


def _summary(report: dict[str, Any], units: list[str] | None) -> str:
    mp = report["mountpoint"]
    services = (
        f"{len(units)} claude services"
        if units is not None
        else "the claude services (count unknown: policy unavailable)"
    )
    guarded = report["docker"].get("guarded")
    if report["mounted"]:
        docker = {True: "guarded", False: "NOT guarded", None: "unavailable"}[guarded]
        return f"{mp} is mounted ({report['source']}); docker is {docker}; {services} depend on it"
    if guarded is True:
        held = f"docker and {services} are held"
    elif guarded is False:
        held = f"{services} are held, but docker is NOT guarded"
    else:
        held = f"{services} are held (docker state unavailable)"
    return f"{mp} is NOT mounted: {held}; see {RUNBOOK}"


# -------------------------------------------------------------------- CLI


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python3 -m scripts.office2.data_mount_check",
        description="Send one critical alert per boot when /data is not mounted (#1196).",
    )
    p.add_argument("--mountpoint", type=Path, default=DEFAULT_MOUNTPOINT)
    p.add_argument("--status-file", type=Path, default=None,
                   help="default: ~/.local/state/felix/data-mount-check/last.json")
    p.add_argument("--deadline-seconds", type=float, default=DEFAULT_DEADLINE_S)
    p.add_argument("--retry-interval", type=float, default=DEFAULT_RETRY_INTERVAL_S)
    p.add_argument("--ignore-boot-record", action="store_true",
                   help="run even if this boot already has a decision (operator drill)")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true",
                      help="decide and print; never emit or write")
    mode.add_argument("--report", action="store_true",
                      help="print mount, docker and held-unit state; never emit or write")
    p.add_argument("--policy", type=Path, default=DEFAULT_POLICY_PATH,
                   help="unit policy for --report (default: data_mount_policy.json)")
    return p


def main(
    argv: list[str] | None = None,
    *,
    emit: Emitter | None = None,
    run: Runner = default_runner,
    is_mount: Callable[[Path], bool] = os.path.ismount,
    boot_id: Callable[[], str] = read_boot_id,
) -> int:
    args = _parser().parse_args(argv)

    if args.report:
        report = build_report(
            mountpoint=args.mountpoint,
            status_path=args.status_file,
            policy_path=args.policy,
            run=run,
            is_mount=is_mount,
        )
        print(json.dumps(report, sort_keys=True))
        return EXIT_OK

    try:
        status, code = run_check(
            mountpoint=args.mountpoint,
            status_path=args.status_file,
            deadline_s=args.deadline_seconds,
            retry_interval_s=args.retry_interval,
            ignore_boot_record=args.ignore_boot_record,
            dry_run=args.dry_run,
            is_mount=is_mount,
            boot_id=boot_id,
            emit=emit,
        )
    except StatusPathError as exc:
        _log(str(exc))
        return EXIT_REFUSED

    out = status.to_dict()
    if args.dry_run:
        out["dry_run"] = True
        out["would_alert"] = not status.mounted and not status.decided
    print(json.dumps(out, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
