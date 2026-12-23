# Implementation Plan: Volunteer jobs, levels and record

**Created**: 2026-12-23 | **Spec**: [spec.md](spec.md) | **Decision**: [ADR 0019](../../docs/adr/0019-volunteer-jobs-levels-and-record.md)

## What exists and what is missing

| Today | Missing |
|---|---|
| `VolunteerRequest`: what somebody offers. Approving gives no right | The free job that fits, and "reserve" |
| `event_admins.give_task` makes a `RoleAssignment` with a half day and an end | It checks only the same person. Two people can have the same task |
| `take_task` and `drop_tasks` delete the row, "Start fresh" and deleting an event too | A record that outlives them |
| `core.history` knows who did what, but is emptied by "Start fresh" | Points kept apart from the history |

## Data

- `events.VolunteerJob`: `festival`, `kind`, `module` (may be empty), `half_day`, `seat` (1, 2, …), `label` and `label_hi`, `holder`, `assignment`
  (one to one, may be empty: website help and stage list have no role). Unique on event, kind, game, half day and seat. `NULL` games need
  `nulls_distinct=False` (PostgreSQL 15 and later; checked by hand on SQLite).
- "All days" against one half day cannot be a database rule. `give` locks the event row first, as `choose` does, and then looks for
  jobs that overlap. The test runs on PostgreSQL with two connections.
- `accounts.VolunteerRecord`: `member`, `festival_id` as a plain UUID, names and dates copied, `kind`, game name copied, `half_day`, `counts`,
  `points`, `ended`. No foreign key to the event, so nothing deletes it. It is made when the job is given and closed when it ends.
- `accounts.VolunteerPoint`: `record`, `work`, `key` (kind and id of the match, performance or post). Unique on `record`, `work`, `key`.
- `MemberProfile.volunteer_level`, empty by default. It is set only through a service.

## Rules in code

- `events/services/volunteer_jobs.py`: `give`, `move`, `add_seat`, `give_back`, `best_free_job`. `give_task` and `take_task` in `event_admins.py`
  become thin calls to it, so there is one way to give a job.
- `accounts/services/volunteer_points.py`: `count(member, festival, work, key)` and `uncount(...)`. It finds the job that held at the time of the
  work, by the time on the phone. Without a job it does nothing.
- Called from the services that start, finish and undo (`control.py`, `live.py`, `sync_handlers.py`, `news.py`), not from views.
- Levels widen what a job allows inside the existing checks of `events/permissions.py`. A test walks through the whole table of the spec.
- `clean_up.py`: `VolunteerJob` goes into `ADDED_TO_EVENT`; records and points do not. Joining two cards (`guests.py`) moves them.

## Order

1. Jobs and records (stories 1 to 3), before 28 December, because event admins hand out jobs from that day on.
2. Points (story 4), before the practice day on 30 December.
3. Levels (story 5): the level "senior" if time is left, "team leader" after the event. Nothing in 1 and 2 depends on it.

Pictures of the volunteer page, the list for admins and the record in "Me" are shown to the owner before they go live.
