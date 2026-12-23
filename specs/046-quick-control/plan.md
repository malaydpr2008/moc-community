# Implementation Plan: Quick control

**Created**: 2026-12-23 | **Spec**: [spec.md](spec.md) | **Decision**: [ADR 0016](../../docs/adr/0016-event-admins.md)

## One tap is one command

`ControlAction` (events/0048) keeps what was tapped, by whom, when, and every field it changed with the value before. The phone
gives it an id and sends it through `sync_outbox` like every other change, so it works without internet and never counts twice.
It is a command and not a record to edit: it is not pulled to phones.

| Part | Where |
|---|---|
| What each tap does, and how it is taken back | `events/services/control.py` |
| The list of places with what is live and next | `events/services/control_board.py` |
| What needs somebody | `events/services/needs.py` |
| The page's data | `GET /api/v1/festivals/<slug>/control/`, `private, no-store` |

- Start sets match, game and event day live. Undo puts back exactly these fields. It is refused when somebody changed them
  since, when points were scored, or when the next match has begun.
- Two phones never work on one event at the same moment: each action locks the event row.
- Alerts about a start or a result wait 10 seconds, so that Undo can stop them.
- Finals keep their time unless the organizer ticks them. Someone with a task for one game cannot move other matches.
- A race without a draw takes its places from taps. A stage program with judges takes them only from complete marks without a tie.

- What is late or too long comes with each match (`late_after`, `long_after`), from two fields of the event.
- `also_playing` names who is live elsewhere. Races are left out: they last too long to say where somebody is.
- A place sends 12 items at most. `more_today` has the number and the end of the rest, for the end of the day.
- The black button asks `control/count/` once a minute. This also starts the alerts, so they go out while any staff page is open.

## On the phone

- `useControl` shows the last board with the waiting taps on top (`withWaiting` in `lib/control.ts`). The board is kept in
  `sync_meta` under `control:<slug>` and removed at sign-out.
- The views (result, places, late, early) are behind the `#` of the address. Back closes them.
- The service worker keeps the page itself in the cache `control-page`, also when it was reached through a link, and fetches it
  again after an update of the app. The page holds no data.

## Repairs found on the way

- Calling the next performer (spec 030) failed on PostgreSQL, because the lock also covered empty joined rows. The tests use
  SQLite, which has no such locks. The whole test suite was run once on PostgreSQL to look for more; there were none.
- One change that made the server fail held up all changes behind it. Now only this one answers `TRY_AGAIN` and stays on the phone.
- A tap made while a sync was already running waited up to 30 seconds. Now it goes out right after that sync.
