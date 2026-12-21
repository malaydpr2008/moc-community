# Tasks: Offline-Ready Tournament Paperwork Kit, Mass-Start Direct Podium Scoring & Stage Calling Queue

**Input**: Design documents from `/specs/030-offline-paperwork-podium-and-stage/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/api-and-ui.md`, `quickstart.md` (and Spec 029 `events/0029_verified_payment_receipts.py` applied)

**Tests**: Included per FR-014 and Constitution Verification Gates (automated RBAC, zero-PII paperwork verification, Direct Podium/Heats & ties, Stage Calling Queue privacy/slot checks, and offline `sync_engine` conflict auditing).

**Organization**: Tasks are grouped by user story (`US1`–`US3`, P1 → P2) so each story is independently implementable and testable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`–`[US3]`) for story phases only; Foundational and Polish phases omit story labels
- Every task includes exact file paths and verbatim data/validation constraints from `data-model.md` and `contracts/api-and-ui.md`

---

## Phase 1: Foundational (Additive Schema Migration, Enums, Permissions & Offline Store)

**Purpose**: Shared additive schema, enum overrides, scoped paperwork RBAC, guest-merge integrity, and Dexie `version(7)` store required by all three user stories.

**⚠️ CRITICAL**: Complete this phase before beginning any user story implementation.

- [ ] T001 Extend `EventCategory` (`Format.DIRECT_PODIUM = "DIRECT_PODIUM", "Direct Podium / Heats"` fitting `max_length=16`, `calling_queue_locked = BooleanField(default=False)`, `calling_queue_locked_at = DateTimeField(null=True, blank=True)`, `calling_session_starts_at = DateTimeField(null=True, blank=True)`, `calling_slot_duration_minutes = PositiveSmallIntegerField(null=True, blank=True)` validated `1..180`, `calling_stage_label = CharField(max_length=120, blank=True, default="")`, `calling_stage_label_hi = CharField(max_length=120, blank=True, default="")`), extend `CategoryPodium` (`result_note = CharField(max_length=120, blank=True, default="")`, `recorded_by = ForeignKey("accounts.MemberProfile", on_delete=SET_NULL, null=True, blank=True, related_name="recorded_podiums")`, `version = PositiveIntegerField(default=1)`, `field_updated_at = JSONField(default=dict, blank=True)`), add `PerformanceEntry.Status.UP_NEXT = "UP_NEXT", "Up Next"`, and add `DirectPodiumHeat` (`id` UUIDField PK, `category`, `round_number` `1..20`, `heat_number` `1..100`, `label` max 80, `is_final`, `status` `PENDING`/`IN_PROGRESS`/`COMPLETED`, `participant_registration_ids` JSONField, `qualifier_registration_ids` JSONField, `notes` max 300, `recorded_by`, `version`, `field_updated_at`, `created_at`, `updated_at`, `UniqueConstraint(fields=["category", "round_number", "heat_number"], name="unique_podium_heat_per_cat_round")`, `Index(fields=["category", "round_number", "heat_number"], name="idx_podium_heat_cat_round")`) in `apps/api/events/models.py` and generate additive migration `apps/api/events/migrations/0030_offline_paperwork_podium_stage.py`
- [ ] T002 [P] Register non-colliding `ENUM_NAME_OVERRIDES` (`CategoryFormatEnum`, `DirectPodiumHeatStatusEnum`, `PaperworkDocTypeEnum`, `PaperworkScopeEnum`) in `apps/api/config/settings/base.py` and add scoped paperwork RBAC helpers `get_printable_module_ids(member, festival)` and `can_print_paperwork_module(member, module)` (Global Site Admin unrestricted; Organizer & Member Manager full festival; scoped Scorer & Judge assigned activities only; others denied) in `apps/api/events/permissions.py`
- [ ] T003 [P] Update `merge_guest_into_profile` in `apps/api/accounts/services/guests.py` to rewrite deduplicated registration UUIDs inside `DirectPodiumHeat.participant_registration_ids` and `qualifier_registration_ids` (and preserve `CategoryPodium` / `PerformanceEntry` on the surviving registration), and bump `CommunityLocalDB` in `apps/web/src/lib/offline/db.ts` to `version(7)` adding `podium_heats` (`"id, category_id, round_number, heat_number, status, updated_at"`), `category_podiums` (`"category_id, winners_published, updated_at"`), and calling-queue fields on `LocalCategoryRecord`

**Checkpoint**: Migration `0030_offline_paperwork_podium_stage` applies cleanly (`makemigrations --check --dry-run` passes), scoped RBAC helpers are ready, and Dexie `version(7)` schema is defined.

---

## Phase 2: User Story 1 — One-Stop Printable Offline Tournament Paperwork Kit (Priority: P1) 🎯 MVP

**Goal**: Provide a unified **Print Paperwork Pack** hub (`/work/events/[slug]/paperwork`) backed by a zero-PII, RBAC-scoped batched API rendering crisp browser-printable A4 sheets (`EN`, `HI`, or `EN + HI`) across Knockout/Round-Robin Brackets, all template-driven Match Scorecards (pre-filled or blank packs), multi-judge (`Judge 1..N`) Rubric Sheets, Mass-Start Heat/Podium Sheets, and Stage Anchor Calling Sheets.

**Independent Test**: Open `/work/events/[slug]/paperwork` across a multi-activity festival as Global Site Admin, Organizer, Member Manager, scoped Scorer, scoped Judge, and plain member; verify scoped access (`403` for plain member and cross-module requests); preview & print all 5 document types in `EN`, `HI`, and `EN + HI` with `blank_count=4` and `judge_copies=3`; confirm clean A4 page breaks and zero PII leakage anywhere in API payloads or DOM.

### Implementation for User Story 1

- [ ] T004 [US1] Implement batched, zero-PII `build_festival_paperwork_pack` (`doc_type` in `all|brackets|scorecards|rubrics|heats|stage_queue`, repeatable `module_id`/`category_id` filters, `blank_count` `0..50`, `judge_copies` `1..10`) in `apps/api/events/services/paperwork.py` projecting strictly competition-safe fields across all templates (including `PARTICIPATION` showcase modules mapped to Stage Anchor & Calling Sheets, names EN/HI, village/unit EN/HI, seeds, performance titles, matches/BYEs, rubric criteria, heats, calling slots; strictly excluding phones, emails, addresses, DOBs, ages, father/spouse names, staff notes, and payment records)
- [ ] T005 [US1] Create strict allowlisted `PaperworkPack*Serializer` classes in `apps/api/events/serializers_paperwork.py`, implement `FestivalPaperworkPackView` (`GET /api/v1/festivals/<slug>/paperwork-pack/`, `IsAuthenticatedMember` gated by `get_printable_module_ids`, returning `403` on zero permitted modules or explicit unassigned `module_id`/`category_id`) in `apps/api/events/views_paperwork.py`, and register the route in `apps/api/events/urls.py`
- [ ] T006 [P] [US1] Build modular A4 `@media print` sheet components (supporting `EN`, `HI`, and `EN + HI` with self-hosted Noto Sans / Devanagari, automatic `break-after: page`, festival/activity/category headers, and zero PII): `apps/web/src/components/domain/events/paperwork/bracket-fixture-sheet.tsx` (Knockout, Groups+Knockout, Round-Robin & blank bracket slots), `apps/web/src/components/domain/events/paperwork/match-scorecard-sheet.tsx` (`SETS_POINTS`, `WIN_DRAW_LOSS`, `CRICKET_INNINGS`, `GENERIC_SCORE`, pre-filled or `blank_count`), and `apps/web/src/components/domain/events/paperwork/judge-rubric-sheet.tsx` (configured rubric criteria, max marks, total column, ordered participants, `Judge 1..N` multi-copy page breaks)
- [ ] T007 [P] [US1] Build `apps/web/src/components/domain/events/paperwork/mass-start-heat-sheet.tsx` (participant check-in / numbered heats / qualifier checkboxes / 1st–2nd–3rd finish & referee signature block) and `apps/web/src/components/domain/events/paperwork/stage-calling-sheet.tsx` (covering both `JUDGE_RUBRIC` and `PARTICIPATION` showcase modules: Slot #, session start time, optional staff-only planning duration, EN/HI performer name, village/unit, public title/genre, blank Reported / On Stage / Done checkboxes, and optional highlight/remark column)
- [ ] T008 [US1] Build `apps/web/src/components/domain/events/paperwork/paperwork-pack-hub.tsx` (scope selector locked to assigned activities for Scorers/Judges, doc-type filter, `EN`/`HI`/`EN+HI` toggle, `blank_count` `0..50`, `judge_copies` `1..10`, live preview, single-click `window.print()`), create `apps/web/src/app/[locale]/work/events/[slug]/paperwork/page.tsx`, and wire prominent **Print Paperwork Pack** links in `apps/web/src/components/domain/events/event-manager.tsx` and `apps/web/src/app/[locale]/work/page.tsx`
- [ ] T009 [US1] Add pytest coverage in `apps/api/events/tests/test_offline_paperwork_podium_stage.py` verifying scoped RBAC on `GET /paperwork-pack/` (`403` anonymous/member, assigned-only + `403` cross-module for Scorer & Judge, full festival for Member Manager, Organizer, and unrestricted Global Site Admin), multi-template payload shapes, `blank_count`/`judge_copies` validation bounds, and strict zero-PII response assertions

**Checkpoint**: User Story 1 (MVP) is complete and independently verifiable end-to-end.

---

## Phase 3: User Story 2 — Mass-Start / Multi-Heat Direct Podium Scoring (Priority: P1)

**Goal**: Enable `DIRECT_PODIUM` category setup, optional balanced heats → Final qualifier advancement, searchable bilingual 1st/2nd/3rd podium recording (supporting tied ranks at 1st/2nd/3rd, optional 3rd place, and optional short `result_note`), offline-first Dexie + `sync_engine` conflict-audited writes, and automatic publication to public Results, Winners, and Member Medals views.

**Independent Test**: Configure a `DIRECT_PODIUM` category with 12 participants; test direct 1st/2nd podium (omitting 3rd); then go offline on `/work/podium/[categoryId]`, generate 2 balanced heats, mark 3 qualifiers per heat, advance to Final, reload offline, record 1st, 2nd, and two tied 3rd-place winners with `result_note`, reconnect to sync cleanly, verify publication on `/events/[slug]/winners` and profile medals, and verify concurrent offline edits create `SyncConflict`.

### Implementation for User Story 2

- [ ] T010 [US2] Implement `apps/api/events/services/direct_podium.py` (`generate_balanced_heats` supporting `heat_size`/`heat_count`/`only_checked_in`/`replace_existing_round`, `create_podium_heat`, `update_podium_heat`, `delete_podium_heat`, and `advance_podium_heats` collecting deduplicated qualifiers into next round / Final) and extend `save_quick_podium` & `_place` in `apps/api/events/services/winners.py` to support tied ranks (up to 4 per rank `1..3`, max 12 total), optional 2nd/3rd place, optional `result_note` (max 120), `recorded_by`, `EventCategory.field_updated_at["podium_places"]`, and `core.history` diff logging
- [ ] T011 [US2] Implement `DirectPodiumHeatSyncHandler` (client UUIDv4 create/update, `can_score_module` + `assert_activity_editable`) and `CategoryPodiumSyncHandler` (atomic per-category sync keyed by `category_id` on `EventCategory.version` + `field_updated_at["podium_places"]`, logging `SyncConflict` on overlapping concurrent offline edits) in `apps/api/events/services/sync_handlers.py`, register both in `apps/api/sync_engine/handlers.py`, and expose `podium_heats` and `category_podiums` in `build_pull_delta` (`apps/api/sync_engine/services.py`), `SyncPullResponseSerializer` (`apps/api/sync_engine/serializers.py`), `FestivalOfflineBundleView` (`apps/api/events/views.py`), and `OfflineBundleSerializer` (`apps/api/events/serializers.py`)
- [ ] T012 [US2] Add `DirectPodiumHeatSerializer`, `DirectPodiumHeatCreateOrGenerateSerializer`, `DirectPodiumHeatUpdateSerializer`, and `DirectPodiumHeatAdvanceSerializer`, extend `PodiumPlaceSerializer`, `QuickPodiumPlaceInputSerializer`, `QuickPodiumWriteSerializer` (max 12 + `result_note`), `QuickPodiumResponseSerializer` (`category_version`), and `CategoryDetailSerializer` (`podium` when `winners_published=True`) in `apps/api/events/serializers.py`; relax `CategoryPodiumView` to `can_score_module` (plus `assert_activity_editable` on write) and add `CategoryPodiumHeatListCreateView`, `DirectPodiumHeatDetailView`, and `CategoryPodiumHeatAdvanceView` in `apps/api/events/views.py` and `apps/api/events/urls.py`
- [ ] T013 [P] [US2] Add offline outbox enqueue & pull helpers for `DirectPodiumHeat` and `CategoryPodium` in `apps/web/src/lib/offline/sync-client.ts`, upgrade `apps/web/src/components/domain/events/quick-podium-panel.tsx` (searchable bilingual EN/HI/village picker, "+ Add tied winner", optional 3rd place, `result_note`, offline sync), and create mobile-first `apps/web/src/components/domain/events/direct-podium-scorer.tsx` (optional **Heats** tab + **Podium** tab, ≥ 48 px touch targets, zero overflow at 360 px, **Print Heat Sheet** shortcut)
- [ ] T014 [US2] Create mobile-first scorer route `apps/web/src/app/[locale]/work/podium/[categoryId]/page.tsx`, wire `DIRECT_PODIUM` format option + Direct Podium scorer links into `apps/web/src/components/domain/events/event-manager.tsx` and `apps/web/src/app/[locale]/work/page.tsx`, and render published Direct Podium winners (including tied ranks & `result_note`) cleanly in `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx`
- [ ] T015 [US2] Add pytest coverage in `apps/api/events/tests/test_offline_paperwork_podium_stage.py` verifying `DIRECT_PODIUM` category setup, optional direct podium without heats (partial 1st/2nd only + joint 3rd ties + `result_note`), multi-heat generation → qualifier advancement → Final, publication into `FestivalWinnersView`/`MemberMedalsView`, `can_score_module` RBAC (`403` for Judge/Member/unassigned Scorer), and `sync/push` + `SyncConflict` auditing for concurrent offline `DirectPodiumHeat` and `CategoryPodium` edits

**Checkpoint**: User Story 2 is complete and independently verifiable offline and online.

---

## Phase 4: User Story 3 — Locked Stage Calling Queue, Anchor Cue Sheet & Confirmed Performer Slot Display (Priority: P2)

**Goal**: Allow organizers to order, lock, and publish a Stage Calling Queue with session start time and optional staff-only planning duration; surface **Confirmed Slot # + Session Start Time + Live "Now On Stage"** publicly and in **My Entries & Status** (without fragile auto-calculated public slot clock times); and enable offline-capable one-tap backstage queue stepping (`Up Next` → `On Stage` → `Done` / `Absent`) for scoped Scorers and Organizers.

**Independent Test**: Lock a 6-performer calling queue with session start time & `5`-min planning duration; verify `calling_slot_duration_minutes` is `null` for public callers while visible on printed Anchor Cue Sheets; verify signed-in performer #5 sees Confirmed Slot `#5`, session start time, and live **"Now On Stage"** in **My Entries & Status** and on the public Activity page; step through `UP_NEXT` → `PERFORMING` → `COMPLETED` / `ABSENT` offline on mobile as a scoped Scorer and verify clean sync on reconnect.

### Implementation for User Story 3

- [ ] T016 [US3] Implement `configure_calling_queue` (`can_manage_festival`: atomic slot renumbering `1..N`, `calling_queue_locked`, `calling_session_starts_at`, `calling_slot_duration_minutes` `1..180`, `calling_stage_label`/`_hi`, `HistoryEntry`) and `update_performance_stage_status` (`can_score_module` + `assert_activity_editable`: preserving backwards-compatible DB enum values `SCHEDULED`/`UP_NEXT`/`PERFORMING`/`COMPLETED`/`ABSENT` where `PERFORMING` = UI "On Stage" and `COMPLETED` = UI "Done", optional `auto_complete_current` advancing prior `PERFORMING` to `COMPLETED` and calling `mark_linked_blocks_completed`) in `apps/api/events/services/cultural.py`, and extend `PerformanceEntrySyncHandler` in `apps/api/events/services/sync_handlers.py` so scoped Scorers (`can_score_module`) can sync `status`-only mutations (including `UP_NEXT`) while structural fields remain `can_manage_festival`
- [ ] T017 [US3] Add `CallingQueueConfigSerializer` and `PerformanceStageStatusSerializer`, extend `CategoryDetailSerializer` (public `calling_queue_locked`, `calling_session_starts_at`, `calling_stage_label`/`_hi`, `now_on_stage_slot`, `up_next_slot`; staff-only `calling_slot_duration_minutes`) and `MyEntrySerializer` in `apps/api/events/serializers.py`; add `CategoryCallingQueueView` (`PUT /api/v1/categories/<category_id>/calling-queue/`) and `PerformanceStageStatusView` (`POST /api/v1/performances/<entry_id>/stage-status/`) in `apps/api/events/views.py` and `apps/api/events/urls.py`; and attach confirmed calling slot fields (`calling_slot_number`, `calling_session_starts_at`, `calling_stage_label`/`_hi`, `calling_entry_status`, `calling_now_on_stage_slot`) in `build_my_sheet_status` (`apps/api/events/services/identity_claims.py`), `MySheetEntrySerializer` (`apps/api/events/serializers_sheet.py`), and `MyEntriesView` (`apps/api/events/views.py`)
- [ ] T018 [P] [US3] Add offline `PerformanceEntry` stage-status outbox helper in `apps/web/src/lib/offline/sync-client.ts`, build `apps/web/src/components/domain/events/stage-calling-queue-panel.tsx` (organizer up/down 48 px reorder buttons, session start date/time, optional planning duration, stage label, Lock & Publish toggle, Print Anchor Cue Sheet link; backstage one-tap **Up Next** (`UP_NEXT`), **On Stage** (`PERFORMING`), **Done** (`COMPLETED`), **Absent** (`ABSENT`) ≥ 48 px buttons), and create mobile-first backstage route `apps/web/src/app/[locale]/work/stage/[categoryId]/page.tsx`
- [ ] T019 [US3] Wire `StageCallingQueuePanel` & backstage links into `apps/web/src/components/domain/events/event-manager.tsx` and `apps/web/src/app/[locale]/work/page.tsx`, update `apps/web/src/components/domain/CulturalLineupView.tsx` and `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx` (show Session Start Time, stage label, live **"Now On Stage: Slot #X"** banner, and `UP_NEXT` badge — never auto-calculated per-slot clock times), and update `apps/web/src/components/domain/events/my-sheet-status-strip.tsx` & `apps/web/src/components/domain/events/my-entries-card.tsx` to display confirmed Slot #, session start time, and live stage progress
- [ ] T020 [US3] Add pytest coverage in `apps/api/events/tests/test_offline_paperwork_podium_stage.py` verifying Organizer-only lock/order (`403` for Scorer/Judge/Member), `calling_slot_duration_minutes` hidden (`null`) for non-staff callers on `CategoryDetailView`, confirmed Slot # + `calling_now_on_stage_slot` in `my-sheet-status` & `me/entries`, one-tap `stage-status` transitions with `auto_complete_current`, and offline `PerformanceEntry` `status`-only sync for scoped Scorers (`403` if a Scorer attempts to edit `order_number` via sync)

**Checkpoint**: All 3 user stories (`US1`–`US3`) are implemented and tested.

---

## Phase 5: Polish, Typed API Client, Bilingual Copy & Full Verification

**Purpose**: Regenerate OpenAPI schema & TypeScript client, finalize 100% EN/HI translations, verify Constitution gates, and run full test/build validation.

- [ ] T021 Regenerate OpenAPI schema & TypeScript client (`& "C:\Program Files\Git\bin\bash.exe" scripts/api-schema.sh`), export all new Spec 030 types (`PaperworkPackResponse`, `DirectPodiumHeat`, `CallingQueueConfig`, `PerformanceStageStatus`, updated `CategoryFormatEnum` / `PerformanceEntryStatusEnum` / `DirectPodiumHeatStatusEnum`) in `packages/api-client/src/index.ts`, and wire generated-type API wrappers in `apps/web/src/lib/events/api.ts` and `apps/web/src/lib/events/sheet-api.ts`
- [ ] T022 [P] Add complete plain-language English and Hindi translations (100% key parity, zero hardcoded community/game names) for the Print Paperwork Pack hub & all 5 print sheet types, Direct Podium / Heats scorer, and Stage Calling Queue / Confirmed Slot displays in `apps/web/messages/en.json` and `apps/web/messages/hi.json`
- [ ] T023 Run all verification gates (`scripts/check-fixed-names.sh`, `ruff check`, `ruff format --check`, `makemigrations --check --dry-run`, `pytest -q`, `@moc-community/api-client typecheck`, `web check:i18n`, `web test`, `web lint`, `web typecheck`, `web build`) and verify Scenarios A, B, and C in `specs/030-offline-paperwork-podium-and-stage/quickstart.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Prerequisite**: Spec 029 (`events/0029_verified_payment_receipts.py`) SHOULD be applied before Spec 030 Phase 1 (or re-parent `0030` if implemented standalone).
- **Phase 1 (Foundational)**: `T001` blocks all User Stories (`T004`–`T020`); `T002` and `T003` can run in parallel with or immediately after `T001`.
- **Phase 2 (US1, P1 🎯 MVP)**: Depends on `T001` and `T002`. Print sheet components (`T006`, `T007`) parallelize cleanly with backend service/view (`T004`, `T005`).
- **Phase 3 (US2, P1)**: Depends on `T001`–`T003`. Frontend offline scorer (`T013`) parallelizes with backend views (`T012`) once `T003` is complete.
- **Phase 4 (US3, P2)**: Depends on `T001`–`T003`. Frontend stage panel (`T018`) parallelizes with backend views (`T017`).
- **Phase 5 (Polish)**: Run `T021` (OpenAPI regen & client wrappers) right after backend views (`T005`, `T012`, `T017`) so frontend components compile directly against generated types; `T022` (EN/HI translations) runs in parallel; `T023` validates all gates last.

### Parallel Opportunities

- **Within Phase 1**: `T002` (`base.py`, `permissions.py`) and `T003` (`guests.py`, `db.ts`) touch disjoint files.
- **Within US1**: `T006` (`bracket-fixture-sheet`, `match-scorecard-sheet`, `judge-rubric-sheet`) and `T007` (`mass-start-heat-sheet`, `stage-calling-sheet`) can be authored concurrently.
- **Within US2**: `T013` (`sync-client.ts`, `quick-podium-panel.tsx`, `direct-podium-scorer.tsx`) can progress alongside `T010`–`T012`.
- **Within US3**: `T018` (`sync-client.ts`, `stage-calling-queue-panel.tsx`, `/work/stage/[categoryId]`) can progress alongside `T016`–`T017`.

### Implementation Strategy

1. **MVP Slice (Phases 1–2, `T001`–`T009`)**: Deliver zero-PII, scoped Print Paperwork Pack covering all 5 document types so the entire festival runs safely on paper during any home-server power outage.
2. **Mass-Start Direct Podium & Heats (Phase 3, `T010`–`T015`)**: Ship offline-first multi-heat / direct podium scoring with shared ranks and automatic Winners/Medals publication.
3. **Locked Stage Calling Queue (Phase 4, `T016`–`T020`)**: Ship confirmed Slot # + Session Start Time + Live "Now On Stage" indicators and one-tap offline backstage queue stepping.
4. **Contract Sync & Full Verification (Phase 5, `T021`–`T023`)**: Lock OpenAPI client types, 100% EN/HI parity, and all automated + quickstart gates.
