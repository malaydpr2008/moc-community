# Tasks: The event page as the live hub

**Input**: [spec.md](spec.md), [plan.md](plan.md). Approved by the owner 2026-12-19 ("yes go ahead with spec 019").

## Part A (P1)

- [x] T001 Role `EDITOR` (global); `can_post_notice` (event Organizers, Admins, Editors); role shown in member roles UI
- [x] T002 `EventNotice` model + migration; notices list/create/edit/remove endpoints; tests (rights, removed hidden)
- [x] T003 `events/services/live.py`: feed builder (live, up next, just finished, highlights, notices), delayed and stale flags, version; tests
- [x] T004 `GET /festivals/{slug}/live/?v=` with unchanged reply and 5 s cache; drafts hidden; privacy test
- [x] T005 Home payload: live counts per live event (events index)
- [x] T006 Regenerate `packages/api-client`
- [x] T007 Web `lib/live.ts`: relative time, "Updated 10 s ago", item state helpers + unit tests
- [x] T008 `useLiveFeed` hook: 15 s polling while visible, `?v=`, offline mark
- [x] T009 `LiveHub` on the Overview: before / during / after layouts; notice band; Live now; Up next; Just finished; highlights; quick links
- [x] T010 Notices: list on the Overview; "Post a notice" form (bilingual, Important, activity) with edit and remove for staff
- [x] T011 Schedule: filters (day, activity, place), state badges incl. Delayed and Cancelled, "Now", staff Move form
- [x] T012 Events index: live counts on Live now cards; search by name; year and activity filters
- [x] T013 Messages en + hi; `just ci`; local run; PR, merge, deploy check

## Part B (P2)

- [x] T014 `EventInfo` model + endpoints (public read, Organizer edit); contacts' phone only with consent; tests
- [x] T015 Info sub-page (view + Organizer edit form, bilingual) and menu entry; places feed the Move form's place picker
- [x] T016 TV mode page: screens, 12 s cycle, important notice interrupt (30 s), clock, logo, settings on the computer, pin
- [x] T017 "Open TV mode" for staff on the event page; messages; `just ci`; PR, merge, deploy check

## Part C (P2)

- [ ] T018 `Follow` model + endpoints; members' own entries followed; device follows merged on sign-in; tests
- [ ] T019 Follow ☆ buttons on players / teams (hub items, groups); My event block on the hub
- [ ] T020 `PushSubscription`, `PushSent`; key / subscribe / unsubscribe endpoints; `pywebpush` sender after commit; tests with the sender mocked
- [ ] T021 Triggers: important notice; followed match live; followed match result; 10-minutes-before check on feed reads; grouping; expired removal
- [ ] T022 Service worker push + click handlers; "Notify me" button with iPhone install steps; turn off per event
- [ ] T023 `.env.example` and `infra/docker/prod.env.example` list the three WEBPUSH names; `just ci`; PR, merge, deploy check; Android test

## Finish

- [ ] T024 `validation.md`; the owner's checks (SC-004 at the event, SC-005 alerts on Android)

## Build notes (Part A)

- The schedule's places come from the matches' place text; named places come with Info (Part B).
- "Event type" filter on the events index is left out: events have no type yet.
- The Overview now asks the server and the device copy at the same time; a device store that never
  answers (seen in a headless browser, possible in private modes) no longer leaves the page loading.
- Local run (screenshots, phone size, English and Hindi): red Important band, Live now with score,
  Delayed and Upcoming in Up next, Just finished with the winner, notices, "Updated 4 s ago"; schedule by
  day with states and place filter; events index Live now with "1 live", search, year and activity filters.
  Posting notices and moving matches from the page are covered by API tests, not clicked locally (no
  sign-in in the local run).

## Build notes (Part B)

- `EventInfo` is one row per event (migration `events/0006_event_info`). Places, contacts and Q&A are JSON lists; empty rows are dropped on save. A contact's phone reaches the public only when "agreed to show" is ticked; Organizers always see it.
- `GET/PUT /api/v1/festivals/<slug>/info/`. The current-event menu shows "Info" only when it has content.
- TV mode lives at `/events/<slug>/tv` (noindex). Settings (screens, pin, seconds 5–60, default 12) stay in the computer's browser storage. A new important notice takes over the screen for 30 s. The screen stays awake (wake lock) and a double-click toggles full screen. The standings screen uses the first round-robin group.
- Checked locally at 412 px (Info) and 1920×1080 (TV, English and Hindi). The clock and scores use the normal font for legibility from far away.
