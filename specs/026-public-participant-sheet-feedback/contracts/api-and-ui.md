# API & UI Contracts: Spec 026

**Feature**: `026-public-participant-sheet-feedback`  
**Date**: 2026-12-21  
**Spec**: [spec.md](./spec.md)

---

## 1. Interactive Participant Sheet API Contract

### 1.1 `GET /api/v1/festivals/<slug:slug>/participant-sheet/`
- **Operation ID**: `getFestivalParticipantSheet`
- **Permissions**: `AllowAny` (returns `404` if festival is unpublished and requester lacks `can_view_festival`).
- **Query Params**:
  - `module`: optional `UUID` or activity `slug` filter
  - `category`: optional `UUID` filter
  - `village`: optional locality substring/exact filter
  - `q`: optional search text (matches player name, partner/team, village/unit)
- **Response (`200 OK`)**:
```json
{
  "festival": {
    "id": "<uuid>",
    "slug": "cultural-and-sports-event",
    "title": "Cultural and Sports Event",
    "title_hi": "सांस्कृतिक और खेल प्रतियोगिता",
    "status": "OPEN_FOR_REGISTRATION",
    "public_intake_open": true
  },
  "is_staff_view": false,
  "counts": {
    "total_rows": 33,
    "unlocked_rows": 33,
    "locked_rows": 0,
    "looking_for_partner": 2
  },
  "filters": {
    "activities": [{ "id": "<uuid>", "slug": "badminton", "name": "Badminton", "name_hi": "बैडमिंटन" }],
    "categories": [{ "id": "<uuid>", "module_id": "<uuid>", "name": "Men Singles", "name_hi": "पुरुष एकल", "entry_type": "SOLO", "is_locked_for_draw": false }],
    "villages": ["बांसवाड़ा", "गरियता", "डूंगरपुर"]
  },
  "rows": [
    {
      "registration_id": "<uuid>",
      "module_id": "<uuid>",
      "module_slug": "badminton",
      "activity_name": "Badminton",
      "activity_name_hi": "बैडमिंटन",
      "play_format": "Singles",
      "group_label": "Men",
      "age_tier": "Open",
      "category_id": "<uuid>",
      "category_name": "Men Singles",
      "category_name_hi": "पुरुष एकल",
      "entry_type": "SOLO",
      "player_name": "कन्दर्प जोशी",
      "partner_team": "",
      "village_unit": "गरियता",
      "status": "REGISTERED",
      "status_label": "Registered",
      "seed_number": null,
      "needs_partner": false,
      "is_locked_for_draw": false,
      "pending_edits_count": 0,
      "members": [{ "member_id": "<uuid>", "display_name": "कन्दर्प जोशी", "village_unit": "गरियता" }]
    }
  ]
}
```
- **Strict Privacy Rule (Constitution II / FR-005)**:
  - When `is_staff_view == false` (anonymous or regular member): `staff_fields` and `staff_members` MUST NOT be present anywhere in `rows` (zero `gender`, `age`, `date_of_birth`, `father_or_spouse_name`, `phone`, `district`, `email`, `notes`, `requested_partner_name`).
  - When `is_staff_view == true` (requester has `can_enter_people` / `can_manage_festival` / global unscoped `MEMBER_MANAGER`): every row includes `"staff_fields": { "gender": "...", "age": 25, "date_of_birth": "2001-07-07", "father_or_spouse_name": "...", "phone": "...", "district": "...", "email": "...", "notes": "..." }` (for solo rows, that member's fields; for multi-member Doubles/Team rows, a clean summary plus per-member staff fields inside `"staff_members": [...]`).

---

## 2. Row Edit Suggestion & Staff Approval API Contracts

### 2.1 `POST /api/v1/festivals/<slug:slug>/edit-suggestions/`
- **Operation ID**: `submitRegistrationEditSuggestion`
- **Permissions**: `AllowAny` (`ScopedRateThrottle` scope `edit_suggestions`, `20/hour`). Returns `404` for unpublished festivals.
- **Request (`application/json`)**:
```json
{
  "registration_id": "<uuid>",
  "target_member_id": "<uuid or null>",
  "proposed_changes": {
    "full_name": "कंदर्प जोशी",
    "village_unit": "गरियता",
    "category_id": "<uuid, optional>",
    "partner_name": "रमेश शर्मा",
    "withdraw": false,
    "phone": "9876543210",
    "date_of_birth": "2001-07-07",
    "approx_age": null,
    "gender": "MALE",
    "father_or_spouse_name": "",
    "district": "डूंगरपुर"
  },
  "reason_note": "Name spelling correction",
  "submitter_name": "Kandarp",
  "submitter_phone": "9876543210"
}
```
- **Validation**:
  - `registration_id` must belong to `festival` and be active (`REGISTERED` / `CHECKED_IN`).
  - Refuses `409 {"code": "category_locked_for_draw", ...}` if `registration.category` has a locked draw or `module.live_status in (LIVE, COMPLETED)` (or if `proposed_changes.category_id` points to a locked category).
  - Refuses `400 {"code": "member_not_editable", ...}` if member-profile fields are proposed for a guest-only Doubles/Team row with no linked `MemberProfile`.
  - Requires at least one non-empty change in `proposed_changes` or non-empty `reason_note` (`400 empty_suggestion`).
  - Validates `phone` (Indian mobile format), `date_of_birth` (valid past date within 125 yrs), `approx_age` (`1..120`), `gender` (valid enum), `reason_note` (≤ 500 chars).
- **Response (`201 Created`)**:
  - `{ "id": "<uuid>", "reference_code": "EDT-XXXXXX", "status": "PENDING", "registration_id": "<uuid>", "created_at": "..." }` (strictly zero PII echoed).

### 2.2 `GET /api/v1/festivals/<slug:slug>/edit-suggestions/` (Staff Review List)
- **Operation ID**: `listFestivalEditSuggestions`
- **Permissions**: `_can_review_intake` (Festival Admin/Organizer or global unscoped `MEMBER_MANAGER`; anonymous callers receive `403` under DRF `SessionAuthentication`).
- **Query Params**: `status` (`PENDING` default | `APPROVED` | `REJECTED` | `ALL`).
- **Response (`200 OK`)**:
  - `{ "counts": { "pending": 3, "approved": 5, "rejected": 1 }, "results": [ { "id", "reference_code", "status", "registration_id", "player_name", "module_id", "activity_name", "activity_name_hi", "category_id", "category_name", "category_name_hi", "target_category_name", "target_category_name_hi", "target_member_id", "target_member_name", "before_snapshot", "proposed_changes", "current_live_values", "reason_note", "submitter_name", "submitter_phone", "submitted_by_member_id", "submitted_by_member_name", "is_locked_for_draw", "reviewed_by_name", "reviewed_at", "review_note", "created_at" } ] }`

### 2.3 `POST /api/v1/edit-suggestions/<uuid:suggestion_id>/approve/` (Staff Approve)
- **Operation ID**: `approveRegistrationEditSuggestion`
- **Permissions**: `_can_review_intake` (`override_cap=true` strictly requires `can_manage_festival`).
- **Request**: `{ "review_note": "", "override_cap": false }` (optional).
- **Behavior**:
  - Atomically verifies suggestion is `PENDING`, the registration is still active (`REGISTERED` / `CHECKED_IN`; else `409 registration_not_active`), and neither source nor target category is locked (`409 category_locked_for_draw`).
  - Applies member field changes (`full_name`, `village_unit`, `phone`, `date_of_birth`, `approx_age`, `gender`, `father_or_spouse_name`, `district`) to `target_member` (returning `409 target_member_missing` if `target_member` was deleted or unresolvable, recalculating `age_group` when `date_of_birth` changes, refreshing auto-derived `team.name` when renaming a member on a paired Doubles/Team row, and bumping `version` + `field_updated_at`).
  - Applies registration changes:
    - `withdraw: true` → sets `registration.status = WITHDRAWN`.
    - `category_id` → requires target category in same festival with matching `entry_type` (`400 incompatible_entry_type` otherwise), checks no duplicate active registration for that member/team in target category (`409 already_registered_in_target`), checks target is unlocked (`409 category_locked_for_draw`), checks participation caps (`override_cap` restricted to `can_manage_festival`), then moves `registration.category` (and `team.category` for Doubles/Team).
    - `partner_name` → updates `requested_partner_name` and sets `needs_partner = True` on solo/unpaired Doubles, or appends the requested partner note into staff-only `notes` on paired/team entries.
    - Bumps `EventRegistration.version` + `field_updated_at` whenever registration fields actually changed (skipping redundant version bumps on `reason_note`-only edits).
  - Records `HistoryEntry("event.edit_suggestion.approved", ...)` and returns updated suggestion.

### 2.4 `POST /api/v1/edit-suggestions/<uuid:suggestion_id>/reject/` (Staff Reject)
- **Operation ID**: `rejectRegistrationEditSuggestion`
- **Permissions**: `_can_review_intake`.
- **Request**: `{ "review_note": "Already corrected in sheet" }` (optional, max 300 chars).
- **Behavior**: Sets `status = REJECTED`, records reviewer + timestamp + `HistoryEntry("event.edit_suggestion.rejected", ...)`, leaves live registration untouched.

---

## 3. Member Comments, Critiques & Improvement Notes API Contracts

### 3.1 `GET /api/v1/festivals/<slug:slug>/feedback/`
- **Operation ID**: `listFestivalFeedbackNotes`
- **Permissions**: `AllowAny` (returns `404` for unpublished festivals unless `can_view_festival`).
- **Query Params**: `module` (optional `UUID` or `slug`), `topic` (optional enum), `include_hidden` (`1` allowed for `can_manage_festival` only).
- **Response (`200 OK`)**:
  - `{ "counts": { "total": 6, "improvement": 3, "question": 1, "critique": 1, "appreciation": 1 }, "can_post": true, "can_moderate": false, "results": [ { "id": "<uuid>", "module_id": "<uuid|null>", "module_name": "Badminton", "module_name_hi": "बैडमिंटन", "topic": "IMPROVEMENT", "body": "...", "author_name": "Ramesh Sharma", "author_village_unit": "Sagwara", "is_mine": false, "status": "VISIBLE", "organizer_reply": "...", "replied_by_name": "Admin", "replied_at": "...", "edited_at": null, "created_at": "..." } ] }`

### 3.2 `POST /api/v1/festivals/<slug:slug>/feedback/`
- **Operation ID**: `createFestivalFeedbackNote`
- **Permissions**: `IsAuthenticatedMember` (anonymous callers receive `403` under DRF `SessionAuthentication`, matching repo convention) + `ScopedRateThrottle` (`feedback_post`, `15/hour`).
- **Request**: `{ "module_id": "<uuid or null>", "topic": "IMPROVEMENT | QUESTION | CRITIQUE | APPRECIATION", "body": "..." }` (`body`: 5–1,000 chars).
- **Response (`201 Created`)**: Serialized feedback note.

### 3.3 `PATCH / DELETE /api/v1/feedback/<uuid:note_id>/`
- **Operation IDs**: `updateFestivalFeedbackNote`, `deleteFestivalFeedbackNote`
- **Permissions**: `IsAuthenticatedMember`; strictly `note.author_id == profile.id` (`403` otherwise).
- **`PATCH`**: Updates `body` and/or `topic`, sets `edited_at`.
- **`DELETE`**: Deletes the member's own note (`204 No Content`).

### 3.4 `POST /api/v1/feedback/<uuid:note_id>/reply/` & `POST /api/v1/feedback/<uuid:note_id>/moderate/`
- **Operation IDs**: `replyFestivalFeedbackNote`, `moderateFestivalFeedbackNote`
- **Permissions**: `can_manage_festival(profile, note.festival_id)` (`403` otherwise).
- **`/reply/`**: `{ "organizer_reply": "..." }` (blank clears reply; non-blank max 1,000 chars sets `replied_by` + `replied_at` + audit log).
- **`/moderate/`**: `{ "status": "HIDDEN | VISIBLE", "reason": "..." }` (updates `status`, `moderated_by`, `moderated_at`, `moderation_reason` + audit log).

---

## 4. UI Contracts (`apps/web`, Bilingual EN/HI, ≥ 48 px Touch Targets, ≥ 16 px Body Text)

1. **Reusable `<InfoTip />` (`apps/web/src/components/ui/info-tip.tsx`)**:
   - Touch-friendly `(i)` button strictly `min-h-12 min-w-12` (`48 px`, per Constitution Principle V) that toggles an accessible popover/dialog on click/tap (closes on Escape or outside tap, never hover-only).
2. **Public Activity Page (`/events/[slug]/activities/[moduleSlug]` — `ModuleDetailClient.tsx`)**:
   - Tab bar order: **`Participants (N)`** first → `Draw` (or `Standings`) → `Matches (N)`.
   - Default active tab: `"participants"` whenever `matches.length === 0` and draw is not locked.
   - Replaces the bare card grid inside the Participants tab with `<ParticipantSheet />` (scoped to the activity/category) + mounts `<EventFeedbackSection />` below for activity feedback.
3. **Festival Master Participants Page (`/events/[slug]/participants` + `EventMenu`)**:
   - Adds **`Participants`** as the **first** item in `EventMenu` (`/events/[slug]/participants`) so any visitor opening the event mini-site sees **Participants** first in the menu!
   - Renders the full-festival `<ParticipantSheet />` (all games & cultural events with Activity, Division, Village/Unit filters, search, Card/Sheet toggle, source-of-truth status banner with Info `(i)` popover, and direct **Suggest Edit** drawer) plus `<EventFeedbackSection />` below.
4. **Suggest Edit Drawer (`SuggestEditSheet` inside `suggest-edit-sheet.tsx`)**:
   - Plain EN/HI title (*"Suggest an Edit"* / *"सुधार का सुझाव दें"*), Info `(i)` banner explaining *"Your change will be reviewed by event organizers before updating the official list."*
   - Pre-fills visible public fields (`Player Name`, `Village / Unit`, `Category / Division`, `Partner / Team`, `Withdraw entry` checkbox); collapses optional **"Update private details (phone, age/DOB, father's name, district)"** section (blind blank inputs — never shows existing private values) + **Reason / Note** textarea + optional submitter name/phone for guests.
   - Displays confirmation screen with `reference_code` (`EDT-XXXXXX`) upon submit.
5. **Organizer Approval Inbox (`IntakeRequestsTab` in `apps/web/src/components/domain/events/intake-requests-tab.tsx`)**:
   - Adds a top-level segmented toggle inside the **Requests** tab: **`Pre-Registrations (N)`** | **`Sheet Edit Suggestions (M)`**. `EventManager` tracks `pendingEditsCount` in dedicated state (independent of `waitingCount` from `fetchVerificationSummary`) and displays `waitingCount + pendingEditsCount` on the `Requests` tab badge.
   - Each Edit Suggestion card shows side-by-side **Current → Suggested** field chips, submitter info (staff-only), reason note, and 1-tap **Approve** / **Reject** buttons (`min-h-12`) with optional review note and cap-override option (for Festival Managers).
6. **Member Comments & Improvement Notes (`EventFeedbackSection` in `event-feedback-section.tsx`)**:
   - Header with Info `(i)` helper explaining community feedback rules.
   - Topic filter chips (`All`, `Improvement`, `Question`, `Critique`, `Appreciation`).
   - Composer: if signed out → friendly card with **`Sign in to post a note`** button linking to `/auth/login?next=<encodedPathname>` (matching `LoginPage`'s validated `next` query param); if signed in → 4 topic buttons + plain textarea (`1,000` char limit) + **`Post Note`** button.
   - Note cards: author name + village/unit, topic badge, timestamp, verbatim note text, highlighted **Organizer Reply** box when replied, author's own **Edit / Delete** (with delete confirmation modal), and Organizer **Reply / Hide** controls.
