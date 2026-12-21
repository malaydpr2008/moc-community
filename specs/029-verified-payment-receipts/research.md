# Research & Design Decisions: Spec 029 — Verified Online Payment Receipts, Reconciliation & Offline Fee Register

**Feature**: `029-verified-payment-receipts` | **Date**: 2026-12-21

## R1. Verified Numeric Amount & Itemized Snapshot Preservation (US1, Q1: A)

- **Decision**:
  - Extend `PaymentReceipt.Status` additively with `VOIDED = "VOIDED", "Voided / Revoked"` (never hard-deleting verified financial receipts).
  - Add on `PaymentReceipt`:
    - `verified_amount = PositiveIntegerField(null=True, blank=True)` — auto-prefilled in the organizer review UI with the deduplicated sum of covered payable game fees (`expected_total_fee` from Spec 028), editable by the organizer on approval, persisted as an immutable integer upon `VERIFIED` transition.
    - `voided_by = ForeignKey(MemberProfile, SET_NULL, null=True, blank=True, related_name="voided_payment_receipts")`, `voided_at = DateTimeField(null=True, blank=True)`, `void_reason = CharField(max_length=300, blank=True, default="")`.
  - Add on `PaymentReceiptTarget`:
    - `module_name_snapshot = CharField(max_length=120, blank=True, default="")`, `module_name_hi_snapshot = CharField(max_length=120, blank=True, default="")`, `category_name_snapshot = CharField(max_length=120, blank=True, default="")`, `fee_amount_snapshot = PositiveIntegerField(default=0)` — frozen at upload/approval time so Official Payment Receipts remain historically accurate even if an activity is renamed or a registration is later withdrawn/merged.
- **Rationale**: Resolves Q1: A cleanly—free-text `amount_text` from uploaders is preserved as informational input while `verified_amount` provides exact integer arithmetic for Official Receipts and committee reconciliation totals.
- **Alternatives considered**:
  - Parsing `amount_text` strings with regex during aggregation: rejected as fragile (typos, currency symbols, blank strings) and non-auditable.

## R2. Strict Private Receipt Access Without Anonymous Lookup (US1, Q2: A)

- **Decision**:
  - Serve structured Official Payment Receipt data exclusively via `GET /api/v1/payment-receipts/<uuid:receipt_id>/official/` (`IsAuthenticatedMember`), gated by the exact existing `can_view_payment_receipt(actor, receipt)` helper (`_can_review_receipts(actor, receipt.festival)` OR `actor.id == receipt.uploaded_by_member_id` OR `PaymentReceiptTarget.objects.filter(receipt=receipt, member=actor).exists()`).
  - Reject anonymous or unrelated callers with `403`. Never expose raw screenshot URLs or submitter phone numbers to non-staff covered members (keep receipt payload strictly clean: receipt number, status, festival details, covered EN/HI names/villages, itemized games & fees, verified amount, verifier name, verification date, and void stamp if voided).
  - Render Official Payment Receipts in a dedicated browser print-ready / Save-as-PDF Next.js route (`/[locale]/events/[slug]/receipts/[receiptId]/print` and staff batch-print `/[locale]/work/events/[slug]/print-receipts`) with crisp Noto Sans / Noto Sans Devanagari fonts and zero server-side PDF dependencies.
  - Surface a **View / Print Receipt** button next to every `VERIFIED` (and `VOIDED`, clearly marked void) receipt in `MySheetStatusStrip` and in `PaymentReceiptsPanel`.
- **Rationale**: Satisfies Q2: A and Constitution II (zero anonymous exposure of payment records, zero PII leakage across family/unrelated users, automatic receipt access once a guest claims their profile via "It's Me").
- **Alternatives considered**:
  - Public receipt lookup by `PAY-XXXXXX` + last 4 phone digits: explicitly declined in Q2: A.

## R3. Scoped RBAC Split for Reconciliation, Revocation & Fee Verification Register (US2 & US3, Q3: A)

- **Decision**:
  - **Strictly Festival Organizers & Site Admins (`can_manage_festival(actor, festival.id)`)**:
    - `GET /api/v1/festivals/<slug>/payment-reconciliation/` (live totals by activity & verifying organizer + searchable receipt ledger)
    - `POST /api/v1/payment-receipts/<uuid:receipt_id>/void/` (mandatory `void_reason`, explicit UI confirmation, atomic status transition `VERIFIED → VOIDED`, reverting any covered `EntryPaymentStatus` not backed by another active `VERIFIED` receipt back to `PENDING` if another pending receipt exists else `UNVERIFIED`, and recording `HistoryEntry("event.payment_receipt.voided")`)
    - `GET /api/v1/festivals/<slug>/exports/payment-reconciliation.xlsx` (private accounting Excel workbook with formula-injection neutralization via `excel_io.py`)
  - **Intake Review Staff (`_can_review_intake` — Festival Organizers, Site Admins, and Member Managers)**:
    - View & print individual/batch Official Payment Receipts
    - `GET /api/v1/festivals/<slug>/fee-verification-register/` & `/[locale]/work/events/[slug]/print-fee-register` (offline-ready printable Paid/Unpaid register grouped by Player A–Z, Village/Unit, or Activity, in EN / HI / EN+HI, showing verified receipt codes `PAY-XXXXXX` and blank entry-verification check boxes)
- **Rationale**: Matches Q3: A exactly—protects financial reversal and committee accounting exclusively under Organizers/Admins while empowering Member Managers to prepare printed venue entry-desk registers.
- **Alternatives considered**:
  - Allowing `MEMBER_MANAGER` to void verified receipts: declined in Q3: A to preserve financial custody.
