# Decision Moment `01M8WDHZ1644W61SWBEZ0G499Z`

- **Mission:** `office4-scheduled-backup-01M8WD9P`
- **Origin flow:** `plan`
- **Slot key:** `plan.access.transport`
- **Input key:** `access_transport`
- **Status:** `resolved`
- **Created:** `2026-12-02T22:21:14.150228+00:00`
- **Resolved:** `2026-12-02T22:22:38.733054+00:00`
- **Opened by:** `cli`
- **Other answer:** `false`

## Question

How does the dedicated office2 access account connect: a jailed SFTP-only account through office2's sshd over the LAN, or a restic rest-server service on office2 with append-only mode?

## Options

- Jailed SFTP over LAN sshd
- rest-server append-only
- Other

## Final answer

Jailed SFTP over LAN: sshd Match User drop-in with internal-sftp and a chroot to the backup folder, key-only, no shell or forwarding; reached at office2's LAN address; not in the Tailscale SSH ACL

## Rationale

_(none)_

## Change log

- `2026-12-02T22:21:14.150228+00:00` - opened
- `2026-12-02T22:22:38.733054+00:00` - resolved (final_answer="Jailed SFTP over LAN: sshd Match User drop-in with internal-sftp and a chroot to the backup folder, key-only, no shell or forwarding; reached at office2's LAN address; not in the Tailscale SSH ACL")
