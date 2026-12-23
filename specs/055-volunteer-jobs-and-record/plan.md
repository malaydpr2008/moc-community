# Implementation Plan: Volunteer controls, scoring jobs and the owner's record

**Created**: 2026-12-23 | **Spec**: [spec.md](spec.md) | **Decision**: [ADR 0019](../../docs/adr/0019-volunteer-jobs-levels-and-record.md)

## Why two people got the same job

`event_admins.give_task` looks only for a task of the same person. Nothing asks whether somebody else has it, and a task covers a whole game for a half
day, so "the same job" is not even defined. The fix is to give the job a thing it belongs to, the match, and let the database hold the rule.

## Scoring job

- `RoleAssignment` gets `scope_match_id` and `scope_category_id` (for groups without matches), and a new role `MATCH_SCORER`. A new role, because
  existing checks read a `SCORER` without a game as "everywhere". As with `EVENT_ADMIN`, nothing opens by accident.
- Two unique constraints: one `MATCH_SCORER` for each `scope_match_id`, one for each `scope_category_id`. There is no second table of jobs that could disagree
  with the rights.
- `events/services/scoring_jobs.py`: `give`, `move(expected_holder)`, `give_back`, `finish`, `propose`.
  - `give` tries to insert inside a savepoint. An `IntegrityError` is the normal answer for the second admin: read the holder, answer `409 already_given`
    with name, giver, time and the next free match.
  - `move` updates `WHERE match = … AND member = expected`. No row changed means `409 changed`, with the holder now.
  - Alerts go out with `transaction.on_commit`.
  - A repeated request of the same admin for the same person answers "given" again, so a lost connection does no harm.
- `finish` is called in the one place where a match becomes finished, for control, live scoring and the sync queue. It deletes the role. Undo gives it back
  when the match is still free.
- `can_edit_match` and `can_start_module` in `events/permissions.py` learn the new role for this match only. The offline queue judges by the time the
  change was made (`accounts/role_time.py`); a finished job is remembered in the record with begin and end, so late work can still be judged.
- A different result for a finished match becomes a `SyncConflict` with both results, which the admins decide.
- The lists of the admins ask again every 10 seconds while they are open.

## Several requests for one match

- `ScoringRequest`: `match`, `member`, `asked_at`, unique on both. It is no role and opens nothing. It goes into `ADDED_TO_EVENT`.
- The alert has the tag `score:<match>` and `renotify: false`, so a second request replaces the text of the first without a sound. A later "given" does not try to
  close alerts on other phones, because iPhones do not allow it. The page behind the alert always asks the server and says "Ravi has this match".
- `give` deletes the winner's other requests at the same time. The other people's requests for this match stay as reserve until its result.

## Permanent controls

| Control | Role |
|---|---|
| Journalist | `EDITOR` of the event, news waits for an OK |
| Match starter | `MATCH_STARTER` of the event, exists |
| Stage list | new role `STAGE` |
| Website help | none, only the approved request |
| Trusted journalist, team leader | a field `trusted` on the role; `TEAM_LEADER` later |

Given by an event admin: scope is the event, end as in `event_days.py`. Given by the owner "for later events too": no event and no end.
To check while building: what `EDITOR` opens today for news and notices, so that "journalist" does not get more than its row.

## Record

- `accounts.VolunteerWork`: `member` with `on_delete=PROTECT`, `work`, `key` (kind and id of what it was done to), `event_name`, `game_name` with `_hi` twins,
  `event_id` as a plain UUID, `began_at`, `done_at`, `points`, `undone`. Unique on `member`, `work`, `key`. No foreign key to anything that can be
  deleted. One flat table is enough; totals are added up when shown.
- `accounts/services/volunteer_work.py`: `note(...)` and `undo(...)`, called from the services that do the work, never from views. Not for practice events and
  not for site admins.
- `PROTECT` meets `clean_up._delete_people` only for cards without an account. A test makes sure that such a card never blocks "Start fresh".
- Joining cards in `guests.py` moves the lines.
- `GET /api/v1/admin/volunteer-record/` and its sheet: `IsGlobalAdmin`, `Cache-Control: private, no-store`, not in the pull of the sync engine. Page
  `/work/settings/volunteer-record`, linked only for site admins.
- `core.history` gets the giving and moving of jobs, but never points.

## Migration

Tasks of volunteers with a half day end when this goes live: rows with `half_day` and the roles `SCORER`, `JUDGE`, `EDITOR` or `MATCH_STARTER`. `EDITOR` and
`MATCH_STARTER` for the whole event stay as controls. Judges for a half day become judges for the event. Roles given by an Admin on "People and roles" are not
touched. This must be live before event admins hand out jobs from 28 December.

## Order

1. Scoring jobs with the rule for one scorer, and the clash page.
2. The record, so that it runs from the first match. Then controls.
3. Trusted journalist. Team leader after the event.

Pictures are shown to the owner before anything goes live.

## As built (2026-12-23)

- One field `scope_item_id` holds the match or the group of a race, so one constraint is enough.
- A finished job is not deleted: it gets an end and `done`, so that Undo can give it back.
- Alerts and cards for scorers: see part 3.
- Only half-day tasks for scoring end at the migration. Other tasks stay until the permanent controls are built.
- `VolunteerWork` has no `began_at`; one time for each line is enough.

Part 2, permanent controls and two results:

- Four roles: `JOURNALIST`, `TRUSTED_WRITER` (needs `JOURNALIST`), `MATCH_STARTER`, `STAGE`. A lasting one has no event and no
  end. `JOURNALIST` is not `EDITOR`, because an editor without an event may post notices and decide about news.
- `services/volunteer_controls.py` switches them. It locks the request, so two admins who tap together wait for each other.
- The old half-day task "journalist" becomes `JOURNALIST` in migration `accounts/0015`. Match starters with half a day stay until it ends.
- `OtherResult` keeps one result for each match and person. `services/other_results.py` compares it with the result that counts.
- Taps in Control send `open: true`. Then a different winner is kept and not taken, also from an admin.
- Only matches, not races or groups with places.

Part 3, simple scoring (decisions 154 to 159):

- `TRUSTED_SCORER` and the way to take a match alone are gone; migration `accounts/0016` removes the rows.
- `scoring_jobs.give` approves the scoring task of who still waits, in the same transaction. `give` and `offer` lock the same request, so giving a match and
  taking the offer back cannot cross.
- `board.scoring` holds two numbers for the button "Scorers". The need "ASKED" is gone, and people who wait only for scoring make no card.
- The volunteer alert opens the page "Scorers" when everybody who waits wants only to score.
