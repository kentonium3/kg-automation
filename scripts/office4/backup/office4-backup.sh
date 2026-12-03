#!/usr/bin/env bash
# office4 nightly backup producer (#913, mission office4-scheduled-backup-01M8WD9P).
#
# Authoritative design: kitty-specs/office4-scheduled-backup-01M8WD9P/contracts/
# office4-backup-contract.md rev 2 (§1 producer, §2 upload) and data-model.md
# rev 2 (the record's exact key set). Run nightly as kgale, no sudo, by
# office4-backup.service. office4 is an unmanaged peer (ADR-0008): this script
# never calls the alert bus. office2's felix-canary observes the record it
# uploads to /state/last-backup.json in the office4-backup SFTP jail.
#
# What it does, in order:
#   preflight   password file readable; office2 reachable over SFTP; the
#               restic repository opens. Failure -> exit 2.
#   unlock      stale locks only (never --remove-all), before the repository
#               probe so a stale exclusive lock cannot wedge it; failure is
#               logged only.
#   backup      /home/kgale --host Office4 --exclude-file excludes.txt
#               --one-file-system --exclude-caches --json. rc not in {0,3},
#               or no snapshot id in the summary -> backup_failed, exit 1.
#               rc 3 (some source files unreadable) keeps the snapshot and
#               still prunes, but ends backup_incomplete, exit 1 (fix F1).
#   forget      --host Office4 --group-by host, keep 7/4/6/1, --prune.
#   check       --read-data-subset=n/8 on Sunday, or when the last passing
#               check is absent/invalid/older than 7 days; a full --read-data
#               after a failed check, so only all data can clear it (fix F3).
#   measure     snapshot_count, repo_size_bytes, repo_fs_free_bytes.
#   record      written and uploaded by the EXIT trap on EVERY exit.
#
# Derived from scripts/office2/restic-backup.sh, deliberately NOT copying two
# office2-only derivations (post-plan finding P1):
#   - restic prints office4-local times (-05:00/-04:00). They are converted to
#     true UTC with `date -u -d`, never by appending "Z" to the local time.
#   - snapshot facts come from THIS run's `backup --json` summary message,
#     never from "latest" in `restic snapshots`, which returns one entry per
#     host+paths group (the interim snapshot dcea691c is a different group).
#
# Secrets (C-005, P9): never print the password, key material or the
# environment, and never enable xtrace.

set -uo pipefail   # no -e: every failure is classified, and the trap must run

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

export RESTIC_REPOSITORY="${RESTIC_REPOSITORY:-sftp:office2-backup:/repo}"
export RESTIC_PASSWORD_FILE="${RESTIC_PASSWORD_FILE:-/etc/restic/office4-password}"
STATE_DIR="${OFFICE4_BACKUP_STATE_DIR:-$HOME/.local/state/office4-backup}"
EXCLUDES="${OFFICE4_BACKUP_EXCLUDES:-$SCRIPT_DIR/excludes.txt}"
SFTP_HOST="${OFFICE4_BACKUP_SFTP_HOST:-office2-backup}"
SOURCE="${OFFICE4_BACKUP_SOURCE:-/home/kgale}"

HOST_TAG="Office4"
STATE_FILE="$STATE_DIR/last-backup.json"
REMOTE_TMP="/state/last-backup.json.tmp"
REMOTE_FILE="/state/last-backup.json"
ISO_UTC_RE='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$'

# --- record variables (P1): exit codes start at 127, measurements at null ----
# Each holds a JSON literal (ints, true/false/null) or a raw string ("" = null);
# write_record validates every one before it reaches jq.
RESTIC_RC=127
PRUNE_RC=127
INTEGRITY_RUN=false
INTEGRITY_PASSED=null        # carried from the previous record below (sticky)
LAST_INTEGRITY_CHECK_UTC=""  # carried from the previous record below
SNAPSHOT_ID=""
SNAPSHOT_TS_UTC=""
SNAPSHOT_COUNT=null
FILES_PROCESSED=null
SOURCE_ROOTS_PRESENT=null
REPO_FS_FREE_BYTES=null
REPO_SIZE_BYTES=null
UNREADABLE_COUNT=null       # restic --json "error" messages; null = backup never ran
FAILURE_REASON="unclassified"  # set to "" (JSON null) only when the run completes
UPLOAD_OK=true

log() { printf 'office4-backup: %s\n' "$*" >&2; }

json_int() { [[ "$1" =~ ^[0-9]+$ ]] && printf '%s' "$1" || printf 'null'; }
json_bool() { case "$1" in true|false) printf '%s' "$1" ;; *) printf 'null' ;; esac; }

write_record() {
    # One static jq -n with every key, so the key set cannot vary by path.
    local tmp="$STATE_FILE.tmp"
    mkdir -p "$STATE_DIR" || return 1
    jq -n \
        --argjson restic_rc "$(json_int "$RESTIC_RC")" \
        --argjson prune_rc "$(json_int "$PRUNE_RC")" \
        --argjson integrity_passed "$(json_bool "$INTEGRITY_PASSED")" \
        --arg last_check "$LAST_INTEGRITY_CHECK_UTC" \
        --arg snapshot_ts "$SNAPSHOT_TS_UTC" \
        --argjson snapshot_count "$(json_int "$SNAPSHOT_COUNT")" \
        --argjson files_processed "$(json_int "$FILES_PROCESSED")" \
        --argjson roots_present "$(json_bool "$SOURCE_ROOTS_PRESENT")" \
        --argjson fs_free "$(json_int "$REPO_FS_FREE_BYTES")" \
        --arg snapshot_id "$SNAPSHOT_ID" \
        --argjson repo_size "$(json_int "$REPO_SIZE_BYTES")" \
        --arg finished "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
        --argjson integrity_run "$(json_bool "$INTEGRITY_RUN")" \
        --arg failure_reason "$FAILURE_REASON" \
        --argjson upload_ok "$(json_bool "$UPLOAD_OK")" \
        --argjson unreadable_count "$(json_int "$UNREADABLE_COUNT")" \
        'def nullable: if . == "" then null else . end;
        {
          producer: "office4-restic-backup",
          schema_version: 1,
          restic_exit_code: $restic_rc,
          prune_exit_code: $prune_rc,
          integrity_check_passed: $integrity_passed,
          last_integrity_check_utc: ($last_check | nullable),
          snapshot_timestamp_utc: ($snapshot_ts | nullable),
          snapshot_count: $snapshot_count,
          files_processed: $files_processed,
          source_roots_present: $roots_present,
          repo_fs_free_bytes: $fs_free,
          snapshot_id: ($snapshot_id | nullable),
          repo_size_bytes: $repo_size,
          script_finished_at_utc: $finished,
          integrity_check_run: $integrity_run,
          failure_reason: ($failure_reason | nullable),
          upload_ok: $upload_ok,
          unreadable_count: $unreadable_count
        }' > "$tmp" || return 1
    chmod 0640 "$tmp" && mv -f "$tmp" "$STATE_FILE"
}

upload_record() {
    # Contract §2: put to a temp name, make it group-readable for claude, then
    # an atomic replace (OpenSSH sftp `rename` uses posix-rename@openssh.com).
    # No rm fallback: if atomic replacement is unavailable the batch fails.
    # sftp -b aborts the batch at the first failing command.
    timeout 300 sftp -q -b - "$SFTP_HOST" >/dev/null <<EOF
put "$STATE_FILE" $REMOTE_TMP
chmod 640 $REMOTE_TMP
rename $REMOTE_TMP $REMOTE_FILE
EOF
}

write_and_upload_record() {
    # Capture the exit status first; nothing here may change it.
    local rc=$?
    trap - EXIT
    if ! write_record; then
        log "ERROR: could not write the local record"
        return
    fi
    if ! upload_record; then
        log "WARNING: record upload to $SFTP_HOST failed; office2's copy will go stale"
        UPLOAD_OK=false
        write_record || log "ERROR: could not rewrite the local record"
    fi
    log "record written (exit $rc, upload_ok=$UPLOAD_OK)"
}

trap write_and_upload_record EXIT
# A stopped run (systemd stop, timeout) must not read as clean: exit non-zero
# with failure_reason still "unclassified". SIGKILL runs no trap; staleness
# reports that case.
trap 'log "terminated by signal"; exit 143' TERM INT

# --- carry the integrity state from the previous local record (P7) -----------
# Fail soft, as office2 does: size cap, bounded parse, strict format check.
PREV_CHECK_PASSED=null
if [ -f "$STATE_FILE" ] && [ "$(stat -c%s "$STATE_FILE" 2>/dev/null || echo 65537)" -le 65536 ]; then
    prev=$(timeout 5 jq -r '
        [ (if (.integrity_check_passed | type) == "boolean"
             then (.integrity_check_passed | tostring) else "null" end),
          (.last_integrity_check_utc
             | if type == "string" then . else "" end) ] | join(" ")
        ' "$STATE_FILE" 2>/dev/null) || prev=""
    prev_passed="${prev%% *}"
    prev_last="${prev#* }"
    case "$prev_passed" in true|false) PREV_CHECK_PASSED="$prev_passed" ;; esac
    if [[ "$prev_last" =~ $ISO_UTC_RE ]]; then
        LAST_INTEGRITY_CHECK_UTC="$prev_last"
    fi
    unset prev prev_passed prev_last
fi
# Sticky: a previous false stays false until a check passes; null only when no
# check has ever been recorded.
INTEGRITY_PASSED="$PREV_CHECK_PASSED"

# --- preflight (exit 2) --------------------------------------------------------
if [ ! -r "$RESTIC_PASSWORD_FILE" ]; then
    log "ERROR: restic password file is not readable"
    FAILURE_REASON="password_unreadable"
    exit 2
fi

if ! printf 'ls /repo\n' | timeout 120 sftp -q -b - "$SFTP_HOST" >/dev/null 2>&1; then
    log "ERROR: cannot reach $SFTP_HOST over SFTP"
    FAILURE_REASON="repo_unreachable"
    exit 2
fi

# Unlock stale locks (P5) BEFORE the repository probe. `cat config` takes a
# lock, so a stale exclusive lock left by an interrupted prune or check would
# otherwise fail the probe every night and unlock would never be reached
# (review cycle 1, finding 1). Stale locks only; never --remove-all. Failure is
# logged, not fatal: the probe below then classifies the repository.
timeout 300 restic unlock >/dev/null 2>&1 || log "WARNING: restic unlock failed; continuing"

if ! timeout 120 restic cat config >/dev/null 2>&1; then
    # Reachable but will not open: wrong password, or a corrupt/missing repository.
    log "ERROR: restic repository cannot be opened"
    FAILURE_REASON="repo_inaccessible"
    exit 2
fi

# --- measurements (P8); called on every path past preflight --------------------
measure_repo() {
    local out
    if out=$(restic snapshots --host "$HOST_TAG" --json 2>/dev/null); then
        SNAPSHOT_COUNT=$(printf '%s' "$out" | jq 'length' 2>/dev/null) || SNAPSHOT_COUNT=null
    fi
    if out=$(restic stats --mode raw-data --json 2>/dev/null); then
        REPO_SIZE_BYTES=$(printf '%s' "$out" | jq '.total_size' 2>/dev/null) || REPO_SIZE_BYTES=null
    fi
    # OpenSSH (9.6) sftp `df` is statvfs, printed in 1 KiB blocks under the
    # header "Size Used Avail (root) %Capacity", e.g. (office2, 2026-12-02):
    #       Size         Used        Avail       (root)    %Capacity
    #  960270360     17299152    894118472    942971208           1%
    # Avail is the third column of the one all-numeric row; bytes = Avail * 1024.
    # In batch mode sftp also echoes "sftp> df /repo", which the regex skips.
    if out=$(printf 'df /repo\n' | timeout 120 sftp -q -b - "$SFTP_HOST" 2>/dev/null); then
        local avail
        avail=$(printf '%s\n' "$out" \
            | awk '$1 ~ /^[0-9]+$/ && $2 ~ /^[0-9]+$/ && $3 ~ /^[0-9]+$/ && $5 ~ /%$/ {print $3; exit}')
        if [[ "$avail" =~ ^[0-9]+$ ]]; then
            REPO_FS_FREE_BYTES=$((avail * 1024))
        fi
    fi
}

# --- backup (P2, P3) ------------------------------------------------------------
SUMMARY_FILE="$STATE_DIR/backup-summary.json"
BACKUP_STDERR="$STATE_DIR/backup-stderr.log"
mkdir -p "$STATE_DIR"
log "starting backup of $SOURCE"
# Only the summary and error lines are kept from stdout; status lines are
# dropped. grep never exits early, so restic never sees SIGPIPE. restic 0.16
# prints its --json "error" messages (one per unreadable item) on stderr; it is
# captured so they can be counted, then replayed to stderr for the journal.
restic backup "$SOURCE" --host "$HOST_TAG" --exclude-file "$EXCLUDES" \
    --one-file-system --exclude-caches --json 2> "$BACKUP_STDERR" \
    | grep -E '"message_type": *"(summary|error)"' > "$SUMMARY_FILE"
RESTIC_RC=${PIPESTATUS[0]}
cat "$BACKUP_STDERR" >&2 2>/dev/null
# F1: count error messages on both streams (diagnostic_only unreadable_count).
UNREADABLE_COUNT=$(cat "$SUMMARY_FILE" "$BACKUP_STDERR" 2>/dev/null \
    | grep -cE '"message_type": *"error"')
[[ "$UNREADABLE_COUNT" =~ ^[0-9]+$ ]] || UNREADABLE_COUNT=null
rm -f "$BACKUP_STDERR"

if [ "$RESTIC_RC" -ne 0 ] && [ "$RESTIC_RC" -ne 3 ]; then
    log "ERROR: restic backup failed with exit code $RESTIC_RC"
    FAILURE_REASON="backup_failed"
    measure_repo
    exit 1
fi
log "backup finished with exit code $RESTIC_RC"

SNAPSHOT_ID=$(jq -r 'select(.message_type == "summary" and (.snapshot_id | type == "string")) | .snapshot_id' "$SUMMARY_FILE" 2>/dev/null | tail -n 1)
[[ "$SNAPSHOT_ID" =~ ^[0-9a-f]+$ ]] || SNAPSHOT_ID=""
FILES_PROCESSED=$(jq -r 'select(.message_type == "summary") | (.files_new + .files_changed + .files_unmodified)' "$SUMMARY_FILE" 2>/dev/null | tail -n 1)
[[ "$FILES_PROCESSED" =~ ^[0-9]+$ ]] || FILES_PROCESSED=null

# P6, P10: rc 0/3 without a snapshot this run can name is not a backup. Fail
# it, and skip retention (review cycle 1, finding 2).
if [ -z "$SNAPSHOT_ID" ]; then
    log "ERROR: restic backup exited $RESTIC_RC but reported no usable snapshot id"
    FAILURE_REASON="backup_failed"
    FILES_PROCESSED=null
    measure_repo
    exit 1
fi

if snap=$(restic snapshots --json "$SNAPSHOT_ID" 2>/dev/null); then
    # Select by id, never by position.
    snap_time=$(printf '%s' "$snap" | jq -r --arg id "$SNAPSHOT_ID" \
        'first(.[] | select(.id == $id)) | .time // empty' 2>/dev/null)
    if [ -n "$snap_time" ]; then
        # True UTC (P4). A conversion failure leaves the timestamp null.
        SNAPSHOT_TS_UTC=$(date -u -d "$snap_time" +%Y-%m-%dT%H:%M:%SZ 2>/dev/null) || SNAPSHOT_TS_UTC=""
        [[ "$SNAPSHOT_TS_UTC" =~ $ISO_UTC_RE ]] || SNAPSHOT_TS_UTC=""
    fi
    SOURCE_ROOTS_PRESENT=$(printf '%s' "$snap" | jq -r --arg id "$SNAPSHOT_ID" --arg src "$SOURCE" '
        first(.[] | select(.id == $id)) | .paths
        | if type == "array" then (index($src) != null) else empty end' 2>/dev/null)
    case "$SOURCE_ROOTS_PRESENT" in true|false) ;; *) SOURCE_ROOTS_PRESENT=null ;; esac
    unset snap snap_time
fi

# --- retention (P6): only after a backup that produced a snapshot ---------------
restic forget --host "$HOST_TAG" --group-by host \
    --keep-daily 7 --keep-weekly 4 --keep-monthly 6 --keep-yearly 1 --prune >/dev/null 2>&1
PRUNE_RC=$?
[ "$PRUNE_RC" -eq 0 ] || log "WARNING: restic forget --prune failed with exit code $PRUNE_RC"

# --- integrity (P7) ---------------------------------------------------------------
run_check=false
reason=""
check_args=()
if [ "$PREV_CHECK_PASSED" = "false" ]; then
    # F3: a known failure is cleared only by reading ALL data. A different
    # rotating subset could pass while the damaged pack is still there.
    run_check=true; reason="retry after failure"
    check_args=(--read-data)
elif [ "$(date +%u)" = "7" ]; then
    run_check=true; reason="weekly"
elif [ -z "$LAST_INTEGRITY_CHECK_UTC" ]; then
    run_check=true; reason="no valid last check"
else
    last_epoch=$(date -u -d "$LAST_INTEGRITY_CHECK_UTC" +%s 2>/dev/null) || last_epoch=0
    if [ $(( $(date -u +%s) - last_epoch )) -gt 604800 ]; then
        run_check=true; reason="last check older than 7 days"
    fi
fi
if [ "$run_check" = true ]; then
    if [ "${#check_args[@]}" -eq 0 ]; then
        # (ISO week mod 8) + 1: every data pack is read once every 8 weeks.
        check_args=(--read-data-subset="$(( (10#$(date +%V) % 8) + 1 ))/8")
    fi
    log "running restic check ${check_args[*]} ($reason)"
    INTEGRITY_RUN=true
    if restic check "${check_args[@]}" >/dev/null 2>&1; then
        INTEGRITY_PASSED=true
        LAST_INTEGRITY_CHECK_UTC=$(date -u +%Y-%m-%dT%H:%M:%SZ)
    else
        log "WARNING: restic check failed"
        INTEGRITY_PASSED=false   # timestamp stays at the last passing check
    fi
fi

measure_repo

# --- exit (P10) -------------------------------------------------------------------
if [ "$RESTIC_RC" -eq 3 ]; then
    # F1: the snapshot exists and retention ran, but some source files could
    # not be read. office4's backup set has no expected unreadable files, so
    # an incomplete snapshot is a failure; systemd shows the unit failed.
    log "ERROR: restic backup exited 3: $UNREADABLE_COUNT item(s) could not be read; the snapshot is incomplete (see the error lines above)"
    FAILURE_REASON="backup_incomplete"
    exit 1
fi
FAILURE_REASON=""   # the run completed; prune and integrity page under their own keys
if [ "$PRUNE_RC" -eq 0 ]; then
    exit 0
fi
exit 1
