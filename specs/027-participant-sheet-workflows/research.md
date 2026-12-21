# Research & Design Decisions: Spec 027 — Participant Sheet Workflows

**Feature**: `027-participant-sheet-workflows` | **Date**: 2026-12-21

## R1. Bilingual Participant Data Storage & Existing Data Compatibility

- **Decision**: Add optional Hindi twin fields `full_name_hi` (`max_length=150`) and `village_unit_hi` (`max_length=120`) to `MemberProfile`, and `name_hi` (`max_length=120`) to `Team`. Keep `MemberProfile.full_name` non-empty (if a user enters only Hindi, populate `full_name_hi` and mirror to `full_name` when `full_name` is empty). On render, `en` locale shows `en || hi` and `hi` locale shows `hi || en`.
- **Rationale**: Existing single-script registrations (including the already-imported Hindi sheet on production) store Devanagari in `full_name` and `village_unit`. Keeping `full_name` populated guarantees 100% backward compatibility with brackets, match cards, leaderboards, awards, and Django admin without breaking any existing consumer. When a second-language English sheet is uploaded later for an existing Devanagari `full_name` (detected via `\u0900-\u097F` when `full_name_hi == ""`), the enricher automatically moves the existing Devanagari text to `full_name_hi` and stores the new English text in `full_name`.
- **Alternatives considered**:
  - Making `full_name` blankable and storing Hindi exclusively in `full_name_hi`: rejected because dozens of existing serializers, draw labels, and templates assume `member.full_name` is non-empty.
  - Translating automatically via external ML/transliteration API: rejected because community names have exact family spellings and offline/isolated server operation forbids external API dependencies.

## R2. Bilingual Excel Import, Export & Translation Sheet Workflow (Q1: A)

- **Decision**: Support both workflows inside `events/services/registration_excel.py` and `events/services/excel_io.py`:
  1. **Combined bilingual workbook**: Extend `REGISTRATION_HEADERS` with explicit English/Hindi column pairs (`Player Name (EN)` / `Player Name (HI)`, `Village / Unit (EN)` / `Village / Unit (HI)`, `Partner / Team (EN)` / `Partner / Team (HI)`). Additionally, when a sheet contains *both* an English header (`Player Name`) and a Hindi header (`खिलाड़ी का नाम`) as two separate columns, auto-map them to `full_name` and `full_name_hi` respectively (same for village and partner/team).
  2. **Translation / second-language enrich mode**: Add `GET /api/v1/festivals/<slug>/export/registrations/?mode=translation` (staff-only) exporting `Registration ID`, `Member ID`, `Serial No`, `Game / Activity`, `Category`, `Player Name (EN)`, `Player Name (HI)`, `Village / Unit (EN)`, `Village / Unit (HI)`, `Partner / Team (EN)`, `Partner / Team (HI)`, and `Mobile No.` (reference). Add `mode=enrich` on `FestivalRegistrationImportPreviewView` and `FestivalRegistrationImportCommitView` (and auto-suggest it when `Registration ID` / `Member ID` columns are present) that matches existing festival rows in strict priority order: (1) `Registration ID` / `Member ID`, (2) normalized `Mobile No.` + same category (or unique member in festival), (3) `Serial No` + same category. Never silently create duplicates in `enrich` mode; flag unmatched or ambiguous rows in preview.
  3. Preserve existing `public` and `staff` export column headers unchanged by default (adding optional `?bilingual=1` query param to append Hindi columns) so existing Spec 024/025 export contracts and tests remain green.
  4. Update `D:\Bhattmewara_event\00_docs\EXCEL_IMPORT_FORMAT_GUIDE.md` so the organizer's Excel generator aligns with both formats.
- **Rationale**: Directly fulfills Q1: A while protecting organizers who already have single-language sheets or an external Excel generator from accidental duplicate players.
- **Alternatives considered**:
  - Matching separate English and Hindi sheets purely by row order: rejected as fragile if rows are re-sorted or edited between exports.

## R3. Guided Doubles Partner Matching, Mutual Match Highlight & Safe Pairing

- **Decision**:
  - Extend `RegistrationEditSuggestion.proposed_changes` with `partner_registration_id` (UUID of another active `needs_partner=True` `EventRegistration` in the exact same unlocked `DOUBLES` category), `needs_partner` (bool), `full_name_hi`, and `village_unit_hi`.
  - Compute `is_mutual_partner_match` in 1 batched pass inside `list_festival_edit_suggestions` (checking if the target registration also has a `PENDING` suggestion pointing back to this registration).
  - Make `RegistrationEditSuggestion.registration` nullable (`on_delete=models.SET_NULL, null=True, blank=True`) so pairing/merging never cascade-deletes audit/suggestion records.
  - On approving a `partner_registration_id` suggestion: lock both registrations (`select_for_update`), verify both are still active, `needs_partner=True`, and in the same unlocked `DOUBLES` category (else `409 partner_no_longer_available`), create the `Team` + 2 `TeamMember` rows, convert `reg_a` in-place to the paired `Team` registration (`member=None, team=team, needs_partner=False, requested_partner_name=""`), repoint any pending suggestions/receipt targets from `reg_b` to `reg_a`, auto-approve any reciprocal `PENDING` mutual suggestion from `reg_b` targeting `reg_a`, and delete `reg_b`.
- **Rationale**: Reusing `combine_pair`'s original `reg_a.delete(); reg_b.delete()` would cascade-delete the very `RegistrationEditSuggestion` being approved! Converting `reg_a` in-place + making the FK `SET_NULL` keeps complete suggestion and audit history intact.
- **Alternatives considered**:
  - Separate `PartnerRequest` table: rejected because unifying partner suggestions inside `RegistrationEditSuggestion` keeps one clean inbox item with side-by-side diffs, reference code (`EDT-XXXXXX`), and existing rate limiting.

## R4. Authenticated Withdrawal Guard & Highlighted Action Controls

- **Decision**:
  - Enforce in `submit_edit_suggestion`: if `cleaned_changes.get("withdraw")` is `True` and `actor is None`, raise `ParticipantSheetError("login_required_for_withdraw", http_status=401)`.
  - Emit `is_self_request: bool` on `RegistrationEditSuggestionStaffSerializer` (True when `submitted_by_member_id` matches `reg.member_id`, `target_member_id`, or a linked member of `reg.team`).
  - Gate the withdrawal checkbox in `SuggestEditSheet` when signed out with a clear prompt and sign-in link (`/accounts/moc/login/?next=<current_path>`).
  - Elevate the **"Suggest Edit"** button on unlocked rows (both Card View and Sheet View) from passive `variant="outline"` to a high-contrast primary-accent button (`bg-primary text-primary-foreground hover:bg-primary/90` on Card View primary CTA and distinct `border-primary bg-primary/10 text-primary hover:bg-primary hover:text-primary-foreground` or solid accent in Sheet View) visually separated from secondary outline actions (**"It's Me"**, **"Upload Receipt"**) and muted locked buttons.
- **Rationale**: Eliminates anonymous spoofed withdrawals while keeping typo/village/partner suggestions frictionless, and fixes the user-reported low contrast of the Suggest Edit button.
- **Alternatives considered**:
  - Requiring login for all edit suggestions: rejected because the user specifically requested sign-in for withdrawals only while keeping simple typo suggestions easy for non-technical visitors.

## R5. "It's Me" Identity Claim & Personal "My Entries & Status" Strip

- **Decision**:
  - Add `IdentityClaimRequest` model (`CLM-XXXXXX` reference code) linking a signed-in `requester` (`MemberProfile` with `user__isnull=False`) to an unclaimed `target_guest` (`is_guest_profile=True, user__isnull=True`), with optional staff-only `verification_note` and unique constraint preventing duplicate pending claims per `(requester, target_guest)`.
  - On approval: lock `claim`, `target_guest`, and `requester`, call hardened `merge_guest_into_profile(target_guest, requester)` (extended to also copy `full_name_hi`, `village_unit_hi`, and transfer `Follow`, `RegistrationRequest.matched_member`, `RegistrationEditSuggestion`, `EventFeedbackNote`, `EventAward`, `LastingTeamPlayer`, `PaymentReceiptTarget`, and `ParticipantPaymentStatus`), snapshot the guest's display info on the claim before guest deletion, and auto-reject any other `PENDING` claims targeting that same guest with note `"Already claimed and verified"`.
  - Expose safe booleans per row member (`is_unclaimed_guest`, `is_current_user`, `has_my_pending_claim`) on `ParticipantSheetResponse` and add an authenticated `GET /api/v1/festivals/<slug>/my-sheet-status/` endpoint powering the top **"My Entries & Status"** strip for signed-in users.
- **Rationale**: Reuses the battle-tested atomic guest merge while removing the friction of hand-distributing secret `MOC-XXXX` claim codes.
- **Alternatives considered**:
  - Auto-approving "It's Me" claims by name match without staff review: rejected due to common-name collisions across families and Constitution II privacy protection (unverified accounts must never inherit another member's phone/DOB).

## R6. Private Payment Receipt Upload, EXIF Stripping & Hard Media Isolation (Q2: B)

- **Decision**:
  - Store uploaded receipt images inside `${COMMUNITY_MEDIA_DIR}/private/receipts/<festival_id>/<uuid>.jpg` so they are automatically included in nightly server HDD backups (`compose.prod.yml`) with zero new Docker volumes or production env vars.
  - **Hard static-serving block** (Constitution II):
    - In `infra/docker/Caddyfile.prod`, add `handle /media/private/* { respond 404 }` *before* `handle_path /media/*`.
    - In `apps/api/config/urls.py`, add a `404` route for `^media/private/` *before* `static(settings.MEDIA_URL, ...)` in `DEBUG` mode.
  - Serve receipt images **exclusively** via `GET /api/v1/payment-receipts/<uuid>/image/` with `_can_view_payment_receipt(actor, receipt)` check (`_can_review_intake(actor, receipt.festival)` OR `actor.id == receipt.uploaded_by_member_id` OR `actor.id` in covered target members) returning `FileResponse` with `Cache-Control: private, no-store` and `X-Content-Type-Options: nosniff`.
  - **Sanitization**: Client-side canvas compression (`compressReceiptImage`, max dimension 1600 px, JPEG quality 0.82) reduces huge phone screenshots before upload; server-side Pillow (`PIL.Image` + `ImageOps.exif_transpose`) validates image format (`JPEG`/`PNG`/`WEBP`), enforces ≤ 5 MB raw upload limit, downscales to ≤ 2000 px, converts to RGB, and re-encodes as clean JPEG with zero EXIF/GPS metadata.
  - **Family multi-member coverage**: Model `PaymentReceipt` + `PaymentReceiptTarget` (1..N participants in the same festival) + `ParticipantPaymentStatus` (per-festival, per-member status `UNVERIFIED | PENDING | VERIFIED | REJECTED`).
  - **No-login upload privacy (Q2: B)**: `POST /api/v1/festivals/<slug>/payment-receipts/` allows `AllowAny` with `ScopedRateThrottle` (`payment_receipt_upload: 10/hour`), returns only `{ id, reference_code, status: "PENDING", covered_count, created_at }` (zero image URL or existing payment status), and `ParticipantSheet` emits `payment_status` strictly inside `staff_fields` / `staff_members` (never public).
- **Rationale**: Satisfies Q2: B (frictionless family uploads), Constitution II (zero EXIF/GPS, strict permission-checked serving, zero public financial/payment leaks), and Constitution VI (manual offline receipt proof only—no payment gateway or ticketing; uses existing backed-up HDD media folder).
- **Alternatives considered**:
  - Storing receipt blobs in PostgreSQL `BinaryField`: rejected because bloating `community_db` with hundreds of megabytes of images degrades DB backups and memory on the 1.4 GiB VM.
  - Putting receipts in public `/media/receipts/` with random UUIDs: rejected as a Constitution II violation (members-only/private photos MUST be served only after a permission check).

## R7. Site Admin Instant Direct Edit Without Approval (Q3: A)

- **Decision**:
  - Restrict strictly to global Site Admins via `is_global_admin(actor)` (`RoleAssignment.Role.ADMIN` with `scope_festival_id__isnull=True, scope_module_id__isnull=True`), returning `can_direct_edit: bool` on `ParticipantSheetResponse` and enforcing `403` on `PATCH /api/v1/festivals/<slug>/participant-sheet/<uuid:registration_id>/direct-edit/` for all non-Admins (including festival Organizers).
  - Allow editing all descriptive, bilingual (`full_name`, `full_name_hi`, `village_unit`, `village_unit_hi`, `team_name`, `team_name_hi`), private staff (`phone`, `date_of_birth`, `approx_age`, `gender`, `father_or_spouse_name`, `district`, `email`), operational (`notes`, `seed_number`, `needs_partner`, `requested_partner_name`, `partner_registration_id`, `payment_status`, `payment_note`), and structural (`category_id`, `status`) fields atomically in one transaction without creating a `RegistrationEditSuggestion`.
  - On draw-locked/live categories: descriptive/bilingual/private/payment edits succeed directly; structural changes (`category_id` change or `status` change to `WITHDRAWN`/`DISQUALIFIED`) require `confirm_locked_structural: true` (else `409 locked_structural_confirmation_required`), surfaced as an explicit confirmation warning in `AdminDirectEditSheet`.
  - Log every direct edit in `HistoryEntry` (`action="event.participant.direct_edited"`) via `core.history.diff` (masking all `PRIVATE_FIELDS`).
- **Rationale**: Matches Q3: A exactly—zero two-step approval friction for the Site Admin, strict RBAC isolation from Organizers/staff, full auditability, and safety rails on locked draws.
- **Alternatives considered**:
  - Allowing Organizers to direct-edit unlocked rows: explicitly declined by user (`Q3: A`).
