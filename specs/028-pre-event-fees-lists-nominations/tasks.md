# Tasks: Per-Game Fee Tracking, Printable Verification Lists, Per-Activity Deadlines & Talent Nominations

**Input**: Design documents from `/specs/028-pre-event-fees-lists-nominations/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/api-and-ui.md`, `quickstart.md`

**Tests**: Included per Constitution Verification Gates (privacy-sensitive changes MUST include automated tests confirming private payment balances, staff-only intake answers, nomination contacts/proof photos, and non-opted-in coordinator phones never leak publicly or bypass RBAC).

**Organization**: Tasks are grouped by user story (`US1`–`US5`, P1 → P2) so each story is independently implementable and testable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`–`[US5]`) for story phases only; Setup, Foundational, and Polish phases omit story labels
- Every task includes exact file paths and verbatim data/validation constraints from `data-model.md` and `contracts/api-and-ui.md`

---

## Phase 1: Setup (Throttling, OpenAPI Enums & Audit Guardrails)

**Purpose**: Rate-limiting, OpenAPI enum naming, and history-masking guardrails needed before adding nominations and per-entry payment tracking.

- [X] T001 [P] Add DRF throttle rate (`talent_nominations: "10/hour"`) and `SPECTACULAR_SETTINGS.ENUM_NAME_OVERRIDES` (`FeeBillingBasisEnum`, `EntryPaymentDisplayStatusEnum` 5-choice list including `FREE`, `TalentNominationStatusEnum` — reusing existing `ParticipantPaymentStatusEnum` for the 4-state DB choices to avoid `drf-spectacular` collisions) in `apps/api/config/settings/base.py`
- [X] T002 [P] Add `"nominee_phone"`, `"nominator_phone"`, and `"nominator_name"` to `PRIVATE_FIELDS` masking set in `apps/api/core/history.py`

---

## Phase 2: Foundational (Additive Models, Migration & Shared Helpers)

**Purpose**: Additive database schema changes, single migration, shared in-memory private image sanitizer, and hardened guest-merge service that block all user stories.

**⚠️ CRITICAL**: Complete this phase before beginning any user story implementation.

- [X] T003 Extend existing models and add new Spec 028 models in `apps/api/events/models.py` and generate additive migration `apps/api/events/migrations/0028_pre_event_fees_nominations.py`:
  - `Festival`: `fee_billing_basis` (`CharField(max_length=16)`, choices `PER_ACTIVITY`/`PER_ENTRY`, default `PER_ACTIVITY`), `fee_instructions` / `fee_instructions_hi` (`TextField(blank=True, default="")`), `nominations_open` (`BooleanField(default=False)`), `nominations_close_at` (`DateTimeField(null=True, blank=True)`), `nomination_instructions` / `nomination_instructions_hi` (`TextField(blank=True, default="")`), `nomination_categories` (`JSONField(default=list, blank=True)`)
  - `ActivityModule`: `entry_fee_amount` (`PositiveIntegerField(default=0)`), `fee_billing_basis_override` (`CharField(max_length=16, blank=True, default="")`), `entries_close_at` (`DateTimeField(null=True, blank=True)`), `counts_toward_cap` (`BooleanField(default=True)`), `intake_prompts` (`JSONField(default=list, blank=True)`), `rules_declaration_required` (`BooleanField(default=False)`), `rules_declaration_text` / `rules_declaration_text_hi` (`CharField(max_length=300, blank=True, default="")`)
  - `EventRegistration`: `custom_intake_responses` (`JSONField(default=dict, blank=True)`), `rules_declaration_accepted_at` (`DateTimeField(null=True, blank=True)`)
  - `PaymentReceiptTarget`: add `module` (`ForeignKey(ActivityModule, on_delete=SET_NULL, null=True, blank=True)`) and replace `unique_receipt_target_member` with partial unique constraints `unique_receipt_target_member_reg` (`(receipt, member, registration)` when both non-null) and `unique_receipt_target_member_noreg` (`(receipt, member)` when `member__isnull=False, registration__isnull=True`)
  - `EventNotice`: add `circular_number` (`CharField(max_length=40, blank=True, default="")`), `title` / `title_hi` (`CharField(max_length=160, blank=True, default="")`), and widen `text` / `text_hi` from `CharField(max_length=500)` to `TextField(max_length=3000, blank=True, default="")`
  - New `EntryPaymentStatus` (`festival`, `member`, `module`, nullable `registration`, `status` `UNVERIFIED`/`PENDING`/`VERIFIED`/`REJECTED`, `fee_amount_snapshot`, `verified_receipt`, `updated_by`, `note` max 300, `version`, `field_updated_at`, `updated_at`; partial unique constraints `unique_entry_pay_per_member_module` and `unique_entry_pay_per_member_reg`)
  - New `TalentNomination` (`reference_code` max 20 unique `NOM-XXXXXX`, `festival`, `nominee_name` max 150, `nominee_name_hi` max 150, `father_or_spouse_name` max 150, `village_unit` max 120, `village_unit_hi` max 120, `nominee_phone` max 20, `category_slug` max 60, `category_label` / `category_label_hi` max 120, `achievement_title` max 160, `achievement_summary` max 1000, `proof_image` under `private/nominations/<festival_id>/<uuid>.jpg`, `proof_image_content_type` max 40, `is_self_nomination`, `nominator_name` max 150, `nominator_phone` max 20, `submitted_by_member`, `linked_member`, `linked_award`, `status` `PENDING`/`SHORTLISTED`/`APPROVED`/`REJECTED`, `is_published_to_honors` default `False`, `ceremony_order`, `reviewed_by`, `reviewed_at`, `review_note` max 300, `version`, `field_updated_at`)
- [X] T004 [P] Extract reusable in-memory Pillow image sanitizer `sanitize_private_image(uploaded_file)` (JPEG/PNG/WEBP, max 5 MB, EXIF transpose, max 2000 px, bare RGB JPEG zero EXIF/GPS via `BytesIO` → `ContentFile`) in `apps/api/events/services/payment_receipts.py` so both payment receipts and talent nomination proof photos share one hardened implementation
- [X] T005 [P] Update `merge_guest_into_profile` in `apps/api/accounts/services/guests.py` to transfer `EntryPaymentStatus` (preserving highest status rank `VERIFIED > PENDING > REJECTED > UNVERIFIED` per payable unit without duplicates) and `TalentNomination.linked_member` / `submitted_by_member`

**Checkpoint**: Migration `0028_pre_event_fees_nominations` applies cleanly (`makemigrations --check --dry-run` passes) and shared image/merge foundations are ready.

---

## Phase 3: User Story 1 — Per-Activity Fee Configuration & Per-Entry Payment Verification (Priority: P1) 🎯 MVP

**Goal**: Track payment verification per payable activity/entry (defaulting to `PER_ACTIVITY` so Singles + Doubles in one game = 1 game fee, with optional `PER_ENTRY` switch), allow multi-game receipts for the same player/family, and display accurate private per-entry status & fee summaries.

**Independent Test**: Configure two paid games (₹100 each) and one free game (₹0), register one player in all three (including Singles + Doubles in Game 1), upload and approve a receipt covering only Game 1, and verify Game 1 is `VERIFIED`, Game 2 stays `UNVERIFIED` (`₹100 due`), Game 3 is `FREE`, `total_payable` is `200`, `balance_due` is `100`, and zero payment data appears publicly.

### Implementation for User Story 1

- [X] T006 [US1] Extend `Festival` & `ActivityModule` serializers and views in `apps/api/events/serializers.py` and `apps/api/events/views.py` to expose and validate `fee_billing_basis`, `fee_instructions` / `fee_instructions_hi`, `entry_fee_amount` (`>= 0`), and `fee_billing_basis_override`, enforcing `409 billing_basis_change_confirmation_required` when changing `fee_billing_basis` on a festival with existing verified `EntryPaymentStatus` rows unless `confirm_billing_basis_change=True`
- [X] T007 [US1] Upgrade `apps/api/events/services/payment_receipts.py` to resolve effective payable units (`PER_ACTIVITY` vs `PER_ENTRY`), allow multi-game receipts for the same member (populating `PaymentReceiptTarget.module`), reject receipts selecting exclusively `entry_fee_amount == 0` entries (`400 no_payable_entries_selected`) when fees are configured, upsert `EntryPaymentStatus` strictly for covered payable units on submit/approve/reject (with legacy `ParticipantPaymentStatus` fallback only for pre-028 zero-fee festivals), expose per-target `module_name`/`category_name`/`entry_fee_amount` and payable-unit-deduplicated `expected_total_fee` (counting Singles + Doubles of the same game once under `PER_ACTIVITY`), and add `compute_member_fee_summary` + entry-scoped `set_entry_payment_status_direct`
- [X] T008 [US1] Update `build_festival_participant_sheet`, `direct_edit_participant_sheet_row`, `build_my_sheet_status`, and serializers in `apps/api/events/services/participant_sheet.py`, `apps/api/events/services/identity_claims.py`, and `apps/api/events/serializers_sheet.py` to emit `festival.fee_billing_basis` / `fee_instructions` / `fee_instructions_hi`, public `row.entry_fee_amount`, staff-only per-entry `payment_status` (`FREE` | `UNVERIFIED` | `PENDING` | `VERIFIED` | `REJECTED`) & `fee_due` (never emitted publicly), entry-scoped direct-edit payment updates, and private `fee_summary` + per-entry `payment_status` on `my-sheet-status`
- [X] T009 [P] [US1] Update `apps/web/src/components/domain/events/payment-receipt-sheet.tsx` to let visitors/members tick multiple unpaid games for the same player or family, disable/exclude free (`₹0`) entries when paid activities exist, display the live auto-calculated expected fee total deduplicated by payable unit (so ticking Singles + Doubles of one game under `PER_ACTIVITY` counts that game's fee once), and show bilingual fee instructions
- [X] T010 [P] [US1] Update `apps/web/src/components/domain/events/my-sheet-status-strip.tsx` and `apps/web/src/components/domain/events/participant-sheet.tsx` to display festival fee instructions banner, per-entry payment status badges (`Free` / `Verified` / `Pending` / `Unpaid` / `Rejected`) + private fee summary (`total_payable`, `verified_amount`, `balance_due`) in `MySheetStatusStrip`, staff-only per-entry `fee_due` & `payment_status` on the sheet, and strip all payment fields from `toPublicOfflineSnapshot`
- [X] T011 [P] [US1] Update `apps/web/src/components/domain/events/payment-receipts-panel.tsx` and `apps/web/src/components/domain/events/event-manager.tsx` to show per-target game/fee details + `expected_total_fee` in the staff receipts inbox and add festival fee billing basis/instructions + per-activity `entry_fee_amount` settings controls in Event Manager
- [X] T012 [US1] Add pytest coverage in `apps/api/events/tests/test_pre_event_fees_and_deadlines.py` verifying `PER_ACTIVITY` vs `PER_ENTRY` billing (Singles + Doubles = 1 game fee under `PER_ACTIVITY`), partial payment isolation across games, multi-game family receipts, `FREE` status on zero-fee games, `409 billing_basis_change_confirmation_required`, entry-scoped Site Admin direct edit, guest-merge `EntryPaymentStatus` preservation, and zero public payment/fee-balance leakage

**Checkpoint**: User Story 1 (MVP) is complete and independently verifiable end-to-end.

---

## Phase 4: User Story 2 — Printable & Shareable Hard-Copy Verification Lists and Staff Clipboard Sheets (Priority: P1)

**Goal**: Deliver browser print-ready / Save-as-PDF views grouped by Activity → Category for both public verification distribution (zero PII, EN/HI/EN+HI modes + WhatsApp share notice) and staff court/stage check-in clipboards (with blank Receipt #, Present, and Signature columns).

**Independent Test**: Open `/events/<slug>/participants/print` (public, zero PII, works offline from cached public sheet) and `/work/events/<slug]/print-checkin` (blocked for non-staff; shows father/spouse, mobile, fee due, and blank clipboard columns for staff); verify bilingual WhatsApp share text generation.

### Implementation for User Story 2

- [X] T013 [P] [US2] Create bilingual WhatsApp verification notice & circular share formatter plus public print-row grouping/PII-stripping helper in `apps/web/src/lib/events/print-share.ts` with unit tests in `apps/web/src/lib/events/print-share.test.ts` (verifying zero private fields in public print groups and bilingual share copy)
- [X] T014 [P] [US2] Create reusable grouped Activity → Category print layout component (`apps/web/src/components/domain/events/participant-print-view.tsx`) with `@media print` A4 page breaks (`break-after-page`, `break-inside-avoid`), `EN` / `HI` / `EN + HI` display selector, activity/category filter, festival title/dates/venue/timestamp header, serial numbers, strict zero-PII Public Verification mode, Staff Check-In Clipboard mode (father/spouse, mobile, per-entry fee due & payment status, blank `Cash Receipt No.`, `Present`, `Signature` columns), Print / Save-as-PDF button, and Copy WhatsApp Share Notice button
- [X] T015 [US2] Create Public Verification Print route (`apps/web/src/app/[locale]/events/[slug]/participants/print/page.tsx`, supporting offline cached public sheet) and Staff Check-In Clipboard Print route (`apps/web/src/app/[locale]/work/events/[slug]/print-checkin/page.tsx`, failing closed when `!is_staff_view`), and add **Print Verification List** / **Print Check-In Sheet** buttons in `apps/web/src/components/domain/events/participant-sheet.tsx` and `apps/web/src/components/domain/events/event-manager.tsx`

**Checkpoint**: User Story 2 is complete and independently testable.

---

## Phase 5: User Story 3 — Per-Activity Registration Deadlines, Cap Exemption & Custom Intake Declarations (Priority: P1)

**Goal**: Support staggered per-activity closing deadlines, optional cap-exemption flags for non-competitive showcases (while keeping festival caps strictly enforced on competitive activities), configurable bilingual custom intake prompts (staff-only by default with per-prompt `is_public` opt-in), and mandatory bilingual rules declarations.

**Independent Test**: Close Activity A via past `entries_close_at`, leave Activity B open with a required staff-only choice prompt + a public prompt + mandatory rules checkbox, mark Activity C `counts_toward_cap=False`, and verify deadline blocking (`409`), prompt/declaration validation (`400`), cap enforcement + cap exemption, and zero public leakage of staff-only prompt answers.

### Implementation for User Story 3

- [X] T016 [US3] Update `_split_distinct_modules` in `apps/api/events/services/caps.py` to skip `ActivityModule` instances with `counts_toward_cap=False` while strictly enforcing `max_sports_per_person` and `max_cultural_per_person` on all `counts_toward_cap=True` modules
- [X] T017 [US3] Extend `ActivityModule` write/read validation in `apps/api/events/serializers.py` for `entries_close_at`, `counts_toward_cap`, `intake_prompts` (max 10 prompts, unique `key`, `kind` in `text`/`choice`, `is_public` defaulting `False`), and `rules_declaration_required` / `rules_declaration_text` / `rules_declaration_text_hi`
- [X] T018 [US3] Extend `build_intake_options`, `submit_intake_request`, and approval/auto-add propagation in `apps/api/events/services/intake.py` and `apps/api/events/serializers_intake.py` to emit per-activity `entries_close_at`, `is_registration_closed` (using `effective_close_at = module.entries_close_at or festival.entries_close_at` alongside `festival.public_intake_open` and `module.live_status == UPCOMING`), `counts_toward_cap`, `intake_prompts`, `rules_declaration_*`, and `coordinators[]`; enforce `409 activity_registration_closed`, `400 intake_prompt_required`, `400 invalid_intake_prompt_value` (max 200 chars), and `400 rules_declaration_required`; and copy `custom_intake_responses` & `rules_declaration_accepted_at` onto `EventRegistration`
- [X] T019 [US3] Project `public_intake_responses` (strictly filtering to prompts with `is_public=True`) on public Participant Sheet rows and full `custom_intake_responses` + `rules_declaration_accepted_at` strictly inside `staff_fields` and owner `my-sheet-status` in `apps/api/events/services/participant_sheet.py`, `apps/api/events/services/identity_claims.py`, and `apps/api/events/serializers_sheet.py`
- [X] T020 [P] [US3] Update `apps/web/src/app/[locale]/events/[slug]/register/page.tsx` to show per-activity **Registration Closed** badges (disabling closed activities), per-activity fee tags, bilingual custom intake prompts (text/choice), mandatory rules declaration checkboxes, and cap-exempt badges
- [X] T021 [P] [US3] Add per-activity deadline, `counts_toward_cap` toggle, bilingual `intake_prompts` builder (with `Show publicly` default-off toggle), and `rules_declaration` controls in `apps/web/src/components/domain/events/event-manager.tsx`, and surface `public_intake_responses` (public) & full `custom_intake_responses` (staff) in `apps/web/src/components/domain/events/participant-sheet.tsx` and `apps/web/src/components/domain/events/intake-requests-tab.tsx`
- [X] T022 [US3] Add pytest coverage in `apps/api/events/tests/test_pre_event_fees_and_deadlines.py` for staggered per-activity closing deadlines (`409 activity_registration_closed`), cap enforcement + `counts_toward_cap=False` exemption, required custom prompts & rules declaration validation (`400`), propagation onto `EventRegistration`, and strict non-leakage of `is_public=False` answers on public sheet

**Checkpoint**: All P1 user stories (`US1`–`US3`) are complete and independently verified.

---

## Phase 6: User Story 4 — Community Talent Felicitation Nominations & Explicit Honors Publishing (Priority: P2)

**Goal**: Provide a bilingual self/third-party Talent Felicitation nomination form with EXIF-stripped private proof photo upload, a 5th Event Manager inbox queue with duplicate hints and printable Ceremony Calling Sheet, and a separate explicit Publish-to-Honors action keeping approved honorees private by default and proof photos staff-only forever.

**Independent Test**: Submit a guest nomination with a GPS-EXIF proof photo (`NOM-XXXXXX`), verify EXIF stripped + `/media/private/nominations/` `404` + unauthorized `/proof/` `403`, approve as staff and confirm `is_published_to_honors=False` (not yet public), print `/work/events/<slug]/print-honors`, then explicitly Publish to Honors and verify strictly public-safe fields appear with zero phones or proof photos.

### Implementation for User Story 4

- [X] T023 [US4] Implement `get_nomination_options`, `submit_talent_nomination` (validating `nominations_open`/`nominations_close_at`, phones, category slug, sanitizing optional proof image via `sanitize_private_image`, generating `NOM-XXXXXX`), `list_festival_nominations` (with batched `possible_duplicate_ids`), `review_talent_nomination` (keeping `is_published_to_honors=False` on `APPROVED`, recording masked `HistoryEntry`), `publish_talent_nomination` / `unpublish_talent_nomination` (explicit `EventAward` upsert/toggle with strictly public-safe fields), and `can_view_nomination_proof` in `apps/api/events/services/nominations.py`
- [X] T024 [US4] Add `TalentNomination` serializers, views (`GET .../talent-nominations/options/`, `POST/GET .../talent-nominations/` with `talent_nominations` throttle on POST, `GET /api/v1/talent-nominations/<uuid>/proof/` with `Cache-Control: private, no-store` & `X-Content-Type-Options: nosniff`, `POST .../review/`, `POST .../publish/`, `POST .../unpublish/`), Festival nomination settings validation (`nominations_open`, `nominations_close_at`, `nomination_instructions*`, `nomination_categories` max 30 with unique `[a-z0-9-]` slugs), and URL routes in `apps/api/events/serializers.py`, `apps/api/events/serializers_sheet.py`, `apps/api/events/views_sheet.py`, and `apps/api/events/urls.py`
- [X] T025 [P] [US4] Create public bilingual **Talent Felicitation Nomination Form** component (`apps/web/src/components/domain/events/talent-nomination-form.tsx`, reusing `compressReceiptImage`, self vs third-party toggle, category picker, offline notice, `NOM-XXXXXX` receipt) and route (`apps/web/src/app/[locale]/events/[slug]/nominations/page.tsx`)
- [X] T026 [P] [US4] Create staff **Talent Nominations** review queue panel (`apps/web/src/components/domain/events/talent-nominations-panel.tsx`, with status tabs, duplicate badges, zoomable private proof lightbox, Shortlist/Approve/Reject controls, ceremony order input, and explicit **Publish to Honors** / **Unpublish** toggle) and printable **Ceremony Calling Sheet** route (`apps/web/src/app/[locale]/work/events/[slug]/print-honors/page.tsx`)
- [X] T027 [US4] Expand `apps/web/src/components/domain/events/intake-requests-tab.tsx` into the 5-tab Requests inbox (`Registration Requests`, `Sheet Edit Suggestions`, `"It's Me" Claims`, `Payment Receipts`, `Talent Nominations`), aggregate all 5 pending counts + add Festival Talent Nominations settings in `apps/web/src/components/domain/events/event-manager.tsx`, and add a link to `/events/[slug]/nominations` when `nominations_open` is true
- [X] T028 [US4] Add pytest coverage in `apps/api/events/tests/test_nominations_circulars_coords.py` for guest & signed-in nominations, `409 nominations_closed`, EXIF/GPS stripping, `/media/private/nominations/` `404` block, `/proof/` `403` for anon & unrelated members (`200` for staff & submitter), duplicate hints, approve-stays-private default (`is_published_to_honors=False`), explicit publish/unpublish creating public-safe `EventAward` with zero phones/proof leakage, and masked `HistoryEntry`

**Checkpoint**: User Story 4 is complete and independently verifiable.

---

## Phase 7: User Story 5 — Full-Length Numbered Official Circulars & Activity-Linked Coordinators (Priority: P2)

**Goal**: Let organizers and editors publish full-length numbered bilingual circulars (up to 3,000 chars) with one-tap Copy/Share, and assign coordinators (`प्रभारी`) to specific activities with Call/WhatsApp links strictly gated by explicit `show_phone` opt-in.

**Independent Test**: Publish a 1,500-char circular with number + title and verify full rendering + share text; link two coordinators to two activities (one `show_phone=True`, one `show_phone=False`) and confirm each activity shows its coordinator with zero phone exposure when `show_phone=False`.

### Implementation for User Story 5

- [X] T029 [US5] Extend `EventNoticeSerializer`, `EventNoticeWriteSerializer`, `EventInfoContactSerializer`, and festival/module/notice views (`GET/POST /api/v1/festivals/<slug>/notices/`, `PATCH /api/v1/notices/<uuid:notice_id>/`, `GET/PATCH /api/v1/festivals/<slug>/info/`) in `apps/api/events/serializers.py` and `apps/api/events/views.py` to support creating and editing `circular_number` (max 40), `title` / `title_hi` (max 160), widened `text` / `text_hi` (max 3000), and `EventInfo.contacts[]` `village_unit` / `village_unit_hi` / `module_ids` (validated against `festival.modules`, strictly stripping `phone` on public reads unless `show_phone=True`, and surfacing filtered activity `coordinators[]` on module detail & intake options)
- [X] T030 [P] [US5] Upgrade the notices/circulars composer & display cards (`apps/web/src/components/domain/live/notices.tsx`) to support optional circular number, bilingual title, 3,000-character body without truncation, and one-tap **Copy / Share Circular** formatting via `apps/web/src/lib/events/print-share.ts`
- [X] T031 [P] [US5] Upgrade Event Info coordinator editor & public activity coordinator cards (`apps/web/src/components/domain/live/info-view.tsx`, `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx`, and `apps/web/src/app/[locale]/events/[slug]/register/page.tsx`) to assign coordinators to specific activities with bilingual village/unit, enforce default-off `show_phone` opt-in, and render one-tap `tel:` and `https://wa.me/...` buttons strictly when `show_phone === true`
- [X] T032 [US5] Add pytest coverage in `apps/api/events/tests/test_nominations_circulars_coords.py` verifying 3,000-char numbered bilingual circulars (create/edit/list + > 3000 rejected), backward-compatible short notices, activity-linked coordinator filtering, invalid cross-festival `module_id` rejection, and strict `show_phone=False` phone stripping across all public endpoints

**Checkpoint**: All 5 user stories (`US1`–`US5`) are implemented and tested.

---

## Phase 8: Polish, Typed API Client, Bilingual Copy & Full Verification

**Purpose**: Regenerate OpenAPI schema & TypeScript client, finalize 100% EN/HI translations, verify Constitution gates, and run all automated + quickstart validation checks.

- [X] T033 Regenerate OpenAPI schema & TypeScript client (`& "C:\Program Files\Git\bin\bash.exe" scripts/api-schema.sh`), export all new Spec 028 generated types (`FeeBillingBasisEnum`, `EntryPaymentDisplayStatusEnum`, `TalentNominationStatusEnum`, nomination & fee summary types) in `packages/api-client/src/index.ts`, and wire generated-type wrappers in `apps/web/src/lib/events/sheet-api.ts`
- [X] T034 [P] Add complete plain-language English and Hindi translations (100% key parity) for all Spec 028 flows (per-game fees & balance summary, printable public/staff lists & WhatsApp share copy, staggered deadlines, custom intake prompts & rules declaration, talent nominations form/inbox/calling sheet, official circulars, activity coordinators) in `apps/web/messages/en.json` and `apps/web/messages/hi.json`
- [X] T034a [P] (Remediation — typography sweep) Audit new `Badge`/`dt` labels using `text-sm` in `apps/web/src/components/domain/events/my-sheet-status-strip.tsx`, `apps/web/src/components/domain/events/payment-receipt-sheet.tsx`, and any new US2–US5 components; upgrade to `text-base` where needed for strict 16 px readability
- [X] T034b [P] (Remediation — pre-existing test flake) Fix `apps/api/events/tests/test_sheet_claims_receipts_admin.py::test_payment_receipts_exif_strip_privacy_and_verification` line 421 (`django.db.utils.OperationalError: the connection is closed` after `org_img.close()` on `FileResponse`) so the `events` pytest suite passes 100%
- [X] T034c [P] (Remediation — env/CI check) Verify `apps/api/accounts/tests/test_account_check.py` and `apps/api/accounts/tests/test_sign_in.py` (`404 /auth/login` observed in `docker-api-1`) under CI/local test env settings and fix only if a real regression exists
- [X] T035 Apply migration `0028_pre_event_fees_nominations` to the target dev DB, run all verification gates (`scripts/check-fixed-names.sh`, `ruff check`, `ruff format --check`, `makemigrations --check --dry-run`, `pytest -q`, `@moc-community/api-client typecheck`, `web check:i18n`, `web test`, `web lint`, `web typecheck`, `web build`), and verify all 5 scenarios in `specs/028-pre-event-fees-lists-nominations/quickstart.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 (or runs in parallel with `T001`–`T002`) — **BLOCKS all User Stories (Phases 3–7)**.
- **Phase 3 (US1, P1 🎯 MVP)**: Depends on Phase 2 (`T003`, `T004`, `T005`).
- **Phase 4 (US2, P1)**: Depends on Phase 3 (`T008` for staff `fee_due` / per-entry `payment_status` on the Staff Check-In Clipboard Sheet); `T013` and `T014` can start in parallel.
- **Phase 5 (US3, P1)**: Depends on Phase 2 (`T003`); coordinates cleanly with US1 on `participant_sheet.py` and `event-manager.tsx`.
- **Phase 6 (US4, P2)**: Depends on Phase 1 (`T001`, `T002`) and Phase 2 (`T003`, `T004`, `T005`). Backend (`nominations.py`) and new frontend pages/panels are fully isolated from US1–US3 until wiring into `intake-requests-tab.tsx` / `event-manager.tsx`.
- **Phase 7 (US5, P2)**: Depends on Phase 2 (`T003`); completely independent of US1–US4 on backend (`EventNotice` / `EventInfo`).
- **Phase 8 (Polish)**: Depends on Phases 3–7 completion. **Contract Sync Note**: Run `T033` (OpenAPI schema regeneration & `packages/api-client` exports) right after completing backend slices (or incrementally per story) so frontend components compile directly against generated types.

### Parallel Opportunities

- **Phase 1 & 2**: `T001`, `T002`, `T004`, `T005` touch separate files and run in parallel around `T003`.
- **Within US1**: `T009`, `T010`, `T011` touch separate frontend files.
- **Within US2**: `T013` (`print-share.ts`) and `T014` (`participant-print-view.tsx`) are isolated new files.
- **Within US3**: `T020` (`register/page.tsx`) and `T021` (`event-manager.tsx`) run in parallel after backend `T016`–`T019`.
- **Within US4 & US5**: `T025` (`talent-nomination-form.tsx`), `T026` (`talent-nominations-panel.tsx`), `T030` (`live/notices.tsx`), and `T031` (`live/info-view.tsx`) are cleanly isolated files.

### Implementation Strategy

1. **MVP Slice (Phases 1–3, `T001`–`T012`)**: Fix per-game/per-entry payment tracking (`EntryPaymentStatus`, multi-game receipts, private fee summaries).
2. **Pre-Event Verification & Deadlines (Phases 4–5, `T013`–`T022`)**: Ship printable 27 Dec Public Verification Lists + Staff Check-In Clipboard Sheets, staggered per-activity deadlines (`23 Dec` vs `25 Dec`), cap exemption, and custom intake prompts/declarations.
3. **Nominations, Circulars & Coordinators (Phases 6–7, `T023`–`T032`)**: Ship Talent Felicitation nominations + Ceremony Calling Sheet + explicit Honors publishing, 3,000-char official circulars, and activity-linked coordinators.
4. **Contract Sync & Full Verification (Phase 8, `T033`–`T035`)**: Lock OpenAPI client types, 100% EN/HI i18n parity, and all automated + live quickstart gates.

---

## Phase 9: Convergence

- [X] T036 CRITICAL: Raise every control in the Event Info coordinator editor to at least 48 px and its text to at least 16 px (including Edit, Add row, Remove row, Save and Cancel, currently `min-h-9` / `min-h-11` with `text-xs` / `text-sm`) in `apps/web/src/components/domain/live/info-view.tsx` per Constitution V, SC-006 (contradicts)
- [X] T037 Apply `effective_close_at = module.entries_close_at or festival.entries_close_at` in `entries_state` and in the `closes_at` value of `join_check` in `apps/api/events/services/eligibility.py`, so member self-join closes at the activity's own deadline and stays open when that deadline is later than the festival's; add pytest coverage for both cases on `who_can_join=MEMBERS` festivals, with staff entry still allowed, per FR-008, SC-003 (contradicts)
- [X] T038 Collect, validate and store required custom intake prompts and the rules declaration when a signed-in member joins: reuse the intake validation in the `createCategoryRegistration` self-join path (`apps/api/events/views.py`, `apps/api/events/serializers.py`), save `custom_intake_responses` and `rules_declaration_accepted_at`, and show the prompts and checkbox in `apps/web/src/components/domain/events/join-panel.tsx` and the pair/team join form in `ModuleDetailClient.tsx`; add pytest coverage per FR-010, US3/AC3, SC-003 (missing)
- [X] T039 Preserve Spec 027 `ParticipantPaymentStatus` `VERIFIED` records when a fee is first set on an existing festival (currently they display as `UNVERIFIED`), and make approval of a pending pre-028 receipt cover every activity it was submitted for, in `apps/api/events/services/payment_receipts.py`; do not mark activities entered later as paid; add pytest coverage per FR-002, edge case "Legacy festival-level payment records" (contradicts)
- [X] T040 Return `409 billing_basis_change_confirmation_required` when a change to a module's `fee_billing_basis_override` alters its effective billing basis while verified `EntryPaymentStatus` rows exist for it, unless confirmed, in `ModuleDetailUpdateDeleteView` (`apps/api/events/views.py`), and show the existing confirmation dialog for it in `apps/web/src/components/domain/events/event-manager.tsx`; add pytest coverage per FR-001, edge case "Mixed Singles + Doubles" (contradicts)
- [X] T041 Add a visible link to `/events/[slug]/nominations` on the public event page (`apps/web/src/app/[locale]/events/[slug]/FestivalHubClient.tsx`) while nominations are open and not past `nominations_close_at` per US4/AC1, T027 (missing)
- [X] T042 Show the bilingual fee instructions on `apps/web/src/app/[locale]/events/[slug]/register/page.tsx`, and the activity's fee (or Free) with those instructions on `ModuleDetailClient.tsx` per FR-001, US1/AC1 (partial)
- [X] T043 Add the festival's dates and venue to the participant sheet festival payload (`apps/api/events/services/participant_sheet.py`, `apps/api/events/serializers_sheet.py`), keep them in the public offline copy, and print them in the header of `apps/web/src/components/domain/events/participant-print-view.tsx` per FR-005, US2/AC1 (partial)
- [X] T044 Pass a localized verification deadline as `deadlineLabel` to `formatWhatsAppVerificationNotice` from `apps/web/src/components/domain/events/participant-print-view.tsx`, exposing the needed date on the public sheet payload, per US2/AC4 (partial)
- [X] T045 Publish honours correctly in Hindi in `publish_talent_nomination` (`apps/api/events/services/nominations.py`): stop using the category label as the Hindi achievement title, publish the Hindi nominee name, and do not cut achievement titles (160) or names (150) to 120 characters; add pytest coverage per FR-013, US4/AC3 (partial)
- [X] T046 Keep a published honour in step with its nomination in `apps/api/events/services/nominations.py` and the award delete view: update the linked `EventAward` when ceremony order or linked member changes, and clear `is_published_to_honors` when the award is deleted; add pytest coverage per US4/AC4, FR-013 (partial)
- [X] T047 Let staff link a nominee to a member profile and see which nominations are possible duplicates (reference code and status, side by side) in `apps/web/src/components/domain/events/talent-nominations-panel.tsx`, using the existing `linked_member_id` and `possible_duplicate_ids` API fields, per US4, edge case "Talent nomination privacy & duplicates" (partial)
- [X] T048 Pass the signed-in member's own per-entry payment status from `my-sheet-status` into `apps/web/src/components/domain/events/payment-receipt-sheet.tsx` so their paid entries are disabled and excluded from "select all unpaid" and the expected total, without exposing other people's status, per US1/AC2, FR-003 (partial)
- [X] T049 Show the closing date and time with the closed status in `apps/web/src/components/domain/events/join-panel.tsx`, and on `register/page.tsx` when the festival's own deadline closed the activity, per US3/AC4 (partial)
- [X] T050 Show each custom prompt's English or Hindi label, and the choice label, instead of the raw key and value in `apps/web/src/components/domain/events/intake-requests-tab.tsx` per US3/AC3, FR-016 (partial)
- [X] T051 Make the API and web form agree on `CORRECTION` requests: skip the required-prompt and rules-declaration checks for them in `submit_intake_request` (`apps/api/events/services/intake.py`), as `register/page.tsx` already does, while still validating any answers supplied; add pytest coverage per FR-010 (partial)
- [X] T052 Fix the file clean-up in `apps/api/events/tests/test_nominations_circulars_coords.py::test_us4_guest_and_member_nominations_proof_privacy_and_exif`, which fails on Windows with `WinError 32` because the test client sets `file_to_stream` to `None` and the proof files are never closed (read `streaming_content` to the end, then close), and re-run the full `events` suite per T034b, T035 (partial)
- [X] T053 [P] Label the fifth Requests inbox tab "Talent Nominations" in both languages instead of reusing `callingSheetTitle` in `apps/web/src/components/domain/events/intake-requests-tab.tsx`, `apps/web/messages/en.json` and `apps/web/messages/hi.json` per US4/AC3 (partial)
- [X] T054 [P] Type `ActivityModule.coordinators` as `PublicCoordinatorOption[]` with `extend_schema_field` in `apps/api/events/serializers.py`, regenerate the client with `just api-schema`, and remove the `as unknown as` cast in `ModuleDetailClient.tsx` per plan: typed API client (partial)

## Phase 10: Convergence

- [X] T055 CRITICAL: Raise the join controls to at least 48 px and their text to at least 16 px: in `apps/web/src/components/domain/events/join-panel.tsx` the shared `box` / `quiet` styles (`text-sm` currently overrides the added `text-base`, so "Entries closed on …" shows at 14 px), the error line and the Undo button (`min-h-11`); in `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx` the join form that holds the Spec 028 questions (labels, inputs, selects, "Add teammate", the remove button, Submit and Cancel) and the `regMessage` / `regError` boxes per Constitution V, FR-016, SC-006 (contradicts)
- [X] T056 Refuse saved-team entries and squad changes by a team manager once `effective_entries_close_at(category.module)` has passed, in `_need` in `apps/api/events/services/team_entries.py`, and return the same answer in `entries_open` from `CategoryTeamEntryView` in `apps/api/events/views_teams.py`; keep the Organizer exception, and keep managers able to enter on events where staff enter people (so do not reuse `entries_state` as it is); add tests for the activity's deadline, the event's deadline and the Organizer exception per FR-008, SC-003 (partial)
- [X] T057 Collect, validate and store required custom intake prompts and the rules declaration when a team manager enters a saved team: accept them in `TeamEntryInputSerializer`, call `validate_module_intake_extras` from the team entry path and save the answers and acceptance time on the `EventRegistration` (`apps/api/events/services/team_entries.py`, `apps/api/events/views_teams.py`), regenerate the client with `just api-schema`, and show the shared `intake-extras-fields.tsx` fields and translated errors on `apps/web/src/app/[locale]/work/teams/enter/[categoryId]/page.tsx`; do not block Organizers, and add tests per FR-010, SC-003 (partial)
- [X] T058 Show a bilingual **Registration Closed** status with the closing date and time for an activity past its effective deadline, whatever `who_can_join` is, on its card on the event page (`apps/web/src/components/domain/ModuleCard.tsx`, `apps/web/src/app/[locale]/events/[slug]/FestivalHubClient.tsx`) and on the activity page (`ModuleDetailClient.tsx`), where the participants box must stop saying "Entries are still open" (`events.participantsFirst.openBody`) while still allowing corrections; add both languages to `apps/web/messages/en.json` and `apps/web/messages/hi.json` per US3/AC4 (partial)
- [X] T059 Treat `ceremony_order` 0 as "not set" on the calling sheet (`apps/web/src/app/[locale]/work/events/[slug]/print-honors/page.tsx`) and on the review card (`apps/web/src/components/domain/events/talent-nominations-panel.tsx`), so people without an order come after ordered ones and never print as "0"; put the sort in `apps/web/src/lib/events/` with a test per US4/AC4 (partial)

## Phase 11: Convergence

- [X] T060 CRITICAL: Raise each activity's group count and "Closed on …" / closing time line from `text-sm` (14 px) to at least 16 px on the public registration form (`apps/web/src/app/[locale]/events/[slug]/register/page.tsx`, the line that uses `closedOnLabel` / `closesAtLabel`) per Constitution V, FR-016, SC-006 (contradicts)
- [X] T061 Keep per-entry payments when two unpaired players become a pair: before the old entries are deleted or withdrawn, move their `EntryPaymentStatus` rows and `PaymentReceiptTarget` links to the pair's `EventRegistration`, each still under its own player, so a verified payment stays verified and a pending receipt can still be approved for the right entry. Use one shared helper for all three routes: `combine_pair` in `apps/api/events/services/intake.py`, `_pair_registrations_in_place` in `apps/api/events/services/participant_sheet.py`, and the Excel import's pair creation in `apps/api/events/services/registration_excel.py`. Add tests for both billing bases on every route, including approving a pending receipt after pairing, per FR-002, SC-001, Edge Cases: billing basis (partial)
- [X] T062 Keep custom answers and the rules acceptance when two unpaired players become a pair, in the same three routes as T061: carry over both players' `custom_intake_responses`, put a partner's differing answer in the staff-only notes in readable form, and set `rules_declaration_accepted_at` only when both players accepted. When a guest profile is merged and a duplicate entry is removed (`apps/api/accounts/services/guests.py`), fill the kept entry's empty answers and acceptance from the removed one. Add tests, including one that staff-only answers do not reach the public Participant Sheet, per FR-010, FR-017, US3/AC3 (partial)
- [X] T063 Show a clear offline notice in both languages, and make the button usable again, when a member joins, withdraws or enters a saved team without internet: handle a failed connection in `apps/web/src/components/domain/events/join-panel.tsx`, in the join form in `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx`, and in `apps/web/src/app/[locale]/work/teams/enter/[categoryId]/page.tsx`, keeping what the person typed, per Edge Cases: offline access (partial)

## Phase 12: Convergence

- [X] T064 Stop a per-entry payment from marking a different game as paid when staff move an entry to another activity: in the category move of the direct edit and of the approved suggestion (`apps/api/events/services/participant_sheet.py`), when the new category belongs to another module, the entry must show the new game's fee as unverified, and the earlier `EntryPaymentStatus` details (game, amount, receipt) must stay readable to staff in the payment note so they can verify it by hand. A move inside the same activity keeps its payment. Add tests for both billing bases and both move routes per FR-002, US1/AC3 (contradicts)
- [X] T065 Keep a per-entry payment when a withdrawn person enters the same category again: use `move_payments` from `apps/api/events/services/pairing.py` to move the withdrawn entry's `EntryPaymentStatus` rows and receipt links to the new entry on every route that creates one: member join and staff add (`apps/api/events/views.py`), public sign-up approval (`apps/api/events/services/intake.py`), saved team entry (`apps/api/events/services/team_entries.py`) and Excel import (`apps/api/events/services/registration_excel.py`). Add tests, including that another person's payment never moves, per FR-002, SC-001 (partial)
- [X] T066 Clear `rules_declaration_accepted_at` when an entry moves to a different activity, and keep the old activity's answers and acceptance readable in the staff-only notes, in the same two move routes as T064 (`apps/api/events/services/participant_sheet.py`); a move inside the same activity keeps both. Add tests, including one that the answers do not reach the public Participant Sheet, per FR-010, FR-017 (partial)
- [X] T067 On the "My entries" card (`apps/web/src/components/domain/events/my-entries-card.tsx`), when "Undo" is refused because the activity has required questions or rules, show a plain message in both languages with a button to that activity's page, where the join form asks them, per FR-010, US3/AC3 (partial)

## Phase 13: Convergence

- [X] T068 Carry payments when an automatically added sign-up is merged into another member in `merge_request` (`apps/api/events/services/intake.py`): move per-activity and per-entry payment statuses, receipt targets and pending receipts, claims and suggestions to that member, including when the member already has the same entry; test VERIFIED and PENDING under both billing bases, and approving the receipt after the merge per FR-002 (partial)
- [X] T069 Stop an edit form opened earlier from undoing a payment approval: send only the changed fields from `apps/web/src/components/domain/events/admin-direct-edit-sheet.tsx`, and have the API refuse an out-of-date payment change with a clear bilingual message; test that a name fix saved after an approval leaves the entry VERIFIED per FR-002 (contradicts)
- [X] T070 Make a pair or team member known only by `guest_name` payable: the server's expected fee and receipt targets (`apps/api/events/services/payment_receipts.py`) count linked members only while the web total counts everyone, so amounts disagree and that partner stays UNVERIFIED for good; use the same count on both sides, let staff record that person's payment, and test upload, approval and balance per FR-002, FR-003 (partial)
- [X] T071 Keep a pending or verified per-entry payment traceable when its entry is removed under per-entry billing (`remove_registration` in `apps/api/events/services/draws.py`): warn staff before removal, never create a payment status with no entry on approval, and test removal followed by adding the person again per FR-002 (partial)
