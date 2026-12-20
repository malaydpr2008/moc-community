---

description: "Actionable, dependency-ordered tasks for Spec 023: Event Pre-Registration, Identity Fields, and Review Inbox"
---

# Tasks: Event Pre-Registration, Identity Fields, and Review Inbox

**Input**: Design documents from `/specs/023-event-pre-registration/`  
**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/api-and-ui.md](contracts/api-and-ui.md), [quickstart.md](quickstart.md)

**Tests**: Included per Constitution Quality Gates and `SC-005` / `SC-006` (privacy zero-leak guarantees, smart `AUTO_ADDED` vs `WAITING` routing, side-by-side merge, double-approval guard, offline-first sync, Excel import warnings, and no-hardcoded-names checks).

**Organization**: Grouped by User Story (`US1`–`US6`) so each story is independently testable and ships cleanly in vertical slices.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`–`[US6]`) for user story phases only
- Exact repository file paths are included in every task description

---

## Phase 1: Setup (Governance & Shared Configuration)

**Purpose**: Record the approved Constitution II minor amendment (`Q3: A`), configure DRF scoped rate limiting backed by existing Redis cache, add OpenAPI enum overrides, and protect `approx_age` in change history.

- [X] T001 Amend `.specify/memory/constitution.md` Principle II (`2.1.0` → `2.2.0`) to record `village_unit` as explicitly permitted public locality context alongside display name, photo, and age-group context on published event pages, while keeping `phone`, `email`, `address`, `date_of_birth`, `approx_age`, `father_or_spouse_name`, and `district` strictly non-public
- [X] T002 [P] Add `DEFAULT_THROTTLE_RATES` (`intake_submit: "15/min"`, `intake_duplicate_check: "20/min"`, `intake_status: "30/min"`), env-configurable `NUM_PROXIES` (`int(os.environ.get("DJANGO_NUM_PROXIES", "1"))` so DRF reads real client IPs behind `infra/docker/Caddyfile.prod` host proxy + Caddy), and `SPECTACULAR_SETTINGS["ENUM_NAME_OVERRIDES"]` entries (`RegistrationRequestTypeEnum`, `RegistrationRequestStatusEnum`, `IntakePartnerModeEnum`) in `apps/api/config/settings/base.py`
- [X] T003 [P] Add `"approx_age"` to `PRIVATE_FIELDS` in `apps/api/core/history.py` so approximate age edits are recorded as `"changed"` without leaking values

---

## Phase 2: Foundational (Blocking Schema & Core Domain Rules)

**Purpose**: Database migrations, eligibility fallback, guest-merge preservation, draw exclusion of unpaired doubles entries, and Dexie `version(5)` local schema that all user stories depend on.

**⚠️ CRITICAL**: Complete this phase before starting User Story phases.

- [X] T004 Add optional identity fields to `MemberProfile` (`father_or_spouse_name` `CharField(max_length=150, blank=True, default="")`, `village_unit` `CharField(max_length=120, blank=True, default="")`, `district` `CharField(max_length=120, blank=True, default="")`, `approx_age` `PositiveSmallIntegerField(null=True, blank=True)` with `CheckConstraint` `approx_age IS NULL OR (approx_age >= 1 AND approx_age <= 120)`) in `apps/api/accounts/models.py` and generate migration `apps/api/accounts/migrations/0006_identity_fields.py`
- [X] T005 Add `Festival.public_intake_open` (`BooleanField(default=False)`), `EventRegistration.needs_partner` (`BooleanField(default=False)`), `EventRegistration.requested_partner_name` (`CharField(max_length=150, blank=True, default="")`, `CheckConstraint` `Q(needs_partner=False) | Q(member__isnull=False)`, partial index `(category, needs_partner)` where `needs_partner=True`), and new `RegistrationRequest` model (UUIDv4 PK, `festival` FK CASCADE `related_name="registration_requests"`, unique `reference_code` max 12, `request_type` in `NEW`/`ADD_EVENTS`/`CORRECTION`, `status` in `WAITING`/`AUTO_ADDED`/`APPROVED`/`MERGED`/`REJECTED`/`UNDONE`, `full_name` max 150, `father_or_spouse_name` max 150 blank, `gender` max 24 blank, `date_of_birth` nullable, `approx_age` nullable with `1..120` `CheckConstraint`, `village_unit` max 120 blank, `district` max 120 blank, `phone` max 20 blank, `phone_raw` max 40 blank, `is_on_behalf` default `False`, `submitted_by_name` max 150 blank, `submitted_by_phone` max 20 blank, `submitted_by_phone_raw` max 40 blank, `items` JSONField list, `correction_note` max 1000 blank, `warnings` JSONField list, `matched_member` FK SET_NULL nullable, `created_registration_ids` JSONField list, `idempotency_key` max 64 blank, `reviewed_by` FK SET_NULL nullable, `reviewed_at` nullable, `review_note` max 300 blank, `version` default 1, `field_updated_at` JSONField dict, index `(festival, status, -created_at)`, and partial `UniqueConstraint` `(festival, idempotency_key)` where `idempotency_key != ""` named `unique_intake_idempotency_per_festival`) in `apps/api/events/models.py`, register in `apps/api/events/admin.py`, and generate migration `apps/api/events/migrations/0021_pre_registration.py`
- [X] T006 [P] Add `effective_age(member, day)` (returning `age_on(member.date_of_birth, day)` when `date_of_birth` is set, else `member.approx_age`) and update `fits()` and `_old_band()` to use it in `apps/api/events/services/eligibility.py`
- [X] T007 [P] Update `merge_guest_into_profile()` in `apps/api/accounts/services/guests.py` to copy `father_or_spouse_name`, `village_unit`, `district`, and `approx_age` into empty target fields when a guest card is claimed or merged
- [X] T008 [P] Exclude `needs_partner=True` entries from `active_entries()` / bracket slot placement and add `unpaired_count(category)` helper in `apps/api/events/services/draws.py` and `apps/api/events/services/brackets.py`
- [X] T009 [P] Upgrade `CommunityLocalDB` to `version(5)` in `apps/web/src/lib/offline/db.ts`, adding `registration_requests: "id, festival_id, status, request_type, reference_code, updated_at"` table, `LocalRegistrationRequestRecord` interface, `public_intake_open?: boolean` on `LocalFestivalRecord`, `needs_partner?: boolean` / `village_unit?: string` / `requested_partner_name?: string` on `LocalRegistrationRecord`, and `father_or_spouse_name?: string` / `village_unit?: string` / `district?: string` / `approx_age?: number | null` on `LocalMemberRecord`

**Checkpoint**: Database schema migrated, eligibility fallback, guest merge, unpaired bracket exclusion, and Dexie v5 ready — User Story phases can now begin.

---

## Phase 3: User Story 1 - Submit a Multi-Event Registration Without Signing In (Priority: P1) 🎯 MVP

**Goal**: Signed-out parents, relatives, and community members open `/events/[slug]/register`, submit a single multi-event registration (with on-behalf submitter contact, DOB validation, eligibility filtering, *Looking for a partner* option, duplicate pre-check, honeypot + throttling + idempotency), get a `REG-XXXXXX` confirmation receipt + WhatsApp share action, with clean non-duplicate `NEW` submissions auto-added (`AUTO_ADDED`) and duplicates/warnings routed to `WAITING`.

**Independent Test**: On a `375 px` phone while signed out, submit a clean brand-new child entry (on-behalf phone distinct from participant phone, valid DOB, `village_unit`, 2 eligible activities including 1 `DOUBLES` marked `LOOKING`) → verify receipt shows `REG-XXXXXX` + `AUTO_ADDED`, public list shows display name + `village_unit` + *Looking for a partner* badge with zero private fields, and a second request with duplicate name+`village_unit` or missing DOB for an age-restricted list lands in `WAITING` without modifying public lists.

### Backend for User Story 1

- [X] T010 [US1] Implement `generate_reference_code()` (`REG-` + 6 chars from `CLAIM_ALPHABET`), `find_member_matches()` (reusing `member_import._key()` NFC/lowercase/whitespace normalizer across `full_name` + `father_or_spouse_name`/`village_unit`/`phone`), `evaluate_intake()` (checking request type, valid/open/unlocked categories, duplicates, phone format via `normalize_phone`, DOB/approx_age/gender eligibility, non-empty `partner_name` when `partner_mode == "NAMED"` returning `partner_name_required`, partner phone validity, and existing partner matches), and `submit_intake()` (honeypot silent no-op, `(festival, idempotency_key)` 24h replay catching `IntegrityError` for concurrent double-tap races, atomic `AUTO_ADDED` creation — creating `Team` + `TeamMember(guest_name=partner_name)` for `NAMED` doubles while keeping `partner_phone` strictly inside `RegistrationRequest.items` — storing `created_registration_ids` + `HistoryEntry("intake.auto_added")`, or `WAITING` save) in `apps/api/events/services/intake.py`
- [X] T011 [US1] Add intake serializers (`IntakeOptionsSerializer`, `IntakeDuplicateCheckSerializer`, `IntakeSubmitItemSerializer`, `IntakeSubmitSerializer` rejecting impossible calendar `date_of_birth` and future dates with `invalid_date_of_birth` and `approx_age` outside `1..120` with `invalid_approx_age`, and `IntakeReceiptSerializer` strictly omitting phone/email/address/DOB/`approx_age`/`father_or_spouse_name`/`district`) and expose `public_intake_open` on `FestivalListSerializer` / `FestivalDetailSerializer` in `apps/api/events/serializers.py`
- [X] T012 [US1] Implement public views `IntakeOptionsView` (`GET /api/v1/festivals/{slug}/intake/options/`), `IntakeDuplicateCheckView` (`POST /api/v1/festivals/{slug}/intake/check-duplicate/`, `AllowAny`, throttle `intake_duplicate_check`, requires `full_name` min 3 chars, returns `{possible_match: bool}` only), and `IntakeSubmitView` (`POST /api/v1/festivals/{slug}/intake/`, `AllowAny`, throttle `intake_submit`, enforces `public_intake_open` returning `403 intake_closed`) in `apps/api/events/views_intake.py` and register routes in `apps/api/events/urls.py`
- [X] T013 [P] [US1] Write API tests for US1 (with `cache.clear()` fixture before each test so `LocMemCache` throttles stay isolated) covering clean `AUTO_ADDED` (on-behalf submitter contact, `LOOKING` doubles, `NAMED` doubles keeping `partner_phone` out of `Team`/public views, cultural `performance_title`), `WAITING` routing (duplicate, missing DOB on age-restricted list, age/gender mismatch, invalid/incomplete phone, locked bracket), `NAMED` with empty `partner_name` `400`, impossible DOB `400`, closed intake `403`, honeypot silent drop, `idempotency_key` replay (including concurrent race), throttle enforcement (`429`), duplicate pre-check returning boolean only, and zero private fields in receipt/options in `apps/api/events/tests/test_pre_registration.py`

### Frontend for User Story 1

- [X] T014 [US1] Regenerate typed OpenAPI client (`just api-schema`) updating `packages/api-client/src/schema.d.ts` and create typed helpers `fetchIntakeOptions`, `checkIntakeDuplicate`, and `submitIntake` in `apps/web/src/lib/events/intake-api.ts`
- [X] T015 [P] [US1] Implement pure client helpers (`validateDobInput`, `computeAgeOn`, `checkCategoryEligibility`, `buildReceiptShareText`) in `apps/web/src/lib/events/intake.ts` with Vitest unit tests (including `31-09-2000` rejection and age-tier boundaries) in `apps/web/src/lib/events/intake.test.ts`
- [X] T016 [US1] Build mobile-first public registration form page (`/events/[slug]/register`) with no-login access, on-behalf toggle (separate submitter name/phone), `full_name`/`father_or_spouse_name`/`gender`/`date_of_birth` or `approx_age`/`village_unit`/`district`/`phone`, hidden `website` honeypot, multi-event picker (disabling age/gender-mismatched lists when DOB/age **is** provided, while leaving age-restricted lists selectable with a *Needs age check* warning that routes to `WAITING` when DOB/age is missing), `NONE`/`NAMED` (requiring non-empty `partner_name`)/`LOOKING` doubles partner selector, cultural `performance_title` input, duplicate pre-check warning dialog, `idempotency_key` persistence, confirmation receipt showing `REG-XXXXXX` + status (`Added to the event list` vs `Waiting for organizer review`) + WhatsApp share button, and ≥ 48 px touch targets / ≥ 16 px text in `apps/web/src/app/[locale]/events/[slug]/register/page.tsx`
- [X] T017 [P] [US1] Add `public_intake_open` toggle and copyable `/events/[slug]/register` share link to `apps/web/src/components/domain/events/entry-settings.tsx` and render a **Register / Add Event / Fix Details** button when `festival.public_intake_open` is true in `apps/web/src/app/[locale]/events/[slug]/FestivalHubClient.tsx`
- [X] T018 [P] [US1] Add plain-word English and Hindi strings (no technical jargon, no hardcoded game/samaj names) for public intake form, validation errors, duplicate warning, receipt, and `EntrySettings` toggle in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: User Story 1 (MVP) is complete and independently verifiable — one shareable registration link replaces WhatsApp chat entries with smart `AUTO_ADDED` vs `WAITING` routing.

---

## Phase 4: User Story 2 - Review, Deduplicate, and Merge Submissions in One Inbox (Priority: P1)

**Goal**: Authorized staff (`ADMIN`, scoped `ORGANIZER`, `MEMBER_MANAGER`) triage `WAITING` and `AUTO_ADDED` requests inside Workspace → Event → **Requests** with candidate matches, data warnings, side-by-side field-choice merge, **Undo** for auto-added entries, locked-bracket guards, `409 already_reviewed` double-approval prevention, `HistoryEntry` audit trail, and offline-first sync via `RegistrationRequestSyncHandler`.

**Independent Test**: In Workspace → Requests, approve one 3-activity `WAITING` request as new, merge a duplicate with a conflicting phone number via explicit side-by-side selection, verify a second helper acting on a stale card hits `409 already_reviewed`, verify a scoped `SCORER` gets `403`, and verify offline approve/reject syncs cleanly on reconnect.

### Backend & Sync for User Story 2

- [X] T019 [US2] Implement atomic staff review services in `apps/api/events/services/intake.py` using `select_for_update()` on `RegistrationRequest` + `base_version` check (`409 already_reviewed` returning `{reviewed_by_name, reviewed_at, current_status}`): `approve_request()` (creates guest `MemberProfile` + selected `EventRegistration` rows, respects locked-bracket guard), `merge_request()` (explicit `field_choices` `"existing"|"incoming"` — never silent overwrites; handles `WAITING` and `AUTO_ADDED` including reassigning `created_registration_ids` and retiring auto-created guest), `apply_correction()` (updates selected fields, adds missing categories, removes requested registrations with `draws.remove_registration()` locked-bracket guard), `reject_request()`, and `undo_auto_added()` (removes `created_registration_ids` unless locked, soft-deletes unused auto-created guest), recording `HistoryEntry` for every action
- [X] T020 [US2] Add `RegistrationRequestStaffSerializer` (including `phone_raw`, `submitted_by_*`, `partner_phone`, `warnings`, `candidate_matches` with `match_reasons`, `matched_member_summary`), action input serializers (`ApproveRequestSerializer`, `MergeRequestSerializer`, `ApplyCorrectionSerializer`, `RejectUndoSerializer`), and staff views (`GET /api/v1/festivals/{slug}/requests/`, `POST /api/v1/requests/{request_id}/approve/`, `merge/`, `apply-correction/`, `reject/`, `undo/`) gated strictly to `can_manage_festival(profile, festival.id) or member_is_member_staff(profile)` in `apps/api/events/serializers.py` and `apps/api/events/views_intake.py`, and wire routes in `apps/api/events/urls.py`
- [X] T021 [US2] Implement `RegistrationRequestSyncHandler` (`entity_type = "RegistrationRequest"`, dispatching `approve`/`merge`/`apply_correction`/`reject`/`undo` with scoped RBAC and conflict handling on stale `base_version`; depends on `T019`) in `apps/api/events/services/sync_handlers.py`, register it in `apps/api/sync_engine/handlers.py`, extend `build_pull_delta()` in `apps/api/sync_engine/services.py` to pull `registration_requests` strictly for authorized staff (never public/members/scorers/judges), and extend `SyncPullResponseSerializer` in `apps/api/sync_engine/serializers.py`
- [X] T022 [P] [US2] Extend `apps/api/events/tests/test_pre_registration.py` with tests for approve, side-by-side merge (both `WAITING` and `AUTO_ADDED`), apply-correction locked-bracket `409`, reject, undo (clean + locked `409`), concurrent double-approval `409 already_reviewed`, RBAC (`403` for `MEMBER`/`SCORER`/`JUDGE`/`EDITOR`/`TEAM_MANAGER`), `HistoryEntry` private masking (`"changed"`), and `RegistrationRequest` offline sync push/pull isolation

### Frontend for User Story 2

- [X] T023 [US2] Regenerate typed OpenAPI client (`just api-schema`), add `fetchFestivalRequests`, `approveRequest`, `mergeRequest`, `applyCorrectionRequest`, `rejectRequest`, and `undoAutoAddedRequest` in `apps/web/src/lib/events/intake-api.ts`, and update `apps/web/src/lib/offline/sync-client.ts` to delta-pull `registration_requests` into Dexie and add `enqueueRequestAction()` for offline review actions (leaving server-created `matched_member_id`/`created_registration_ids` untouched until sync confirms, never fabricating fake local `EventRegistration` UUIDs)
- [X] T024 [US2] Build `IntakeRequestsTab` component (filter pills for `Waiting`, `Auto-added`, `Approved`, `Merged`, `Rejected`, `Undone` + request-type filter + search; warning chips; candidate match cards; one-tap **Approve as new**, **Merge into existing** with side-by-side diff on desktop `≥ 1024 px` and stacked choice cards on mobile requiring explicit `Existing`/`Incoming` selection on conflicts, **Apply correction**, **Undo** with confirm, and **Reject** with optional note; offline outbox fallback via `enqueueRequestAction()` showing a clear **Sync pending** badge until reconnect syncs) in `apps/web/src/components/domain/events/intake-requests-tab.tsx`
- [X] T025 [US2] Add `requests` tab (with pending `Waiting` count badge) to `EventManager` (`?tab=details|lists|requests|brackets|winners`) in `apps/web/src/components/domain/events/event-manager.tsx`
- [X] T026 [P] [US2] Add plain-word English and Hindi strings for `Requests` tab, status labels, warning chips, side-by-side merge picker, undo/reject confirms, and `already_reviewed` conflicts in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: User Stories 1 and 2 together deliver full no-login intake + safe offline-capable staff triage and merging.

---

## Phase 5: User Story 3 - Self-Service “Missing Name / Fix Details / Add Event” Flow (Priority: P1)

**Goal**: Visitors inspect the public participant list, tap **Add Event / Fix Details / Report Missing Name**, submit a blind `ADD_EVENTS` or `CORRECTION` request into `WAITING` (never modifying live lists before review), and track status strictly via their `REG-XXXXXX` reference code with zero public phone/email lookup.

**Independent Test**: While signed out on `/events/<slug>`, confirm no phone/email lookup input exists, submit a `CORRECTION` updating a phone number and adding 1 missing activity, verify the live list stays unchanged, open `/events/<slug>/register/status` with the `REG-XXXXXX` code and verify only non-private status/labels show, then approve in Workspace and verify the public list updates.

- [X] T027 [US3] Add `IntakeStatusView` (`GET /api/v1/festivals/{slug}/intake/status/{reference_code}/`, `AllowAny`, throttle `intake_status`, returning `IntakeReceiptSerializer` plus `review_note` only when `status == "REJECTED"` and `updated_at`, `404` when missing) in `apps/api/events/views_intake.py` and register route in `apps/api/events/urls.py`
- [X] T028 [P] [US3] Extend `apps/api/events/tests/test_pre_registration.py` with tests verifying `status/{code}` omits phone/`phone_raw`/email/address/DOB/`approx_age`/`father_or_spouse_name`/`district`/`submitted_by_*`/`partner_phone`, shows `review_note` only on `REJECTED`, returns `404` across different event slugs, and verifies `ADD_EVENTS`/`CORRECTION` always land in `WAITING`
- [X] T029 [US3] Regenerate typed OpenAPI client (`just api-schema`), add `fetchIntakeStatus` in `apps/web/src/lib/events/intake-api.ts`, and build reference-code-only status checker page in `apps/web/src/app/[locale]/events/[slug]/register/status/page.tsx` (with link from `/events/[slug]/register` receipt and empty/not-found states)
- [X] T030 [US3] Support `?mode=new|add_events|correction` pre-selection on `apps/web/src/app/[locale]/events/[slug]/register/page.tsx` and add **Add Event / Fix Details** action links above the Participants List in `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx` and on `apps/web/src/app/[locale]/events/[slug]/FestivalHubClient.tsx`
- [X] T031 [P] [US3] Add English and Hindi strings for blind correction mode, status lookup page, and `Add Event / Fix Details` links in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: All three P1 stories (`US1`–`US3`) work end-to-end with zero private lookups.

---

## Phase 6: User Story 4 - Essential Identity Fields & Upgraded Bulk Import Sheet (Priority: P2)

**Goal**: Staff add/edit/search `father_or_spouse_name`, `village_unit`, `district`, and `approx_age` on participant records (preserving `Q3: A` privacy across serializers), and upgrade the Excel/CSV bulk import with those columns, `ignored_sensitive` Aadhaar skipping, `phone_conflict` and `possible_duplicate` warnings, and *Looking for partner* doubles import support.

**Independent Test**: Download the event Excel sample sheet, upload rows containing Hindi/English names, `father_or_spouse_name`, `village_unit`, `district`, `approx_age`, one impossible date (`31-09-2000`), one conflicting phone matching an existing name+village, one *Looking for partner* doubles entry, and an extra `Aadhaar` column → preview flags exact issues/warnings, ignores `Aadhaar`, and saves valid rows with all new fields preserved.

### Backend for User Story 4

- [X] T032 [P] [US4] Update `SelfMemberProfileSerializer`, `DirectoryMemberSerializer` (`village_unit`, `father_or_spouse_name`, `district`; never `approx_age`), `AdminMemberProfileSerializer` (all four fields), `MemberMatchSerializer` (`father_or_spouse_name`, `village_unit`, `district`), `ScorerGuestSerializer` (verify it continues omitting `father_or_spouse_name`, `district`, and `approx_age`), `ImportWarningSerializer` (new), `ImportColumnsSerializer` (add `ignored_sensitive`), `ImportRowSerializer` (add `warnings`, `father_or_spouse_name`, `village_unit`, `district`), `ImportEntrySerializer` (add `"looking_for_partner"` status choice), and validate `approx_age` (`1..120`) in `apps/api/accounts/serializers.py`; extend `AdminMemberListView.get()` `?q=` search to include `village_unit__icontains` and `district__icontains` in `apps/api/accounts/views.py`; and update `PROFILE_SYNC_FIELDS`, `GUEST_CREATE_FIELDS`, `snapshot()`, and `validate_fields()` in `apps/api/sync_engine/handlers.py`
- [X] T033 [US4] Upgrade `apps/api/accounts/services/member_import.py`: add `father_or_spouse_name`, `village_unit`, `district`, `approx_age`, and `partner` columns (EN + HI aliases); reuse `_key()` normalizer consistently across matching; detect and list sensitive government-ID columns (`aadhaar`, `aadhar`, `uid`, `आधार`, `pan`, `passport`) under `columns.ignored_sensitive` without storing; validate `approx_age` (`1..120`) while keeping strict impossible-date rejection (`31-09-2000`); add row warnings `phone_conflict` (matching `full_name` + `village_unit` or `father_or_spouse_name` with differing phone — **never** auto-overwriting stored phone during `save()`) and `possible_duplicate` (matching `full_name`); support *Looking for partner* doubles entries (`needs_partner=True`) in `Entries` / `Partner`; and switch `sample_workbook()` column widths to `openpyxl.utils.get_column_letter()`
- [X] T034 [P] [US4] Write tests covering new identity field visibility per serializer (public vs directory vs staff vs self), `approx_age` bounds & `eligibility.effective_age`, guest merge preserving all 4 fields, and Excel import (new columns, EN/HI headers, `31-09-2000` rejected, `phone_conflict`, `possible_duplicate`, `Aadhaar` ignored in `ignored_sensitive`, and *Looking for partner* doubles import) in `apps/api/accounts/tests/test_identity_and_import.py`

### Frontend for User Story 4

- [X] T035 [US4] Regenerate typed OpenAPI client (`just api-schema`) and add `father_or_spouse_name`, `village_unit`, `district`, and `approx_age` inputs/display to `apps/web/src/app/[locale]/work/members/page.tsx`, `apps/web/src/app/[locale]/work/members/new/page.tsx`, and `apps/web/src/app/[locale]/work/members/[id]/page.tsx`
- [X] T036 [US4] Update `apps/web/src/app/[locale]/work/members/import/page.tsx` to display `ignored_sensitive` banner (confirming government ID columns are skipped and never stored), `phone_conflict` warning chips, `possible_duplicate` warning chips with `father_or_spouse_name` / `village_unit` context, and *Looking for partner* doubles entry previews
- [X] T037 [P] [US4] Add English and Hindi strings for identity fields, `approx_age` error, `ignored_sensitive`, `phone_conflict`, `possible_duplicate`, and *Looking for partner* import preview labels in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: Owner can now clean and import `D:\Bhattmewara_event` registers directly with zero Aadhaar storage and full identity disambiguation.

---

## Phase 7: User Story 5 - “Looking for a Partner” Pool & One-Tap Pairing for Doubles (Priority: P2)

**Goal**: Explicit `needs_partner` unpaired entries appear in a **Looking for a partner** strip inside Workspace **Lists**, staff pair two unpaired entries in one tap (`POST /categories/{id}/pairs/combine/`), bracket generation warns about remaining unpaired entries, and public category lists display `village_unit` alongside names plus a *Looking for a partner* badge.

**Independent Test**: Add 2 unpaired entries in a `DOUBLES` category, confirm both show *Looking for a partner* publicly (with `village_unit` and zero private details), tap **Build bracket from list** and confirm the unpaired warning appears, then select both in **Lists** and tap **Pair these two** → verify 1 combined pair entry remains and unpaired count drops to `0`.

- [X] T038 [US5] Implement `combine_pair(category, registration_a_id, registration_b_id, pair_name, actor)` in `apps/api/events/services/intake.py` (atomic check: `DOUBLES`, both active with `needs_partner=True`, distinct IDs; creates `Team` + 2 `TeamMember` rows + `EventRegistration(team=team, needs_partner=False)`, deletes the 2 placeholder rows, records `HistoryEntry("pair.combined")`), add `PairCombineSerializer` and `CategoryPairCombineView` (`POST /api/v1/categories/{category_id}/pairs/combine/`, `can_enter_people`) in `apps/api/events/serializers.py` and `apps/api/events/views_intake.py`, and wire route in `apps/api/events/urls.py`
- [X] T039 [US5] Expose `village_unit` (non-PII locality from `member.village_unit` or `""` for teams) and `needs_partner` on `EventRegistrationPublicSerializer` (explicitly omitting `requested_partner_name`, `father_or_spouse_name`, `district`, `phone`, `DOB`, `approx_age`), add `unpaired_count` on `CategoryDetailSerializer` and `DrawView`, accept `needs_partner: true` + `requested_partner_name` on existing registration/pair creation endpoints (`CategoryRegistrationListCreateView`, `CategoryPairCreateView`), and guard `CategoryPairCreateView` to also check active `needs_partner=True` solo registrations for `member_a_id`/`member_b_id` (returning `409 already_entered` so nobody is listed both unpaired and inside a pair) in `apps/api/events/serializers.py`, `apps/api/events/views.py`, and `apps/api/events/views_draws.py`
- [X] T040 [P] [US5] Extend `apps/api/events/tests/test_pre_registration.py` with tests for `pairs/combine/` (happy path, duplicate/non-unpaired `400`, RBAC `403`, `HistoryEntry`), `needs_partner` excluded from `draws.active_entries()` and bracket generation, `unpaired_count` accuracy, and public list projection exposing `village_unit` + `needs_partner` while omitting `father_or_spouse_name`/`district`/`phone`/`DOB`/`requested_partner_name`
- [X] T041 [US5] Regenerate typed OpenAPI client (`just api-schema`), add `combineCategoryPair` in `apps/web/src/lib/events/intake-api.ts`, add **Looking for a partner** mode to `apps/web/src/components/domain/events/pair-entry-sheet.tsx`, and add the **Looking for a partner** strip with 2-selection **Pair these two** action and unpaired-entries warning banner before **Build bracket from list** in `apps/web/src/components/domain/events/category-list-panel.tsx`
- [X] T042 [US5] Render `village_unit` next to participant display names (and pair members' `village_unit` when present) and render the **Looking for a partner** badge on unpaired `DOUBLES` entries in the public Participants List of `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx` (and in `apps/web/src/components/domain/events/category-list-panel.tsx`)
- [X] T043 [P] [US5] Add English and Hindi strings for **Looking for a partner** pool, **Pair these two**, and unpaired bracket warnings in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: Unpaired doubles entries are tracked cleanly from intake through pairing and bracket generation.

---

## Phase 8: User Story 6 - Printable & Shareable Pre-Event Verification Summary (Priority: P3)

**Goal**: Staff open one clean Verification Summary grouped by **activity/category** or **village/unit** showing pending/unpaired/missing-info counts, a privacy-safe printable view, and a one-tap bilingual WhatsApp copy message linking directly to the public list and registration/correction form.

**Independent Test**: Open Workspace → Event → **Verification Summary**, toggle *By activity* vs *By village/unit*, print-preview and copy the WhatsApp message, and verify zero phone numbers, emails, addresses, DOBs, `approx_age`, `father_or_spouse_name`, or `district` appear anywhere in the summary response, printable view, or copied text.

- [X] T044 [US6] Implement `build_verification_summary(festival)` in `apps/api/events/services/intake.py` returning `counts` (`approved_entries`, `waiting_requests`, `auto_added_requests`, `unpaired_doubles`, `missing_dob`, `missing_phone`, `missing_village`), `by_activity` (public display name, `village_unit`, `needs_partner`, `team_members` only), `by_village` (grouped by `village_unit` or `"Unspecified"` with display name + activities), and `share_links` (`list_url`, `register_url`); add `FestivalVerificationSummaryView` (`GET /api/v1/festivals/{slug}/verification-summary/`, `can_manage_festival` or `member_is_member_staff`) in `apps/api/events/views_intake.py` and wire route in `apps/api/events/urls.py`
- [X] T045 [P] [US6] Extend `apps/api/events/tests/test_pre_registration.py` with tests verifying `verification-summary` counts, `by_activity`/`by_village` grouping, RBAC `403` for unauthorized roles, and zero private fields anywhere in the response payload
- [X] T046 [US6] Regenerate typed OpenAPI client (`just api-schema`), add `fetchVerificationSummary` in `apps/web/src/lib/events/intake-api.ts`, build `VerificationSummaryPanel` (counts linking straight to `Requests` / `Lists`, toggle *By activity* vs *By village/unit*, print-friendly layout via CSS `@media print`, and one-tap bilingual **Copy WhatsApp message** using `buildVerificationShareText` in `intake.ts`) in `apps/web/src/components/domain/events/verification-summary-panel.tsx`, and wire access from `apps/web/src/components/domain/events/event-manager.tsx`
- [X] T047 [P] [US6] Add English and Hindi strings for Verification Summary counts, print headings, and WhatsApp share message template in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

**Checkpoint**: All 6 user stories are complete — organizers can replace notebook-photo announcements with one clean printable/shareable summary.

---

## Phase 9: Polish & Cross-Cutting Verification

**Purpose**: Bilingual parity & jargon check, OpenAPI sync, full CI gate, and end-to-end `quickstart.md` walkthrough.

- [X] T048 [P] Audit `apps/web/messages/en.json` and `apps/web/messages/hi.json` for 100% EN/HI key parity, plain non-technical wording, and zero hardcoded game/category/samaj names (`test_no_names_in_code.py`)
- [X] T049 Run `just api-schema` and full `just ci` gate (lint, typechecks, Django tests including `test_pre_registration.py`, `test_identity_and_import.py`, `test_no_names_in_code.py`, existing privacy/offline/event tests, and web Vitest suite) across `apps/api`, `apps/web`, and `packages/api-client`
- [ ] T050 Execute all 6 end-to-end scenarios in `specs/023-event-pre-registration/quickstart.md` (desktop `≥ 1024 px` + mobile `375 px`, English + Hindi, offline review sync), plus owner manual timing checks for `SC-001` (< 2 min multi-event public submit) and `SC-002` (< 5 min review of 20 requests), and record verification notes in `specs/023-event-pre-registration/validation.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)** → **Phase 2 (Foundational)**: Must complete sequentially before User Story phases begin.
- **Phase 3 (US1)** *(MVP)*: Depends on Phase 2. Delivers the public no-login registration form + smart `AUTO_ADDED`/`WAITING` routing.
- **Phase 4 (US2)**: Depends on Phase 2 & US1 `RegistrationRequest` intake service (`intake.py`). Delivers staff review, merge, undo, and offline sync.
- **Phase 5 (US3)**: Depends on US1 (`intake.py` + `/events/[slug]/register`). Delivers reference-code status lookup and blind correction entry points.
- **Phase 6 (US4)**: Depends on Phase 2 (`accounts` `0006` + `events` `0021`). Independent of US1–US3 — can run in parallel with Phases 3–5 if desired.
- **Phase 7 (US5)**: Depends on Phase 2 (`needs_partner` + `draws.py` exclusion). Independent of US2–US4 — can run in parallel with Phase 6.
- **Phase 8 (US6)**: Depends on US1–US5 (`RegistrationRequest`, `village_unit`, `needs_partner`) for accurate verification counts and groupings.
- **Phase 9 (Polish)**: Runs after all desired stories complete.

### Parallel Opportunities

- **Phase 1**: T002 (`base.py`) and T003 (`history.py`) can run in parallel with T001 (`constitution.md`).
- **Phase 2**: T006 (`eligibility.py`), T007 (`guests.py`), T008 (`draws.py`/`brackets.py`), and T009 (`db.ts`) can all run in parallel after T004–T005.
- **US1 (Phase 3)**: T013 (backend tests), T015 (`intake.ts` + tests), T017 (`entry-settings.tsx` + `FestivalHubClient.tsx`), and T018 (messages) can run in parallel once T010–T012/T014 finish.
- **US2 (Phase 4)**: T022 (tests) and T026 (messages) can run in parallel with T019–T020; T021 (`sync_handlers.py` + `sync_engine`) runs after T019.
- **US4 (Phase 6)**: T032 (serializers/sync) and T034 (tests) can run in parallel; T037 (messages) runs alongside T035–T036.
- **US5 (Phase 7)**: T040 (tests) and T043 (messages) run in parallel with T041–T042.
- **US6 (Phase 8)**: T045 (tests) and T047 (messages) run in parallel with T046.

---

## Implementation Strategy

### Recommended Delivery Order (Fastest Path Before 2–3 January 2027)

1. **MVP 1 — Clean & Import Existing Data (Phase 1 + Phase 2 + Phase 6 / US4):** Ship identity fields (`father_or_spouse_name`, `village_unit`, `district`, `approx_age`), `Aadhaar` exclusion, phone-conflict warnings, and *Looking for partner* import support so `D:\Bhattmewara_event` gets imported once cleanly.
2. **MVP 2 — Pin Public Link in WhatsApp (Phase 3 / US1 + Phase 5 / US3):** Open `/events/[slug]/register` + `/status` so all new entries, missing names, and corrections stop going through WhatsApp chat.
3. **Full Triage & Pairing (Phase 4 / US2 + Phase 7 / US5):** Review/merge/undo inbox (with offline sync) + *Looking for a partner* one-tap pairing before building brackets.
4. **Broadcast & Final Gate (Phase 8 / US6 + Phase 9):** Printable/WhatsApp Verification Summary + full `just ci` + `quickstart.md` validation.

*(Note: Execution order above may begin with US4 directly after Phase 2, or follow strict P1 → P2 → P3 order `US1 → US2 → US3 → US4 → US5 → US6`.)*


---

## Phase 10: Convergence

**Purpose**: Close the 38 verified gaps identified by the `/speckit-converge` swarm audit (1 CRITICAL, 14 HIGH, 16 MEDIUM, 7 LOW; 0 unrequested). Execute CRITICAL and HIGH items first, then MEDIUM and LOW, before finalizing `T050`.

- [X] T051 CRITICAL: Replace nonexistent `SyncMutationLog.Status.CONFLICT` with `MERGED_WITH_CONFLICT`, catch `EventRegistration.DoesNotExist` and `ValueError`, guard/implement `REVERTED`/`MANUALLY_EDITED` in `apply_fields`, and add a stale-version conflict sync test in `apps/api/events/services/sync_handlers.py` and `apps/api/events/tests/test_pre_registration.py` per T021 / FR-010 / Constitution I (contradicts)
- [X] T052 Scope `apply_correction()` `remove_registration_ids` lookup to `category__module__festival=req.festival` and `Q(member=target) | Q(team__members__member=target)` (returning 400/404 if unmatched) in `apps/api/events/services/intake.py` per T019 / FR-009 / US2/AC3 (partial)
- [X] T053 Check global `ADMIN`/`ORGANIZER`/unscoped `MEMBER_MANAGER` separately from `managed_fest_ids` in `build_pull_delta()` (`apps/api/sync_engine/services.py`) and `_can_review_intake()` (`apps/api/events/views_intake.py`) so scoped `ORGANIZER`s cannot read or review other festivals' `RegistrationRequest`s, and add cross-festival 403 and pull-isolation tests per T020 / T021 / FR-009 / Constitution II (contradicts)
- [X] T054 Require normalized `full_name` match (not phone-only match) in `check_duplicate_boolean()` while keeping phone-only matching for staff `candidate_matches` and `evaluate_intake()` in `apps/api/events/services/intake.py`, and add dummy-name+real-phone `false` regression test per T012 / Q2:A / FR-008 / SC-005 (contradicts)
- [X] T055 Emit `phone_conflict` on email-matched import rows when incoming and stored phones differ in `apps/api/accounts/services/member_import.py` so `save()` never silently overwrites `phone`, and add an email-match phone-conflict test in `apps/api/accounts/tests/test_identity_and_import.py` per T033 / FR-011 / data-model §2 (partial)
- [X] T056 Catch `draws.DrawError("bracket_locked")` as `409 bracket_locked` in `AUTO_ADDED` `merge_request()`, prevent duplicate `TeamMember`/solo membership on reassignment, and update auto-generated `team.name` in `apps/api/events/services/intake.py` per T019 / FR-009 / US2 (partial)
- [X] T057 Add `IntegerField(required=False, allow_null=True, min_value=1, max_value=120)` for `approx_age` on `SelfMemberProfileSerializer` (`apps/api/accounts/serializers.py`) plus min/max validators on `MemberProfile.approx_age` (`apps/api/accounts/models.py`) so 0/121 return HTTP 400 instead of 500 per T032 / FR-004 / data-model §1 (missing)
- [X] T058 Update `apps/web/package.json` `"test"` script glob from `src/lib/*.test.ts` so `apps/web/src/lib/events/intake.test.ts` runs automatically in `pnpm --filter web test` and `just ci` per T015 / T049 / Constitution VI (partial)
- [X] T059 Add `request_type` filter pills (`NEW`/`ADD_EVENTS`/`CORRECTION`) and match `reference_code`, `village_unit`, `phone`, and `phone_raw` in offline search in `apps/web/src/components/domain/events/intake-requests-tab.tsx` per US2 / T024 / contracts §2.1 (missing)
- [X] T060 Leave conflicting merge fields unset in `openMerge()` until staff explicitly picks `existing` or `incoming`, and disable merge confirm until all conflicts are resolved in `apps/web/src/components/domain/events/intake-requests-tab.tsx` per US2/AC2 / T024 / FR-009 (contradicts)
- [X] T061 Gate merge/correction actions to `WAITING`/`AUTO_ADDED` only, add selective `category_ids`/`add_items`/`add_category_ids`/`remove_registration_ids`/`review_note` + manual member picker + locked-bracket guidance modal, reload on `409` in `submitMerge()`, and keep cached match info usable offline in `apps/web/src/components/domain/events/intake-requests-tab.tsx` per US2/AC3 / FR-009 / contracts §2.2–2.4 (missing)
- [X] T062 Preserve structured JSON error bodies from `apiFetch()` in `packages/api-client/src/index.ts` so `409 already_reviewed` displays `reviewed_by_name`/`reviewed_at`/`current_status`, and render `submitted_by_phone_raw`, `partner_phone_raw`, `phone_raw`, `performance_title`, `item.warnings`, `match_reasons`, `existing_category_ids`, `matched_member_summary`, and finalized review metadata in `apps/web/src/components/domain/events/intake-requests-tab.tsx` per US2/AC4 / T024 / T026 (partial)
- [X] T063 Display an unpaired-entries warning banner and confirm step on `apps/web/src/app/[locale]/work/draw/[categoryId]/page.tsx` using `unpaired_count`, linking back to Lists to pair first or continue excluding them per US5/AC2 / FR-006 / contracts §3.2 (missing)
- [X] T064 Render a `looking_for_partner` preview section, initialize `eventSlug` from `?event=`, and normalize/format sheet-duplicate (`row`) vs DB-duplicate (`existing_*`) warning messages cleanly without `row 0` in `apps/web/src/app/[locale]/work/members/import/page.tsx` and `apps/api/accounts/services/member_import.py` per US4 / FR-011 / T036 (missing)
- [X] T065 Isolate `VerificationSummaryPanel` in a printable view (`print:hidden` on workspace chrome in `apps/web/src/components/domain/events/event-manager.tsx`), add error/retry handling on fetch failure, display `auto_added_requests`/`missing_phone`/`missing_village` counts, link `missing_dob` to fix, and render `team_members` under `by_activity` in `apps/web/src/components/domain/events/verification-summary-panel.tsx` per US6 / FR-012 / T046 (partial)
- [X] T066 Route `EventCategory.EntryType.GROUP` and full (`active_count >= max_participants`) categories to `WAITING` in `evaluate_intake()` and emit `"missing_gender"` separately from `"gender_mismatch"` in `apps/api/events/services/intake.py` per T010 / Q1:B / FR-001 (partial)
- [X] T067 Query exact `phone` separately without the `[:200]` truncation cap in `find_member_matches()` (`apps/api/events/services/intake.py`) and replace case-/NFC-sensitive `full_name__in` pre-filter in `apps/api/accounts/services/member_import.py` so mixed-case/Devanagari duplicates and conflicts are never missed per T010 / T033 / FR-003 / data-model §2 (partial)
- [X] T068 Reuse `CategoryPairCreateView`'s solo+`TeamMember` collision check (`409 already_entered`) in `CategoryRegistrationListCreateView.post()` for both `needs_partner=True` and `Team` creation in `apps/api/events/views.py` per T039 / FR-006 / contracts §3.2 (partial)
- [X] T069 Add `select_related("division")` in `IntakeOptionsView` (`apps/api/events/views_intake.py`) and fall back to `cat.division` age/gender limits when modular snapshot fields are blank per T012 / FR-004 (partial)
- [X] T070 Allow optional existing partner `member_id` linking during staff `approve_request()` for `NAMED` doubles instead of always creating `guest_name`-only `TeamMember` rows in `apps/api/events/services/intake.py` per T019 / US5/AC3 (partial)
- [X] T071 Guard `approx_age is None` in `_apply_field_choices()`, recompute `age_group` when `date_of_birth` changes, bump `version` on guest soft-delete, and guard `approve_request()` for non-`NEW` requests in `apps/api/events/services/intake.py` per T019 / T021 (partial)
- [X] T072 Document/set `DJANGO_NUM_PROXIES=2` in prod env/compose template (`infra/docker/prod.env.example` / `infra/docker/compose.prod.yml`) so public throttle buckets do not collapse behind host proxy + Caddy per T002 / FR-013 (partial)
- [X] T073 Add missing backend tests in `apps/api/events/tests/test_pre_registration.py` and `apps/api/accounts/tests/test_identity_and_import.py` covering concurrent `idempotency_key` replay, `locked_bracket`/`gender_mismatch`/`missing_dob`/`ADD_EVENTS`/`performance_title`, `intake_submit`/`intake_status` throttles, `apply_correction`/`approve`/`AUTO_ADDED` merge/`undo` locked 409, `JUDGE`/`EDITOR`/`TEAM_MANAGER`/cross-festival `ORGANIZER` 403, all sync commands, `DirectoryMember`/`SelfMemberProfile` 0/121/`MemberMatch`/`effective_age`, `pairs/combine/` error+audit+bracket exclusion+`unpaired_count`, and full `verification-summary` RBAC/counts/privacy assertions per T013 / T022 / T028 / T034 / T040 / T045 (partial)
- [X] T074 Replace hand-rolled interfaces in `apps/web/src/lib/events/intake-api.ts` with generated `@moc-community/api-client` exports and remove unnecessary `as unknown as` / `as Record<string, unknown>` casts in `entry-settings.tsx`, `pair-entry-sheet.tsx`, and `ModuleDetailClient.tsx` per T014 / T023 / T029 / T041 / T046 / Constitution VI (contradicts)
- [X] T075 Clear `sync_pending` and revert/mark conflict state on `REJECTED` (and clear `sync_pending: false` on `APPLIED`/`ALREADY_APPLIED`) in Dexie `registration_requests` in `apps/web/src/lib/offline/sync-client.ts` per Constitution I / T023 / FR-010 (partial)
- [X] T076 Persist `idempotencyKey` in `sessionStorage`, add `.catch()` on `fetchIntakeOptions`, re-validate already-checked categories when age/gender changes, show closed/`missing_gender` badges, map `429` throttle errors, add `noValidate`, and include `PREFER_NOT_TO_SAY` option in `apps/web/src/app/[locale]/events/[slug]/register/page.tsx` per US1/AC3–AC4 / FR-004 / T016 (partial)
- [X] T077 Distinguish `404` (not found) from `429`/5xx/network errors with dedicated EN/HI messages in `apps/web/src/app/[locale]/events/[slug]/register/status/page.tsx` per US3/AC3 / T029 (partial)
- [X] T078 Add `village_unit` to `LocalRegistrationRecord.team_members` (`apps/web/src/lib/offline/db.ts`) and render `tm.village_unit`, add `Add Event / Fix Details` CTA and `village_unit` on cultural modules, and read `public_intake_open` from Dexie offline in `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx` per US3 / US5 / T030 / T042 (partial)
- [X] T079 Fix `looking` mode inert guest input (support walk-in + optional `requested_partner_name` or hide input) and show `village_unit` in `PartnerPicker` chips in `apps/web/src/components/domain/events/pair-entry-sheet.tsx` per US5 / T041 (partial)
- [X] T080 Pass/render `father_or_spouse_name`, `village_unit`, and `district` in `MemberForm` duplicate checks (`apps/web/src/components/domain/members/member-form.tsx`) and the merge dropdown (`apps/web/src/app/[locale]/work/members/page.tsx`), and include `approx_age`/`village_unit` in `EventManager` `people` mapping (`apps/web/src/components/domain/events/event-manager.tsx`) per US4 / T035 / contracts §6 (partial)
- [X] T081 Use shared `Dialog`/`Sheet` (or add `role="dialog"`, `aria-modal="true"`, Escape close, backdrop dismiss) on merge/reject/undo modals and bump small metadata/pill body copy to `text-base` where appropriate in `apps/web/src/components/domain/events/intake-requests-tab.tsx` per Constitution V / T024 (partial)
- [X] T082 Return localized activity labels (EN + HI) for `by_village.entries.activities` in `build_verification_summary()` in `apps/api/events/services/intake.py` per T044 / US6 (partial)
- [X] T083 Replace UTC `date.today()` / `new Date().toISOString().slice(0, 10)` with `timezone.localdate()` (backend: `apps/api/events/services/intake.py`, `apps/api/accounts/models.py`, `apps/api/accounts/services/member_import.py`) and local/IST calendar date (frontend: `apps/web/src/lib/events/intake.ts`) in DOB validation and age derivation per T004 / T010 / T015 / T033 (partial)
- [X] T084 Catch `(TypeError, ValueError)` around `int(value)` for `approx_age` in `MemberProfileSyncHandler.validate_fields()` in `apps/api/sync_engine/handlers.py` and raise `InvalidSyncPayloadError` per T032 (partial)
- [X] T085 Add header aliases such as `"aadhaar card"`, `"pan card"`, `"आधार संख्या"` to `SENSITIVE_IGNORED_HEADERS` (`apps/api/accounts/services/member_import.py`) and include `father_or_spouse_name`/`district` in staff `?q=` request search (`apps/api/events/views_intake.py`) per T033 / T020 (partial)
- [X] T086 Preserve `/hi` locale prefix in `EntrySettings.copyRegisterLink` (`apps/web/src/components/domain/events/entry-settings.tsx`), avoid silently truncating `buildVerificationShareText` after 12 activities (`apps/web/src/lib/events/intake.ts`), and add `navigator.share`/clipboard-failure feedback in `apps/web/src/components/domain/events/verification-summary-panel.tsx` per US1 / US6 / Constitution V (partial)
- [X] T087 Replace technical wording (`"bracket"`, `"category"`) in user-facing EN strings, update `work.searchMembers` and `register.form.privateNote` to reflect new identity fields, add `429` rate-limit key under `intake.error.*` (`apps/web/messages/en.json`, `apps/web/messages/hi.json`), and show `approx_age` on `/work/members` card (`apps/web/src/app/[locale]/work/members/page.tsx`) per FR-014 / T048 / Constitution V (partial)
- [X] T088 Sync `requestType` when `?mode=` changes after mount on `apps/web/src/app/[locale]/events/[slug]/register/page.tsx` and optionally wrap `useSearchParams()` in `<Suspense>` for future-proof prerendering in `/register` and `/register/status` per Next 15 App Router / T030 (partial)


---

## Phase 11: Convergence

**Purpose**: Close the 22 verified findings from the Pass 2 `/speckit-converge` swarm audit (0 CRITICAL, 7 HIGH, 9 MEDIUM, 6 LOW; 4 contradicts, 18 partial, 0 missing, 0 unrequested; 0 privacy leaks, 0 hardcoded game/samaj names). Leave `T050` unchecked for live database migrations and the owner's phone walkthrough.

- [X] T089 Catch `InvalidSyncPayloadError` and re-raise `ValidationError` on `REVERTED` `handler.apply_fields()` in `apps/api/sync_engine/services.py` (matching `MANUALLY_EDITED` at `:501`) to stop HTTP 500 on `RegistrationRequest` conflict resolution, and add a test in `apps/api/events/tests/test_pre_registration.py` per T051 / FR-010 / Constitution I (contradicts)
- [X] T090 Forward `partner_links` and `allow_non_new` in `RegistrationRequestSyncHandler.apply_command()`, validate container types for `field_choices`/`category_ids`/`remove_registration_ids` in `validate_fields()`, catch `TypeError` as `REJECTED_INVALID` in `apps/api/events/services/sync_handlers.py`, and add offline-sync test coverage in `apps/api/events/tests/test_pre_registration.py` per T019 / T021 / T070 / T071 / FR-010 / Constitution I (contradicts)
- [X] T091 Disable `"incoming"` selection for `phone` in the merge modal in `apps/web/src/components/domain/events/intake-requests-tab.tsx` when `req.phone` is empty (invalid `phone_raw` shown) with a clear hint, and guard `_apply_field_choices()` in `apps/api/events/services/intake.py` against overwriting a non-empty `phone` with `""` per US2/AC2 / FR-009 / T060 / T062 (contradicts)
- [X] T092 Add a dedicated `sync_error` field on `LocalRegistrationRequestRecord` (`apps/web/src/lib/offline/db.ts`) instead of overwriting `review_note` in `apps/web/src/lib/offline/sync-client.ts`, revert or refetch the server row when a push command is rejected, and display `sync_error` distinctly in `apps/web/src/components/domain/events/intake-requests-tab.tsx` per T075 / FR-010 / Constitution I (contradicts)
- [X] T093 Rotate/clear `sessionStorage` `intake_idem_${slug}` upon receipt, reset `idempotencyKey` and `selected` on `slug` change, and wrap `handleCheckDuplicate()`/`doSubmit()` in `try/catch/finally` with network-error feedback so `busy` never sticks in `apps/web/src/app/[locale]/events/[slug]/register/page.tsx` per T076 / US1/AC1 / FR-001 (partial)
- [X] T094 Add the 9 remaining backend test groups in `apps/api/events/tests/test_pre_registration.py` and `apps/api/accounts/tests/test_identity_and_import.py`: concurrent `idempotency_key` `IntegrityError` replay; `WAITING` tests for `locked_bracket`/`gender_mismatch`/`missing_dob`/`ADD_EVENTS`; `AUTO_ADDED` `performance_title`; happy-path `approve` (`partner_links`+history) and `AUTO_ADDED` merge; locked `409` on `approve`/`apply_correction`/`undo`; sync push tests for `approve`/`merge`/`apply_correction`/`undo`/invalid/forbidden; `MemberMatch`, `effective_age()` DOB precedence, and `DirectoryMember` field values; `pairs/combine/` audit/errors/403 + bracket exclusion; full `verification-summary` counts/`share_links`/zero-leak checks per T073 / T013 / T022 / T028 / T034 / T040 / T045 (partial)
- [X] T095 In `approve_request()` `partner_links` (`apps/api/events/services/intake.py`), reject linking with `409 already_entered` if `partner_member` already has an active solo/`needs_partner=True` or `TeamMember` registration in `category`, and add a regression test in `apps/api/events/tests/test_pre_registration.py` per T070 / FR-006 / US5/AC3 (partial)
- [X] T096 Include active `team__members__member_id` pairs in `_match_entries()` `already` set in `apps/api/accounts/services/member_import.py` so already-paired players are not imported as `"looking_for_partner"`, and add a test in `apps/api/accounts/tests/test_identity_and_import.py` per T033 / FR-006 / FR-011 (partial)
- [X] T097 Drop `"phone"` from `row.changes` (and recompute `"update"`/`"same"`) when `phone_conflict` is present on an email-matched import row in `apps/api/accounts/services/member_import.py` per T055 / FR-011 (partial)
- [X] T098 Use `timezone.localdate(timezone=ZoneInfo(settings.COMMUNITY_TIME_ZONE))` (matching `apps/api/events/services/current.py`) instead of bare UTC `timezone.localdate()` across `apps/api/events/services/intake.py`, `apps/api/events/views_intake.py`, `apps/api/accounts/models.py`, `apps/api/accounts/services/member_import.py`, and `apps/api/events/services/eligibility.py` per T083 / FR-004 / T004 / T010 / T033 (partial)
- [X] T099 Include `Q(team__members__member_id__in=member_ids)` in `get_candidate_matches()` `existing_category_ids` (`apps/api/events/serializers_intake.py`), and load active solo+team registrations for `(festival, member_id)` on correction mode regardless of match source (including `searchManualMembers()`) in `apps/web/src/components/domain/events/intake-requests-tab.tsx` per T020 / T061 / T062 / US2/AC3 / FR-009 / contracts §2.1 (partial)
- [X] T100 Add `print:hidden` to `AppShell` `<header>`, `<SiteFooter />`, spacer, and mobile bottom `<nav>` (`apps/web/src/components/domain/app-shell.tsx`), and link `missingDob`, `missingPhone`, and `missingVillage` to `/work/members` (or a filtered edit view) rather than `lists`/static `<div>` in `apps/web/src/components/domain/events/verification-summary-panel.tsx` per T065 / US6/AC1 / FR-012 (partial)
- [X] T101 Add/read top-level `age_min`/`age_max`/`gender` in `EntryGroup`/`groupFit()` (currently silently dropped without `division`), apply `person.approx_age` fallback when DOB is missing, and use local calendar date in `apps/web/src/lib/entries.ts` per T080 / T083 / FR-004 / data-model §1 (partial)
- [X] T102 Extend `MemberCheckView` (`apps/api/accounts/views.py`) and `MemberForm.findMatches()` online+offline (`apps/web/src/components/domain/members/member-form.tsx`) to accept and check `father_or_spouse_name`, `village_unit`, and `district` per T080 / US4 / FR-003 / FR-007 (partial)
- [X] T103 Treat values outside `"MALE"`/`"FEMALE"` (`"OTHER"`, `"PREFER_NOT_TO_SAY"`) as `missing_gender` soft warning in `checkCategoryEligibility()` (`apps/web/src/lib/events/intake.ts`, matching `eligibility.py`) and add a unit test in `apps/web/src/lib/events/intake.test.ts` per T015 / T066 / T076 / FR-004 (partial)
- [X] T104 Type `combineCategoryPair` with `apiFetch<EventRegistrationPublic>` (`apps/web/src/lib/events/intake-api.ts`), widen `EntrySettings`/`FestivalSiteControls` props to drop `festival as unknown as LocalFestivalRecord` casts (`apps/web/src/components/domain/events/event-manager.tsx`), and replace hand-rolled `IntakeRequestItem` once OpenAPI schema covers it per T074 / Constitution VI (partial)
- [X] T105 Load phone hits unconditionally (still gated by `require_name_match`) instead of `if not pool` in `find_member_matches()` (`apps/api/events/services/intake.py`) so unrelated `first_token` hits cannot bypass NFC/spacing phone matching, and verify large common-first-name pools beyond `[:200]` per T067 (partial)
- [X] T106 Align the 24h pre-check comment/contract in `apps/api/events/services/intake.py` with permanent DB uniqueness constraint `unique_intake_idempotency_per_festival` (`apps/api/events/models.py`) or remove the misleading 24h filter per T010 (partial)
- [X] T107 Prune deleted duplicate `reg.id`s from `created_ids` during `AUTO_ADDED` merge (`apps/api/events/services/intake.py`) and add `MinValueValidator(1)`/`MaxValueValidator(120)` to `RegistrationRequest.approx_age` (`apps/api/events/models.py`) per T056 / T057 (partial)
- [X] T108 Bump remaining `text-xs`/small metadata copy and merge `<select>` (`h-10` → `min-h-12`) across `work/members/page.tsx`, `category-list-panel.tsx`, `ModuleDetailClient.tsx`, `CulturalLineupView.tsx`, and `event-manager.tsx`, and add `aria-labelledby`/focus trap (or Radix `Dialog`/`Sheet`) on `intake-requests-tab.tsx` modals per T081 / FR-014 / Constitution V (partial)
- [X] T109 Replace remaining `"bracket"`/`"ब्रैकेट"`/`"walkover"`/`"category"`/`"module"` jargon in `apps/web/messages/en.json` and `apps/web/messages/hi.json`, pass pre-joined `detail` for `phone_conflict` in `apps/web/src/app/[locale]/work/members/import/page.tsx` (no empty `()`), and add missing `intake.error.{full_name_required,category_not_found}` and `requests.error.{partner_not_found,registration_not_found,already_entered}` keys per T087 / FR-014 / Constitution V (partial)
- [X] T110 Add `categoryFull` badge when `active_count >= max_participants` (`apps/web/src/app/[locale]/events/[slug]/register/page.tsx`), surface clipboard-failure feedback (`apps/web/src/components/domain/events/entry-settings.tsx`), add team-member `village_unit` fallback for `CulturalLineupView` (`ModuleDetailClient.tsx`), and match `village_unit` in `PairEntrySheet` search filters (`pair-entry-sheet.tsx`) per T076 / T078 / T079 / T086 / US1 / US5 (partial)


---

## Phase 12: Convergence

**Purpose**: Close the final 2 verified backend items from the Pass 3 `/speckit-converge` swarm audit (0 CRITICAL, 0 HIGH, 1 MEDIUM, 1 LOW; frontend converged with 0 findings; 0 privacy/RBAC/pull-isolation leaks). Leave `T050` unchecked for live database migrations and the owner's phone walkthrough.

- [X] T111 Add `("add_category_ids", list, "JSON list")` to `RegistrationRequestSyncHandler.validate_fields()`, catch `DjangoValidationError` in `apply_command()` returning `REJECTED_INVALID` (preventing HTTP 500 on malformed UUIDs or non-list `add_category_ids`), and add a regression test in `apps/api/events/tests/test_pre_registration.py` per T090 / FR-010 / Constitution I (partial)
- [X] T112 Drop the `[:200]` truncation cap (scanning normalized active profiles when `full_name` is provided, matching `member_import.py`) in `find_member_matches()` (`apps/api/events/services/intake.py`) so non-phone-matching or NFC/NFD Devanagari duplicates past row 200 are never missed, and add a `>200` same-first-token regression test in `apps/api/events/tests/test_pre_registration.py` per T067 / T105 / FR-007 (partial)
