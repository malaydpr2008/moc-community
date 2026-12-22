# Implementation Plan: Verified Online Payment Receipts, Reconciliation & Offline Fee Verification Register

**Branch**: `029-verified-payment-receipts` | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/029-verified-payment-receipts/spec.md`

## Summary

> Changed on 2026-12-22: the fee is paid in cash at the venue. See [spec 032](../032-registration-payment-readiness/spec.md).

Spec 029 completes the online-only payment lifecycle (no on-site cash collection, the rule on 2026-12-21) on top of Spec 028's per-entry payment model (`Q1: A`, `Q2: A`, `Q3: A`):
1. **Official Printable / Saveable Payment Receipts (US1, Q1: A, Q2: A)** — Auto-prefilled editable numeric `verified_amount` on receipt approval, frozen itemized participant/game/fee snapshots on `PaymentReceiptTarget`, strict auth-gated `GET /api/v1/payment-receipts/<id>/official/` endpoint (zero anonymous lookup), print-ready bilingual receipt view (`/events/[slug]/receipts/[receiptId]/print`) linked from **My Entries & Status**, and staff batch receipt print view (`/work/events/[slug]/print-receipts`).
2. **Payment Reconciliation, Auditable Revocation & Accounting Export (US2, Q3: A)** — Strictly Organizer/Admin-gated (`can_manage_festival`) reconciliation dashboard (totals by activity & verifier), immutable `VERIFIED → VOIDED` revocation workflow (mandatory reason, explicit confirmation, `VOID / REVOKED` receipt stamp, automatic `EntryPaymentStatus` recalculation, `HistoryEntry` log), and formula-safe private `payment-reconciliation.xlsx` export.
3. **Offline-Ready Printable Fee Verification Register (US3, Q3: A)** — Staff-only (`_can_review_intake` — Organizers, Site Admins & Member Managers) printable A4 register (`/work/events/[slug]/print-fee-register`) grouped by Player A–Z, Village/Unit, or Activity in `EN`/`HI`/`EN+HI` showing per-game verified receipt codes (`PAY-XXXXXX`) and blank entry check boxes so venue desks operate cleanly during home-server power outages.

## Technical Context

**Language/Version**: Python 3.12 (Django 5.1+ / DRF 3.15+ / `uv`), TypeScript 5.x (Next.js App Router / React 19 / `pnpm`)
**Primary Dependencies**: Django, DRF, `drf-spectacular`, `openpyxl` (reconciliation `.xlsx` export with formula-injection escaping), Next.js, Tailwind CSS (`@media print` A4 layouts), `next-intl`, `lucide-react`, `@moc-community/api-client`
**Storage**: PostgreSQL (`community_db`, single additive migration `events/0029_verified_payment_receipts.py` depending on `0028_pre_event_fees_nominations`), Redis cache
**Testing**: `pytest` + `pytest-django` (API), Node test runner (Web), `ruff`, `eslint`, `tsc`, `next build`, `check:i18n`, `scripts/check-fixed-names.sh`
**Target Platform**: Responsive Web + Mobile PWA + browser Print/Save-as-PDF layouts behind Caddy on the 1.4 GiB home server
**Project Type**: Monorepo web application (`apps/api`, `apps/web`, `packages/api-client`)
**Performance Goals**: Batched zero-N+1 reconciliation and fee-register queries (< 300 ms p95 for 500+ rows); instant browser print rendering for 200+ participants
**Constraints**: Strict Constitution II privacy (zero anonymous receipt lookup, zero phone/screenshot leakage on Official Receipts, strict `can_manage_festival` RBAC on revocation/reconciliation/export, `_can_review_intake` on Fee Register); zero on-site cash desk or payment gateway; zero server-side PDF generator; 100% EN/HI parity; ≥ 48 px touch targets and ≥ 16 px body text
**Scale/Scope**: Community festivals of 100–2,000 entries and 50–1,000 payment receipts

## Constitution Check

*GATE: Checked pre-design and re-checked post-Phase 1 design.*

| Principle | Status | Verification / Design Compliance |
| --- | --- | --- |
| **I. Offline-First & Conflict-Audited Sync** | PASS | `EntryPaymentStatus` retains monotonic `version` & `field_updated_at` on revocation recalculation; printed Official Receipts and the printed Fee Verification Register provide zero-power offline continuity at the venue. |
| **II. Privacy by Default & Scoped RBAC** | PASS | Official Receipt endpoint strictly checks `can_view_payment_receipt` (403 for anon & unrelated members, zero raw screenshot URL or phone exposure). Reconciliation, Void/Revoke, and Excel export strictly gated by `can_manage_festival` (Organizers & Site Admins only). Fee Verification Register gated by `_can_review_intake` (fails closed for non-staff; never cached publicly). All revocations logged in `core.history` with private fields masked. |
| **III. Template-Driven Extensibility** | PASS | Zero hardcoded samaj, game, or fee names; all amounts and labels come strictly from festival/activity data (`scripts/check-fixed-names.sh`). |
| **IV. Dual-Experience Responsive Web + Mobile PWA** | PASS | Mobile-friendly receipt cards & reconciliation summaries (zero overflow at 360 px) + desktop reconciliation tables + crisp A4 `@media print` receipt and register layouts. |
| **V. Inclusive Participation & Bilingual Parity (`en`/`hi`)** | PASS | Full EN/HI UI copy (`check:i18n`), bilingual receipt/register printouts (`EN`, `HI`, `EN + HI`), plain-language copy, ≥ 48 px touch targets, ≥ 16 px body text, and automatic receipt unlock after "It's Me" guest claim. |
| **VI. Isolated Coexistence & Typed API Contracts** | PASS | Zero new containers, zero server-side PDF libraries, zero payment gateway/ticketing. All new/extended endpoints emit OpenAPI schemas regenerated into `packages/api-client`. |

**Gate Result**: ALL 6 PRINCIPLES PASS — zero violations, no Complexity Tracking exceptions required.

## Project Structure

### Documentation (this feature)

```text
specs/029-verified-payment-receipts/
├── spec.md                  # Finalized feature specification (Q1:A, Q2:A, Q3:A)
├── plan.md                  # This implementation plan
├── research.md              # Phase 0 architecture & RBAC decisions
├── data-model.md            # Phase 1 additive model changes & state transitions
├── quickstart.md            # Phase 1 end-to-end validation scenarios
├── contracts/
│   └── api-and-ui.md        # Phase 1 REST, Excel export & print UI contracts
└── checklists/
    └── requirements.md      # Spec quality checklist (16/16 passed)
```

### Source Code (repository root)

```text
apps/api/events/
├── models.py                                   # PaymentReceipt.Status.VOIDED, verified_amount, voided_by/at/reason; PaymentReceiptTarget itemized snapshots
├── migrations/0029_verified_payment_receipts.py
├── services/
│   ├── payment_receipts.py                     # verified_amount on approve, build_official_receipt, void_payment_receipt, build_payment_reconciliation, build_fee_verification_register
│   ├── identity_claims.py                      # Add verified_amount, void_reason, has_official_receipt to my-sheet-status
│   └── excel_io.py                             # export_payment_reconciliation_workbook (Receipts + Activity Summary sheets, formula-safe)
├── serializers_sheet.py                        # Extended PaymentReceiptDecision/Staff + OfficialPaymentReceipt + PaymentReconciliation + FeeVerificationRegister serializers
├── views_sheet.py                              # OfficialPaymentReceiptView, PaymentReceiptVoidView, FestivalPaymentReconciliationView, FestivalFeeVerificationRegisterView
├── views_ops.py                                # FestivalPaymentReconciliationExportView (.xlsx)
├── urls.py                                     # New Spec 029 routes
└── tests/
    └── test_verified_payment_receipts.py       # Official receipt RBAC/privacy, verified_amount, void/recalc, reconciliation totals, xlsx export, fee register RBAC

apps/web/
├── messages/
│   ├── en.json                                 # Bilingual UI copy for all Spec 029 flows
│   └── hi.json                                 # 100% key parity Hindi translations
└── src/
    ├── lib/events/
    │   ├── sheet-api.ts                        # Generated-type wrappers for official receipt, void, reconciliation, fee register
    │   └── ops-api.ts                          # downloadPaymentReconciliationExcel helper
    ├── app/[locale]/
    │   ├── events/[slug]/receipts/[receiptId]/print/page.tsx   # Private printable Official Payment Receipt page
    │   └── work/events/[slug]/
    │       ├── print-receipts/page.tsx         # Staff batch-printable verified receipts page
    │       └── print-fee-register/page.tsx     # Staff offline Fee Verification Register print page
    └── components/domain/events/
        ├── official-receipt-card.tsx           # Reusable bilingual A4/slip Official Payment Receipt layout (with VOID / REVOKED stamp)
        ├── payment-receipts-panel.tsx          # Pre-filled editable verified_amount on approve, Print Receipt, Revoke Verification modal
        ├── payment-reconciliation-panel.tsx    # Organizer/Admin live reconciliation KPIs, activity/verifier breakdowns, ledger & Excel export
        ├── fee-verification-register-view.tsx  # Reusable grouped print register (Player A-Z / Village / Activity; EN / HI / EN+HI)
        ├── my-sheet-status-strip.tsx           # "View / Print Receipt" button on verified/voided receipts
        └── event-manager.tsx                   # Wire Payment Reconciliation panel & Print Fee Register / Print Receipts links

packages/api-client/
├── schema.yaml                                 # Regenerated OpenAPI schema
├── src/schema.d.ts                             # Regenerated TypeScript types
└── src/index.ts                                # Exported Spec 029 types
```

**Structure Decision**: Cleanly extends Spec 027 & Spec 028 files in the existing monorepo with zero new containers or server-side PDF binaries.

## Complexity Tracking

No Constitution violations — table intentionally omitted.
