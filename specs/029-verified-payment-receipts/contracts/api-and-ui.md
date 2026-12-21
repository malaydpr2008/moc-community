# API & UI Contracts: Spec 029 — Verified Online Payment Receipts, Reconciliation & Offline Fee Register

**Feature**: `029-verified-payment-receipts` | **Date**: 2026-12-21

All REST endpoints emit OpenAPI schemas via `drf-spectacular` regenerated into `packages/api-client` (`scripts/api-schema.sh`).
Note: `PaymentReceiptStatusEnum` in `ENUM_NAME_OVERRIDES` automatically gains `"VOIDED"` from `events.models.PaymentReceipt.Status`.

---

## 1. Approval Amount Extension & Official Payment Receipt API (US1, Q1: A, Q2: A)

### 1.1 `POST /api/v1/payment-receipts/<uuid:receipt_id>/approve/` (Staff `_can_review_intake`)
Uses dedicated `PaymentReceiptApproveSerializer` (extending `PaymentReceiptDecisionSerializer`, keeping `POST .../reject/` cleanly on `PaymentReceiptDecisionSerializer` without `verified_amount`):
- `review_note?: string` (max 300)
- `verified_amount?: int | null` (`>= 0`; optional — when omitted, defaults to the receipt's deduplicated `expected_total_fee` from covered payable units)
Response (`200`, `PaymentReceiptStaffSerializer`): gains `verified_amount: int | null`, `voided_by_name: string`, `voided_at: string | null`, `void_reason: string`, `official_receipt_url: string | null`; each target in `targets[]` includes `village_hi` and `fee_amount_snapshot`.

### 1.1b `GET /api/v1/festivals/<slug>/payment-receipts/` (Staff `_can_review_intake`)
Extended additively to support `VOIDED` and single-request batch receipt printing:
- Query params: `status?: "PENDING" | "VERIFIED" | "REJECTED" | "VOIDED" | "ALL"` (default `"PENDING"`), `village?: string` (optional exact case-folded token filter across EN/HI villages for village batch printing).
- `counts` gains `voided: int` (`{ pending, verified, rejected, voided }`).

### 1.2 `GET /api/v1/payment-receipts/<uuid:receipt_id>/official/` (`IsAuthenticatedMember`)
- **Authorization**: Strictly `can_view_payment_receipt(actor, receipt)` (`_can_review_intake` OR `actor.id == receipt.uploaded_by_member_id` OR `actor` is a linked `target.member`). Anonymous or unrelated signed-in member → **`403`**.
- **State guard**: Only receipts with `status in ("VERIFIED", "VOIDED")` have an official receipt (`409 receipt_not_verified` for `PENDING`/`REJECTED`).
- **Response (`200`, `OfficialPaymentReceiptSerializer`)** — zero phone numbers, zero raw screenshot URL:
  ```json
  {
    "id": "uuid",
    "reference_code": "PAY-XXXXXX",
    "status": "VERIFIED | VOIDED",
    "festival": { "slug": "string", "title": "string", "title_hi": "string", "start_date": "date|null", "end_date": "date|null", "venue": "string", "venue_hi": "string" },
    "verified_amount": 200,
    "expected_total_fee": 200,
    "transaction_note": "string",
    "verified_by_name": "string",
    "verified_at": "iso",
    "voided_by_name": "string",
    "voided_at": "iso|null",
    "void_reason": "string",
    "items": [
      {
        "participant_name": "string",
        "participant_name_hi": "string",
        "village_unit": "string",
        "village_unit_hi": "string",
        "module_name": "string",
        "module_name_hi": "string",
        "category_name": "string",
        "fee_amount": 100
      }
    ]
  }
  ```

### 1.3 `GET /api/v1/festivals/<slug>/my-sheet-status/` (`IsAuthenticatedMember`)
Each `my_payment_receipts[]` item gains:
- `verified_amount: int | null`
- `void_reason: string`
- `has_official_receipt: bool` (`true` when `status in ("VERIFIED", "VOIDED")`)

---

## 2. Payment Reconciliation, Revocation & Accounting Export API (US2, Q3: A)

### 2.1 `POST /api/v1/payment-receipts/<uuid:receipt_id>/void/` (`IsAuthenticatedMember` + `can_manage_festival`)
- **Strict RBAC (Q3: A)**: Only Festival Organizers and Site Admins (`can_manage_festival`); `MEMBER_MANAGER`, `SCORER`, `MEMBER`, and anonymous → **`403`**.
- Request: `{ void_reason: string (required, 3..300 chars) }`
- Guards: Only `status == "VERIFIED"` can be voided (`409 receipt_not_verified`).
- Response (`200`, `PaymentReceiptStaffSerializer`): receipt with `status: "VOIDED"`, `voided_by_name`, `voided_at`, `void_reason`; covered `EntryPaymentStatus` rows recalculated atomically + `HistoryEntry("event.payment_receipt.voided")`.

### 2.2 `GET /api/v1/festivals/<slug>/payment-reconciliation/` (`IsAuthenticatedMember` + `can_manage_festival`)
- **Strict RBAC (Q3: A)**: Festival Organizers and Site Admins only (`403` for `MEMBER_MANAGER` and lower).
- Query params: `status?: "PENDING" | "VERIFIED" | "REJECTED" | "VOIDED" | "ALL"`, `module?: UUID`, `q?: string`.
- Response (`200`, `PaymentReconciliationResponseSerializer`):
  - `summary`: `{ total_verified_amount, total_expected_fee, balance_remaining, verified_receipts_count, pending_receipts_count, rejected_receipts_count, voided_receipts_count, paid_units_count, pending_units_count, unpaid_units_count }`
  - `by_activity`: `Array<{ module_id, module_name, module_name_hi, entry_fee_amount, paid_units, pending_units, unpaid_units, expected_total, verified_total }>`
  - `by_verifier`: `Array<{ verifier_id, verifier_name, receipts_count, total_verified_amount }>`
  - `receipts`: `PaymentReceiptStaffSerializer[]`

### 2.3 `GET /api/v1/festivals/<slug>/exports/payment-reconciliation.xlsx` (`IsAuthenticatedMember` + `can_manage_festival`)
- **Strict RBAC (Q3: A)**: Festival Organizers and Site Admins only (`403` for `MEMBER_MANAGER` and lower).
- Returns `.xlsx` workbook with two sheets:
  1. `Receipts` (`Receipt Code`, `Status`, `Verified Amount`, `Expected Fee`, `Covered Participants`, `Covered Games`, `Transaction Note`, `Submitter`, `Verified By`, `Verified At`, `Voided By`, `Void Reason`)
  2. `Activity Summary` (`Activity`, `Fee`, `Paid Entries`, `Pending Entries`, `Unpaid Entries`, `Expected Total`, `Verified Total`)
- All cells formula-injection neutralized (`excel_io._safe_excel_cell`).

---

## 3. Offline Fee Verification Register API (US3, Q3: A)

### 3.1 `GET /api/v1/festivals/<slug>/fee-verification-register/` (`IsAuthenticatedMember` + `_can_review_intake`)
- **RBAC (Q3: A)**: Festival Organizers, Site Admins, AND Member Managers (`403` for `SCORER`, `MEMBER`, anonymous).
- Query params: `group_by?: "player" | "village" | "activity"` (default `"player"`), `module?: UUID`.
- Response (`200`, `FeeVerificationRegisterResponseSerializer`):
  - `festival`: `{ slug, title, title_hi, start_date, end_date, venue, venue_hi }`
  - `generated_at`: ISO timestamp
  - `summary`: `{ total_participants, fully_paid_count, partial_or_unpaid_count, free_only_count }`
  - `rows`: `Array<{ member_id, display_name, display_name_hi, father_or_spouse_name, village_unit, village_unit_hi, phone, games: Array<{ module_id, module_name, module_name_hi, category_names: string[], entry_fee_amount, payment_status: "FREE"|"UNVERIFIED"|"PENDING"|"VERIFIED"|"REJECTED", fee_due, receipt_code: string }>, total_due, total_verified }>`

---

## 4. UI Contracts & New Print Routes

- **Official Payment Receipt Print View** (`/[locale]/events/[slug]/receipts/[receiptId]/print`):
  - Crisp bilingual A4/half-A4 receipt card with official status badge (`VERIFIED` emerald stamp or unmistakable red `VOID / REVOKED` diagonal/banner stamp with reason), itemized table of covered participants & games, verified amount, verifier & date, and `Print / Save as PDF` button (`print:hidden`).
  - Linked from `MySheetStatusStrip` (**View / Print Receipt** on verified/voided receipts) and `PaymentReceiptsPanel` (**Print Receipt** + **Batch Print Verified Receipts** via `/[locale]/work/events/[slug]/print-receipts`, which loads verified receipts in a single request via `GET /api/v1/festivals/<slug>/payment-receipts/?status=VERIFIED[&village=...]` instead of N per-receipt `/official/` calls).
- **Payment Reconciliation Tab / Section in Event Manager** (`apps/web/src/components/domain/events/payment-reconciliation-panel.tsx`):
  - Visible strictly to Organizers & Site Admins (`canManageFestival`): live KPI cards, Per-Activity & Per-Verifier breakdown tables, searchable receipt ledger with **Print Receipt** and **Revoke Verification** (mandatory reason + confirmation dialog), and **Export Reconciliation Excel** button.
- **Offline Fee Verification Register Print View** (`/[locale]/work/events/[slug]/print-fee-register`):
  - Staff-only (`_can_review_intake`, fails closed for non-staff); selectors for grouping (`Player A–Z`, `Village / Unit`, `Activity`) and language (`EN`, `HI`, `EN + HI`); shows participant name, father/spouse, village, per-game status + `PAY-XXXXXX` receipt code or remaining balance, and blank **Entry Verified** tick column.
- **Accessibility & i18n**: All controls `min-h-12`, body text `≥ 16 px`, zero horizontal overflow on 360 px mobile, 100% EN/HI parity in `en.json` and `hi.json`.
