# Tasks: The community site's layout (the parent site)

**Input**: [spec.md](spec.md), [plan.md](plan.md). **Not started**: waiting for the owner's yes.

## Phase 1: Setup

- [ ] T001 Constitution 2.1.0 in `.specify/memory/constitution.md` (plan 10 § 9 + IV sync badge), own commit
- [ ] T002 CI grep for fixed samaj, event and game names (`scripts/check-fixed-names.sh`, job step in `ci.yml`)

## Phase 2: Foundation (blocks all stories)

- [ ] T003 `core.SiteSettings` model, migration, admin; `GET/PATCH /api/v1/site/` with logo and cover uploads (Admins)
- [ ] T004 `Festival.is_current`, `cover`, `short_name`; migration
- [ ] T005 `events/services/current.py`: resolution (flag → live today → next upcoming → none), 60 s cache, cleared on save; tests
- [ ] T006 `POST /festivals/{slug}/make-current/` (Organizers, Admins; one at a time; drafts refused); tests
- [ ] T007 `lib/nav.ts` navigation config + Vitest (visitor, member, staff; with and without current event)
- [ ] T008 Rewrite `app-shell.tsx`: header, phone top bar, bottom bar, ☰ menu, profile menu; sync pill rule; theme toggle in footer and profile menu
- [ ] T009 Footer component (about line, contact if set, install, language, dark mode, ©)
- [ ] T010 Regenerate `packages/api-client`

## Phase 3: US1 + US8 Current event and home page (P1)

- [ ] T011 `GET /api/v1/home/` (current event + section counts, latest winners, upcoming 3, past 3, rankings top 3); tests incl. privacy
- [ ] T012 New `HomePageClient.tsx`: current-event card with plain state text, quick buttons, winners, upcoming / past, rankings, sections hidden when empty; empty-site cover card and Admin hint
- [ ] T013 Organizer control "Make this the current event" on the event (Workspace) + "Choose the next current event" hint

## Phase 4: US2 + US3 Event mini-site and events index (P1)

- [ ] T014 `GET /festivals/{slug}/sections/`; tests
- [ ] T015 `events/[slug]/layout.tsx`: event header (cover, name, dates, place, state, Share) + scrolling event menu
- [ ] T016 Sub-pages `schedule`, `draws`, `results`, `winners` from existing data; `photos`, `news` placeholders hidden until 013/014
- [ ] T017 Move the activity page to `events/[slug]/activities/[activity]`
- [ ] T018 `/events` index: current, upcoming, past by year
- [ ] T019 Redirects in `next.config` (incl. `/hi`), tests

## Phase 5: US4 + US7 Header, settings, correct texts (P1)

- [ ] T020 `/work/settings/site` form (Admins; English and Hindi fields; logo and cover)
- [ ] T021 Metadata, share previews and `app/manifest.ts` from settings
- [ ] T022 `/about` page
- [ ] T023 Remove fixed texts (`HomePageClient`, `lib/seo/metadata.ts`, manifest, messages); CI grep passes

## Phase 6: US5 Find samaj people (P2)

- [ ] T024 `GET /api/v1/members/?q=` (alias `directory/`); only opted-in; only allowed details; tests
- [ ] T025 `/members` page (cards, Call / WhatsApp only when allowed, "Show me to samaj members" note); `/directory` redirect

## Phase 7: US6 Stats & rankings (P2)

- [ ] T026 Year filter in `compute_category_standings`; `GET /api/v1/stats/rankings/`, `/stats/rankings/{activity}/?year=`; tests
- [ ] T027 `/stats`, `/stats/[activity]`, `/stats/log` (the casual form moved); `/casual` redirects

## Phase 8: Polish

- [ ] T028 Messages in English and Hindi for every new text; i18n parity
- [ ] T029 Lighthouse CI on `/` and an event page (≥ 90 / 95 / 95)
- [ ] T030 `just ci`; PR; merge on green; live checks; `validation.md`; the owner's check on phone and computer (SC-004)

## Order

T001–T010 first; then Phases 3, 4, 5 (P1) in that order; Phases 6 and 7 (P2) can run in parallel; Phase 8 last.
