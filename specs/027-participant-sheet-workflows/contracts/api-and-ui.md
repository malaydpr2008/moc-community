# API & UI Contracts: Spec 027 — Participant Sheet Workflows

**Feature**: `027-participant-sheet-workflows` | **Date**: 2026-12-21

All REST endpoints are documented with `drf-spectacular` and regenerated into `packages/api-client` (`scripts/api-schema.sh`).
Note on auth status codes: DRF `SessionAuthentication` returns `403` for unauthenticated requests to `IsAuthenticatedMember` views, while `AllowAny` views that explicitly reject unauthenticated withdrawal requests return `401` with `code: "login_required_for_withdraw"`.

---

## 1. Participant Sheet API Extensions

### 1.1 `GET /api/v1/festivals/<slug>/participant-sheet/`
Existing endpoint extended additively (100% backward-compatible):
- Optional query parameter added:
  - `include_withdrawn=1` (honored **strictly** when `is_global_admin(actor)` is `true`, returning `WITHDRAWN`/`DISQUALIFIED` entries alongside active rows so Site Admins can inspect and restore withdrawn entries right on the sheet; silently ignored for all non-Admin callers).
- Top-level fields added:
  - `can_direct_edit: bool` — `true` **strictly** for global Site Admins (`is_global_admin(actor)`); `false` for Organizers, Scorers, Member Managers, Members, and anonymous visitors.
- `filters` extended additively:
  - `villages: string[]` (preserved)
  - `village_options: Array<{ value: string; name: string; name_hi: string }>` (bilingual village selector options; `?village=` server filter and client dropdown match case-insensitively against both `village_unit` and `village_unit_hi`)
- Each `rows[]` item extended additively:
  - `player_name_hi: string` (public-safe)
  - `partner_team_hi: string` (public-safe)
  - `village_unit_hi: string` (public-safe)
  - `members[]` items gain:
    - `display_name_hi: string` (public-safe)
    - `village_unit_hi: string` (public-safe)
    - `is_unclaimed_guest: bool` (public-safe)
    - `is_current_user: bool` (false for anonymous)
    - `has_my_pending_claim: bool` (true only for current signed-in requester; false for everyone else)
  - `staff_fields` (emitted **ONLY** when `is_staff_view == true`):
    - `payment_status: "UNVERIFIED" | "PENDING" | "VERIFIED" | "REJECTED"`
    - `payment_note: string`
  - `staff_members[]` (emitted **ONLY** when `is_staff_view == true` for multi-member rows):
    - `display_name_hi: string`, `village_unit_hi: string`, `payment_status`, `payment_note`
- `?q=` search matches case-insensitively across BOTH English and Hindi fields (`player_name`, `player_name_hi`, `partner_team`, `partner_team_hi`, `village_unit`, `village_unit_hi`, `activity_name`, `activity_name_hi`, `category_name`, `category_name_hi`, and per-member EN/HI names and villages).
- **Offline public cache**: `toPublicOfflineSnapshot` includes `player_name_hi`, `partner_team_hi`, `village_unit_hi`, `members[].display_name_hi`, `members[].village_unit_hi`, and `is_unclaimed_guest`; strictly strips `staff_fields`, `staff_members`, `can_direct_edit`, `is_current_user`, `has_my_pending_claim`, and any payment data.

---

## 2. Edit Suggestions & Guided Partner Workflow Extensions

### 2.1 `POST /api/v1/festivals/<slug>/edit-suggestions/` (`AllowAny`, throttled `20/hour`)
Extended `proposed_changes` allowed keys:
- Existing: `full_name`, `village_unit`, `category_id`, `partner_name`, `withdraw`, `phone`, `date_of_birth`, `approx_age`, `gender`, `father_or_spouse_name`, `district`
- New:
  - `full_name_hi: string` (max 150)
  - `village_unit_hi: string` (max 120)
  - `partner_registration_id: UUID` (must be another active `needs_partner=true` registration in the exact same unlocked `DOUBLES` category, `!= registration_id`)
  - `needs_partner: bool` (only valid for `DOUBLES` categories)
- **New Guards**:
  - `withdraw: true` when unauthenticated → **`401`** `{ code: "login_required_for_withdraw", detail: "login_required_for_withdraw" }`.
  - `partner_registration_id == registration_id` → **`400`** `{ code: "self_partner_not_allowed" }`.
  - Target partner not active / not `needs_partner` / different category → **`400`** `{ code: "partner_not_available" }`.

### 2.2 `GET /api/v1/festivals/<slug>/edit-suggestions/` (Staff review inbox)
Each item in `results[]` gains:
- `player_name_hi: string`
- `is_self_request: bool` (verified signed-in requester matches the target participant)
- `is_mutual_partner_match: bool` (another `PENDING` suggestion exists in reverse direction between the two unpaired Doubles entries)
- `partner_target_summary: { registration_id, player_name, player_name_hi, village_unit, village_unit_hi } | null`
- `before_snapshot` & `current_live_values` include `full_name_hi`, `village_unit_hi`, `needs_partner`.

### 2.3 `POST /api/v1/edit-suggestions/<uuid:suggestion_id>/approve/` (Staff)
- When `proposed_changes.partner_registration_id` is present (and not `withdraw`):
  - Verifies both registrations are still active, `needs_partner=true`, and in the same unlocked `DOUBLES` category (else `409 { code: "partner_no_longer_available" }`).
  - Atomically forms the Doubles `Team` (with both EN and HI pair labels if Hindi names exist), converts source registration in-place, repoints any references from the secondary registration, auto-approves any reciprocal mutual `PENDING` suggestion, deletes the secondary registration, and logs `HistoryEntry`.

---

## 3. "It's Me" Identity Claims & Personal Status Strip

### 3.1 `GET /api/v1/festivals/<slug>/my-sheet-status/` (`IsAuthenticatedMember`)
Returns personal status strip data for the signed-in member:
```json
{
  "member_id": "uuid",
  "display_name": "string",
  "display_name_hi": "string",
  "my_entries": [
    {
      "registration_id": "uuid",
      "module_slug": "string",
      "activity_name": "string",
      "activity_name_hi": "string",
      "category_name": "string",
      "category_name_hi": "string",
      "partner_team": "string",
      "partner_team_hi": "string",
      "needs_partner": false,
      "is_locked_for_draw": false
    }
  ],
  "my_claims": [
    {
      "id": "uuid",
      "reference_code": "CLM-XXXXXX",
      "target_guest_id": "uuid|null",
      "target_guest_name": "string",
      "target_guest_name_hi": "string",
      "target_guest_village": "string",
      "status": "PENDING|APPROVED|REJECTED",
      "review_note": "string",
      "created_at": "iso"
    }
  ],
  "my_edit_suggestions": [
    {
      "id": "uuid",
      "reference_code": "EDT-XXXXXX",
      "player_name": "string",
      "status": "PENDING|APPROVED|REJECTED",
      "review_note": "string",
      "created_at": "iso"
    }
  ],
  "my_payment_status": "UNVERIFIED|PENDING|VERIFIED|REJECTED",
  "my_payment_note": "string",
  "my_payment_receipts": [
    {
      "id": "uuid",
      "reference_code": "PAY-XXXXXX",
      "status": "PENDING|VERIFIED|REJECTED",
      "amount_text": "string",
      "transaction_note": "string",
      "review_note": "string",
      "covered_names": ["string"],
      "image_url": "/api/v1/payment-receipts/<uuid>/image/",
      "created_at": "iso"
    }
  ]
}
```

### 3.2 `POST /api/v1/festivals/<slug>/identity-claims/` (`IsAuthenticatedMember`, throttled `15/hour`)
- Request: `{ target_member_id: UUID, verification_note?: string (max 500) }`
- Guards:
  - Target must be an active unclaimed guest (`is_guest_profile=True, user__isnull=True, deleted_at__isnull=True`) participating in this festival (else `404` or `409 already_claimed`).
  - Duplicate pending claim by same requester for same target → `409 duplicate_pending_claim`.
- Response (`201`): `{ id, reference_code: "CLM-XXXXXX", status: "PENDING", target_member_id, created_at }`.

### 3.3 `GET /api/v1/festivals/<slug>/identity-claims/?status=PENDING|APPROVED|REJECTED|ALL` (Staff `_can_review_intake`)
- Returns `{ counts: { pending, approved, rejected }, results: IdentityClaimStaffItem[] }`.
- Each item contains side-by-side `requester_profile` (name EN/HI, email, phone, village EN/HI, DOB/age, gender) and `target_guest_profile` (name EN/HI, phone, village EN/HI, DOB/age, gender, father/spouse, district, `activities[]`), plus `verification_note`, `status`, `reviewed_by_name`, `reviewed_at`, `review_note`.

### 3.4 `POST /api/v1/identity-claims/<uuid:claim_id>/approve/` & `/reject/` (Staff `_can_review_intake`)
- Request: `{ review_note?: string (max 300) }`
- Approve: atomically merges `target_guest` into `requester`, auto-rejects conflicting pending claims on `target_guest`, records `HistoryEntry("event.identity_claim.approved")`.
- Reject: marks `REJECTED`, leaves guest unclaimed, records `HistoryEntry("event.identity_claim.rejected")`.

---

## 4. Private Payment Receipts API (Q2: B)

### 4.1 `POST /api/v1/festivals/<slug>/payment-receipts/` (`AllowAny`, `MultiPartParser`, throttled `60/hour`)
- Multipart form fields:
  - `image` (required file: JPEG/PNG/WEBP, max 5 MB; Pillow validates, transposes, strips all EXIF/GPS purely in memory via `BytesIO` → `ContentFile` before saving under `private/receipts/<festival_id>/<uuid>.jpg` so corrupt/invalid files never touch disk)
  - `registration_ids` (JSON array or repeated form field of 1..20 active `EventRegistration` UUIDs in this festival)
  - `member_ids` (optional JSON array or repeated form field of specific `MemberProfile` UUIDs within those registrations, for Doubles/Team rows; when omitted, defaults to `[reg.member]` for solo rows or all linked `team.members` with `member__isnull=False` for Doubles/Team rows, and falls back to a `registration`-linked `PaymentReceiptTarget(member=None, participant_name_snapshot=reg.display_name)` when a team row has no linked `MemberProfile`)
  - `amount_text` (optional string, max 40)
  - `transaction_note` (optional string, max 300)
  - `submitter_name` (optional string, max 150; auto-filled from signed-in member if logged in)
  - `submitter_phone` (optional phone string; validated/normalized if provided; staff-only)
- Response (`201`, strictly non-private receipt):
  `{ id, reference_code: "PAY-XXXXXX", status: "PENDING", covered_count: int, created_at }`
  *(NEVER returns `image_url`, member phone, or prior payment status to anonymous callers.)*

### 4.2 `GET /api/v1/festivals/<slug>/payment-receipts/?status=PENDING|VERIFIED|REJECTED|ALL` (Staff `_can_review_intake`)
- Returns `{ counts: { pending, verified, rejected }, results: PaymentReceiptStaffItem[] }`.
- Each item includes `id`, `reference_code`, `status`, `amount_text`, `transaction_note`, `submitter_name`, `submitter_phone`, `uploaded_by_member_name`, `targets: [{ member_id, registration_id, name, name_hi, village, activities[] }]`, `image_url: "/api/v1/payment-receipts/<id>/image/"`, `reviewed_by_name`, `reviewed_at`, `review_note`, `created_at`.

### 4.3 `GET /api/v1/payment-receipts/<uuid:receipt_id>/image/` (`IsAuthenticatedMember`)
- Permission check: `_can_review_intake(actor, receipt.festival)` OR `actor.id == receipt.uploaded_by_member_id` OR `PaymentReceiptTarget.objects.filter(receipt=receipt, member=actor).exists()`.
- Unauthorized / anonymous → `403`.
- Authorized → `FileResponse` (`image/jpeg`, `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`).
- Direct `/media/private/*` URLs blocked with `404` in both Caddy (`Caddyfile.prod`) and Django dev (`config/urls.py`).

### 4.4 `POST /api/v1/payment-receipts/<uuid:receipt_id>/approve/` & `/reject/` (Staff `_can_review_intake`)
- Request: `{ review_note?: string (max 300) }`
- Approve: sets `receipt.status = VERIFIED`, upserts `ParticipantPaymentStatus(status=VERIFIED)` for all covered members in this festival, logs `HistoryEntry("event.payment_receipt.approved")`.
- Reject: sets `receipt.status = REJECTED`, updates covered non-verified members' `ParticipantPaymentStatus` to `REJECTED` (or `PENDING` if another pending receipt exists), logs `HistoryEntry("event.payment_receipt.rejected")`.

---

## 5. Site Admin Direct Edit API (Q3: A)

### 5.1 `PATCH /api/v1/festivals/<slug>/participant-sheet/<uuid:registration_id>/direct-edit/` (`IsAuthenticatedMember` + `is_global_admin`)
- Non-Admin (including Event Organizers, Scorers, Member Managers, Members, anonymous) → **`403`**.
- Request body (all fields optional; only supplied fields are updated):
  - `target_member_id?: UUID | null`
  - `full_name?: string`, `full_name_hi?: string`, `village_unit?: string`, `village_unit_hi?: string`
  - `phone?: string`, `date_of_birth?: string | null`, `approx_age?: int | null`, `gender?: string`, `father_or_spouse_name?: string`, `district?: string`, `email?: string`
  - `team_name?: string`, `team_name_hi?: string`
  - `category_id?: UUID`, `status?: "REGISTERED" | "CHECKED_IN" | "WITHDRAWN" | "DISQUALIFIED"`, `seed_number?: int | null`, `needs_partner?: bool`, `requested_partner_name?: string`, `partner_registration_id?: UUID | null`, `notes?: string`
  - `payment_status?: "UNVERIFIED" | "PENDING" | "VERIFIED" | "REJECTED"`, `payment_note?: string`
  - `confirm_locked_structural?: bool` (default `false`)
  - `override_cap?: bool` (default `true` for Site Admin)
- Guards:
  - Structural change (`category_id` change or `status` → `WITHDRAWN`/`DISQUALIFIED`) on a draw-locked or live/completed registration without `confirm_locked_structural: true` → **`409`** `{ code: "locked_structural_confirmation_required" }`.
- Response (`200`, `AdminDirectEditResponseSerializer`):
  `{ registration_id: UUID, category_id: UUID, status: RegistrationStatusEnum, updated: true }` (frontend refreshes the Participant Sheet after save) + logs `HistoryEntry("event.participant.direct_edited")` with `core.history.diff` privacy masking.

---

## 6. Bilingual Excel Import & Export Extensions (Q1: A)

- `GET /api/v1/festivals/<slug>/import/registrations/template/`:
  - Guided registration Excel template updated with optional `Player Name (HI)` and `Village / Unit (HI)` columns plus concise bilingual instructions explaining both combined EN+HI upload and second-language Translation Sheet enrichment.
- `GET /api/v1/festivals/<slug>/export/registrations/?mode=public|staff|translation[&bilingual=1]`:
  - `mode=translation` (staff-only): downloads bilingual enrichment workbook (`Registration ID`, `Member ID`, `Serial No`, `Game / Activity`, `Category`, `Player Name (EN)`, `Player Name (HI)`, `Village / Unit (EN)`, `Village / Unit (HI)`, `Partner / Team (EN)`, `Partner / Team (HI)`, `Mobile No.`).
  - `mode=public|staff` with `?bilingual=1`: includes `Player Name (HI)` and `Village / Unit (HI)` alongside existing columns (default without `bilingual=1` preserves exact legacy headers).
- `POST /api/v1/festivals/<slug>/import/registrations/preview/` & `/commit/`:
  - Optional form field `mode=import|enrich` (default `import`; auto-supports combined bilingual EN+HI columns in BOTH modes!).
  - In `enrich` mode: matches existing festival registrations/members by `Registration ID` → `Member ID` → `Mobile No.` + category → `Serial No` + category; updates EN/HI names, villages, and team labels; flags unmatched/ambiguous rows without creating duplicates.

---

## 7. UI Contracts & Visual Standards

- **Highlighted "Suggest Edit" button** (`ParticipantSheet` Card View & Sheet View):
  - Unlocked rows: high-contrast primary accent styling (`bg-primary text-primary-foreground hover:bg-primary/90` in Card View; `border-primary/50 bg-primary/15 text-primary font-semibold hover:bg-primary hover:text-primary-foreground` in Sheet View) — unmistakable separation from neutral metadata and secondary outline actions.
  - Locked rows: muted disabled button with lock icon (Site Admin still sees active direct **"Edit"** button).
- **Row actions layout** (all `min-h-12`, body text `≥ 16 px`, zero horizontal overflow on 360 px mobile):
  - **Primary CTA**: Highlighted **Suggest Edit** (for non-Admins on unlocked rows) OR **Edit** (direct save, strictly for Site Admins).
  - **Secondary actions**:
    - **"It's Me"** (outline button with `<InfoTip />`) when `is_unclaimed_guest === true` (if signed in → opens `IdentityClaimSheet`; if signed out → prompts sign-in with `?next=` return). Shows **"You"** badge when `is_current_user`, or **"Claim Pending"** badge when `has_my_pending_claim`.
    - **"Upload Receipt"** (outline button with receipt icon) on active rows → opens `PaymentReceiptSheet` (supports selecting additional family participants in the same event + client-side image compression).
- **Top "My Entries & Status" Strip** (`MySheetStatusStrip`): rendered above the Participant Sheet filters for signed-in users showing linked activities, partner status, private payment status (with rejection reason & one-tap re-upload), and pending claim/edit badges.
- **Event Manager Requests Tab**: 4 sub-tabs with live pending counts (`Registration Requests`, `Sheet Edit Suggestions`, `"It's Me" Claims`, `Payment Receipts`), aggregated into the main `Requests` tab badge.
- **Bilingual EN/HI Parity**: 100% matching keys in `apps/web/messages/en.json` and `apps/web/messages/hi.json` verified by `check:i18n`.
