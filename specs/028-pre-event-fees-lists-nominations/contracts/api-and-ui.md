# API & UI Contracts: Spec 028 — Pre-Event Fees, Printable Lists, Per-Activity Deadlines & Talent Nominations

**Feature**: `028-pre-event-fees-lists-nominations` | **Date**: 2026-12-21

All REST endpoints emit OpenAPI schemas via `drf-spectacular` (regenerated into `packages/api-client` via `scripts/api-schema.sh`).
Add OpenAPI `ENUM_NAME_OVERRIDES` in `apps/api/config/settings/base.py`:
- `"FeeBillingBasisEnum": "events.models.Festival.FeeBillingBasis"`
- `"EntryPaymentDisplayStatusEnum": [("FREE", "Free"), ("UNVERIFIED", "Unverified"), ("PENDING", "Pending"), ("VERIFIED", "Verified"), ("REJECTED", "Rejected")]` *(the 4-state DB status enum on `EntryPaymentStatus.Status` reuses the existing `ParticipantPaymentStatusEnum` cleanly without colliding)*
- `"TalentNominationStatusEnum": "events.models.TalentNomination.Status"`
Add DRF throttle rate:
- `"talent_nominations": "10/hour"`

---

## 1. Festival & Activity Configuration Extensions (US1, US3, US5)

### 1.1 `PATCH /api/v1/festivals/<slug>/` (Festival Organizer / Admin)
Additive writable & readable fields:
- `fee_billing_basis`: `"PER_ACTIVITY" | "PER_ENTRY"` (default `"PER_ACTIVITY"`, Q1: A)
- `confirm_billing_basis_change?: bool` — if changing `fee_billing_basis` while verified `EntryPaymentStatus` rows already exist for the festival, returns **`409`** `{ code: "billing_basis_change_confirmation_required" }` unless `confirm_billing_basis_change: true`.
- `fee_instructions`: string, `fee_instructions_hi`: string
- `nominations_open`: bool, `nominations_close_at`: ISO datetime | null
- `nomination_instructions`: string, `nomination_instructions_hi`: string
- `nomination_categories`: `Array<{ slug: string; name: string; name_hi: string }>` (max 30; slugs validated `[a-z0-9-]`, unique)

### 1.2 `PATCH /api/v1/modules/<uuid:module_id>/` (Festival Organizer / Admin)
Additive writable & readable fields:
- `entry_fee_amount`: int `>= 0` (default `0`)
- `fee_billing_basis_override`: `"" | "PER_ACTIVITY" | "PER_ENTRY"` (default `""`)
- `entries_close_at`: ISO datetime | null
- `counts_toward_cap`: bool (default `true`)
- `intake_prompts`: `Array<{ key: string; label: string; label_hi: string; kind: "text" | "choice"; choices?: Array<{ value: string; label: string; label_hi: string }>; required: boolean; is_public?: boolean }>` (max 10 prompts; `is_public` defaults `false` per Q4: A)
- `rules_declaration_required`: bool (default `false`)
- `rules_declaration_text`: string (max 300), `rules_declaration_text_hi`: string (max 300)

---

## 2. Per-Entry Payment Status & Fee Summary Extensions (US1, Q1: A)

### 2.1 `GET /api/v1/festivals/<slug>/participant-sheet/`
Additive fields (100% backward-compatible):
- Top-level `festival` gains: `fee_billing_basis`, `fee_instructions`, `fee_instructions_hi`, `nominations_open`, `nominations_close_at`.
- Each `rows[]` item gains:
  - `entry_fee_amount: int` (public activity fee rule, `0` = free)
  - `public_intake_responses: Array<{ key: string; label: string; label_hi: string; value: string; value_label: string; value_label_hi: string }>` — strictly filtered to prompts with `is_public === true` (Q4: A).
  - Inside `staff_fields` (**ONLY** when `is_staff_view === true`, never public):
    - `payment_status: "FREE" | "UNVERIFIED" | "PENDING" | "VERIFIED" | "REJECTED"` (computed per payable unit!)
    - `fee_due: int` (`0` when `FREE` or `VERIFIED`, else `entry_fee_amount`)
    - `payment_note: string`
    - `custom_intake_responses: Array<{ key: string; label: string; label_hi: string; value: string; is_public: boolean }>`
    - `rules_declaration_accepted_at: string | null`
  - Inside `staff_members[]` (**ONLY** when `is_staff_view === true`):
    - `payment_status: "FREE" | "UNVERIFIED" | "PENDING" | "VERIFIED" | "REJECTED"` (per member's payable unit for this entry)
    - `fee_due: int`
- **Offline public cache** (`toPublicOfflineSnapshot`): retains `entry_fee_amount` and `public_intake_responses`; strictly strips all `staff_fields`, `staff_members`, `payment_status`, `fee_due`, and staff-only intake responses.

### 2.2 `GET /api/v1/festivals/<slug>/my-sheet-status/` (`IsAuthenticatedMember`)
Extended additively:
- Each `my_entries[]` item gains:
  - `module_id: UUID`
  - `entry_fee_amount: int`
  - `payment_status: "FREE" | "UNVERIFIED" | "PENDING" | "VERIFIED" | "REJECTED"`
  - `payment_note: string`
  - `custom_intake_responses: Array<{ key: string; label: string; label_hi: string; value: string; value_label: string; value_label_hi: string }>` (for a pair or team entry, only answers marked public: the entry holds one shared set of answers)
- Top-level `fee_summary` added (private to signed-in member):
  ```json
  {
    "total_payable": 200,
    "verified_amount": 100,
    "pending_amount": 0,
    "balance_due": 100,
    "paid_units_count": 1,
    "unpaid_units_count": 1
  }
  ```
  *(Deduplicates payable units accurately under `PER_ACTIVITY` billing so Singles + Doubles in the same game count once!)*

### 2.3 `POST /api/v1/festivals/<slug>/payment-receipts/` (`AllowAny`, throttled `10/hour`)
- Accepts 1..20 `registration_ids` across one or multiple family members (now explicitly allowing **multiple distinct paid games for the same member** in a single receipt!).
- Rejects submissions containing exclusively zero-fee (`entry_fee_amount == 0`) activities with **`400`** `{ code: "no_payable_entries_selected" }` (if any payable activity exists in the festival; allows legacy zero-fee festivals smoothly when no module configures fees).
- On approve/reject: updates `EntryPaymentStatus` **strictly for the covered payable units** without marking unrelated unpaid games as paid!
- `GET /api/v1/festivals/<slug>/payment-receipts/` (Staff) includes per-target `module_name`, `module_name_hi`, `category_name`, `entry_fee_amount`, plus `expected_total_fee` (deduplicated by payable unit — `(member, module)` under `PER_ACTIVITY` billing and `(member, registration)` under `PER_ENTRY` billing — so selecting both Singles and Doubles of the same paid game under `PER_ACTIVITY` counts that game's fee once).

### 2.4 `PATCH /api/v1/festivals/<slug>/participant-sheet/<uuid:registration_id>/direct-edit/` (Site Admin)
- Updating `payment_status` / `payment_note` writes to the specific entry's `EntryPaymentStatus` (for this registration's payable unit) instead of overwriting all games for that member.

---

## 3. Staggered Deadlines, Cap Exemption & Custom Intake Prompts (US3, Q4: A)

### 3.1 `GET /api/v1/festivals/<slug>/intake/options/` (`AllowAny`)
- Top-level gains `fee_billing_basis`, `fee_instructions`, `fee_instructions_hi`, `entries_close_at`.
- Each `modules[]` item gains:
  - `entry_fee_amount: int`
  - `effective_fee_billing_basis: "PER_ACTIVITY" | "PER_ENTRY"`
  - `entries_close_at: string | null`
  - `is_registration_closed: bool`
  - `counts_toward_cap: bool`
  - `intake_prompts: IntakePrompt[]`
  - `rules_declaration_required: bool`
  - `rules_declaration_text: string`, `rules_declaration_text_hi: string`
  - `coordinators: PublicCoordinator[]` (strictly strips `phone` when `show_phone` is false!)

### 3.2 `POST /api/v1/festivals/<slug>/intake/requests/` (`AllowAny`, throttled)
- Each `items[]` entry accepts optional:
  - `custom_responses?: Record<string, string>` (validated against `module.intake_prompts`: unknown keys ignored/rejected, required prompts enforced, choice values validated, text max 200 chars → **`400`** `{ code: "intake_prompt_required" | "invalid_intake_prompt_value", module_id, prompt_key }`)
  - `rules_declaration_accepted?: bool` (required `true` when `module.rules_declaration_required` is `true` → **`400`** `{ code: "rules_declaration_required", module_id }`)
- Per-activity deadline guard: computes `effective_close_at = module.entries_close_at or festival.entries_close_at` (module override wins when set); if `effective_close_at` is not `None` and `<= now` (or `module.live_status != UPCOMING`), rejects with **`409`** `{ code: "activity_registration_closed", module_id }`.
- Cap evaluation: `evaluate_selection_caps` and `evaluate_member_combined_caps` skip modules with `counts_toward_cap=False`, while strictly enforcing festival caps on all `counts_toward_cap=True` modules.

---

## 4. Talent Felicitation Nominations API (US4, Q3: A)

### 4.1 `GET /api/v1/festivals/<slug>/talent-nominations/options/` (`AllowAny`)
Returns `{ nominations_open, nominations_close_at, is_closed, instructions, instructions_hi, categories: [{ slug, name, name_hi }] }`.

### 4.2 `POST /api/v1/festivals/<slug>/talent-nominations/` (`AllowAny`, `MultiPartParser`, throttled `10/hour`)
- Multipart fields: `nominee_name`, `nominee_name_hi?`, `father_or_spouse_name?`, `village_unit?`, `village_unit_hi?`, `nominee_phone?`, `category_slug?`, `achievement_title` (required), `achievement_summary?`, `proof_image?` (optional JPEG/PNG/WEBP ≤ 5 MB, sanitized in memory with zero EXIF/GPS under `private/nominations/<festival_id>/<uuid>.jpg`), `is_self_nomination?`, `nominator_name?`, `nominator_phone?`.
- Guards: rejects when `!festival.nominations_open` or `nominations_close_at <= now` (`409 nominations_closed`); validates phone numbers if provided (`400 invalid_phone`).
- Response (`201`, strictly non-private receipt): `{ id, reference_code: "NOM-XXXXXX", status: "PENDING", created_at }`.

### 4.3 `GET /api/v1/festivals/<slug>/talent-nominations/?status=PENDING|SHORTLISTED|APPROVED|REJECTED|ALL` (Staff `_can_review_intake`)
- Returns `{ counts: { pending, shortlisted, approved, rejected, published }, results: TalentNominationStaffItem[] }`.
- Includes potential duplicate flags (`possible_duplicate_ids: UUID[]` computed in 1 batched pass by normalized nominee name + village), private contact details, `has_proof_image`, `proof_image_url: "/api/v1/talent-nominations/<id>/proof/" | null`, `is_published_to_honors`, `ceremony_order`.

### 4.4 `GET /api/v1/talent-nominations/<uuid:nomination_id>/proof/` (`IsAuthenticatedMember`)
- Strictly gated by `_can_review_intake(actor, nom.festival)` OR `actor.id == nom.submitted_by_member_id` (403 for everyone else, including anonymous).
- Returns `FileResponse` (`image/jpeg`, `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`).
- Direct `/media/private/*` blocked with `404` by existing Caddy + Django rules.

### 4.5 Staff Decision & Publishing Endpoints (Staff `_can_review_intake`)
- `POST /api/v1/talent-nominations/<uuid:nomination_id>/review/`: `{ status: "SHORTLISTED" | "APPROVED" | "REJECTED", review_note?: string, ceremony_order?: int, linked_member_id?: UUID | null }`
  - Approving **NEVER** sets `is_published_to_honors = True` automatically (Q3: A). Logs `HistoryEntry` with private phones masked.
- `POST /api/v1/talent-nominations/<uuid:nomination_id>/publish/` & `/unpublish/`:
  - Requires `status == "APPROVED"` (else `409 nomination_not_approved`).
  - Publish sets `is_published_to_honors = True` and upserts `linked_award` (`EventAward(published=True)`) exposing strictly public-safe fields (display name, village/unit, category, achievement title — zero phones, zero proof image). Logs `HistoryEntry`.

---

## 5. Official Numbered Circulars & Activity Coordinators (US5)

### 5.1 `GET/POST /api/v1/festivals/<slug>/notices/` & `PATCH/DELETE /api/v1/notices/<uuid:notice_id>/`
- Add optional fields to `EventNoticeSerializer` & `EventNoticeWriteSerializer`:
  - `circular_number: string` (max 40, default `""`)
  - `title: string` (max 160, default `""`)
  - `title_hi: string` (max 160, default `""`)
- Widen `text` and `text_hi` `max_length` from `500` → `3000`.

### 5.2 `GET/PATCH /api/v1/festivals/<slug>/info/`
- Extend `EventInfoContactSerializer` with optional `village_unit`, `village_unit_hi`, and `module_ids: UUID[]` (validated against `festival.modules`).
- Public reads strictly strip `phone` whenever `show_phone` is false.
- Festival/module detail and intake options include `coordinators[]` filtered to contacts matching that `module_id` (or festival-wide when `module_ids` is empty).

---

## 6. UI Contracts & New Routes

- **Public Print Verification View** (`/[locale]/events/[slug]/participants/print`):
  - Print-ready A4 layout grouped by Activity → Category with language selector (`EN` / `HI` / `EN + HI`), activity/category filter, serial numbers, bilingual names, villages, partner/team status, clean category page breaks, **Print / Save as PDF** button, and **Copy WhatsApp Share Notice** button (`print:hidden`). Zero PII.
- **Staff Check-In Clipboard Sheet** (`/[locale]/work/events/[slug]/print-checkin`):
  - Staff-only print layout grouped by Activity → Category with father/spouse name, mobile, per-entry fee due & payment status, and wide blank printable columns (`Cash Receipt No.`, `Present`, `Signature`).
- **Talent Nomination Public Form** (`/[locale]/events/[slug]/nominations`) + **Ceremony Calling Sheet** (`/[locale]/work/events/[slug]/print-honors`):
  - Guided bilingual self/third-party nomination form with client-side image compression (`compressReceiptImage` reused), reference code `NOM-XXXXXX`, and offline notice.
  - Event Manager Requests tab expanded to 5 sub-tabs (`Registration Requests`, `Sheet Edit Suggestions`, `"It's Me" Claims`, `Payment Receipts`, `Talent Nominations`) with live aggregated pending count.
- **Activity Settings & Circulars UI**:
  - Per-activity fee, billing override, deadline, cap-inclusion toggle, custom intake prompt builder (with `Show publicly` default-off toggle), and rules declaration editor in Event Manager.
  - Full-length circular composer (`Circular #`, `Title EN/HI`, `Body EN/HI` up to 3,000 chars) + one-tap Copy/Share button on each circular card.
  - Activity-linked Coordinator cards on activity pages and registration cards with one-tap Call / WhatsApp buttons shown strictly when `show_phone === true`.
- **Accessibility & i18n**: All controls `min-h-12`, body text `≥ 16 px`, zero horizontal overflow on 360 px mobile, 100% EN/HI parity in `en.json` and `hi.json`.
