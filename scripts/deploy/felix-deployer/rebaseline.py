"""Deferred-confirm rebaseline engine for felix-deployer (#618 / WP02).

Implements the C1–C5 contract from
``kitty-specs/auto-rebaseline-on-deploy-01KVAYJN/contracts/rebaseline-lifecycle-v1.md``.

Lifecycle summary
-----------------
- **observe(pre, post)** — Called after each ``git pull``. Computes the
  pulled range; if audited-surface patterns matched, writes/merges the
  pending token and returns ``pending_set``. Returns ``not_required`` when
  nothing matched or heads are equal (C1).
- **reconcile(...)** — Called each tick when a pending token exists. Runs the
  read-only audit, classifies drift, and dispatches C3 rebaseline on
  expected drift, leaving the token on ``unexpected_drift`` / inconclusive (C2).
- **rebaseline_and_verify(...)** — Runs the delete-then-regenerate command,
  counts the regenerated baseline FILES in the baselines directory, and
  verifies the audit reports clean. Returns ``completed`` or ``failed``; never
  raises to the caller (C3).

Import note
-----------
``tooling/scripts/audited_surfaces.py`` is not a package — the directory
carries no ``__init__.py``. We replicate the pattern used by sibling scripts
in this repo (e.g. ``check_audited_surface_drift.py``, see line 37 of that
file): ``sys.path.insert(0, str(TOOLING_SCRIPTS_DIR))`` followed by a plain
``from audited_surfaces import ...``.  The import is done lazily at the
bottom of this file (after the ``sys.path`` mutation) so tests that stub
``audited_surfaces`` can insert their stub BEFORE the module-level import.

Audit-shell contract (DIRECTIVE_031 — verified against in-repo audit.sh)
-------------------------------------------------------------------------
Verified by reading ``scripts/office2/security-monitor/audit.sh`` directly.

Clean run (no drift):
  - exit code 0
  - stdout: ``Security audit YYYY-MM-DD: All clear``  (single line)

Drifted run (one or more baselines changed):
  - exit code 1
  - stdout includes one line per drifted baseline:
      ``[ALERT] <baseline-name> changed since baseline: <diff>``
    (produced by the ``alert()`` shell function via ``tee`` to stdout)

The exit code is the primary signal: 0 → D=∅; 1 → parse ``[ALERT] <name>``
first token from stdout into D.  Entirely unparseable/ambiguous output
(e.g., empty stdout on exit 0/1 with no recognisable markers) → inconclusive.

Command derivation (F3):
  felix-deployer runs ON office2, so the SSH wrapper in the registry's
  ``rebaseline_command`` must be stripped.  The registry stores the operator
  form used from the Mac:
      ssh office2-claude 'rm /data/.../baselines/* && sg docker -c /data/.../scripts/audit.sh'
  We extract the inner single-quoted string and parse it locally.  The
  read-only audit uses only ``sg docker -c /data/.../scripts/audit.sh``
  (baselines present → diff-only, no regeneration).  The full rebaseline
  uses ``rm <baselines>/* && sg docker -c <audit.sh>`` run via ``sh -c``.

Baseline count verification (F2):
  After regeneration we count files in the baselines directory on disk
  (``ls <baselines_dir>``), NOT stdout lines.  The baselines directory is
  injectable for tests via the ``baselines_dir`` parameter.
"""

from __future__ import annotations

import datetime as _dt
import json
import logging
import os
import pathlib
import re
import subprocess
import sys
from collections.abc import Callable, Iterable, Sequence
from typing import Any

_log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Paths — injectable for tests
# ---------------------------------------------------------------------------

DEFAULT_STATE_DIR = pathlib.Path("/data/services/felix-deployer/state")
DEFAULT_TOKEN_PATH = DEFAULT_STATE_DIR / "rebaseline-pending.json"
DEFAULT_OBSERVED_HEAD_PATH = DEFAULT_STATE_DIR / "rebaseline-observed-head.json"
DEFAULT_BASELINES_DIR = pathlib.Path("/data/services/security-monitor/baselines")

# Stale-token alert threshold (seconds).  24 h matches the daily-audit cycle.
MAX_AGE_SECONDS: int = 86_400

# Same-tick clear grace window (seconds).  One 5-min tick plus slack — a token
# younger than this is NOT ``cleared_clean`` on ``D=∅`` (C8 / FR-010 / R7).
GRACE_SECONDS: int = 330

# Episode confirmation window (seconds) — #1164, contract v2 delta C2.  An
# unexpected drift is held (``unexpected_held``, no alert) until the episode
# that first observed it has lasted this long; then it escalates to
# ``unexpected_drift``.  14 min (#1164 F8): the timer is OnUnitActiveSec=5min,
# so ticks land every 5-6 min and the third tick after the first observation
# alerts at about 15-18 min, inside NFR-001's 20 min.  A 900 s window let a
# tick landing at 899 s slip the alert to ~20 min.
CONFIRM_WINDOW_SECONDS: int = 840

# Stamp-pending file (#1164, contract v2 delta "Stamp-pending file").  Resolved
# at CALL time from DEFAULT_STATE_DIR (see ``default_stamp_pending_path``) so a
# redirect of the state dir (tests/deploy/conftest.py) also redirects it.
STAMP_PENDING_FILENAME = "rebaseline-stamp-pending.json"

# ---------------------------------------------------------------------------
# Tooling-scripts path bootstrap so ``audited_surfaces`` resolves
# ---------------------------------------------------------------------------

_HERE = pathlib.Path(__file__).resolve().parent  # felix-deployer/
_REPO_ROOT = _HERE.parents[2]                   # kg-automation/
_TOOLING_SCRIPTS = _REPO_ROOT / "tooling" / "scripts"

if str(_TOOLING_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_TOOLING_SCRIPTS))

# Late import after sys.path bootstrap (same pattern as check_audited_surface_drift.py).
from audited_surfaces import (  # type: ignore[import-not-found]
    load_audited_surfaces,
    load_audited_surfaces_or_error,
    match_surfaces,
)

# ---------------------------------------------------------------------------
# Outcome constants
# ---------------------------------------------------------------------------

OUTCOME_NOT_REQUIRED = "not_required"
OUTCOME_PENDING_SET = "pending_set"
OUTCOME_COMPLETED = "completed"
OUTCOME_CLEARED_CLEAN = "cleared_clean"
OUTCOME_PENDING_CLEAN = "pending_clean"
OUTCOME_UNEXPECTED_DRIFT = "unexpected_drift"
OUTCOME_FAILED = "failed"
OUTCOME_STALE = "stale"
OUTCOME_INCONCLUSIVE = "inconclusive"
OUTCOME_UNEXPECTED_HELD = "unexpected_held"

#: Outcomes that end a rebaseline disposition: they carry ``stamp_targets``
#: and write the stamp-pending file (contract v2 delta C2.6).
FINAL_OUTCOMES = frozenset(
    {OUTCOME_COMPLETED, OUTCOME_CLEARED_CLEAN, OUTCOME_UNEXPECTED_DRIFT, OUTCOME_FAILED}
)

# ---------------------------------------------------------------------------
# Watermark validity classifications (T002 / FR-004 / contract C3)
# ---------------------------------------------------------------------------

WATERMARK_FALLBACK = "fallback"
WATERMARK_VALID = "valid"
WATERMARK_SELF_HEAL = "self_heal"
WATERMARK_TRANSIENT = "transient"

# ---------------------------------------------------------------------------
# T4 — Pending-token store (atomic)
# ---------------------------------------------------------------------------

SCHEMA_VERSION = 1

_TokenDict = dict[str, Any]

# Token v2 fields (#1164).  All optional; ``schema_version`` stays 1.  The
# engine owns every one of them; ``observe`` and ``fold_manifest_baselines``
# preserve them on merge (contract v2 delta C1).
FIELD_EPISODE_SINCE = "episode_since_utc"
FIELD_EPISODE_UNEXPECTED = "episode_unexpected"
FIELD_PINNED_UNEXPECTED = "pinned_unexpected"
FIELD_EPISODE_PROVENANCE = "episode_provenance"
FIELD_AWAITING_STAMP = "awaiting_stamp"
# Set when the open episode escalated to ``unexpected_drift`` (F7, #1164
# post-merge): closing such an episode records no ``held_then_cleared``
# provenance, because it was not held-then-cleared, it alerted.
FIELD_EPISODE_ALERTED = "episode_alerted"
V2_FIELDS = (
    FIELD_EPISODE_SINCE,
    FIELD_EPISODE_UNEXPECTED,
    FIELD_PINNED_UNEXPECTED,
    FIELD_EPISODE_PROVENANCE,
    FIELD_AWAITING_STAMP,
    FIELD_EPISODE_ALERTED,
)


def _carry_v2(existing: _TokenDict | None, new: _TokenDict) -> _TokenDict:
    """Copy every v2 field present on *existing* onto *new* (C1, #1164).

    Values are carried verbatim, malformed or not: ``reconcile`` is the one
    place that interprets them, and a rebuild must never silently drop the
    episode or the awaiting-stamp queue.  ``alerts_emitted`` (including
    set-keyed entries) is carried by every rebuild site already.
    """
    if existing:
        for key in V2_FIELDS:
            if key in existing:
                new[key] = existing[key]
    return new


def read_token(token_path: pathlib.Path | None = None) -> _TokenDict | None:
    """Return the parsed token dict, or ``None`` if absent or unreadable.

    Absent file == nothing pending (data-model.md invariant).
    Malformed JSON is treated as absent (logged at WARNING level) so a
    corrupt token never crashes the tick.
    """
    path = token_path if token_path is not None else DEFAULT_TOKEN_PATH
    if not path.exists():
        return None
    try:
        text = path.read_text(encoding="utf-8")
        return json.loads(text)
    except (OSError, json.JSONDecodeError) as exc:
        _log.warning("rebaseline: could not read token at %s: %s", path, exc)
        return None


def write_token(token: _TokenDict, token_path: pathlib.Path | None = None) -> bool:
    """Atomically write *token* to *token_path* (``.tmp`` + ``os.replace``).

    Creates the parent directory if needed.  On OS failure the error is
    logged and swallowed so the tick continues.  Returns ``True`` when the
    token is durable (callers that must fail closed check it, F8).
    """
    path = token_path if token_path is not None else DEFAULT_TOKEN_PATH
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(token, indent=2, default=str), encoding="utf-8")
        os.replace(tmp, path)
        return True
    except OSError as exc:
        _log.error("rebaseline: failed to write token to %s: %s", path, exc)
        return False


def clear_token(token_path: pathlib.Path | None = None) -> None:
    """Remove the pending token.  No-op if already absent."""
    path = token_path if token_path is not None else DEFAULT_TOKEN_PATH
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        _log.warning("rebaseline: failed to clear token at %s: %s", path, exc)


# ---------------------------------------------------------------------------
# T001 — Observe-head watermark store (atomic)
# ---------------------------------------------------------------------------


def read_observed_head(watermark_path: pathlib.Path | None = None) -> str | None:
    """Return the last-observed head SHA, or ``None`` if absent/unreadable.

    Absent file → ``None`` (first tick after this ships; caller falls back to
    ``pre_pull_head``).  Corrupt JSON / OSError → ``None`` + WARNING log.
    Mirrors :func:`read_token`; never raises (C1 / NFR-001).
    """
    path = watermark_path if watermark_path is not None else DEFAULT_OBSERVED_HEAD_PATH
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        _log.warning("rebaseline: could not read watermark at %s: %s", path, exc)
        return None
    sha = data.get("observed_head_sha") if isinstance(data, dict) else None
    return sha if isinstance(sha, str) and sha else None


def write_observed_head(
    sha: str, watermark_path: pathlib.Path | None = None
) -> None:
    """Atomically persist the observe watermark (``.tmp`` + ``os.replace``).

    Writes ``{schema_version, observed_head_sha, updated_at}``, creating the
    parent directory if needed.  On ``OSError`` the error is logged at ERROR
    and swallowed so the tick continues (C2 / NFR-001/003).  Never raises.
    """
    path = watermark_path if watermark_path is not None else DEFAULT_OBSERVED_HEAD_PATH
    payload = {
        "schema_version": SCHEMA_VERSION,
        "observed_head_sha": sha,
        "updated_at": _utc_now_iso(),
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        os.replace(tmp, path)
    except OSError as exc:
        _log.error("rebaseline: failed to write watermark to %s: %s", path, exc)


# ---------------------------------------------------------------------------
# T5 — Observe
# ---------------------------------------------------------------------------

RunnerFn = Callable[[list[str]], subprocess.CompletedProcess[str]]


def _default_git_runner(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(_REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )


def _utc_now_iso() -> str:
    return _dt.datetime.now(tz=_dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def observe(
    pre_pull_head: str,
    post_pull_head: str,
    *,
    token_path: pathlib.Path | None = None,
    git_runner: RunnerFn | None = None,
    registry: dict | None = None,
) -> dict[str, Any]:
    """Observe a pull range and update the pending token if needed (C1).

    Args:
        pre_pull_head: HEAD SHA before ``git pull``.
        post_pull_head: HEAD SHA after ``git pull``.
        token_path: override the default token path (tests).
        git_runner: injectable git subprocess runner (tests).
        registry: injectable audited-surfaces registry (tests/CI).

    Returns a dict with at least ``{"outcome": <str>}``.  On ``pending_set``
    the dict also contains ``surface_ids`` and ``matched_files``.
    """
    if pre_pull_head == post_pull_head:
        _log.debug("rebaseline.observe: heads equal — not_required")
        return {"outcome": OUTCOME_NOT_REQUIRED}

    runner = git_runner if git_runner is not None else _default_git_runner
    if registry is not None:
        reg = registry
    else:
        # NON-exiting read only — a malformed/missing registry must never
        # ``sys.exit`` inside the deployer tick (Codex HIGH-3 / NFR-001).
        reg, reason = load_audited_surfaces_or_error()
        if reg is None:
            _log.warning(
                "rebaseline.observe: registry unreadable (%s) — not_required",
                reason,
            )
            return {"outcome": OUTCOME_NOT_REQUIRED}

    # Compute changed paths for the pulled range.
    diff_range = f"{pre_pull_head}..{post_pull_head}"
    proc = runner(["diff", "--name-only", diff_range])
    if proc.returncode != 0:
        _log.warning(
            "rebaseline.observe: git diff failed (rc=%d): %s",
            proc.returncode,
            (proc.stderr or "")[:200],
        )
        # Treat as not_required — can't determine changes; next tick retries.
        return {"outcome": OUTCOME_NOT_REQUIRED}

    changed = [line for line in proc.stdout.splitlines() if line.strip()]
    matched = match_surfaces(changed, reg)

    if not matched:
        _log.debug("rebaseline.observe: no audited-surface match — not_required")
        return {"outcome": OUTCOME_NOT_REQUIRED}

    # Union surface_ids and expected_baselines across all matched surfaces.
    new_surface_ids: set[str] = {s["id"] for s in matched}
    new_expected: set[str] = set()
    new_matched_files: set[str] = set()
    for s in matched:
        new_expected.update(s.get("affected_baselines", []))
        new_matched_files.update(s.get("matched_files", []))

    now_iso = _utc_now_iso()

    existing = read_token(token_path)
    if existing is not None:
        # Merge: union ids + baselines, keep earliest pending_since_utc,
        # refresh matched_files (replace with latest union).
        merged_surface_ids = sorted(
            new_surface_ids | set(existing.get("surface_ids", []))
        )
        merged_expected = sorted(
            new_expected | set(existing.get("expected_baselines", []))
        )
        merged_matched = sorted(
            new_matched_files | set(existing.get("matched_files", []))
        )
        pending_since = existing.get("pending_since_utc") or now_iso
        observed_head = post_pull_head
        alerts_emitted: list[str] = existing.get("alerts_emitted", [])
        last_check_utc = existing.get("last_check_utc", None)
        # Fields set by fold_manifest_baselines (#1072) must survive a later
        # observe merge: last_fold_utc keeps the grace window fresh for newly
        # folded expectations, manifest_names keeps the contributors.
        carried = {k: existing[k] for k in ("last_fold_utc", "folded_at_utc", "manifest_names")
                   if k in existing}
    else:
        merged_surface_ids = sorted(new_surface_ids)
        merged_expected = sorted(new_expected)
        merged_matched = sorted(new_matched_files)
        pending_since = now_iso
        observed_head = post_pull_head
        alerts_emitted = []
        last_check_utc = None
        carried = {}

    token: _TokenDict = {
        "schema_version": SCHEMA_VERSION,
        "pending_since_utc": pending_since,
        "observed_head_sha": observed_head,
        "surface_ids": merged_surface_ids,
        "expected_baselines": merged_expected,
        "matched_files": merged_matched,
        "last_check_utc": last_check_utc,
        "alerts_emitted": alerts_emitted,
        **carried,
    }
    # #1164 C1: an audited pull mid-hold must not erase the episode, the pins
    # or the awaiting-stamp queue.
    _carry_v2(existing, token)
    write_token(token, token_path)

    _log.info(
        "rebaseline.observe: pending_set surfaces=%s",
        merged_surface_ids,
    )
    return {
        "outcome": OUTCOME_PENDING_SET,
        "surface_ids": merged_surface_ids,
        "matched_files": merged_matched,
    }


# ---------------------------------------------------------------------------
# T002 — Watermark validity classification + range-base selection
# ---------------------------------------------------------------------------


def classify_watermark(
    watermark: str | None,
    post_pull_head: str,
    *,
    git_runner: RunnerFn | None = None,
) -> tuple[str, str | None]:
    """Classify the observe watermark and pick the range base (FR-004 / C3).

    Pure function of the injected git runner's results so tests can drive
    every branch.  Returns ``(classification, range_base)``:

    - ``watermark`` is ``None`` → ``(WATERMARK_FALLBACK, None)`` — the caller
      uses ``pre_pull_head`` as the base (legacy first-run behavior).
    - ``git cat-file -e "<W>^{commit}"`` non-zero **or**
      ``git merge-base --is-ancestor <W> <post>`` non-zero →
      ``(WATERMARK_SELF_HEAL, post_pull_head)`` — the watermark can never
      yield a valid range; self-heal to ``post`` (empty range → not_required),
      caller advances the watermark.
    - both deterministic checks succeed → ``(WATERMARK_VALID, watermark)`` —
      use ``W`` as the base.
    - any OTHER git error (runner raises / a check errors for an unexpected
      reason such as an index lock) → ``(WATERMARK_TRANSIENT, None)`` — the
      caller leaves the watermark UNCHANGED and skips the advance this tick.
      Never advance past an unverified range (Codex HIGH-1).
    """
    if watermark is None:
        return (WATERMARK_FALLBACK, None)

    runner = git_runner if git_runner is not None else _default_git_runner

    try:
        exists = runner(["cat-file", "-e", f"{watermark}^{{commit}}"])
    except Exception as exc:  # noqa: BLE001 - transient runner failure
        _log.warning(
            "rebaseline.classify_watermark: cat-file runner raised: %s", exc
        )
        return (WATERMARK_TRANSIENT, None)

    if exists.returncode != 0:
        # The watermark commit is unknown to this repo → provably invalid.
        _log.warning(
            "rebaseline.classify_watermark: watermark %s not a known commit "
            "(rc=%d) → self_heal",
            watermark,
            exists.returncode,
        )
        return (WATERMARK_SELF_HEAL, post_pull_head)

    try:
        is_ancestor = runner(
            ["merge-base", "--is-ancestor", watermark, post_pull_head]
        )
    except Exception as exc:  # noqa: BLE001 - transient runner failure
        _log.warning(
            "rebaseline.classify_watermark: merge-base runner raised: %s", exc
        )
        return (WATERMARK_TRANSIENT, None)

    # git merge-base --is-ancestor: 0 = ancestor, 1 = not an ancestor,
    # other = error (transient).
    if is_ancestor.returncode == 0:
        return (WATERMARK_VALID, watermark)
    if is_ancestor.returncode == 1:
        _log.warning(
            "rebaseline.classify_watermark: watermark %s not an ancestor of "
            "%s → self_heal",
            watermark,
            post_pull_head,
        )
        return (WATERMARK_SELF_HEAL, post_pull_head)

    _log.warning(
        "rebaseline.classify_watermark: merge-base returned rc=%d → transient",
        is_ancestor.returncode,
    )
    return (WATERMARK_TRANSIENT, None)


# ---------------------------------------------------------------------------
# T006 — Fold manifest-declared baselines into the token
# ---------------------------------------------------------------------------


def fold_manifest_baselines(
    declared: set[str] | list[str],
    *,
    observed_head_sha: str,
    manifest_names: list[str] | None = None,
    token_path: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Enter manifest-declared baselines into the pending token (C5 / FR-005/006).

    Args:
        declared: baseline filenames declared by manifests applied this tick.
        observed_head_sha: the tick's ``post_pull_head`` — carried onto a
            scratch-created token so it has observe-like fields.
        manifest_names: applied manifest names, recorded for outcome
            correlation.
        token_path: injectable token path (tests).

    Behavior:
    - ``declared`` empty → no-op, returns ``{"outcome": not_required}``
      (legacy manifests, FR-009).
    - a token already exists → union ``declared`` into ``expected_baselines``,
      persist, return ``{"outcome": "merged", ...}``.
    - no token exists → create a synthetic ``manifest-declared`` token, persist,
      return ``{"outcome": "created", ...}``.

    Never raises; never runs an audit (pure token mutation).
    """
    declared_set = {b for b in (declared or []) if b}
    names = list(manifest_names or [])
    if not declared_set:
        return {"outcome": OUTCOME_NOT_REQUIRED}

    now_iso = _utc_now_iso()
    existing = read_token(token_path)

    if existing is not None:
        merged_expected = sorted(
            declared_set | set(existing.get("expected_baselines", []))
        )
        token = dict(existing)
        token["expected_baselines"] = merged_expected
        # #1072: only expectations this fold ADDS get fresh time. Re-folding a
        # baseline already expected refreshes nothing, so freshness can be
        # extended at most once per distinct baseline (post-merge Codex HIGH).
        # last_fold_utc drives the same-tick clear grace (_within_grace);
        # folded_at_utc gives each new expectation its own audit-suppression
        # window (expected_drift.py, Codex MEDIUM). Stale alerting keeps
        # measuring from pending_since_utc.
        new = declared_set - set(existing.get("expected_baselines", []))
        if new:
            token["last_fold_utc"] = now_iso
            prior = existing.get("folded_at_utc")
            folded = dict(prior) if isinstance(prior, dict) else {}
            folded.update({b: now_iso for b in new})
            token["folded_at_utc"] = folded
        prior_names = existing.get("manifest_names")
        prior_names = [x for x in prior_names if isinstance(x, str)] if isinstance(prior_names, list) else []
        token["manifest_names"] = sorted(set(prior_names) | set(names))
        write_token(token, token_path)
        _log.info(
            "rebaseline.fold_manifest_baselines: merged declared=%s manifests=%s",
            sorted(declared_set),
            names,
        )
        return {
            "outcome": "merged",
            "expected_baselines": merged_expected,
            "manifest_names": names,
        }

    token = {
        "schema_version": SCHEMA_VERSION,
        "pending_since_utc": now_iso,
        "observed_head_sha": observed_head_sha,
        "surface_ids": ["manifest-declared"],
        "expected_baselines": sorted(declared_set),
        "matched_files": [],
        "last_check_utc": None,
        "alerts_emitted": [],
        "manifest_names": names,
    }
    write_token(token, token_path)
    _log.info(
        "rebaseline.fold_manifest_baselines: created declared=%s manifests=%s",
        sorted(declared_set),
        names,
    )
    return {
        "outcome": "created",
        "expected_baselines": sorted(declared_set),
        "manifest_names": names,
    }


# ---------------------------------------------------------------------------
# Command derivation helpers
# ---------------------------------------------------------------------------

# Regex to extract the inner command from: ssh <host> '<inner>'
_SSH_INNER_RE = re.compile(r"""^ssh\s+\S+\s+'(.+)'$""", re.DOTALL)


def _strip_ssh_wrapper(cmd_str: str) -> str:
    """Extract the inner command from an ``ssh <host> '<inner>'`` wrapper.

    If the string does not match the ssh pattern it is returned unchanged
    (already a local command).

    Example::
        "ssh office2-claude 'rm .../baselines/* && sg docker -c .../audit.sh'"
        →  "rm .../baselines/* && sg docker -c .../audit.sh"
    """
    m = _SSH_INNER_RE.match(cmd_str.strip())
    if m:
        return m.group(1)
    return cmd_str


def _parse_local_commands(rebaseline_command: str) -> tuple[str, str, str]:
    """Parse the registry ``rebaseline_command`` into local path components.

    The canonical operator command (after SSH-wrapper stripping) is:
        rm /data/.../baselines/* && sg docker -c /data/.../scripts/audit.sh

    Returns:
        (baselines_glob, audit_script_path, sg_docker_prefix) where:
        - baselines_glob:      ``/data/.../baselines/*``  (the rm target)
        - audit_script_path:   ``/data/.../scripts/audit.sh``
        - sg_docker_prefix:    ``sg docker -c``  (the wrapper command)

    On parse failure returns ("", "", "") and the caller falls back to a safe
    no-op.
    """
    inner = _strip_ssh_wrapper(rebaseline_command)
    # Split on && to get [rm_part, sg_part]
    if "&&" not in inner:
        return ("", "", "")
    rm_part, _, sg_part = inner.partition("&&")
    rm_part = rm_part.strip()
    sg_part = sg_part.strip()

    # Extract baselines glob from: rm /data/.../baselines/*
    rm_tokens = rm_part.split()
    if len(rm_tokens) < 2 or rm_tokens[0] != "rm":
        return ("", "", "")
    baselines_glob = rm_tokens[-1]  # e.g. /data/services/security-monitor/baselines/*

    # Extract audit.sh path from: sg docker -c /data/.../scripts/audit.sh
    # Pattern: sg <group> -c <script>
    sg_tokens = sg_part.split()
    if len(sg_tokens) < 4 or sg_tokens[0] != "sg" or sg_tokens[2] != "-c":
        return ("", "", "")
    audit_script = sg_tokens[3]
    sg_prefix = " ".join(sg_tokens[:3])  # "sg docker -c"

    return (baselines_glob, audit_script, sg_prefix)


def _build_readonly_audit_cmd(rebaseline_command: str) -> list[str]:
    """Derive the read-only local audit command from the registry ``rebaseline_command``.

    The registry stores the operator (Mac-side) form:
        ssh office2-claude 'rm .../baselines/* && sg docker -c .../audit.sh'

    felix-deployer runs ON office2, so we strip the SSH wrapper and use only
    the ``sg docker -c <audit.sh>`` portion (baselines already present → diff-only).

    Returns an argv list suitable for ``subprocess.run``.  Falls back to
    ``["true"]`` (produces no output → inconclusive) on parse failure.
    """
    _, audit_script, sg_prefix = _parse_local_commands(rebaseline_command)
    if not audit_script:
        _log.warning(
            "rebaseline: could not parse read-only audit cmd from: %r",
            rebaseline_command,
        )
        return ["true"]
    # Build: ["sg", "docker", "-c", "/data/.../scripts/audit.sh"]
    prefix_tokens = sg_prefix.split()
    return prefix_tokens + [audit_script]


def _build_rebaseline_cmd(rebaseline_command: str) -> list[str]:
    """Convert the registry's ``rebaseline_command`` to a local argv list.

    Strips the SSH wrapper and runs the inner command (``rm ... && sg ...``)
    via ``sh -c`` so the shell handles glob expansion and ``&&`` chaining.

    Falls back to ``["true"]`` on empty/unparseable input.
    """
    inner = _strip_ssh_wrapper(rebaseline_command)
    if inner.strip():
        return ["sh", "-c", inner]
    _log.warning("rebaseline: rebaseline_command is empty or unparseable in registry")
    return ["true"]


# ---------------------------------------------------------------------------
# Audit output parser
# ---------------------------------------------------------------------------

def _parse_drifted_baselines(
    audit_stdout: str, returncode: int
) -> set[str] | None:
    """Extract the set of drifted baseline names from real audit.sh output.

    Real contract (verified from scripts/office2/security-monitor/audit.sh):

    Clean run:
      - exit code 0
      - stdout: ``Security audit YYYY-MM-DD: All clear``

    Drifted run:
      - exit code 1
      - stdout includes per-baseline lines:
          ``[ALERT] <baseline-name> changed since baseline: <diff>``
        (emitted by the shell ``alert()`` function via ``tee`` to stdout)

    The exit code is the primary signal:
      - returncode == 0 → D = ∅ (empty set, audit clean)
      - returncode == 1 → parse ``[ALERT] <name>`` lines from stdout to build D
      - other returncode → inconclusive (command failure, not an audit verdict)

    Fallback for inconclusive:
      - returncode 0 but stdout is entirely blank → inconclusive
      - returncode 1 but stdout has no ``[ALERT]`` lines and no ``All clear``
        marker → inconclusive (unexpected output format)

    Returns:
        A (possibly empty) ``set[str]`` of drifted baseline filenames, or
        ``None`` if the output is inconclusive.  An empty set means clean.
    """
    stdout = audit_stdout or ""

    if returncode == 0:
        # Clean path: stdout should contain "All clear".  Accept even if it
        # doesn't (e.g. verbose prefix lines) as long as we have a zero exit.
        # Treat completely empty stdout on exit 0 as inconclusive.
        if not stdout.strip():
            return None
        return set()  # D = ∅

    if returncode == 1:
        # Drift path: parse [ALERT] lines.
        drifted: set[str] = set()
        for raw_line in stdout.splitlines():
            line = raw_line.strip()
            if line.startswith("[ALERT]"):
                # Format: [ALERT] <name> changed since baseline: <diff>
                # Extract the first token after "[ALERT]"
                rest = line[len("[ALERT]"):].strip()
                name = rest.split()[0] if rest.split() else ""
                if name:
                    drifted.add(name)
        if not drifted:
            # exit 1 but no parseable [ALERT] lines → inconclusive
            _log.warning(
                "rebaseline: exit 1 but no [ALERT] lines found in audit output"
            )
            return None
        return drifted

    # Non-0/1 exit code → command-level failure, not an audit verdict.
    _log.warning(
        "rebaseline: unexpected audit exit code %d; treating as inconclusive",
        returncode,
    )
    return None


# ---------------------------------------------------------------------------
# Baseline file counter
# ---------------------------------------------------------------------------

def _count_baseline_files(
    baselines_dir: pathlib.Path | None,
) -> int:
    """Count the number of files in the baselines directory on disk.

    This is used after regeneration to verify that the expected number of
    baseline files were created.  We count files (not directories or symlinks)
    to match the ``ls <dir> | wc -l`` behaviour described in the runbook.

    Returns 0 if the directory does not exist or cannot be read.
    """
    d = baselines_dir if baselines_dir is not None else DEFAULT_BASELINES_DIR
    try:
        return sum(1 for p in d.iterdir() if p.is_file())
    except OSError as exc:
        _log.warning(
            "rebaseline: could not list baselines dir %s: %s", d, exc
        )
        return 0


# ---------------------------------------------------------------------------
# T6 — Reconcile (classification core)
# ---------------------------------------------------------------------------

AuditRunnerFn = Callable[[list[str]], subprocess.CompletedProcess[str]]


def _default_audit_runner(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    """Run the audit command locally (no SSH — office2-local context)."""
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        check=False,
    )


def reconcile(
    *,
    token_path: pathlib.Path | None = None,
    audit_runner: AuditRunnerFn | None = None,
    registry: dict | None = None,
    max_age_seconds: int = MAX_AGE_SECONDS,
    baselines_dir: pathlib.Path | None = None,
    grace_seconds: int = GRACE_SECONDS,
    applied_record_paths: Sequence[str] = (),
    stamp_pending_path: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Classify pending drift and act (C2, amended by the v2 delta, #1164).

    If no pending token exists, returns ``{"outcome": "not_required"}``.

    Args:
        token_path: injectable token path (tests).
        audit_runner: injectable audit subprocess runner (tests).
        registry: injectable audited-surfaces registry (tests).
        max_age_seconds: threshold for stale-token alert.
        baselines_dir: injectable baselines directory for file-count (tests).
        grace_seconds: same-tick clear grace window (C8 / FR-010).  A token
            whose age is within this window is NOT ``cleared_clean`` on
            ``D=∅`` — reconcile returns ``pending_clean`` and leaves the token.
        applied_record_paths: applied-record paths written on this tick.
            Queued in the token's ``awaiting_stamp`` on a non-final outcome;
            returned in ``stamp_targets`` (and merged into the stamp-pending
            file) on a final one.  Defaults to none, so a caller that passes
            nothing (v1 ``_tick``) keeps working.
        stamp_pending_path: injectable stamp-pending file (tests); defaults to
            ``DEFAULT_STATE_DIR / STAMP_PENDING_FILENAME`` at call time.

    Episode window (v2 delta C2): ``E_eff = expected − pinned_unexpected``,
    ``U = D − E_eff``.  A non-empty ``U`` opens (or extends) an episode whose
    start never moves; inside ``CONFIRM_WINDOW_SECONDS`` the outcome is
    ``unexpected_held`` (no alert, no reset), at or after it
    ``unexpected_drift``.  An empty ``U`` from a CONCLUSIVE audit closes the
    episode (keeping ``episode_provenance``) and v1 classification proceeds
    against ``E_eff``.  An inconclusive audit leaves the episode untouched but
    fails closed: an episode already past the window returns
    ``unexpected_drift`` for ``episode_unexpected``.

    Alert key (C5): ``unexpected_drift`` results carry
    ``alert_key = "unexpected_drift:" + ",".join(sorted(unexpected))``.  Keys
    are scoped to the token and are never cleared when an episode closes, so a
    set alerts once per token and a different set alerts once more.  A bare
    legacy ``unexpected_drift`` entry in ``alerts_emitted`` (v1 token) is not
    a set key and is ignored by this scheme: at worst one repeat alert per
    in-flight token at upgrade.

    Every result carries ``stamp_targets`` (``[]`` on non-final outcomes).
    Final outcomes also carry ``annotation`` (the ``rebaseline:`` block) and
    ``annotation_extra`` (``{held_then_cleared, held_since_utc}`` when a held
    episode preceded a non-``unexpected_drift`` final outcome, else ``{}``).

    Returns a dict with at least ``{"outcome": <str>}``.  On
    ``completed`` the dict carries ``rebaselined_at_utc`` and
    ``baseline_count``.  On ``failed`` it carries ``error_summary``.
    """
    token = read_token(token_path)
    if token is None:
        return {"outcome": OUTCOME_NOT_REQUIRED}
    if not isinstance(token, dict):
        _log.warning("rebaseline.reconcile: token is not a mapping — inconclusive")
        return {"outcome": OUTCOME_INCONCLUSIVE, "stamp_targets": []}

    ctx = _ReconcileCtx(
        token_path=token_path,
        stamp_pending_path=stamp_pending_path,
        paths=_valid_str_list(list(applied_record_paths or ()), "applied_record_paths") or [],
        max_age_seconds=max_age_seconds,
    )

    if registry is not None:
        reg = registry
    else:
        # NON-exiting read only — a malformed/missing registry must never
        # ``sys.exit`` inside the deployer tick (Codex HIGH-3 / NFR-001).  A
        # pending token exists but we cannot classify drift this tick, so we
        # degrade to ``inconclusive`` (token left intact, next tick retries),
        # which still fails closed on an expired episode (v2 delta C2.1).
        reg, reason = load_audited_surfaces_or_error()
        if reg is None:
            _log.warning(
                "rebaseline.reconcile: registry unreadable (%s) — inconclusive",
                reason,
            )
            token = dict(token)
            ctx.now_iso = _utc_now_iso()
            token["last_check_utc"] = ctx.now_iso
            return _inconclusive(token, ctx)
    runner = audit_runner if audit_runner is not None else _default_audit_runner

    # Build the read-only audit command (local, no SSH wrapper).
    audit_cmd_str = reg.get("rebaseline_command", "")
    audit_cmd = _build_readonly_audit_cmd(audit_cmd_str)

    token = dict(token)
    if ctx.paths:
        # F2 (#1164 post-merge): this tick's records are durable in
        # ``awaiting_stamp`` BEFORE the audit runs, so an audit that crashes
        # or hangs the process can never lose them.
        _queue_awaiting(token, ctx.paths)
        write_token(token, token_path)

    # G1b (#1164): the window anchor uses the clock reading taken BEFORE the
    # audit.  The audit's push filter decided freshness when it started, so an
    # audit that begins fresh and returns past the deadline must not open a
    # second window.
    ctx.audit_start_iso = _utc_now_iso()
    try:
        proc = runner(audit_cmd)
    except Exception as exc:  # noqa: BLE001 - a runner failure is no verdict
        _log.warning("rebaseline.reconcile: audit runner raised %s: %s — inconclusive",
                     type(exc).__name__, exc)
        proc = None
    now_iso = _utc_now_iso()
    ctx.now_iso = now_iso

    # Update last_check_utc regardless of audit outcome.
    token["last_check_utc"] = now_iso
    if proc is None:
        return _inconclusive(token, ctx)

    # Parse the audit output using exit code as primary signal.
    drifted: set[str] | None = _parse_drifted_baselines(
        proc.stdout or "", proc.returncode
    )

    if drifted is None:
        _log.warning(
            "rebaseline.reconcile: inconclusive audit output (rc=%d)",
            proc.returncode,
        )
        return _inconclusive(token, ctx)

    expected: set[str] = set(_valid_str_list(token.get("expected_baselines", []),
                                             "expected_baselines") or [])
    pinned = _read_pins(token)
    # FR-009: a baseline once held on this token is never "expected" again,
    # whatever a later fold or observe adds.  Unreadable pins (F6): no drift
    # can be trusted as expected, so every drifted baseline is unexpected.
    expected_eff = expected - pinned if pinned is not None else set()
    unexpected = drifted - expected_eff

    if unexpected:
        return _unexpected(token, ctx, drifted, expected_eff, unexpected)

    # U = ∅ from a conclusive audit → close any open episode (v2 delta C2.5).
    _close_episode(token)

    if drifted == set():
        # D = ∅.  Same-tick clear grace rule (C8 / FR-010 / Codex HIGH-2):
        # a token created/folded within one tick may describe a deploy whose
        # audited effect materializes AFTER this same-tick audit — clearing it
        # now would delete the only memory of the pending rebaseline.  Defer.
        if _within_grace(token, now_iso, grace_seconds):
            _queue_awaiting(token, ctx.paths)
            write_token(token, token_path)
            _log.info(
                "rebaseline.reconcile: pending_clean (D=∅, token within grace)"
            )
            # A fold can extend grace past pending_since_utc, so a token can now
            # sit here while old; staleness is still measured and alerted (#1072).
            result: dict[str, Any] = {"outcome": OUTCOME_PENDING_CLEAN, "stamp_targets": []}
            result.update(_maybe_stale(token, token_path, now_iso, max_age_seconds))
            return result
        # Token older than the grace window → cleared_clean: delete token.
        _log.info("rebaseline.reconcile: cleared_clean (D=∅)")
        result = {"outcome": OUTCOME_CLEARED_CLEAN}
        _finalize(result, token, ctx, delete_token=True)
        return result

    # D ⊆ E_eff, D ≠ ∅ → trigger rebaseline.  The token (episode closed,
    # this tick's records queued) is persisted first so a crash inside the
    # rebaseline loses neither the provenance nor the targets.
    _queue_awaiting(token, ctx.paths)
    write_token(token, token_path)
    _log.info(
        "rebaseline.reconcile: expected drift D=%s E=%s → rebaseline",
        sorted(drifted),
        sorted(expected_eff),
    )
    return rebaseline_and_verify(
        token=token,
        drifted=drifted,
        token_path=token_path,
        audit_runner=audit_runner,
        registry=reg,
        baselines_dir=baselines_dir,
        stamp_pending_path=stamp_pending_path,
    )


class _ReconcileCtx:
    """Per-call inputs threaded through the reconcile helpers."""

    def __init__(
        self,
        *,
        token_path: pathlib.Path | None,
        stamp_pending_path: pathlib.Path | None,
        paths: list[str],
        max_age_seconds: int,
    ) -> None:
        self.token_path = token_path
        self.stamp_pending_path = stamp_pending_path
        self.paths = paths
        self.max_age_seconds = max_age_seconds
        self.now_iso = ""
        self.audit_start_iso = ""


def _valid_str_list(value: Any, field: str) -> list[str] | None:
    """Return *value* if it is a list of non-empty strings, else ``None`` (logged).

    Malformed v2 fields are treated as absent (NFR-002); never raises.
    """
    if isinstance(value, list) and all(isinstance(v, str) and v for v in value):
        return list(value)
    _log.warning("rebaseline: malformed %s=%r — treated as absent", field, value)
    return None


def _read_pins(token: _TokenDict) -> set[str] | None:
    """``pinned_unexpected`` as a set; absent → empty; malformed → ``None`` (F6)."""
    raw = token.get(FIELD_PINNED_UNEXPECTED)
    if raw is None:
        return set()
    valid = _valid_str_list(raw, FIELD_PINNED_UNEXPECTED)
    return set(valid) if valid is not None else None


def _dedupe(items: Iterable[str]) -> list[str]:
    """Order-preserving de-duplication."""
    return list(dict.fromkeys(items))


def _parse_utc(value: Any) -> _dt.datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = _dt.datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed


def _open_episode(token: _TokenDict) -> tuple[str, list[str]] | None:
    """Return ``(episode_since_utc, episode_unexpected)`` of a VALID open
    episode, else ``None``.  Malformed or partial fields → ``None``, which
    opens a fresh episode at ``now`` (contract: bounds NFR-001)."""
    since = token.get(FIELD_EPISODE_SINCE)
    if since is None and FIELD_EPISODE_UNEXPECTED not in token:
        return None
    members = token.get(FIELD_EPISODE_UNEXPECTED)
    if _parse_utc(since) is None or not (
        isinstance(members, list) and members and all(isinstance(m, str) and m for m in members)
    ):
        _log.warning(
            "rebaseline: malformed episode (%s=%r, %s=%r) — treated as no episode",
            FIELD_EPISODE_SINCE, since, FIELD_EPISODE_UNEXPECTED, members,
        )
        return None
    return since, list(members)


def _episode_elapsed(since_iso: str, now_iso: str) -> float:
    """Seconds from episode start to now.  A clock that ran backwards gives a
    negative value, which reads as "inside the window" and never moves t0."""
    since = _parse_utc(since_iso)
    now = _parse_utc(now_iso)
    if since is None or now is None:  # pragma: no cover - validated upstream
        return 0.0
    return (now - since).total_seconds()


def _alert_key(unexpected: Iterable[str]) -> str:
    return "unexpected_drift:" + ",".join(sorted(unexpected))


def _queue_awaiting(token: _TokenDict, paths: list[str]) -> None:
    """Append *paths* to ``awaiting_stamp`` (de-duplicated, order kept)."""
    prior = token.get(FIELD_AWAITING_STAMP)
    queued = _valid_str_list(prior, FIELD_AWAITING_STAMP) if prior is not None else []
    merged = _dedupe([*(queued or []), *paths])
    if merged or FIELD_AWAITING_STAMP in token:
        token[FIELD_AWAITING_STAMP] = merged


def _close_episode(token: _TokenDict) -> None:
    """Close an open episode, recording its provenance (v2 delta C2.5)."""
    episode = _open_episode(token)
    alerted = token.pop(FIELD_EPISODE_ALERTED, None) is True
    if episode is not None and alerted:
        _log.info("rebaseline.reconcile: alerted episode since %s closed (no provenance)",
                  episode[0])
    elif episode is not None:
        since, members = episode
        token[FIELD_EPISODE_PROVENANCE] = {
            "held_since_utc": since,
            "held_unexpected": sorted(members),
        }
        _log.info("rebaseline.reconcile: episode since %s closed (held %s)", since, members)
    token.pop(FIELD_EPISODE_SINCE, None)
    token.pop(FIELD_EPISODE_UNEXPECTED, None)


def _episode_start(token: _TokenDict, now_iso: str) -> str:
    """Start of a NEW episode (G1, #1164): one shared deadline.

    *now_iso* is the reconcile clock read BEFORE the audit ran (G1b), never
    after it: that is when the audit's push filter judged freshness.

    While the token is still fresh (``0 <= now - pending_since_utc <
    CONFIRM_WINDOW_SECONDS``) the audit's pre-episode push blanket
    (``expected_drift.py``) already covers drift since ``pending_since_utc``,
    so the episode starts there too: both end at ``pending_since + W`` and
    the alert lands by then.  A stale, malformed, naive or future
    ``pending_since_utc`` gives a full window from *now*.
    """
    pending = token.get("pending_since_utc")
    if _parse_utc(pending) is None or _parse_utc(now_iso) is None:
        return now_iso
    elapsed = _episode_elapsed(pending, now_iso)
    if 0 <= elapsed < CONFIRM_WINDOW_SECONDS:
        return pending
    return now_iso


def _clamp_future(since: str, now_iso: str) -> str:
    """Clamp an episode start more than one window in the future to *now*.

    Such a start would hold the drift indefinitely.  Clamping only ever moves
    t0 EARLIER, so it can never delay the alert (security invariant, NFR-001).
    Used by the conclusive and the inconclusive path alike (F8).
    """
    if _episode_elapsed(since, now_iso) < -CONFIRM_WINDOW_SECONDS:
        _log.warning("rebaseline.reconcile: episode start %s is in the future — "
                     "clamped to %s", since, now_iso)
        return now_iso
    return since


def _mark_alerted(token: _TokenDict) -> None:
    """The open episode escalated (F7): drop provenance, mark the episode."""
    token.pop(FIELD_EPISODE_PROVENANCE, None)
    token[FIELD_EPISODE_ALERTED] = True


def _unexpected(
    token: _TokenDict,
    ctx: _ReconcileCtx,
    drifted: set[str],
    expected_eff: set[str],
    unexpected: set[str],
) -> dict[str, Any]:
    """``U ≠ ∅``: open or extend the episode, then hold or escalate (C2.2-4)."""
    episode = _open_episode(token)
    if episode is None:
        since, members = _episode_start(token, ctx.audit_start_iso or ctx.now_iso), sorted(unexpected)
    else:
        since, members = _clamp_future(episode[0], ctx.now_iso), sorted(set(episode[1]) | unexpected)
    pinned = _read_pins(token)
    token[FIELD_EPISODE_SINCE] = since
    token[FIELD_EPISODE_UNEXPECTED] = members
    if pinned is not None:
        token[FIELD_PINNED_UNEXPECTED] = sorted(pinned | unexpected)
    # else (F6): a malformed pinned_unexpected is preserved verbatim for the
    # operator; reconcile already treats every drifted baseline as unexpected.

    result: dict[str, Any] = {
        "drifted": sorted(drifted),
        "expected": sorted(expected_eff),
        "unexpected": sorted(unexpected),
        "episode_since_utc": since,
        "episode_unexpected": members,
    }
    if _episode_elapsed(since, ctx.now_iso) < CONFIRM_WINDOW_SECONDS:
        _queue_awaiting(token, ctx.paths)
        if write_token(token, ctx.token_path):
            _log.warning(
                "rebaseline.reconcile: unexpected_held U=%s since %s",
                sorted(unexpected), since,
            )
            result = {"outcome": OUTCOME_UNEXPECTED_HELD, **result, "stamp_targets": []}
            result.update(_maybe_stale(token, ctx.token_path, ctx.now_iso, ctx.max_age_seconds))
            return result
        # F8 (#1164 post-merge): the episode is not durable, so every tick
        # would reopen it at now and hold forever.  Fail closed: alert.
        _log.error("rebaseline.reconcile: episode could not be persisted — fail closed: "
                   "unexpected_drift U=%s", sorted(unexpected))
        result["token_write_failed"] = True

    _log.warning(
        "rebaseline.reconcile: unexpected_drift D=%s E=%s U=%s (episode since %s)",
        sorted(drifted), sorted(expected_eff), sorted(unexpected), since,
    )
    result = {"outcome": OUTCOME_UNEXPECTED_DRIFT, **result, "alert_key": _alert_key(unexpected)}
    _mark_alerted(token)
    _finalize(result, token, ctx, delete_token=False)
    result.update(_maybe_stale(token, ctx.token_path, ctx.now_iso, ctx.max_age_seconds))
    return result


def _inconclusive(token: _TokenDict, ctx: _ReconcileCtx) -> dict[str, Any]:
    """Inconclusive audit: queue, leave the episode, fail closed (C2.1, rev 3)."""
    episode = _open_episode(token)
    if episode is not None:
        clamped = _clamp_future(episode[0], ctx.now_iso)
        if clamped != episode[0]:
            token[FIELD_EPISODE_SINCE] = clamped
            episode = (clamped, episode[1])
    if episode is not None and _episode_elapsed(episode[0], ctx.now_iso) >= CONFIRM_WINDOW_SECONDS:
        since, members = episode
        expected = set(_valid_str_list(token.get("expected_baselines", []),
                                       "expected_baselines") or [])
        pinned = _read_pins(token)
        if pinned is None:
            pinned = expected  # unreadable pins: nothing reported as expected
        _log.warning(
            "rebaseline.reconcile: inconclusive audit with episode since %s past the "
            "window — fail closed: unexpected_drift %s",
            since, members,
        )
        result: dict[str, Any] = {
            "outcome": OUTCOME_UNEXPECTED_DRIFT,
            "drifted": [],
            "expected": sorted(expected - pinned),
            "unexpected": sorted(members),
            "episode_since_utc": since,
            "episode_unexpected": sorted(members),
            "inconclusive_audit": True,
            "alert_key": _alert_key(members),
        }
        _mark_alerted(token)
        _finalize(result, token, ctx, delete_token=False)
        result.update(_maybe_stale(token, ctx.token_path, ctx.now_iso, ctx.max_age_seconds))
        return result

    # Inconclusive — leave token (and any episode), no reset.
    _queue_awaiting(token, ctx.paths)
    write_token(token, ctx.token_path)
    result = {"outcome": OUTCOME_INCONCLUSIVE, "stamp_targets": []}
    if episode is not None:
        result["episode_since_utc"] = episode[0]
    result.update(_maybe_stale(token, ctx.token_path, ctx.now_iso, ctx.max_age_seconds))
    return result


def _build_annotation(result: dict[str, Any], at_utc: str, extra: dict[str, Any]) -> dict[str, Any]:
    """The ``rebaseline:`` block a final outcome stamps onto applied records.

    Replaces ``_tick._build_rebaseline_annotation`` (#688; removed by #1164
    WP02) so a record stamped from the stamp-pending file after a crash, when
    the reconcile result is gone, carries the same detail; plus the v2
    ``held_then_cleared`` extra.
    """
    outcome = result["outcome"]
    annotation: dict[str, Any] = {"outcome": outcome, "at_utc": at_utc}
    if outcome == OUTCOME_COMPLETED and isinstance(result.get("baseline_count"), int):
        annotation["baseline_count"] = result["baseline_count"]
    elif outcome == OUTCOME_FAILED:
        annotation["error_summary"] = (result.get("error_summary") or "")[:500]
    elif outcome == OUTCOME_UNEXPECTED_DRIFT and result.get("unexpected"):
        annotation["unexpected"] = list(result["unexpected"])
    annotation.update(extra)
    return annotation


def _finalize(
    result: dict[str, Any],
    token: _TokenDict,
    ctx: _ReconcileCtx,
    *,
    delete_token: bool,
) -> None:
    """Final outcome (C2.6): stamp-pending FIRST, then delete or trim the token.

    Durable ordering (rev 3): the token is first written with this tick's
    records queued (skipped only when it is to be deleted and this tick adds
    no records), then the stamp-pending file is merged, then the token is
    deleted or its ``awaiting_stamp`` cleared.  A FAILED stamp-pending write
    keeps the token and its queue, so a target is never lost; the result then
    carries ``stamp_pending_write_failed``.
    Mutates *result* in place.  Never raises an ``Exception``.
    """
    _queue_awaiting(token, ctx.paths)
    # F3 (#1164 post-merge): idempotent handoff.  A target already in the
    # stamp-pending file was handed off by an earlier final outcome whose
    # token cleanup never ran (a crash between merge and clear); it keeps its
    # first annotation and is not handed off again with a new at_utc.  (A
    # target already stamped and acked was removed from awaiting_stamp by
    # ``ack_stamp``.)  Records applied on THIS tick are always handed off: a
    # record in both batches keeps the latest annotation (merge rule, rev 3).
    already = _pending_targets(ctx.stamp_pending_path) - set(ctx.paths)
    targets = [t for t in (token.get(FIELD_AWAITING_STAMP) or []) if t not in already]
    extra: dict[str, Any] = {}
    prov = token.get(FIELD_EPISODE_PROVENANCE)
    if (
        result["outcome"] != OUTCOME_UNEXPECTED_DRIFT
        and isinstance(prov, dict)
        and _parse_utc(prov.get("held_since_utc")) is not None
    ):
        extra = {"held_then_cleared": True, "held_since_utc": prov["held_since_utc"]}
    annotation = _build_annotation(result, ctx.now_iso or _utc_now_iso(), extra)
    result["stamp_targets"] = targets
    result["annotation"] = annotation
    result["annotation_extra"] = extra

    if not delete_token or ctx.paths:
        # Episode state + this tick's records, durable before anything else, so
        # a crash before the stamp-pending write still holds every target.
        write_token(token, ctx.token_path)
    stamped_ok = True
    if targets:
        stamped_ok = _merge_stamp_pending(result["outcome"], targets, annotation,
                                          ctx.stamp_pending_path)
    if not stamped_ok:
        result["stamp_pending_write_failed"] = True
        if delete_token:
            # Keep the token: its awaiting_stamp is the only durable copy.
            write_token(token, ctx.token_path)
        return
    if delete_token:
        clear_token(ctx.token_path)
    elif FIELD_AWAITING_STAMP in token:
        token[FIELD_AWAITING_STAMP] = []
        write_token(token, ctx.token_path)


# ---------------------------------------------------------------------------
# Stamp-pending file (#1164, v2 delta "Stamp-pending file")
# ---------------------------------------------------------------------------


def record_alert(key: str, token_path: pathlib.Path | None = None) -> bool:
    """Persist alert-dedupe *key* in the token's ``alerts_emitted`` (C5, #1164).

    Out-of-map addition by WP02 (``rebaseline.py`` is WP01's file): the v2
    delta makes the engine the sole token writer, so the tick's dedupe
    persistence routes through here instead of a tick-side read-modify-write.
    Idempotent; a missing token is a no-op (``False``).  Never raises.
    """
    token = read_token(token_path)
    if not isinstance(token, dict) or not isinstance(key, str) or not key:
        return False
    alerts = token.get("alerts_emitted")
    alerts = list(alerts) if isinstance(alerts, list) else []
    if key not in alerts:
        alerts.append(key)
        token["alerts_emitted"] = alerts
        write_token(token, token_path)
    return True


def expired_episode_alert(token_path: pathlib.Path | None = None) -> dict[str, Any] | None:
    """Fail-closed check for a tick that skips reconcile (F4, #1164 post-merge).

    A tick that cannot reconcile (lock busy, advance failure) would otherwise
    delay the ``unexpected_drift`` alert without bound.  Returns a
    reconcile-shaped ``unexpected_drift`` result for the LAST KNOWN
    ``episode_unexpected`` when the token holds a valid open episode with
    ``now - episode_since_utc >= CONFIRM_WINDOW_SECONDS`` whose set key is
    not yet in ``alerts_emitted``; else ``None``.  Read-only: the caller
    persists the key with :func:`record_alert`.  Never raises.
    """
    try:
        token = read_token(token_path)
        if not isinstance(token, dict):
            return None
        episode = _open_episode(token)
        if episode is None:
            return None
        since, members = episode
        if _episode_elapsed(since, _utc_now_iso()) < CONFIRM_WINDOW_SECONDS:
            return None
        key = _alert_key(members)
        emitted = token.get("alerts_emitted")
        if isinstance(emitted, list) and key in emitted:
            return None
        return {
            "outcome": OUTCOME_UNEXPECTED_DRIFT,
            "unexpected": sorted(members),
            "episode_since_utc": since,
            "episode_unexpected": sorted(members),
            "alert_key": key,
            "skipped_reconcile": True,
        }
    except Exception as exc:  # noqa: BLE001 - never raise into the tick
        _log.warning("rebaseline.expired_episode_alert: %s", exc)
        return None


def default_stamp_pending_path() -> pathlib.Path:
    """The stamp-pending file, resolved from ``DEFAULT_STATE_DIR`` at call time."""
    return DEFAULT_STATE_DIR / STAMP_PENDING_FILENAME


def _read_stamp_file(path: pathlib.Path) -> tuple[dict[str, Any] | None, bool]:
    """Return ``(data, malformed)``.  Absent → ``(None, False)``."""
    try:
        if not path.exists():
            return None, False
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        _log.warning("rebaseline: malformed stamp-pending file %s: %s", path, exc)
        return None, True
    records = data.get("records") if isinstance(data, dict) else None
    if not isinstance(records, dict) or not all(
        isinstance(k, str) and k and isinstance(v, dict) for k, v in records.items()
    ):
        _log.warning("rebaseline: malformed stamp-pending file %s (records)", path)
        return None, True
    return data, False


def _write_stamp_file(path: pathlib.Path, outcome: str, records: dict[str, Any]) -> bool:
    payload = {
        "schema_version": SCHEMA_VERSION,
        "outcome": outcome,
        "targets": sorted(records),
        "records": records,
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        os.replace(tmp, path)
        return True
    except OSError as exc:
        _log.error("rebaseline: failed to write stamp-pending file %s: %s", path, exc)
        return False


def _merge_stamp_pending(
    outcome: str,
    targets: list[str],
    annotation: dict[str, Any],
    stamp_pending_path: pathlib.Path | None,
) -> bool:
    """Union a final batch into the stamp-pending file; never overwrite (rev 3).

    A record present in both batches keeps the latest annotation.  A malformed
    existing file is moved aside (``.corrupt-<ts>``), never silently deleted.
    Returns ``True`` when the batch is durable.
    """
    path = stamp_pending_path if stamp_pending_path is not None else default_stamp_pending_path()
    data, malformed = _read_stamp_file(path)
    if malformed:
        aside = path.with_name(f"{path.name}.corrupt-{_utc_now_iso().replace(':', '')}")
        try:
            os.replace(path, aside)
            _log.error("rebaseline: moved malformed stamp-pending file to %s", aside)
        except OSError as exc:
            _log.error("rebaseline: could not move malformed stamp-pending file: %s", exc)
            return False
    records: dict[str, Any] = dict(data["records"]) if data else {}
    for target in targets:
        records[target] = dict(annotation)
    return _write_stamp_file(path, outcome, records)


def _pending_targets(stamp_pending_path: pathlib.Path | None) -> set[str]:
    """Record paths already in the stamp-pending file (empty when absent or malformed)."""
    path = stamp_pending_path if stamp_pending_path is not None else default_stamp_pending_path()
    data, _ = _read_stamp_file(path)
    return set(data["records"]) if data else set()


def pending_stamp(path: pathlib.Path | None = None) -> dict[str, Any] | None:
    """Return the stamp-pending batch, or ``None`` when absent, empty or malformed.

    Shape: ``{"schema_version": 1, "outcome": <latest final outcome>,
    "targets": [<record path>, ...], "records": {<record path>: <rebaseline
    block>}}``.  ``records`` is authoritative: after a merge, records from
    different batches may carry different annotations.  Never raises; a
    malformed file is logged and left in place.
    """
    p = path if path is not None else default_stamp_pending_path()
    data, _ = _read_stamp_file(p)
    if not data or not data["records"]:
        return None
    return {
        "schema_version": data.get("schema_version", SCHEMA_VERSION),
        "outcome": data.get("outcome"),
        "targets": sorted(data["records"]),
        "records": data["records"],
    }


def ack_stamp(
    stamped: Iterable[str],
    path: pathlib.Path | None = None,
    *,
    token_path: pathlib.Path | None = None,
) -> None:
    """Remove ONLY the *stamped* records; delete the file when it is empty.

    Records not named stay, so a partial stamp never drops a target.  A
    missing file is a no-op; a malformed one is logged and left in place.
    The acknowledged records are also dropped from the pending token's
    ``awaiting_stamp`` (F3, #1164 post-merge): a crash between the
    stamp-pending merge and the token cleanup leaves them queued there, and a
    later final outcome would otherwise stamp them a second time.
    Never raises.
    """
    p = path if path is not None else default_stamp_pending_path()
    try:
        done = {s for s in stamped if isinstance(s, str)}
    except TypeError:
        _log.warning("rebaseline.ack_stamp: stamped is not iterable — ignored")
        return
    if not _drop_from_awaiting(done, token_path):
        # G2: the token still queues them; dropping the stamp-pending entry
        # now would let a later final outcome stamp them again.  Keep it so
        # the next tick's replay retries the retirement idempotently.
        _log.error("rebaseline.ack_stamp: could not retire %s from awaiting_stamp — "
                   "stamp-pending kept for retry", sorted(done))
        return
    data, _ = _read_stamp_file(p)
    if not data:
        return
    records = {k: v for k, v in data["records"].items() if k not in done}
    if records:
        _write_stamp_file(p, str(data.get("outcome") or ""), records)
        return
    try:
        p.unlink(missing_ok=True)
    except OSError as exc:
        _log.warning("rebaseline.ack_stamp: failed to delete %s: %s", p, exc)


def _drop_from_awaiting(done: set[str], token_path: pathlib.Path | None) -> bool:
    """Remove *done* from the token's ``awaiting_stamp``, if any are queued there.

    Returns ``False`` only when a needed token write failed (G2).
    """
    if not done:
        return True
    token = read_token(token_path)
    if not isinstance(token, dict):
        return True
    queued = token.get(FIELD_AWAITING_STAMP)
    if not isinstance(queued, list) or not done.intersection(q for q in queued if isinstance(q, str)):
        return True
    token[FIELD_AWAITING_STAMP] = [q for q in queued if q not in done]
    return write_token(token, token_path)


def baselines_for_installed_report(
    report: dict[str, Any] | None,
    repo_root: pathlib.Path | str,
    home: pathlib.Path | str,
    *,
    registry: dict | None = None,
) -> dict[str, Any]:
    """Map a deploy's installed-file report to the baselines it will drift (#1072).

    Proof of installation (C-002): an entry counts only if its resolved
    ``source`` lies inside the resolved ``repo_root`` and matches a surface
    (the same :func:`match_surfaces` and registry read as :func:`observe`),
    AND its resolved ``dest`` lies inside one of that surface's ``host_paths``
    (``~`` expanded against ``home``, then resolved). Containment is
    component-wise (``Path.is_relative_to``).

    Fail closed, wholesale: a rejected or malformed report, any source
    outside the repository, or any destination outside the host paths of a
    surface its source matches, contributes NOTHING. A source matching no
    surface, or only surfaces without ``host_paths``, contributes nothing and
    is not an error. Never raises.

    Returns ``{"baselines", "rejected", "matched", "warnings"}``.
    """
    out: dict[str, Any] = {"baselines": [], "rejected": False, "matched": [], "warnings": []}
    try:
        if not isinstance(report, dict):
            out["rejected"] = True
            out["warnings"].append("installed report missing or not a mapping")
            return out
        if report.get("rejected"):
            out["rejected"] = True
            out["warnings"].extend(report.get("warnings") or ["installed report rejected"])
            return out
        entries = report.get("entries") or []
        if not entries:
            return out
        if registry is None:
            registry, reason = load_audited_surfaces_or_error()
            if registry is None:
                out["warnings"].append(f"audited-surfaces registry unreadable ({reason}); nothing mapped")
                return out
        root = pathlib.Path(repo_root).resolve()
        home_path = pathlib.Path(home)
        baselines: set[str] = set()
        matched: list[str] = []
        for entry in entries:
            if not (os.path.isabs(entry["source"]) and os.path.isabs(entry["dest"])):
                # read_report already enforces this; never resolve against cwd.
                out["rejected"] = True
                out["warnings"].append(f"non-absolute path in report: {entry!r}")
                return {**out, "baselines": [], "matched": []}
            src = pathlib.Path(entry["source"]).resolve()
            dst = pathlib.Path(entry["dest"]).resolve()
            if not src.is_relative_to(root):
                out["rejected"] = True
                out["warnings"].append(f"source outside the repository: {entry['source']}")
                return {**out, "baselines": [], "matched": []}
            rel = str(src.relative_to(root))
            for surface in match_surfaces([rel], registry):
                hosts = surface.get("host_paths") or []
                if not hosts:
                    continue
                roots = []
                for h in hosts:
                    expanded = pathlib.Path(h.replace("~", str(home_path), 1) if h.startswith("~") else h)
                    roots.append(expanded.resolve())
                if not any(dst.is_relative_to(r) for r in roots):
                    out["rejected"] = True
                    out["warnings"].append(
                        f"{rel} landed at {entry['dest']}, outside {surface.get('id')}'s host paths")
                    return {**out, "baselines": [], "matched": []}
                baselines.update(surface.get("affected_baselines", []))
                if rel not in matched:
                    matched.append(rel)
        out["baselines"] = sorted(baselines)
        out["matched"] = matched
        return out
    except Exception as exc:  # noqa: BLE001 - never raise into the tick
        return {"baselines": [], "rejected": True, "matched": [],
                "warnings": [f"mapping failed: {type(exc).__name__}: {exc}"]}


def _within_grace(
    token: _TokenDict, now_iso: str, grace_seconds: int
) -> bool:
    """Return True if *token* is younger than *grace_seconds* (C8 / R7).

    Compares ``pending_since_utc`` to ``now_iso``.  A token whose age cannot be
    computed (missing/unparseable ``pending_since_utc``) is treated as NOT
    within grace so a legitimate clear is never permanently withheld.
    """
    pending_since = token.get("pending_since_utc")
    if not pending_since:
        return False
    try:
        since_dt = _dt.datetime.fromisoformat(pending_since)
        last_fold = token.get("last_fold_utc")
        if last_fold:
            # #1072: a fold into an old token adds NEW expectations; give them
            # a fresh grace window rather than the token's expired one.
            fold_dt = _dt.datetime.fromisoformat(last_fold)
            since_dt = max(since_dt, fold_dt)
        now_dt = _dt.datetime.fromisoformat(now_iso)
        age_seconds = (now_dt - since_dt).total_seconds()
    except (ValueError, TypeError, AttributeError):
        return False
    # A future stamp is not "within grace": it would hold the token (and its
    # expectations) until that date (#1072 post-merge Codex).
    return 0 <= age_seconds < grace_seconds


def _maybe_stale(
    token: _TokenDict,
    token_path: pathlib.Path | None,
    now_iso: str,
    max_age_seconds: int,
) -> dict[str, Any]:
    """Check staleness and update ``alerts_emitted`` if threshold exceeded.

    Returns a dict to merge into the caller's result (may be empty).
    Mutates *token* in place and persists it if stale alert is new.
    """
    pending_since = token.get("pending_since_utc")
    if not pending_since:
        return {}
    try:
        since_dt = _dt.datetime.fromisoformat(pending_since)
        now_dt = _dt.datetime.fromisoformat(now_iso)
        age_seconds = (now_dt - since_dt).total_seconds()
    except (ValueError, TypeError):
        return {}

    if age_seconds <= max_age_seconds:
        return {}

    alerts: list[str] = list(token.get("alerts_emitted", []))
    if "stale" not in alerts:
        alerts.append("stale")
        token["alerts_emitted"] = alerts
        write_token(token, token_path)
        _log.warning(
            "rebaseline.reconcile: stale token (age=%.0fs > %ds)",
            age_seconds,
            max_age_seconds,
        )
        return {"stale": True}
    return {}


# ---------------------------------------------------------------------------
# T7 — Rebaseline + verify
# ---------------------------------------------------------------------------

def rebaseline_and_verify(
    *,
    token: _TokenDict,
    drifted: set[str],
    token_path: pathlib.Path | None = None,
    audit_runner: AuditRunnerFn | None = None,
    registry: dict | None = None,
    baselines_dir: pathlib.Path | None = None,
    applied_record_paths: Sequence[str] = (),
    stamp_pending_path: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Run the delete-then-regenerate rebaseline and verify the result (C3).

    The rebaseline command is taken from ``registry.rebaseline_command``
    (operator form with SSH wrapper; the SSH wrapper is stripped locally).
    After running it we verify:

    1. The regenerated baseline count == ``registry.expected_baseline_count``
       (counted by listing files in ``baselines_dir``, not parsing stdout).
    2. A follow-up read-only audit reports clean (D = ∅).

    On success: clear token, return ``completed`` + ``rebaselined_at_utc``.
    On failure: leave token, return ``failed`` + ``error_summary``.

    Both are final outcomes (v2 delta C2.6, #1164): the token's
    ``awaiting_stamp`` plus *applied_record_paths* are merged into the
    stamp-pending file BEFORE the token is deleted (completed) or its queue is
    cleared (failed), and are returned as ``stamp_targets``.

    **Never raises** to the caller — all exceptions are caught and converted
    to ``failed`` outcomes.
    """
    try:
        result = _rebaseline_and_verify_inner(
            token=token,
            drifted=drifted,
            token_path=token_path,
            audit_runner=audit_runner,
            registry=registry,
            baselines_dir=baselines_dir,
        )
    except Exception as exc:  # noqa: BLE001  # pragma: no cover — defence in depth
        _log.exception("rebaseline_and_verify: unexpected exception: %s", exc)
        result = {"outcome": OUTCOME_FAILED, "error_summary": str(exc)[:500]}
    ctx = _ReconcileCtx(
        token_path=token_path,
        stamp_pending_path=stamp_pending_path,
        paths=_valid_str_list(list(applied_record_paths or ()), "applied_record_paths") or [],
        max_age_seconds=MAX_AGE_SECONDS,
    )
    ctx.now_iso = result.get("rebaselined_at_utc") or _utc_now_iso()
    _finalize(result, dict(token), ctx,
              delete_token=result["outcome"] == OUTCOME_COMPLETED)
    return result


def _rebaseline_and_verify_inner(
    *,
    token: _TokenDict,
    drifted: set[str],
    token_path: pathlib.Path | None,
    audit_runner: AuditRunnerFn | None,
    registry: dict | None,
    baselines_dir: pathlib.Path | None,
) -> dict[str, Any]:
    reg = registry if registry is not None else load_audited_surfaces()
    runner = audit_runner if audit_runner is not None else _default_audit_runner
    expected_count: int = reg.get("expected_baseline_count", 0)
    rebaseline_cmd_str: str = reg.get("rebaseline_command", "")

    # Build the full local rebaseline command (strip SSH wrapper, run via sh -c).
    rbl_cmd = _build_rebaseline_cmd(rebaseline_cmd_str)

    proc = runner(rbl_cmd)
    rebaselined_at = _utc_now_iso()

    if proc.returncode != 0:
        error_summary = (
            f"rebaseline command exited rc={proc.returncode}: "
            f"{(proc.stderr or '')[:400]}"
        )
        _log.error("rebaseline_and_verify: %s", error_summary)
        # Leave token — operator must intervene.
        return {"outcome": OUTCOME_FAILED, "error_summary": error_summary}

    # Verify step 1: count baseline FILES on disk (not stdout lines).
    baseline_count = _count_baseline_files(baselines_dir)
    if baseline_count != expected_count:
        error_summary = (
            f"baseline count mismatch: got {baseline_count}, "
            f"expected {expected_count}"
        )
        _log.error("rebaseline_and_verify: %s", error_summary)
        return {"outcome": OUTCOME_FAILED, "error_summary": error_summary}

    # Verify step 2: follow-up read-only audit must be clean (exit 0, D=∅).
    audit_cmd = _build_readonly_audit_cmd(rebaseline_cmd_str)
    verify_proc = runner(audit_cmd)
    post_drifted = _parse_drifted_baselines(
        verify_proc.stdout or "", verify_proc.returncode
    )

    if post_drifted is None or post_drifted != set():
        error_summary = (
            f"post-rebaseline audit not clean: "
            f"drifted={sorted(post_drifted) if post_drifted is not None else 'inconclusive'}"
        )
        _log.error("rebaseline_and_verify: %s", error_summary)
        return {"outcome": OUTCOME_FAILED, "error_summary": error_summary}

    # Success.  The token is deleted by the caller, after the stamp-pending
    # write (v2 delta C2.6 ordering, #1164).
    _log.info(
        "rebaseline_and_verify: completed at %s count=%d",
        rebaselined_at,
        baseline_count,
    )
    return {
        "outcome": OUTCOME_COMPLETED,
        "rebaselined_at_utc": rebaselined_at,
        "baseline_count": baseline_count,
    }


# ---------------------------------------------------------------------------
# Public API surface
# ---------------------------------------------------------------------------

# Sorted (RUF022); names added by #1164 are the episode window, the token v2
# fields and the stamp-pending API.
__all__ = [
    "CONFIRM_WINDOW_SECONDS",
    "DEFAULT_BASELINES_DIR",
    "DEFAULT_OBSERVED_HEAD_PATH",
    "DEFAULT_STATE_DIR",
    "DEFAULT_TOKEN_PATH",
    "FIELD_AWAITING_STAMP",
    "FIELD_EPISODE_ALERTED",
    "FIELD_EPISODE_PROVENANCE",
    "FIELD_EPISODE_SINCE",
    "FIELD_EPISODE_UNEXPECTED",
    "FIELD_PINNED_UNEXPECTED",
    "FINAL_OUTCOMES",
    "GRACE_SECONDS",
    "MAX_AGE_SECONDS",
    "OUTCOME_CLEARED_CLEAN",
    "OUTCOME_COMPLETED",
    "OUTCOME_FAILED",
    "OUTCOME_INCONCLUSIVE",
    "OUTCOME_NOT_REQUIRED",
    "OUTCOME_PENDING_CLEAN",
    "OUTCOME_PENDING_SET",
    "OUTCOME_STALE",
    "OUTCOME_UNEXPECTED_DRIFT",
    "OUTCOME_UNEXPECTED_HELD",
    "SCHEMA_VERSION",
    "STAMP_PENDING_FILENAME",
    "V2_FIELDS",
    "WATERMARK_FALLBACK",
    "WATERMARK_SELF_HEAL",
    "WATERMARK_TRANSIENT",
    "WATERMARK_VALID",
    "ack_stamp",
    "baselines_for_installed_report",
    "classify_watermark",
    "clear_token",
    "default_stamp_pending_path",
    "expired_episode_alert",
    "fold_manifest_baselines",
    "observe",
    "pending_stamp",
    "read_observed_head",
    "read_token",
    "rebaseline_and_verify",
    "reconcile",
    "write_observed_head",
    "write_token",
]
