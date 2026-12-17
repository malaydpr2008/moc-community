# Tasks: Festivals, Game Modules, Scoring & Brackets (Slice 03)

**Input**: Design documents from `specs/004-festivals-games-brackets/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/api-contracts.md`, `quickstart.md`

**Organization**: Tasks are grouped by user story (US1–US6) to enable independent implementation and testing. Every task specifies an exact file path.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`–`[US6]`) for story phases only

---

## Phase 1: Setup (Shared App Scaffolding)

**Purpose**: Create the `apps/api/events` Django app skeleton and wire it into Django settings and URL routing.

- [X] T001 Create `events` Django app package files (`__init__.py`, `apps.py`, `admin.py`, `urls.py`, `services/__init__.py`, `tests/__init__.py`) in `apps/api/events/`
- [X] T002 Register `"events"` in `INSTALLED_APPS` in `apps/api/config/settings/base.py` and include `path("api/v1/", include("events.urls"))` in `apps/api/config/urls.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core database models, template registry, scoped permissions, Guest merge continuity, and typed Dexie v2 local storage that all user stories depend on.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T003 Define `Festival` (UUIDv4 PK, `title` max 160, unique `slug` max 160, `description`, `start_date`/`end_date` with `end_date >= start_date`, `venue` max 200, `is_published` default `False`, `is_casual_bucket` default `False` with unique partial constraint for `True`, `status` in `DRAFT`/`OPEN_FOR_REGISTRATION`/`LIVE`/`COMPLETED`/`ARCHIVED`, `version`, `field_updated_at`), `ActivityModule` (UUIDv4 PK, FK `festival`, `name` max 120, unique `(festival, slug)`, `kind` in `GAME`/`CULTURAL`/`OTHER`, `template_type` in `SETS_POINTS`/`WIN_DRAW_LOSS`/`CRICKET_INNINGS`/`GENERIC_SCORE`/`JUDGE_RUBRIC`/`PARTICIPATION`, `template_config` JSONField, `rules_summary`, `display_order`, sync metadata), `EventCategory` (UUIDv4 PK, FK `module`, `name` max 120, `entry_type` in `SOLO`/`DOUBLES`/`TEAM`/`GROUP`, `format` in `MANUAL`/`KNOCKOUT`/`ROUND_ROBIN`, `age_group_filter` max 32, `gender_filter` max 32, `max_participants` nullable, `registration_open` default `True`, sync metadata), `Team`, `TeamMember` (CheckConstraint `member IS NOT NULL OR guest_name != ""`), `EventRegistration` (CheckConstraint exactly one of `member` or `team`; partial unique constraints for active `REGISTERED`/`CHECKED_IN` entries per category; `status` in `REGISTERED`/`CHECKED_IN`/`WITHDRAWN`/`DISQUALIFIED`, `seed_number` nullable, sync metadata), and `Match` (UUIDv4 PK, FK `category`, `round_label` max 64, `round_number` default 1, `bracket_position` nullable, `next_match` self-FK, `next_match_slot` in `""`/`"A"`/`"B"`, `scheduled_at`, `court_or_table` max 64, `side_a_registration`/`side_b_registration`, `side_a_label`/`side_b_label` max 120, `score_payload` JSONField, `winner_registration`, `winner_side` in `""`/`"A"`/`"B"`, `is_draw` default `False`, `status` in `SCHEDULED`/`IN_PROGRESS`/`COMPLETED`/`WALKOVER`/`CANCELLED`, `notes`, `recorded_by`, sync metadata) in `apps/api/events/models.py`
- [X] T004 Generate and apply initial migration `apps/api/events/migrations/0001_initial.py` and register models in `apps/api/events/admin.py`
- [X] T005 [P] Implement game scoring template registry, 5 starter presets (`carrom`, `badminton`, `table_tennis`, `chess`, `cricket`, plus `generic`), `template_config` validators, `score_payload` validators, and `compute_match_outcome()` in `apps/api/events/services/templates.py`
- [X] T006 [P] Implement scoped `RoleAssignment` permission helpers (`can_manage_festival`, `can_score_module`, `can_edit_casual_match`, `can_view_festival`) and DRF permission classes in `apps/api/events/permissions.py`
- [X] T007 [P] Update `merge_guest_into_profile()` in `apps/api/accounts/services/guests.py` to transfer `EventRegistration.member` (deduplicating same-category registrations), `EventRegistration.registered_by`, `Team.captain_member`, `TeamMember.member`, and `Match.recorded_by` when a Guest profile is claimed or merged
- [X] T008 [P] Upgrade `CommunityLocalDB` to Dexie `version(2)` with typed interfaces (`LocalFestivalRecord`, `LocalModuleRecord`, `LocalCategoryRecord`, `LocalRegistrationRecord`, `LocalMatchRecord`) in `apps/web/src/lib/offline/db.ts`
- [X] T009 [P] Mirror game template presets, score validation, and summary/winner computation in TypeScript in `apps/web/src/lib/events/templates.ts`

**Checkpoint**: Foundation ready — models migrated, template registry & scoped RBAC helpers in place, Dexie v2 typed.

---

## Phase 3: User Story 1 - Organizer Creates a Festival, Game Modules & Categories (Priority: P1) 🎯 MVP

**Goal**: Admins/Organizers create, edit, and publish Festivals, add preset or custom Game Modules, and define Event Categories; Public visitors browse published Festivals & Modules while unpublished drafts stay hidden.

**Independent Test**: Sign in as Admin/Organizer, create a festival, add Badminton (preset) and Tug of War (`GENERIC_SCORE`), add categories, verify unpublished draft is hidden from public `/events`, publish it, and verify public `/events`, `/events/[slug]`, and `/events/[slug]/[moduleSlug]` render cleanly with zero private data.

- [X] T010 [US1] Implement serializers for `ModulePresetSerializer`, `FestivalListSerializer`, `FestivalDetailSerializer`, `ActivityModuleSerializer`, `EventCategorySerializer` (with strict `template_config` validation) in `apps/api/events/serializers.py`
- [X] T011 [US1] Implement REST views and URL routes for `GET /api/v1/module-presets/`, `GET/POST /api/v1/festivals/`, `GET/PATCH /api/v1/festivals/{slug}/`, `POST /api/v1/festivals/{slug}/modules/`, `GET /api/v1/festivals/{slug}/modules/{module_slug}/`, `PATCH/DELETE /api/v1/modules/{module_id}/`, `POST /api/v1/modules/{module_id}/categories/`, `GET/PATCH /api/v1/categories/{category_id}/` in `apps/api/events/views.py` and `apps/api/events/urls.py`
- [X] T012 [P] [US1] Create typed frontend API helpers for festivals, module presets, modules, and categories in `apps/web/src/lib/events/api.ts` (regenerating `packages/api-client/src/schema.d.ts` via `just api-types` incrementally as backend endpoint batches land, then verifying in T040)
- [X] T013 [P] [US1] Create `ModuleCard` domain component (Marigold/Emerald Game accent, category count, template badge) in `apps/web/src/components/domain/ModuleCard.tsx`
- [X] T014 [US1] Build Organizer Workspace Festival, Module & Category Builder page (`/work/festivals`) supporting festival creation/publish toggle, one-click game presets, custom `GENERIC_SCORE` config, and category creation in `apps/web/src/app/[locale]/work/festivals/page.tsx`, and wire the `Festivals & Modules` navigation link in `apps/web/src/app/[locale]/work/page.tsx` and Workspace chrome
- [X] T015 [US1] Build public Festivals listing (`/events`), Festival Hub (`/events/[slug]`), and Module Detail shell (`/events/[slug]/[moduleSlug]`) in `apps/web/src/app/[locale]/events/page.tsx`, `apps/web/src/app/[locale]/events/[slug]/page.tsx`, and `apps/web/src/app/[locale]/events/[slug]/[moduleSlug]/page.tsx`

**Checkpoint**: User Story 1 is independently functional and testable (MVP).

---

## Phase 4: User Story 2 - Participant Registration, Team Assembly & Offline Walk-In Check-In (Priority: P1)

**Goal**: Members self-register for open Solo/Doubles/Team categories (picking Directory-opted-in teammates or typed roster labels without exposing non-opted-in members), while Organizers/Scorers register any Member/Guest, assign seeds, and check in walk-ins online or offline.

**Independent Test**: Regular Member self-registers in a Solo category and creates a Team entry using a typed teammate label; Organizer registers a walk-in Guest offline and marks them `CHECKED_IN`; reconnect syncs cleanly; duplicate active registration is blocked; public category list exposes zero PII.

- [X] T016 [US2] Add privacy-safe `TeamMemberPublicSerializer`, `EventRegistrationPublicSerializer` (display name, avatar URL, age group only — zero phone/email/address/DOB/claim_code), and `EventRegistrationCreateUpdateSerializer` (enforcing `registration_open`, `max_participants`, uniqueness, and Directory-opt-in check for member self-registration) in `apps/api/events/serializers.py`
- [X] T017 [US2] Implement `GET/POST /api/v1/categories/{category_id}/registrations/` and `PATCH /api/v1/registrations/{registration_id}/` views and routes in `apps/api/events/views.py` and `apps/api/events/urls.py`
- [X] T018 [P] [US2] Implement `EventRegistrationSyncHandler` (offline walk-in registration creation & status/seed updates with scoped RBAC and field-level LWW/conflict support) in `apps/api/events/services/sync_handlers.py` and register it in `apps/api/sync_engine/handlers.py`
- [X] T019 [US2] Add Member Self-Registration modal (Solo + Doubles/Team with Directory-opted-in teammate picker or typed roster labels) to `apps/web/src/app/[locale]/events/[slug]/[moduleSlug]/page.tsx`
- [X] T020 [US2] Add Organizer/Scorer Registration & Offline Walk-In Check-In manager (register Member/Guest, edit team roster, assign `seed_number`, toggle `CHECKED_IN`/`WITHDRAWN`/`DISQUALIFIED` via offline outbox when disconnected) to `apps/web/src/app/[locale]/work/festivals/page.tsx`

**Checkpoint**: User Stories 1 and 2 work end-to-end online and offline.

---

## Phase 5: User Story 3 - Hybrid Fixtures: Knockout Brackets, Round-Robin Schedules & Manual Matches (Priority: P1)

**Goal**: Organizers generate Knockout brackets (BYEs + winner auto-advance) and Round-Robin schedules (live standings) with regeneration guards, and Scorers/Organizers log Manual matches; Visitors view horizontal trees on desktop and round-by-round tabs on mobile.

**Independent Test**: Generate Knockout bracket for 5 entries (3 BYEs auto-advanced to Round 2), complete a Round 1 match and confirm auto-advance to Round 2; generate Round-Robin for 4 entries (6 matches) and confirm standings recalculate; verify `409` regeneration guard when a match is already started; verify desktop horizontal tree vs. mobile round tabs.

- [X] T021 [P] [US3] Implement Knockout bracket generator (seeded + random draw, non-power-of-2 BYEs, `next_match` + `next_match_slot`, Round 1 BYE auto-advance, `advance_knockout_winner()`, `checked_in_only` toggle, regeneration guard) and Round-Robin circle schedule generator in `apps/api/events/services/brackets.py`
- [X] T022 [P] [US3] Implement live Round-Robin standings calculator (`played`, `won`, `drawn`, `lost`, `score_for`, `score_against`, `score_diff`, `points`, sorted by `points DESC, score_diff DESC, won DESC, display_name ASC`) in `apps/api/events/services/standings.py`
- [X] T023 [US3] Add `MatchPublicSerializer`, `MatchCreateUpdateSerializer`, `StandingsRowSerializer`, and views/routes for `POST /api/v1/categories/{category_id}/generate-bracket/`, `POST /api/v1/categories/{category_id}/generate-round-robin/`, `GET /api/v1/categories/{category_id}/standings/`, `POST /api/v1/categories/{category_id}/matches/`, and `GET/PATCH /api/v1/matches/{match_id}/` in `apps/api/events/serializers.py`, `apps/api/events/views.py`, and `apps/api/events/urls.py`
- [X] T024 [P] [US3] Mirror Round-Robin standings computation in TypeScript for offline recalculation in `apps/web/src/lib/events/standings.ts`
- [X] T025 [P] [US3] Create responsive `BracketTreeDesktop` (`≥ 1024px` horizontal round columns with connectors, seed badges, BYE pills, winner Emerald highlight) and `BracketTabsMobile` (`< 768px` round tabs with stacked match cards + Score CTA) in `apps/web/src/components/domain/BracketTreeDesktop.tsx` and `apps/web/src/components/domain/BracketTabsMobile.tsx`
- [X] T026 [P] [US3] Create responsive `StandingsTable` (sticky participant column on mobile horizontal scroll, `tabular-nums`, top-2 highlight) in `apps/web/src/components/domain/StandingsTable.tsx`
- [X] T027 [US3] Wire Bracket / Standings / Matches tabs into `apps/web/src/app/[locale]/events/[slug]/[moduleSlug]/page.tsx` and add Generate Bracket / Generate Round-Robin (with `checked_in_only` toggle & replace confirmation) + Add Manual Match controls to `apps/web/src/app/[locale]/work/festivals/page.tsx`

**Checkpoint**: Full hybrid fixture management and responsive desktop/mobile visualization operational.

---

## Phase 6: User Story 4 - Offline-Capable Touch Match Scoring Across All Game Templates (Priority: P1)

**Goal**: Assigned Scorers and Organizers score matches offline or online using template-adaptive touch controls (`SETS_POINTS`, `WIN_DRAW_LOSS`, `CRICKET_INNINGS`, `GENERIC_SCORE`), syncing via `sync_outbox` with scoped RBAC, Knockout winner auto-advance, and `SyncConflict` logging on concurrent edits.

**Independent Test**: Go offline, score and reload one match of each template type in `/work/score/[matchId]`, complete a match, reconnect to verify sync & winner advancement, and verify concurrent offline edits create a reviewable `SyncConflict` in `/work/conflicts`.

- [X] T028 [US4] Implement `MatchSyncHandler` (supporting tournament updates + offline manual/casual match creation, accepting `casual_preset` when `category_id` is omitted so offline casual logging works on fresh devices, template validation, Knockout winner auto-advancement, scoped RBAC enforcement, and field-level LWW conflict creation) in `apps/api/events/services/sync_handlers.py` and register it in `apps/api/sync_engine/handlers.py`
- [X] T029 [US4] Extend `build_pull_delta()` in `apps/api/sync_engine/services.py` and `SyncPullResponseSerializer` in `apps/api/sync_engine/serializers.py` to delta-pull `festivals`, `modules`, `categories`, `registrations`, and `matches` (strictly privacy-projected), and add `GET /api/v1/work/assignments/` in `apps/api/events/views.py`
- [X] T030 [US4] Update `apps/web/src/lib/offline/sync-client.ts` to upsert pulled `festivals`, `modules`, `categories`, `registrations`, and `matches` into Dexie while preserving unsynced local outbox fields
- [X] T031 [P] [US4] Create `TouchScoreStepper` (`56×56px` `+`/`-` courtside buttons, set/board tabs, optional Carrom Queen toggle, `tabular-nums`) and `MatchScorerPanel` (adaptive UI for `SETS_POINTS`, `WIN_DRAW_LOSS`, `CRICKET_INNINGS`, `GENERIC_SCORE`, `Save Draft` + `Complete Match` / `Walkover`) in `apps/web/src/components/domain/TouchScoreStepper.tsx` and `apps/web/src/components/domain/MatchScorerPanel.tsx`
- [X] T032 [US4] Build offline-capable Match Scorer page (`/work/score/[matchId]`) reading from Dexie + API fallback, writing locally first to `localDb.matches` + `sync_outbox`, and update `/work` Workspace dashboard (`apps/web/src/app/[locale]/work/page.tsx`) to list assigned festivals and active/upcoming matches with one-tap Score links in `apps/web/src/app/[locale]/work/score/[matchId]/page.tsx`

**Checkpoint**: Offline courtside scoring across all 4 game templates, delta sync, and conflict review work end-to-end.

---

## Phase 7: User Story 5 - Offline Festival Pre-Caching & Casual Match Logging (Priority: P2)

**Goal**: One-tap "Make Available Offline" festival bundle caching with Sync Drawer management, plus standalone Casual match logging and public Casual board outside formal festivals.

**Independent Test**: Click "Make Available Offline" on a published festival, go offline, browse its modules/brackets from Dexie, refresh/remove cache in Sync Drawer; sign in as regular Member, log a casual match against a quick opponent name in `/casual/new`, and verify it appears on public `/casual` without appearing in `/events`.

- [X] T033 [P] [US5] Implement system Casual bucket service (`get_or_create_casual_festival()`, proactive provisioning of the 6 default casual game modules/categories on bucket creation and during `sync/pull`, plus casual match creation/edit rules enforcing Directory-opted-in opponent check or quick `side_b_label`) in `apps/api/events/services/casual.py`
- [X] T034 [US5] Implement `GET /api/v1/festivals/{slug}/offline-bundle/`, `GET/POST /api/v1/casual/matches/`, and `PATCH /api/v1/casual/matches/{match_id}/` views and routes in `apps/api/events/views.py` and `apps/api/events/urls.py`
- [X] T035 [P] [US5] Implement `downloadFestivalOffline()`, `listOfflineFestivals()`, and `removeOfflineFestival()` helpers in `apps/web/src/lib/events/offline-bundle.ts` and `OfflineFestivalButton` component in `apps/web/src/components/domain/OfflineFestivalButton.tsx`
- [X] T036 [US5] Wire `OfflineFestivalButton` into `apps/web/src/app/[locale]/events/[slug]/page.tsx` and wire the Offline Festivals section (`Refresh` / `Remove Cache`) into `apps/web/src/components/sync/SyncDrawer.tsx`
- [X] T037 [US5] Build public Casual Match board (`/casual`) and offline-capable Member Casual Match logger (`/casual/new`, defaulting Side A to signed-in member, Side B from Directory-opted-in members or quick opponent name, reusing `MatchScorerPanel`) in `apps/web/src/app/[locale]/casual/page.tsx` and `apps/web/src/app/[locale]/casual/new/page.tsx`

**Checkpoint**: Offline festival download and Casual match logging fully operational.

---

## Phase 8: User Story 6 - Bilingual (`en` / `hi`) Parity & Live Home Showcase (Priority: P2)

**Goal**: Complete English and Hindi translations across all Slice 03 screens and replace Slice 00 placeholder Home cards with live published festival and recent match data.

**Independent Test**: Switch between `en` and `hi` on `/`, `/events`, `/events/[slug]`, `/events/[slug]/[moduleSlug]`, `/casual`, `/casual/new`, `/work`, `/work/festivals`, and `/work/score/[matchId]` — `pnpm check:i18n` passes with 100% key parity and Home displays live published festivals & recent matches.

- [X] T038 [P] [US6] Add all Slice 03 English and Hindi translation keys (festivals, game presets/templates, brackets, standings, touch scorer, offline download, casual matches, workspace builder, empty/error states) with 100% key parity in `apps/web/messages/en.json` and `apps/web/messages/hi.json`
- [X] T039 [US6] Replace Slice 00 placeholder preview cards on Home (`apps/web/src/app/[locale]/page.tsx`) with live featured published Festival hero, quick Game Module chips, and recent completed/live Matches strip (with bilingual empty states and offline Dexie fallback)

**Checkpoint**: All 6 user stories are complete in both English and Hindi across Desktop Web and Mobile PWA.

---

## Phase 9: Polish, Automated Tests & Verification Gate

**Purpose**: Regenerate typed API client, write comprehensive automated backend tests (templates, brackets, standings, RBAC, privacy, offline sync, conflicts, casual & guest merge), run `just ci`, and verify live Docker stack.

- [X] T040 Regenerate OpenAPI schema and TypeScript API client (`packages/api-client/src/schema.d.ts`) via `just api-types` and verify zero `drf-spectacular` warnings/errors
- [X] T041 [P] Write backend tests for all 4 game templates, 5 starter presets, Knockout BYEs & winner auto-advance, regeneration guards, and Round-Robin standings in `apps/api/events/tests/test_templates_and_fixtures.py`
- [X] T042 [P] Write backend RBAC and privacy tests confirming unpublished drafts are hidden, scoped Scorers cannot score outside their festival/module, non-opted-in members never leak in casual/team pickers, and public endpoints omit phone/email/address/DOB/claim_code in `apps/api/events/tests/test_rbac_and_privacy.py`
- [X] T043 [P] Write backend offline sync tests for `MatchSyncHandler` and `EventRegistrationSyncHandler` (idempotency, Knockout auto-advance on sync, forbidden scope rejection, concurrent offline edit `SyncConflict` creation & resolution, and extended `sync/pull`) in `apps/api/events/tests/test_offline_sync_matches.py`
- [X] T044 [P] Write backend tests for Casual bucket isolation, creator/Admin-only casual edit rules, and Guest claim/merge preserving registrations, teams, and matches in `apps/api/events/tests/test_casual_and_guest_merge.py`
- [X] T045 Run full verification gate (`just ci`), apply migrations to running Docker `community_db`, and smoke-test live endpoints and `en`/`hi` routes on `http://localhost:8090` per `specs/004-festivals-games-brackets/quickstart.md`

---

## Dependencies & Execution Order

### Phase Dependencies
- **Phase 1 (Setup)** → **Phase 2 (Foundational)** → **Phases 3–8 (User Stories 1–6)** → **Phase 9 (Polish & Verification)**
- Within Phases 3–8:
  - **US1 (Phase 3)** is the MVP foundation for Festivals/Modules/Categories.
  - **US2 (Phase 4)** and **US3 (Phase 5)** build on US1's category routes and workspace page.
  - **US4 (Phase 6)** builds on US3's `Match` model and adds offline scoring + sync pull/push.
  - **US5 (Phase 7)** builds on US4's `MatchScorerPanel` and Dexie sync helpers.
  - **US6 (Phase 8)** completes `en`/`hi` parity and live Home integration.

### Parallel Opportunities
- **Phase 2**: T005, T006, T007, T008, T009 can all run in parallel once T003–T004 are done.
- **US1**: T012 and T013 can run in parallel with T010–T011.
- **US3**: T021, T022, T024, T025, T026 can run in parallel.
- **US5**: T033 and T035 can run in parallel.
- **Phase 9**: T041, T042, T043, T044 can all run in parallel.

## Implementation Strategy

- **MVP Increment**: Phases 1–3 (T001–T015) deliver Organizer Festival/Module/Category management + public browsing.
- **Full Slice 03**: Complete Phases 4–9 sequentially with parallel batches inside each phase, finishing with `just ci` green and live Docker smoke verification.

---

## Phase 10: Convergence

- [X] T046 Add an inline Module Template Config editor in `apps/web/src/app/[locale]/work/festivals/page.tsx` (calling `PATCH /api/v1/modules/{module_id}/`) so Admins/Organizers can edit template-specific parameters (`best_of`, `points_to_win`, `track_queen`, `overs_per_side`, `players_per_team`, `score_unit`, `higher_is_better`, `allow_draw`) directly from the UI with bilingual `en`/`hi` labels per FR-004 (partial)
- [X] T047 Add optional Player of the Match and Top Performers rows to the `CRICKET_INNINGS` section of `apps/web/src/components/domain/MatchScorerPanel.tsx` (with bilingual `en`/`hi` labels and `just ci` verification) per US4/AC3 (partial)
