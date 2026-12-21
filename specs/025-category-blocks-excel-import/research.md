# Phase 0 Research: Modular Category Building Blocks & Forgiving Registration Excel Round-Trip

**Feature**: `025-category-blocks-excel-import`  
**Date**: 2026-12-21  
**Spec**: [spec.md](./spec.md)

## Research Decisions

### 1. Data-Driven Youth & Doubles Display Overrides on `CategoryModule`
- **Decision**: Add four optional bilingual text fields on `CategoryModule` (`youth_name`, `youth_name_hi`, `doubles_name`, `doubles_name_hi`, all `CharField(max_length=120, blank=True, default="")`), valid only when `dimension == "GROUP"`. Update `combine_names()` in Python (`apps/api/events/services/category_modules.py`) and `combineModuleNames()` in TypeScript (`apps/web/src/lib/category-modules.ts`) to:
  1. Resolve the Group display token using `youth_name` / `youth_name_hi` when `age_mod` is present and `age_mod.age_max is not None and age_mod.age_max <= 18` (and `youth_name` is non-empty);
  2. Otherwise resolve using `doubles_name` / `doubles_name_hi` when `format_mod` is present and `format_mod.entry_type == "DOUBLES"` (and `doubles_name` is non-empty);
  3. Order parts cleanly as `[Group] [Age tier] [Play format]` when a Group has a youth override (e.g., `Boys Under 18 Singles`, `Girls Under 18 Doubles`) and `[Age tier] [Group] [Play format]` or `[Group] [Age tier] [Play format]` consistently — specifically:
     - Look at Spec 025 examples: `Men Singles`, `Women Doubles`, `Mixed Doubles`, `Mix Singles`, `Boys Under 18 Singles`, `Girls Under 18 Doubles`, `Men 45+ Singles`, `Women 60+ Singles`, `Mix 75+ Singles`, `Mix Team`.
     - Notice that **`[Group] [Age tier] [Play format]`** matches **every single one** of those natural names cleanly! Let's verify:
       - `Men` + *(Open neutral omitted)* + `Singles` → `Men Singles`
       - `Women` + *(Open neutral omitted)* + `Doubles` → `Women Doubles`
       - `Mixed` *(doubles override of Mix)* + *(Open omitted)* + `Doubles` → `Mixed Doubles`
       - `Mix` + *(Open omitted)* + `Singles` → `Mix Singles`
       - `Boys` *(youth override of Men)* + `Under 18` + `Singles` → `Boys Under 18 Singles`
       - `Girls` *(youth override of Women)* + `Under 18` + `Doubles` → `Girls Under 18 Doubles`
       - `Men` + `45+` + `Singles` → `Men 45+ Singles`
       - `Women` + `60+` + `Singles` → `Women 60+ Singles`
       - `Mix` + `75+` + `Singles` → `Mix 75+ Singles`
       - `Mix` + `Under 18` + `Doubles` → `Mixed Under 18 Doubles` (or if `doubles_name` applies whenever `entry_type == "DOUBLES"` and `youth_name` is empty, `Mixed Under 18 Doubles`!).
       - `Open` alone → `Open`.
- **Rationale**: Zero hardcoded `"Boys"`, `"Girls"`, or `"Mixed"` strings in application logic (strictly honors Constitution Principle III and `scripts/check-fixed-names.sh`). Putting `[Group] [Age tier] [Play format]` produces consistent, idiomatic English and Hindi division names across every combination.
- **Alternatives Considered**:
  - *Keeping `Boys` and `Girls` as separate `GROUP` rows with exclusion rules*: Rejected because admins still see 5 group chips and have to maintain exclusion tables; data-driven youth labels on `Men`/`Women` make impossible combos (`Boys 60+`, `Men Under 18`) structurally impossible.
  - *Hardcoding `"Boys"`/`"Girls"`/`"Mixed"` in `combine_names()`*: Rejected because it violates Constitution Principle III and breaks admin customization in `/work/library`.

### 2. Non-Destructive Migration of Superseded Starter Building Blocks
- **Decision**: Update `apps/api/events/starter/library.json` with the clean 3×3×5 starter `category_modules` (`singles`, `doubles`, `team`; `mix`, `men`, `women`; `open`, `under-18`, `45-plus`, `60-plus`, `75-plus`), add a reusable helper `sync_starter_category_modules()` in `apps/api/events/services/library.py` (updating new label fields on existing `men`/`women` if blank, creating missing new starter rows, and setting `active=False` on superseded starter slugs: `FORMAT:mixed-doubles`, `GROUP:open`, `GROUP:boys`, `GROUP:girls`, `AGE_TIER:all-ages`, `AGE_TIER:under-12`, `AGE_TIER:under-16`, `AGE_TIER:under-19`), and invoke it from data migration `events/migrations/0025_update_starter_category_modules.py` as well as `load_starter()`.
- **Rationale**: Existing festivals with `EventCategory` records linked via `source_modules` to older blocks remain 100% intact (FK/M2M never broken, no deletions), while live sites immediately present the clean 3×3×5 Category Builder (`CategoryCombiner` fetches only `active=True` modules, and admins can re-enable any hidden item in `/work/library` via the existing show/hide toggle).
- **Alternatives Considered**:
  - *Deleting old starter rows*: Rejected — fails `in_use` protection and destroys historical references.
  - *Leaving old rows active*: Rejected by stakeholder (Clarification Q1: A) because it leaves duplicate/clashing chips (`All Ages` + `Open`, `Boys` + `60+`, `Mixed Doubles` + `Men`) visible in Category Builder.

### 3. Eligibility Engine & Mixed Doubles Same-Gender Warning
- **Decision**:
  - Reuse `events/services/eligibility.py:fits()` for age/gender checks — its inclusive `age < age_min or age > age_max` check already enforces the exact Spec 025 matrix (`0–17` → `Under 18` + `Open`; `18–44` → `Open` only; `45–59` → `Open` + `45+`; `60–74` → `Open` + `45+` + `60+`; `75+` → `Open` + `45+` + `60+` + `75+`) once `under-18` has `age_max=17`.
  - Add a pure helper `check_mixed_doubles_warning(category, member_a, member_b)` in `events/services/eligibility.py`: returns `True` (warning code `"mixed_doubles_same_gender"`) when `category.entry_type == "DOUBLES"`, `category.gender_filter == ""` (co-ed / `Mix`), the category is linked to a co-ed `GROUP` module (e.g. slug `mix` or `doubles_name` set, and `gender == ""`), and both members have known `gender in ("MALE", "FEMALE")` with `member_a.gender == member_b.gender`.
  - Surface this non-blocking bilingual warning in: (a) Registration Excel import preview, (b) Staff doubles pair combine (`POST /api/v1/categories/<id>/pairs/combine/`), and (c) Staff manual doubles registration create/preview.
- **Rationale**: Keeps eligibility rules centralized in `eligibility.py`, avoids hardcoding category names (checks structural properties `entry_type == "DOUBLES"` + co-ed `GROUP` module with `gender == ""` + optional `doubles_name`), and never blocks legitimate overrides or unknown-gender profiles.
- **Alternatives Considered**:
  - *Adding a new `Division.Gender.MIXED` enum and hard-blocking same-gender pairs*: Rejected — breaks backwards compatibility with `gender_filter == ""` and violates FR-006 (non-blocking warning).

### 4. Dedicated Festival Registration Excel Import Service vs. Modifying `member_import.py`
- **Decision**:
  1. Create a dedicated, cleanly structured service `apps/api/events/services/registration_excel.py` for **Festival Registration Import & Template Generation** (working hand-in-hand with `export_registrations_xlsx` in `apps/api/events/services/excel_io.py`, both importing shared canonical column constants!).
  2. Also apply the **shared family phone fix** (`same_phone` removed as a hard error when `full_name` differs; lookup prioritizes `(phone, normalized_name)` before falling back to single-member phone match only when `full_name` matches, plus `(normalized_name, father_or_spouse_name, village_unit)`) inside `apps/api/accounts/services/member_import.py` so the Member Directory importer is equally family-safe.
- **Rationale**: `member_import.py` is already 962 lines and handles Member Directory CRUD without festival context, whereas Festival Registration Excel round-trip requires festival-specific features: structured `Play Format` + `Group` + `Age Tier` resolution, tick-column expansion (`Singles ✓` / `Doubles ✓`), `A + B` pair splitting, auto-linking mutual `Partner / Team` rows, opt-in creation of missing `EventCategory` records, `EventRegistration.notes`, `Status` updates (`Withdrawn` / `Checked In`), and an `.xlsx` template with live Excel `DataValidation` dropdowns backed by a `Reference` sheet. Keeping a dedicated `registration_excel.py` keeps both services maintainable and easy to test.
- **Alternatives Considered**:
  - *Cramming all festival registration import logic into `member_import.py`*: Rejected — would push `member_import.py` past 1,800 lines and couple `accounts` tightly to `events` category builders, teams, and caps.

### 5. Canonical 17-Column Schema, Round-Trip Idempotency, and `openpyxl` Dropdowns
- **Decision**:
  - Define canonical column order in `apps/api/events/services/excel_io.py` (shared by `registration_excel.py`):
    - **Public columns (9)**: `Game / Activity`, `Play Format`, `Group`, `Age Tier`, `Category`, `Player Name`, `Partner / Team`, `Village / Unit`, `Status`.
    - **Staff-only columns (8)**: `Gender`, `Age`, `Date of Birth`, `Father's / Husband's Name`, `Mobile No.`, `District`, `Email`, `Notes`.
  - On **Staff Export**, populate `Play Format`, `Group`, and `Age Tier` from `category.source_modules` (falling back cleanly to `category.get_entry_type_display()` / `gender_filter` / `age_min`/`age_max` for legacy categories without `source_modules`), and export 1 row per member (including both players of a Doubles pair, with `Partner / Team` set to the partner's name for Doubles or the team name for Team!).
  - On **Template Download** (`GET /api/v1/festivals/<slug>/registrations/template.xlsx`), use `openpyxl.worksheet.datavalidation.DataValidation(type="list", formula1="=Reference!$A$2:$A$N", allow_blank=True)` referencing the `Reference` sheet columns (Activities, Play Formats, Groups, Age Tiers, Gender, Status) for rows 2–500. This avoids Excel's 255-character inline dropdown limit and works in Excel, LibreOffice Calc, and Google Sheets!
  - On **Import Preview & Commit**:
    - Accept `.xlsx` and `.csv` (up to 2 MB, max 2,000 rows).
    - Match EN & HI header aliases in any column order (including legacy `Display Name`, `Activity`, `Entries`, `Age / DOB`, and tick columns `Singles` / `Doubles` / `एकल` / `डबल्स`).
    - Auto-strip & report sensitive columns (`Aadhaar`, `PAN`, `Passport`, `UID`, EN/HI) using the shared `SENSITIVE_IGNORED_HEADERS` set.
    - Parse informal `Age / DOB` cleanly (`YYYY-MM-DD`, `DD-MM-YYYY`, `DD/MM/YYYY`, `DD-MM-YY`, `DOB: 1-7-88`, `26 [7-7-01]`, `60+`, `50+`, `12 वर्ष`), surfacing non-blocking warnings when a cell has uncertain markers (`?`) or conflicting age vs. DOB.
    - Split combined `Player A + Player B` on `+` when targeting `DOUBLES` (carrying last surname token from B to A if A is a single word, reusing matching rows in the sheet or existing directory, and showing both resolved names in preview).
    - Treat blank `Partner / Team`, `TBD`, `Looking for partner`, or trailing `+` (e.g. `Prabhat+`) on `DOUBLES` as `needs_partner=True` (unpaired, stripping trailing `+` from the saved name).
    - Link two `DOUBLES` rows automatically when they reference each other in `Partner / Team` or share a pair label within the same category.
    - Strictly additive/update-only (Clarification Q4: A): update existing `(Member, Category)` registrations in place (including `Status = Withdrawn` and `Notes`), never delete/withdraw registrations absent from the file.
- **Rationale**: Directly models every real-world edge case observed in `Badminton_Player_List_2026-27.pdf`, guarantees 100% lossless Staff Export → Edit → Re-Import round-trip, and guarantees strictly zero PII in Public Export.
- **Alternatives Considered**:
  - *Inline formula strings for Excel dropdowns*: Rejected — Excel silently corrupts dropdowns longer than 255 characters; a `Reference` sheet range works reliably for any number of activities/categories.
  - *Requiring hidden UUID columns for round-trip*: Rejected — organizers frequently add/copy rows in Excel or assemble sheets from unit coordinators without UUIDs; deterministic matching on `(Member, Category)` works both for exported sheets and hand-built sheets.

### 6. `EventRegistration.notes` Privacy & Sync Safety
- **Decision**: Add `notes = models.TextField(blank=True, default="")` (max validated at 500 chars in serializers/importers) to `EventRegistration` in `apps/api/events/models.py`.
  - **NEVER** include `notes` in `EventRegistrationPublicSerializer`, public bracket/draw/live/TV serializers, or `export_registrations_xlsx(mode="public")`.
  - Expose `notes` only in staff-authenticated endpoints (`EventRegistrationStaffSerializer` / `RegistrationUpdateView` / `CategoryRegistrationListCreateView` for staff / `export_registrations_xlsx(mode="staff")` / registration Excel import).
  - Include `notes` in `RegistrationSyncHandler` (staff-only mutations) with `field_updated_at` LWW tracking and strip `notes` from any non-staff sync pull snapshot!
- **Rationale**: Satisfies FR-019, Constitution Principle I (sync tracking), and Constitution Principle II (privacy by default).
- **Alternatives Considered**:
  - *Storing notes on `MemberProfile`*: Rejected — notes like `"Sr. 23 & 24 bracketed"` or `"Also plays musical chair"` are per-event/per-registration operational notes, not permanent member profile fields.
