# Data Model: Spec 028 — Pre-Event Fees, Printable Lists, Per-Activity Deadlines & Talent Nominations

**Feature**: `028-pre-event-fees-lists-nominations` | **Date**: 2026-12-21

All schema changes are strictly additive in migration `apps/api/events/migrations/0028_pre_event_fees_nominations.py` (no destructive column drops).

---

## 1. Additive Changes to Existing Models

### 1.1 `events.Festival`
| Field | Type | Default / Null | Privacy | Notes |
| --- | --- | --- | --- | --- |
| `fee_billing_basis` | `CharField(max_length=16)` | `default="PER_ACTIVITY"` | Public | Choices: `PER_ACTIVITY` ("Per activity/game", Q1: A default), `PER_ENTRY` ("Per category entry"). |
| `fee_instructions` | `TextField` | `blank=True, default=""` | Public | Plain-language English venue/offline fee instructions (e.g., cash counter & receipt info). |
| `fee_instructions_hi` | `TextField` | `blank=True, default=""` | Public | Hindi twin of `fee_instructions`. |
| `nominations_open` | `BooleanField` | `default=False` | Public | Enables public Talent Felicitation nomination form. |
| `nominations_close_at` | `DateTimeField` | `null=True, blank=True` | Public | Optional closing timestamp for Talent Nominations. |
| `nomination_instructions` | `TextField` | `blank=True, default=""` | Public | English instructions shown on the Talent Nomination form. |
| `nomination_instructions_hi` | `TextField` | `blank=True, default=""` | Public | Hindi twin of `nomination_instructions`. |
| `nomination_categories` | `JSONField` | `default=list, blank=True` | Public | Data-driven recognition categories: `[{ "slug": str, "name": str, "name_hi": str }]` (max 30). |

### 1.2 `events.ActivityModule`
| Field | Type | Default / Null | Privacy | Notes |
| --- | --- | --- | --- | --- |
| `entry_fee_amount` | `PositiveIntegerField` | `default=0` | Public | Participation fee in whole INR (`0` = free activity). |
| `fee_billing_basis_override` | `CharField(max_length=16)` | `blank=True, default=""` | Public | Optional override (`""`, `"PER_ACTIVITY"`, `"PER_ENTRY"`); empty inherits `Festival.fee_billing_basis`. |
| `entries_close_at` | `DateTimeField` | `null=True, blank=True` | Public | Optional per-activity registration closing timestamp (allows staggered deadlines, e.g., 23 Dec vs. 25 Dec). |
| `counts_toward_cap` | `BooleanField` | `default=True` | Public | When `False`, registering in this activity does not consume `max_sports_per_person` / `max_cultural_per_person`. |
| `intake_prompts` | `JSONField` | `default=list, blank=True` | Public definition | Up to 10 custom bilingual prompts: `[{ "key": str, "label": str, "label_hi": str, "kind": "text"|"choice", "choices": [{ "value": str, "label": str, "label_hi": str }], "required": bool, "is_public": bool (default False) }]`. |
| `rules_declaration_required` | `BooleanField` | `default=False` | Public | When `True`, registrants must tick the mandatory rules checkbox before submitting. |
| `rules_declaration_text` | `CharField(max_length=300)` | `blank=True, default=""` | Public | English declaration statement (e.g., original self-authored work only). |
| `rules_declaration_text_hi` | `CharField(max_length=300)` | `blank=True, default=""` | Public | Hindi twin of `rules_declaration_text`. |

### 1.3 `events.EventRegistration`
| Field | Type | Default / Null | Privacy | Notes |
| --- | --- | --- | --- | --- |
| `custom_intake_responses` | `JSONField` | `default=dict, blank=True` | Staff & owner by default (Q4: A) | `{ prompt_key: answer_str }`; public APIs project ONLY keys whose prompt has `is_public=True`. |
| `rules_declaration_accepted_at` | `DateTimeField` | `null=True, blank=True` | Staff & owner | Timestamp when registrant confirmed the activity's rules declaration. |

### 1.4 `events.PaymentReceiptTarget`
| Change | Details |
| --- | --- |
| Add `module` | `ForeignKey(ActivityModule, on_delete=SET_NULL, null=True, blank=True, related_name="payment_receipt_targets")` |
| Update constraint | Replace `unique_receipt_target_member` (`fields=["receipt", "member"]`) with two partial unique constraints: `unique_receipt_target_member_reg` on `(receipt, member, registration)` when `member__isnull=False, registration__isnull=False`, and `unique_receipt_target_member_noreg` on `(receipt, member)` when `member__isnull=False, registration__isnull=True`. Enables one family/player receipt to cover 2+ distinct games for the same member! |

### 1.5 `events.EventNotice`
| Field | Change | Notes |
| --- | --- | --- |
| `circular_number` | New `CharField(max_length=40, blank=True, default="")` | Optional circular number/label (e.g., `"सूचना क्रमांक 1"` / `"Circular #1"`). |
| `title` | New `CharField(max_length=160, blank=True, default="")` | Optional English circular title. |
| `title_hi` | New `CharField(max_length=160, blank=True, default="")` | Optional Hindi circular title. |
| `text` | Widen `CharField(max_length=500)` → `TextField(max_length=3000, blank=True, default="")` | Supports full official circulars alongside short live notices. |
| `text_hi` | Widen `CharField(max_length=500)` → `TextField(max_length=3000, blank=True, default="")` | Hindi twin up to 3,000 characters. |

### 1.6 `events.EventInfo.contacts` (JSON Schema Extension — No Migration Needed)
Each item in `contacts[]` accepts optional additive keys:
```json
{
  "name": "string",
  "name_hi": "string",
  "role": "string",
  "role_hi": "string",
  "village_unit": "string",
  "village_unit_hi": "string",
  "phone": "string",
  "show_phone": false,
  "module_ids": ["uuid"]
}
```
- `show_phone` strictly defaults to `false`; public serializers strip `phone` unless `show_phone` is `true`.
- Empty `module_ids` = festival-wide contact; non-empty `module_ids` = linked to those specific `ActivityModule`s.

---

## 2. New Models

### 2.1 `events.EntryPaymentStatus` (Private Per-Payable-Unit Payment State)
| Field | Type | Constraints / Defaults | Privacy |
| --- | --- | --- | --- |
| `id` | `UUIDField` | PK, `default=uuid.uuid4`, `editable=False` | Private |
| `festival` | `ForeignKey(Festival)` | `on_delete=CASCADE`, `related_name="entry_payment_statuses"` | Private |
| `member` | `ForeignKey(MemberProfile)` | `on_delete=CASCADE`, `related_name="entry_payment_statuses"` | Private |
| `module` | `ForeignKey(ActivityModule)` | `on_delete=CASCADE`, `related_name="entry_payment_statuses"` | Private |
| `registration` | `ForeignKey(EventRegistration)` | `on_delete=CASCADE`, `null=True, blank=True`, `related_name="entry_payment_statuses"` | `NULL` under `PER_ACTIVITY`; populated under `PER_ENTRY` |
| `status` | `CharField(max_length=16)` | `UNVERIFIED` (default), `PENDING`, `VERIFIED`, `REJECTED` | **Staff & Signed-In Owner ONLY** |
| `fee_amount_snapshot` | `PositiveIntegerField` | `default=0` | Fee due when last recorded/verified |
| `verified_receipt` | `ForeignKey(PaymentReceipt)` | `on_delete=SET_NULL`, `null=True, blank=True`, `related_name="+"` | Private |
| `updated_by` | `ForeignKey(MemberProfile)` | `on_delete=SET_NULL`, `null=True, blank=True`, `related_name="+"` | Staff |
| `note` | `CharField(max_length=300)` | `blank=True, default=""` | Staff & Self (rejection note) |
| `version` | `PositiveIntegerField` | `default=1` | Sync-compatible (Constitution I) |
| `field_updated_at` | `JSONField` | `default=dict, blank=True` | Sync-compatible (Constitution I) |
| `updated_at` | `DateTimeField` | `auto_now=True` | — |

**Constraints & Indexes**:
- `UniqueConstraint(fields=["festival", "member", "module"], condition=Q(registration__isnull=True), name="unique_entry_pay_per_member_module")`
- `UniqueConstraint(fields=["festival", "member", "registration"], condition=Q(registration__isnull=False), name="unique_entry_pay_per_member_reg")`
- Index `(festival, member)` and `(festival, module, status)`.

**Computed Display Status**:
- If `module.entry_fee_amount == 0`: display status is `"FREE"` (`fee_due = 0`), never marked unpaid.
- If `module.entry_fee_amount > 0`: look up `EntryPaymentStatus` matching effective billing basis (`(festival, member, module, registration=None)` for `PER_ACTIVITY`, or `(festival, member, registration)` for `PER_ENTRY`). Default `"UNVERIFIED"` when no row exists.

**State Transitions**:
- Receipt uploaded (`PENDING`): For each covered payable unit whose current status is `UNVERIFIED` or `REJECTED`, upsert `EntryPaymentStatus(status=PENDING)` (never downgrade `VERIFIED`).
- Receipt approved (`VERIFIED`): For each covered payable unit, upsert `EntryPaymentStatus(status=VERIFIED, verified_receipt=receipt, fee_amount_snapshot=module.entry_fee_amount, updated_by=actor, note=review_note)`.
- Receipt rejected (`REJECTED`): For each covered non-`VERIFIED` payable unit, set `PENDING` if another pending receipt covers that same payable unit, else `REJECTED` with `note=review_note`.
- Site Admin direct edit: updates the specific entry's `EntryPaymentStatus` directly without affecting other games!

---

### 2.2 `events.TalentNomination` ("प्रतिभा सम्मान समारोह" Nomination)
| Field | Type | Constraints / Defaults | Privacy |
| --- | --- | --- | --- |
| `id` | `UUIDField` | PK, `default=uuid.uuid4`, `editable=False` | Internal |
| `reference_code` | `CharField(max_length=20)` | `unique=True`, format `NOM-XXXXXX` | Submitter & Staff |
| `festival` | `ForeignKey(Festival)` | `on_delete=CASCADE`, `related_name="talent_nominations"` | Internal |
| `nominee_name` | `CharField(max_length=150)` | Required (at least EN or HI non-empty) | Public ONLY if explicitly published to Honors |
| `nominee_name_hi` | `CharField(max_length=150)` | `blank=True, default=""` | Public ONLY if explicitly published to Honors |
| `father_or_spouse_name` | `CharField(max_length=150)` | `blank=True, default=""` | **Strictly Staff-only** |
| `village_unit` | `CharField(max_length=120)` | `blank=True, default=""` | Public ONLY if published |
| `village_unit_hi` | `CharField(max_length=120)` | `blank=True, default=""` | Public ONLY if published |
| `nominee_phone` | `CharField(max_length=20)` | `blank=True, default=""` | **Strictly Staff-only (never public)** |
| `category_slug` | `CharField(max_length=60)` | `blank=True, default=""` | Recognition category slug |
| `category_label` | `CharField(max_length=120)` | `blank=True, default=""` | Snapshot EN/primary label |
| `category_label_hi` | `CharField(max_length=120)` | `blank=True, default=""` | Snapshot HI label |
| `achievement_title` | `CharField(max_length=160)` | Required | Short achievement headline |
| `achievement_summary` | `TextField(max_length=1000)` | `blank=True, default=""` | Detailed description for staff review |
| `proof_image` | `FileField` | `upload_to=private_nomination_proof_upload_to` (`private/nominations/<festival_id>/<uuid>.jpg`), `blank=True, null=True` | **Strictly private forever (Q3: A); EXIF stripped** |
| `proof_image_content_type` | `CharField(max_length=40)` | `blank=True, default=""` | Private |
| `is_self_nomination` | `BooleanField` | `default=False` | Staff & Submitter |
| `nominator_name` | `CharField(max_length=150)` | `blank=True, default=""` | **Staff-only** |
| `nominator_phone` | `CharField(max_length=20)` | `blank=True, default=""` | **Strictly Staff-only** |
| `submitted_by_member` | `ForeignKey(MemberProfile)` | `on_delete=SET_NULL`, `null=True, blank=True`, `related_name="submitted_nominations"` | Staff & Self |
| `linked_member` | `ForeignKey(MemberProfile)` | `on_delete=SET_NULL`, `null=True, blank=True`, `related_name="received_nominations"` | Staff |
| `linked_award` | `ForeignKey(EventAward)` | `on_delete=SET_NULL`, `null=True, blank=True`, `related_name="source_nominations"` | Created/updated only on explicit publish |
| `status` | `CharField(max_length=16)` | `PENDING` (default), `SHORTLISTED`, `APPROVED`, `REJECTED` | Staff & Self |
| `is_published_to_honors` | `BooleanField` | `default=False` | **Q3: A**: NEVER auto-set to `True` on approve |
| `ceremony_order` | `PositiveIntegerField` | `default=0` | Ordering for ceremony calling sheet |
| `reviewed_by` | `ForeignKey(MemberProfile)` | `on_delete=SET_NULL`, `null=True, blank=True`, `related_name="reviewed_nominations"` | Staff |
| `reviewed_at` | `DateTimeField` | `null=True, blank=True` | Staff & Self |
| `review_note` | `CharField(max_length=300)` | `blank=True, default=""` | Staff & Self |
| `version` | `PositiveIntegerField` | `default=1` | Sync-compatible |
| `field_updated_at` | `JSONField` | `default=dict, blank=True` | Sync-compatible |
| `created_at` / `updated_at` | `DateTimeField` | `auto_now_add` / `auto_now` | — |

**Indexes**: `(festival, status, -created_at)` and `(festival, status, ceremony_order)`.

**State Transitions**:
- `PENDING → SHORTLISTED | APPROVED | REJECTED`
- `SHORTLISTED → APPROVED | REJECTED`
- `APPROVED`: keeps `is_published_to_honors = False` by default (Q3: A).
- Explicit **Publish to Honors** action (only allowed when `status == APPROVED`): sets `is_published_to_honors = True` and creates/updates `linked_award` (`EventAward(published=True)`) with strictly public-safe fields (`title`, `title_hi`, `name`, `note` = village/unit + category; zero phone, zero proof image). **Unpublish** sets `is_published_to_honors = False` and `linked_award.published = False`.

---

## 3. Privacy & Audit Masking Updates (`core/history.py` & `accounts/services/guests.py`)

- Add `"nominee_phone"`, `"nominator_phone"`, and `"nominator_name"` to `PRIVATE_FIELDS` in `apps/api/core/history.py`.
- Extend `merge_guest_into_profile` in `apps/api/accounts/services/guests.py` to transfer `EntryPaymentStatus` (preserving highest rank `VERIFIED > PENDING > REJECTED > UNVERIFIED` per payable unit) and `TalentNomination.linked_member` / `submitted_by_member` without duplicates.
