# Data Model: Spec 029 — Verified Online Payment Receipts, Reconciliation & Offline Fee Register

**Feature**: `029-verified-payment-receipts` | **Date**: 2026-12-21

**Prerequisite Migration**: `events/0028_pre_event_fees_nominations.py` (Spec 028 per-entry `EntryPaymentStatus` and `ActivityModule.entry_fee_amount`).
All Spec 029 changes are strictly additive in migration `apps/api/events/migrations/0029_verified_payment_receipts.py`.

---

## 1. Additive Changes to Existing Models

### 1.1 `events.PaymentReceipt`
| Field | Type | Default / Null | Privacy | Notes |
| --- | --- | --- | --- | --- |
| `status` | Extended `TextChoices` | Add `VOIDED = "VOIDED", "Voided / Revoked"` | Private | Existing choices `PENDING`, `VERIFIED`, `REJECTED` preserved; `VOIDED` is terminal. |
| `verified_amount` | `PositiveIntegerField` | `null=True, blank=True` | Private | Numeric verified amount (whole INR) confirmed/adjusted by organizer on approval (Q1: A). |
| `voided_by` | `ForeignKey(MemberProfile)` | `on_delete=SET_NULL, null=True, blank=True, related_name="voided_payment_receipts"` | Staff | Organizer/Admin who revoked a previously verified receipt. |
| `voided_at` | `DateTimeField` | `null=True, blank=True` | Staff & Owner | Timestamp when receipt was revoked. |
| `void_reason` | `CharField(max_length=300)` | `blank=True, default=""` | Staff & Owner | Mandatory short reason for revoking a verified receipt. |

**State Transitions**:
- `PENDING → VERIFIED`: Sets `verified_amount` (defaults to deduplicated `expected_total_fee` if omitted, validated `>= 0`), freezes target snapshots if blank, marks all covered `EntryPaymentStatus` rows `VERIFIED`, logs `HistoryEntry("event.payment_receipt.approved")`.
- `PENDING → REJECTED`: Unchanged from Spec 027/028.
- `VERIFIED → VOIDED`: Strictly `can_manage_festival(actor, receipt.festival_id)`. Requires non-empty `void_reason` (`max_length=300`). Sets `status=VOIDED`, `voided_by`, `voided_at`, `void_reason`. For every covered payable unit whose `EntryPaymentStatus.verified_receipt_id == receipt.id` (or `status == VERIFIED`):
  - If another active `VERIFIED` receipt covers that same payable unit → keep `VERIFIED` and relink `verified_receipt` to the latest remaining active verified receipt.
  - Else if a `PENDING` receipt covers that payable unit → transition `EntryPaymentStatus` to `PENDING` (`verified_receipt=None`).
  - Else → transition `EntryPaymentStatus` to `UNVERIFIED` (`verified_receipt=None`, `note=""`).
  - Log `HistoryEntry("event.payment_receipt.voided")` with `reference_code`, `verified_amount`, `covered_count`, and masked/safe audit metadata.
- Terminal states: `REJECTED` and `VOIDED` cannot transition (`409 already_reviewed` / `409 receipt_not_verified`).

### 1.2 `events.PaymentReceiptTarget`
| Field | Type | Default / Null | Notes |
| --- | --- | --- | --- |
| `module_name_snapshot` | `CharField(max_length=120)` | `blank=True, default=""` | Frozen EN/primary activity name for historical receipt accuracy. |
| `module_name_hi_snapshot` | `CharField(max_length=120)` | `blank=True, default=""` | Frozen HI activity name. |
| `category_name_snapshot` | `CharField(max_length=120)` | `blank=True, default=""` | Frozen category name. |
| `village_snapshot` | `CharField(max_length=120)` | `blank=True, default=""` | Frozen EN/primary village/unit. |
| `village_hi_snapshot` | `CharField(max_length=120)` | `blank=True, default=""` | Frozen HI village/unit. |
| `fee_amount_snapshot` | `PositiveIntegerField` | `default=0` | Frozen activity fee at verification time. |

---

## 2. Derived Read Models (No Extra Tables Needed)

- **Official Payment Receipt Projection**: Built from `PaymentReceipt` + `targets` + `festival` + `reviewed_by` + `voided_by` (strictly omitting `submitter_phone`, raw `image_url`, and private member PII for non-staff viewers).
- **Payment Reconciliation Summary**: Batched aggregation over `EntryPaymentStatus`, active paid `EventRegistration`s (deduplicated by payable unit), and `PaymentReceipt`s (`PENDING`, `VERIFIED`, `REJECTED`, `VOIDED`), grouped by `ActivityModule` and by `reviewed_by` (verifying organizer).
- **Offline Fee Verification Register**: Batched projection over active `EventRegistration`s + `EntryPaymentStatus` + active `VERIFIED` `PaymentReceipt.reference_code`s, grouped cleanly by Player A–Z, Village/Unit, or Activity.
