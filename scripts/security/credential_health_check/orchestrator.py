"""Orchestrator: the per-cycle loop that ties readers + writers + dedup together.

See kitty-specs/credential-expiry-health-check-01KRCF92/data-model.md for the
state model and §State transitions for the per-credential decision tree.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

from scripts.common import vikunja_refs

from .cadence import (
    compute_effective_boundary,
    is_fixed_interval_cadence,
    is_within_warning_window,
)
from .github_writer import (
    GitHubWriteError,
    MANIFEST_QUALITY_TITLE_PREFIX,
    cadence_alert_body,
    cadence_alert_title,
    cadence_alert_title_prefix,
    create_issue,
    dedup_check,
    manifest_quality_body,
    manifest_quality_title,
    staleness_alert_body,
    staleness_alert_title,
    staleness_alert_title_prefix,
)
from .liveness import LivenessResult, probe_oauth_liveness
from .manifest import (
    ManifestQualityIssue,
    ManifestUnreadableError,
    read_manifest,
)
from .reminders import process_expiry_reminder
from .signals import MONITOR_ACTIVITY_READERS
from .vikunja_writer import VikunjaWriteError, create_task, load_token


@dataclass
class CycleResult:
    """Summary of one cycle's actions. Per-credential details are in the log."""

    credentials_evaluated: int = 0
    cadence_alerts_filed: int = 0
    staleness_alerts_filed: int = 0
    liveness_alerts_filed: int = 0
    expiry_reminders_pushed: int = 0
    alerts_deduped: int = 0
    manifest_quality_issue_filed: bool = False
    errors: list[str] = field(default_factory=list)


def _log(logger: Optional[logging.Logger], level: int, msg: str, /, **kwargs) -> None:
    if logger is None:
        return
    if kwargs:
        kv = " ".join(f"{k}={v}" for k, v in kwargs.items())
        logger.log(level, "%s %s", msg, kv)
    else:
        logger.log(level, msg)


def run_cycle(
    manifest_path: str,
    today: date,
    *,
    dry_run: bool = False,
    logger: Optional[logging.Logger] = None,
    liveness_only: bool = False,
) -> CycleResult:
    """Execute one full cycle. Returns a CycleResult summary.

    Raises ManifestUnreadableError when the manifest cannot be read at all
    (per FR-011). All other failures (per-credential, per-writer) are logged
    and accumulated in result.errors; the cycle continues.

    When ``liveness_only`` is True (used by the 6h credential-liveness-probe.timer),
    only the OAuth liveness probe pass runs per credential. Cadence, staleness, and
    manifest-quality passes are skipped. Defense-in-depth: liveness also runs in the
    default (False) mode so a failing 6h timer doesn't blind the daily cycle.
    """
    cycle_id = uuid.uuid4().hex[:8]
    result = CycleResult()
    _log(
        logger,
        logging.INFO,
        "cycle_start",
        cycle_id=cycle_id,
        today=today.isoformat(),
        manifest=manifest_path,
        dry_run=dry_run,
        liveness_only=liveness_only,
    )

    well_formed, malformed = read_manifest(manifest_path)
    _log(
        logger,
        logging.INFO,
        "manifest_read",
        cycle_id=cycle_id,
        well_formed=len(well_formed),
        malformed=len(malformed),
    )

    # Per-credential processing.
    vikunja_token: Optional[str] = None
    inbox_project_id: Optional[int] = None

    for cred in well_formed:
        result.credentials_evaluated += 1

        if not liveness_only:
            # Branch A: cadence- or expiry-driven boundary. The warning boundary
            # is the EARLIER of the review-cadence boundary and the credential's
            # hard `expires_at` (#852) — so a key whose real expiry precedes its
            # cadence review date is warned ahead of the expiry, not silently
            # left to lapse. Entered for any fixed-interval cadence, AND for any
            # credential that carries `expires_at` even under a non-fixed cadence
            # (so a future on-revocation/n-a cred with a hard expiry is still
            # warned). Monitor-activity creds are excluded — they are handled by
            # their signal reader (Branch B), never here.
            if is_fixed_interval_cadence(cred.review_cadence) or (
                cred.expires_at is not None
                and cred.name not in MONITOR_ACTIVITY_READERS
            ):
                boundary = compute_effective_boundary(cred)
                if boundary is None:
                    _log(
                        logger,
                        logging.WARNING,
                        "credential_evaluated",
                        cycle_id=cycle_id,
                        name=cred.name,
                        action="skip_missing_anchor",
                    )
                    # Still run liveness probe below even if cadence anchor missing.
                elif not is_within_warning_window(boundary, today):
                    _log(
                        logger,
                        logging.INFO,
                        "credential_evaluated",
                        cycle_id=cycle_id,
                        name=cred.name,
                        action="within_cadence",
                        boundary=boundary.isoformat(),
                    )
                    # Still run liveness probe below.
                else:
                    # In warning window — dedup, then file.
                    _process_cadence_alert(
                        cred,
                        boundary,
                        today,
                        cycle_id,
                        result,
                        logger,
                        dry_run,
                        vikunja_token=vikunja_token,
                        inbox_project_id=inbox_project_id,
                    )
                    # Cache Vikunja state for subsequent credentials in this cycle.
                    if vikunja_token is None and not dry_run:
                        try:
                            vikunja_token = load_token()
                            inbox_project_id = vikunja_refs.project_id("inbox")
                        except VikunjaWriteError:
                            # _process_cadence_alert already logged. The cached state
                            # will remain None and subsequent credentials will retry.
                            pass
                    # Ramping ntfy reminder ladder (#852 Part 2). Independent of the
                    # once-filed Vikunja/GitHub artefact above: it re-rings at
                    # 30/14/7/3/1d then daily-once-overdue via the felix-alert bus,
                    # deduped per-rung / per-day by its own JSONL ledger. Runs even
                    # when the GitHub issue already exists (that path deduped).
                    if process_expiry_reminder(
                        cred, boundary, today, dry_run=dry_run, logger=logger
                    ):
                        result.expiry_reminders_pushed += 1

            # Branch B: monitor-activity credentials.
            elif cred.name in MONITOR_ACTIVITY_READERS:
                _process_staleness_alert(cred, today, cycle_id, result, logger, dry_run)

            # Branch C: skip (on-revocation, n/a, session, or unmapped monitor-activity).
            else:
                _log(
                    logger,
                    logging.INFO,
                    "credential_evaluated",
                    cycle_id=cycle_id,
                    name=cred.name,
                    action="skip_non_fixed",
                    review_cadence=cred.review_cadence,
                )

        # Liveness probe runs in BOTH modes (defense-in-depth per plan §IC-03).
        _process_liveness_alert(cred, today, cycle_id, result, logger, dry_run)

    # Manifest-quality batch (FR-012). Skipped in liveness_only mode.
    if malformed and not liveness_only:
        _process_manifest_quality(malformed, today, cycle_id, result, logger, dry_run)

    # Liveness heartbeat (#845): emit a marker on EVERY completed cycle — even
    # when zero credentials have an enabled liveness_probe — so the
    # credential-liveness-probe canary (which greps this journal for
    # credential_alive|credential_dead|credential_probe_error|
    # credential_liveness_cycle_complete over a 7h window) can never fall back to
    # `unknown` while the service actually runs. Without this, removing the last
    # probe subject (as #819 did) silently orphaned the canary. A cycle that
    # never reaches here (systemd failure / unreadable manifest) still reads
    # `unknown`, which correctly signals a broken check rather than a healthy one.
    liveness_probes_configured = sum(
        1 for c in well_formed if c.liveness_probe is not None and c.liveness_probe.enabled
    )
    _log(
        logger,
        logging.INFO,
        "credential_liveness_cycle_complete",
        cycle_id=cycle_id,
        liveness_only=liveness_only,
        probes_configured=liveness_probes_configured,
        liveness_filed=result.liveness_alerts_filed,
    )

    _log(
        logger,
        logging.INFO,
        "cycle_end",
        cycle_id=cycle_id,
        credentials_evaluated=result.credentials_evaluated,
        cadence_filed=result.cadence_alerts_filed,
        staleness_filed=result.staleness_alerts_filed,
        liveness_filed=result.liveness_alerts_filed,
        expiry_reminders_pushed=result.expiry_reminders_pushed,
        deduped=result.alerts_deduped,
        manifest_quality_filed=result.manifest_quality_issue_filed,
        errors=len(result.errors),
    )
    return result


# ---------- Branch processors ----------


def _process_cadence_alert(
    cred,
    boundary: date,
    today: date,
    cycle_id: str,
    result: CycleResult,
    logger,
    dry_run: bool,
    *,
    vikunja_token: Optional[str],
    inbox_project_id: Optional[int],
) -> None:
    prefix = cadence_alert_title_prefix(cred)
    try:
        existing = dedup_check(prefix)
    except GitHubWriteError as e:
        _log(
            logger,
            logging.ERROR,
            "error",
            cycle_id=cycle_id,
            name=cred.name,
            stage="dedup_check",
            message=str(e),
        )
        result.errors.append(f"{cred.name}: dedup_check failed: {e}")
        return
    if existing:
        _log(
            logger,
            logging.INFO,
            "alert_deduped",
            cycle_id=cycle_id,
            name=cred.name,
            variant="cadence",
            existing_issue=existing[0],
        )
        result.alerts_deduped += 1
        return

    if dry_run:
        _log(
            logger,
            logging.INFO,
            "credential_evaluated",
            cycle_id=cycle_id,
            name=cred.name,
            action="alert_would_file",
            variant="cadence",
            boundary=boundary.isoformat(),
        )
        return

    # Step 1: Vikunja task first.
    try:
        token = vikunja_token or load_token()
        proj_id = inbox_project_id if inbox_project_id is not None else vikunja_refs.project_id("inbox")
        task_id = create_task(cred, boundary, github_issue_number=0, token=token, inbox_project_id=proj_id)
    except VikunjaWriteError as e:
        _log(
            logger,
            logging.ERROR,
            "error",
            cycle_id=cycle_id,
            name=cred.name,
            stage="vikunja_create_task",
            message=str(e),
        )
        result.errors.append(f"{cred.name}: vikunja_create_task failed: {e}")
        return

    # Note: task_description still encodes github_issue_number=0 (placeholder).
    # Vikunja PATCH after issue creation would close the cross-reference loop;
    # not in scope for v1 (the GitHub issue body carries the canonical link).

    # Step 2: GitHub issue.
    title = cadence_alert_title(cred, boundary)
    body = cadence_alert_body(cred, boundary, vikunja_task_id=task_id, cycle_date=today)
    try:
        issue_number = create_issue(title=title, body=body)
    except GitHubWriteError as e:
        _log(
            logger,
            logging.ERROR,
            "error",
            cycle_id=cycle_id,
            name=cred.name,
            stage="github_create_issue_after_task",
            task_id=task_id,
            message=str(e),
        )
        result.errors.append(
            f"{cred.name}: github_create_issue failed AFTER Vikunja task {task_id} "
            f"was created (orphan): {e}"
        )
        return

    result.cadence_alerts_filed += 1
    _log(
        logger,
        logging.INFO,
        "alert_filed",
        cycle_id=cycle_id,
        name=cred.name,
        variant="cadence",
        github_issue=issue_number,
        vikunja_task=task_id,
        boundary=boundary.isoformat(),
    )


def _process_staleness_alert(
    cred,
    today: date,
    cycle_id: str,
    result: CycleResult,
    logger,
    dry_run: bool,
) -> None:
    reader = MONITOR_ACTIVITY_READERS[cred.name]
    try:
        failure = reader(cred)
    except Exception as e:  # noqa: BLE001 — reader contract returns None on failures it handles
        _log(
            logger,
            logging.ERROR,
            "error",
            cycle_id=cycle_id,
            name=cred.name,
            stage="signal_reader",
            message=str(e),
        )
        result.errors.append(f"{cred.name}: signal_reader raised: {e}")
        return

    if failure is None:
        _log(
            logger,
            logging.INFO,
            "credential_evaluated",
            cycle_id=cycle_id,
            name=cred.name,
            action="signal_healthy",
        )
        return

    # Signal failing — dedup, then file GitHub issue only (no Vikunja task).
    prefix = staleness_alert_title_prefix(cred)
    try:
        existing = dedup_check(prefix)
    except GitHubWriteError as e:
        _log(
            logger,
            logging.ERROR,
            "error",
            cycle_id=cycle_id,
            name=cred.name,
            stage="dedup_check_staleness",
            message=str(e),
        )
        result.errors.append(f"{cred.name}: dedup_check failed: {e}")
        return
    if existing:
        _log(
            logger,
            logging.INFO,
            "alert_deduped",
            cycle_id=cycle_id,
            name=cred.name,
            variant="staleness",
            existing_issue=existing[0],
        )
        result.alerts_deduped += 1
        return

    if dry_run:
        _log(
            logger,
            logging.INFO,
            "credential_evaluated",
            cycle_id=cycle_id,
            name=cred.name,
            action="alert_would_file",
            variant="staleness",
            summary=failure.summary,
        )
        return

    title = staleness_alert_title(cred)
    body = staleness_alert_body(cred, failure, today)
    try:
        issue_number = create_issue(title=title, body=body)
    except GitHubWriteError as e:
        _log(
            logger,
            logging.ERROR,
            "error",
            cycle_id=cycle_id,
            name=cred.name,
            stage="github_create_issue_staleness",
            message=str(e),
        )
        result.errors.append(f"{cred.name}: github_create_issue (staleness) failed: {e}")
        return

    result.staleness_alerts_filed += 1
    _log(
        logger,
        logging.INFO,
        "alert_filed",
        cycle_id=cycle_id,
        name=cred.name,
        variant="staleness",
        github_issue=issue_number,
        summary=failure.summary,
    )


def _build_liveness_issue_body(r: LivenessResult) -> str:
    """Build the GitHub issue body for a liveness alert."""
    body = (
        f"Credential `{r.credential_name}` failed liveness probe at {r.probed_at.isoformat()}.\n\n"
        f"Classification: {r.classification}\n"
        f"Reason: {r.reason}\n\n"
    )
    body += (
        "If you didn't recently change passwords or revoke access, "
        "investigate at https://myaccount.google.com/permissions before re-auth.\n\n"
    )
    recovery = r.recovery_command or "(no recovery command configured)"
    body += (
        f"Recovery command:\n"
        f"```\n{recovery}\n```\n\n"
        f"After re-auth, the next probe cycle will confirm liveness. "
        f"Close this issue manually after recovery (auto-close is a future-work item, "
        f"see kitty-specs/credential-liveness-probe-01KTP9M8/spec.md §Future Work)."
    )
    return body


def _process_liveness_alert(
    cred,
    today: date,
    cycle_id: str,
    result: CycleResult,
    logger,
    dry_run: bool,
) -> None:
    if cred.liveness_probe is None or not cred.liveness_probe.enabled:
        _log(
            logger,
            logging.INFO,
            "liveness_skipped",
            cycle_id=cycle_id,
            name=cred.name,
            reason="no liveness_probe block" if cred.liveness_probe is None else "liveness_probe disabled",
        )
        return

    try:
        liveness_result = probe_oauth_liveness(cred)
    except Exception as e:  # noqa: BLE001
        # probe_oauth_liveness is defensively wrapped and should not raise for a
        # probe failure, but if it ever does, still emit a credential_probe_error
        # marker (not a bare 'error') so the canary sees a determinate token and
        # never falls to `unknown` on this path (#845).
        _log(
            logger,
            logging.INFO,
            "credential_probe_error",
            cycle_id=cycle_id,
            name=cred.name,
            stage="probe_oauth_liveness",
            error_detail=str(e),
        )
        result.errors.append(f"{cred.name}: probe raised: {e}")
        return

    if liveness_result is None:
        # probe_oauth_liveness already logged credential_alive at INFO; nothing more here.
        return

    if liveness_result.classification == "probe-error":
        # probe_oauth_liveness ALREADY logged the credential_probe_error marker on
        # this path — re-emitting it here would double-count in the journal (the
        # canary greps for the token). Record a distinct non-marker line only.
        _log(
            logger,
            logging.INFO,
            "liveness_probe_error_recorded",
            cycle_id=cycle_id,
            name=cred.name,
            reason=liveness_result.reason,
        )
        result.errors.append(
            f"{cred.name}: probe_error: {liveness_result.reason}"
        )
        return

    # Single 'dead' classification post-#731 (no routine/unexpected split).
    title_prefix = f"credential-liveness-dead: {cred.name}"

    try:
        existing = dedup_check(title_prefix)
    except GitHubWriteError as e:
        _log(
            logger,
            logging.ERROR,
            "error",
            cycle_id=cycle_id,
            name=cred.name,
            stage="dedup_check_liveness",
            message=str(e),
        )
        result.errors.append(f"{cred.name}: dedup_check failed: {e}")
        return
    if existing:
        _log(
            logger,
            logging.INFO,
            "alert_deduped",
            cycle_id=cycle_id,
            name=cred.name,
            variant="liveness",
            existing_issue=existing[0],
        )
        result.alerts_deduped += 1
        return

    if dry_run:
        _log(
            logger,
            logging.INFO,
            "credential_evaluated",
            cycle_id=cycle_id,
            name=cred.name,
            action="alert_would_file",
            variant="liveness",
            classification=liveness_result.classification,
        )
        return

    body = _build_liveness_issue_body(liveness_result)
    title = f"{title_prefix} ({today.isoformat()})"
    try:
        issue_number = create_issue(
            title=title,
            body=body,
            labels=("P1", "area/infrastructure"),
            issue_type="Bug",
        )
    except GitHubWriteError as e:
        _log(
            logger,
            logging.ERROR,
            "error",
            cycle_id=cycle_id,
            name=cred.name,
            stage="file_alert_liveness",
            message=str(e),
        )
        result.errors.append(f"{cred.name}: file_alert failed: {e}")
        return

    result.liveness_alerts_filed += 1
    _log(
        logger,
        logging.INFO,
        "alert_filed",
        cycle_id=cycle_id,
        name=cred.name,
        variant="liveness",
        github_issue=issue_number,
        classification=liveness_result.classification,
    )


def _process_manifest_quality(
    malformed: list[ManifestQualityIssue],
    today: date,
    cycle_id: str,
    result: CycleResult,
    logger,
    dry_run: bool,
) -> None:
    try:
        existing = dedup_check(MANIFEST_QUALITY_TITLE_PREFIX)
    except GitHubWriteError as e:
        _log(
            logger,
            logging.ERROR,
            "error",
            cycle_id=cycle_id,
            stage="dedup_check_manifest_quality",
            message=str(e),
        )
        result.errors.append(f"manifest_quality dedup_check failed: {e}")
        return
    if existing:
        _log(
            logger,
            logging.INFO,
            "alert_deduped",
            cycle_id=cycle_id,
            variant="manifest_quality",
            existing_issue=existing[0],
            entries=len(malformed),
        )
        result.alerts_deduped += 1
        return

    if dry_run:
        _log(
            logger,
            logging.INFO,
            "manifest_quality_would_file",
            cycle_id=cycle_id,
            entries=len(malformed),
        )
        return

    title = manifest_quality_title(len(malformed), today)
    body = manifest_quality_body(malformed, today)
    try:
        issue_number = create_issue(title=title, body=body)
    except GitHubWriteError as e:
        _log(
            logger,
            logging.ERROR,
            "error",
            cycle_id=cycle_id,
            stage="github_create_issue_manifest_quality",
            message=str(e),
        )
        result.errors.append(f"manifest_quality issue creation failed: {e}")
        return

    result.manifest_quality_issue_filed = True
    _log(
        logger,
        logging.INFO,
        "manifest_quality_filed",
        cycle_id=cycle_id,
        github_issue=issue_number,
        entries=len(malformed),
    )
