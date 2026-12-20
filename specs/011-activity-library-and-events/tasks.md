# Tasks: Activity library and events

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

## Part A — the library (US1, US5) · branch `011-activity-library-and-events`

- [x] T001 Models `ActivityType`, `Division`, `EventType`; links `ActivityModule.activity_type`,
  `EventCategory.division`, `Festival.event_type`; migrations
- [x] T002 Starter file `events/starter/library.json`; `services/library.py` (load starter, link existing, in use,
  copy into an event); data migration that loads the starter and links the live event's activities and groups
- [x] T003 API `library/...` (public read, Admin write, 409 when used), `library/starter/`; module create from an
  activity; casual games from the library; remove `MODULE_PRESETS` and `module-presets/`; schema + client types
- [x] T004 Tests: starter twice does not duplicate; a changed activity leaves past events alone; a used activity
  can't be deleted; switched-off activity leaves the casual list; live data linked by the migration helper; no names
  in code (SC-001)
- [x] T005 Web: Settings → Library (`/work/library`, Admin) with a Workspace card; festivals quick-add, casual form
  and recent games read the library; remove `LOCAL_GAME_PRESETS`; messages en + hi without game names
- [x] T006 `just ci`; local run (phone, en + hi); PR, merge, deploy check

## Part B — who can join (US2, US4 Join) · branch `011-activity-library-and-events-b`

- [x] T007 Eligibility from groups (age on the event day, gender, age not known); old filters as fallback
- [x] T008 Join blocks with the reason; staff entry, Enter many and team entries warn; withdraw before the draw
- [x] T009 Festival who can join, entries open / close; group setting to pick a library group
- [x] T010 Tests (US2 independent test, acceptance 1–2); web: Join with yes / no, My entries; `just ci`; PR, deploy

## Part C — winners and medals (US4) · branch `011-activity-library-and-events-c`

- [x] T011 API winners list with filters; medals per member (public fields only)
- [x] T012 Web `/winners`, medals on profiles, event type on the events list; links from Events and the menu
- [x] T013 Tests (privacy, filters); `just ci`; PR, deploy

## Part D — New event helper and dashboard (US3) · branch `011-activity-library-and-events-d`

- [x] T014 Draft step saved on the event; helper steps 1–5 (phone first)
- [x] T015 Event dashboard with the jobs in order
- [x] T016 Tests (draft at step 3, event with no activities); `just ci`; PR, deploy

## Owner checks

- [ ] T017 SC-002: an Organizer makes and publishes an event on a phone in under 5 minutes
- [ ] T018 Agree to remove the old `/work/festivals` page (after the 2–3 January event)
