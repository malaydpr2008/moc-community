---

description: "Actionable, dependency-ordered task list for Slice 04: Cultural & Other Event Modules"
---

# Tasks: Cultural & Other Event Modules (Slice 04)

**Input**: Design documents from `/specs/005-cultural-event-modules/`
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/cultural-api.md`, `quickstart.md`

**Organization**: Tasks are grouped by user story (`US1`–`US6`) following the priority order in `spec.md`, with Setup, Foundational, and Polish/Verification phases.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`–`[US6]`) for story phases only
- Exact repository file paths included in every task

---

## Phase 1: Setup & Schema Configuration

**Purpose**: Prepare OpenAPI enum overrides and verify existing cultural foundations before schema and service work begins.

- [X] T001 Add `PerformanceEntryStatusEnum` (`events.models.PerformanceEntry.Status`) override to `SPECTACULAR_SETTINGS["ENUM_NAME_OVERRIDES"]` in `apps/api/config/settings/base.py` to prevent `drf-spectacular` enum collisions (0 warnings target)
- [X] T002 [P] Inspect and extend `apps/web/src/lib/events/templates.ts` with TypeScript interfaces for `JudgeRubricCriterion` (`key`, `label`, `max_score`, `weight`), `JudgeRubricConfig` (`criteria`, `show_individual_judge_scores_publicly`), and client-side weighted total calculation helper (`computeJudgeTotal`) quantized to 2 decimal places
- [X] T003 [P] Add complete bilingual `en` and `hi` translation keys for Cultural modules, rubric presets, lineup management, Judge Rubric Sheet, Organizer cultural results/tie review/publication, late-sync lock notices, and `PARTICIPATION` showcases in `apps/web/messages/en.json` and `apps/web/messages/hi.json` (100% key parity)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core database schema, migration, RBAC helper, template presets/validators, and Dexie v3 offline store required before any user story can execute.

**⚠️ CRITICAL**: Complete Phase 2 before starting User Stories 1–6.

- [X] T004 Extend `EventCategory` (`winners_published: BooleanField(default=False)`, `winners_published_at: DateTimeField(null=True, blank=True)`) and `EventRegistration` (`performance_title: CharField(max_length=200, blank=True, default="")`), and create `PerformanceEntry` (UUIDv4 PK, `category`, `registration`, `title_or_topic` max 200, `order_number` PositiveIntegerField default 1, `status` choices `SCHEDULED`/`PERFORMING`/`COMPLETED`/`ABSENT`, `computed_total_score` DecimalField(7,2) nullable, `final_rank` PositiveIntegerField nullable, `award_label` max 120, `remarks`, `version`, `field_updated_at`, `UniqueConstraint(["category", "registration"])`, `clean()` verifying same category) and `JudgeScore` (UUIDv4 PK, `entry`, `judge_member`, `criterion_scores` JSONField, `total_score` DecimalField(7,2) default `0.00`, `comment`, `is_submitted` default `False`, `version`, `field_updated_at`, `UniqueConstraint(["entry", "judge_member"])`) in `apps/api/events/models.py`
- [X] T005 Generate and apply Django migration `apps/api/events/migrations/0002_cultural_modules.py` and register `PerformanceEntry` and `JudgeScore` in `apps/api/events/admin.py`
- [X] T006 [P] Add `can_judge_module(member, module)` helper in `apps/api/events/permissions.py` returning `True` for global Admin/Organizer, festival Organizer, or `RoleAssignment(role=JUDGE)` scoped globally, to the festival, or to the specific module (and `False` for unassigned Judges, Scorers, or regular Members)
- [X] T007 [P] Extend `apps/api/events/services/templates.py` with Cultural starter presets (`singing`, `poetry`, `speech`, `custom_cultural`, `participation`), `JUDGE_RUBRIC` & `PARTICIPATION` `template_config` validators (non-empty `criteria`, unique keys, positive `max_score`, positive `weight`, boolean `show_individual_judge_scores_publicly` defaulting to `False`), `validate_criterion_scores()` enforcing `0 <= score <= max_score` with `0.5` step precision, and `compute_judge_total_score()` (`Decimal` quantized `0.01`, `ROUND_HALF_UP`)
- [X] T008 Create `apps/api/events/services/cultural.py` implementing `populate_category_lineup()` (from active `REGISTERED`/`CHECKED_IN` registrations copying `registration.performance_title`), `recompute_performance_score()` (arithmetic mean of submitted `is_submitted=True` `JudgeScore.total_score` quantized `0.01`), `recompute_module_scores()` (safe recomputation when rubric weights change), `build_cultural_results_summary()` (per-judge breakdown, submitted/draft counts, tie detection, suggested ranks excluding `ABSENT`), and `publish_category_winners()` / `unpublish_category_winners()`
- [X] T009 [P] Upgrade Dexie `CommunityLocalDB` to `version(3)` in `apps/web/src/lib/offline/db.ts` with typed `LocalPerformanceRecord` and `LocalJudgeScoreRecord` interfaces, `[entry_id+judge_member_id]` compound index on `judge_scores`, and `winners_published` / `winners_published_at` / `performances_count` on `LocalCategoryRecord`
- [X] T010 [P] Extend `apps/web/src/lib/offline/sync-client.ts` with `enqueuePerformanceMutation()` (`entity_type: "PerformanceEntry"`), `enqueueJudgeScoreMutation()` (`entity_type: "JudgeScore"`), and `pullDelta()` upsert handling for `performances` and `judge_scores` with unsynced-field protection
- [X] T011 [P] Extend `apps/web/src/lib/events/offline-bundle.ts` so downloading/refreshing a festival for offline use stores `performances` and `judge_scores` (own scores for Judges) into Dexie `localDb.performances` and `localDb.judge_scores`

**Checkpoint**: Models migrated, rubric engine and Dexie v3 offline store ready — User Stories 1–6 can proceed.

---

## Phase 3: User Story 1 — Cultural Module Setup, Rubric Presets & Stage Lineup (Priority: P1) 🎯 MVP

**Goal**: Admins/Organizers create Cultural/Other modules from starter presets (Singing, Poetry, Speech, Custom, Participation), edit rubric criteria, accept optional member-submitted performance titles on registration, assign Judges, and build/reorder the stage performance lineup.

**Independent Test**: Create a Singing module from preset, customize a criterion, register 3 participants (including 1 Guest and 1 with `performance_title`), populate & reorder the lineup (`#1`, `#2`, `#3`), and verify assigned Judges see the category in `/work`.

### Implementation for User Story 1

- [X] T012 [US1] Extend `EventRegistrationSerializer` (including `performance_title` and read-only `performance_summary` with `title_or_topic`, `final_rank`, `award_label`, `winners_published` when present), `EventCategorySerializer` (exposing `winners_published`, `winners_published_at`, `performances_count`), `ActivityModuleSerializer` (exposing `has_existing_scores` warning flag), and add `PerformanceEntrySerializer` and `PerformanceEntryWriteSerializer` in `apps/api/events/serializers.py`
- [X] T013 [US1] Update `ModuleDetailUpdateDeleteView` (recomputing module scores via `recompute_module_scores()` when rubric criteria/weights change), `CategoryRegistrationListCreateView` (accepting optional `performance_title`), and `WorkAssignmentsView` (returning `assigned_cultural_categories` with `scored_count` and `total_performances_count` for Judges and Organizers) in `apps/api/events/views.py`
- [X] T014 [US1] Implement `CategoryPerformanceListCreateView` (`GET`/`POST /api/v1/categories/{category_id}/performances/`), `CategoryPopulateLineupView` (`POST /api/v1/categories/{category_id}/populate-lineup/`), and `PerformanceDetailUpdateDeleteView` (`PATCH`/`DELETE /api/v1/performances/{entry_id}/`) in `apps/api/events/views.py`, wire routes in `apps/api/events/urls.py`, and implement/register `PerformanceEntrySyncHandler` (`entity_type="PerformanceEntry"`) in `apps/api/events/services/sync_handlers.py`, `apps/api/sync_engine/handlers.py`, and `apps/api/sync_engine/services.py` (`pull_deltas` for `performances`) so US1 lineup edits work offline immediately
- [X] T015 [US1] Regenerate OpenAPI schema and typed client via `just api-schema` (`packages/api-client/src/schema.d.ts`) and add typed cultural API helpers in `apps/web/src/lib/events/api.ts` (Note: re-run `just api-schema` after T020 and T027 add remaining endpoints)
- [X] T016 [US1] Build `apps/web/src/components/domain/CulturalLineupManager.tsx` enabling Organizers/Admins to populate lineup from registrations, add/edit `title_or_topic`, reorder `order_number`, update stage `status` (`SCHEDULED`/`PERFORMING`/`COMPLETED`/`ABSENT`), set `award_label`/`remarks`, and save offline-first via `enqueuePerformanceMutation`
- [X] T017 [US1] Extend `apps/web/src/app/[locale]/work/festivals/page.tsx` to support Cultural/Other module creation from Singing/Poetry/Speech/Custom/Participation presets, inline `JUDGE_RUBRIC` criteria editor (add/edit/reorder/remove criteria, `max_score`, `weight`, `show_individual_judge_scores_publicly` toggle, with warning banner if `has_existing_scores` is true), and embedded `CulturalLineupManager` for cultural categories
- [X] T018 [US1] Update `apps/web/src/app/[locale]/work/page.tsx` to display assigned Cultural categories for Judges and Organizers with scored progress (`X / Y Scored`) and direct navigation to `/work/judge/[categoryId]`

**Checkpoint**: Organizers can configure Cultural modules/rubrics, build stage lineups, and Judges see assigned cultural categories in `/work`.

---

## Phase 4: User Story 2 — Offline-Capable Judge Rubric Scoring & Strict Judge Isolation (Priority: P1)

**Goal**: Assigned Judges score performers offline or online via a touch-friendly Royal Indigo Judge Rubric Sheet with half-point precision and auto-calculated totals, while strictly isolated from viewing or modifying any other Judge's scores.

**Independent Test**: Assign Judge A and Judge B to a Singing category; take Judge A offline, score 3 performers with `0.5` values and remarks, reload offline, reconnect to sync, and verify Judge B sees a clean empty sheet with zero Judge A data.

### Implementation for User Story 2

- [X] T019 [US2] Add `JudgeScoreSerializer` and `JudgeScoreUpsertSerializer` in `apps/api/events/serializers.py` ensuring `judge_member` is always bound to the authenticated actor and never leaks other Judges' data
- [X] T020 [US2] Implement `CategoryJudgeSheetView` (`GET /api/v1/categories/{category_id}/judge-sheet/`, strictly filtering `my_scores` by `judge_member=actor`) and `PerformanceJudgeScoreUpsertView` (`PUT /api/v1/performances/{entry_id}/judge-score/`, enforcing `can_judge_module`, `template_type == JUDGE_RUBRIC`, `winners_published == False` returning HTTP `409`, criterion validation, and `recompute_performance_score()`) in `apps/api/events/views.py` and wire routes in `apps/api/events/urls.py`
- [X] T021 [US2] Extend `FestivalOfflineBundleView` in `apps/api/events/views.py` to include `performances` and strictly-scoped `judge_scores` (own `judge_member=actor` only for Judges, all scores only for Festival Organizers/Admins, empty array for regular Members/public)
- [X] T022 [US2] Implement `JudgeScoreSyncHandler` (`entity_type="JudgeScore"`) in `apps/api/events/services/sync_handlers.py` enforcing `can_judge_module`, `judge_member == actor`, resolving existing rows by `pk=entity_id` OR `(entry_id, judge_member=actor)` to prevent multi-device `UniqueConstraint` collisions, rejecting with `"Winners already published — ask Organizer to re-open judging."` when `category.winners_published=True`, validating rubric criteria, recomputing `total_score` & `PerformanceEntry.computed_total_score`, and handling field-level LWW + `SyncConflict`
- [X] T023 [US2] Register `JudgeScoreSyncHandler` in `apps/api/sync_engine/handlers.py` and extend `apps/api/sync_engine/services.py` (`pull_deltas`) to return strictly-scoped `judge_scores` (never leaking other Judges' scores to a Judge role)
- [X] T024 [US2] Build `apps/web/src/components/domain/JudgeRubricSheet.tsx` with Royal Indigo (`#4F46E5`) header & progress pill (`X / N Scored`), horizontal scrollable performer strip (showing stage `#order`, name, scored checkmark, Absent badge), per-criterion touch-friendly quick-tap score controls + `0.5` step precision, live auto-calculated total readout, private remarks textarea, sticky `Save Draft` / `Submit Score` footer (locked state banner when `winners_published=true`), and desktop side-by-side layout (`≥ 1024px`)
- [X] T025 [US2] Create `/work/judge/[categoryId]` route in `apps/web/src/app/[locale]/work/judge/[categoryId]/page.tsx` loading from Dexie first with background online refresh, writing all drafts/submissions locally via `enqueueJudgeScoreMutation` before sync, and showing bilingual offline/auth-expiry reassurance banners

**Checkpoint**: Multiple Judges can score performers offline on separate phones with strict isolation and zero data loss across reloads.

---

## Phase 5: User Story 3 — Score Aggregation, Tie Review & Organizer Winner Publication (Priority: P1)

**Goal**: Organizers review aggregated multi-judge scores and per-judge breakdowns, resolve ties, assign final ranks and award labels, and publish/unpublish final winners.

**Independent Test**: Submit scores from two Judges creating a tie, open Organizer Cultural Results panel, verify per-judge breakdowns and tie indicator, publish 1st/2nd/3rd rankings + award label, verify late Judge edits are blocked (`409`/Rejected), then unpublish/re-open judging and confirm retry succeeds.

### Implementation for User Story 3

- [X] T026 [US3] Add `OrganizerJudgeScoreDetailSerializer`, `CulturalResultEntrySerializer`, `CategoryCulturalResultsSerializer`, and `PublishWinnersRequestSerializer` in `apps/api/events/serializers.py`
- [X] T027 [US3] Implement `CategoryCulturalResultsView` (`GET /api/v1/categories/{category_id}/cultural-results/`, restricted strictly to `can_manage_festival`), `CategoryPublishWinnersView` (`POST /api/v1/categories/{category_id}/publish-winners/`), and `CategoryUnpublishWinnersView` (`POST /api/v1/categories/{category_id}/unpublish-winners/`) in `apps/api/events/views.py` and wire routes in `apps/api/events/urls.py`
- [X] T028 [US3] Re-run `just api-schema` to regenerate `packages/api-client/src/schema.d.ts` with 0 `drf-spectacular` warnings/errors and update cultural API wrappers in `apps/web/src/lib/events/api.ts`
- [X] T029 [US3] Build `apps/web/src/components/domain/CulturalResultsPanel.tsx` displaying responsive Organizer tally table (performer, submitted/draft judge counts, expandable per-judge score breakdown with real judge names & remarks, computed aggregate mean, tie warning badge, editable `final_rank` & `award_label` inputs, **Publish Winners** and **Re-open Judging** buttons)
- [X] T030 [US3] Integrate `CulturalResultsPanel` into `apps/web/src/app/[locale]/work/festivals/page.tsx` for `JUDGE_RUBRIC` categories alongside `CulturalLineupManager`

**Checkpoint**: Organizers can review multi-judge tallies, resolve ties, and publish/unpublish official winners.

---

## Phase 6: User Story 4 — Non-Scored Showcase & Participation Events (Priority: P2)

**Goal**: Organizers run open-mic, felicitation, and showcase events using `PARTICIPATION` mode without numeric rubric criteria or Judge sheets.

**Independent Test**: Create an Open Mic module with `PARTICIPATION` template, populate lineup with topics and a *Crowd Favorite* appreciation label, and verify no numeric score columns or Judge Rubric links appear.

### Implementation for User Story 4

- [X] T031 [US4] Ensure `CulturalLineupManager.tsx` and `work/festivals/page.tsx` adapt cleanly when `module.template_type === "PARTICIPATION"` (hiding rubric criteria editor and `CulturalResultsPanel`, highlighting stage attendance/completion toggles and appreciation/award labels)
- [X] T032 [US4] Ensure `WorkAssignmentsView` (`apps/api/events/views.py`) and `/work/judge/[categoryId]` (`apps/web/src/app/[locale]/work/judge/[categoryId]/page.tsx`) exclude `PARTICIPATION` categories from numeric Judge sheets and display a clear bilingual notice if visited directly

**Checkpoint**: `PARTICIPATION` showcase modules operate cleanly without numeric judging clutter.

---

## Phase 7: User Story 5 — Public Cultural Showcase, Privacy & Bilingual Support (Priority: P2)

**Goal**: Public visitors and members view published Cultural/Other modules on desktop and mobile in English or Hindi with **Lineup & Order** and **Final Winners** tabs, zero PII leakage, and anonymous `"Judge 1"`/`"Judge 2"` public breakdowns only when explicitly enabled.

**Independent Test**: Visit published Singing and Open Mic module pages while signed out in `/events/...` and `/hi/events/...` at `375px` and `1280px`; verify zero PII/remarks, hidden judge scores by default, and anonymous `"Judge 1"`/`"Judge 2"` breakdown when `show_individual_judge_scores_publicly=true`.

### Implementation for User Story 5

- [X] T033 [US5] Implement deterministic anonymized `public_judge_breakdown` (`"Judge 1"`, `"Judge 2"`, ... sorted by `judge_member_id`, numeric `criterion_scores` and `total_score` only — never `judge_member_id`, real names, or `comment`) in `PerformanceEntrySerializer` (`apps/api/events/serializers.py`), emitted ONLY when `category.winners_published=True` AND `module.template_config.show_individual_judge_scores_publicly=True`
- [X] T034 [US5] Build `apps/web/src/components/domain/CulturalLineupView.tsx` with Royal Indigo cultural accents, **Lineup & Order** tab (stage `#order`, performer/group name, avatar, age-group context, song/poem/speech title, stage status badge) and **Final Winners** tab (or **Highlights** for `PARTICIPATION`: podium cards for 1st/2nd/3rd, award labels, computed total score, optional anonymous `"Judge 1"`/`"Judge 2"` expandable breakdown, and bilingual empty state when winners are not yet published)
- [X] T035 [US5] Update `apps/web/src/app/[locale]/events/[slug]/[moduleSlug]/page.tsx` to render `CulturalLineupView` (with offline Dexie fallback) for `CULTURAL` and `OTHER` modules, and display the optional **Performance Title / Topic** (`performance_title`) field in the member self-registration form for cultural/participation categories
- [X] T036 [US5] Update `apps/web/src/components/domain/ModuleCard.tsx` to render Royal Indigo cultural styling and cultural module icons/badges for `CULTURAL` and `OTHER` modules on `/events/[slug]` and Home
- [X] T037 [US5] Verify 100% `en.json` / `hi.json` key parity by running `npm run check:i18n` in `apps/web` and fixing any missing keys

**Checkpoint**: Public cultural showcase works in both `en` and `hi` on desktop and mobile with strict privacy enforcement.

---

## Phase 8: User Story 6 — Offline Sync Conflict Handling & Guest Profile Continuity (Priority: P3)

**Goal**: Concurrent offline edits to `PerformanceEntry` or `JudgeScore` produce reviewable `SyncConflict` entries in `/work/conflicts`, and claiming/merging a Guest profile preserves all cultural performance entries, awards, and judge scores seamlessly.

**Independent Test**: Push two conflicting offline mutations for a `PerformanceEntry` and a `JudgeScore` to confirm `SyncConflict` creation and resolution; claim/merge a Guest cultural winner and confirm their published 1st Prize remains attached to the member account.

### Implementation for User Story 6

- [X] T038 [US6] Verify and wire `SyncConflict` resolution actions (`ACCEPT`, `REVERT`, `MANUAL_EDIT`) for `PerformanceEntry` and `JudgeScore` in `apps/api/events/services/sync_handlers.py` and `apps/api/sync_engine/services.py` (ensuring `recompute_performance_score()` runs after conflict revert/manual edit on `JudgeScore`)
- [X] T039 [US6] Update `apps/web/src/components/domain/sync-drawer.tsx` and `apps/web/src/app/[locale]/work/conflicts/page.tsx` to display `PerformanceEntry` and `JudgeScore` entity badges/filters cleanly in the Sync Outbox and Admin Conflict Review Log
- [X] T040 [US6] Update `merge_guest_into_profile()` in `apps/api/accounts/services/guests.py` to also transfer any `JudgeScore` rows (handling potential unique constraint collisions safely) while preserving all `EventRegistration` → `PerformanceEntry` cultural awards
- [X] T041 [US6] Update `apps/web/src/app/[locale]/me/page.tsx` (and `/api/v1/me/` or participation history serializer if needed) so claimed/participating cultural `PerformanceEntry` records display their `performance_summary` (`title_or_topic`, published `final_rank`, and `award_label`)

**Checkpoint**: Full offline sync conflict auditability and Guest profile continuity across cultural events.

---

## Phase 9: Polish, Automated Tests & Live Verification

**Purpose**: Comprehensive automated test coverage (including privacy, Judge isolation, offline sync conflicts, publication lock, and Guest merge), full CI gate, and live Docker verification.

- [X] T042 Create comprehensive test suite in `apps/api/events/tests/test_cultural.py` covering: (a) Singing/Poetry/Speech/Custom/Participation presets & rubric validation, (b) `performance_title` carry-over & `populate-lineup`, (c) strict Judge isolation across `judge-sheet`, `offline-bundle`, `sync/pull`, and forged `sync/push`, (d) weighted total & mean aggregation excluding drafts/`ABSENT` + tie detection, (e) `publish-winners` lock (`409` REST & `REJECTED` late offline sync) + `unpublish-winners` retry, (f) public privacy (zero PII, zero judge remarks, hidden judge scores by default, anonymous `"Judge 1"`/`"Judge 2"` only when enabled), (g) `PerformanceEntry` & `JudgeScore` `SyncConflict` generation & resolution, and (h) Guest claim/merge preserving cultural awards
- [X] T043 Run full `just ci` from repository root (`ruff check`, `ruff format --check`, `pytest`, `drf-spectacular` 0 warnings/errors, `openapi-typescript`, `check:i18n`, `eslint`, `tsc --noEmit`, `next build` with Serwist `/sw.js`) and resolve any issues
- [X] T044 Apply migration `events.0002_cultural_modules` to live Docker `community_db`, rebuild/restart dev containers if needed, and verify `200 OK` across `/api/v1/module-presets/`, `/events`, `/hi/events`, `/work/festivals`, and `/hi/work/festivals` on `http://localhost:8090`
- [X] T045 Execute `specs/005-cultural-event-modules/quickstart.md` smoke checks (mobile `375px` & desktop `1280px` viewport check, bilingual `en`/`hi` check) and confirm zero console/runtime errors

---

## Dependencies & Execution Order

### Phase Dependencies
- **Phase 1 (Setup)**: No dependencies — start immediately (`T001`–`T003`, with `T002` and `T003` parallel).
- **Phase 2 (Foundational)**: Depends on Phase 1 — **BLOCKS** all user stories (`T004` → `T005` → `T008`; `T006`, `T007`, `T009`, `T010`, `T011` can run in parallel once `T004`/`T005` land).
- **Phase 3 (US1, P1)** → **Phase 4 (US2, P1)** → **Phase 5 (US3, P1)**: Core MVP sequence; backend views/serializers for US1–US3 can be batched cleanly before final `just api-schema` (`T028`).
- **Phase 6 (US4, P2)**, **Phase 7 (US5, P2)**, **Phase 8 (US6, P3)**: Depend on Phase 2 + US1/US2/US3 backend contracts; UI and sync components can be parallelized across different files.
- **Phase 9 (Polish & Verification)**: Depends on all desired stories completing.

### Parallel Opportunities
- Phase 1: `T002` (TS rubric helpers) + `T003` (bilingual i18n keys) in parallel with `T001`.
- Phase 2: `T006` (permissions), `T007` (templates), `T009` (Dexie v3), `T010` (sync-client), `T011` (offline-bundle) in parallel after `T004`/`T005`.
- Phase 7: `T034` (`CulturalLineupView.tsx`) + `T036` (`ModuleCard.tsx`) in parallel.
- Phase 8: `T038` (backend `PerformanceEntrySyncHandler`) + `T039` (frontend `sync-drawer`/`conflicts`) + `T040` (`guests.py`) in parallel.

### Implementation Strategy
- **MVP First**: Complete Phases 1–5 (`US1` + `US2` + `US3`) for end-to-end Singing/Poetry/Speech judging, offline sync, and winner publication.
- **Incremental Delivery**: Add `US4` (`PARTICIPATION` showcase), `US5` (public cultural tabs & anonymous breakdown), and `US6` (sync conflicts & Guest continuity), then validate everything with `T042`–`T045`.

---

## Phase 10: Convergence

- [X] T046 Add `retryRejectedMutation(mutationId)` in `apps/web/src/lib/offline/sync-client.ts` (and expose it in `SyncProvider`) plus a **Retry** button alongside Dismiss for `REJECTED` outbox items in `apps/web/src/components/domain/sync-drawer.tsx` (with bilingual `en`/`hi` labels) so Judges can retry late offline `JudgeScore` mutations once an Organizer re-opens judging per FR-013 (partial)
- [X] T047 Add up/down reorder controls (`↑` / `↓`) for rubric criteria rows in the inline `JUDGE_RUBRIC` editor in `apps/web/src/app/[locale]/work/festivals/page.tsx` per US1/AC2 (partial)
