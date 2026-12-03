# Decision Moment `01M8WDAGJKER4HXKABA5P68XH7`

- **Mission:** `office4-scheduled-backup-01M8WD9P`
- **Origin flow:** `specify`
- **Slot key:** `specify.scope.source_set`
- **Input key:** `source_set`
- **Status:** `resolved`
- **Created:** `2026-12-02T22:17:09.971471+00:00`
- **Resolved:** `2026-12-02T22:17:11.503613+00:00`
- **Opened by:** `cli`
- **Other answer:** `false`

## Question

How should the backup set be defined? (Asked and answered 2026-12-02 shortly before mission create; recorded here.)

## Options

- All of home, minus excludes
- Explicit list
- Other

## Final answer

All of /home/kgale minus explicit excludes (caches, models, test states, agent-bus scratch); anything new is covered by default

## Rationale

_(none)_

## Change log

- `2026-12-02T22:17:09.971471+00:00` - opened
- `2026-12-02T22:17:11.503613+00:00` - resolved (final_answer="All of /home/kgale minus explicit excludes (caches, models, test states, agent-bus scratch); anything new is covered by default")
