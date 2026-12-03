# Decision Moment `01M8WDADQBYW38MBXCC9ANF4EA`

- **Mission:** `office4-scheduled-backup-01M8WD9P`
- **Origin flow:** `specify`
- **Slot key:** `specify.security.repo_identity`
- **Input key:** `repo_access_identity`
- **Status:** `resolved`
- **Created:** `2026-12-02T22:17:07.051270+00:00`
- **Resolved:** `2026-12-02T22:17:08.548314+00:00`
- **Opened by:** `cli`
- **Other answer:** `false`

## Question

Which office2 account should office4's nightly backup log in as? (Asked and answered 2026-12-02 shortly before mission create; recorded here.)

## Options

- New restricted account
- Keep using claude
- Other

## Final answer

New restricted account: a dedicated SFTP-only office2 account owning only the office4 repository; Kent runs the Tier 0 account setup and the Tailscale SSH ACL change

## Rationale

_(none)_

## Change log

- `2026-12-02T22:17:07.051270+00:00` - opened
- `2026-12-02T22:17:08.548314+00:00` - resolved (final_answer="New restricted account: a dedicated SFTP-only office2 account owning only the office4 repository; Kent runs the Tier 0 account setup and the Tailscale SSH ACL change")
