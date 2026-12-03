# Decision Moment `01M8WDAAZPYPDP5NM7S6KRPWKP`

- **Mission:** `office4-scheduled-backup-01M8WD9P`
- **Origin flow:** `specify`
- **Slot key:** `specify.target.destination`
- **Input key:** `backup_destination`
- **Status:** `resolved`
- **Created:** `2026-12-02T22:17:04.246630+00:00`
- **Resolved:** `2026-12-02T22:17:05.661835+00:00`
- **Opened by:** `cli`
- **Other answer:** `false`

## Question

Where should office4's scheduled backups go? (Asked and answered 2026-12-02 shortly before mission create; recorded here.)

## Options

- office2 USB only
- Both: local + office2
- Local only (design v0.2)
- Other

## Final answer

office2 USB only: the sftp repository on office2:/mnt/backups/office4-restic is the single target

## Rationale

_(none)_

## Change log

- `2026-12-02T22:17:04.246630+00:00` - opened
- `2026-12-02T22:17:05.661835+00:00` - resolved (final_answer="office2 USB only: the sftp repository on office2:/mnt/backups/office4-restic is the single target")
