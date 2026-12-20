---

description: "Actionable, dependency-ordered tasks for Spec 022: Simple UX, Modular Event Lists, and Cricket-Only Live Scoreboard"
---

# Tasks: Simple UX, Modular Event Lists, and Cricket-Only Live Scoreboard

**Input**: Design documents from `/specs/022-simple-ux-event-lists/`  
**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/api-and-ui.md](contracts/api-and-ui.md), [quickstart.md](quickstart.md)

**Tests**: Included per Constitution Quality Gates and `SC-006` (privacy, offline-first sync, cricket-only live scoreboard, and no-hardcoded-names CI checks).

**Organization**: Grouped by User Story (`US1`–`US5`) so each story is independently testable and ships cleanly in vertical slices (Parts A–D of [plan.md](plan.md)).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`–`[US5]`) for story phases only
- Exact repository file paths are included in every task description

---

## Phase 1: Setup (Shared Starter Data & Branch Prep)

**Purpose**: Add starter modular category building blocks as site-managed data (Constitution III) before database migrations run.

- [X] T001 Add `"category_modules"` starter list (`FORMAT`: `singles`, `doubles`, `mixed-doubles`, `team`; `GROUP`: `open`, `men`, `women`, `boys`, `girls`; `AGE_TIER`: `all-ages` with `is_default_neutral: true`, `under-12`, `under-16`, `under-19`, `senior-45`) with English and Hindi names in `apps/api/events/starter/library.json`
- [X] T002 [P] Extend `apps/api/events/tests/test_no_names_in_code.py` to assert starter `category_modules` load cleanly from `apps/api/events/starter/library.json` and that no hardcoded category-module option arrays exist in source (avoiding false-positive word greps on ordinary words like `"open"` or `"team"`)

---

## Phase 2: Foundational (Blocking Schema & Core Domain Rules)

**Purpose**: Core database schema, migration, eligibility snapshot support, and `Festival` default that all five user stories depend on.

**⚠️ CRITICAL**: Complete this phase before starting User Story phases.

- [X] T003 Add `CategoryModule` model (`id` UUID PK; `dimension` CharField(16) choices `FORMAT`/`GROUP`/`AGE_TIER`; `name` CharField(120); `name_hi` CharField(120) default `""`; `slug` SlugField(60) with `UniqueConstraint(fields=["dimension", "slug"])`; `entry_type` CharField(16) choices `SOLO`/`DOUBLES`/`TEAM`/`GROUP` blank; `gender` CharField(8) choices `""`/`MALE`/`FEMALE` default `""`; `age_min` PositiveIntegerField null/blank; `age_max` PositiveIntegerField null/blank; `is_default_neutral` BooleanField default `False`; `active` BooleanField default `True`; `display_order` PositiveIntegerField default `100`; `clean()` enforcing dimension-specific field rules and `age_min <= age_max`) in `apps/api/events/models.py`
- [X] T004 Add `CategoryPodium` model (`id` UUID PK; `category` FK `EventCategory` CASCADE `related_name="manual_podium"`; `rank` PositiveSmallIntegerField with `CheckConstraint(rank__in=[1, 2, 3])`; `registration` FK `EventRegistration` CASCADE; `UniqueConstraint(fields=["category", "registration"], name="unique_podium_registration_per_category")`) in `apps/api/events/models.py`
- [X] T005 Update `EventCategory` with snapshot fields (`age_min` PositiveIntegerField null/blank; `age_max` PositiveIntegerField null/blank; `module_signature` CharField(200) default `""`; `source_modules` ManyToManyField `CategoryModule` blank `related_name="categories"`) and change `Festival.who_can_join` default from `MEMBERS` to `STAFF` (preserving existing rows) in `apps/api/events/models.py`
- [X] T006 Create schema + idempotent starter data migration seeding `category_modules` from `library.json` in `apps/api/events/migrations/0020_category_modules_podium.py`
- [X] T007 [P] Update `load_starter()` and `in_use()` to support `CategoryModule` (checking `EventCategory.objects.filter(source_modules=obj).exists()`) in `apps/api/events/services/library.py`
- [X] T008 [P] Update `fits()` eligibility check to evaluate `EventCategory` snapshot fields (`age_min`, `age_max`, `gender_filter`) first, then fall back to `division` and legacy filters in `apps/api/events/services/eligibility.py`

**Checkpoint**: Database schema migrated, starter modules seeded, eligibility snapshot ready — User Story phases can now proceed.

---

## Phase 3: User Story 1 - Combine Modular Building Blocks to Create an Event's Game Categories (Priority: P1) 🎯 MVP

**Goal**: Admins manage `Play format`, `Group`, and `Age tier` modules in Setup & Library, and Organizers combine them inside any event game with live preview, unticking, and deduplication.

**Independent Test**: On a new event, pick a game, combine 2 play formats × 3 groups (6 previews), untick 1 unwanted combo, and save: 5 bilingual categories are created with correct `entry_type` and eligibility snapshots, re-running skips duplicates, and later library edits do not change past events.

### Backend & Shared Logic for User Story 1

- [X] T009 [P] [US1] Implement pure combination naming (`en`/`hi`, omitting `is_default_neutral` labels when combined with other parts), canonical `module_signature` builder, and atomic `combine_categories()` service (skipping existing signatures, snapshotting `entry_type`/`gender_filter`/`age_min`/`age_max`, linking `source_modules`) in `apps/api/events/services/category_modules.py`
- [X] T010 [P] [US1] Add `CategoryModuleSerializer` (enforcing at least one of `name`/`name_hi`, dimension rules, `uses` count) in `apps/api/events/views_library.py` and `CombineCategoriesSerializer` in `apps/api/events/serializers.py`
- [X] T011 [US1] Extend `LibraryListView`, `LibraryDetailView` (409 `{"detail": "in_use"}` on DELETE when used, matching existing library error convention), and `LibraryStarterView` for `category-modules` (with optional `?dimension=FORMAT|GROUP|AGE_TIER`) in `apps/api/events/views_library.py`
- [X] T012 [US1] Add `ModuleCombineCategoriesView` (`POST /api/v1/modules/{module_id}/combine-categories/`, protected by event-manage permission) in `apps/api/events/views.py` and register routes in `apps/api/events/urls.py`
- [X] T013 [P] [US1] Write API tests for `CategoryModule` CRUD, 409 `in_use`, starter idempotency, combination deduplication, bilingual names, and snapshot isolation on later edits in `apps/api/events/tests/test_category_modules.py`

### Frontend for User Story 1

- [X] T014 [US1] Regenerate typed OpenAPI client (`just api-schema`) updating `packages/api-client/` and add `fetchCategoryModules`, `createCategoryModule`, `updateCategoryModule`, `deleteCategoryModule`, and `combineModuleCategories` helpers in `apps/web/src/lib/events/api.ts`
- [X] T015 [P] [US1] Implement pure client-side combination generator and bilingual preview formatter matching backend rules in `apps/web/src/lib/category-modules.ts` with unit tests in `apps/web/src/lib/category-modules.test.ts`
- [X] T016 [US1] Update `/work/library` to show tabs for **Games & Programmes**, **Play formats**, **Groups**, **Age tiers**, and **Event types** (replacing flat Divisions with the 3 modular lists, with confirm-before-delete and switch-off-if-used) in `apps/web/src/app/[locale]/work/library/page.tsx`
- [X] T017 [US1] Build reusable `CategoryCombiner` component using plain user-facing wording (**Build game lists**, **Play format**, **Group**, **Age** — no technical terms like "module" or "category"), with live bilingual preview list, untick checkboxes, single-click save, and ≥ 48 px touch targets in `apps/web/src/components/domain/events/category-combiner.tsx`
- [X] T018 [P] [US1] Add plain-word English and Hindi strings (no technical terms) for library tabs and `CategoryCombiner` in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: User Story 1 is complete and independently verifiable (Part A-1 MVP).

---

## Phase 4: User Story 2 - Per-Game Participant Lists as the Single Source of Truth for Brackets (Priority: P1)

**Goal**: Each category has one clean participant list supporting Singles (bulk tick, search, walk-in, Excel import), Doubles (pick 2 members OR quick pair name), and Teams, with one-tap **Build bracket from list** and locked-bracket deletion protection.

**Independent Test**: Populate an 8-entry Singles list and a 4-pair Doubles list (mixing 2 member-picked pairs and 2 quick-typed pair names), tap **Build bracket from list** on each, add an entry before locking (appears in draw), lock the draw, then verify attempting to delete a placed entry returns a locked-bracket warning with **Unlock draw** / **Mark walkover** options.

### Backend for User Story 2

- [X] T019 [P] [US2] Add `PairEntrySerializer` (validating `entry_type == DOUBLES`, accepting either two members/guests or quick `pair_name`, auto-building `"<Name A> & <Name B>"` when `pair_name` omitted, checking duplicate member in same category → 409 `already_entered`) in `apps/api/events/serializers.py`
- [X] T020 [US2] Implement `remove_registration()` helper (checking if a locked `Draw` or any `Match` references the registration → raising `bracket_locked` with `match_ids`; otherwise deleting registration and pruning its ID from any unlocked draft `Draw.slots`) in `apps/api/events/services/draws.py`
- [X] T021 [US2] Add `CategoryPairCreateView` (`POST /api/v1/categories/{category_id}/pairs/`) and `DELETE` handler on `RegistrationUpdateView` (`DELETE /api/v1/registrations/{registration_id}/` returning 204 or 409 `bracket_locked`) in `apps/api/events/views.py` and register route in `apps/api/events/urls.py`
- [X] T022 [P] [US2] Write API tests for Doubles pairing (2 members, member+guest, quick pair label, duplicate member 409), draft-draw slot pruning on delete, locked-bracket 409 guard, `Festival.who_can_join` defaulting to `STAFF` on new events, and Spec 021 Excel import matching a modular-combined Singles list name cleanly in `apps/api/events/tests/test_event_lists_pairs.py`

### Frontend for User Story 2

- [X] T023 [US2] Regenerate typed API client (`just api-schema`) and add `createCategoryPair` and `deleteRegistration` helpers in `apps/web/src/lib/events/api.ts`
- [X] T024 [P] [US2] Build `PairEntrySheet` component (two fast modes on one sheet: pick Partner 1 & Partner 2 from member register/walk-in, OR type a quick pair name like *"Ramesh & Suresh"*; ≥ 48 px touch targets) in `apps/web/src/components/domain/events/pair-entry-sheet.tsx`
- [X] T025 [US2] Build `CategoryListPanel` component (unified per-category list with bulk tick / walk-in for Singles, `PairEntrySheet` for Doubles, team picker for Teams, delete with confirm + locked-bracket modal offering **Unlock draw** or **Mark walkover**, and prominent **Build bracket from list** CTA linking directly to draw builder) in `apps/web/src/components/domain/events/category-list-panel.tsx`
- [X] T026 [P] [US2] Add English and Hindi strings for `PairEntrySheet`, `CategoryListPanel`, and locked-bracket warnings in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: User Stories 1 and 2 together deliver the complete modular Event List → Bracket source-of-truth workflow (Part A complete).

---

## Phase 5: User Story 3 - Direct Win / Lose / Draw Result Entry, Quick Podium & Cricket-Only Live Scoreboard (Priority: P1)

**Goal**: Non-innings games use a fast, offline-first inline **Win / Lose / Draw** quick-result sheet (no separate set-by-set scoring screen) plus direct 1st/2nd/3rd Quick Podium publishing, while only `CRICKET_INNINGS` matches can go Live and appear in a lightweight **Live Scoreboard** banner on the event page.

**Independent Test**: (a) Tap a non-innings knockout match on the bracket, record **Side A Won** with optional note and court while offline, reload, reconnect, and verify winner advances and syncs; verify **Draw** works on league/group matches and is blocked on knockout. (b) Publish 1st/2nd/3rd directly via Quick Podium on a category with zero match scores. (c) Start a `CRICKET_INNINGS` match and confirm the Live Scoreboard banner appears on `/events/[slug]`, and disappears when completed.

### Backend for User Story 3

- [X] T027 [P] [US3] Update `MatchDetailUpdateView` (`PATCH /api/v1/matches/{match_id}/`) and offline `Match` sync handler (`entity_type = "Match"`) to accept quick-result payloads (`{"quick": true, "summary": "..."}`, `winner_side`, `is_draw`, `status`, `scheduled_at`, `court_or_table`, `notes`), reject `is_draw=True` on `KNOCKOUT`/`THIRD` (`400 draw_not_allowed`), reject `status=IN_PROGRESS` on non-`CRICKET_INNINGS` matches (`400 live_innings_only`), guard clearing a result back to `SCHEDULED` when the downstream knockout match is already decided (`409 next_match_decided`), and auto-advance knockout brackets / recalculate league standings in `apps/api/events/views.py` and `apps/api/events/services/sync_handlers.py`
- [X] T028 [P] [US3] Update `category_podium()` and `member_medals()` to prioritize published `CategoryPodium` entries over computed bracket/league results and add `save_quick_podium()` / `clear_quick_podium()` helpers in `apps/api/events/services/winners.py`
- [X] T029 [US3] Add `QuickPodiumSerializer` in `apps/api/events/serializers.py` and `CategoryPodiumView` (`PUT` & `DELETE /api/v1/categories/{category_id}/podium/`, validating registration ownership, no duplicate registration across ranks, max 1 rank 1, max 1 rank 2, max 2 rank 3) in `apps/api/events/views.py` and register route in `apps/api/events/urls.py`
- [X] T030 [US3] Restrict `live` items in `events/services/live.py` and `HomeView` `matches_live` count strictly to `category.module.template_type == CRICKET_INNINGS` (and `performances_live = 0`), and extend `sections_of()` / `FestivalSectionsView` additively (preserving legacy boolean keys) with `games`, `winners`, `info` (including active notices), and `has_innings` in `apps/api/events/services/live.py`, `apps/api/events/services/current.py`, and `apps/api/events/views.py`
- [X] T031 [P] [US3] Write API tests covering quick Win/Lose/Draw + knockout auto-advance + clear-result `409 next_match_decided` guard + league draw + `draw_not_allowed` + `live_innings_only` + offline `sync/push` (`entity_type: "Match"`) idempotency, Quick Podium publish/unpublish + `member_medals`, and `CRICKET_INNINGS`-only live feed & `has_innings` section flag in `apps/api/events/tests/test_quick_results_podium.py`, and update any impacted Spec 011/015/019 test fixtures expecting old `who_can_join="MEMBERS"` defaults or non-innings live matches in `apps/api/events/tests/`

### Frontend for User Story 3

- [X] T032 [US3] Regenerate typed API client (`just api-schema`) and add `saveCategoryPodium` / `clearCategoryPodium` helpers in `apps/web/src/lib/events/api.ts`
- [X] T033 [P] [US3] Build offline-first `QuickResultSheet` component (inline modal/sheet triggered directly from a bracket or match card for non-innings games: large **Side A Won**, **Side B Won**, **Draw** [only when league/group/manual], **Walkover**, and **Clear result** [disabled when downstream knockout match is decided] buttons, optional short score note, optional scheduled time & court/board inputs; writes to Dexie + `sync_outbox` and syncs when online) in `apps/web/src/components/domain/events/quick-result-sheet.tsx`
- [X] T034 [P] [US3] Build `QuickPodiumPanel` component (select 1st, 2nd, and up to two 3rd-place winners directly from a category's participant list and publish/unpublish with confirm) in `apps/web/src/components/domain/events/quick-podium-panel.tsx`
- [X] T035 [P] [US3] Build lightweight `LiveCricketBanner` component (only polls `/api/v1/festivals/{slug}/live/` every 20s while tab visible when `hasInnings` is true; renders `null` when zero `CRICKET_INNINGS` matches are live; displays current score + one tap to open full scorecard) in `apps/web/src/components/domain/event-site/live-cricket-banner.tsx`
- [X] T036 [P] [US3] Add English and Hindi strings for `QuickResultSheet`, `QuickPodiumPanel`, and `LiveCricketBanner` in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: Direct Win/Lose/Draw offline result feeding, Quick Podium, and Cricket-only Live Scoreboard are complete and testable (Part B complete).

---

## Phase 6: User Story 4 - Simple, Clutter-Free Event Page and Site Navigation for New Users (Priority: P1)

**Goal**: Trim top-level navigation to 4 clear destinations, replace the crowded `LiveHub` event page with 3 clean tabs (**Games & Lists**, **Winners**, **Info**) + optional `LiveCricketBanner`, unify the public Game View (Bracket, Public Participants List, Results), and redirect removed legacy event sub-pages cleanly.

**Independent Test**: On a 375 px phone viewport while signed out, verify 4 bottom nav tabs (`Home`, `Events`, `Winners`, `Sign in`), open an event with no live cricket match and see immediate Game Cards below 3 tabs (zero live-hub boxes, push prompts, follow stars, or duplicate quick links), tap a game to view its category pills, public Participants List (names/photos only), Bracket, and Results, and verify redirects from `/schedule`, `/draws`, `/results`, `/tv` while `/bracket/[categoryId]` still works.

### Implementation for User Story 4

- [X] T037 [P] [US4] Simplify `buildNavigation()` to 4 desktop items (`Home`, `Events`, `Winners`, `About`) and 4 mobile bottom tabs (`Home`, `Events`, `Winners`, `Me / Sign in`), removing `Stats` and duplicate `Current Event` from primary bars, and update unit tests in `apps/web/src/lib/nav.ts` and `apps/web/src/lib/nav.test.ts`
- [X] T038 [P] [US4] Update `AppShell` and `HomePage` to match the simplified navigation (removing `Stats` quick links and duplicate section quick-buttons that pointed to removed sub-pages, while keeping the Current Event hero and Latest Winners prominent) in `apps/web/src/components/domain/app-shell.tsx` and `apps/web/src/app/[locale]/page.tsx`
- [X] T039 [US4] Simplify `EventMenu` to at most 3 tabs (**Games & Lists** default, **Winners** when available, **Info** when `info` or notices exist) in `apps/web/src/components/domain/event-site/event-menu.tsx` and update `apps/web/src/app/[locale]/events/[slug]/layout.tsx`
- [X] T040 [US4] Replace `<LiveHub>` on `/events/[slug]` with `<LiveCricketBanner>` (rendered only when the event has a `CRICKET_INNINGS` module and a live match is in progress) followed immediately by clean Game Cards showing category counts and entry counts in `apps/web/src/app/[locale]/events/[slug]/FestivalHubClient.tsx`
- [X] T041 [US4] Unify the public Game View (`/events/[slug]/activities/[moduleSlug]`): clear category pills at top, 3 clean sub-tabs (**Bracket & Matches** with Print & WhatsApp Share, **Participants List** publicly visible with display names/pair names/photos only, **Results / Standings**), remove Follow stars, and show `<JoinPanel>` only when `festival.who_can_join === "MEMBERS"` in `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx`
- [X] T042 [P] [US4] Include static organizer notices inside the **Info** tab so notices remain readable when Info is filled (without live-hub polling) in `apps/web/src/app/[locale]/events/[slug]/info/page.tsx` and update the back link on direct shareable bracket pages to return to the unified Game View in `apps/web/src/components/domain/bracket/bracket-page.tsx`
- [X] T043 [P] [US4] Redirect legacy public sub-pages `/events/[slug]/draws`, `/events/[slug]/results`, `/events/[slug]/schedule`, and disabled `/events/[slug]/tv` cleanly to `/events/[slug]` (or `/events/[slug]/info` for `/schedule` when info exists) in `apps/web/src/app/[locale]/events/[slug]/draws/page.tsx`, `apps/web/src/app/[locale]/events/[slug]/results/page.tsx`, `apps/web/src/app/[locale]/events/[slug]/schedule/page.tsx`, and `apps/web/src/app/[locale]/events/[slug]/tv/page.tsx`
- [X] T044 [P] [US4] Add automated privacy test verifying public category/game participant lists expose only display names, pair/team names, and avatars (never phone, email, address, or date of birth) in `apps/api/events/tests/test_event_lists_pairs.py` and update `en.json` / `hi.json` labels for the simplified event tabs in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: First-time visitors now experience the clean 4-item navigation, 3-tab event page, and unified Game View (Part C complete).

---

## Phase 7: User Story 5 - Focused Organizer Workspace for a 1–2 Person Team (Priority: P2)

**Goal**: Reorganize `/work` into 3 clear areas (**Events**, **People & Teams**, **Setup & Library**) with a conditional Sync Conflicts banner, replace the fragmented event dashboard + 1,710-line `/work/festivals` with one unified 4-tab **Event Manager** (`Details`, `Lists`, `Brackets & Results`, `Winners`), and route non-innings match edits to `QuickResultSheet` while keeping `CRICKET_INNINGS` linked to the full scorecard.

**Independent Test**: As an Organizer, open `/work` (verify 3 top-level areas and zero Conflicts card when count is 0), open an event into the unified 4-tab Event Manager, add a game + modular categories in **Lists**, add entries, build a bracket and record Win/Lose/Draw results in **Brackets & Results**, publish winners in **Winners**, and confirm visiting `/work/festivals` redirects cleanly to `/work/events`.

### Implementation for User Story 5

- [X] T045 [P] [US5] Simplify `/work` into 3 clear cards (**Events**, **People & Teams** grouping members/import/teams/roles, **Setup & Library** grouping site settings/library/bracket templates), replace the permanent Conflicts card with a top alert banner rendered only when `openConflictsCount > 0`, and keep role-scoped Scorer/Judge quick links in `apps/web/src/app/[locale]/work/page.tsx`
- [X] T046 [US5] Build unified 4-tab `EventManager` component (**Details**: title/dates/venue/cover/publish/self-join toggle/info & notices; **Lists**: add/remove games, `CategoryCombiner`, `CategoryListPanel`; **Brackets & Results**: draw status + link to `/work/draw/[categoryId]`, inline bracket/match list where tapping a non-innings match opens `QuickResultSheet` and tapping a `CRICKET_INNINGS` match opens `/work/scorecard/[matchId]`, plus cultural lineup/judging link; **Winners**: `QuickPodiumPanel` + event awards link) in `apps/web/src/components/domain/events/event-manager.tsx`
- [X] T047 [US5] Wire `/work/events/[slug]` to render `EventManager` (supporting `?tab=details|lists|brackets|winners` deep-links) in `apps/web/src/app/[locale]/work/events/[slug]/page.tsx`, streamline `/work/events/new` into a fast 1-step Create Event form (Title, Type, Dates, Venue → opens `/work/events/[slug]?tab=lists`) in `apps/web/src/app/[locale]/work/events/new/page.tsx`, redirect `/work/events/[slug]/setup` to `/work/events/[slug]?tab=details` in `apps/web/src/app/[locale]/work/events/[slug]/setup/page.tsx`, and remove the "old festivals page" hint in `apps/web/src/app/[locale]/work/events/page.tsx`
- [X] T048 [P] [US5] Retire the 1,710-line legacy `/work/festivals` page by replacing it with a clean redirect to `/work/events` (or `/work/events/[slug]` when `?event=<slug>` is supplied) in `apps/web/src/app/[locale]/work/festivals/page.tsx`
- [X] T049 [P] [US5] Update `/work/draw/[categoryId]` back-navigation so returning from a draw lands directly back on `/work/events/[slug]?tab=brackets` (instead of `/work/festivals`) in `apps/web/src/app/[locale]/work/draw/[categoryId]/page.tsx`
- [X] T050 [P] [US5] Add English and Hindi strings for the 3-area Workspace and 4-tab `EventManager` in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: All 5 User Stories complete; solo organizer runs an entire event inside one unified Event Manager and `/work/festivals` is retired (Part D complete).

---

## Phase 8: Polish & Cross-Cutting Verification

**Purpose**: Final bilingual parity check, schema sync, CI verification, and owner validation walkthrough.

- [X] T051 [P] Audit `apps/web/messages/en.json` and `apps/web/messages/hi.json` to ensure zero missing translation keys, zero technical jargon ("module", "category", "template config"), and zero hardcoded starter game/samaj names
- [X] T052 Run `just api-schema` and full `just ci` gate (lint, typechecks, Django pytest suite including `test_no_names_in_code.py`, privacy tests, offline sync tests, and web unit tests) across `apps/api`, `apps/web`, and `packages/api-client`
- [X] T053 Execute all 5 end-to-end scenarios in `specs/022-simple-ux-event-lists/quickstart.md` (desktop + 375 px mobile, English + Hindi, offline result sync) and record results in `specs/022-simple-ux-event-lists/validation.md`
- [ ] T054 Owner validation check on phone (`SC-001` < 2 min modular categories, `SC-002` < 3 min list-to-bracket, `SC-003` < 2 min 8-player Win/Lose/Draw, `SC-004` ≤ 3 taps for new user, `SC-005` Cricket-only Live Scoreboard)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)** → **Phase 2 (Foundational)**: Must complete sequentially before User Story phases begin.
- **Phase 3 (US1)** & **Phase 4 (US2)** *(Part A)*: US1 creates modular categories; US2 builds participant lists & list→bracket flow on categories (US2 backend T019–T022 can run in parallel with US1 frontend T015–T018).
- **Phase 5 (US3)** *(Part B)*: Depends on Phase 2 (`CategoryPodium`); independent of US1/US2 UI and can be implemented right after Part A (or in parallel on backend).
- **Phase 6 (US4)** *(Part C)*: Depends on Phase 5 (`LiveCricketBanner` & simplified `sections` API) for the Cricket-only Live Scoreboard on the event page.
- **Phase 7 (US5)** *(Part D)*: Integrates `CategoryCombiner` (US1), `CategoryListPanel` (US2), `QuickResultSheet` & `QuickPodiumPanel` (US3) into the unified 4-tab `EventManager`, then retires `/work/festivals`.
- **Phase 8 (Polish)**: Runs after all desired stories are complete.

### Parallel Opportunities

- **Within Phase 2**: T007 (`library.py`) and T008 (`eligibility.py`) can run in parallel once T003–T006 finish.
- **Within US1**: T009 (`category_modules.py`), T010 (`serializers.py`), and T013 (tests) can run in parallel; on web, T015 (`category-modules.ts` + tests) and T018 (messages) can run in parallel.
- **Within US2**: T019 (`PairEntrySerializer`) and T022 (tests) can run in parallel with T024 (`PairEntrySheet`) and T026 (messages).
- **Within US3**: T027 (match quick-result + sync), T028 (`winners.py`), and T031 (tests) can run in parallel; on web, T033 (`QuickResultSheet`), T034 (`QuickPodiumPanel`), T035 (`LiveCricketBanner`), and T036 (messages) are all in separate files and fully parallelizable.
- **Within US4**: T037 (`nav.ts`), T038 (`app-shell.tsx` / `page.tsx`), T042 (`info/page.tsx` + `bracket-page.tsx`), T043 (legacy redirects), and T044 (privacy test + messages) can run in parallel.
- **Within US5**: T045 (`/work`), T048 (`/work/festivals` redirect), T049 (`/work/draw` back link), and T050 (messages) can run in parallel.

---

## Implementation Strategy

### Incremental Vertical Delivery (Recommended)
1. **Part A (MVP — Phases 1–4, T001–T026):** Modular Category Library + Event Combination Matrix + Unified Participant Lists (Singles, Doubles pairing, Teams) as source of truth for brackets → run `just ci` & verify `SC-001`, `SC-002`.
2. **Part B (Phase 5, T027–T036):** Inline Win/Lose/Draw offline result sheet + Quick Podium + Cricket-only Live Scoreboard → run `just ci` & verify `SC-003`, `SC-005`.
3. **Part C (Phase 6, T037–T044):** Simplified 4-item navigation + 3-tab public Event Page + unified Game View + legacy redirects → run `just ci` & verify `SC-004`, `SC-006`.
4. **Part D (Phase 7–8, T045–T054):** Simplified 3-area Workspace + 4-tab Event Manager + retire `/work/festivals` + full `quickstart.md` validation.


---

## Phase 9: Convergence

**Purpose**: Close remaining gaps identified during the codebase convergence audit against `spec.md`, `plan.md`, and the project constitution.

- [X] T055 Add inline match-selection callback and innings-only link support to `apps/web/src/components/domain/BracketTreeDesktop.tsx` and `apps/web/src/components/domain/BracketTabsMobile.tsx` so tapping non-innings bracket matches in `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx` opens `QuickResultSheet` inline (instead of routing to legacy `/work/score/[matchId]`) and innings matches open `/work/scorecard/[matchId]` per FR-005 / US3 (contradicts)
- [X] T056 Add offline-capable walk-in guest quick-add for `SOLO` lists in `apps/web/src/components/domain/events/category-list-panel.tsx` using `enqueueMemberMutation` and `enqueueRegistrationMutation` from `apps/web/src/lib/offline/sync-client.ts`, merging unsynced local `registrations` from Dexie so walk-in entries work offline and sync automatically per FR-003 / FR-012 / US2 / Constitution I (missing)
- [X] T057 Update `apps/web/src/components/domain/events/quick-result-sheet.tsx` to advance or clear the linked `next_match_id` slot locally in `localDb.matches` when saving offline knockout results, and pass `canClear` into `QuickResultSheet` in `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx` per FR-005 / FR-012 / Constitution I (partial)
- [X] T058 Render `<LiveCricketBanner>` above `<EventMenu>` in `apps/web/src/app/[locale]/events/[slug]/layout.tsx` using `sections?.has_innings` (keeping the fallback inside `apps/web/src/app/[locale]/events/[slug]/FestivalHubClient.tsx` only for unpublished drafts where `withHeader` is true) so the Live Scoreboard strip sits between the Event Header and the 3-tab bar across all event tabs per FR-008 / US3 AS4 / US4 (partial)
- [X] T059 Add privacy-safe `avatar_url` to `TeamMemberPublicSerializer` in `apps/api/events/serializers.py` and render member and pair partner photos (with fallback) in the Participants List of `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx` and `apps/web/src/components/domain/events/category-list-panel.tsx` per FR-009 / US2 AS1 / US4 (partial)
- [X] T060 Gate the **Events** and **People & Teams** cards in `apps/web/src/app/[locale]/work/page.tsx` using `manageScope` and `isMemberStaff` from `apps/web/src/lib/roles.ts` so limited-role helpers (`SCORER`, `JUDGE`, `MEMBER_MANAGER`) see only the areas and assigned work relevant to their role per FR-011 / US5 AS3 (partial)
- [X] T061 Expose active `registrations_count` on `ActivityModuleSerializer` in `apps/api/events/serializers.py` for display on `apps/web/src/components/domain/ModuleCard.tsx`, and surface direct Share and Print actions on the Bracket tab of `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx` per FR-009 / US4 (partial)
- [X] T062 Regenerate typed OpenAPI client (`just api-schema`), add/update API and web tests covering T055–T061, and verify full `just ci` passes with zero regressions per Constitution VI / SC-006 (partial)
