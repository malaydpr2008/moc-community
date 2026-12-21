---

description: "Actionable, dependency-ordered tasks for Spec 024: Registration Caps, Excel Round-Trip, and Parallel Live Operations"
---

# Tasks: Registration Caps, Excel Round-Trip, and Parallel Live Operations

**Input**: Design documents from `/specs/024-registration-caps-live-ops/`  
**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/api-and-ui.md](contracts/api-and-ui.md), [quickstart.md](quickstart.md)

**Tests**: Included per Constitution Quality Gates and `SC-002` / `SC-003` / `SC-005` (privacy zero-leak guarantees for public-safe exports/brackets/schedule/TV, 2-sport + 1-cultural cap & anti-bypass, Q1:A/Q2:A/Q3:A rules, locked-bracket guards, offline-first sync, and zero-hardcoded-names checks).

**Organization**: Grouped by User Story (`US1`–`US6`) so each story is independently testable and ships cleanly in two vertical waves (Wave 1 for active pre-registration; Wave 2 for brackets & live event day).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`–`[US6]`) for user story phases only
- Exact repository file paths and verbatim schema constraints from `data-model.md` are included in every task

---

## Phase 1: Setup (Shared Configuration)

**Purpose**: Register OpenAPI enum overrides and scaffold shared modules cleanly before schema changes.

- [X] T001 Add `SPECTACULAR_SETTINGS["ENUM_NAME_OVERRIDES"]` entries (`ActivityLiveStatusEnum`, `ScheduleTrackStateEnum`, `ScheduleBlockStateEnum`, `ScheduleBreakStateEnum`, `FestivalRegistrationActionEnum`) in `apps/api/config/settings/base.py`
- [X] T002 [P] Update `apps/web/package.json` `"test"` script if needed to confirm `src/lib/events/*.test.ts` (including upcoming `schedule.test.ts` and extended `intake.test.ts`) executes in `pnpm --filter web test`

---

## Phase 2: Foundational (Blocking Schema & Core Helpers)

**Purpose**: Single clean database migration adding all Spec 024 fields/models, Django admin registration, canonical sport-vs-cultural classification helper, and Dexie `version(6)` local schema.

**⚠️ CRITICAL**: Complete this phase before starting User Story phases.

- [X] T003 Extend `Festival` (`Status.REGISTRATION_CLOSED = "REGISTRATION_CLOSED"`, `max_sports_per_person = PositiveSmallIntegerField(null=True, blank=True, default=2, validators=[MinValueValidator(1), MaxValueValidator(50)])`, `max_cultural_per_person = PositiveSmallIntegerField(null=True, blank=True, default=1, validators=[MinValueValidator(1), MaxValueValidator(50)])`), extend `ActivityModule` (`live_status = CharField(max_length=16, choices=LiveStatus.choices, default="UPCOMING")` with `UPCOMING`/`LIVE`/`COMPLETED`, `live_started_at` nullable DateTimeField, `live_ended_at` nullable DateTimeField, `live_updated_by` FK to `MemberProfile` SET_NULL nullable), and add `ScheduleTrack` (UUIDv4 PK, `festival` FK CASCADE, `activity_module` FK SET_NULL nullable, `title` max 120, `title_hi` max 120 blank, `day_number` default 1 >= 1, `default_item_minutes` default 15 `1..360`, `state` max 16 in `NOT_STARTED`/`RUNNING`/`PAUSED_BREAK`/`COMPLETED`, `planned_start_time` nullable TimeField, `anchor_started_at` nullable, `active_offset_minutes` default 0 `-360..360`, `display_order` default 0, `version` default 1, `field_updated_at` JSONField, index `(festival, day_number, display_order)`), `ScheduleBlock` (UUIDv4 PK, `track` FK CASCADE, `category`/`match`/`performance` optional FKs SET_NULL, `title`/`title_hi` max 160 blank, `order_index` default 0, `duration_minutes` default 15 `1..360`, `state` max 16 in `QUEUED`/`IN_PROGRESS`/`COMPLETED`/`SKIPPED`, `actual_started_at`/`actual_ended_at` nullable, `after_break` optional FK SET_NULL to `ScheduleBreak`, `version` default 1, `field_updated_at` JSONField, index `(track, order_index)`), and `ScheduleBreak` (UUIDv4 PK, `festival` FK CASCADE, `day_number` default 1, `title` max 120 default `"Lunch Break"`, `title_hi` max 120 default `"भोजन अवकाश"`, `planned_duration_minutes` default 60 `5..240`, `state` max 16 in `PLANNED`/`ACTIVE`/`RESUMED`, `actual_started_at`/`actual_resumed_at` nullable, `display_order` default 0, `version` default 1, `field_updated_at` JSONField) in `apps/api/events/models.py`; generate migration `apps/api/events/migrations/0023_caps_live_and_schedule.py` (including a safe data migration initializing `live_status="LIVE"` for modules belonging to festivals already in `status="LIVE"`); and register the 3 schedule models in `apps/api/events/admin.py`
- [X] T004 [P] Implement canonical sport-vs-cultural classification and distinct-module cap calculator (`is_cultural_module(module)`, `evaluate_selection_caps(festival, modules)`, `evaluate_member_combined_caps(festival, member, incoming_modules, exclude_request_id=None)`) honoring Q1: A (multiple categories under the same sport count as 1 distinct sport; `null` cap = unlimited) in `apps/api/events/services/caps.py`
- [X] T005 [P] Upgrade `CommunityLocalDB` to `version(6)` in `apps/web/src/lib/offline/db.ts`, adding `max_sports_per_person?: number | null` and `max_cultural_per_person?: number | null` to `LocalFestivalRecord`, `live_status?: "UPCOMING" | "LIVE" | "COMPLETED"`, `live_started_at?: string | null`, and `live_ended_at?: string | null` to `LocalModuleRecord`, and new tables `schedule_tracks: "id, festival_id, activity_module_id, day_number, state, updated_at"`, `schedule_blocks: "id, track_id, category_id, match_id, order_index, state, updated_at"`, and `schedule_breaks: "id, festival_id, day_number, state, updated_at"` with TypeScript record interfaces

**Checkpoint**: Migration `0023`, canonical `caps.py`, and Dexie `version(6)` are ready — User Story phases can now begin.

---

## Phase 3: User Story 1 - Compact Collapsible Picker & Per-Person Participation Caps (Priority: P1) 🎯 MVP

**Goal**: Public `/events/[slug]/register` renders compact collapsible activity cards with expand arrows, selected-count badges, and *"No groups open yet"* state for empty games, enforcing configurable per-person limits (default 2 distinct sports + 1 distinct cultural event per Q1: A) in the UI, single-form backend validation, repeat-submission anti-bypass routing, staff review override, and bulk Excel import preview.

**Independent Test**: On a `375 px` phone, open `/events/<slug>/register` with 5 sports (multi-group) and 3 cultural events: verify all cards start collapsed with arrows, pick 2 groups in Sport 1 (`Sports: 1 / 2`) + 1 group in Sport 2 (`Sports: 2 / 2`) + 1 cultural event (`Cultural: 1 / 1`), verify Sport 3 and Cultural 2 are disabled with *"Limit reached"*, submit (`AUTO_ADDED`), then submit again with the exact same details selecting Sport 3 and verify it routes to `WAITING` with `entry_limit_exceeded` (never auto-adding, zero privacy leak).

### Backend for User Story 1

- [X] T006 [US1] Expose `max_sports_per_person` and `max_cultural_per_person` on `FestivalListSerializer` / `FestivalDetailSerializer` (`apps/api/events/serializers.py`) and allow updating them in `FestivalDetailView.patch()` (`apps/api/events/views.py`), and expose them on `IntakeFestivalOptionSerializer` + `is_cultural` / `live_status` on `IntakeModuleOptionSerializer` in `apps/api/events/serializers_intake.py` and `apps/api/events/views_intake.py`
- [X] T007 [US1] Integrate `caps.py` across ALL entry paths: (a) in `apps/api/events/services/intake.py`: reject single-form cap violations in `evaluate_intake()` with `400 entry_limit_exceeded` (`{bucket, selected, limit}`), check combined active registrations + pending `WAITING` requests for matched existing members or matching `WAITING` requests to prevent repeat-submission bypass (routing to `WAITING` with warning `{"code": "entry_limit_exceeded", "bucket", "current", "combined", "limit"}` without leaking existing entries), and enforce combined cap check in `approve_request()`, `merge_request()`, and `apply_correction()` returning `409 entry_limit_exceeded` unless `override_cap=True` (logged in `HistoryEntry`); add optional `override_cap: BooleanField(default=False)` to `ApproveRequestSerializer`, `MergeRequestSerializer`, and `ApplyCorrectionSerializer` in `apps/api/events/serializers_intake.py` and forward it in `apps/api/events/views_intake.py` and `apps/api/events/services/sync_handlers.py`; (b) in `apps/api/events/views.py` and `apps/api/events/services/sync_handlers.py`: enforce `caps.py` in `CategoryJoinCheckView` (`problems: ["entry_limit_exceeded"]`), `CategoryRegistrationListCreateView`, `CategoryPairCreateView`, `CategoryBulkEntryView`, and `EventRegistrationSyncHandler` (returning `400` for member self-join, or `409` for staff unless `override_cap=True`)
- [X] T008 [P] [US1] Add cap-aware row warning (`{"code": "entry_limit_exceeded", "bucket", "combined", "limit"}`) in `apps/api/accounts/services/member_import.py` when a row's existing + sheet entries exceed the event's `max_sports_per_person` or `max_cultural_per_person`
- [X] T009 [P] [US1] Write comprehensive tests in `apps/api/events/tests/test_caps_and_lifecycle.py` covering Q1: A (Singles + Doubles in same sport = 1 sport), single-form 3rd sport / 2nd cultural `400 entry_limit_exceeded`, repeat-submission anti-bypass routing to `WAITING` (zero PII leak), namesake isolation (same name + different village/phone not falsely blocked), signed-in member self-join (`CategoryJoinCheckView` + `CategoryRegistrationListCreateView`) cap block & staff manual/pair/bulk `409` + `override_cap=True`, staff review approve/merge `409` + `override_cap=True` audit trail, custom/unlimited (`null`) caps, and bulk Excel import cap preview warning

### Frontend for User Story 1

- [X] T010 [P] [US1] Add pure helpers `isCulturalModule(mod)` and `computeCapCounts(modules, selectedCategoryIds)` in `apps/web/src/lib/events/intake.ts` with unit tests (including Q1: A multi-group same sport and unlimited `null` caps) in `apps/web/src/lib/events/intake.test.ts`
- [X] T011 [US1] Regenerate typed OpenAPI client (`just api-schema`) and update `apps/web/src/lib/events/intake-api.ts` to expose cap fields on `IntakeOptions` and optional `override_cap` on review action calls
- [X] T012 [US1] Refactor the **Select activities** section in `apps/web/src/app/[locale]/events/[slug]/register/page.tsx`: collapsible accordion cards with chevron toggle (collapsed by default when `modules.length > 1`, auto-expanding any card with selected items), activity type pill (`Sport` / `Cultural`), group count & selected-count badge, plain-language *"No groups open yet"* message when `mod.categories.length === 0`, sticky/prominent live counter (`Sports: X / 2 · Cultural: Y / 1`), disabling unselected full-bucket modules with *"Limit reached"* badge while keeping sibling categories inside an already-selected sport enabled (Q1: A), and friendly `entry_limit_exceeded` error banner
- [X] T013 [P] [US1] Render `entry_limit_exceeded` warning badge and explicit **Override limit** confirmation toggle on `apps/web/src/components/domain/events/intake-requests-tab.tsx` and cap warning chip on `apps/web/src/app/[locale]/work/members/import/page.tsx`
- [X] T014 [P] [US1] Add plain-word EN and HI strings for collapsible picker, empty groups note, live cap counter, limit reached, and override confirmation in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: User Story 1 (MVP) is complete and independently verifiable — `/register` is compact, clean on mobile, and enforces 2 sports + 1 cultural event end-to-end.

---

## Phase 4: User Story 2 - One-Tap "Open / Close Registration" Lifecycle Control (Priority: P1)

**Goal**: Provide a single prominent Event Lifecycle Bar (`Draft → Registration Open → Registration Closed → Live → Finished`) at the top of `EventManager` with a one-tap **Open Registration / Close Registration** button, pre-close confirmation showing waiting requests & unpaired doubles, and a direct next-step prompt into Bracket Creation.

**Independent Test**: In Workspace `/work/events/<slug>`, tap **Open Registration** (confirm `/register` opens immediately), then tap **Close Registration** (verify confirm dialog displays waiting & unpaired counts), confirm close, verify `/register` shows *"Registrations are closed"* while `/register/status` still works, and verify the **Next step: Create Brackets** banner navigates straight to **Draws & Results**.

### Backend for User Story 2

- [X] T015 [US2] Implement `set_festival_registration_state(festival, action, *, publish_if_draft=True, actor)` in `apps/api/events/services/caps.py` (atomic transition between `OPEN_FOR_REGISTRATION` / `REGISTRATION_CLOSED` updating `public_intake_open`, `is_published`, `status`, `version`, `field_updated_at`, recording `HistoryEntry("festival.registration_opened" | "festival.registration_closed")`, and returning waiting/unpaired counts)
- [X] T016 [US2] Add `RegistrationStateRequestSerializer` / `RegistrationStateResponseSerializer` in `apps/api/events/serializers_ops.py` and `FestivalRegistrationStateView` (`POST /api/v1/festivals/{slug}/registration-state/`, `can_manage_festival`) in `apps/api/events/views_ops.py`, and wire route in `apps/api/events/urls.py`
- [X] T017 [P] [US2] Add `FestivalSyncHandler` (`entity_type = "Festival"`, supporting `status`, `public_intake_open`, `max_sports_per_person`, `max_cultural_per_person` with `can_manage_festival` RBAC) in `apps/api/events/services/sync_handlers.py` and register it in `apps/api/sync_engine/handlers.py`
- [X] T018 [P] [US2] Extend `apps/api/events/tests/test_caps_and_lifecycle.py` with tests for `registration-state` open/close transitions, draft publish behavior, waiting/unpaired counts, `403` for non-organizers, `HistoryEntry` audit, and `FestivalSyncHandler` offline push

### Frontend for User Story 2

- [X] T019 [US2] Regenerate typed OpenAPI client (`just api-schema`) and create `apps/web/src/lib/events/ops-api.ts` with `setFestivalRegistrationState` (plus offline outbox enqueue helper in `apps/web/src/lib/offline/sync-client.ts`)
- [X] T020 [US2] Build `EventLifecycleBar` component in `apps/web/src/components/domain/events/event-lifecycle-bar.tsx` displaying the 5-stage progress strip (`Draft → Registration Open → Registration Closed → Live → Finished`), single prominent **Open Registration / Close Registration** button, pre-close confirmation modal showing pending waiting requests & unpaired doubles counts, copyable `/register` link when open, and **"Next step: Create Brackets"** callout when `status === "REGISTRATION_CLOSED"`
- [X] T021 [US2] Mount `EventLifecycleBar` at the top of `apps/web/src/components/domain/events/event-manager.tsx`, add `Max sports per person` and `Max cultural events per person` controls to `apps/web/src/components/domain/events/entry-settings.tsx`, and add EN/HI strings in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: Wave 1 core (US1 + US2) delivers a clean, capped, collapsible registration experience with one-tap Open/Close lifecycle control.

---

## Phase 5: User Story 3 - Excel Export & Import for Both Registrations and Brackets (Priority: P2)

**Goal**: Staff export event/group registrations to `.xlsx` in **Public-Safe** (zero PII) or **Staff** mode, and export/download-template/preview-import/commit **Brackets/Draws** in `.xlsx` with full participant/BYE validation and locked-bracket protection.

**Independent Test**: Download Public-Safe and Staff registration `.xlsx` files (verifying zero private fields in Public-Safe and `403` for unauthorized roles); export a draft bracket to `.xlsx`, swap two Round 1 names in Excel, upload via Import Bracket, verify preview validates cleanly and updates the draw; upload a sheet with an unknown name and confirm preview flags the exact row error without touching the draw; lock the draw and confirm commit returns `409 draw_locked`.

### Backend for User Story 3

- [X] T022 [US3] Implement **Registrations Excel Export** (Wave 1 deliverable): add `export_registrations_xlsx(festival, *, mode="public", category_id=None) -> bytes` (`mode="public"` strictly omits phone/email/address/DOB/approx_age/father_or_spouse_name/district/claim_code; `mode="staff"` includes full staff columns) in `apps/api/events/services/excel_io.py`, add `FestivalExportRegistrationsView` (`GET /api/v1/festivals/{slug}/exports/registrations.xlsx`, gated to `can_manage_festival` or `member_is_member_staff`) in `apps/api/events/views_ops.py`, and wire route in `apps/api/events/urls.py` *(Wave 1 also shipped `downloadRegistrationsExcel` in `ops-api.ts`, Export Excel buttons in `event-manager.tsx`, and privacy/RBAC tests in `test_caps_and_lifecycle.py`.)*
- [X] T023 [US3] Implement **Brackets Excel Export, Template & Validated Import** (Wave 2 deliverable): add `export_brackets_xlsx(festival, *, category_id=None) -> bytes` (single-category or multi-sheet event workbook with ≤ 31-char sanitized sheet names, exporting locked `Match` rows or draft `Draw.slots`, strictly zero PII), `export_draw_template_xlsx(category) -> bytes` (`Bracket` sheet + `Registered Entries` reference sheet), `preview_draw_import(category, file_obj) -> dict` (normalizing names via `_key()`, supporting `KNOCKOUT` Round 1 slot pairs with BYE/power-of-2 padding, `LEAGUE` ordered entry list, and `GROUPS_KNOCKOUT` `Group`-column slices matching `draws.group_members()`, validating active non-unpaired membership, duplicate placements, and `is_locked`/`has_started_matches`), and `commit_draw_import(category, file_obj, *, actor, lock_draw=False) -> Draw` (atomic re-validation, `409 draw_locked` guard, `HistoryEntry("draw.imported")`) in `apps/api/events/services/excel_io.py`; add `BracketImportPreviewSerializer` in `apps/api/events/serializers_ops.py` and views (`FestivalExportBracketsView`, `CategoryExportBracketView`, `CategoryDrawTemplateView`, `CategoryDrawImportPreviewView`, `CategoryDrawImportCommitView`) in `apps/api/events/views_ops.py`, wiring routes in `apps/api/events/urls.py`
- [X] T024 [P] [US3] Write comprehensive tests in `apps/api/events/tests/test_bracket_excel.py` (and extend `test_caps_and_lifecycle.py` for registration export) covering Public-Safe vs Staff registration `.xlsx` privacy & RBAC (`403` for `SCORER`/`MEMBER`), single-category & multi-sheet bracket export (zero PII, draft & locked), template sheet generation, bracket import round-trip for `KNOCKOUT`, `LEAGUE`, and `GROUPS_KNOCKOUT` (Devanagari names + doubles pairs + BYEs), unknown/duplicate name errors, and `409 draw_locked` protection

### Frontend for User Story 3

- [X] T025 [US3] Regenerate typed OpenAPI client (`just api-schema`) and add download/upload helpers (`downloadRegistrationsExcel`, `downloadBracketsExcel`, `downloadDrawTemplate`, `previewBracketImport`, `commitBracketImport`) in `apps/web/src/lib/events/ops-api.ts`
- [X] T026 [US3] Build `BracketExcelDialog` component in `apps/web/src/components/domain/events/bracket-excel-dialog.tsx` (Download Template, Export Current Bracket, Upload `.xlsx` → Preview parsed pairings/errors/warnings → Confirm Import with locked-bracket warning)
- [X] T027 [US3] Add **Export Excel (Public-Safe / Staff)** buttons to `apps/web/src/components/domain/events/event-manager.tsx` (inside `Lists` tab) and **Export All Brackets (.xlsx)** + **Import / Export Bracket** controls to `apps/web/src/components/domain/events/event-manager.tsx` (`Draws & Results` tab) and `apps/web/src/app/[locale]/work/draw/[categoryId]/page.tsx`, plus EN/HI strings in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: Full Excel round-trip works cleanly for both Registrations and Brackets with strict privacy enforcement.

---

## Phase 6: User Story 4 - Parallel Duration-Based Dynamic Event-Day Schedule with Lunch Break (Priority: P2)

**Goal**: Organizers configure parallel event-day tracks (1 per activity by default + optional extra named courts/stations per Q2: A), ordered duration-based blocks, and a shared **Lunch Break**, then run event day dynamically via **Start Event**, **Start Track**, **Start Lunch**, **Resume After Lunch**, and **Shift Track** — updating projected times live on revived `/events/[slug]/schedule` and `/events/[slug]/tv`.

**Independent Test**: Bootstrap 3 parallel tracks + add a 2nd court under one sport + add a 60-min Lunch Break; tap **Start Event**, verify all parallel tracks compute projected times from the live clock; tap **Start Lunch** and later **Resume After Lunch**, verify afternoon blocks recalculate across every track; shift Track 1 by +10 min and confirm Track 2 stays unchanged; verify `/events/<slug>/schedule` and `/events/<slug>/tv` render cleanly on mobile and desktop with zero PII.

### Backend & Sync for User Story 4

- [X] T028 [US4] Implement `apps/api/events/services/schedule.py`:
  - `project_festival_schedule(festival, *, day_number=None, now=None) -> dict` (pure deterministic cursor projection computing `projected_start_at` and `projected_end_at` across all parallel tracks, honoring completed `actual_ended_at`, `active_offset_minutes`, and active/resumed `ScheduleBreak`s with zero batch writes)
  - `bootstrap_schedule(festival, *, day_number=1, default_minutes=15, include_lunch=True, actor)` (idempotently creates 1 `ScheduleTrack` per `ActivityModule` + queued `ScheduleBlock`s from its matches/categories + optional 60-min Lunch Break)
  - `apply_schedule_action(festival, action, *, actor, day_number=1, track_id=None, break_id=None, delta_minutes=0, at=None)` handling `start_event`, `start_track`, `start_break`, `resume_break`, and `shift_track` atomically with `HistoryEntry` audit trail
  - `mark_linked_blocks_completed(*, match_id=None, performance_id=None, ended_at=None)` invoked when a `Match` transitions to `COMPLETED`/`WALKOVER` or a `PerformanceEntry` transitions to `COMPLETED` (in `apps/api/events/views.py` and `sync_handlers.py`) so downstream queued blocks recalculate automatically
- [X] T029 [US4] Add schedule serializers in `apps/api/events/serializers_ops.py` and views (`FestivalScheduleView` `GET /api/v1/festivals/{slug}/schedule/` `AllowAny` zero PII, `FestivalScheduleBootstrapView`, `ScheduleTrackListCreateView`, `ScheduleTrackDetailView`, `ScheduleBlockListCreateView`, `ScheduleBlockDetailView`, `ScheduleBreakListCreateView`, `ScheduleBreakDetailView`, `FestivalScheduleActionView`) in `apps/api/events/views_ops.py`, wire routes in `apps/api/events/urls.py`, and update `FestivalSectionsView` (`apps/api/events/views.py`) to expose `schedule: bool` (`ScheduleTrack.objects.filter(festival=festival).exists()`) so the event mini-site header surfaces `/schedule`
- [X] T030 [US4] Add `ScheduleTrackSyncHandler`, `ScheduleBlockSyncHandler`, and `ScheduleBreakSyncHandler` in `apps/api/events/services/sync_handlers.py`, register them in `apps/api/sync_engine/handlers.py`, and extend `build_pull_delta()` (`apps/api/sync_engine/services.py`) and `SyncPullResponseSerializer` (`apps/api/sync_engine/serializers.py`) to pull non-PII schedule tables scoped strictly to `festival__is_published=True` OR festivals where `can_manage_festival(actor, festival_id)` is true (never leaking unpublished draft schedules)
- [X] T031 [P] [US4] Write backend tests in `apps/api/events/tests/test_schedule_and_live.py` covering `bootstrap_schedule()`, Q2: A extra named court under same activity, `start_event` / `start_track` / `start_break` / `resume_break` / `shift_track` cursor projection accuracy, multi-day isolation, early/late block completion recalculation, public `/schedule` zero-PII check, RBAC `403`, and offline sync push/pull for tracks, blocks, and breaks

### Frontend for User Story 4

- [X] T032 [P] [US4] Implement pure client-side schedule projection helper `projectScheduleClient(tracks, breaks, nowIso)` (mirroring `schedule.py` for instant offline updates) in `apps/web/src/lib/events/schedule.ts` with unit tests (start late, lunch pause/resume, track shift, independent parallel tracks) in `apps/web/src/lib/events/schedule.test.ts`
- [X] T033 [US4] Regenerate typed OpenAPI client (`just api-schema`), add schedule API helpers in `apps/web/src/lib/events/ops-api.ts`, and update `apps/web/src/lib/offline/sync-client.ts` to delta-pull `schedule_tracks`/`schedule_blocks`/`schedule_breaks` into Dexie v6 and enqueue offline schedule actions
- [X] T034 [US4] Build `ScheduleLiveTab` component in `apps/web/src/components/domain/events/schedule-live-tab.tsx` (Day selector, one-tap **Generate Parallel Tracks**, **+ Add Extra Court/Station**, **Start Event** / **Start Lunch** / **Resume After Lunch** live control bar, per-track **Start Track** & **Shift +/-5/+10 min** buttons, drag/arrow block reorder & inline duration edit, and per-activity **Mark Live** switches wired in Phase 7) and mount as the **Schedule & Live** tab in `apps/web/src/components/domain/events/event-manager.tsx`
- [X] T035 [US4] Revive public `/events/[slug]/schedule` (`apps/web/src/app/[locale]/events/[slug]/schedule/page.tsx`) as a responsive parallel live timetable (stacked cards on `375 px`, parallel columns on `≥ 1024 px`, live **Lunch Break** banner, **Live Now** / **Up Next** badges, estimated times, zero PII) and revive `/events/[slug]/tv` (`apps/web/src/app/[locale]/events/[slug]/tv/page.tsx`) as a clean auto-refreshing venue display board showing **Live Now** activities, parallel **Up Next**, and **Lunch Break** banner; link to `/schedule` from `apps/web/src/app/[locale]/events/[slug]/FestivalHubClient.tsx`
- [X] T036 [P] [US4] Add plain-word EN and HI strings for dynamic schedule controls, Lunch Break banner, parallel tracks, extra courts, and revived `/schedule` & `/tv` views in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: Parallel duration-based dynamic event-day scheduling with Lunch Break works online, offline, publicly, and on TV displays.

---

## Phase 7: User Story 5 - "Mark Live" Operational Switch per Game / Event (Priority: P2)

**Goal**: Every activity has a clear **Upcoming / LIVE / Completed** switch (`Mark Live / End Live`) supporting multiple parallel LIVE activities, spotlighting LIVE activities on the public hub & TV display, and enforcing the Q3: A edit guard (locking Scorers/Judges when non-live while allowing Organizer/Admin override with explicit confirmation).

**Independent Test**: Leave Sport A *Upcoming*, mark Sport B and Cultural Event 1 *LIVE*, and mark Sport C *Completed*. Confirm public event hub and `/tv` spotlight Sport B & Cultural Event 1 only; confirm a Scorer/Judge gets `409 activity_not_live` on Sport A and Sport C while editing Sport B succeeds; confirm an Organizer editing Sport C sees an explicit override confirm dialog and saves cleanly with an audit entry; verify offline **Mark Live** toggle syncs on reconnect.

### Backend & Sync for User Story 5

- [X] T037 [US5] Implement `apps/api/events/services/live_guard.py`:
  - `set_module_live_status(module, live_status, *, actor, base_version=None)` (atomic `select_for_update()`, updates `live_status`/`live_started_at`/`live_ended_at`/`live_updated_by`/`version`/`field_updated_at`, auto-promotes `festival.status` from `REGISTRATION_CLOSED` → `LIVE` when an activity becomes `LIVE`, records `HistoryEntry("module.live_status_changed")`)
  - `assert_activity_editable(profile, module, *, override_not_live=False)` enforcing Q3: A (always allowing `module.festival.is_casual_bucket == True`; returning `409 activity_not_live` for Scorer/Judge/Team Manager when `live_status != "LIVE"`; returning `409 activity_not_live_confirm_override` for Admin/Organizer unless `override_not_live=True`, recording override in `HistoryEntry`)
- [X] T038 [US5] Expose `live_status`, `live_started_at`, `live_ended_at` on `ActivityModule` serializers in `apps/api/events/serializers.py`; add `ModuleLiveStatusView` (`POST /api/v1/modules/{module_id}/live-status/`, `can_manage_festival`) in `apps/api/events/views_ops.py` and wire in `apps/api/events/urls.py`; apply `assert_activity_editable()` across match scoring, scorecard, match lineup, cultural lineup, performance update, and judge score mutations in `apps/api/events/views.py` and `MatchSyncHandler` / `PerformanceEntrySyncHandler` / `JudgeScoreSyncHandler` (mapping non-live rejections to `SyncMutationLog.Status.REJECTED_FORBIDDEN` with `error_code = "activity_not_live"` and honoring `override_not_live: true` for Organizers/Admins); update any existing non-casual scoring fixtures in `apps/api/events/tests/` to mark their test activity `LIVE` so `just ci` stays green; include `live_modules` in `FestivalLiveFeedView` (`apps/api/events/views.py`); and add `ActivityModuleSyncHandler` (`entity_type = "ActivityModule"`) in `apps/api/events/services/sync_handlers.py` registered in `apps/api/sync_engine/handlers.py`
- [X] T039 [P] [US5] Extend `apps/api/events/tests/test_schedule_and_live.py` with tests covering parallel multi-activity `LIVE` toggling, `Festival.status` auto-promotion, `FestivalLiveFeedView` live spotlight, casual-bucket exemption, Q3: A edit locks (`409 activity_not_live` for `SCORER`/`JUDGE` on `UPCOMING` & `COMPLETED`, allowed on `LIVE`; Organizer/Admin `409 activity_not_live_confirm_override` without flag + success with `override_not_live=True` + audit log), offline sync `REJECTED_FORBIDDEN` + `override_not_live`, and `ActivityModuleSyncHandler` offline sync

### Frontend for User Story 5

- [X] T040 [US5] Regenerate typed OpenAPI client (`just api-schema`), add `setModuleLiveStatus` in `apps/web/src/lib/events/ops-api.ts`, and wire **Mark Live / End Live** switches (with offline outbox fallback) inside `apps/web/src/components/domain/events/schedule-live-tab.tsx` and the **Draws & Results** header of `apps/web/src/components/domain/events/event-manager.tsx`
- [X] T041 [US5] Highlight **Live Now** activities on `apps/web/src/app/[locale]/events/[slug]/FestivalHubClient.tsx` and `apps/web/src/app/[locale]/events/[slug]/tv/page.tsx` using `module.live_status === "LIVE"`, and handle `409 activity_not_live` / `409 activity_not_live_confirm_override` (plain lock banner for Scorers/Judges, explicit override confirm dialog for Organizers/Admins) in `apps/web/src/app/[locale]/work/score/[matchId]/page.tsx`, `apps/web/src/app/[locale]/work/scorecard/[matchId]/page.tsx`, `apps/web/src/app/[locale]/work/lineup/[matchId]/page.tsx`, `apps/web/src/app/[locale]/work/judge/[categoryId]/page.tsx`, `apps/web/src/components/domain/events/event-manager.tsx` (cultural lineup populate/edit), and `apps/web/src/components/domain/events/quick-result-sheet.tsx` *(Note: `CulturalLineupManager.tsx` is dead/unmounted code with 0 imports, so no cultural lineup populate/edit lives inside `event-manager.tsx`.)*
- [X] T042 [P] [US5] Add plain-word EN and HI strings for **Mark Live**, **End Live**, **Live Now** badges, *"Waiting for organizer to mark this activity Live"*, and Organizer override confirmation in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: Multiple parallel activities can be marked LIVE simultaneously, driving public/TV displays and gating active editing cleanly.

---

## Phase 8: User Story 6 - Workspace & Navigation Streamlining (Priority: P3)

**Goal**: Consolidate overlapping registration settings behind the single **Open / Close Registration** control, keep non-tournament tools out of the primary event-management flow, and ensure legacy staff paths redirect cleanly.

**Independent Test**: Sign in as an Organizer, walk through `/work` → `/work/events/<slug>` from Registration Open → Registration Closed → Brackets → Schedule & Live → Winners with zero duplicate registration switches or confusing legacy sections; visit `/work/festivals` and confirm clean redirect to `/work/events`.

- [X] T043 [US6] Tuck legacy `who_can_join` (`MEMBERS`/`STAFF`) and `entries_open_at`/`entries_close_at` date pickers inside a collapsed **Advanced entry settings** disclosure in `apps/web/src/components/domain/events/entry-settings.tsx` so `EventLifecycleBar` and the **Max sports / Max cultural** cap inputs remain the clear primary registration controls
- [X] T044 [US6] Audit and streamline `apps/web/src/app/[locale]/work/page.tsx` and `apps/web/src/components/domain/events/event-manager.tsx` so the tournament organizer sees one unified progression (Details → Lists → Requests → Draws & Results → Schedule & Live → Winners), non-tournament extras (`/stats`, `/work/teams`) stay out of primary event cards, and legacy redirects (`/work/festivals`) remain intact; add any needed EN/HI labels in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: All 6 user stories are complete and unified into one clean organizer flow.

---

## Phase 9: Polish & Cross-Cutting Verification

**Purpose**: Bilingual parity, zero hardcoded names, OpenAPI sync, full CI gate, and end-to-end `quickstart.md` walkthrough.

- [X] T045 [P] Audit `apps/web/messages/en.json` and `apps/web/messages/hi.json` for 100% EN/HI key parity (`pnpm --filter web check:i18n`), plain non-technical language, and zero hardcoded game/category/samaj names (`bash scripts/check-fixed-names.sh`)
- [X] T046 Run `just api-schema` and full `just ci` gate (ruff check/format, `makemigrations --check --dry-run`, full `pytest` suite including `test_caps_and_lifecycle.py`, `test_bracket_excel.py`, `test_schedule_and_live.py`, and existing privacy/offline/pre-registration tests, client typecheck, web lint/typecheck/tests/production build) across `apps/api`, `apps/web`, and `packages/api-client`
- [ ] T047 Execute all 6 end-to-end scenarios in `specs/024-registration-caps-live-ops/quickstart.md` (desktop `≥ 1024 px` + mobile `375 px`, English + Hindi, Excel round-trip, dynamic Lunch Break shift, Mark Live edit lock, and offline sync) and record verification notes in `specs/024-registration-caps-live-ops/validation.md` *(Automated verification report recorded in `validation.md`; manual live browser walkthrough remains after running `just migrate` on the target database.)*

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)** → **Phase 2 (Foundational)**: Must complete sequentially before User Story phases begin.
- **Phase 3 (US1 — MVP)**: Depends on Phase 2 (`0023` migration, `caps.py`, Dexie v6).
- **Phase 4 (US2)**: Depends on Phase 2 (`Festival.Status.REGISTRATION_CLOSED`). Can run in parallel with US1 backend/UI if desired, or right after US1.
- **Phase 5 (US3 — Excel Export/Import)**: Depends on Phase 2 (`0023` + `caps.py`). Independent of US4/US5.
- **Phase 6 (US4 — Parallel Dynamic Schedule)**: Depends on Phase 2 (`ScheduleTrack`/`ScheduleBlock`/`ScheduleBreak` + Dexie v6). Independent of US3.
- **Phase 7 (US5 — Mark Live)**: Depends on Phase 2 (`ActivityModule.live_status`). Integrates cleanly into US4's `ScheduleLiveTab`, `FestivalHubClient`, and `/tv`.
- **Phase 8 (US6 — Workspace Streamlining)**: Runs after US2 and US4/US5 land so `EventLifecycleBar` and `ScheduleLiveTab` are in place.
- **Phase 9 (Polish)**: Runs after all desired stories complete.

### Parallel Execution Examples

- **Phase 2**: `T004` (`caps.py`) and `T005` (`db.ts` v6) run in parallel alongside/right after `T003` (`models.py` + migration `0023`).
- **US1 (Phase 3)**: `T008` (`member_import.py`), `T009` (`test_caps_and_lifecycle.py`), `T010` (`intake.ts` + tests), `T013` (`intake-requests-tab.tsx` / `import/page.tsx`), and `T014` (`en.json`/`hi.json`) can run in parallel once `T006`–`T007` settle the contract.
- **US3 (Phase 5)**: `T024` (`test_bracket_excel.py`) runs in parallel with frontend `T026` (`bracket-excel-dialog.tsx`) once `T022`–`T023` finish.
- **US4 (Phase 6)**: `T031` (`test_schedule_and_live.py`), `T032` (`schedule.ts` + tests), and `T036` (`en.json`/`hi.json`) run in parallel with `T034`–`T035`.

---

## Implementation Strategy

### Two-Wave Vertical Delivery (Best Fit for Live Event Timeline)

1. **Wave 1 — Immediate Pre-Registration Ship (Phases 1 + 2 + 3 [US1] + 4 [US2] + `T022` Registrations Excel Export):**
   - Ships collapsible registration cards, 2-sport + 1-cultural cap (client + anti-bypass across public intake, self-join, manual entry, and Excel import), one-tap **Open / Close Registration** Lifecycle Bar, and Public-Safe / Staff Registrations Excel export **right away** while community members are actively registering.
2. **Wave 2 — Post-Registration & Event-Day Ship (`T023`–`T027` Brackets Excel + Phase 6 [US4] + Phase 7 [US5] + Phase 8 [US6] + Phase 9 Polish):**
   - Ships Bracket Excel export/import, Parallel Duration-Based Dynamic Schedule (with Lunch Break & revived `/schedule` + `/tv`), **Mark Live** operational switch (with Scorer/Judge edit lock & Organizer override), offline sync, and workspace cleanup before brackets and event day begin.

---

## Phase 10: Convergence

**Purpose**: Close the 42 new verified gaps identified by the `/speckit-converge` read-only swarm audit at commit `6b2d724` (2 CRITICAL, 10 HIGH, 17 MEDIUM, 13 LOW; 9 contradicts, 4 missing, 29 partial, 0 unrequested). Finding `C-43` (manual browser walkthrough Scenarios 2–6 + `just migrate-prod`) is already tracked by unchecked `T047`. Execute CRITICAL and HIGH items first before deploying to production.

- [X] T048 CRITICAL: Wrap `mark_linked_blocks_completed()` in `with transaction.atomic():` in `apps/api/events/services/schedule.py` (PostgreSQL raises `TransactionManagementError` HTTP 500 on every HTTP match/performance completion because `select_for_update()` runs outside a transaction when `ATOMIC_REQUESTS` is unset; SQLite masked it) per FR-008 / T028 / SC-004 (contradicts)
- [X] T049 CRITICAL: Replace `is_admin_or_org` with `is_global_admin_or_organizer(actor)` for `schedule_fest_ids` in `apps/api/sync_engine/services.py` (around lines 303-305 and 463-474) so a scoped Festival A `ORGANIZER`/`ADMIN` cannot pull Festival B draft schedules per Constitution II / T030 (contradicts)
- [X] T050 Enforce `evaluate_member_combined_caps` on registration reactivation in `RegistrationUpdateView.patch` (`apps/api/events/views.py`) returning `409 entry_limit_exceeded` unless an Organizer/Admin passes `override_cap=True` with audit trail, and handle Organizer-only override on reactivation in `EventRegistrationSyncHandler` (`apps/api/events/services/sync_handlers.py`) per FR-003 / SC-002 / contracts §1.4 (partial)
- [X] T051 Accumulate incoming distinct modules per normalized identity (preserving namesake isolation) across rows inside `_match_entries()` and check matching `WAITING` `RegistrationRequest` rows for unmatched participants in `apps/api/accounts/services/member_import.py` per FR-003 / SC-002 / T008 / US3/AC2 (partial)
- [X] T052 Require `can_manage_festival(actor, festival_id)` whenever `override_cap=True` is passed on manual/pair/bulk entry views (`apps/api/events/views.py`) and `EventRegistrationSyncHandler` (`apps/api/events/services/sync_handlers.py`) so `SCORER` and `MEMBER_MANAGER` cannot override caps per FR-003 / contracts §1.3-1.4 (contradicts)
- [X] T053 Stop clearing `festival` to `null` in `EventManager.loadFestival()` when offline/network fails (`apps/web/src/components/domain/events/event-manager.tsx`), patch and read `localDb.festivals`/`localDb.modules` on offline lifecycle and Mark Live edits (`event-lifecycle-bar.tsx`, `schedule-live-tab.tsx`), and revert `localDb.festivals` on rejected push (`apps/web/src/lib/offline/sync-client.ts`) per FR-004 / FR-010 / T020 / T021 / T040 (partial)
- [X] T054 Pad non-power-of-2 `KNOCKOUT` slots with `draws.BYE` (avoiding `BYE` vs `BYE`) instead of `None` in `apps/api/events/services/excel_io.py` so `commit_draw_import(..., lock_draw=True)` does not fail with `400 empty_slots` per US3 / FR-006 / contracts §3.3 (contradicts)
- [X] T055 Strip optional `GROUP`/`POOL` prefixes before extracting the group letter in `GROUPS_KNOCKOUT` bracket import (`"Group A"` currently maps to `"G"` and commits an empty draw with `errors=[]`), reject empty/unknown groups as blocking errors, and keep `crossover` aligned for 3+ groups in `apps/api/events/services/excel_io.py` per US3/AC4-5 / FR-006 / contracts §3.3 (contradicts)
- [X] T056 Pause `RUNNING` tracks to `PAUSED_BREAK` and resume `PAUSED_BREAK` tracks to `RUNNING` offline alongside break enqueue (`apps/web/src/components/domain/events/schedule-live-tab.tsx`) and inside `ScheduleBreakSyncHandler` (`apps/api/events/services/sync_handlers.py`), and mirror `day_resumed_break` fallback in `projectScheduleClient()` (`apps/web/src/lib/events/schedule.ts`) per US4/AC5 / FR-008 / FR-010 / T030 / T032 / T034 (partial)
- [X] T057 Apply fallback `day_active_break`/`day_resumed_break` only to `QUEUED` blocks on started tracks (`cursor is not None`) in `apps/api/events/services/schedule.py`, never onto `IN_PROGRESS` blocks where it currently overwrites the cursor and erases lunch shifts per US4 Edge Case / FR-008 / T028 (contradicts)
- [X] T058 Verify `category_id`, `match_id`, `performance_id`, and `after_break_id` belong to `track.festival` in `ScheduleBlockSyncHandler` (`apps/api/events/services/sync_handlers.py`) to prevent cross-festival name leaks via `_derive_block_titles` per Constitution II / T030 (contradicts)
- [X] T059 Add confirmation prompts before deleting a break (`handleDeleteBreak`) or schedule block (`handleDeleteBlock`) in `apps/web/src/components/domain/events/schedule-live-tab.tsx` per Constitution V / FR-012 (missing)
- [X] T060 Remove or retire the competing `public_intake_open` checkbox inside `EntrySettings` (`apps/web/src/components/domain/events/entry-settings.tsx`) and keep `is_published`, `status`, and `public_intake_open` synchronized across `handleTogglePublish` (`apps/web/src/components/domain/events/event-manager.tsx`) and `FestivalDetailView.patch` (`apps/api/events/views.py`) per US6 / FR-004 / SC-006 / T021 / T043 (contradicts)
- [X] T061 Enforce `evaluate_member_combined_caps` per squad member in `enter_team()` and `change_entry_squad()` (`apps/api/events/services/team_entries.py`), exempting `is_casual_bucket` and allowing Organizer-only `override_cap` with audit trail per FR-003 / SC-002 (partial)
- [X] T062 Pass `unpairedCount` to `<EventLifecycleBar>` in `apps/web/src/components/domain/events/event-manager.tsx` and fall back to local Dexie counts for waiting requests and unpaired doubles in `apps/web/src/components/domain/events/event-lifecycle-bar.tsx` when offline per US2/AC2 / FR-004 / FR-010 / T020 (partial)
- [X] T063 Reject `action="open"` on `COMPLETED`/`ARCHIVED` festivals (and guard `DRAFT -> close`) in `apps/api/events/services/caps.py`, and guard `is_casual_bucket` while keeping `status` and `public_intake_open` aligned in `FestivalSyncHandler` (`apps/api/events/services/sync_handlers.py`) per US2 / FR-004 / data-model §1.1 (partial)
- [X] T064 Neutralize formula-leading strings (`=`, `+`, `-`, `@`, `\t`, `\r`) across all 3 `.xlsx` export functions in `apps/api/events/services/excel_io.py` so untrusted strings like `'=1+1'` are never written as active Excel formulas per Constitution II/V / FR-005 / FR-006 (partial)
- [X] T065 Render the `vs` side in `BracketExcelDialog` (`apps/web/src/components/domain/events/bracket-excel-dialog.tsx:407`) only when `Boolean(p.side_b)` instead of `p.side_b !== undefined` so `LEAGUE` and `GROUPS_KNOCKOUT` previews do not show `"Name vs —"` per US3/AC4 / FR-006 / T026 (contradicts)
- [X] T066 Detect duplicate entries on draft/template `LEAGUE` and `GROUPS_KNOCKOUT` rows in `apps/api/events/services/excel_io.py` even when the `"Side B"` header column exists, and add `LEAGUE` export→import round-trip tests in `apps/api/events/tests/test_bracket_excel.py` per US3/AC5 / FR-006 / contracts §3.3 (partial)
- [X] T067 Map all backend bracket import error/reason codes (`unpaired_entry`, `ambiguous_entry`, `bye_only_knockout`, `two_byes`, `missing_columns`, `empty_sheet`, `no_bracket`, `empty_slots`, `too_few`, `group_too_small`, `file_required`, `reason`) and `401`/`403` download/upload errors to EN/HI messages (`bracket-excel-dialog.tsx`, `event-manager.tsx`, `en.json`, `hi.json`), and add client-side `.xlsx` extension and `<= 2 MB` validation before upload per US3/AC5 / FR-012 / Constitution V / T026 (partial)
- [X] T068 Align `projectScheduleClient()` (`apps/web/src/lib/events/schedule.ts`) with `apps/api/events/services/schedule.py` (`planned_start_time`, `RESUMED` `max()` vs overwrite, `IN_PROGRESS` offset/`nowMs` floor, `SKIPPED` timestamps), and scope/label `active_break` by day on `apps/web/src/app/[locale]/events/[slug]/tv/page.tsx` per T032 / US4 multi-day edge case (partial)
- [X] T069 Read `r.error_code`, roll back Dexie/UI state on any `REJECTED*` sync result (not only `RegistrationRequest` / `activity_not_live`), avoid success toasts on rejection (`sync-client.ts`, `score`, `scorecard`, `lineup`, `quick-result-sheet`, `JudgeRubricSheet`, `judge`, `schedule-live-tab`), add a dedicated `locked` prop instead of reusing `winnersPublished`, and clamp offline `shift_track` to `[-360, 360]` per FR-009 / FR-010 / T033 / T038 / T041 (partial)
- [X] T070 Prune removed festival schedule rows in `persistSchedule` (`apps/web/src/components/domain/events/schedule-live-tab.tsx`, respecting pending outbox IDs) and include tombstones/deleted IDs in schedule delta pull (`apps/api/events/views_ops.py`, `apps/api/sync_engine/services.py`) per FR-007 / FR-010 / T030 / T033 (partial) *(uses lightweight active `schedule_*_ids` snapshots in `build_pull_delta()` rather than a tombstone table)*
- [X] T071 Filter `live` items in `apps/api/events/services/live.py` and `activeBlocks` in `apps/web/src/app/[locale]/events/[slug]/tv/page.tsx` by `live_status == "LIVE"` so completed activities leave the public Live Now spotlight immediately per US5/AC1,AC3 / FR-009 / T035 / T038 (partial)
- [X] T072 Align HTTP and sync non-live guards on manual match/performance creation (`apps/api/events/views.py`, `apps/api/events/services/sync_handlers.py`), and enforce `assert_activity_editable()` on winner publish/podium or remove unused `override_not_live` field and update `research.md` R6 per research R6 / Q3:A / T038 (partial)
- [X] T073 Add a `<label>` or `aria-label={t("blockTitleLabel")}` to the new block title input in `apps/web/src/components/domain/events/schedule-live-tab.tsx:1254-1260` per FR-012 / Constitution V (partial)
- [X] T074 Add `max-w-full break-all` (or `overflow-x-auto`) to `<code>{registerPath}</code>` in `apps/web/src/components/domain/events/event-lifecycle-bar.tsx:314` and `apps/web/src/components/domain/events/entry-settings.tsx:223` to prevent `375 px` mobile overflow on long slugs per FR-012 / Constitution IV (partial)
- [X] T075 Replace remaining `"override"` / `"sync"` / `"सिंक"` technical jargon with plain wording in `apps/web/messages/en.json` and `apps/web/messages/hi.json` (`requests.overrideCapToggle`, `requests.error.entryLimitExceeded*`, `live.overrideBadge`, `queuedOffline`, `lifecycle.nextStep*`), align EN `Bracket` vs HI `ड्रॉ`, and add a Hindi gloss for `bracketExcel.bye` per FR-012 / Constitution V / T045 (partial)
- [X] T076 Reuse generated `ScheduleActionRequest` and `PatchedFestivalList` types in `apps/web/src/lib/events/ops-api.ts`, type `RegistrationRequestStaff.items` in the DRF serializer schema if feasible, and shrink `as unknown as` casts across `schedule-live-tab.tsx`, `schedule/page.tsx`, and `tv/page.tsx` per Constitution VI (partial)
- [X] T077 Map raw `exc.code` strings (such as `entry_limit_exceeded`) to plain EN/HI messages before rendering `syncError` in `apps/api/events/services/sync_handlers.py` and `apps/web/src/components/domain/events/intake-requests-tab.tsx` per FR-012 / Constitution V / T013 (partial)
- [X] T078 Render `t("noGroupsOpenYet")` on collapsed 0-group activity headers in `apps/web/src/app/[locale]/events/[slug]/register/page.tsx` instead of only after expanding per FR-001 / US1/AC4 (partial)
- [X] T079 Pass `isLocked` to `<BracketExcelDialog>` in `apps/web/src/components/domain/events/event-manager.tsx:1026-1035` and add a single-group Excel export button in `apps/web/src/components/domain/events/category-list-panel.tsx` per US3 / T027 / contracts §3.1 (missing)
- [X] T080 Add `focus-within:ring-2` on the file upload `<label>`, block backdrop close while busy, bump error/warning list copy to `text-base` in `apps/web/src/components/domain/events/bracket-excel-dialog.tsx`, and strip CR/LF/Windows-reserved characters (`<>:"|?*`) in `parseFilenameFromHeader` (`apps/web/src/lib/events/ops-api.ts`) per FR-012 / Constitution V / T026 (partial)
- [X] T081 Exclude module-scoped `SCORER` from festival-wide bracket export in `_can_export_festival_brackets` (`apps/api/events/views_ops.py`), guard `is_casual_bucket=False` on category bracket views, reuse `_team_village_summary` in `Registered Entries`, and call `.strip("'")` in `_sanitize_sheet_title` (`apps/api/events/services/excel_io.py`) per Constitution II / contracts §3.2-3.3 (partial)
- [X] T082 Reset `track.active_offset_minutes = 0` on block completion via `ScheduleBlockSyncHandler` (`apps/api/events/services/sync_handlers.py`) and offline completion in `apps/web/src/components/domain/events/schedule-live-tab.tsx` (matching `views_ops.py` and `schedule.py`) per US4/AC3 / T028 / T030 (partial)
- [X] T083 Persist fetched public schedule data into Dexie for offline reload on `apps/web/src/app/[locale]/events/[slug]/schedule/page.tsx` and `tv/page.tsx` (respecting pending outbox edits), and re-index sequentially in `handleMoveBlock` (`schedule-live-tab.tsx`) when `order_index` values tie per US4/AC4-5 / T034 / T035 (missing)
- [X] T084 Add regression tests in `apps/api/events/tests/test_schedule_and_live.py` covering `transaction.atomic()` (`T048`), scoped-org `build_pull_delta()` isolation (`T049`), `ScheduleBlockSyncHandler` cross-festival FK guard (`T058`), `MatchLineup` guard/`error_code`, and `PerformanceDetailUpdateDeleteView`/`CategoryPopulateLineupView` Q3:A handling per T031 / T039 (missing)
- [X] T085 Move orphaned `{t("datesHint")}` inside the collapsed `<details>` block directly below the date inputs in `apps/web/src/components/domain/events/entry-settings.tsx` per US6 / T043 (partial)
- [X] T086 Bump remaining interactive `min-h-11`/`h-11` buttons in Spec 024-touched files (`event-manager.tsx`, `lineup/[matchId]/page.tsx`, `intake-requests-tab.tsx`, `scorecard/[matchId]/page.tsx`, `draw/[categoryId]/page.tsx`, `members/import/page.tsx`) to `min-h-12`/`h-12`, and enlarge `tv/page.tsx:494` LIVE badge from `text-xs` to `text-sm` per FR-012 / Constitution V (partial)
- [X] T087 Prefix positive `active_offset_minutes` with `+` and replace `.replace(/^\d+\s*/, "")` with a dedicated minutes-unit i18n key in `apps/web/src/components/domain/events/schedule-live-tab.tsx` per US4 / FR-012 (partial)
- [X] T088 Update legacy `/work/festivals` link in `apps/web/src/components/domain/site/home-client-bits.tsx:53` to `/work/events` and update `event-manager.tsx:94-95` docstring from `"4-tab"` to `"6-tab"` per US6 / T044 (partial)
- [X] T089 Fix doc drift in `specs/024-registration-caps-live-ops/validation.md:61-62` (`entry-settings.tsx:228` `copyRegisterLink` uses `min-h-12`, not `min-h-11`; add full path for `apps/web/src/components/domain/CulturalLineupManager.tsx`) per `validation.md` accuracy (partial)

---

## Phase 11: Convergence

**Purpose**: Close the 22 verified findings from the Pass 2 `/speckit-converge` read-only swarm audit at commit `aea8fa1` (0 CRITICAL, 5 HIGH, 10 MEDIUM, 7 LOW; 5 contradicts, 0 missing, 17 partial, 0 unrequested). Also note pre-existing adjacent finding `B-12` (outside Spec 024 scope: `apps/api/sync_engine/services.py:309-311,375-427` `is_admin_or_org` omits `scope_festival_id__isnull=True` for non-schedule entities & `open_conflicts_count`; tracked separately). Leave `T047` unchecked until manual walkthrough and `just migrate-prod`.

- [X] T090 Fix `GROUPS_KNOCKOUT` 3+/non-power-of-2 crossover: pair cross-group instead of `['C1','C2']` in `_aligned_crossover()` (`apps/api/events/services/excel_io.py:101-113`), guard `'BYE'` in `advance_groups()`, and auto-advance `'BYE'` slots in `_lock_groups()` (`apps/api/events/services/draws.py:421-434,599-609`) per T055 / FR-006 / US3 (contradicts)
- [X] T091 Reject `override_cap=True` from `MEMBER_MANAGER` without `can_manage_festival(actor, festival_id)` on `approve`/`merge`/`apply-correction` HTTP and sync paths (`403`/`REJECTED_FORBIDDEN`, `error_code = "override_cap_forbidden"`) in `apps/api/events/views_intake.py:47-58,345-455`, `apps/api/events/services/intake.py:918-971,1080-1091,1282-1305`, and `apps/api/events/services/sync_handlers.py:958-972,1022-1065` per T052 / FR-003 / contracts §1.3 (contradicts)
- [X] T092 Invalidate `cache.delete(f"moc_community:live:{festival.id}")` in `set_module_live_status()` (`apps/api/events/services/live_guard.py:106-148`) and `ActivityModuleSyncHandler.after_change()` (`apps/api/events/services/sync_handlers.py:1466-1505`) so `FestivalLiveFeedView` never returns stale `unchanged: True` for up to 60s after `live_status` changes per T071 / US5/AC1,AC3 / FR-009 (contradicts)
- [X] T093 Scope `schedule` state merge and `persistSchedule` pruning to `selectedDay` (or return all days from `handleBootstrap`/`handleAction`) in `apps/web/src/components/domain/events/schedule-live-tab.tsx:332-390,517-528,641-654` and `apps/api/events/services/schedule.py:124-126,480,691` so multi-day events never wipe Day 2+ tracks and breaks per T070 / US4 / FR-008 (contradicts)
- [X] T094 Iterate `rejectedInBatch` in reverse (or restore only the earliest rejected snapshot per `entity_type:entity_id` while deleting all batch `outbox_prev:*` keys) in `apps/web/src/lib/offline/sync-client.ts:123-164,1273-1300` so multi-mutation rejections restore the clean original state per T069 / FR-010 (partial)
- [X] T095 Enforce `evaluate_member_combined_caps` on all opted-in directory `tm_member`s (no override for non-staff) during non-staff `DOUBLES`/`TEAM` self-join in `apps/api/events/views.py:851-860` per T050 / FR-003 / SC-002 (partial)
- [X] T096 Enforce `evaluate_member_combined_caps` for newly added active `tm_member`s when patching `teammates=[...]` on an active `DOUBLES`/`TEAM` entry in `RegistrationUpdateView.patch` (`apps/api/events/views.py:1003-1046`, Organizer-only `override_cap`) per T050 / FR-003 / SC-002 (partial)
- [X] T097 Always load `waiting_entries` and match unlinked `WAITING` `RegistrationRequest` rows (`matched_member=None`) for matched rows too in `apps/api/accounts/services/member_import.py:610-616,689-706` and `apps/api/events/services/caps.py:139-143` per T051 / FR-003 / SC-002 (partial)
- [X] T098 Guard `KNOCKOUT` padding with pre-existing `BYE`s when fewer splittable full pairs exist than `pairs_to_split` in `apps/api/events/services/excel_io.py:569-582` (pad with `BYE` or emit blocking error instead of `[None, None]`) per T054 / FR-006 / contracts §3.3 (partial)
- [X] T099 Add Organizer-only `override_cap` field to `TeamEntryInputSerializer`/`EntrySquadInputSerializer` and map `entry_limit_exceeded` to HTTP `409` instead of `400` in `apps/api/events/views_teams.py:165-179,886-937` per T061 / contracts §1.4 (partial)
- [X] T100 Block `next_intake=True` unconditionally when transitioning from `COMPLETED`/`ARCHIVED` (even if `next_status` is `LIVE`/`REGISTRATION_CLOSED`/`DRAFT`) in `apps/api/events/views.py:296-306` and `apps/api/events/services/sync_handlers.py:1270-1284` per T063 / FR-004 / data-model §1.1 (partial)
- [X] T101 Check `Array.isArray(errorBody?.errors)` before returning generic `t("error.invalid_bracket_sheet")` in `mapUploadError` (`apps/web/src/components/domain/events/bracket-excel-dialog.tsx:204-232`) so row-level commit errors display clearly per T067 / US3/AC5 / FR-012 (partial)
- [X] T102 Reset `setDrawLocked(false)` on category change or `!ok`/failed `fetchDraw` in `EventManager.loadCategory` (`apps/web/src/components/domain/events/event-manager.tsx:425-443,1320`) so `BracketExcelDialog` is never left falsely locked per T079 / US3 / FR-006 (partial)
- [X] T103 Capture original `prevSaved` in `pendingOverride` and restore/delete it on cancel and retry rejection in `apps/web/src/app/[locale]/work/lineup/[matchId]/page.tsx:307,319-325,352,355-360` per T069 / FR-009 / FR-010 (partial)
- [X] T104 Pass `pending.prevMatch` explicitly to `persistScore(pending.result, true, pending.prevMatch)` inside `confirmOverrideSave` in `apps/web/src/app/[locale]/work/score/[matchId]/page.tsx:182,210,227,248-254` so retry rejection never overwrites Dexie/UI with the rejected match per T069 / FR-009 / FR-010 (partial)
- [X] T105 Strip leading `'` in `_resolve_entry_name` / `_key()` when matching Excel-exported formula-prefixed names (avoiding `unknown_entry` round-trip errors) and add `\n` to `_FORMULA_PREFIXES` in `apps/api/events/services/excel_io.py:86-93,456-475` and `apps/api/accounts/services/member_import.py:188-192` per T064 / FR-006 / US3 (partial)
- [X] T106 Call `_sync_tracks_for_break_transition` on HTTP break `POST`/`PATCH` writing `state=ACTIVE`/`RESUMED` (or disallow direct state changes outside `action`) in `apps/api/events/views_ops.py:854-884,906-937` per T056 / FR-008 (partial)
- [X] T107 Add regression tests covering `T090`–`T106` (including `B-01`..`B-11`) in `apps/api/events/tests/test_schedule_and_live.py`, `test_bracket_excel.py`, and `test_caps_and_lifecycle.py` per T084 / SC-002..005 (partial)
- [X] T108 Preserve `module_label_hi` and `category_label_hi` on `LocalRegistrationRequestRecord.items` (`apps/web/src/lib/offline/db.ts:272-281`) and read them in `toStaffRequest` (`apps/web/src/components/domain/events/intake-requests-tab.tsx:252,254`) per T076 / FR-012 (partial)
- [X] T109 Record `outbox_prev:<mutation_id>` snapshots in `sync_meta` (or enqueue via `enqueue*Mutation`) on override retries in `apps/web/src/app/[locale]/work/lineup/[matchId]/page.tsx:269-297` and `apps/web/src/app/[locale]/work/judge/[categoryId]/page.tsx:278-286` per T069 / T053 / FR-010 (partial)
- [X] T110 Bump sub-48 px controls (`h-11 w-11`, `h-11 w-16`, `h-9`, sticky buttons `py-2.5` without `min-h-12`) to `min-h-12`/`h-12` and `text-xs` error/toast copy (`:495,500`) to `text-base` in `apps/web/src/components/domain/JudgeRubricSheet.tsx:419-531` per FR-012 / Constitution V / T069 (partial)
- [X] T111 Fix remaining line/status doc drift in `specs/024-registration-caps-live-ops/validation.md:60,108` (`copyRegisterLink` is at `entry-settings.tsx:210-216`, and update line 108 note since `T048`–`T089` are checked `[X]`) per T089 / `validation.md` (contradicts)

---

## Phase 12: Convergence

**Purpose**: Close the final 3 verified findings from the Pass 3 `/speckit-converge` read-only swarm audit at commit `3e6c9bd` (0 CRITICAL, 0 HIGH, 1 MEDIUM, 2 LOW; 1 contradicts, 0 missing, 2 partial, 0 unrequested). Leave `T047` unchecked until manual walkthrough and `just migrate-prod`.

- [X] T112 Default missing `actual_started_at`/`actual_resumed_at` to `timezone.now()` when HTTP break `POST`/`PATCH` transitions `state` to `ACTIVE`/`RESUMED` in `apps/api/events/views_ops.py:871-888,920-951` (matching `ScheduleBreakSyncHandler` and `apply_schedule_action` so `project_festival_schedule()` never drifts `ACTIVE` break end or ignores `RESUMED` breaks) and assert both timestamps in `test_t106` (`apps/api/events/tests/test_schedule_and_live.py:1572-1607`) per FR-008 / T106 (partial)
- [X] T113 Add `min-h-12` to the performer-strip `<button>` in `apps/web/src/components/domain/JudgeRubricSheet.tsx:290-303` so mobile touch targets meet the 48 px requirement per T110 / FR-012 / Constitution V (partial)
- [X] T114 Remove stale `"and checking off T090–T111 in tasks.md"` phrase at `specs/024-registration-caps-live-ops/validation.md:151` (and nudge `:60` line ref `210-216` → `209-215`) since `T090`–`T111` are all `[X]` per T111 / `validation.md` (contradicts)

## Phase 13: Convergence

- [X] T115 CRITICAL: Raise the remaining 14 px (`text-sm`) buttons, form labels, helper and error lines to at least 16 px in `apps/web/src/components/domain/events/schedule-live-tab.tsx` (Print / display links, Go live / Complete / Reopen buttons, track and break form labels, break and slot action buttons, slot detail lines) and `apps/web/src/components/domain/events/event-lifecycle-bar.tsx` (copy-link label, link, button and error line); short status badges may stay smaller; check at 360 px in English and Hindi per FR-012, Constitution V (contradicts)
