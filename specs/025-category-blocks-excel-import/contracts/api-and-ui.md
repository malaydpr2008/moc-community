# API, Excel Workbook & UI Contracts: Spec 025

**Feature**: `025-category-blocks-excel-import`  
**Date**: 2026-12-21  
**Spec**: [spec.md](./spec.md)

---

## 1. Category Module Library API Contracts

### 1.1 `GET / POST / PATCH / DELETE /api/v1/library/category-modules/` (Existing — Extended)
- **Serializer (`CategoryModuleSerializer`)** adds 4 optional fields:
  - `youth_name`: `string` (`maxLength: 120`, default `""`, GROUP only)
  - `youth_name_hi`: `string` (`maxLength: 120`, default `""`, GROUP only)
  - `doubles_name`: `string` (`maxLength: 120`, default `""`, GROUP only)
  - `doubles_name_hi`: `string` (`maxLength: 120`, default `""`, GROUP only)
- **Validation**: Non-empty youth/doubles labels on `FORMAT` or `AGE_TIER` return `400 {"detail": "bad_fields", "message": "..."}`.
- **`POST /api/v1/library/starter/`**: Runs `load_and_link()` including `sync_starter_category_modules()` (activates new 3×3×5 starter set, populates blank youth/doubles labels on `men`/`women`/`mix`, deactivates superseded starter slugs without touching existing categories).

### 1.2 `POST /api/v1/modules/<uuid:module_id>/combine-categories/` (Existing — Enhanced)
- Uses updated `combine_names()` with youth/doubles display overrides and `[Group] [Age tier] [Play format]` ordering.
- Honors explicit `name` / `name_hi` overrides passed from the Category Builder preview rows.

---

## 2. Registration Notes & Mixed Doubles Warning API Contracts

### 2.1 Staff Registration Create / Update & Pair Combine (Existing — Extended)
- **`EventRegistrationCreateSerializer` & `EventRegistrationUpdateSerializer`**: Add optional `notes` (`string`, `maxLength: 500`, `allow_blank: true`).
- **`EventRegistrationPublicSerializer`**: **MUST NEVER include `notes`** (explicitly verified by automated privacy test).
- **Staff registration list/detail** (`GET /api/v1/categories/<uuid:category_id>/registrations/` when requester has `can_enter_people` / staff access, and `PATCH /api/v1/registrations/<uuid:registration_id>/`): Includes `notes` for staff only (omitted for anonymous/non-staff callers).
- **Mixed Doubles Same-Gender Warning**:
  - `POST /api/v1/categories/<uuid:category_id>/pairs/combine/` and staff `POST /api/v1/categories/<uuid:category_id>/registrations/` (with 2 `teammates` in a co-ed `DOUBLES` category) return a non-blocking `warnings: [{ "code": "mixed_doubles_same_gender", "genders": ["MALE", "MALE"] }]` array in the response payload when both partners have known identical gender.

---

## 3. Registration Excel Export, Template & Import API Contracts

### 3.1 Canonical 17-Column Sheet Contract

**Public Export Columns (1–9, zero PII):**
1. `Game / Activity` (`खेल / कार्यक्रम`)
2. `Play Format` (`प्रारूप`)
3. `Group` (`वर्ग`)
4. `Age Tier` (`आयु वर्ग`)
5. `Category` (`श्रेणी`)
6. `Player Name` (`खिलाड़ी का नाम`)
7. `Partner / Team` (`जोड़ीदार / टीम`)
8. `Village / Unit` (`गाँव / इकाई`)
9. `Status` (`स्थिति`)

**Staff-Only Additional Columns (10–17, Staff Export & Import Template):**
10. `Gender` (`लिंग`)
11. `Age` (`आयु`)
12. `Date of Birth` (`जन्म दिनांक`)
13. `Father's / Husband's Name` (`पिता / पति का नाम`)
14. `Mobile No.` (`मोबाइल नं.`)
15. `District` (`जिला`)
16. `Email` (`ईमेल`)
17. `Notes` (`टिप्पणी`)

**Additional Recognized Input Headers on Import (Any Order, EN or HI):**
- Combined `Age / DOB` (`आयु / जन्मदिनांक`)
- Legacy `Display Name`, `Activity`, `Entries`, `Requested Partner`
- Tick-style Play Format columns matched **dynamically** against active `CategoryModule(dimension="FORMAT")` EN/HI names and slugs (plus generic `sgl` / `dbl` abbreviations — zero hardcoded game/format lists in code), containing truthy tick tokens (`✓`, `✔`, `yes`, `y`, `1`, `true`, `हाँ`, `हां`, `tick`)
- Sensitive ignored columns (`Aadhaar`, `PAN`, `Passport`, `UID`, `आधार`, etc.) — always stripped and reported in `ignored_sensitive_columns`.

### 3.2 `GET /api/v1/festivals/<slug:slug>/exports/registrations.xlsx` (Existing — Upgraded)
- **Query params**:
  - `mode`: `"public"` (default) | `"staff"`
  - `category`: optional `UUID` filter (preferred; `category_id` accepted as legacy alias)
  - `module`: optional `UUID` filter (new — export a single activity!)
- **Permissions**:
  - Both `mode=public` and `mode=staff`: Authorized staff only — Festival Admin/Organizer or global `MEMBER_MANAGER` (`_can_export_registrations`); otherwise `401`/`403`. (`mode=public` produces a zero-PII sheet safe for staff to share publicly after downloading.)
- **Response**: `200 application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` with canonical 9 columns (`public`) or 17 columns (`staff`), formula-injection neutralized, frozen header row.

### 3.3 `GET /api/v1/festivals/<slug:slug>/registrations/template.xlsx` (New)
- **Operation ID**: `downloadFestivalRegistrationTemplate`
- **Permissions**: Authenticated festival Admin/Organizer or global `MEMBER_MANAGER` (`_can_export_registrations`).
- **Query params**: `module` (optional `UUID` — pre-fills sample rows with that activity's name).
- **Response**: `200 application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`
  - **Sheet 1 (`Registrations`)**: All 17 canonical headers (required columns marked visually with `*` and amber tint; optional columns light gray tint), frozen row 1, Excel `DataValidation` dropdowns bound to `Reference` sheet for `Game / Activity`, `Play Format`, `Group`, `Age Tier`, `Gender`, `Status` (rows 2–500), plus 3–4 illustrative example rows (Singles, Paired Doubles, Unpaired Doubles, minimal-info row).
  - **Sheet 2 (`Reference`)**: Live lists of the festival's Activities, active Play Formats, active Groups, active Age Tiers, existing Categories, valid Genders, and valid Statuses.

### 3.4 `POST /api/v1/festivals/<slug:slug>/registrations/import/preview/` (New)
- **Operation ID**: `previewFestivalRegistrationImport`
- **Permissions**: `_can_export_registrations` (Festival Admin/Organizer or global `MEMBER_MANAGER`).
- **Request**: `multipart/form-data`
  - `file`: `.xlsx` or `.csv` (required, ≤ 2 MB, ≤ 2,000 rows)
  - `module_id`: optional `UUID` (default activity when `Game / Activity` column is omitted)
  - `on_match`: `"update"` (default) | `"skip"`
- **Response (`200 OK`)**:
```json
{
  "columns": {
    "matched": ["full_name", "activity", "play_format", "group", "age_tier", "partner", "village_unit", "phone", "notes"],
    "tick_formats": ["singles", "doubles"],
    "unknown": ["Sr."],
    "ignored_sensitive": ["Aadhaar"]
  },
  "counts": {
    "source_rows": 30,
    "expanded_entries": 38,
    "members_new": 26,
    "members_update": 4,
    "registrations_new": 34,
    "registrations_update": 2,
    "registrations_same": 1,
    "looking_for_partner": 3,
    "pairs_linked": 3,
    "warnings": 7,
    "problems": 1
  },
  "missing_categories": [
    {
      "key": "<module_id>|age:60-plus|format:doubles|group:men",
      "module_id": "<uuid>",
      "module_name": "Badminton",
      "format_id": "<uuid>",
      "group_id": "<uuid>",
      "age_tier_id": "<uuid>",
      "proposed_name": "Men 60+ Doubles",
      "proposed_name_hi": "पुरुष 60 वर्ष और ऊपर युगल",
      "row_count": 2
    }
  ],
  "rows": [
    {
      "row_key": "17:doubles",
      "source_row": 17,
      "player_name": "Jay Dixit",
      "partner_name": "Deepak Dixit",
      "split_from": "Jay + Deepak Dixit",
      "activity_name": "Badminton",
      "category_name": "Mix Doubles",
      "category_id": "<uuid or null>",
      "missing_category_key": "<key or null>",
      "member_action": "new | update | same | skip | problem",
      "registration_action": "new | update | same | looking_for_partner | pair_linked | skip | problem",
      "status_target": "REGISTERED",
      "parsed_age": 60,
      "parsed_dob": null,
      "warnings": [
        { "code": "possible_duplicate | eligibility_age | eligibility_gender | mixed_doubles_same_gender | cap_exceeded | uncertain_age_dob | category_mismatch | missing_category", "detail": "...", "meta": {} }
      ],
      "problems": [
        { "code": "missing_name | unknown_activity | missing_format | invalid_email | invalid_status | activity_live_locked", "detail": "..." }
      ]
    }
  ]
}
```

### 3.5 `POST /api/v1/festivals/<slug:slug>/registrations/import/commit/` (New)
- **Operation ID**: `commitFestivalRegistrationImport`
- **Permissions**: `_can_export_registrations`.
- **Request**: `multipart/form-data`
  - `file`: `.xlsx` or `.csv` (required)
  - `module_id`: optional `UUID`
  - `on_match`: `"update"` | `"skip"`
  - `create_missing_categories`: boolean (default `false`) — when `true`, atomically creates all valid `missing_categories` before saving registrations
  - `override_cap`: boolean (default `false`) — when `true`, permits importing entries flagged with `cap_exceeded`
  - `skip_row_keys`: optional JSON array of `row_key` strings (lets organizer skip individual warning/namesake rows chosen in preview)
- **Response (`200 OK`)**: Same summary structure plus `saved: true` and `created_categories: [...]`, with audit `ActivityLog` entry `festival.registrations_imported`.
- **Lifecycle & Live-Lock Rule**: Staff Excel import works regardless of `festival.registration_state` (`OPEN` or `CLOSED`), enabling pre-bracket organizer cleanup after closing registration. If a target activity has `live_status` of `LIVE` or `COMPLETED`, creating missing categories or adding new registrations on that activity is blocked by `live_guard` and surfaced as `activity_live_locked` in preview/commit (`409` on commit if unskipped).
- **Error Responses**: `400` (`bad_file`, `too_big`, `too_many_rows`, `no_name_column`, `missing_categories_not_confirmed`, `cap_exceeded_not_overridden`), `403` (permission denied), `404` (festival not found), `409` (`activity_live_locked`).

---

## 4. UI Contracts (`apps/web`, Bilingual EN/HI, ≥ 48 px Touch Targets)

1. **Library Editor (`/work/library` → `Groups` tab)**:
   - Add two collapsible/clean bilingual input pairs to the Group create/edit sheet:
     - *Youth display name (for Under 18 & younger)*: EN (`youth_name`) + HI (`youth_name_hi`)
     - *Doubles display name (when paired with Doubles)*: EN (`doubles_name`) + HI (`doubles_name_hi`)
   - Show a compact live preview line (e.g., *"Under 18 → Boys · Doubles → Mixed"*) and keep Show/Hide toggle for deactivated starter items so admins can inspect or re-enable old blocks anytime.
2. **Category Builder (`CategoryCombiner` in `apps/web/src/components/domain/events/category-combiner.tsx`)**:
   - Mirror the updated `combineModuleNames()` ordering (`[Group] [Age tier] [Play format]`) + youth/doubles override substitution.
   - Allow inline editing of each proposed category name directly in the preview list before clicking Create (touch-friendly `≥ 48 px` rows). Clearing an inline name falls back to the auto-generated name; if an edited name collides (case-insensitively) with another checked preview row or an existing category name on the activity, show an inline validation warning and prevent duplicate submission until resolved.
3. **Festival Registration Excel Import & Export Panel (in Festival Management / Operations)**:
   - Accessible from the festival's Operations / Registrations workspace (and linked from `/work/members/import` when an event is chosen):
     - **Step 1 — Download Template or Export**: Buttons for **Download Import Template (`.xlsx`)**, **Export Public List (`.xlsx`)**, and **Export Staff Sheet (`.xlsx`)**.
     - **Step 2 — Upload Sheet**: Drag-and-drop / file picker for `.xlsx`/`.csv`, optional single-activity selector, and `Update existing` vs. `Skip existing` toggle.
     - **Step 3 — Review Preview**:
       - Summary pills (New players, Updates, Registrations to add, Unpaired Doubles, Pairs linked, Warnings, Problems) + Ignored sensitive columns notice (e.g., Aadhaar skipped).
       - Missing categories card with **"Create N missing categories on import"** checkbox.
       - Cap warning banner with **"Allow organizer cap override"** checkbox (if any row exceeds 2 Games + 1 Event).
       - Responsive preview list (table on desktop `≥ 1024px`, stacked cards on mobile `< 768px`) with per-row **Skip** toggle for namesake/warning rows, inline badges for split `A + B` pairs, eligibility warnings, and uncertain ages.
     - **Step 4 — Confirm Import**: Single atomic submit button (`Import N registrations`) showing saved counts and links to the updated categories.
4. **Staff Registration Notes**:
   - Editable `Notes` input inside staff registration edit drawers/modals; strictly hidden on all public pages.
5. **Mixed Doubles Same-Gender Warning**:
   - Plain EN/HI amber warning banner whenever staff combines or creates a same-gender pair in a co-ed `Doubles` category (non-blocking).
