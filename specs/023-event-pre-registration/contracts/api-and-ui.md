# Interface Contracts: API & UI (`023-event-pre-registration`)

**Feature**: `023-event-pre-registration` | **Date**: 2026-12-20

All new REST endpoints live under `/api/v1/`, publish OpenAPI schemas via `drf-spectacular`, and regenerate typed client definitions into `packages/api-client/src/schema.d.ts` via `just api-schema`.

---

## 1. Public Endpoints (No Login Required; Throttled)

### 1.1 `GET /api/v1/festivals/{slug}/intake/options/`
Returns the public registration form options for a published event (zero private data).
- **Auth**: `AllowAny`
- **Response `200`**:
  - `festival`: `{ id, slug, title, title_hi, start_date, end_date, venue, venue_hi, public_intake_open }`
  - `modules`: ordered array of `{ id, name, name_hi, kind, template_type, categories: [{ id, name, name_hi, entry_type, age_min, age_max, age_group_filter, gender_filter, registration_open, is_locked, max_participants, active_count }] }`
  - `age_on`: ISO date (`festival.start_date` or local today)
- **Errors**: `404` if festival unpublished/not found.

### 1.2 `POST /api/v1/festivals/{slug}/intake/check-duplicate/`
**Removed by spec 037 (FR-011)**: nobody may ask whether a person is known. The server joins sure matches itself.

Privacy-safe duplicate pre-check before submitting (Q2: A — never reveals names, IDs, or which field matched).
- **Auth**: `AllowAny` | **Throttle**: `intake_duplicate_check` (`20/minute` per IP)
- **Request**: `{ full_name: string (min 3 chars, required), father_or_spouse_name?: string, village_unit?: string, phone?: string }`
- **Response `200`**: `{ possible_match: boolean }`

### 1.3 `POST /api/v1/festivals/{slug}/intake/`
Submit a new multi-event registration, additional-event request, or correction request.
- **Auth**: `AllowAny` | **Throttle**: `intake_submit` (`15/minute` per IP)
- **Request**:
  ```json
  {
    "idempotency_key": "client-uuid",
    "website": "",
    "request_type": "NEW | ADD_EVENTS | CORRECTION",
    "full_name": "string",
    "father_or_spouse_name": "string?",
    "gender": "MALE | FEMALE | OTHER | PREFER_NOT_TO_SAY | ''",
    "date_of_birth": "YYYY-MM-DD | null",
    "approx_age": "1..120 | null",
    "village_unit": "string?",
    "district": "string?",
    "phone": "string?",
    "is_on_behalf": false,
    "submitted_by_name": "string?",
    "submitted_by_phone": "string?",
    "correction_note": "string?",
    "items": [
      {
        "category_id": "uuid",
        "partner_mode": "NONE | NAMED | LOOKING",
        "partner_name": "string?",
        "partner_phone": "string?",
        "performance_title": "string?"
      }
    ]
  }
  ```
- **Validation**:
  - Rejects `website` non-empty silently (returns dummy receipt shape with `status: "WAITING"` without writing).
  - Rejects invalid calendar `date_of_birth` or future date (`400 invalid_date_of_birth`).
  - Rejects `approx_age` outside `1..120` (`400 invalid_approx_age`).
  - Rejects `partner_mode == "NAMED"` with empty `partner_name` (`400 partner_name_required`).
  - Rejects closed intake (`403 intake_closed`).
  - Replays existing receipt (`200`) if `(festival, idempotency_key)` already exists.
- **Response `201`** (or `200` on replay):
  ```json
  {
    "reference_code": "REG-A7K2M9",
    "request_type": "NEW",
    "status": "AUTO_ADDED | WAITING",
    "full_name": "string",
    "village_unit": "string",
    "items": [
      { "module_label": "string", "category_label": "string", "partner_mode": "LOOKING" }
    ],
    "created_at": "iso-timestamp",
    "has_warnings": false
  }
  ```
  *(Zero phone numbers, emails, DOBs, father's/husband's names, districts, or matched-member clues returned.)*

### 1.4 `GET /api/v1/festivals/{slug}/intake/status/{reference_code}/`
Privacy-safe receipt status lookup (strictly by reference code).
- **Auth**: `AllowAny` | **Throttle**: `intake_status` (`30/minute` per IP)
- **Response `200`**: Same non-private summary shape as `1.3` plus `review_note` (only when `status == "REJECTED"`) and `updated_at`.
- **Errors**: `404` if code not found for this festival.

---

## 2. Staff Intake Review Endpoints

**Auth**: `IsAuthenticatedMember` + (`can_manage_festival(profile, festival.id)` OR `member_is_member_staff(profile)`). Returns `403` for regular members, `SCORER`, `JUDGE`, `EDITOR`, and `TEAM_MANAGER`.

### 2.1 `GET /api/v1/festivals/{slug}/requests/`
Query params: `?status=WAITING|AUTO_ADDED|APPROVED|MERGED|REJECTED|UNDONE`, `?type=NEW|ADD_EVENTS|CORRECTION`, `?q=<search>`.
- **Response `200`**:
  - `counts`: `{ waiting, auto_added, approved, merged, rejected, undone }`
  - `results`: array of `RegistrationRequestStaffSerializer` (full identity snapshot including submitter contact, `phone_raw`, `warnings`, `items`, `version`, `updated_at`, plus `candidate_matches`: array of `{ id, full_name, father_or_spouse_name, village_unit, district, phone, date_of_birth, approx_age, gender, signed_in, match_reasons: ["phone"|"name_village"|"name_father"|"name"], existing_category_ids: [...] }` and `matched_member_summary`).

### 2.2 `POST /api/v1/requests/{request_id}/approve/`
Approve a `WAITING` request as a brand-new participant card + registrations.
- **Request**: `{ base_version?: number, review_note?: string, category_ids?: uuid[] }` (allows staff to selectively omit a flagged item if needed).
- **Errors**: `409 already_reviewed` (includes `{ reviewed_by_name, reviewed_at, current_status }`), `409 bracket_locked` (with `category_ids`).
- **Response `200`**: Updated `RegistrationRequestStaffSerializer` (`status: "APPROVED"`, `matched_member_id`, `created_registration_ids`).

### 2.3 `POST /api/v1/requests/{request_id}/merge/`
Merge a `WAITING` or `AUTO_ADDED` request into an existing `MemberProfile` with explicit conflict choices (never silent overwrites).
- **Request**:
  ```json
  {
    "base_version": 1,
    "target_member_id": "uuid",
    "field_choices": {
      "full_name": "existing | incoming",
      "father_or_spouse_name": "existing | incoming",
      "gender": "existing | incoming",
      "date_of_birth": "existing | incoming",
      "approx_age": "existing | incoming",
      "village_unit": "existing | incoming",
      "district": "existing | incoming",
      "phone": "existing | incoming"
    },
    "add_items": true,
    "review_note": "string?"
  }
  ```
- **Errors**: `409 already_reviewed`, `409 bracket_locked`, `404` target member missing/deleted.
- **Response `200`**: Updated `RegistrationRequestStaffSerializer` (`status: "MERGED"`).

### 2.4 `POST /api/v1/requests/{request_id}/apply-correction/`
Apply a `CORRECTION` or `ADD_EVENTS` request to `target_member_id` (optionally updating chosen identity fields, adding missing registrations, or removing a requested registration while honoring locked-bracket guards).
- **Request**: `{ base_version?: number, target_member_id: uuid, field_choices: {...}, add_category_ids?: uuid[], remove_registration_ids?: uuid[], review_note?: string }`
- **Errors**: `409 already_reviewed`, `409 bracket_locked` (with `match_ids`).
- **Response `200`**: Updated `RegistrationRequestStaffSerializer` (`status: "APPROVED"`).

### 2.5 `POST /api/v1/requests/{request_id}/reject/`
- **Request**: `{ base_version?: number, review_note?: string }`
- **Response `200`**: Updated `RegistrationRequestStaffSerializer` (`status: "REJECTED"`).

### 2.6 `POST /api/v1/requests/{request_id}/undo/`
Reverse an `AUTO_ADDED` request: removes `created_registration_ids` (refused with `409 bracket_locked` if any is already in a locked draw/match) and soft-deletes the auto-created guest card if it has no other registrations/matches/teams.
- **Request**: `{ base_version?: number, review_note?: string }`
- **Response `200`**: Updated `RegistrationRequestStaffSerializer` (`status: "UNDONE"`).

---

## 3. Doubles “Looking for a Partner” Endpoints

### 3.1 `POST /api/v1/categories/{category_id}/pairs/combine/`
Combine two active `needs_partner=True` registrations in a `DOUBLES` category into one official `Team` pair entry.
- **Auth**: `IsAuthenticatedMember` + `can_enter_people(profile, category.module)`
- **Request**: `{ registration_a_id: uuid, registration_b_id: uuid, pair_name?: string }`
- **Errors**: `400` if same registration, not `DOUBLES`, or either entry is not `needs_partner=True`.
- **Response `201`**: `EventRegistrationPublicSerializer` of the newly created pair entry.

### 3.2 Extended Existing Registration Endpoints
- `POST /api/v1/categories/{category_id}/registrations/` & `POST /api/v1/categories/{category_id}/pairs/`: support `needs_partner: true` (creates `member`-backed unpaired `DOUBLES` registration) and `requested_partner_name`. `CategoryPairCreateView` also checks active `needs_partner=True` solo registrations for `member_a_id`/`member_b_id`, returning `409 already_entered` so nobody is listed both unpaired and inside a pair.
- `EventRegistrationPublicSerializer`: add `village_unit` (non-PII locality), `needs_partner` (`bool`), and `requested_partner_name` (staff-only? Actually `requested_partner_name` is omitted publicly — only `needs_partner: true` and `village_unit` are public!).
- `CategoryDetailSerializer` & `DrawView`: add `unpaired_count: number` so bracket builders warn when unpaired entries remain.

---

## 4. Verification Summary Endpoint

### 4.1 `GET /api/v1/festivals/{slug}/verification-summary/`
- **Auth**: `IsAuthenticatedMember` + (`can_manage_festival(profile, festival.id)` OR `member_is_member_staff(profile)`)
- **Response `200`**:
  - `counts`: `{ approved_entries, waiting_requests, auto_added_requests, unpaired_doubles, missing_dob, missing_phone, missing_village }`
  - `by_activity`: `[{ module_id, module_name, module_name_hi, category_id, category_name, category_name_hi, entry_type, entry_count, unpaired_count, entries: [{ display_name, village_unit, needs_partner, team_members }] }]`
  - `by_village`: `[{ village_unit, people_count, entries: [{ display_name, activities: [string] }] }]`
  - `share_links`: `{ list_url, register_url }`
  - *(Zero phone, email, address, DOB, `approx_age`, `father_or_spouse_name`, or `district` fields anywhere in this payload.)*

---

## 5. Offline Sync Integration

- **Push** (`POST /api/v1/sync/push/`): accepts `entity_type: "RegistrationRequest"` with payload `{ action: "approve"|"merge"|"apply_correction"|"reject"|"undo", ... }` and `base_version`. Returns `APPLIED` / `ALREADY_APPLIED` / `REJECTED_FORBIDDEN` / `CONFLICT`.
- **Pull** (`POST /api/v1/sync/pull/`): adds `registration_requests` array **only** when the authenticated user has `can_manage_festival` on that festival or `MEMBER_MANAGER` / global Admin/Organizer role.

---

## 6. Member Identity & Bulk Import Upgrades

- `SelfMemberProfileSerializer`, `AdminMemberProfileSerializer`, `DirectoryMemberSerializer`: expose `village_unit`; expose `father_or_spouse_name` and `district` on Self/Admin/Directory (opted-in only); expose `approx_age` on Self/Admin only (never Directory/Public). Verify `ScorerGuestSerializer` omits `father_or_spouse_name`, `district`, and `approx_age`.
- `AdminMemberListView` (`GET /api/v1/admin/members/?q=`): extend search to include `village_unit` and `district`.
- `MemberMatchSerializer`: add `father_or_spouse_name`, `village_unit`, `district`.
- `ImportColumnsSerializer` (`ignored_sensitive`), `ImportRowSerializer` (`warnings`, `father_or_spouse_name`, `village_unit`, `district`), `ImportEntrySerializer` (`"looking_for_partner"` status), and `ImportWarningSerializer` (new).
- `MemberImportView` / `MemberImportSampleView`:
  - Accepts & generates optional `Father's/husband's name`, `Village/unit`, `District`, `Approx. age`, and `Partner` columns (EN + HI headers).
  - Returns `columns.ignored_sensitive` listing any skipped government-ID columns (such as Aadhaar/PAN/Passport).
  - Row warnings include `phone_conflict` and `possible_duplicate` (without silent overwrites).
  - Supports `"Looking for partner"` doubles entries cleanly in `Entries` / `Partner`.

---

## 7. Frontend Routes & Components

| Route / Component | Audience | Purpose |
| ----------------- | -------- | ------- |
| `apps/web/src/app/[locale]/events/[slug]/register/page.tsx` | Public (no login) | Single mobile-first multi-event registration & correction form (EN/HI, DOB validation, eligibility filter, `Looking for partner`, duplicate warning, receipt + WhatsApp share) |
| `apps/web/src/app/[locale]/events/[slug]/register/status/page.tsx` | Public (no login) | Reference-code-only receipt status checker |
| `apps/web/src/components/domain/events/intake-requests-tab.tsx` | Staff | Workspace `Requests` tab inside `EventManager` (`Waiting`, `Auto-added`, `Approved`, `Merged`, `Rejected`, `Undone`), side-by-side merge diff modal (desktop side-by-side, mobile cards), offline outbox queue |
| `apps/web/src/components/domain/events/verification-summary-panel.tsx` | Staff | Printable public-safe list (*By activity* / *By village/unit*) + missing-info counts + one-tap bilingual WhatsApp summary copy |
| `apps/web/src/components/domain/events/event-manager.tsx` | Staff | Add `Requests` tab (with pending count badge) + Verification Summary button |
| `apps/web/src/components/domain/events/entry-settings.tsx` | Staff | Add `public_intake_open` toggle + copyable `/events/[slug]/register` share link |
| `apps/web/src/components/domain/events/category-list-panel.tsx` | Staff | Add **Looking for a partner** pool strip + one-tap **Pair these two** + warning banner when unpaired entries exist before building bracket |
| `apps/web/src/components/domain/events/pair-entry-sheet.tsx` | Staff | Add **Looking for a partner** option alongside *Pick 2 people* and *Quick pair name* |
| `apps/web/src/app/[locale]/events/[slug]/FestivalHubClient.tsx` & `activities/[moduleSlug]/ModuleDetailClient.tsx` | Public | Show `Register / Add Event / Fix Details` button when `public_intake_open`, display `village_unit` next to display names, and display *Looking for a partner* badge |
| `apps/web/src/app/[locale]/work/members/page.tsx`, `new/page.tsx`, `[id]/page.tsx`, `import/page.tsx` | Staff | Add `father_or_spouse_name`, `village_unit`, `district`, `approx_age` fields + updated import warnings (`phone_conflict`, `possible_duplicate`, `ignored_sensitive`) |
| `apps/web/src/lib/events/intake-api.ts` | Shared | Typed API helpers wrapping `@moc-community/api-client` |
