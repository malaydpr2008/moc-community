# Data Model: Spec 027 — Participant Sheet Workflows

**Feature**: `027-participant-sheet-workflows` | **Date**: 2026-12-21

## 1. Additive Changes to Existing Models

### 1.1 `accounts.MemberProfile` (Migration `accounts/0008_bilingual_participant_fields.py`)
| Field | Type | Default / Null | Privacy | Notes |
| --- | --- | --- | --- | --- |
| `full_name_hi` | `CharField(max_length=150)` | `blank=True, default=""` | Public-safe display name | Optional Hindi twin of `full_name`. Display fallback: EN shows `full_name`, HI shows `full_name_hi or full_name`. |
| `village_unit_hi` | `CharField(max_length=120)` | `blank=True, default=""` | Public-safe locality (Constitution II v2.2.0) | Optional Hindi twin of `village_unit`. Display fallback: EN shows `village_unit or village_unit_hi`, HI shows `village_unit_hi or village_unit`. |

- `version` and `field_updated_at` updated on every write per Constitution I.
- `accounts/services/guests.py:merge_guest_into_profile` copies missing `full_name_hi` and `village_unit_hi` (and preserves Devanagari `guest.full_name` into `target.full_name_hi` if target has English `full_name` and blank `full_name_hi`).

### 1.2 `events.Team` (Migration `events/0027_sheet_workflows.py`)
| Field | Type | Default / Null | Privacy | Notes |
| --- | --- | --- | --- | --- |
| `name_hi` | `CharField(max_length=120)` | `blank=True, default=""` | Public-safe | Optional Hindi twin of `Team.name`. Auto-synced on Doubles/Team member Hindi rename when auto-derived. |

### 1.3 `events.RegistrationEditSuggestion` (Migration `events/0027_sheet_workflows.py`)
| Field | Change | Notes |
| --- | --- | --- |
| `registration` | `ForeignKey(EventRegistration, on_delete=SET_NULL, null=True, blank=True)` | Changed from `CASCADE` so history/suggestions are preserved if two unpaired registrations are merged into one Doubles pair. |
| `proposed_changes` | JSON payload extended with `full_name_hi`, `village_unit_hi`, `partner_registration_id`, `needs_partner` | Existing validation + new Doubles partner-selection & auth-guarded `withdraw` validation. |

---

## 2. New Models (Migration `events/0027_sheet_workflows.py`)

### 2.1 `events.IdentityClaimRequest` ("It's Me" Player Identity Claim)
| Field | Type | Constraints / Defaults | Privacy |
| --- | --- | --- | --- |
| `id` | `UUIDField` | PK, `default=uuid.uuid4`, `editable=False` | Internal |
| `reference_code` | `CharField(max_length=20)` | `unique=True`, format `CLM-XXXXXX` | Requester & Staff |
| `festival` | `ForeignKey(Festival)` | `on_delete=CASCADE`, `related_name="identity_claims"` | Internal |
| `requester` | `ForeignKey(MemberProfile)` | `on_delete=CASCADE`, `related_name="submitted_identity_claims"` | Staff & Self |
| `target_guest` | `ForeignKey(MemberProfile)` | `on_delete=SET_NULL`, `null=True`, `blank=True`, `related_name="received_identity_claims"` | Staff & Self |
| `target_guest_name_snapshot` | `CharField(max_length=150)` | `blank=True, default=""` | Preserved after merge deletes guest |
| `target_guest_name_hi_snapshot` | `CharField(max_length=150)` | `blank=True, default=""` | Preserved after merge |
| `target_guest_village_snapshot` | `CharField(max_length=120)` | `blank=True, default=""` | Preserved after merge |
| `verification_note` | `TextField(max_length=500)` | `blank=True, default=""` | **Staff-only** (never public) |
| `status` | `CharField(max_length=16)` | `PENDING` (default), `APPROVED`, `REJECTED` | Staff & Self |
| `reviewed_by` | `ForeignKey(MemberProfile)` | `on_delete=SET_NULL`, `null=True`, `blank=True`, `related_name="reviewed_identity_claims"` | Staff |
| `reviewed_at` | `DateTimeField` | `null=True, blank=True` | Staff & Self |
| `review_note` | `CharField(max_length=300)` | `blank=True, default=""` | Staff & Self |
| `created_at` / `updated_at` | `DateTimeField` | `auto_now_add` / `auto_now` | — |

**Indexes & Constraints**:
- `UniqueConstraint(fields=["requester", "target_guest"], condition=Q(status="PENDING", target_guest__isnull=False), name="unique_pending_identity_claim_per_pair")`
- Index `(festival, status, -created_at)`

**State Transitions**:
- `PENDING → APPROVED`: Atomically merges `target_guest` into `requester`, logs `HistoryEntry("event.identity_claim.approved")`, auto-transitions any other `PENDING` claims on `target_guest` to `REJECTED` (`review_note="Already claimed and verified"`).
- `PENDING → REJECTED`: Leaves `target_guest` unclaimed, logs `HistoryEntry("event.identity_claim.rejected")`.
- Terminal states (`APPROVED`, `REJECTED`) cannot transition (`409 already_reviewed`).

---

### 2.2 `events.PaymentReceipt` (Private Offline Payment Proof)
| Field | Type | Constraints / Defaults | Privacy |
| --- | --- | --- | --- |
| `id` | `UUIDField` | PK, `default=uuid.uuid4`, `editable=False` | Private |
| `reference_code` | `CharField(max_length=20)` | `unique=True`, format `PAY-XXXXXX` | Uploader & Staff |
| `festival` | `ForeignKey(Festival)` | `on_delete=CASCADE`, `related_name="payment_receipts"` | Private |
| `image` | `FileField` | `upload_to=private_receipt_upload_to` (`private/receipts/<festival_id>/<uuid>.jpg`) | **Strictly private** (permission-checked endpoint only; EXIF stripped) |
| `image_content_type` | `CharField(max_length=40)` | `default="image/jpeg"` | Private |
| `amount_text` | `CharField(max_length=40)` | `blank=True, default=""` | Private |
| `transaction_note` | `CharField(max_length=300)` | `blank=True, default=""` | Private |
| `uploaded_by_member` | `ForeignKey(MemberProfile)` | `on_delete=SET_NULL`, `null=True`, `blank=True`, `related_name="uploaded_payment_receipts"` | Staff & Self |
| `submitter_name` | `CharField(max_length=150)` | `blank=True, default=""` | Staff-only |
| `submitter_phone` | `CharField(max_length=20)` | `blank=True, default=""` | **Staff-only** |
| `status` | `CharField(max_length=16)` | `PENDING` (default), `VERIFIED`, `REJECTED` | Staff & Uploader/Covered Member |
| `reviewed_by` | `ForeignKey(MemberProfile)` | `on_delete=SET_NULL`, `null=True`, `blank=True`, `related_name="reviewed_payment_receipts"` | Staff |
| `reviewed_at` | `DateTimeField` | `null=True, blank=True` | Staff & Self |
| `review_note` | `CharField(max_length=300)` | `blank=True, default=""` | Staff & Self |
| `created_at` / `updated_at` | `DateTimeField` | `auto_now_add` / `auto_now` | — |

**Indexes**: `(festival, status, -created_at)`.

---

### 2.3 `events.PaymentReceiptTarget` (1..N Family Participants Covered by a Receipt)
| Field | Type | Constraints / Defaults |
| --- | --- | --- |
| `id` | `UUIDField` | PK, `default=uuid.uuid4`, `editable=False` |
| `receipt` | `ForeignKey(PaymentReceipt)` | `on_delete=CASCADE`, `related_name="targets"` |
| `member` | `ForeignKey(MemberProfile)` | `on_delete=SET_NULL`, `null=True`, `blank=True`, `related_name="payment_receipt_targets"` |
| `registration` | `ForeignKey(EventRegistration)` | `on_delete=SET_NULL`, `null=True`, `blank=True`, `related_name="payment_receipt_targets"` |
| `participant_name_snapshot` | `CharField(max_length=150)` | `blank=True, default=""` |
| `participant_name_hi_snapshot` | `CharField(max_length=150)` | `blank=True, default=""` |

**Constraints**: `UniqueConstraint(fields=["receipt", "member"], condition=Q(member__isnull=False), name="unique_receipt_target_member")`.

---

### 2.4 `events.ParticipantPaymentStatus` (Private Per-Member Per-Festival Payment State)
| Field | Type | Constraints / Defaults | Privacy |
| --- | --- | --- | --- |
| `id` | `UUIDField` | PK, `default=uuid.uuid4`, `editable=False` | Private |
| `festival` | `ForeignKey(Festival)` | `on_delete=CASCADE`, `related_name="payment_statuses"` | Private |
| `member` | `ForeignKey(MemberProfile)` | `on_delete=CASCADE`, `related_name="festival_payment_statuses"` | Private |
| `status` | `CharField(max_length=16)` | `UNVERIFIED` (default), `PENDING`, `VERIFIED`, `REJECTED` | **Staff & Signed-In Owner ONLY** |
| `verified_receipt` | `ForeignKey(PaymentReceipt)` | `on_delete=SET_NULL`, `null=True`, `blank=True`, `related_name="+"` | Private |
| `updated_by` | `ForeignKey(MemberProfile)` | `on_delete=SET_NULL`, `null=True`, `blank=True`, `related_name="+"` | Staff |
| `note` | `CharField(max_length=300)` | `blank=True, default=""` | Staff & Self (rejection note) |
| `version` | `PositiveIntegerField` | `default=1` | Sync-compatible |
| `field_updated_at` | `JSONField` | `default=dict, blank=True` | Sync-compatible |
| `updated_at` | `DateTimeField` | `auto_now=True` | — |

**Constraints**: `UniqueConstraint(fields=["festival", "member"], name="unique_payment_status_per_festival_member")`.

**State Transitions**:
- Receipt uploaded (`PENDING`): If member's current `ParticipantPaymentStatus` is `UNVERIFIED` or `REJECTED`, transition to `PENDING` (never downgrade an already `VERIFIED` status).
- Receipt approved (`VERIFIED`): Set `receipt.status = VERIFIED`; for every covered `target.member`, upsert `ParticipantPaymentStatus(status=VERIFIED, verified_receipt=receipt, updated_by=actor, note=review_note)`.
- Receipt rejected (`REJECTED`): Set `receipt.status = REJECTED`; for each covered `target.member` whose status is not `VERIFIED`, set `PENDING` if another pending receipt exists for them else `REJECTED` with `note=review_note`.
- Site Admin direct edit: Can set `ParticipantPaymentStatus.status` directly to any choice (`UNVERIFIED | PENDING | VERIFIED | REJECTED`) with optional `payment_note` and audit history entry.

---

## 3. Privacy & Audit Masking Updates (`core/history.py`)

Add `"payment_note"` and `"verification_note"` to `PRIVATE_FIELDS` (in addition to existing `phone`, `email`, `address`, `date_of_birth`, `approx_age`, `father_or_spouse_name`, `district`, `gender`) so sensitive notes/references never appear raw in general history entries.
