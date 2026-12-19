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

- [x] T018 `Follow` model + endpoints; members' own entries followed; device follows merged on sign-in; tests
- [x] T019 Follow ☆ buttons on players / teams (hub items, groups); My event block on the hub
- [x] T020 `PushSubscription`, `PushSent`; key / subscribe / unsubscribe endpoints; `pywebpush` sender after commit; tests with the sender mocked
- [x] T021 Triggers: important notice; followed match live; followed match result; 10-minutes-before check on feed reads; grouping; expired removal
- [x] T022 Service worker push + click handlers; "Notify me" button with iPhone install steps; turn off per event
- [x] T023 `.env.example` and `infra/docker/prod.env.example` list the three WEBPUSH names; `just ci`; PR, merge, deploy check; Android test

## Part D (owner request, 2026-12-19)

- [x] T025 Info desk editable by global Editors too (`can_edit_event_info`); tests
- [x] T026 Role assignment: Organizer, Scorer and Judge may be limited to one event; site-wide roles and unknown events refused (400); tests
- [x] T027 Members page: "Which events" choice next to the role and the event name on role badges; Workspace events page shows an event-only Organizer just their events and hides "create event"; `lib/roles.ts` + tests; messages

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

## Build notes (Part C)

- Migration `events/0007_follows_and_alerts`: `Follow` (member, registration), `PushSubscription` (event, endpoint, keys, language, member, device follows), `PushSent` (subscription, key; one row per alert).
- `GET/POST /api/v1/festivals/<slug>/follows/`: GET takes `?ids=` for device follows and returns followed, own entries and their matches (My event). POST (signed in) adds and removes. Device follows move to the member's saved list on the first visit after sign-in.
- `GET /api/v1/push/key/`, `POST /api/v1/push/subscribe/` and `POST /api/v1/push/unsubscribe/`. With empty keys alerts are off: the key reply says `enabled: false`, subscribe answers 503, and the web hides the card.
- Triggers: an important notice (on create, or when an edit marks it important) goes to every phone subscribed to the event. Match signals send "live" (status becomes in progress) and "result" (completed or walkover) to followers of either side. "In 10 minutes" is checked on live-feed reads, at most once a minute per event. Alerts are sent after commit in a background thread. `PushSent` keeps each alert to one per phone. Push services' 404/410 replies remove the subscription.
- Alert texts are in the phone's language (en/hi) and open the event page. The service worker shows the alert and focuses or opens the page when tapped. Live then result share a tag, so the newer one replaces the older.
- Web: ☆ on hub cards, My event cards and a game's participant list; the member's own entries show a person icon. The card became an overlay link so the star is a real button. "Notify me" card: iPhone/iPad without the installed app get the Add to Home Screen steps; a blocked permission gets a short explanation.
- Tests: `events/tests/test_alerts.py` (5, sender mocked), `src/lib/alerts.test.ts`. Checked locally: My event with a device follow and filled stars (412 px). Real delivery needs the server keys and a phone (owner's Android check, SC-005).

## Build notes (Part D)

- The server already honoured event-only roles for every right (`scope_festival_id` in `events/permissions.py`); only the members page lacked the choice. `AdminRoleAssignView` now refuses an event scope for Admin, Editor and Member and for an unknown event.
- Tests: `events/tests/test_event_roles.py` (Editor and event Organizer edit info; the event Organizer is refused on another event; scope rules) and `src/lib/roles.test.ts`.
