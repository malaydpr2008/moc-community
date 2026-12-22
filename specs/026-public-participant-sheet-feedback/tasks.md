# Tasks: Public Source-of-Truth Participant Sheet, Edit Suggestions & Member Feedback

**Input**: Design documents from `/specs/026-public-participant-sheet-feedback/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/api-and-ui.md`, `quickstart.md`

**Organization**: Tasks are grouped by user story (`US1`–`US4`) so each story can be implemented, tested, and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- All descriptions include exact repository file paths and verbatim constraints from `data-model.md` and `contracts/api-and-ui.md`

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Confirm clean working baseline and existing test health before adding models, endpoints, and public UI components.

- [X] T001 Verify local baseline test suites pass by running `uv run pytest events/tests/test_rbac_and_privacy.py events/tests/test_category_modules.py -q` in `apps/api/` and `pnpm --filter web test` from repo root

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core database models, additive migration, rate-throttle settings, reusable tap-friendly `<InfoTip />`, and typed API client scaffold that all user stories depend on.

**⚠️ CRITICAL**: No user story implementation begins until Phase 2 is complete.

- [X] T002 Add `RegistrationEditSuggestion` (`id` UUIDField, `reference_code` CharField max_length=20 unique `EDT-XXXXXX`, `festival` FK Festival, `registration` FK EventRegistration, `target_member` nullable FK MemberProfile, `status` choices `PENDING`/`APPROVED`/`REJECTED` default `PENDING`, `submitted_by_member` nullable FK, `submitter_name` max_length=150, `submitter_phone` max_length=20, `before_snapshot` JSONField, `proposed_changes` JSONField, `reason_note` TextField max_length=500, `reviewed_by`, `reviewed_at`, `review_note` max_length=300, indexes `idx_edit_sugg_fest_status` & `idx_edit_sugg_reg_status`) and `EventFeedbackNote` (`id` UUIDField, `festival` FK Festival, `module` nullable FK ActivityModule, `author` FK MemberProfile, `topic` choices `IMPROVEMENT`/`QUESTION`/`CRITIQUE`/`APPRECIATION` default `IMPROVEMENT`, `body` TextField max_length=1000, `status` choices `VISIBLE`/`HIDDEN` default `VISIBLE`, `organizer_reply` TextField max_length=1000, `replied_by`, `replied_at`, `moderated_by`, `moderated_at`, `moderation_reason` max_length=300, `edited_at`, indexes `idx_feedback_fest_status` & `idx_feedback_mod_status`) in `apps/api/events/models.py`
- [X] T003 Create additive schema migration `apps/api/events/migrations/0026_registration_edit_suggestions_and_feedback.py` for `RegistrationEditSuggestion` and `EventFeedbackNote` (depends on T002)
- [X] T004 [P] Register DRF `ScopedRateThrottle` rates `edit_suggestions` (`20/hour`) and `feedback_post` (`15/hour`) in `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]` in `apps/api/config/settings/base.py`
- [X] T005 [P] Build the reusable, accessible, tap-friendly (`min-h-12 min-w-12` `≥ 48 px` trigger per Constitution V, click/tap popover closing on Escape or outside tap, never hover-only, `≥ 16 px` body text) `<InfoTip />` component in `apps/web/src/components/ui/info-tip.tsx`
- [X] T006 [P] Create typed frontend API helper module `apps/web/src/lib/events/sheet-api.ts` defining interfaces and `apiFetch` wrappers for `fetchParticipantSheet`, `submitRegistrationEditSuggestion`, `fetchFestivalEditSuggestions`, `approveRegistrationEditSuggestion`, `rejectRegistrationEditSuggestion`, `fetchFestivalFeedback`, `createFestivalFeedback`, `updateFestivalFeedback`, `deleteFestivalFeedback`, `replyFestivalFeedback`, and `moderateFestivalFeedback`

**Checkpoint**: Migration `0026`, throttle rates, `<InfoTip />`, and `sheet-api.ts` are ready — user story work can begin.

---

## Phase 3: User Story 1 - Participants-First Simple Public Activity Page (Priority: P1) 🎯 MVP

**Goal**: Make every public activity page immediately welcoming and clear for non-technical users by placing **Participants** first and selecting it by default before draws/matches start, with plain-language source-of-truth banners and tap-friendly Info (`i`) helpers.

**Independent Test**: Open a published activity page on mobile (`390 px`) and desktop before any draw is locked or matches exist; verify **Participants** is first in the tab bar and active by default, tapping any Info (`i`) icon opens a plain EN/HI explanation, and switching categories or to Draw/Matches works seamlessly.

### Implementation for User Story 1

- [X] T007 [US1] Reorder the tab bar in `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx` so **Participants (`N`)** is always first (`Participants` → `Draw`/`Standings` → `Matches`), select `"participants"` by default whenever the active category has no locked draw and zero matches/performances (honoring `?tab=participants` deep links as well), upgrade category chips and tabs to `≥ 48 px` (`min-h-12`) with `≥ 16 px` labels, and add a plain-language source-of-truth lock/open banner with `<InfoTip />` explaining that this list generates the tournament draw once locked (depends on T005)
- [X] T008 [P] [US1] Add English and Hindi translations for the Participants-first source-of-truth banner, open vs. locked-for-draw explanations, and Info (`i`) popover copy in `apps/web/messages/en.json` and `apps/web/messages/hi.json`
- [X] T009 [P] [US1] Add a pure tab-selection helper and unit tests in `apps/web/src/lib/events/activity-tabs.ts` and `apps/web/src/lib/events/activity-tabs.test.ts` verifying Participants is always first and defaults to `"participants"` when no draw is locked and zero matches exist, while respecting explicit `?tab=` query overrides

**Checkpoint**: User Story 1 is independently functional — visitors land straight on Participants with clear, non-technical guidance.

---

## Phase 4: User Story 2 - Mobile-Friendly Interactive Participant Sheet & Suggest-Edit Approval Flow (Priority: P1)

**Goal**: Deliver the interactive, privacy-enforced Participant Sheet (mobile expandable Card View + sticky-column Sheet View toggle; 9 public-safe fields for public/members, 17 fields for staff) with 1-tap **Suggest Edit** (open to anyone, rate-limited, supporting blind private corrections) flowing into the unified Event Manager **Requests** approval inbox with side-by-side diffs and draw-lock enforcement.

**Independent Test**: Open the Participant Sheet on mobile (`390 px`) and desktop, toggle between Card View and Sheet View, verify zero PII in public/member API responses vs. 17 fields for staff, submit a row edit suggestion (including a blind private phone fix), approve it in Event Manager → Requests → Sheet Edit Suggestions, confirm the official list updates immediately (and sync versions bump), and confirm locked draws block edits with `409 category_locked_for_draw`.

### Implementation for User Story 2

- [X] T010 [US2] Implement `build_festival_participant_sheet(festival, actor, *, module_filter=None, category_id=None, village=None, q=None)` in `apps/api/events/services/participant_sheet.py` using batched zero-N+1 queries, reusing `excel_io._category_dimension_labels()` for `play_format`/`group_label`/`age_tier`, computing `is_locked_for_draw` (`Draw(state=LOCKED)` or `module.live_status in (LIVE, COMPLETED)`) and `pending_edits_count`, and strictly omitting `staff_fields` and `staff_members` unless `is_staff_view` (`can_enter_people` / `can_manage_festival` / global unscoped `MEMBER_MANAGER`) is `True` (populating summary `staff_fields` on every staff row plus per-member `staff_members` on Doubles/Team rows) (depends on T002)
- [X] T011 [US2] Implement `submit_edit_suggestion(...)`, `list_festival_edit_suggestions(...)`, `approve_edit_suggestion(...)`, and `reject_edit_suggestion(...)` in `apps/api/events/services/participant_sheet.py` with `EDT-XXXXXX` reference code generation, strict `proposed_changes` validation (`full_name`, `village_unit`, `category_id`, `partner_name`, `withdraw`, plus blind private `phone`, `date_of_birth`, `approx_age`, `gender`, `father_or_spouse_name`, `district`), `409 category_locked_for_draw` checks at both submit and approve time, `400 incompatible_entry_type` and `409 already_registered_in_target` guards on `category_id` moves (updating `team.category` on Doubles/Team moves and enforcing `override_cap` behind `can_manage_festival`), atomic approval applying member & registration changes (recalculating `MemberProfile.age_group` when `date_of_birth` changes and bumping `version` + `field_updated_at`), and `HistoryEntry` audit logging (`event.edit_suggestion.approved` / `event.edit_suggestion.rejected`) (depends on T010)
- [X] T012 [US2] Create OpenAPI-typed serializers for participant sheet (`ParticipantSheetResponseSerializer`, `ParticipantSheetRowSerializer`, optional `staff_fields` & `staff_members` strictly omitted for non-staff) and edit suggestions (`RegistrationEditSuggestionCreateSerializer`, `RegistrationEditSuggestionReceiptSerializer`, `RegistrationEditSuggestionStaffSerializer`, `EditSuggestionApproveSerializer`, `EditSuggestionRejectSerializer`) in `apps/api/events/serializers_sheet.py` (depends on T011)
- [X] T013 [US2] Implement `FestivalParticipantSheetView`, `FestivalEditSuggestionListCreateView` (`AllowAny` `POST` with `ScopedRateThrottle` scope `edit_suggestions`; `_can_review_intake` `GET`), `EditSuggestionApproveView`, and `EditSuggestionRejectView` in `apps/api/events/views_sheet.py`, and register `festivals/<slug:slug>/participant-sheet/`, `festivals/<slug:slug>/edit-suggestions/`, `edit-suggestions/<uuid:suggestion_id>/approve/`, and `edit-suggestions/<uuid:suggestion_id>/reject/` in `apps/api/events/urls.py` (depends on T004, T012)
- [X] T014 [US2] Build `<SuggestEditSheet />` drawer in `apps/web/src/components/domain/events/suggest-edit-sheet.tsx` pre-filling the selected row's public details (`Player Name`, `Village / Unit`, `Category / Division`, `Partner / Team`, `Withdraw entry`), offering a collapsible blind **"Update private details (phone, age/DOB, father's name, district)"** section (always starting blank), plain-language reason textarea (`maxLength={500}`), optional guest name/phone fields when signed out, Doubles/Team member selector when applicable, offline reconnect guard, `<InfoTip />` approval explanation, and `EDT-XXXXXX` confirmation state (depends on T005, T006, T013)
- [X] T015 [US2] Build `<ParticipantSheet />` in `apps/web/src/components/domain/events/participant-sheet.tsx` with source-of-truth status banner + `<InfoTip />`, mobile-default expandable **Card View** (`< 768 px`, zero horizontal overflow) + desktop-default **Sheet View** (`≥ 1024 px`) with 1-tap `Cards | Sheet` toggle, sticky left `Player Name` column + mobile horizontal swipe cue in Sheet View, live search + Activity/Category/Village/Looking-for-partner filters, progressive 50-row "Show more" pagination, 9 public columns (and 17 columns + per-member `staff_members` details when `is_staff_view` is true), offline fallback reading public-safe rows from `localDb.registrations`/`categories`/`modules` (never persisting `staff_fields` for non-staff), `Pending review` badge when `pending_edits_count > 0`, 1-tap **Suggest Edit** action (disabled on locked rows), and mount it inside the Participants tab of `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx` (depends on T007, T014)
- [X] T016 [US2] Build `<EditSuggestionsPanel />` in `apps/web/src/components/domain/events/edit-suggestions-panel.tsx` displaying `Pending` / `Approved` / `Rejected` filters, side-by-side **Current → Suggested** field diffs (highlighting blind private fields with a staff-only badge), submitter info, reason note, 1-tap **Approve** (with optional organizer cap-override when needed) and **Reject** (with optional review note) buttons (`≥ 48 px`), and mount it inside a unified **`Pre-Registrations (N)` | `Sheet Edit Suggestions (M)`** toggle in `apps/web/src/components/domain/events/intake-requests-tab.tsx` while tracking `pendingEditsCount` in dedicated state in `apps/web/src/components/domain/events/event-manager.tsx` so the `Requests` tab badge accurately sums `waitingCount + pendingEditsCount` without getting overwritten by `fetchVerificationSummary` (depends on T006, T013)
- [X] T017 [P] [US2] Add complete English and Hindi translations for `<ParticipantSheet />`, `<SuggestEditSheet />`, `<EditSuggestionsPanel />`, and all edit-suggestion error/status states in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

### Verification for User Story 2

- [X] T018 [P] [US2] Create comprehensive backend tests in `apps/api/events/tests/test_participant_sheet_and_feedback.py` covering `GET /participant-sheet/` strict zero-PII isolation for anonymous & regular `MEMBER` callers vs. 17 fields for authorized staff (and cross-festival organizer isolation), `POST /edit-suggestions/` validation, rate limiting, `409 category_locked_for_draw` on locked draws and `LIVE`/`COMPLETED` activities, `GET/approve/reject` `_can_review_intake` RBAC + `override_cap_forbidden` for `MEMBER_MANAGER`, atomic `MemberProfile`/`EventRegistration` updates (name, village, partner, withdraw, category move, blind private fields) with `version` + `field_updated_at` bumps and `HistoryEntry` audit records

**Checkpoint**: User Stories 1 and 2 are fully functional and independently verified — public participant sheet and edit-approval loop work end-to-end.

---

## Phase 5: User Story 3 - Signed-In Member Comments, Critiques & Improvement Notes (Priority: P2)

**Goal**: Provide a publicly readable community feedback board on event and activity pages where only signed-in members can post categorized notes (*Improvement / Idea*, *Question*, *Critique / Issue*, *Appreciation*), edit/delete their own notes (with confirmation), and Organizers/Admins can post badged official replies and hide/restore inappropriate notes.

**Independent Test**: Open an event/activity page while signed out (verify notes are readable with zero private data and posting shows a clear sign-in CTA), sign in as a member, post a Hindi/English improvement note, edit it, reply and moderate as an organizer, and delete a test note as the author via the confirmation dialog.

### Implementation for User Story 3

- [X] T019 [US3] Implement `list_festival_feedback(...)`, `create_feedback_note(...)`, `update_feedback_note(...)`, `delete_feedback_note(...)`, `reply_feedback_note(...)`, and `moderate_feedback_note(...)` in `apps/api/events/services/feedback.py` enforcing `body` length `5..1000`, valid `topic` enum, author-only edit/delete, `can_manage_festival` for reply/moderation, `VISIBLE`-only filtering for non-staff, zero PII serialization (`author_name` + `author_village_unit` only), and `HistoryEntry` audit logging (`event.feedback.replied`, `event.feedback.moderated`) (depends on T002)
- [X] T020 [US3] Add OpenAPI-typed feedback serializers (`EventFeedbackNoteSerializer`, `EventFeedbackListResponseSerializer`, `EventFeedbackCreateSerializer`, `EventFeedbackUpdateSerializer`, `EventFeedbackReplySerializer`, `EventFeedbackModerateSerializer`) in `apps/api/events/serializers_sheet.py`, implement `FestivalFeedbackListCreateView` (`AllowAny` `GET`, `IsAuthenticatedMember` `POST` with `ScopedRateThrottle` scope `feedback_post`), `FeedbackDetailView` (`PATCH`/`DELETE`), `FeedbackReplyView`, and `FeedbackModerateView` in `apps/api/events/views_sheet.py`, and register `festivals/<slug:slug>/feedback/`, `feedback/<uuid:note_id>/`, `feedback/<uuid:note_id>/reply/`, and `feedback/<uuid:note_id>/moderate/` in `apps/api/events/urls.py` (depends on T004, T019)
- [X] T021 [US3] Build `<EventFeedbackSection />` in `apps/web/src/components/domain/events/event-feedback-section.tsx` featuring a plain-language header + `<InfoTip />`, topic filter chips (`All`, `Improvement`, `Question`, `Critique`, `Appreciation`), sign-in call-to-action linking to `/auth/login?next=<encodedPathname>` (matching `LoginPage`'s validated `next` query param) when signed out, 4-topic composer + 1,000-char textarea when signed in, offline reconnect notice, verbatim note cards with badged **Organizer** replies, author **Edit** / **Delete** (with confirmation dialog), and Organizer **Reply** / **Hide-Restore** controls (`≥ 48 px` touch targets, `≥ 16 px` body text), and mount it on `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx` (depends on T005, T006, T020)
- [X] T022 [P] [US3] Add complete English and Hindi translations for `<EventFeedbackSection />` (topic labels, sign-in prompt, InfoTip explanation, organizer reply badge, moderation actions, delete confirmation, and validation messages) in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

### Verification for User Story 3

- [X] T023 [P] [US3] Expand `apps/api/events/tests/test_participant_sheet_and_feedback.py` with tests verifying anonymous `POST /feedback/` returns `401`, signed-in member `POST`/`PATCH`/`DELETE` works for own notes only (`403` on another member's note), public `GET` exposes zero private member fields (`phone`/`email`/`dob`/`district`/`moderation_reason`), `HIDDEN` notes are invisible to public/members while visible to managers with `include_hidden=1`, and organizer reply/moderation enforces `can_manage_festival` + records `HistoryEntry`

**Checkpoint**: User Story 3 is independently functional and verified — community members can leave accountable feedback and organizers can reply and moderate.

---

## Phase 6: User Story 4 - Festival-Wide Master Sheet & Source-of-Truth Lock Indicator (Priority: P2)

**Goal**: Make the entire festival's official Participant Sheet the **first** item in the event mini-site menu (`/events/[slug]/participants`) so unit coordinators and families can verify all entries across every game/cultural activity in one place with Activity, Category, and Village/Unit filters and clear Open/Locked indicators.

**Independent Test**: Open `/events/<slug>`, verify **Participants** is the first tab in the event menu and the source-of-truth banner links directly to `/events/<slug>/participants`, open `/events/<slug>/participants`, filter by a single village/unit across multiple activities, verify Open vs. Locked badges, and submit an edit suggestion directly from the master sheet.

### Implementation for User Story 4

- [X] T024 [US4] Create the festival-wide Master Participants page in `apps/web/src/app/[locale]/events/[slug]/participants/page.tsx` mounting `<ParticipantSheet />` (festival-wide across all activities with Activity, Category, and Village/Unit filters) and `<EventFeedbackSection />` (whole-festival feedback board) (depends on T015, T021)
- [X] T025 [US4] Place **Participants** (`/events/[slug]/participants`) as the **first** tab in `apps/web/src/components/domain/event-site/event-menu.tsx` (ahead of `Games & Lists`, `Winners`, `Info`, with distinct active-route matching so `/events/[slug]/participants` highlights `Participants` and `/events/[slug]` + `/activities/*` highlights `Games & Lists`) and add a clean source-of-truth **Official Participant Sheet & Suggest Edits** banner card at the top of `apps/web/src/app/[locale]/events/[slug]/FestivalHubClient.tsx` linking directly to `/events/[slug]/participants` (depends on T024)
- [X] T026 [P] [US4] Add English and Hindi translations for the festival mini-site `Participants` menu tab and master sheet hub banner in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: All 4 user stories are complete and independently verifiable.

---

## Phase 7: Polish & Cross-Cutting Verification

**Purpose**: Regenerate OpenAPI typed client, run full repository CI/governance/privacy/build gates, and validate all 4 quickstart scenarios end-to-end.

- [X] T027 Regenerate OpenAPI schema and TypeScript API client (`bash scripts/api-schema.sh`) so all Spec 026 endpoints (`getFestivalParticipantSheet`, `submitRegistrationEditSuggestion`, `listFestivalEditSuggestions`, `approveRegistrationEditSuggestion`, `rejectRegistrationEditSuggestion`, `listFestivalFeedbackNotes`, `createFestivalFeedbackNote`, `updateFestivalFeedbackNote`, `deleteFestivalFeedbackNote`, `replyFestivalFeedbackNote`, `moderateFestivalFeedbackNote`) are strongly typed in `packages/api-client/`
- [X] T028 [P] Run static governance and backend quality gates: `bash scripts/check-fixed-names.sh`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run python manage.py makemigrations --check --dry-run`, and `uv run pytest -q` in `apps/api/`
- [X] T029 [P] Run frontend quality gates: `pnpm --filter @moc-community/api-client typecheck`, `pnpm --filter web check:i18n`, `pnpm --filter web test`, `pnpm --filter web lint`, `pnpm --filter web typecheck`, and `pnpm --filter web build`
- [X] T030 Execute end-to-end validation scenarios from `specs/026-public-participant-sheet-feedback/quickstart.md` (applying migration `0026` to local dev DB and confirming Scenarios 1–4 pass cleanly)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: Starts immediately (`T001`).
- **Phase 2 (Foundational)**: Depends on Phase 1; **BLOCKS** Phases 3–6 (`T002`–`T006`).
- **Phase 3 (US1 — Participants-First Activity Page)**, **Phase 4 (US2 — Participant Sheet & Suggest-Edit Flow)**, and **Phase 5 (US3 — Member Feedback Notes)**: Can start immediately after Phase 2; `T015` mounts `<ParticipantSheet />` into the updated `ModuleDetailClient.tsx` from `T007`, and `T021` mounts `<EventFeedbackSection />` there too.
- **Phase 6 (US4 — Festival-Wide Master Sheet)**: Depends on `<ParticipantSheet />` (`T015`) and `<EventFeedbackSection />` (`T021`).
- **Phase 7 (Polish & Verification)**: Depends on Phases 3–6 completion (`T027` → `T028` & `T029` in parallel → `T030`).

### Parallel Opportunities

- **Within Phase 2**: `T004` (`settings/base.py`), `T005` (`info-tip.tsx`), and `T006` (`sheet-api.ts`) run in parallel with `T002`/`T003` (models & migration).
- **Across US1, US2 & US3**: Backend `participant_sheet.py` (`T010`–`T011`) and `feedback.py` (`T019`) touch independent files and can run in parallel with `T007`–`T009` (US1 frontend).
- **Within Phase 7**: `T028` (backend gates) and `T029` (frontend gates) run in parallel right after `T027` (OpenAPI regeneration).

### Parallel Example: Foundational & Early User Stories

```text
Parallel batch 1 (Phase 2):
- T002 + T003: apps/api/events/models.py + migration 0026
- T004: apps/api/config/settings/base.py (throttle scopes)
- T005: apps/web/src/components/ui/info-tip.tsx
- T006: apps/web/src/lib/events/sheet-api.ts

Parallel batch 2 (US1 + US2 backend + US3 backend):
- T007 + T009: ModuleDetailClient Participants-first + activity-tabs tests
- T010 + T011: apps/api/events/services/participant_sheet.py
- T019: apps/api/events/services/feedback.py
```

---

## Implementation Strategy

### MVP First (User Story 1 + User Story 2)
1. Complete Phase 1–2 (models, migration `0026`, throttles, `<InfoTip />`, `sheet-api.ts`).
2. Complete Phase 3 (`US1`: Participants first & default + plain-language banners & InfoTips) and Phase 4 (`US2`: mobile Card/Sheet Participant Sheet + Suggest Edit drawer + Organizer Requests approval inbox).
3. Validate independently before adding Member Feedback and Festival Master Sheet.

### Full Delivery (Incremental Waves)
- **Wave 1 (Foundational + US1 + US2)**: `T001`–`T018` — delivers Participants-first activity pages, privacy-safe mobile Card/Sheet Participant Sheet, direct row Suggest Edit, and unified Organizer approval inbox.
- **Wave 2 (US3 + US4 + Polish)**: `T019`–`T030` — delivers signed-in Member Comments/Critiques/Improvement Notes with organizer replies & moderation, Festival-wide Master Participant Sheet first in the event menu, OpenAPI client regeneration, and full CI + quickstart validation.

---

## Phase 8: Convergence

**Purpose**: Resolve real gaps uncovered by independent read-only frontend (`conv-frontend`) and backend (`conv-backend`) convergence audits against `spec.md`, `plan.md`, `data-model.md`, `contracts/api-and-ui.md`, and `.specify/memory/constitution.md`.

- [X] T031 CRITICAL [US1] Render the **Participants** tab first (default pre-lock/pre-performance) with `<ParticipantSheet />` and source-of-truth banner on cultural/stage activities in `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx` (`isCulturalModule` branch currently bypasses them), keeping Lineup/Order and Winners tabs alongside it per FR-001, FR-004, FR-008, US1, Contract §4.2 (contradicts)
- [X] T032 CRITICAL [US2] Align Edit Suggestions staff response and UI fields (`activity_name`/`activity_name_hi` vs `module_name`, plus `player_name` and `submitted_by_member_name`) across `apps/api/events/serializers_sheet.py`, `apps/web/src/components/domain/events/edit-suggestions-panel.tsx`, and `apps/web/src/lib/events/sheet-api.ts` per Contract §2.2, Constitution VI, T016, T027 (contradicts)
- [X] T033 CRITICAL [US2] Export all Spec 026 generated OpenAPI schema types from `packages/api-client/src/index.ts` and refactor `apps/web/src/lib/events/sheet-api.ts` to consume generated `components["schemas"][...]` types (fixing drifted `member_id: string | null`, `module_name`/`module_name_hi`/`replied_by_name: string`, `date_of_birth: string`, and `moderation_reason?: string`) per Constitution VI, T006, T027 (contradicts)
- [X] T034 [P] Upgrade `SheetContent` close button in `apps/web/src/components/ui/sheet.tsx` from `h-11 w-11` (`44 px`) to `min-h-12 min-w-12` (`48 px`) and lift `text-xs`/`text-sm` content text on `apps/web/src/components/domain/events/participant-sheet.tsx`, `apps/web/src/components/domain/events/edit-suggestions-panel.tsx`, and `apps/web/src/components/domain/events/event-feedback-section.tsx` to `text-base` (`16 px`) where body text per Constitution V, FR-007 (partial)
- [X] T035 [P] [US3] Add `navigator.onLine` offline checks, `catch` blocks, and bilingual error state handling to `handleConfirmDelete`, `handleSaveReply`, `handleModerate`, and `handleSaveEdit` in `apps/web/src/components/domain/events/event-feedback-section.tsx` per spec.md Edge Cases (offline), T021 (partial)
- [X] T036 [US2] Pass `showActivityFilter={false} showCategoryFilter={false}` when mounting `<ParticipantSheet />` on `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx` and reset `selectedActivity`/`selectedCategory` in `apps/web/src/components/domain/events/participant-sheet.tsx` when `moduleSlug`/`categoryId` props change per FR-004, T015 (partial)
- [X] T037 [P] [US2] Reject member-field edit suggestions on guest-only Doubles/Team rows (`_resolve_target_member` returns `None`) or deleted `target_member` instead of silently skipping the update and marking `APPROVED` in `apps/api/events/services/participant_sheet.py` (or explicitly support updating `TeamMember.guest_name`) per T011, data-model.md §1.1, Contract §2.3 (partial)
- [X] T038 [US1] Deduplicate the stacked open/locked source-of-truth banners (and divergent `/register` vs `/register?mode=add_events` links) between `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx` and `apps/web/src/components/domain/events/participant-sheet.tsx` so only one clear banner renders on the Participants tab per Constitution V, US1, FR-002 (partial)
- [X] T039 [US2] Persist fetched public-safe participant sheet rows into `localDb` inside `apps/web/src/components/domain/events/participant-sheet.tsx` (never storing `staff_fields` for non-staff), align `loadPublicOfflineSheet` `play_format`/`partner_team` projection with backend (do not drop member index 0), and fall back to offline cache on network or non-OK errors per Constitution I, spec.md Edge Cases (offline read), T015 (missing)
- [X] T040 [US2] Handle `member_id: null` guest members in `apps/web/src/components/domain/events/suggest-edit-sheet.tsx` selector (unique keys, avoid `target_member_required` failures), blank `partnerName` prefill when `needs_partner` is true instead of literal `"Looking for a partner"`, prevent empty-string `village_unit` diffs from becoming `400 empty_suggestion`, and add EN/HI error mappings for `invalid_phone`, `invalid_submitter_phone`, `invalid_date_of_birth`, `target_member_required`, `entry_limit_exceeded`, `category_full`, `already_reviewed`, and `override_cap_forbidden` per FR-010, Contract §2.1 (partial)
- [X] T041 [P] Translate hardcoded English `"Yes"`/`"No"` boolean diffs in `apps/web/src/components/domain/events/edit-suggestions-panel.tsx` and backend English `status_label` in `apps/web/src/components/domain/events/participant-sheet.tsx` via EN/HI i18n, display `moderation_reason` to managers viewing hidden notes in `apps/web/src/components/domain/events/event-feedback-section.tsx`, and verify Hindi post-login redirect preserves the `/hi` prefix on `/auth/login?next=...` per SC-007, FR-007 (partial)
- [X] T042 [US2] Guard `approve_edit_suggestion` in `apps/api/events/services/participant_sheet.py` so registrations that became `WITHDRAWN`/inactive between submit and approve return `409` instead of moving/mutating, and refresh/update `team.name` (or derive Doubles display label) when approving `full_name` on a paired Doubles/Team row so the `Player Name` column reflects the new spelling per T011, US2/AS5, FR-013 (partial)
- [X] T043 [P] Add `father_or_spouse_name`, `district`, and `gender` to `PRIVATE_FIELDS` in `apps/api/core/history.py` so `HistoryEntry.changes` masks all non-public member fields consistently, and fix unsorted imports (`I001`) in `apps/api/events/migrations/0026_registration_edit_suggestions_and_feedback.py` per Constitution II, T018, T028 (partial)
- [X] T044 Align anonymous status-code contract documentation (`403` under DRF `SessionAuthentication` vs `401`) between `specs/026-public-participant-sheet-feedback/contracts/api-and-ui.md` §3.2 and `T023`, and fix minor backend edge cases: set `needs_partner=True` when approving `partner_name` on solo `DOUBLES`, prefetch `team.members` in `list_festival_edit_suggestions`, skip bumping `reg.version` on `reason_note`-only edits, and skip setting `edited_at` on empty `{}` PATCH in `apps/api/events/services/feedback.py` per Contract §3.2, data-model.md §1.1, T023 (partial)
- [X] T045 Add minor UI/a11y polish and missing backend tests: draft-event heading/back link in `apps/web/src/app/[locale]/events/[slug]/participants/page.tsx`, initial focus/Tab trap and dedicated close `aria-label` in `apps/web/src/components/ui/info-tip.tsx`, consistent `pendingEditsCount` refresh/caching in `apps/web/src/components/domain/events/event-manager.tsx` and `apps/web/src/components/domain/events/intake-requests-tab.tsx`, and tests in `apps/api/events/tests/test_participant_sheet_and_feedback.py` covering `COMPLETED` lock, `WITHDRAWN` reg `404` & approve conflict, cross-festival IDs, guest-only team row, `approx_age=0` & DOB `<1 yr`, invalid `gender`, `approx_age` approval + version bump, feedback `?module=`/`?topic=` filtering/invalid `?topic=`/`body > 1000`/clear reply/restore, `SCORER` denials, and `HistoryEntry` masking for `father_or_spouse_name`/`district` per T005, T016, T018, T023, T024, spec.md Edge Cases (partial)

---

## Phase 9: Convergence

**Purpose**: Three remaining Low-severity polish/doc items found in Convergence Pass 2 (0 Critical, 0 High, 0 Medium remaining; all 20 Pass 1 findings verified closed).

- [X] T046 [P] [US2] Guard `cleanPartner` in `apps/web/src/components/domain/events/suggest-edit-sheet.tsx` (`if (cleanPartner && cleanPartner !== baselinePartner)`) so clearing a prefilled partner/team name does not send an ignored empty string triggering `400 empty_suggestion` per FR-010 (partial)
- [X] T047 [P] Pass translated EN/HI `closeLabel` to `<InfoTip />` and `<SheetContent />` close buttons (`apps/web/src/components/ui/info-tip.tsx`, `apps/web/src/components/ui/sheet.tsx`, and Spec 026 callers) so Hindi screen readers do not announce English `"Close"` per Constitution V (partial)
- [X] T048 [P] Sync `specs/026-public-participant-sheet-feedback/contracts/api-and-ui.md` §2.1/§2.3 prose with Phase 8 behavior (`400 member_not_editable`, `409 target_member_missing`, `409 registration_not_active`, auto-derived `team.name` refresh, `needs_partner=True` flip on solo `DOUBLES`, and conditional `reg.version` bump) per Contract §2.1/§2.3 (partial)

## Phase 10: Convergence

- [X] T049 CRITICAL: Raise the field labels (`dt`) and small headings from 14 px (`text-sm`) to at least 16 px in the cards and expanded rows of `apps/web/src/components/domain/events/participant-sheet.tsx`, checked at 360 px in English and Hindi per FR-007, Constitution V (contradicts)
- [X] T050 Show the game or activity name beside each group in the category list of `apps/web/src/components/domain/events/suggest-edit-sheet.tsx` and `apps/web/src/components/domain/events/admin-direct-edit-sheet.tsx` (for example grouped by game), because the list spans every game with the same entry type and groups in different games can share a name; use the bilingual names and add a test for the label helper per FR-010 (partial)

## Phase 11: Convergence

- [X] T051 Stop `apps/web/src/components/domain/events/event-feedback-section.tsx` showing the server's raw error code (the API sends `detail` equal to `code`) or DRF's English sign-in text: give every feedback code (`body_too_short`, `body_too_long`, `invalid_topic`, `invalid_status`, `forbidden`, `member_required`, `module_not_found`, `reply_too_long`, `reason_too_long`) and an expired sign-in (401/403) a plain English and Hindi message in the loading, posting, editing, deleting, replying and moderating paths, falling back to the existing translated general messages and never to `res.error`, with matching keys in `apps/web/messages/en.json` and `apps/web/messages/hi.json` per FR-007, SC-007, Constitution V (partial)
