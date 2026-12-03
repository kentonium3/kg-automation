#!/usr/bin/env bash
# install-office4-backup.sh — run on office4 as kgale (never root, never sudo).
#
# Idempotent install of office4's nightly restic backup client side:
#   1. refuse to run as root;
#   2. check office2's LAN host key (known_hosts entry for 192.168.1.158)
#      against the fingerprint office2 reports over the tailnet;
#   3. ensure the passphrase-less backup key ~/.ssh/office4_backup_ed25519;
#   4. add or replace the `Host office2-backup` stanza in ~/.ssh/config
#      between marker comments (never duplicated);
#   5. install the producer script, excludes and systemd --user units, then
#      `systemctl --user daemon-reload`;
#   6. NOT enable the timer — activation is a separate, later step;
#   7. create ~/.local/state/office4-backup (0700).
#
# Contract: kitty-specs/office4-scheduled-backup-01M8WD9P/contracts/office4-backup-contract.md §4
# and data-model.md ("office4 SSH client stanza").
#
# Env: O4B_SRC_DIR (default: this script's directory) holds office4-backup.sh,
# excludes.txt, office4-backup.service and office4-backup.timer.
# O4B_AGENT_HOST (default office2-claude) is the tailnet path to office2.
set -euo pipefail

OFFICE2_LAN_IP=192.168.1.158
AGENT_HOST=${O4B_AGENT_HOST:-office2-claude}
SRC_DIR=${O4B_SRC_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
say() { printf '==> %s\n' "$*"; }

# --- 1. never root --------------------------------------------------------
[[ $(id -u) != 0 ]] || die "refusing to run as root; run as kgale without privilege escalation"
[[ -n ${HOME:-} && -d $HOME ]] || die "HOME is unset or not a directory"

SSH_DIR="$HOME/.ssh"
KNOWN_HOSTS="$SSH_DIR/known_hosts"
SSH_CONFIG="$SSH_DIR/config"
KEY="$SSH_DIR/office4_backup_ed25519"
LIB_DIR="$HOME/.local/lib/office4-backup"
UNIT_DIR="$HOME/.config/systemd/user"
STATE_DIR="$HOME/.local/state/office4-backup"
BEGIN_MARK="# >>> office4-backup >>>"
END_MARK="# <<< office4-backup <<<"

for f in office4-backup.sh excludes.txt office4-backup.service office4-backup.timer; do
  [[ -f $SRC_DIR/$f ]] || die "source file missing: $SRC_DIR/$f"
done

# --- 2. host key ----------------------------------------------------------
say "step 2: compare office2's ed25519 host-key fingerprint (tailnet vs LAN known_hosts)"
remote_fp=$(ssh -o BatchMode=yes "$AGENT_HOST" "ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub" </dev/null \
  | awk '/\(ED25519\)/ { print $2; exit }') || true
[[ -n $remote_fp ]] || die "could not read office2's ed25519 host-key fingerprint via $AGENT_HOST"
say "office2 reports (tailnet):  $remote_fp"

local_fps=$( { ssh-keygen -F "$OFFICE2_LAN_IP" -l -f "$KNOWN_HOSTS" 2>/dev/null || true; } \
  | awk '$2 == "ED25519" { print $3 }' | sort -u)
[[ -n $local_fps ]] || die "no ED25519 entry for $OFFICE2_LAN_IP in $KNOWN_HOSTS; refusing to trust the LAN path"
say "known_hosts ($OFFICE2_LAN_IP): $(tr '\n' ' ' <<<"$local_fps")"
[[ $local_fps == "$remote_fp" ]] \
  || die "host-key fingerprint mismatch for $OFFICE2_LAN_IP: known_hosts has '$(tr '\n' ' ' <<<"$local_fps")', office2 reports '$remote_fp'"
say "fingerprints match"

# --- 3. backup key --------------------------------------------------------
say "step 3: backup key $KEY"
install -d -m 0700 "$SSH_DIR"
if [[ -f $KEY ]]; then
  say "key already present; not regenerating"
else
  ssh-keygen -q -t ed25519 -N '' -C office4-backup -f "$KEY" </dev/null
  say "generated a new key with no passphrase (unattended runs)"
fi
[[ -f $KEY.pub ]] || die "public key missing: $KEY.pub"
say "public key for Kent's setup-office4-backup-account.sh step:"
cat "$KEY.pub"

# --- 4. client stanza -----------------------------------------------------
say "step 4: Host office2-backup stanza in $SSH_CONFIG"
tmp_cfg=$(mktemp "$SSH_DIR/.config.o4b.XXXXXX")
trap 'rm -f -- "$tmp_cfg"' EXIT
{
  if [[ -f $SSH_CONFIG ]]; then
    awk -v b="$BEGIN_MARK" -v e="$END_MARK" '
      $0 == b { skip = 1; next }
      $0 == e { skip = 0; next }
      !skip { print }' "$SSH_CONFIG"
  fi
  cat <<EOF
$BEGIN_MARK
Host office2-backup
  HostName $OFFICE2_LAN_IP
  User office4-backup
  IdentityFile ~/.ssh/office4_backup_ed25519
  IdentitiesOnly yes
  BatchMode yes
  StrictHostKeyChecking yes
  ConnectTimeout 20
  ServerAliveInterval 30
  ServerAliveCountMax 4
$END_MARK
EOF
} > "$tmp_cfg"
chmod 0600 "$tmp_cfg"
mv -f -- "$tmp_cfg" "$SSH_CONFIG"
trap - EXIT

# --- 5. files and units ---------------------------------------------------
say "step 5: install script, excludes and units"
install -d -m 0755 "$LIB_DIR" "$UNIT_DIR"
install -m 0755 "$SRC_DIR/office4-backup.sh" "$LIB_DIR/office4-backup.sh"
install -m 0644 "$SRC_DIR/excludes.txt" "$LIB_DIR/excludes.txt"
install -m 0644 "$SRC_DIR/office4-backup.service" "$UNIT_DIR/office4-backup.service"
install -m 0644 "$SRC_DIR/office4-backup.timer" "$UNIT_DIR/office4-backup.timer"
systemctl --user daemon-reload

# --- 7. local state dir ---------------------------------------------------
say "step 7: state dir $STATE_DIR (0700)"
install -d -m 0700 "$STATE_DIR"
chmod 0700 "$STATE_DIR"

# --- 6. timer stays disabled ----------------------------------------------
say "installed. The timer is NOT enabled. After Kent's account setup, the verifier"
say "and a healthy first run (quickstart steps 5-7), activate with:"
say "  systemctl --user enable --now office4-backup.timer"
