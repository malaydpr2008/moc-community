# Implementation Plan: Activity library and events

**Branch**: `011-activity-library-and-events` (parts: `-b`, `-c`, `-d`) | **Date**: 2026-12-20 | **Spec**: [spec.md](spec.md)

## Summary

The samaj's games, programmes, groups and event types become data that Admins manage, and nothing about them stays
in code. Members get one place for winners and their medals; organizers get a short New event helper. Four parts,
each live when ready:

| Part | Stories | What goes live |
|---|---|---|
| A | US1, US5 | The library: activities, groups, event types (Settings → Library); starter list; events and casual games use it; no game names in code (grep test) |
| B | US2, US4 (Join) | Groups decide who fits (age from date of birth, gender); Join blocks with the reason, staff entry warns; withdraw before the draw; My entries; event: who can join, entries open / close |
| C | US4 | `/winners` (by event, year, activity, group), medals on member profiles, event type on the events list |
| D | US3 | The New event helper (5 steps, a draft after each step) and the event dashboard |

## Changed assumption

The spec says the live site has no events. **That is no longer true**: "Cultural and Sports Event" (2–3 January
2027) is live with activities and groups. So every model change keeps its data:

- New links are optional (null) and filled by a data migration: event activities are linked to library activities
  by slug or name; groups with an age / gender filter are linked to the matching library group.
- The old age / gender filters stay and keep working until Part B switches to groups; nothing is removed while the
  event runs. `/work/festivals` stays reachable until the owner agrees to remove it (after the event).

## Decisions taken (owner may change)

- **Starter list.** A data file (`events/starter/library.json`) loaded by the migration (so the live site and casual
  games keep working) and again with **Load starter list** in Settings. Loading adds only what is missing (by its
  short code), so it never duplicates; an Admin may then change or delete anything.
- **Result styles stay in code** (spec assumption): Sets and points, Win / draw / lose, Cricket innings, Any score,
  Judges' marks, Taking part only. Their names are the result style, not a game.
- **Deleting** an activity, group or event type that is used is refused with "switch it off instead".
- **Casual games** offer the active activities that have a match result style (not judges' marks or taking part).
  Matches already logged keep their game.
- **Team games** (spec 017) stay as they are; later an activity may point to its team game.

## Technical Context

- Django + DRF (`apps/api`), Next.js + next-intl (`apps/web`). No new dependencies.
- Rights: Admin manages the library; anyone may read active items (the casual form and the event helper need them).
- History: `core/history.record()` for library changes.
- i18n: every name has English and Hindi.

## Data

- **ActivityType** (new): `name`, `name_hi`, `slug` (unique short code; the old preset keys with `-`), `icon`
  (emoji), `colour` (`#rrggbb`), `kind` (GAME / CULTURAL / OTHER), `template_type` (result style),
  `template_config`, `rules_summary`, `rules_summary_hi`, `entry_kind` (SOLO / DOUBLES / TEAM), `active`,
  `display_order`, timestamps. Same name allowed only with another result style.
- **Division** (new, shown as "Group"): `name`, `name_hi`, `slug`, `age_min`, `age_max` (both optional, years on the
  event day), `gender` ("" any / MALE / FEMALE), `display_order`, `active`.
- **EventType** (new): `name`, `name_hi`, `slug`, `icon`, `display_order`, `active`.
- **ActivityModule** gains `activity_type` (FK, null, set null). **EventCategory** gains `division` (FK, null,
  protect). **Festival** gains `event_type` (FK, null, protect).
- Part B: **Festival** gains `who_can_join` (MEMBERS / STAFF), `entries_open_at`, `entries_close_at`.

## Design

### Part A — the library

- `events/services/library.py`: `load_starter()` (idempotent by slug), `link_existing()` (modules by slug or name,
  groups by filters), `in_use(obj)`, `module_values(activity)` (the copy made when an activity is added to an event,
  FR-003).
- API `library/activities/`, `library/activities/<id>/`, the same for `divisions` and `event-types`, and
  `library/starter/` (POST). GET is public (active only; Admins may ask for all with `?all=1`); writes are Admin.
  `DELETE` of a used item → 409 `in_use`.
- Module create takes `activity_type_id` (and still `preset_key`, now a library slug) and copies the rules.
- Casual: `get_or_create_casual_festival()` makes a casual activity for each active library activity with a match
  result style; `get_casual_category_for_preset(slug)` finds it by slug (old keys with `_` still work).
  `module-presets/` is removed (the web uses the library).
- Web: `/work/library` (Admin; Workspace card): three lists with add / change / switch off / delete (ask first);
  result styles with plain names and one-line help; Load starter list. The festivals page's quick-add, the casual
  form (`/stats/log`) and the recent games filter read the library. `LOCAL_GAME_PRESETS` and
  `LOCAL_CULTURAL_PRESETS` are removed. The casual form keeps the last list in `localStorage` for offline use.
- SC-001: `apps/api/events/tests/test_no_names_in_code.py` reads the starter file and fails when a starter name is
  in the API or web source or the messages (result style names are allowed).

### Part B — who can join

- `events/services/eligibility.py`: `fits(member, category, on_date)` → `(ok, reason)`; age from date of birth on
  the event's first day; unknown age → allowed with "age not known". Falls back to the old filters when a group has
  no library group.
- Join (member) refuses with the reason; staff entry, Enter many and team entries warn only.
- Withdraw before the draw (registration removed while the group has no matches). My entries on `/me`.
- Festival `who_can_join`, `entries_open_at`, `entries_close_at`; the group's Join shows open / closed.

### Part C — winners and medals

- API `winners/` (published winners of published events; filters year, activity, group) and medals per member
  (public: name, photo, place, event, activity, group only).
- Web `/winners` with filters and share; medals on `/members/<id>` and `/me`; event type on the events list.

### Part D — New event helper and dashboard

- `/work/events/new` (steps Basics, Activities, Groups, Entries, Check and publish); the event is saved as a draft
  after each step with its step number, so a helper who leaves comes back at the same step.
- `/work/events/<slug>`: the jobs in order (entries, draws, schedule, scorers and judges, results, winners), each
  linking to the existing screens.

## Constitution check

- I (no fixed names): the point of this spec; the grep test keeps it.
- II (privacy): winners and medals show names and photos only.
- III (two languages, plain words): all new screens in English and Hindi; "Event, Activity, Group, Entry, Draw,
  Winners".
- IV (phones): cards, 48 px targets, no tables on phones; ask before deleting, Undo where it can be undone.
- V (offline): scoring, judging and walk-in entries unchanged; the casual form works offline with the saved list.

## Notes per part

- **Part A.** The starter list is loaded by migration `0015` and linked the live event's activities by slug or
  name (`carrom-2` → the library's Carrom). Groups are linked only when their old age / gender filter matches a
  library group exactly; others keep the old filters until Part B. The old age list was bands (Under 16 = 12–15);
  library groups are "up to" (Under 16 = up to 15), as the spec says. The grep test checks games and programmes
  in code and screen texts, and event types in code only (they are ordinary words such as "meeting"). Migration
  `0004` now reads the starter file instead of the removed presets.

### Part B (done)

- `events/services/eligibility.py`: `fits()` (library group first, else the old filters; age on the event's first
  day; a missing age or gender is allowed and reported as `unknown`), `entries_state()`, `join_check()`,
  `draw_made()` (matches or a performance order), `can_withdraw()` (own entry or team captain, before the draw).
- API: `GET categories/<id>/join/` (what the Join button says), `GET me/entries/`; member Join returns 400 with the
  code (`not_fit`, `closed`, `not_yet`, `staff_only`, `full`) and 409 `already_joined`; member withdraw after the draw
  returns 400 `draw_made`. Enter many returns `misfits` (entered, but do not fit). Staff entries are never blocked.
- Festival `who_can_join`, `entries_open_at`, `entries_close_at`; group `division_id` (+ read-only `division`,
  `age_on`).
- Changed rule: spec 017 team entries flagged a player whose gender was not filled in; now only a known mismatch is
  flagged (as the spec says for age). `MemberProfile.age_group` stays for now (still shown in places and used by the
  old filters when a date of birth is missing); it goes when every live group uses a library group.
- Web: Join panel on the activity page (Join / why not / withdraw with ask and Undo), My entries on `/me`, Entries
  settings and "Who can join this group" in the event workspace, and a staff warning when the person does not fit.

### Part C (done)

- `events/services/winners.py`: each podium row also carries `activity_slug` (library activity, else the event's
  activity), `activity_icon`, `division_slug` and `year`. `all_winners()` lists every published event's podiums,
  newest first, with the year / activity / group choices; `member_medals()` finds the member's places (alone, in a
  pair or a team).
- API `GET winners/?year=&activity=&group=` (public) and `GET members/<id>/medals/` (signed-in members; people in
  the directory, or yourself; name, photo and places only). Festivals carry `event_type` (read) and
  `event_type_id` (write).
- Web: `/winners` with filter chips and share; "All winners" on `/events` and Winners in the menus; medals on
  `/me` and on a new `/members/<id>` page (linked from Find samaj people); the event type on event cards and a
  "Kind of event" choice in the event workspace. The menu's My entries now opens the new My entries card.
- A member page exists only for signed-in members, as the directory does; there is no public profile.

### Part D (done)

- `Festival.setup_step` (1-5 = the helper's step to come back to; 0 = set up). `events/services/setup.py`:
  `set_activities()` / `set_groups()` make the event's activities and an activity's groups the ticked library ones;
  unticked ones go only when nothing is in them (no entries, matches or performances) and are otherwise kept and
  named. New groups take the library group's names, the activity's entry kind (singles / pairs / teams) and a
  knockout (stage activities: manual). `dashboard()` gives the jobs in order with counts.
- API `PUT festivals/<slug>/library-activities/`, `PUT modules/<id>/library-groups/`,
  `GET festivals/<slug>/dashboard/` (the event's managers only).
- Web: `/work/events` (my events; drafts open the helper at their step), `/work/events/new` and
  `/work/events/<slug>/setup?step=N` (Basics, Activities, Groups, Entries, Check and publish; saved on each Next),
  `/work/events/<slug>` (the jobs in order, linking to the existing screens; per-group Draw links). The Workspace's
  Events card opens `/work/events`; `/work/festivals` stays reachable ("Open the old event page", and with
  `?event=<slug>` from the dashboard) until the owner agrees to remove it (T018).
- Cover photo and map are not in the helper (kept short); they stay in the event page settings.

