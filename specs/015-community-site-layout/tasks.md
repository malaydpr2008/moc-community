# Tasks: The community site's layout (the parent site)

**Input**: [spec.md](spec.md), [plan.md](plan.md). **Not started**: waiting for the owner's yes.

## Phase 1: Setup

- [x] T001 Constitution 2.1.0 in `.specify/memory/constitution.md` (plan 10 § 9 + IV sync badge), own commit
- [x] T002 CI grep for fixed samaj, event and game names (`scripts/check-fixed-names.sh`, job step in `ci.yml`)

## Phase 2: Foundation (blocks all stories)

- [x] T003 `core.SiteSettings` model, migration, admin; `GET/PATCH /api/v1/site/` with logo and cover uploads (Admins)
- [x] T004 `Festival.is_current`, `cover`, `short_name`; migration
- [x] T005 `events/services/current.py`: resolution (flag → live today → next upcoming → none), 60 s cache, cleared on save; tests
- [x] T006 `POST /festivals/{slug}/make-current/` (Organizers, Admins; one at a time; drafts refused); tests
- [x] T007 `lib/nav.ts` navigation config + Vitest (visitor, member, staff; with and without current event)
- [x] T008 Rewrite `app-shell.tsx`: header, phone top bar, bottom bar, ☰ menu, profile menu; sync pill rule; theme toggle in footer and profile menu
- [x] T009 Footer component (about line, contact if set, install, language, dark mode, ©)
- [x] T010 Regenerate `packages/api-client`

## Phase 3: US1 + US8 Current event and home page (P1)

- [x] T011 `GET /api/v1/home/` (current event + section counts, latest winners, upcoming 3, past 3, rankings top 3); tests incl. privacy
- [x] T012 New `HomePageClient.tsx`: current-event card with plain state text, quick buttons, winners, upcoming / past, rankings, sections hidden when empty; empty-site cover card and Admin hint
- [x] T013 Organizer control "Make this the current event" on the event (Workspace) + "Choose the next current event" hint

## Phase 4: US2 + US3 Event mini-site and events index (P1)

- [x] T014 `GET /festivals/{slug}/sections/`; tests
- [x] T015 `events/[slug]/layout.tsx`: event header (cover, name, dates, place, state, Share) + scrolling event menu
- [x] T016 Sub-pages `schedule`, `draws`, `results`, `winners` from existing data; `photos`, `news` placeholders hidden until 013/014
- [x] T017 Move the activity page to `events/[slug]/activities/[activity]`
- [x] T018 `/events` index: current, upcoming, past by year
- [x] T019 Redirects in `next.config` (incl. `/hi`), tests

## Phase 5: US4 + US7 Header, settings, correct texts (P1)

- [x] T020 `/work/settings/site` form (Admins; English and Hindi fields; logo and cover)
- [x] T021 Metadata, share previews and `app/manifest.ts` from settings
- [x] T022 `/about` page
- [x] T023 Remove fixed texts (`HomePageClient`, `lib/seo/metadata.ts`, manifest, messages); CI grep passes

## Phase 6: US5 Find samaj people (P2)

- [x] T024 `GET /api/v1/members/?q=` (alias `directory/`); only opted-in; only allowed details; tests
- [x] T025 `/members` page (cards, Call / WhatsApp only when allowed, "Show me to samaj members" note); `/directory` redirect

## Phase 7: US6 Stats & rankings (P2)

- [x] T026 Year filter in `compute_category_standings`; `GET /api/v1/stats/rankings/`, `/stats/rankings/{activity}/?year=`; tests
- [x] T027 `/stats`, `/stats/[activity]`, `/stats/log` (the casual form moved); `/casual` redirects

## Phase 8: Polish

- [x] T028 Messages in English and Hindi for every new text; i18n parity
- [ ] T029 Lighthouse CI on `/` and an event page (≥ 90 / 95 / 95)
- [x] T030 `just ci`; PR; merge on green; live checks; `validation.md`; the owner's check on phone and computer (SC-004) — done except the owner's check (see validation.md)

## Notes from the build (2026-12-19)

- T007: the menu rules are tested with Node's own test runner (`pnpm --filter web test`, in CI) instead of Vitest,
  so no new dependency was added.
- T026: rankings count every casual game a member played, also against a typed-in opponent, so they use their own
  tally (`events/services/stats.py`) instead of a year filter on league standings.
- US4: News and Gallery stay out of the menus until specs 013 and 014; until then the computer menu shows
  Home · current event · Events · Stats & rankings · About, and the phone bar Home · event · Events · Stats · Me.
- US5: search by native village and city arrives with spec 010's member details.
- Event dates use the samaj's time zone (`COMMUNITY_TIME_ZONE`, default Asia/Kolkata); the server runs in UTC.
- Page titles no longer repeat the samaj's name (the layout's title template adds it once).

## Order

T001–T010 first; then Phases 3, 4, 5 (P1) in that order; Phases 6 and 7 (P2) can run in parallel; Phase 8 last.

- **Fix after launch (2026-12-19):** the owner found no end date box. The Create event form now has start and end dates, and the event details card in Workspace → Festivals now edits the name, dates, place and description too (the server already accepted them). Renaming keeps the web address. Test: `test_event_details_edited_by_form_set_and_clear_dates`.
