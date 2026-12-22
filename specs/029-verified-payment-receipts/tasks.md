# Tasks: Verified Online Payment Receipts, Reconciliation & Offline Fee Verification Register

**Input**: Design documents from `/specs/029-verified-payment-receipts/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/api-and-ui.md`, `quickstart.md` (and Spec 028 `events/0028_pre_event_fees_nominations.py` applied)

**Tests**: Included per Constitution Verification Gates (automated RBAC and privacy tests confirming zero anonymous receipt exposure, strict Organizer/Admin revocation & reconciliation isolation, and Member Manager fee-register access).

**Organization**: Tasks are grouped by user story (`US1`–`US3`, P1 → P2) so each story is independently implementable and testable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`–`[US3]`) for story phases only; Foundational and Polish phases omit story labels
- Every task includes exact file paths and verbatim data/validation constraints from `data-model.md` and `contracts/api-and-ui.md`

---

## Phase 1: Foundational (Additive Schema Migration)

**Purpose**: Additive fields on `PaymentReceipt` and `PaymentReceiptTarget` required by all three user stories.

**⚠️ CRITICAL**: Complete this phase before beginning any user story implementation.

- [X] T001 Extend `PaymentReceipt` (`Status.VOIDED = "VOIDED", "Voided / Revoked"`, `verified_amount = PositiveIntegerField(null=True, blank=True)`, `voided_by = ForeignKey(MemberProfile, SET_NULL, null=True, blank=True, related_name="voided_payment_receipts")`, `voided_at = DateTimeField(null=True, blank=True)`, `void_reason = CharField(max_length=300, blank=True, default="")`) and `PaymentReceiptTarget` (`module_name_snapshot`, `module_name_hi_snapshot`, `category_name_snapshot`, `village_snapshot`, `village_hi_snapshot` max 120 each, `fee_amount_snapshot = PositiveIntegerField(default=0)`) in `apps/api/events/models.py` and generate additive migration `apps/api/events/migrations/0029_verified_payment_receipts.py`

**Checkpoint**: Migration `0029_verified_payment_receipts` applies cleanly (`makemigrations --check --dry-run` passes).

---

## Phase 2: User Story 1 — Official Printable & Saveable Receipt for Verified Online Payments (Priority: P1) 🎯 MVP

**Goal**: Capture an organizer-confirmed numeric `verified_amount` on receipt approval (auto-prefilled from covered payable game fees), freeze itemized snapshots, serve strictly permission-checked Official Payment Receipts (no anonymous lookup), and render crisp bilingual print/Save-as-PDF receipts for staff and signed-in covered participants.

**Independent Test**: Verify a 2-game family payment screenshot confirming the pre-filled `verified_amount` (`200`); open the Official Payment Receipt as staff and as a signed-in covered participant from **My Entries & Status**; verify crisp EN/HI print layout with zero raw screenshot URL or phone leaks; and confirm `403` for anonymous and unrelated signed-in callers.

### Implementation for User Story 1

- [X] T002 [US1] Extend `submit_payment_receipt`, `approve_payment_receipt` (accepting optional `verified_amount >= 0`, defaulting to deduplicated `expected_total_fee`, and freezing itemized target snapshots if blank), and implement `build_official_payment_receipt` (strictly requiring `status in (VERIFIED, VOIDED)`, else `409 receipt_not_verified`, omitting `submitter_phone` and raw `image_url`) in `apps/api/events/services/payment_receipts.py`
- [X] T003 [US1] Update `build_my_sheet_status` in `apps/api/events/services/identity_claims.py` to emit `verified_amount`, `void_reason`, and `has_official_receipt` (`status in (VERIFIED, VOIDED)`) on each `my_payment_receipts[]` item
- [X] T004 [US1] Add `OfficialPaymentReceiptSerializer` and dedicated `PaymentReceiptApproveSerializer` (extending `PaymentReceiptDecisionSerializer` with `verified_amount`, keeping `PaymentReceiptRejectView` cleanly on `PaymentReceiptDecisionSerializer`), extend `PaymentReceiptStaffSerializer` (`verified_amount`, `voided_by_name`, `voided_at`, `void_reason`, `official_receipt_url`), `PaymentReceiptTargetStaffSerializer` (`village_hi`, `fee_amount_snapshot`), `PaymentReceiptCountsSerializer` (`voided`), and `MySheetPaymentReceiptSerializer` in `apps/api/events/serializers_sheet.py`, and add `OfficialPaymentReceiptView` (`GET /api/v1/payment-receipts/<uuid:receipt_id>/official/`, `IsAuthenticatedMember` gated by `can_view_payment_receipt`) in `apps/api/events/views_sheet.py` and `apps/api/events/urls.py`
- [X] T005 [P] [US1] Create reusable bilingual Official Payment Receipt layout (`apps/web/src/components/domain/events/official-receipt-card.tsx`, supporting `EN` / `HI` / `EN + HI`, itemized covered participants & games table, verified amount, verifier & timestamp, emerald `VERIFIED` stamp or unmistakable red `VOID / REVOKED` banner with reason, and `@media print` A4/slip layout)
- [X] T006 [US1] Create private Official Payment Receipt print route (`apps/web/src/app/[locale]/events/[slug]/receipts/[receiptId]/print/page.tsx`) and staff batch-print verified receipts route (`apps/web/src/app/[locale]/work/events/[slug]/print-receipts/page.tsx`, loading verified receipts in a single request via `GET /api/v1/festivals/<slug>/payment-receipts/?status=VERIFIED` with optional `?village=` filter to avoid N+1 `/official/` calls), wire **View / Print Receipt** buttons into `apps/web/src/components/domain/events/my-sheet-status-strip.tsx`, and add editable pre-filled `verified_amount` input on approve + **Print Receipt** button in `apps/web/src/components/domain/events/payment-receipts-panel.tsx`
- [X] T007 [US1] Add pytest coverage in `apps/api/events/tests/test_verified_payment_receipts.py` verifying default & custom `verified_amount` on approve, frozen itemized target snapshots, `409 receipt_not_verified` on pending/rejected receipts, strict `403` on `/official/` for anonymous & unrelated signed-in members (`200` for staff, uploader, and covered member — including after "It's Me" guest merge), and zero phone/screenshot leakage

**Checkpoint**: User Story 1 (MVP) is complete and independently verifiable end-to-end.

---

## Phase 3: User Story 2 — Organizer Payment Reconciliation Dashboard, Auditable Revocation & Accounting Export (Priority: P1)

**Goal**: Provide a strictly Organizer/Admin-only live Payment Reconciliation dashboard (per-activity & per-verifier breakdowns), auditable `VERIFIED → VOIDED` revocation recalculating `EntryPaymentStatus` without deleting records, and a private formula-safe accounting Excel export.

**Independent Test**: Verify `MEMBER_MANAGER`, `SCORER`, `MEMBER`, and anonymous receive `403` on `/payment-reconciliation/`, `/void/`, and `payment-reconciliation.xlsx`; verify Festival Organizers & Site Admins view accurate totals, revoke a verified receipt with a mandatory reason (stamping the receipt `VOIDED`, reverting uncovered entries to `UNVERIFIED`, and logging `HistoryEntry`), and download a 2-sheet reconciliation `.xlsx` workbook.

### Implementation for User Story 2

- [X] T008 [US2] Extend `list_festival_payment_receipts` (`VALID_RECEIPT_FILTERS` + `counts.voided` + optional `village` filter for batch printing), implement `void_payment_receipt` (atomic `select_for_update` `VERIFIED → VOIDED`, requiring `void_reason` 3..300 chars, recalculating each covered payable unit's `EntryPaymentStatus` — relinking another active `VERIFIED` receipt if present, else `PENDING` if another pending receipt exists, else `UNVERIFIED` — and recording `HistoryEntry("event.payment_receipt.voided")`), and implement `build_payment_reconciliation` (batched summary, `by_activity`, `by_verifier`, and filtered `receipts` ledger supporting `status=PENDING|VERIFIED|REJECTED|VOIDED|ALL`, `module`, `q`) in `apps/api/events/services/payment_receipts.py`
- [X] T009 [P] [US2] Implement `export_payment_reconciliation_workbook` (`Receipts` sheet + `Activity Summary` sheet with `_safe_excel_cell` formula neutralization and frozen header rows) in `apps/api/events/services/excel_io.py`
- [X] T010 [US2] Add `PaymentReceiptVoidSerializer` & `PaymentReconciliationResponseSerializer` in `apps/api/events/serializers_sheet.py`, update `FestivalPaymentReceiptListCreateView` to accept `status=VOIDED` and optional `village` query param, add strictly `can_manage_festival`-gated `PaymentReceiptVoidView` (`POST /api/v1/payment-receipts/<uuid:receipt_id>/void/`) and `FestivalPaymentReconciliationView` (`GET /api/v1/festivals/<slug>/payment-reconciliation/`) in `apps/api/events/views_sheet.py`, add strictly `can_manage_festival`-gated `FestivalPaymentReconciliationExportView` (`GET /api/v1/festivals/<slug>/exports/payment-reconciliation.xlsx`) in `apps/api/events/views_ops.py`, and register routes in `apps/api/events/urls.py`
- [X] T011 [P] [US2] Create `apps/web/src/components/domain/events/payment-reconciliation-panel.tsx` (live KPI cards, Activity & Verifier breakdown tables, searchable ledger including `VOIDED` status filter, **Revoke Verification** confirmation modal with required reason, **Print Receipt**, and **Export Reconciliation Excel** action), add `Revoke Verification` action on verified items in `apps/web/src/components/domain/events/payment-receipts-panel.tsx`, and wire the panel into `apps/web/src/components/domain/events/event-manager.tsx` strictly when `canManageFestival` is true
- [X] T012 [US2] Add pytest coverage in `apps/api/events/tests/test_verified_payment_receipts.py` verifying strict `403` for `MEMBER_MANAGER`, `SCORER`, `MEMBER`, and anonymous on reconciliation, void, and `.xlsx` export; accurate `summary`, `by_activity`, and `by_verifier` math; `VERIFIED → VOIDED` state recalculation (both single-receipt revert to `UNVERIFIED` and multi-receipt fallback to second verified/pending receipt); `HistoryEntry` audit log; and 2-sheet `.xlsx` formula-injection safety

**Checkpoint**: User Story 2 is complete and independently verifiable.

---

## Phase 4: User Story 3 — Offline-Ready Printable Entry-Desk Fee Verification Register (Priority: P2)

**Goal**: Deliver an offline-ready, browser print-ready / Save-as-PDF staff register (`_can_review_intake` — Organizers, Site Admins & Member Managers) listing every participant's per-game paid status with verified `PAY-XXXXXX` receipt codes and blank check-in boxes so entry desks operate cleanly during home-server power outages.

**Independent Test**: Open `/work/events/<slug]/print-fee-register` as a Member Manager and as an Organizer; test `Player A–Z`, `Village / Unit`, and `Activity` groupings and `EN` / `HI` / `EN + HI` modes; verify paid games display `PAY-XXXXXX`, unpaid games display remaining due, free games show `Free`; and verify `403` / blocked for `SCORER`, `MEMBER`, and anonymous callers.

### Implementation for User Story 3

- [X] T013 [US3] Implement batched `build_fee_verification_register` (`group_by=player|village|activity`, optional `module` filter, resolving per-game active `VERIFIED` receipt code `PAY-XXXXXX` and remaining `fee_due`) in `apps/api/events/services/payment_receipts.py`, add `FeeVerificationRegisterResponseSerializer` in `apps/api/events/serializers_sheet.py`, and add `_can_review_intake`-gated `FestivalFeeVerificationRegisterView` (`GET /api/v1/festivals/<slug>/fee-verification-register/`) in `apps/api/events/views_sheet.py` and `apps/api/events/urls.py`
- [X] T014 [P] [US3] Create reusable grouped print component (`apps/web/src/components/domain/events/fee-verification-register-view.tsx`, supporting `Player A–Z` / `Village / Unit` / `Activity` groupings, `EN` / `HI` / `EN + HI` modes, `PAY-XXXXXX` badges, remaining balance, blank **Entry Verified** tick column, and `@media print` A4 layout) and staff-only route (`apps/web/src/app/[locale]/work/events/[slug]/print-fee-register/page.tsx`, failing closed for non-staff), and wire **Print Fee Verification Register** button in `apps/web/src/components/domain/events/event-manager.tsx`
- [X] T015 [US3] Add pytest coverage in `apps/api/events/tests/test_verified_payment_receipts.py` verifying `200` for Organizer, Site Admin, and Member Manager on `GET /fee-verification-register/`, `403` for `SCORER`, `MEMBER`, and anonymous, accurate `PAY-XXXXXX` codes (omitting voided receipt codes), and `player`/`village`/`activity` groupings

**Checkpoint**: All 3 user stories (`US1`–`US3`) are implemented and tested.

---

## Phase 5: Polish, Typed API Client, Bilingual Copy & Full Verification

**Purpose**: Regenerate OpenAPI schema & TypeScript client, finalize 100% EN/HI translations, verify Constitution gates, and run full test/build validation.

- [X] T016 Regenerate OpenAPI schema & TypeScript client (`& "C:\Program Files\Git\bin\bash.exe" scripts/api-schema.sh`), export all new Spec 029 generated types (`OfficialPaymentReceipt`, `PaymentReceiptVoid`, `PaymentReconciliationResponse`, `FeeVerificationRegisterResponse`) in `packages/api-client/src/index.ts`, and wire generated-type wrappers in `apps/web/src/lib/events/sheet-api.ts` and `downloadPaymentReconciliationExcel` in `apps/web/src/lib/events/ops-api.ts`
- [X] T017 [P] Add complete plain-language English and Hindi translations (100% key parity) for Official Payment Receipts (including `VOID / REVOKED` stamp), Payment Reconciliation & Revocation modal, and Offline Fee Verification Register in `apps/web/messages/en.json` and `apps/web/messages/hi.json`
- [X] T018 Run all verification gates (`scripts/check-fixed-names.sh`, `ruff check`, `ruff format --check`, `makemigrations --check --dry-run`, `pytest -q`, `@moc-community/api-client typecheck`, `web check:i18n`, `web test`, `web lint`, `web typecheck`, `web build`) and verify all 3 scenarios in `specs/029-verified-payment-receipts/quickstart.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Prerequisite**: Spec 028 (`events/0028_pre_event_fees_nominations.py` + `EntryPaymentStatus`) MUST be applied before Spec 029 Phase 1.
- **Phase 1 (Foundational)**: `T001` blocks all User Stories (Phases 2–4).
- **Phase 2 (US1, P1 🎯 MVP)**: Depends on `T001`.
- **Phase 3 (US2, P1)**: Depends on `T001` and `T002` (`verified_amount` & target snapshots); `T009` (`excel_io.py`) and `T011` (`payment-reconciliation-panel.tsx`) parallelize cleanly.
- **Phase 4 (US3, P2)**: Depends on `T001` and Spec 028 `EntryPaymentStatus`; independent of US2 frontend.
- **Phase 5 (Polish)**: Run `T016` (OpenAPI regen & client wrappers) right after backend views (`T004`, `T010`, `T013`) so all frontend components compile directly against generated types.

### Parallel Opportunities

- **Within US1**: `T005` (`official-receipt-card.tsx`) is an isolated component that can be built in parallel with `T002`–`T004`.
- **Within US2**: `T009` (`excel_io.py`) and `T011` (`payment-reconciliation-panel.tsx`) touch separate files.
- **Within US3**: `T014` (`fee-verification-register-view.tsx`) can be built in parallel with `T013` once types are synced.

### Implementation Strategy

1. **MVP Slice (Phases 1–2, `T001`–`T007`)**: Capture verified amounts and deliver private printable Official Payment Receipts for staff and signed-in participants.
2. **Accounting & Governance (Phase 3, `T008`–`T012`)**: Ship Organizer/Admin Payment Reconciliation dashboard, auditable `VERIFIED → VOIDED` revocation, and `.xlsx` export.
3. **Power-Off Venue Resilience (Phase 4, `T013`–`T015`)**: Ship printable offline Fee Verification Register for entry desks.
4. **Contract Sync & Full Verification (Phase 5, `T016`–`T018`)**: Lock OpenAPI client types, 100% EN/HI parity, and all automated + quickstart gates.


---

## Phase 6: Convergence

- [X] T019 Hide event mini-site chrome (`All Events` link, event `<header>`, `LiveCricketBanner`, and `EventMenu`) in `@media print` via `print:hidden` in `apps/web/src/app/[locale]/events/[slug]/layout.tsx` (and reset print padding/max-width on `AppShell` `<main>` in `apps/web/src/components/domain/app-shell.tsx`) so `/[locale]/events/[slug]/receipts/[receiptId]/print` prints strictly the Official Payment Receipt slip on published festivals per FR-001, FR-004, US1/AC2 (partial)
- [X] T020 Wire a shared refresh signal between `IntakeRequestsTab`/`PaymentReceiptsPanel` and `PaymentReconciliationPanel` in `apps/web/src/components/domain/events/event-manager.tsx`, `apps/web/src/components/domain/events/intake-requests-tab.tsx`, `apps/web/src/components/domain/events/payment-receipts-panel.tsx`, and `apps/web/src/components/domain/events/payment-reconciliation-panel.tsx` so approving, rejecting, or revoking a receipt immediately recalculates reconciliation totals and updates both panels without manual reload per FR-006, US2/AC2 (partial)
- [X] T021 Add `Cache-Control: private, no-store` header to `FestivalPaymentReceiptListCreateView.get` in `apps/api/events/views_sheet.py` (which serves staff receipts including `submitter_phone` and powers batch receipt printing) and assert the header in `apps/api/events/tests/test_verified_payment_receipts.py` per FR-002, Constitution II (partial)
- [X] T022 Use frozen `fee_amount_snapshot` for `VERIFIED`/`VOIDED` receipts, localize target village via `pick(locale, target.village, target.village_hi)`, and bump the status tab count pill from `text-sm` to `text-base` in `apps/web/src/components/domain/events/payment-receipts-panel.tsx` per FR-001, FR-010, Constitution V (partial)
- [X] T023 Join distinct active verified receipt codes (`", ".join(dict.fromkeys(unit_codes))`) when a `PER_ENTRY` activity has multiple verified entries under different receipts in `build_fee_verification_register` (`apps/api/events/services/payment_receipts.py`) and add pytest coverage in `apps/api/events/tests/test_verified_payment_receipts.py` per FR-008, US3/Edge Cases (partial)
- [X] T024 Update the prerequisite migration reference from `events.0029_verified_payment_receipts` to `events.0030_verified_payment_receipts` in `specs/029-verified-payment-receipts/quickstart.md` so documentation matches the generated migration filename per plan/quickstart alignment (partial)

## Phase 7: Convergence

- [X] T025 Show translated, plain-language messages instead of raw API codes on the spec 029 staff screens: in `apps/web/src/components/domain/events/payment-reconciliation-panel.tsx` (revoke dialog and reconciliation load), `apps/web/src/app/[locale]/work/events/[slug]/print-receipts/page.tsx` and `apps/web/src/app/[locale]/work/events/[slug]/print-fee-register/page.tsx`, replace the `res.error || t(...)` fallbacks with the shared `useReplyError` helper (adding `receipt_not_verified`, `invalid_void_reason`, `invalid_group_by` and `invalid_module_id` to the `replyErrorCode` namespace in `en.json`/`hi.json`), and wrap the calls in `orOffline` so a revoke attempted with no connection says it needs the internet instead of a generic failure per FR-010, Constitution (two languages, offline) (partial)
