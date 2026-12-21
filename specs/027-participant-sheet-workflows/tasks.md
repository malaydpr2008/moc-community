# Tasks: Participant Sheet Bilingual Search, Partner Matching, Identity Claims, Payment Receipts & Direct Admin Edits

**Input**: Design documents from `/specs/027-participant-sheet-workflows/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/api-and-ui.md`, `quickstart.md`

**Tests**: Included per Constitution Verification Gates (privacy-sensitive changes MUST include automated tests confirming private fields, receipts, and payment statuses never leak publicly or bypass RBAC).

**Organization**: Tasks are grouped by user story (P1 → P2) so each story is independently implementable and testable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`–`[US6]`) for story phases only; Setup, Foundational, and Polish phases omit story labels
- Every task includes exact file paths and verbatim data/validation constraints from `data-model.md` and `contracts/api-and-ui.md`

---

## Phase 1: Setup (Security, Throttling & Audit Guardrails)

**Purpose**: Hard infrastructure and privacy guards needed before storing private payment receipts or logging new audit entries.

- [X] T001 Block direct public static access to `/media/private/*` (`handle /media/private/* { respond 404 }`) before `handle_path /media/*` in `infra/docker/Caddyfile.prod`
- [X] T002 [P] Block direct `/media/private/*` serving with `404` before `static(settings.MEDIA_URL, ...)` in `DEBUG` mode in `apps/api/config/urls.py`
- [X] T003 [P] Add DRF throttle rates (`identity_claims: "15/hour"`, `payment_receipt_upload: "10/hour"`) and `SPECTACULAR_SETTINGS.ENUM_NAME_OVERRIDES` (`IdentityClaimStatusEnum`, `PaymentReceiptStatusEnum`, `ParticipantPaymentStatusEnum`) in `apps/api/config/settings/base.py`
- [X] T004 [P] Add `"payment_note"` and `"verification_note"` to `PRIVATE_FIELDS` masking set in `apps/api/core/history.py`

---

## Phase 2: Foundational (Database Models, Migrations & Shared Helpers)

**Purpose**: Additive database schema changes, migrations, RBAC helper, and hardened guest-merge service that block all user stories.

**⚠️ CRITICAL**: Complete this phase before beginning any user story implementation.

- [X] T005 Add optional Hindi twin fields `full_name_hi` (`CharField(max_length=150, blank=True, default="")`) and `village_unit_hi` (`CharField(max_length=120, blank=True, default="")`) to `MemberProfile` in `apps/api/accounts/models.py` and generate additive migration `apps/api/accounts/migrations/0008_bilingual_participant_fields.py`
- [X] T006 Add `Team.name_hi` (`CharField(max_length=120, blank=True, default="")`), make `RegistrationEditSuggestion.registration` nullable (`on_delete=models.SET_NULL, null=True, blank=True`), and create `IdentityClaimRequest` (`reference_code` max 20 unique `CLM-XXXXXX`, `verification_note` max 500, `status` `PENDING`/`APPROVED`/`REJECTED`, `review_note` max 300, partial unique pending constraint on `(requester, target_guest)`), `PaymentReceipt` (`reference_code` max 20 unique `PAY-XXXXXX`, `image` under `private/receipts/<festival_id>/<uuid>.jpg`, `image_content_type` max 40, `amount_text` max 40, `transaction_note` max 300, `submitter_name` max 150, `submitter_phone` max 20, `status` `PENDING`/`VERIFIED`/`REJECTED`, `review_note` max 300), `PaymentReceiptTarget` (`participant_name_snapshot` max 150, `participant_name_hi_snapshot` max 150, unique `(receipt, member)` when `member__isnull=False`), and `ParticipantPaymentStatus` (`status` `UNVERIFIED`/`PENDING`/`VERIFIED`/`REJECTED`, `note` max 300, `version`, `field_updated_at`, unique `(festival, member)`) in `apps/api/events/models.py` and generate additive migration `apps/api/events/migrations/0027_sheet_workflows.py`
- [X] T007 [P] Add strict global Site Admin RBAC helper `is_global_admin(member)` (`RoleAssignment.Role.ADMIN` with `scope_festival_id__isnull=True, scope_module_id__isnull=True`) in `apps/api/events/permissions.py`
- [X] T008 [P] Harden `merge_guest_into_profile` in `apps/api/accounts/services/guests.py` to copy missing `full_name_hi` and `village_unit_hi` (preserving Devanagari `guest.full_name` into `target.full_name_hi` when target has English `full_name` and blank `full_name_hi`) and transfer `Follow`, `RegistrationRequest.matched_member`, `RegistrationEditSuggestion`, `EventFeedbackNote`, `EventAward`, `LastingTeamPlayer`, `PaymentReceiptTarget`, and `ParticipantPaymentStatus` (preserving `VERIFIED` status if either profile is verified) without duplicates

**Checkpoint**: Migrations apply cleanly (`makemigrations --check --dry-run` passes) and shared RBAC/merge foundations are ready.

---

## Phase 3: User Story 1 — Bilingual English & Hindi Participant Sheet, Cross-Script Search & Bilingual Excel Import/Export (Priority: P1) 🎯 MVP

**Goal**: Store and render English + Hindi participant names, villages, and team labels with automatic language fallback, cross-script search in either locale, combined EN+HI Excel import, and a duplicate-safe Translation Sheet export + `enrich` import workflow.

**Independent Test**: Import bilingual EN+HI rows (both via combined sheet and via `mode=translation` + `mode=enrich` without creating duplicates), include one Hindi-only row and one English-only row, switch between EN and HI site views, and search in both scripts to verify fallback display and 100% cross-script search parity.

### Implementation for User Story 1

- [X] T009 [US1] Extend `build_festival_participant_sheet`, `_validate_and_normalize_changes`, `_snapshot_registration`, `_live_values_for_staff`, `_refresh_team_name_after_member_rename`, and `approve_edit_suggestion` in `apps/api/events/services/participant_sheet.py` to emit `player_name_hi`, `partner_team_hi`, `village_unit_hi`, `members[].display_name_hi`, `members[].village_unit_hi`, and `filters.village_options`, match `?q=` and `?village=` across both EN and HI fields, and allow suggesting/approving `full_name_hi` (max 150) and `village_unit_hi` (max 120)
- [X] T010 [US1] Update Participant Sheet serializers (`ParticipantSheetFiltersSerializer`, `ParticipantSheetMemberPublicSerializer`, `ParticipantSheetStaffMemberSerializer`, `ParticipantSheetRowSerializer`, `RegistrationEditSuggestionStaffSerializer`) in `apps/api/events/serializers_sheet.py` to include the additive bilingual EN/HI fields while strictly stripping staff fields for non-staff callers
- [X] T011 [P] [US1] Extend Excel export & guided template in `apps/api/events/services/excel_io.py`, `apps/api/events/services/registration_excel.py` (`build_registration_template_workbook`), and `apps/api/events/views_ops.py` to support `mode=translation` (staff-only workbook with `Registration ID`, `Member ID`, `Serial No`, `Game / Activity`, `Category`, `Player Name (EN)`, `Player Name (HI)`, `Village / Unit (EN)`, `Village / Unit (HI)`, `Partner / Team (EN)`, `Partner / Team (HI)`, `Mobile No.`), optional `?bilingual=1` columns on `public`/`staff` exports (preserving default legacy headers), and optional `Player Name (HI)` / `Village / Unit (HI)` columns + bilingual instructions in the guided registration template
- [X] T012 [US1] Extend registration Excel preview & commit in `apps/api/events/services/registration_excel.py` and `apps/api/events/views_ops.py` to parse combined bilingual EN+HI columns (including dual English + Hindi header pairs in one sheet), automatically move existing Devanagari `full_name`/`village_unit`/`team.name` into `*_hi` when an English counterpart is supplied, and support `mode=enrich` matching existing festival participants by `Registration ID` → `Member ID` → `Mobile No.` + category → `Serial No` + category without creating duplicates (flagging unmatched/ambiguous rows in preview)
- [X] T013 [P] [US1] Update `apps/web/src/components/domain/events/participant-sheet.tsx` and `apps/web/src/components/domain/events/suggest-edit-sheet.tsx` to display locale-aware primary names/villages/partners with automatic EN↔HI fallback, render localized `filters.village_options` matching against both `village_unit` and `village_unit_hi`, filter client-side search across both EN and HI scripts, preserve public-safe bilingual fields in `toPublicOfflineSnapshot`, and allow editing optional English & Hindi name/village fields in the Suggest Edit drawer
- [X] T014 [P] [US1] Add Translation Sheet download (`mode=translation`) and "Update bilingual translations (no new duplicates)" `mode=enrich` toggle with preview status badges in `apps/web/src/lib/events/ops-api.ts` and `apps/web/src/components/domain/events/registration-excel-panel.tsx`
- [X] T015 [P] [US1] Update bilingual Excel format guide (combined EN+HI columns + Translation Sheet enrich workflow) in `D:\Bhattmewara_event\00_docs\EXCEL_IMPORT_FORMAT_GUIDE.md`
- [X] T016 [US1] Add pytest coverage for bilingual display fallback, cross-script `?q=` search, EN/HI edit suggestions, combined bilingual import, `mode=translation` export, and duplicate-safe `mode=enrich` import in `apps/api/events/tests/test_participant_sheet_and_feedback.py` and `apps/api/events/tests/test_registration_excel.py`

**Checkpoint**: User Story 1 (MVP) is complete and independently verifiable end-to-end.

---

## Phase 4: User Story 2 — Guided Doubles Partner Matching & Mutual Match Highlight (Priority: P1)

**Goal**: Let unpaired Doubles participants pick from other active unpaired participants in the exact same Doubles category (name + village only), enter a custom partner name, or toggle "Looking for a partner"; highlight Mutual Matches for staff and combine pairs atomically in one tap on approval.

**Independent Test**: Submit a mutual partner selection between two unpaired players in the same Doubles category and a custom partner name for a third player; verify Mutual Match highlighting in staff inbox, atomic in-place pairing with reciprocal auto-resolution on approval, and `409` conflict guard if either player is already paired or locked.

### Implementation for User Story 2

- [X] T017 [US2] Extend `submit_edit_suggestion`, `list_festival_edit_suggestions`, and `approve_edit_suggestion` in `apps/api/events/services/participant_sheet.py` to validate `partner_registration_id` (active `needs_partner=True` registration in the exact same unlocked `DOUBLES` category, `!= registration_id`, rejecting self/invalid with `400 self_partner_not_allowed` / `partner_not_available`) and `needs_partner` (bool for `DOUBLES`), compute batched `is_mutual_partner_match` + `partner_target_summary`, and atomically pair both entries in-place on approval (auto-approving any reciprocal mutual pending suggestion, repointing references from the merged registration, preserving EN/HI pair names, and returning `409 partner_no_longer_available` on race/lock conflicts)
- [X] T018 [US2] Add `is_mutual_partner_match` and `partner_target_summary` fields to `RegistrationEditSuggestionStaffSerializer` in `apps/api/events/serializers_sheet.py`
- [X] T019 [P] [US2] Upgrade the partner section of `apps/web/src/components/domain/events/suggest-edit-sheet.tsx` (fed same-category unpaired peers from `apps/web/src/components/domain/events/participant-sheet.tsx`) with a touch-friendly selectable list of available unpaired Doubles partners (bilingual display name + village only, excluding self), a custom partner name input option, and a "Looking for a partner" toggle
- [X] T020 [P] [US2] Display `partner_target_summary` and a prominent **"Mutual Match"** badge (plus clear `partner_no_longer_available` error feedback) in `apps/web/src/components/domain/events/edit-suggestions-panel.tsx`
- [X] T021 [US2] Add pytest coverage for same-category partner selection, cross-category/self rejection, Mutual Match flagging, atomic in-place pairing with reciprocal auto-resolution, custom partner name preservation, and stale-partner `409` conflict handling in `apps/api/events/tests/test_participant_sheet_and_feedback.py`

**Checkpoint**: User Story 2 is complete and independently testable.

---

## Phase 5: User Story 3 — Authenticated Withdrawal Guard & Highlighted Action Controls (Priority: P1)

**Goal**: Require an authenticated signed-in member to request any participant withdrawal (showing staff whether the requester is the player themselves or on-behalf), and give the "Suggest Edit" button unmistakable high-contrast accent color separation on mobile Card View and desktop Sheet View.

**Independent Test**: While signed out, verify the highlighted "Suggest Edit" button stands out clearly, the withdrawal option is gated behind a sign-in link, and direct unauthenticated `withdraw: true` POST returns `401 login_required_for_withdraw`; while signed in, submit a withdrawal and verify staff see the verified member name and self vs on-behalf badge.

### Implementation for User Story 3

- [X] T022 [US3] Enforce authenticated withdrawal guard (`401 login_required_for_withdraw` when `proposed_changes.get("withdraw")` is `True` and `actor is None`) in `submit_edit_suggestion` and compute `is_self_request` in `_build_staff_suggestion_payload` in `apps/api/events/services/participant_sheet.py`, and expose `is_self_request` in `apps/api/events/serializers_sheet.py`
- [X] T023 [P] [US3] Gate the withdrawal checkbox in `apps/web/src/components/domain/events/suggest-edit-sheet.tsx` when `!isSignedIn` with a plain-language sign-in requirement and one-tap `/accounts/moc/login/?next=<current_path>` return link, and handle `401 login_required_for_withdraw` gracefully
- [X] T024 [P] [US3] Display verified requester identity and **"Requested by player themselves"** vs **"Requested on behalf"** badge on withdrawal requests in `apps/web/src/components/domain/events/edit-suggestions-panel.tsx`
- [X] T025 [P] [US3] Upgrade the **"Suggest Edit"** button styling on unlocked rows in both Card View and Sheet View of `apps/web/src/components/domain/events/participant-sheet.tsx` to a high-contrast primary accent treatment (`min-h-12`, accessible contrast in light/dark themes, clearly separated from neutral metadata, secondary buttons, and muted locked rows)
- [X] T026 [US3] Add pytest coverage for unauthenticated `401 login_required_for_withdraw`, authenticated self vs on-behalf withdrawal with `is_self_request`, and regression ensuring non-withdrawal edits remain allowed for guests in `apps/api/events/tests/test_participant_sheet_and_feedback.py`

**Checkpoint**: All P1 user stories (US1–US3) are complete and independently verified.

---

## Phase 6: User Story 4 — "It's Me" Player Identity Claim & Top "My Entries & Status" Strip (Priority: P2)

**Goal**: Allow signed-in community members to tap **"It's Me"** on unclaimed guest rows to request linking their account, let staff review side-by-side and approve atomic guest merges with conflict auto-closure, and display a compact personal **"My Entries & Status"** strip at the top of the Participant Sheet for signed-in members.

**Independent Test**: Sign in as an unlinked member, tap "It's Me" on an unclaimed guest row with an optional private verification note, see "Claim Pending" in the top status strip, approve as staff in Event Manager, and verify all registrations merge seamlessly, the row shows "You", and the top strip displays the member's linked entries.

### Implementation for User Story 4

- [X] T027 [US4] Implement `submit_identity_claim`, `list_festival_identity_claims`, `approve_identity_claim`, `reject_identity_claim`, and `build_my_sheet_status` (entries, claims, recent edit suggestions, private payment status & receipts) in `apps/api/events/services/identity_claims.py` (enforcing unclaimed-guest checks, duplicate-pending `409`, atomic `merge_guest_into_profile`, conflicting pending claim auto-rejection, and `HistoryEntry` logging)
- [X] T028 [US4] Add `is_unclaimed_guest`, `is_current_user`, and `has_my_pending_claim` booleans per member row in `apps/api/events/services/participant_sheet.py` and `apps/api/events/serializers_sheet.py` (ensuring `has_my_pending_claim` and `is_current_user` are scoped strictly to the authenticated caller and stripped in offline caches)
- [X] T029 [US4] Add serializers and views for `GET /api/v1/festivals/<slug>/my-sheet-status/`, `GET/POST /api/v1/festivals/<slug>/identity-claims/` (POST throttled `identity_claims`), `POST /api/v1/identity-claims/<uuid:claim_id>/approve/`, and `POST /api/v1/identity-claims/<uuid:claim_id>/reject/` in `apps/api/events/serializers_sheet.py`, `apps/api/events/views_sheet.py`, and `apps/api/events/urls.py`
- [X] T030 [P] [US4] Create the **"It's Me"** confirmation drawer (supporting single or multi-member unclaimed guest selection, optional staff-only verification note, reference code `CLM-XXXXXX` receipt, and sign-in redirect when signed out) in `apps/web/src/components/domain/events/identity-claim-sheet.tsx`
- [X] T031 [P] [US4] Create the compact signed-in **"My Entries & Status"** top strip (displaying linked activities, partner status, pending/approved/rejected claims, private payment verification status with rejection reason & one-tap upload/re-upload trigger, and pending edit suggestions) in `apps/web/src/components/domain/events/my-sheet-status-strip.tsx`
- [X] T032 [P] [US4] Create the staff side-by-side **"It's Me" Claims** review queue panel in `apps/web/src/components/domain/events/identity-claims-panel.tsx`
- [X] T033 [US4] Wire **"It's Me"** button (with `<InfoTip />`), **"You"** badge, **"Claim Pending"** badge, `IdentityClaimSheet`, and `MySheetStatusStrip` into `apps/web/src/components/domain/events/participant-sheet.tsx`
- [X] T034 [US4] Add pytest coverage for "It's Me" claim creation, duplicate/already-claimed `409` guards, side-by-side staff view, atomic merge + conflicting-claim auto-rejection, `my-sheet-status` auth isolation, and zero verification-note leakage in `apps/api/events/tests/test_sheet_claims_receipts_admin.py`

**Checkpoint**: User Story 4 is complete and independently verifiable.

---

## Phase 7: User Story 5 — Private Payment Receipt Screenshot Upload (Single/Family) & Organizer Verification (Priority: P2)

**Goal**: Allow visitors and signed-in members to upload a mobile-compressed offline payment receipt screenshot covering one or multiple family participants in the same event; strip EXIF/GPS metadata, store privately, enforce zero public exposure of images or payment status, and provide a zoomable staff approval/rejection inbox in the Event Manager.

**Independent Test**: Upload a receipt screenshot covering 2 family members while signed out, verify EXIF/GPS is stripped, direct `/media/private/...` returns `404`, unauthorized `/api/v1/payment-receipts/<id>/image/` returns `403`, public sheet has zero payment data, and staff can inspect, verify (marking both family members `VERIFIED` privately), or reject with a reason.

### Implementation for User Story 5

- [X] T035 [US5] Implement `sanitize_receipt_image` (validating `JPEG`/`PNG`/`WEBP`, max 5 MB, applying `ImageOps.exif_transpose`, max 2000 px downscale, and re-encoding clean RGB JPEG with zero EXIF/GPS purely in memory via `BytesIO` → `ContentFile` before persisting so corrupt files never touch disk), `submit_payment_receipt` (1..20 festival registrations/members; when `member_ids` omitted, defaulting to `[reg.member]` for solo, all linked `team.members` for Doubles/Team, or a `registration`-linked `PaymentReceiptTarget(member=None)` fallback for guest-only teams; generating `PAY-XXXXXX` and updating `ParticipantPaymentStatus` to `PENDING` without downgrading `VERIFIED`), `list_festival_payment_receipts`, `approve_payment_receipt`, `reject_payment_receipt`, and `can_view_payment_receipt` in `apps/api/events/services/payment_receipts.py`
- [X] T036 [US5] Add `payment_status` and `payment_note` strictly inside `staff_fields` and `staff_members` (batched 1-query lookup, NEVER emitted when `is_staff_view=False`) in `apps/api/events/services/participant_sheet.py` and `apps/api/events/serializers_sheet.py`
- [X] T037 [US5] Add serializers and views for `POST/GET /api/v1/festivals/<slug>/payment-receipts/` (POST `AllowAny` + `MultiPartParser` + `payment_receipt_upload` throttle returning strictly non-private receipt `{id, reference_code, status, covered_count, created_at}`; GET staff-only), `GET /api/v1/payment-receipts/<uuid:receipt_id>/image/` (`FileResponse` with `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff` gated by `can_view_payment_receipt`), and `POST /api/v1/payment-receipts/<uuid:receipt_id>/approve/` & `/reject/` in `apps/api/events/serializers_sheet.py`, `apps/api/events/views_sheet.py`, and `apps/api/events/urls.py`
- [X] T038 [P] [US5] Create client-side canvas image compression helper `compressReceiptImage` (resizing > 1600 px and compressing large screenshots with safe fallback) in `apps/web/src/lib/events/image-compress.ts` and unit test in `apps/web/src/lib/events/image-compress.test.ts`
- [X] T039 [P] [US5] Create the mobile-friendly **Upload Payment Receipt** drawer (`apps/web/src/components/domain/events/payment-receipt-sheet.tsx`) with camera/gallery picker, client-side compression preview, optional multi-member family participant selector (from the same festival), optional amount & UTR/transaction note, guest submitter name/phone fields when signed out, and `PAY-XXXXXX` confirmation state
- [X] T040 [P] [US5] Create the staff **Payment Receipts** review queue panel (`apps/web/src/components/domain/events/payment-receipts-panel.tsx`) with authenticated image preview + zoomable lightbox modal, covered family participants list, amount/UTR & submitter details, and Approve / Reject-with-reason controls
- [X] T041 [US5] Wire **"Upload Receipt"** action into `apps/web/src/components/domain/events/participant-sheet.tsx` (and one-tap upload/re-upload from `my-sheet-status-strip.tsx`), and expand `apps/web/src/components/domain/events/intake-requests-tab.tsx` into the unified 4-tab Requests inbox (`Registration Requests`, `Sheet Edit Suggestions`, `"It's Me" Claims`, `Payment Receipts`) while aggregating all 4 pending counts into the Requests tab badge in `apps/web/src/components/domain/events/event-manager.tsx`
- [X] T042 [US5] Add pytest coverage for guest & signed-in multi-member receipt uploads, Pillow EXIF/GPS stripping & corrupt/oversized file rejection, `/media/private/` `404` block, permission-checked `/image/` (`403` for anon & unrelated members, `200` for staff, uploader & covered member), zero public payment status leakage, and approve/reject state transitions in `apps/api/events/tests/test_sheet_claims_receipts_admin.py`

**Checkpoint**: User Story 5 is complete and independently verifiable.

---

## Phase 8: User Story 6 — Site Admin Instant Direct Editing Without Approval Queue (Priority: P2)

**Goal**: Give global Site Admins (`is_global_admin`) a direct **"Edit"** action right on the Participant Sheet to save bilingual, public, private, category, partner, status/withdrawal, notes, and payment status edits immediately without creating a pending suggestion—with full privacy-masked audit history and explicit confirmation before structural changes on draw-locked rows.

**Independent Test**: Verify a Festival Organizer gets `can_direct_edit: false` and `403` on direct-edit; verify a Site Admin gets `can_direct_edit: true`, saves bilingual + private + payment + partner edits directly with 0 pending suggestions and a masked `HistoryEntry`, and receives `409 locked_structural_confirmation_required` until confirming structural edits on a draw-locked row.

### Implementation for User Story 6

- [X] T043 [US6] Expose `can_direct_edit` (`is_global_admin(actor)`) and Admin-only `include_withdrawn` query support on `ParticipantSheetResponse` (silently ignored for non-Admins so Site Admins can inspect and restore withdrawn rows), and implement `direct_edit_participant_sheet_row` in `apps/api/events/services/participant_sheet.py` supporting atomic updates to member fields (EN/HI name & village, private fields), team names (EN/HI), registration fields (category, status including withdraw & restore, seed, needs_partner, requested_partner_name, optional instant `partner_registration_id` pairing, notes), and `ParticipantPaymentStatus`, enforcing `409 locked_structural_confirmation_required` on draw-locked category moves or withdrawals unless `confirm_locked_structural=True`, and logging `HistoryEntry("event.participant.direct_edited")` via `core.history.diff`
- [X] T044 [US6] Add `AdminDirectEditSerializer`, `AdminDirectEditResponseSerializer` (`{ registration_id, category_id, status, updated }`), and `PATCH /api/v1/festivals/<slug>/participant-sheet/<uuid:registration_id>/direct-edit/` view (strictly gated by `IsAuthenticatedMember` + `is_global_admin`, returning `403` for Organizers and all non-Admin roles) in `apps/api/events/serializers_sheet.py`, `apps/api/events/views_sheet.py`, and `apps/api/events/urls.py`
- [X] T045 [P] [US6] Create the **Site Admin Direct Edit** drawer (`apps/web/src/components/domain/events/admin-direct-edit-sheet.tsx`) prefilled with current bilingual, public, staff, partner, status (withdraw/restore), and payment fields (with member selector on multi-member rows and an explicit confirmation warning checkbox when changing category or withdrawing on a draw-locked entry)
- [X] T046 [US6] Wire direct **"Edit"** row action (shown strictly when `data.can_direct_edit === true`, active even on draw-locked rows), Site Admin **"Show withdrawn"** filter toggle (`include_withdrawn=1`), and `AdminDirectEditSheet` into `apps/web/src/components/domain/events/participant-sheet.tsx`
- [X] T047 [US6] Add pytest coverage for strict Site Admin RBAC (`403` for anon, Member, Scorer, Member Manager, and Festival Organizer), immediate bilingual/private/partner/payment saves with 0 pending suggestions, `HistoryEntry` private-field masking, and draw-locked `409 locked_structural_confirmation_required` + confirmed override in `apps/api/events/tests/test_sheet_claims_receipts_admin.py`

**Checkpoint**: All 6 user stories (US1–US6) are implemented and tested.

---

## Phase 9: Polish, Typed API Client, Bilingual Copy & Full Verification

**Purpose**: Regenerate OpenAPI contract & typed frontend client, finalize 100% EN/HI translations, verify Constitution gates, and run end-to-end validation.

- [X] T048 Regenerate OpenAPI schema and TypeScript client (`& "C:\Program Files\Git\bin\bash.exe" scripts/api-schema.sh`), export all new Spec 027 generated types in `packages/api-client/src/index.ts`, and wire generated-type wrappers for sheet, claims, my-status, payment receipts, and direct admin edit in `apps/web/src/lib/events/sheet-api.ts`
- [X] T049 [P] Add complete plain-language English and Hindi translations (100% key parity) for all Spec 027 flows (bilingual sheet labels, partner picker & Mutual Match, login-gated withdraw, "It's Me" claims & My Entries strip, payment receipt upload & inbox, Site Admin direct edit, Translation Sheet import/export) in `apps/web/messages/en.json` and `apps/web/messages/hi.json`
- [X] T050 Run all verification gates (`scripts/check-fixed-names.sh`, `ruff check`, `ruff format --check`, `makemigrations --check --dry-run`, `pytest -q`, `@moc-community/api-client typecheck`, `web check:i18n`, `web test`, `web lint`, `web typecheck`, `web build`) and execute the end-to-end scenarios in `specs/027-participant-sheet-workflows/quickstart.md` against the local dev stack

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 (or T005–T008 can run alongside T001–T004) — **BLOCKS all User Stories (Phases 3–8)**.
- **Phase 3 (US1, P1 🎯 MVP)**: Depends on Phase 2 (`T005`, `T006`).
- **Phase 4 (US2, P1)**: Depends on Phase 2 (`T006`) and shares `participant_sheet.py` / `suggest-edit-sheet.tsx` with US1 (sequence cleanly after `T009`/`T013`).
- **Phase 5 (US3, P1)**: Depends on Phase 2 (`T006`) and coordinates edits in `participant_sheet.py`, `suggest-edit-sheet.tsx`, `edit-suggestions-panel.tsx`, and `participant-sheet.tsx`.
- **Phase 6 (US4, P2)**: Depends on Phase 2 (`T006`, `T008`). Backend (`identity_claims.py`) is independent of US2/US3.
- **Phase 7 (US5, P2)**: Depends on Phase 1 (`T001`–`T004`) and Phase 2 (`T006`). Backend (`payment_receipts.py`) and `image-compress.ts` are independent of US4, then integrate into `participant-sheet.tsx`, `my-sheet-status-strip.tsx`, and `intake-requests-tab.tsx`.
- **Phase 8 (US6, P2)**: Depends on Phase 2 (`T006`, `T007`) and Phase 7 (`ParticipantPaymentStatus` helper).
- **Phase 9 (Polish)**: Depends on Phases 3–8 completion. **Contract Sync Note**: Execute `T048` (OpenAPI schema regeneration, `packages/api-client/src/index.ts` exports, and `apps/web/src/lib/events/sheet-api.ts` typed wrappers) immediately after completing all backend endpoints (`T009`–`T012`, `T017`–`T018`, `T022`, `T027`–`T029`, `T035`–`T037`, `T043`–`T044`) — or incrementally after each story's backend slice — so every frontend task (`T013`, `T019`, `T023`, `T030`–`T033`, `T039`–`T041`, `T045`–`T046`) compiles directly against generated OpenAPI types without hand-rolled drift.

### Parallel Opportunities

- **Phase 1**: `T001`, `T002`, `T003`, `T004` touch separate files and can be executed in one batch.
- **Phase 2**: `T007` and `T008` are independent of migration files and can run in parallel with model edits.
- **Within US1**: `T011` (Excel export), `T013` (sheet UI), `T014` (Excel panel UI), and `T015` (external Excel guide) touch separate files.
- **Within US4–US6**: Standalone drawers/panels (`identity-claim-sheet.tsx`, `my-sheet-status-strip.tsx`, `identity-claims-panel.tsx`, `image-compress.ts`, `payment-receipt-sheet.tsx`, `payment-receipts-panel.tsx`, `admin-direct-edit-sheet.tsx`) are cleanly isolated new files.

### Implementation Strategy

1. **MVP Slice**: Complete Phases 1–3 (`T001`–`T016`) for bilingual EN/HI sheet display, cross-script search, and duplicate-safe Excel import/export.
2. **Core P1 Hardening**: Complete Phases 4–5 (`T017`–`T026`) for guided Doubles partner matching, login-guarded withdrawals, and highlighted Suggest Edit actions.
3. **Self-Service & Operations (P2)**: Complete Phases 6–8 (`T027`–`T047`) for "It's Me" claims + top personal status strip, private single/family payment receipts, and Site Admin instant direct editing.
4. **Contract Sync & Full Verification**: Complete Phase 9 (`T048`–`T050`) to lock OpenAPI types, 100% EN/HI i18n parity, and all automated + live dev quickstart gates.


---

## Phase 10: Convergence

**Purpose**: Close remaining partial gaps identified during `/speckit-converge` audit against `spec.md`, `plan.md`, `data-model.md`, and `contracts/api-and-ui.md` (0 CRITICAL / 0 Constitution violations).

- [X] T051 Compress oversized receipt images (up to a 25 MB raw browser safety cap) in `apps/web/src/lib/events/image-compress.ts` and `apps/web/src/components/domain/events/payment-receipt-sheet.tsx` *before* enforcing `MAX_RECEIPT_FILE_BYTES` (5 MB) on the compressed result, and add corresponding unit tests in `apps/web/src/lib/events/image-compress.test.ts` per FR-025 (partial)
- [X] T052 Enforce `reg.needs_partner or cleaned_changes.get("needs_partner") is True` when validating `partner_registration_id` in `submit_edit_suggestion` (`apps/api/events/services/participant_sheet.py`) so non-unpaired solo Doubles rows cannot submit stale pair requests (returning `400 partner_not_available`), and add a pytest assertion in `apps/api/events/tests/test_participant_sheet_and_feedback.py` per FR-008 (partial)
- [X] T053 Update server-side `?village=` filtering in `build_festival_participant_sheet` (`apps/api/events/services/participant_sheet.py`) from substring matching to exact case-folded token equality (split on `,`/`/`) across `village_unit`, `village_unit_hi`, and member EN/HI villages, matching the frontend filter, with a substring non-match test in `apps/api/events/tests/test_participant_sheet_and_feedback.py` per FR-003 (partial)
- [X] T054 Add specific bilingual EN/HI messages for invalid `seed_number` (`apps/web/src/components/domain/events/admin-direct-edit-sheet.tsx`), missing receipt image and max-20 family selection limit (`apps/web/src/components/domain/events/payment-receipt-sheet.tsx`, plus checking `village_unit_hi` alongside `village_unit` on the same-village quick-select button), with matching keys in `apps/web/messages/en.json` and `apps/web/messages/hi.json` per FR-034 (partial)
- [X] T055 Return `400 member_not_editable` in `direct_edit_participant_sheet_row` (`apps/api/events/services/participant_sheet.py`) when `payment_status`/`payment_note` is submitted for a guest-only team row with no linked `MemberProfile` (matching `wants_member_update`), with a pytest check in `apps/api/events/tests/test_sheet_claims_receipts_admin.py` per FR-031 (partial)
- [X] T056 Annotate `PaymentReceiptImageView` in `apps/api/events/views_sheet.py` with binary JPEG OpenAPI response schema (`OpenApiTypes.BINARY` / `image/jpeg`) instead of `responses={200: None}` and regenerate `packages/api-client/schema.yaml` and `packages/api-client/src/schema.d.ts` per plan: contracts/api-and-ui.md (partial)


---

## Phase 11: Convergence

**Purpose**: Close remaining minor partial gaps identified during follow-up `/speckit-converge` audit (0 CRITICAL / 0 HIGH).

- [X] T057 Preserve active `/hi` locale prefix on sign-in links (`loginHref`) in `apps/web/src/components/domain/events/suggest-edit-sheet.tsx` and `apps/web/src/components/domain/events/identity-claim-sheet.tsx` so Hindi visitors open `/hi/auth/login?next=...` (passing `lang=hi`) instead of dropping to English `/auth/login` per FR-014 / US4/AC7 / Constitution V (partial)
- [X] T058 Add `"PaymentReceiptStatusEnum": "events.models.PaymentReceipt.Status"` to `SPECTACULAR_SETTINGS["ENUM_NAME_OVERRIDES"]` in `apps/api/config/settings/base.py`, regenerate `packages/api-client/schema.yaml` and `packages/api-client/src/schema.d.ts`, and update `packages/api-client/src/index.ts` to export `components["schemas"]["PaymentReceiptStatusEnum"]` instead of hash-mangled `StatusCdaEnum` per T003 / plan: OpenAPI typed contracts (partial)

## Phase 12: Convergence

- [X] T059 CRITICAL: Stop the service worker keeping private API answers. `apps/web/src/app/sw.ts` uses Serwist `defaultCache`, which stores every same-origin `/api/` GET (staff participant sheet, member status, receipt and proof images) in the `apis` cache for 24 hours, ignores `Cache-Control: no-store`, and is not cleared at sign-out. Never store an `/api/` answer unless the server marks it as public; make the API send `private, no-store` on signed-in and staff answers, including the participant sheet URL shared with the public; delete the old `apis` cache when the new worker activates and at sign-out or user change; keep public pages and queued offline changes working; add automated tests that no private answer is stored or returned offline per FR-026, FR-035, Constitution II, Spec 028 FR-017 (contradicts)
- [X] T060 Let the person uploading a receipt choose which people of a pair or team it covers in `apps/web/src/components/domain/events/payment-receipt-sheet.tsx` (send the existing `member_ids`), with the expected total following the choice, so one partner paying their own share does not mark both as paid on approval; add tests for the signed-in and signed-out forms per FR-024, Edge Case "Multi-member (Doubles/Team) rows" (partial)
- [X] T061 Check for an existing active entry before restoring a withdrawn one, in both the direct edit and `PATCH /registrations/<id>/` paths: a solo duplicate now gives a 500 and a doubles entry whose person is already in another pair is restored as a second active entry; return a 409 with a code translated in English and Hindi, and add tests per FR-031 (partial)
- [X] T062 Prevent duplicates when an "It's Me" claim is approved in `merge_guest_into_profile` (`apps/api/accounts/services/guests.py`): a guest's solo doubles entry when the member is already in a pair there, and a guest and member in the same team; keep payments and history, and add tests per FR-022 (partial)
- [X] T063 Stop `apps/web/src/components/domain/events/admin-direct-edit-sheet.tsx` saving the calculated age back as `approx_age`, which then hides a corrected date of birth; let a known date of birth win over `approx_age` on the sheet, and add tests per FR-031 (partial)

## Phase 13: Convergence

- [X] T064 Stop spec 027 screens showing the server's raw error code (the API sends `detail` equal to `code`, for example `category_full`) instead of a translated message: map every code the service can return to an English and Hindi message, and use a translated generic message for anything else, never `res.error`. This covers `admin-direct-edit-sheet.tsx` (`already_registered_in_target`, `category_full`, `category_not_found`, `incompatible_entry_type`, `partner_not_available`, `partner_no_longer_available`, `member_not_editable`, `invalid_email`, `invalid_gender`, `invalid_approx_age`, `field_too_long`, `invalid_target_member`, `target_member_required`, `registration_not_found`), `identity-claim-sheet.tsx` (`target_not_found`, `login_required`, 429 rate limit), `identity-claims-panel.tsx` (`claim_not_found`), `payment-receipts-panel.tsx` (`receipt_not_found`), `edit-suggestions-panel.tsx`, `suggest-edit-sheet.tsx`, `payment-receipt-sheet.tsx` and the sheet load error in `participant-sheet.tsx`, with matching keys in `apps/web/messages/en.json` and `apps/web/messages/hi.json` per FR-034 (partial)
- [X] T065 Make the staff review panels `identity-claims-panel.tsx`, `payment-receipts-panel.tsx` and `edit-suggestions-panel.tsx` say clearly in English and Hindi that loading and approving or rejecting need a connection when the device is offline (use `orOffline` from `src/lib/connection.ts` or the sync status), instead of the generic "could not load" or "action failed" message per Edge Case "Offline connectivity", FR-034 (partial)
