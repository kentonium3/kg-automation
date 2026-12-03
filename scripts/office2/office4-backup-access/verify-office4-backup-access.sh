#!/usr/bin/env bash
# verify-office4-backup-access.sh — run on office4 as kgale, AFTER Kent's
# setup-office4-backup-account.sh and AFTER install-office4-backup.sh has put
# the `office2-backup` client stanza in ~/.ssh/config.
#
# Proves the 8 access properties of contract §4 (SC-004). Each check prints
# PASS or FAIL; the exit status is non-zero if any check fails. Negative checks
# ("no command ran", "no shell", "forward refused") are only meaningful when
# the jail is reachable, so an unreachable jail fails every check.
#
# Contract: kitty-specs/office4-scheduled-backup-01M8WD9P/contracts/office4-backup-contract.md §4
#
# Env: O4B_SFTP_HOST (default office2-backup), O4B_AGENT_HOST (default
# office2-claude), O4B_TIMEOUT (seconds per remote call, default 30).
set -uo pipefail

SFTP_HOST=${O4B_SFTP_HOST:-office2-backup}
AGENT_HOST=${O4B_AGENT_HOST:-office2-claude}
TIMEOUT=${O4B_TIMEOUT:-30}
STATE_ON_OFFICE2=/mnt/backups/office4/state
TOKEN="$(date -u +%Y%m%dT%H%M%SZ)-$$-${RANDOM}"

declare -A RESULT=()
FAILED=0

record() {  # record N PASS|FAIL description [detail]
  local n=$1 verdict=$2 what=$3 detail=${4:-}
  RESULT[$n]=$verdict
  [[ $verdict == FAIL ]] && FAILED=1
  if [[ -n $detail ]]; then
    printf '%s %s %s (%s)\n' "$verdict" "$n" "$what" "$detail"
  else
    printf '%s %s %s\n' "$verdict" "$n" "$what"
  fi
}

# Run an sftp batch (stdin) against the jail. -o BatchMode=yes: never prompt.
jail_sftp() {
  timeout "$TIMEOUT" sftp -o BatchMode=yes -b - "$SFTP_HOST"
}

agent() {  # agent "<remote command>"
  timeout "$TIMEOUT" ssh -o BatchMode=yes "$AGENT_HOST" "$1" </dev/null
}

# Keep only listing lines, not the echoed "sftp> cmd" lines.
sftp_payload() { grep -v '^sftp> ' || true; }

# --- precheck -------------------------------------------------------------
if ! printf 'pwd\n' | jail_sftp >/dev/null 2>&1; then
  echo "jail unreachable: sftp to $SFTP_HOST failed; every check FAILS"
  for n in 1 2 3 4 5 6 7 8; do record "$n" FAIL "precondition: jail reachable" "unreachable"; done
  exit 1
fi

# --- 1. jail root lists exactly repo and state ----------------------------
check1() {
  local out listing
  out=$(printf 'ls -1 /\n' | jail_sftp 2>&1) || { record 1 FAIL "sftp ls / lists exactly repo and state" "ls failed"; return; }
  listing=$(sftp_payload <<<"$out" | sed 's#^/##' | sed '/^$/d' | sort | tr '\n' ' ')
  if [[ $listing == "repo state " ]]; then
    record 1 PASS "sftp ls / lists exactly repo and state"
  else
    record 1 FAIL "sftp ls / lists exactly repo and state" "got: ${listing% }"
  fi
}

# --- 2. ssh <host> <command> executes nothing -----------------------------
# Two remote commands, two markers: the jail-relative /state/<m1>, and the
# real path /mnt/backups/office4/state/<m2>, which is the only one a command
# run OUTSIDE the chroot could create. Both are read back through the agent
# account (office2-claude), which sees the real filesystem, and the jail one
# through sftp too. If either exists, a command ran.
check2() {
  local m_jail="o4b-verify-pwned-j-$TOKEN" m_real="o4b-verify-pwned-u-$TOKEN"
  local seen=() rc_j rc_u m
  timeout "$TIMEOUT" ssh -o BatchMode=yes "$SFTP_HOST" "touch /state/$m_jail" </dev/null >/dev/null 2>&1
  rc_j=$?
  timeout "$TIMEOUT" ssh -o BatchMode=yes "$SFTP_HOST" "touch $STATE_ON_OFFICE2/$m_real" </dev/null >/dev/null 2>&1
  rc_u=$?
  for m in "$m_jail" "$m_real"; do
    agent "test -e $STATE_ON_OFFICE2/$m" && seen+=("$m")
  done
  printf 'ls /state/%s\n' "$m_jail" | jail_sftp >/dev/null 2>&1 && seen+=("$m_jail")
  if (( ${#seen[@]} )); then
    for m in "$m_jail" "$m_real"; do
      printf -- '-rm /state/%s\n' "$m" | jail_sftp >/dev/null 2>&1
    done
    record 2 FAIL "ssh $SFTP_HOST <command> executes no command" "marker created; removed it"
  else
    record 2 PASS "ssh $SFTP_HOST <command> executes no command" "ssh rc=$rc_j/$rc_u, both markers absent"
  fi
}

# --- 3. ssh -tt gives no shell --------------------------------------------
# Only a shell evaluates $((6*7)); a TTY echo would show the literal text.
check3() {
  local out
  out=$(printf 'echo O4B_$((6*7))_%s\nexit\n' "$TOKEN" \
        | timeout "$TIMEOUT" ssh -o BatchMode=yes -tt "$SFTP_HOST" 2>&1)
  if [[ $out == *"O4B_42_$TOKEN"* ]]; then
    record 3 FAIL "ssh -tt $SFTP_HOST gives no shell" "a shell evaluated input"
  else
    record 3 PASS "ssh -tt $SFTP_HOST gives no shell"
  fi
}

# --- 4. cd /.. stays inside the jail --------------------------------------
check4() {
  local out
  out=$(printf 'cd /..\npwd\n' | jail_sftp 2>&1) || { record 4 FAIL "cd /.. stays in the jail" "sftp failed"; return; }
  if grep -qx 'Remote working directory: /' <<<"$out"; then
    record 4 PASS "cd /.. stays in the jail"
  else
    record 4 FAIL "cd /.. stays in the jail" "$(grep 'Remote working directory' <<<"$out")"
  fi
}

# --- 5. ls /mnt fails -----------------------------------------------------
check5() {
  if printf 'ls /mnt\n' | jail_sftp >/dev/null 2>&1; then
    record 5 FAIL "ls /mnt fails inside the jail" "it listed"
  else
    record 5 PASS "ls /mnt fails inside the jail"
  fi
}

# --- 6. port forwarding is refused ----------------------------------------
# ssh -W opens a direct-tcpip channel, the same one -L uses. Only the server's
# administrative refusal proves forwarding is prohibited: OpenSSH prints
# "open failed: administratively prohibited". An authentication or transport
# failure proves nothing (inconclusive, so FAIL), and an allowed forward to a
# refused destination prints "open failed: connect failed", which is FAIL.
check6() {
  local out rc
  out=$(timeout "$TIMEOUT" ssh -o BatchMode=yes -o ExitOnForwardFailure=yes \
          -W 127.0.0.1:22 "$SFTP_HOST" </dev/null 2>&1)
  rc=$?
  if [[ $rc != 0 && $out == *"administratively prohibited"* && $out != *SSH-2.0* ]]; then
    record 6 PASS "port forward (direct-tcpip) refused" "administratively prohibited"
  else
    record 6 FAIL "port forward (direct-tcpip) refused" \
      "rc=$rc, no administrative prohibition seen: $(tail -n 1 <<<"$out")"
  fi
}

# --- 7. upload to /state is 0640 and readable as the agent ----------------
check7() {
  local name="o4b-verify-$TOKEN" local_file mode content
  local_file=$(mktemp)
  printf '%s\n' "$TOKEN" > "$local_file"
  chmod 0644 "$local_file"
  if ! printf 'put %s /state/%s\n' "$local_file" "$name" | jail_sftp >/dev/null 2>&1; then
    rm -f -- "$local_file"
    record 7 FAIL "upload to /state is 0640 and readable as $AGENT_HOST" "put failed"
    return
  fi
  rm -f -- "$local_file"
  mode=$(agent "stat -c %a $STATE_ON_OFFICE2/$name" 2>/dev/null)
  content=$(agent "cat $STATE_ON_OFFICE2/$name" 2>/dev/null)
  printf -- '-rm /state/%s\n' "$name" | jail_sftp >/dev/null 2>&1
  if [[ $mode == 640 && $content == "$TOKEN" ]]; then
    record 7 PASS "upload to /state is 0640 and readable as $AGENT_HOST"
  else
    record 7 FAIL "upload to /state is 0640 and readable as $AGENT_HOST" "mode=${mode:-?} readable=$([[ $content == "$TOKEN" ]] && echo yes || echo no)"
  fi
}

# --- 8. claude can still write its own backup repository ------------------
check8() {
  if agent "test -w /mnt/backups/restic-repo"; then
    record 8 PASS "$AGENT_HOST can still write /mnt/backups/restic-repo"
  else
    record 8 FAIL "$AGENT_HOST can still write /mnt/backups/restic-repo"
  fi
}

check1; check2; check3; check4; check5; check6; check7; check8

if [[ $FAILED == 0 ]]; then
  echo "all 8 checks PASS"
  exit 0
fi
echo "one or more checks FAILED"
exit 1
