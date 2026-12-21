# Tasks: Modular Category Building Blocks & Forgiving Registration Excel Round-Trip

**Input**: Design documents from `/specs/025-category-blocks-excel-import/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/api-and-ui.md`, `quickstart.md`

**Organization**: Tasks are grouped by user story (`US1`–`US4`) so each story can be implemented, tested, and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- All descriptions include exact repository file paths and verbatim constraints from `data-model.md` and `contracts/api-and-ui.md`

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Confirm clean working baseline and existing test health before modifying schema and services.

- [X] T001 Verify local test suites pass before edits by running `uv run pytest events/tests/test_category_modules.py events/tests/test_eligibility.py accounts/tests/test_member_import.py -q` in `apps/api/` and `npm test` in `apps/web/`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core model fields, database migrations, starter library data, and shared canonical Excel column definitions that all user stories depend on.

**⚠️ CRITICAL**: No user story implementation begins until Phase 2 is complete.

- [X] T002 Add `youth_name`, `youth_name_hi`, `doubles_name`, and `doubles_name_hi` (`CharField(max_length=120, blank=True, default="")`, validated in `CategoryModule.clean()` as allowed ONLY when `dimension == "GROUP"`) on `CategoryModule` and staff-only `notes` (`TextField(blank=True, default="")`) on `EventRegistration` in `apps/api/events/models.py`
- [X] T003 Create schema migration `apps/api/events/migrations/0024_category_module_labels_and_registration_notes.py` for the new `CategoryModule` label fields and `EventRegistration.notes`
- [X] T004 [P] Update `category_modules` in `apps/api/events/starter/library.json` to the clean 3×3×5 starter set (`FORMAT`: `singles`, `doubles`, `team`; `GROUP`: `mix` with `doubles_name="Mixed"`/`doubles_name_hi="मिश्रित"`, `men` with `youth_name="Boys"`/`youth_name_hi="बालक"`, `women` with `youth_name="Girls"`/`youth_name_hi="बालिकाएँ"`; `AGE_TIER`: `open` neutral, `under-18` `age_max=17`, `45-plus` `age_min=45`, `60-plus` `age_min=60`, `75-plus` `age_min=75`)
- [X] T005 Implement `sync_starter_category_modules(models=None)` in `apps/api/events/services/library.py` (extends `CATEGORY_MODULE_FIELDS` with `youth_name`, `youth_name_hi`, `doubles_name`, `doubles_name_hi`; idempotently adds/activates new starter rows, fills blank youth/doubles labels on existing `men`/`women`/`mix`, and deactivates `active=False` superseded starter slugs `FORMAT:mixed-doubles`, `GROUP:open`, `GROUP:boys`, `GROUP:girls`, `AGE_TIER:all-ages`, `AGE_TIER:under-12`, `AGE_TIER:under-16`, `AGE_TIER:under-19`, `AGE_TIER:senior-45` without deleting or modifying existing `EventCategory` links) and call it from `load_starter()` (depends on T002, T004)
- [X] T006 Create idempotent data migration `apps/api/events/migrations/0025_update_starter_category_modules.py` invoking `sync_starter_category_modules(models)` using historical models (depends on T003, T005)
- [X] T007 [P] Define the canonical 9 Public (`Game / Activity`, `Play Format`, `Group`, `Age Tier`, `Category`, `Player Name`, `Partner / Team`, `Village / Unit`, `Status`) and 8 Staff-Only (`Gender`, `Age`, `Date of Birth`, `Father's / Husband's Name`, `Mobile No.`, `District`, `Email`, `Notes`) column headers and widths in `apps/api/events/services/excel_io.py` so export, template, and import share one source of truth

**Checkpoint**: Migrations `0024` & `0025` apply cleanly and canonical column constants are in place — user story work can begin.

---

## Phase 3: User Story 1 - Clean Modular Category Building Blocks & Smart Auto-Naming (Priority: P1) 🎯 MVP

**Goal**: Deliver the clean 3×3×5 Category Builder and Library Group editor with data-driven bilingual youth (`Boys`/`Girls`) and doubles (`Mixed`) display overrides, inline preview renaming, and zero nonsensical combinations.

**Independent Test**: Load starter library, verify only the 11 clean blocks are active while historical categories stay intact, select all Play Formats × Groups × Age Tiers in `CategoryCombiner`, verify natural EN/HI preview names (including inline editing), and save cleanly.

### Implementation for User Story 1

- [X] T008 [P] [US1] Update `combine_names()` in `apps/api/events/services/category_modules.py` to order tokens `[Group] [Age tier] [Play format]` (omitting `is_default_neutral=True` when combined, keeping it when selected alone), substitute `group_mod.youth_name`/`youth_name_hi` whenever `age_mod.age_max is not None and age_mod.age_max <= 18`, substitute `group_mod.doubles_name`/`doubles_name_hi` whenever `format_mod.entry_type == "DOUBLES"` (when youth override does not apply), and truncate to 120 chars
- [X] T009 [P] [US1] Expose `youth_name`, `youth_name_hi`, `doubles_name`, and `doubles_name_hi` on `CategoryModuleSerializer` and validate dimension rules in `apps/api/events/views_library.py`
- [X] T010 [P] [US1] Mirror the exact `[Group] [Age tier] [Play format]` ordering and `youth_name`/`doubles_name` substitution in `combineModuleNames()` in `apps/web/src/lib/category-modules.ts` and add the four optional string fields to `CategoryModuleItem` in `apps/web/src/lib/library.ts`
- [X] T011 [US1] Add editable bilingual Youth display name (`youth_name`/`youth_name_hi`) and Doubles display name (`doubles_name`/`doubles_name_hi`) inputs plus compact live preview summary on the Groups tab in `apps/web/src/app/[locale]/work/library/page.tsx` (depends on T009, T010)
- [X] T012 [US1] Enhance `CategoryCombiner` in `apps/web/src/components/domain/events/category-combiner.tsx` to render smart auto-generated EN/HI names and allow inline editing of any proposed category name (`≥ 48 px` touch-friendly row inputs) before submitting `combineModuleCategories`, reverting blank inline edits to the auto-generated name and showing an inline duplicate-name validation warning if an edited name collides case-insensitively with another checked preview row or an existing category name (depends on T010)
- [X] T013 [P] [US1] Add English and Hindi translations for Group youth/doubles label fields, live override preview, and inline preview rename labels in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

### Verification for User Story 1

- [X] T014 [P] [US1] Expand backend tests in `apps/api/events/tests/test_category_modules.py` (and update starter count/name assertions in `apps/api/events/tests/test_library.py`) covering `CategoryModule.clean()` validation, `sync_starter_category_modules()` non-destructive deactivation of all 9 superseded blocks, all 10 auto-naming combinations in `[Group] [Age tier] [Play format]` order (EN + HI, updating legacy Spec 022 order assertions), custom admin label overrides, and existing-category preservation
- [X] T015 [P] [US1] Expand frontend unit tests in `apps/web/src/lib/category-modules.test.ts` covering `[Group] [Age tier] [Play format]` ordering (updating legacy Spec 022 order assertions), youth (`Boys`/`Girls`) substitution on `age_max <= 18`, `Mixed Doubles` substitution on `DOUBLES`, neutral `Open` omission/solo retention, and custom library overrides

**Checkpoint**: User Story 1 is independently functional and verified — clean 3×3×5 Category Builder produces zero nonsensical names.

---

## Phase 4: User Story 2 - Exact Age-Band & Mixed-Doubles Eligibility Rules (Priority: P1)

**Goal**: Enforce exact age eligibility across all five starter tiers (`0–17`, `18–44`, `45–59`, `60–74`, `75+`) and surface non-blocking bilingual `mixed_doubles_same_gender` warnings whenever two known same-gender players are paired in a co-ed `Doubles` category.

**Independent Test**: Run boundary age checks (`12`, `17`, `18`, `34`, `44`, `45`, `59`, `60`, `74`, `75`, `82`) against all five age tiers, and pair same-gender, opposite-gender, and unknown-gender players in `Mixed Doubles` to verify non-blocking warnings.

### Implementation for User Story 2

- [X] T016 [US2] Add `is_coed_doubles_category(category)` and `check_mixed_doubles_warning(category, member_a, member_b)` helper functions in `apps/api/events/services/eligibility.py` returning `"mixed_doubles_same_gender"` when `category.entry_type == "DOUBLES"`, `category.gender_filter == ""`, the category is linked to a co-ed `GROUP` module (`gender == ""`), and both partners have identical known gender (`MALE`/`FEMALE`)
- [X] T017 [P] [US2] Surface non-blocking `warnings: [{"code": "mixed_doubles_same_gender", "genders": [...]}]` in staff doubles registration responses in `apps/api/events/views.py` and in `CategoryPairCombineView` in `apps/api/events/views_intake.py` (depends on T016)
- [X] T018 [P] [US2] Render a plain bilingual EN/HI amber warning banner for `mixed_doubles_same_gender` (without blocking confirmation) in `apps/web/src/components/domain/events/category-list-panel.tsx` and add EN/HI strings to `apps/web/messages/en.json` and `apps/web/messages/hi.json` (depends on T017)

### Verification for User Story 2

- [X] T019 [P] [US2] Add complete age-matrix boundary tests (`12`, `17`, `18`, `34`, `44`, `45`, `59`, `60`, `74`, `75`, `82` across `Open`, `Under 18`, `45+`, `60+`, `75+`), missing age/gender non-blocking behavior, and `Mixed Doubles` same-gender/opposite-gender/unknown-gender warning tests in `apps/api/events/tests/test_eligibility.py`

**Checkpoint**: User Stories 1 and 2 both pass independently with exact boundary enforcement.

---

## Phase 5: User Story 3 - Forgiving Registration Excel Import for Real-World Lists (Priority: P1)

**Goal**: Enable staff to preview and atomically import messy real-world `.xlsx`/`.csv` player sheets with optional personal fields, shared family phones, namesake warnings, tick-column expansion, unpaired & split `A + B` Doubles, informal `Age / DOB` parsing, opt-in missing category creation, eligibility & cap warnings, sensitive ID stripping, and staff-only `notes`.

**Independent Test**: Upload a 30-row realistic messy sheet (modeled on `Badminton_Player_List_2026-27.pdf`), verify preview accurately reports every row with zero false-positive errors on minimal rows or shared phones, toggle missing-category creation & skip one duplicate row, commit atomically, and verify database state and privacy isolation of `notes`.

### Implementation for User Story 3

- [X] T020 [P] [US3] Fix shared-family-phone handling in `apps/api/accounts/services/member_import.py`: remove `same_phone` hard error when `full_name` differs, prioritize `(normalized_phone, normalized_full_name)` matching before `(normalized_full_name, father_or_spouse_name, village_unit)` matching, and preserve non-blocking `possible_duplicate` warnings for identical names
- [X] T021 [P] [US3] Add staff-only `notes` (`max_length=500`, `allow_blank=True`) to `EventRegistrationCreateSerializer` and `EventRegistrationUpdateSerializer` in `apps/api/events/serializers.py` (ensuring `EventRegistrationPublicSerializer` NEVER includes `notes`), wire staff-only `notes` read/write in `apps/api/events/views.py`, add LWW `notes` push/snapshot handling in `apps/api/events/services/sync_handlers.py`, and gate `EventRegistration.notes` in `apps/api/sync_engine/services.py` pull deltas strictly to authorized staff (`can_enter_people` / `can_manage_festival`), never non-staff members
- [X] T022 [US3] Implement the forgiving registration import preview engine `preview_festival_registration_import(festival, file_obj, *, module_id=None, on_match="update")` in `apps/api/events/services/registration_excel.py` supporting: `.xlsx`/`.csv` (`<= 2 MB`, `<= 2,000` rows), bilingual EN/HI headers in any order, sensitive ID stripping (`Aadhaar`, `PAN`, `Passport`, `UID`), blank optional fields, default `Age Tier = Open` / `Group = Mix` / `Status = Registered`, single-activity `module_id` scoping, dynamic tick-column row expansion matched against active `CategoryModule(dimension="FORMAT")` names/slugs (plus generic `sgl`/`dbl` abbreviations, zero hardcoded lists), combined `Player A + Player B` Doubles splitting (reusing matching rows/directory and carrying surname forward when A is single-word), trailing `+` / blank / `TBD` unpaired Doubles (`needs_partner=True`), mutual `Partner / Team` auto-pairing detection, informal `Age / DOB` parsing (`60+`, `50+`, `12 वर्ष`, `DOB: 1-7-88`, `26 [7-7-01]`) with `uncertain_age_dob` warnings, family-safe shared-phone matching & `possible_duplicate` warnings, opt-in `missing_categories` resolution using Topic 1's `combine_names()`, non-blocking `eligibility_age` / `eligibility_gender` / `mixed_doubles_same_gender` / `category_mismatch` warnings, batched 2 Games + 1 Event `cap_exceeded` evaluation, and `live_guard` checks (allowing import when `festival.registration_state == CLOSED` while flagging new categories/entries on `LIVE`/`COMPLETED` activities as `activity_live_locked`) (depends on T007, T008, T016, T020)
- [X] T023 [US3] Implement atomic, strictly additive/update-only `commit_festival_registration_import(festival, file_obj, actor, *, module_id=None, on_match="update", create_missing_categories=False, override_cap=False, skip_row_keys=None)` in `apps/api/events/services/registration_excel.py` creating missing categories when opted in, enforcing `live_guard` (`409 activity_live_locked`) for unskipped new categories/entries on `LIVE`/`COMPLETED` activities while permitting staff imports when `registration_state == CLOSED`, upserting `MemberProfile` + `Team`/`TeamMember` + `EventRegistration` (including `status`, `notes`, `needs_partner`, `requested_partner_name`, bumping `version` + `field_updated_at`), linking mutual Doubles pairs, never deleting/withdrawing registrations absent from the file, and recording audit log `festival.registrations_imported` (depends on T022)
- [X] T024 [US3] Add OpenAPI-typed serializers (`RegistrationImportUploadSerializer`, `RegistrationImportCommitSerializer`, `RegistrationImportResultSerializer`) in `apps/api/events/serializers_ops.py`, implement `FestivalRegistrationImportPreviewView` and `FestivalRegistrationImportCommitView` (guarded by `_can_export_registrations`) in `apps/api/events/views_ops.py`, and register `festivals/<slug:slug>/registrations/import/preview/` and `festivals/<slug:slug>/registrations/import/commit/` in `apps/api/events/urls.py` (depends on T023)
- [X] T025 [P] [US3] Add typed frontend API helpers (`previewFestivalRegistrationImport`, `commitFestivalRegistrationImport`, `festivalRegistrationTemplateUrl`, `festivalRegistrationsExportUrl`) in `apps/web/src/lib/events/api.ts`
- [X] T026 [US3] Build the responsive, bilingual, touch-friendly (`≥ 48 px` targets, desktop table + mobile stacked cards) `RegistrationExcelPanel` component in `apps/web/src/components/domain/events/registration-excel-panel.tsx` (file upload, optional activity scope, `update`/`skip` toggle, summary pills, ignored sensitive columns notice, missing-categories opt-in checkbox, cap override checkbox, per-row Skip toggle for namesake/warning rows, split-pair & eligibility badges, atomic commit confirmation) and mount it in `apps/web/src/components/domain/events/event-manager.tsx` (depends on T024, T025)
- [X] T027 [P] [US3] Add staff-only `Notes` input (`maxLength={500}`) to registration edit controls in `apps/web/src/components/domain/events/category-list-panel.tsx` (strictly hidden on public pages) and add EN/HI translations for all Excel import preview states, warnings, errors, and staff notes in `apps/web/messages/en.json` and `apps/web/messages/hi.json` (depends on T021)

### Verification for User Story 3

- [X] T028 [P] [US3] Expand `apps/api/accounts/tests/test_member_import.py` to verify family members with different names sharing the exact same phone number import cleanly with zero `same_phone` errors while identical names still emit non-blocking `possible_duplicate` warnings
- [X] T029 [P] [US3] Create comprehensive backend tests in `apps/api/events/tests/test_registration_excel.py` covering a 30-row realistic messy workbook (minimal rows, shared family mobile numbers, same-name warnings + `skip_row_keys`, dynamic tick-column expansion, `Prabhat+` unpaired Doubles, `Jay + Deepak Dixit` pair splitting + surname carryover, mutual partner auto-linking, informal `Age / DOB` parsing, opt-in missing category creation, non-blocking eligibility & mixed-doubles warnings, 2 Games + 1 Event cap check & override, `Aadhaar` stripping, single-activity `module_id` scoping, `CLOSED` festival import allowed vs. `LIVE` activity `activity_live_locked` guard, and staff-only `notes` never leaking to public serializers or non-staff sync pulls)

**Checkpoint**: User Story 3 is independently functional — messy real-world player lists preview and import cleanly in one flow.

---

## Phase 6: User Story 4 - 100% Round-Trip Registration Export & Guided Excel Template (Priority: P2)

**Goal**: Provide a guided `.xlsx` Registration Import Template with live Excel dropdowns backed by a `Reference` sheet, upgrade Public Export to strictly 9 zero-PII columns, and upgrade Staff Export to the exact 17-column importable format so offline edits re-import idempotently without duplicates or partial-sheet data loss.

**Independent Test**: Download the template and inspect `Registrations` dropdowns + `Reference` sheet; download Public Export and verify zero private columns; download Staff Export, edit fields + set one row to `Withdrawn` + add a new row, re-import and verify zero duplicates; upload a 3-player partial unit sheet and verify existing players remain untouched.

### Implementation for User Story 4

- [X] T030 [US4] Upgrade `export_registrations_xlsx(festival, *, mode="public", category_id=None, module_id=None)` in `apps/api/events/services/excel_io.py` to emit the canonical 9 Public columns (strictly zero PII) and 17 Staff columns (deriving `Play Format`, `Group`, `Age Tier` from `category.source_modules` with clean fallback for legacy categories, including partner name in `Partner / Team` for Doubles rows, `notes` in Staff mode only, and formula-injection neutralization on all cells) and pass optional `module` query parameter in `FestivalExportRegistrationsView` in `apps/api/events/views_ops.py` (depends on T007, T021)
- [X] T031 [US4] Implement `export_registration_template_xlsx(festival, *, module_id=None)` in `apps/api/events/services/registration_excel.py` producing Sheet 1 `Registrations` (17 styled headers marking required vs. optional columns, frozen row 1, `openpyxl` `DataValidation` dropdowns for rows 2–500 referencing Sheet 2, plus 4 example rows) and Sheet 2 `Reference` (live Activities, active Play Formats, active Groups, active Age Tiers, existing Categories, valid Genders, valid Statuses), plus `FestivalRegistrationTemplateView` in `apps/api/events/views_ops.py` and route `festivals/<slug:slug>/registrations/template.xlsx` in `apps/api/events/urls.py` (depends on T007, T030)
- [X] T032 [US4] Wire **Download Import Template (`.xlsx`)**, **Export Public List (`.xlsx`)**, and **Export Staff Sheet (`.xlsx`)** actions cleanly in `apps/web/src/components/domain/events/registration-excel-panel.tsx` and `apps/web/src/components/domain/events/event-lifecycle-bar.tsx`, plus a link from `apps/web/src/app/[locale]/work/members/import/page.tsx` when an event is selected (depends on T025, T026, T031)
- [X] T033 [P] [US4] Add EN/HI translations for template download, public/staff export labels, and event-import cross-link in `apps/web/messages/en.json` and `apps/web/messages/hi.json`

### Verification for User Story 4

- [X] T034 [P] [US4] Add round-trip, template, privacy, and partial-upload tests to `apps/api/events/tests/test_registration_excel.py` (and update canonical 9/17-column header assertions in `apps/api/events/tests/test_caps_and_lifecycle.py`): verify `template.xlsx` has `Registrations` + `Reference` sheets and `DataValidation` dropdowns; verify Public Export has exactly 9 columns and zero PII (`Phone`, `Email`, `DOB`, `Age`, `Father`, `District`, `Notes`, `Claim Code`); verify Staff Export → edit spelling/notes + set `Status = Withdrawn` + add new row → re-import is 100% idempotent with zero duplicates; verify uploading a 3-player partial unit sheet never modifies or withdraws other existing registrations; verify formula-leading strings (`=cmd`, `+123`, `-note`) are neutralized on export

**Checkpoint**: All 4 user stories are complete and independently verified.

---

## Phase 7: Polish & Cross-Cutting Verification

**Purpose**: Regenerate typed OpenAPI client, run full repo static/lint/i18n/test/build gates, and validate end-to-end against `quickstart.md`.

- [X] T035 Regenerate OpenAPI schema and TypeScript API client (`just api-client` or `apps/api` schema export + `packages/api-client` build) so all new Spec 025 endpoints and `CategoryModule` fields are strongly typed in `packages/api-client/`
- [X] T036 [P] Run static governance and backend quality gates: `bash scripts/check-fixed-names.sh`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run python manage.py makemigrations --check --dry-run`, and `uv run pytest -q` in `apps/api/`
- [X] T037 [P] Run frontend quality gates: `npm run check:i18n`, `npm test`, `npm run lint`, `npm run typecheck`, and `npm run build` in `apps/web/`
- [X] T038 Execute end-to-end verification scenarios from `specs/025-category-blocks-excel-import/quickstart.md` (applying migrations to local dev DB and confirming all 4 scenarios pass)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: Starts immediately (`T001`).
- **Phase 2 (Foundational)**: Depends on Phase 1; **BLOCKS** Phases 3–6 (`T002`–`T007`).
- **Phase 3 (US1 — Category Blocks & Auto-Naming)** & **Phase 4 (US2 — Eligibility & Mixed Doubles)**: Both start immediately after Phase 2 and can execute in parallel.
- **Phase 5 (US3 — Forgiving Excel Import)**: Depends on Phase 2 plus `T008` (auto-naming) and `T016` (mixed-doubles warning) for full category resolution and warnings.
- **Phase 6 (US4 — Round-Trip Export & Guided Template)**: Depends on Phase 2 (`T007`), `T021` (`notes`), and `T023`/`T026` (for round-trip tests and panel integration).
- **Phase 7 (Polish & Verification)**: Depends on Phases 3–6 completion.

### Parallel Opportunities

- **Within Phase 2**: `T004` (`library.json`) and `T007` (`excel_io.py` canonical headers) run in parallel with `T002`/`T003`.
- **Across US1 & US2**: `T008`, `T009`, `T010`, `T013`, `T016` all touch independent files and can run concurrently.
- **Within US3**: `T020` (`member_import.py`), `T021` (`serializers.py`/`views.py`/`sync_handlers.py`), and `T025` (`apps/web/src/lib/events/api.ts`) run in parallel before `T022`–`T024` and `T026`.
- **Within Phase 7**: `T036` (backend gates) and `T037` (frontend gates) run in parallel after `T035`.

### Parallel Example: User Story 1

```text
Parallel batch 1 (after Phase 2):
- T008: apps/api/events/services/category_modules.py
- T009: apps/api/events/views_library.py
- T010: apps/web/src/lib/category-modules.ts + apps/web/src/lib/library.ts
- T013: apps/web/messages/en.json + apps/web/messages/hi.json

Parallel batch 2 (after batch 1):
- T011: apps/web/src/app/[locale]/work/library/page.tsx
- T012: apps/web/src/components/domain/events/category-combiner.tsx
- T014: apps/api/events/tests/test_category_modules.py
- T015: apps/web/src/lib/category-modules.test.ts
```

---

## Implementation Strategy

### MVP First (User Story 1 + User Story 2)
1. Complete Phase 1–2 (schema, starter data, migrations, canonical Excel headers).
2. Complete Phase 3 (US1: clean 3×3×5 Category Builder & Library) and Phase 4 (US2: exact age matrix & Mixed Doubles warning).
3. Validate independently before moving to Excel import/export.

### Full Delivery (Incremental Waves)
- **Wave 1 (Foundational + US1 + US2)**: `T001`–`T019` — delivers clean category building blocks, non-destructive starter migration, smart Boys/Girls/Mixed Doubles naming, and exact age/pair eligibility.
- **Wave 2 (US3 + US4 + Polish)**: `T020`–`T038` — delivers forgiving real-world Excel import, shared-family-phone fix, staff-only notes, guided dropdown template, zero-PII public export, 100% Staff round-trip, OpenAPI client regeneration, and full CI verification.


---

## Phase 8: Convergence

**Purpose**: Close the 34 verified gaps identified by the read-only `/speckit-converge` audit (`2 CRITICAL`, `8 HIGH`, `14 MEDIUM`, `10 LOW`).

- [X] T039 CRITICAL: Add `notes?: string` to `LocalRegistrationRecord` in `apps/web/src/lib/offline/db.ts`, update `handleSaveNotes` in `apps/web/src/components/domain/events/category-list-panel.tsx` to write locally to IndexedDB and enqueue via `enqueueRegistrationMutation()`, and preserve locally cached/pending `notes` when `load()` merges public `fetchCategoryDetail()` responses per Constitution I / `contracts/api-and-ui.md` §4.4 (contradicts)
- [X] T040 CRITICAL: Scope `ConflictListView` and `ConflictResolveView` in `apps/api/sync_engine/views.py` and `IsAdminOrOrganizer` in `apps/api/accounts/permissions.py` (with `apps/api/events/services/sync_handlers.py` snapshot safety) so festival-scoped `ADMIN`/`ORGANIZER` roles cannot read or resolve another festival's `SyncConflict` payloads containing `EventRegistration.notes` or `MemberProfile` PII, and add cross-festival isolation tests per Constitution II / FR-019 (contradicts)
- [X] T041 Return non-blocking `warnings` (`mixed_doubles_same_gender`) from `CategoryPairCreateView` in `apps/api/events/views.py` and `PairEntryResultSerializer` in `apps/api/events/serializers.py`, and render the amber `listBuilder.mixedDoublesSameGenderWarning` banner in `apps/web/src/components/domain/events/pair-entry-sheet.tsx` per US2/AS6 / FR-006 / `contracts/api-and-ui.md` §2.1, §4.5 (missing)
- [X] T042 Check `name_hi` collisions independently in `existingNames` (`apps/web/src/components/domain/events/event-manager.tsx`) and `CategoryCombiner` (`apps/web/src/components/domain/events/category-combiner.tsx`), and enforce EN/HI duplicate-name checks in `combine_categories()` (`apps/api/events/services/category_modules.py`) even when `resolved.signature` is set per `contracts/api-and-ui.md` §4.2 / US1 / FR-004 (partial)
- [X] T043 Resolve `mode=public` access policy on `FestivalExportRegistrationsView` (`apps/api/events/views_ops.py`): either open `mode=public` to `can_view_festival` callers (and update `apps/api/events/tests/test_caps_and_lifecycle.py:1126-1130`) or align `contracts/api-and-ui.md` §3.2 and `spec.md` US4/AS2 if `mode=public` should stay staff-only per `contracts/api-and-ui.md` §3.2 / US4/AS2 (contradicts)
- [X] T044 Fix OpenAPI schema drift across `apps/api/events/views_library.py` (polymorphic/explicit schema for `category-modules` exposing `youth_name`, `youth_name_hi`, `doubles_name`, `doubles_name_hi`), `apps/api/events/views.py` & `apps/api/events/views_intake.py` (declare `warnings` and staff `notes` fields), and `apps/api/events/views_ops.py` (align `category`/`category_id` query param), then regenerate `packages/api-client/schema.yaml` and `packages/api-client/src/schema.d.ts` per Constitution VI / `contracts/api-and-ui.md` §1.1, §2.1, §3.2 (partial)
- [X] T045 In `apps/api/events/services/registration_excel.py`, handle a skipped split `A + B` half or self-pair (`m_a.id == m_b.id`) cleanly by marking any surviving split half `looking_for_partner` (`needs_partner=True`) or skipping both with a warning, excluding incomplete/self pairs from `pairs_linked`, and recording handled keys before the solo commit loop so no solo Doubles entry with `needs_partner=False` is created per FR-014 / US3/AS6 / `data-model.md` §3.2 (partial)
- [X] T046 In `apps/api/events/services/registration_excel.py`, warn in preview when either partner of a combined `A + B` or mutual Doubles pair already has an active solo/pair entry in the same category (or appears elsewhere in the sheet), and prevent commit from leaving a duplicate active Doubles pair `(A, C)` alongside `(A, B)` per `spec.md` Edge Cases / FR-022 (missing)
- [X] T047 In `apps/api/events/services/registration_excel.py`, evaluate dynamic active `CategoryModule(dimension="FORMAT")` tick-column aliases before the `"team"` / `"टीम"` partner header alias so `Team` tick columns expand into Team entries instead of mapping to `partner` per FR-013 / `contracts/api-and-ui.md` §3.1 (contradicts)
- [X] T048 In `apps/api/events/services/registration_excel.py`, emit clear non-blocking warnings when non-blank `Group`, `Age Tier`, or `Category` tokens cannot be matched (including references to deactivated starter blocks) instead of silently defaulting to `Mix` / `Open` or dropping `raw_category` per FR-007 / FR-010 / FR-016 (partial)
- [X] T049 Pass `reactivate_current=True` when calling `sync_starter_category_modules(m)` inside `load_starter()` in `apps/api/events/services/library.py` (or update contract §1.1 if manual-only reactivation is intended) per FR-007 / `contracts/api-and-ui.md` §1.1 (contradicts)
- [X] T050 Update `is_coed_doubles_category()` in `apps/api/events/services/eligibility.py` to recognize legacy/manual co-ed Doubles categories (`entry_type == "DOUBLES"`, `gender_filter == ""`, and no gendered `division` or `GROUP` module attached) per US2/AS6 / FR-006 (partial)
- [X] T051 Replace `uncertain_age_dob` reuse for invalid phone strings in `apps/api/events/services/registration_excel.py` with a dedicated `invalid_phone` warning code (with EN/HI strings in `apps/web/messages/en.json` and `hi.json`), and preserve non-age warnings on split `A + B` rows per `contracts/api-and-ui.md` §3.4 / FR-023 (partial)
- [X] T052 In `apps/api/events/services/registration_excel.py`, preserve stored `MemberProfile.phone` and emit a non-blocking `phone_conflict` warning (matching `accounts/services/member_import.py`) on email/identity matches where the incoming phone differs per `data-model.md` §3.1 (partial)
- [X] T053 Include matching `WAITING` `RegistrationRequest` activity modules when computing 2 Games + 1 Event `cap_exceeded` warnings in `apps/api/events/services/registration_excel.py` (consistent with `apps/api/events/services/caps.py`) per FR-017 (missing)
- [X] T054 Batch/prefetch category teams, team members, and existing solo/team registrations once inside `commit_festival_registration_import()` (and add `select_related("module__festival")` in preview) in `apps/api/events/services/registration_excel.py` to eliminate O(N²) scans and per-row SELECTs at 2,000 rows per `contracts/api-and-ui.md` §3.4 (partial)
- [X] T055 Look up existing `Team` registrations by `(category_id, norm(team_name))` during preview and deduplicate `TEAM` rows in `apps/api/events/services/registration_excel.py` so existing team updates report `update`/`same` instead of `new` and do not falsely trigger `409 activity_live_locked` per FR-022 / `contracts/api-and-ui.md` §3.4, §3.5 (partial)
- [X] T056 In `apps/api/events/services/registration_excel.py`, reconcile withdrawn team registrations when a broken mutual partner link withdraws Row 1 in the same commit (so Row 2 never creates a duplicate solo `REGISTERED` entry), and diff `status`/`notes`/`needs_partner`/`requested_partner_name` in preview to report `"same"` for unchanged registrations per US4/AS3 / FR-022 (partial)
- [X] T057 Expand `SENSITIVE_IGNORED_HEADERS` in `apps/api/accounts/services/member_import.py` with Hindi `पैन`/`पैन नंबर`/`पैन कार्ड`, `पासपोर्ट`/`पासपोर्ट नंबर`/`पासपोर्ट संख्या`, `यूआईडी`, `आधार नं.`, and English `uid no`/`uid number` variants per FR-018 (partial)
- [X] T058 Switch `.xlsx` download links in `apps/web/src/components/domain/events/registration-excel-panel.tsx` and `apps/web/src/components/domain/events/event-lifecycle-bar.tsx` from raw `<a href download>` to authenticated `downloadExcelBlob` with localized loading/401/403/error feedback (consuming the 5 unused `registrationExcel.download*` keys), and consolidate duplicate export URL helpers between `apps/web/src/lib/events/ops-api.ts` and `apps/web/src/lib/events/api.ts` with `moduleId` support per `contracts/api-and-ui.md` §4.3 / FR-023 (partial)
- [X] T059 Increment `requestSeqRef.current` and clear `previewing` inside `resetPreviewState()` in `apps/web/src/components/domain/events/registration-excel-panel.tsx` so switching `moduleId`/`onMatch` or clearing/replacing the file cancels any stale in-flight preview response per `contracts/api-and-ui.md` §4.3 (partial)
- [X] T060 Map `preview.columns.matched` field keys and `tick_formats` slugs to translated plain-language labels in `apps/web/src/components/domain/events/registration-excel-panel.tsx` (matching `work/members/import/page.tsx`) instead of displaying raw internal identifiers per Constitution V / FR-023 / SC-006 (partial)
- [X] T061 Add clickable links to updated/created categories in Step 4's saved confirmation card and show a distinct button label when only member cards (0 registrations) are being updated in `apps/web/src/components/domain/events/registration-excel-panel.tsx` per `contracts/api-and-ui.md` §4.3 (partial)
- [X] T062 Refresh stale superseded-block hints in `apps/web/messages/en.json` and `hi.json` (`library.tabHint.groups`, `library.tabHint.age-tiers`, `library.neutralHint`), translate Hindi status tokens in `hi.json` `registrationExcel.problem.invalid_status` and add ICU plural forms where needed, upgrade Spec 025 helper text from `text-xs`/`text-sm` to `text-base`, and bump `min-h-11` interactive targets (`category-list-panel.tsx`, `pair-entry-sheet.tsx`, `library/page.tsx`) to `min-h-12` per Constitution V / FR-023 / SC-006 (partial)
- [X] T063 Restrict `is_default_neutral` omission to `age_mod` in `apps/web/src/lib/category-modules.ts` (matching Python `combine_names()`) and reject/clear `is_default_neutral=True` on `FORMAT`/`GROUP` in `CategoryModule.clean()` (`apps/api/events/models.py`) and `views_library._clean()` (`apps/api/events/views_library.py`) per `data-model.md` §1.1 (partial)
- [X] T064 Expose `entry_kind` on `ActivityModuleSerializer` (`apps/api/events/serializers.py`) and pass it as `fallbackEntryType` into `<CategoryCombiner />` in `apps/web/src/components/domain/events/event-manager.tsx` instead of hardcoding `"SOLO"` per US1 (partial)
- [X] T065 Update `specs/025-category-blocks-excel-import/contracts/api-and-ui.md` §1.2 to match the live route `POST /api/v1/modules/<uuid:module_id>/combine-categories/` per `contracts/api-and-ui.md` §1.2 (contradicts)
- [X] T066 Merge non-empty staff `notes` from `reg_a` and `reg_b` onto the combined registration (safely truncated to 500 chars) inside `combine_pair()` in `apps/api/events/services/intake.py` per FR-019 (partial)
- [X] T067 Validate that `notes` is a string of `<= 500` chars in `EventRegistrationSyncHandler.validate_fields()` (`apps/api/events/services/sync_handlers.py`), raising `InvalidSyncPayloadError` instead of coercing non-strings or silently truncating per `contracts/api-and-ui.md` §2.1 / Constitution I (partial)
- [X] T068 Narrow the `canManageNotes` UI gate in `apps/web/src/components/domain/events/category-list-panel.tsx` from `has_workspace_access` to roles authorized to enter people/score, and add null-scope filters on `MEMBER_MANAGER` checks in `apps/api/events/permissions.py` and `apps/api/sync_engine/services.py` (matching `views_ops.py`) per Constitution II (partial)
- [X] T069 Add the 125-year lower-bound guard (`eval_day.year - parsed.year > 125`) to numeric Excel serial dates in `_try_parse_date()` in `apps/api/events/services/registration_excel.py` per FR-015 (partial)
- [X] T070 Bump `team_reg.version` and `updated_at` when adding a `TeamMember` to an existing `Team`, and include `age_group` in `MemberProfile.save(update_fields=...)` when deriving it from a newly set DOB in `apps/api/events/services/registration_excel.py` per `spec.md` Assumptions (partial)
- [X] T071 Make `Group` optional (remove `*`) in `template.xlsx` headers, merge demographics across same-`person_key` rows when building `_synthetic_member`, warn instead of silently truncating `notes` over 500 chars, and concatenate distinct non-empty paired/team `notes` in `apps/api/events/services/registration_excel.py` per FR-009 / FR-010 / FR-019 (partial)
- [X] T072 Fix `_same_identity_with_namesake_isolation()` in `apps/api/accounts/services/member_import.py` to treat differing father OR differing village as distinct namesakes (preventing `WAITING` cap pooling for same-village, different-father namesakes) with regression tests per FR-011 / FR-012 (partial)


---

## Phase 9: Convergence

**Purpose**: Close the 19 verified gaps from Convergence Audit Pass 2 (`1 CRITICAL`, `4 HIGH`, `6 MEDIUM`, `8 LOW`; `G1`–`G11` core fixes, `G12`–`G19` low-risk polish).

- [X] T073 CRITICAL: Add `scope_festival_id__isnull=True, scope_module_id__isnull=True` null-scope filters to `MEMBER_MANAGER` inside `_can_review_intake()` in `apps/api/events/views_intake.py:55-62` (matching `events/permissions.py`, `sync_engine/services.py`, and `sync_handlers.py`) and add cross-festival isolation regression tests per Constitution II / FR-019 (contradicts)
- [X] T074 Only map bare `"team"`/`"टीम"` (or partner-alias headers) as dynamic `FORMAT` tick columns in `apps/api/events/services/registration_excel.py` when non-blank column values are truthy tick tokens (otherwise route to `partner` so team names like `"Sagwara Tigers"` are preserved and `tick_formats` stays accurate), plus regression tests per FR-013 / `contracts/api-and-ui.md` §3.1 (contradicts)
- [X] T075 Prioritize active registrations when indexing `team_reg_by_cat_members` / `pair_reg_by_cat_members` in `apps/api/events/services/registration_excel.py`, and run the active-partner conflict guard whenever reactivating a `WITHDRAWN` exact pair `(A, B)` alongside an active pair `(A, C)` in both preview and commit, plus regression tests per `spec.md` Edge Cases / FR-022 (partial)
- [X] T076 Align `MEMBER_MANAGER` write authorization between UI and backend by updating `EventRegistrationSyncHandler.check_permission` (`apps/api/events/services/sync_handlers.py`) and `CategoryRegistrationListCreateView.post()` / `RegistrationUpdateView.patch()` (`apps/api/events/views.py`) to match `can_enter_people` (keeping `override_cap` behind `can_manage_festival`) — or consistently gate `MEMBER_MANAGER` off in `category-list-panel.tsx` — with regression tests per Constitution II / `contracts/api-and-ui.md` §4.4 (contradicts)
- [X] T077 Add `scope_festival_id__isnull=True, scope_module_id__isnull=True` null-scope filters for `MEMBER_MANAGER` inside `_import_event()` in `apps/api/accounts/views.py:606-608` (preventing a scoped `MEMBER_MANAGER` for Festival A from importing entries into Festival B) and add a regression test per Constitution II / T068 (contradicts)
- [X] T078 Add `skip_row_keys` parsing/forwarding to `RegistrationImportUploadSerializer` (`apps/api/events/serializers_ops.py`) and `FestivalRegistrationImportPreviewView.post()` (`apps/api/events/views_ops.py`), and re-preview (or reconcile client summary/pair state) when skipping rows in `apps/web/src/components/domain/events/registration-excel-panel.tsx` per FR-014 / `contracts/api-and-ui.md` §3.4, §3.5 (partial)
- [X] T079 Include team registrations in preview's `any_reg_by_member_cat` lookup when `status_target == WITHDRAWN` in `apps/api/events/services/registration_excel.py` so broken mutual-link withdrawals for already-withdrawn teams match commit and avoid false `registrations_new` / `activity_live_locked` reports, plus regression tests per US4/AS3 / FR-022 (partial)
- [X] T080 Capture the queued mutation ID in `handleQuickWalkIn()` in `apps/web/src/components/domain/events/category-list-panel.tsx` and check `localDb.sync_outbox.get(mutationId)` after `await syncNow()` (matching `handleSaveNotes`) so rejected/pending walk-ins surface error or queued status instead of falsely showing `guestAddedSynced` per Constitution I / `contracts/api-and-ui.md` §4.4 (partial)
- [X] T081 Clear stale private `notes` from `localDb.registrations` when an unauthorized pull omits `notes` or on role downgrade/logout in `apps/web/src/lib/offline/sync-client.ts`, and reconcile staff notes cleanly on `CategoryListPanel.load()` per Constitution II / FR-019 (partial)
- [X] T082 Route the "Done" button in `apps/web/src/components/domain/events/pair-entry-sheet.tsx:360` through the reset wrapper instead of raw `onOpenChange(false)`, clear `warning`/`sameGenderWarning` on mode-tab and `categoryId` changes, and verify reopened sheets show no stale warnings per `contracts/api-and-ui.md` §4.5 (partial)
- [X] T083 Fix `EventRegistrationStaff` OpenAPI optionality for `notes` and `warnings` (`apps/api/events/serializers.py:529-546` / `views.py:640-644,960-961,1166-1169` — emit `warnings` consistently or mark optional in schema) and regenerate `packages/api-client/schema.yaml` and `packages/api-client/src/schema.d.ts` per Constitution VI / `contracts/api-and-ui.md` §2.1 (partial)
- [X] T084 Skip creating/updating guest `MemberProfile` records for `pair_conflict`-only skipped drafts in `apps/api/events/services/registration_excel.py:2192-2194,2759-2779` per FR-022 (partial)
- [X] T085 Add active-first tie-breaking to `team_by_cat_name` in commit and count unique team registrations in `counts["registrations_update"]` in `apps/api/events/services/registration_excel.py` per T054 / T055 (partial)
- [X] T086 Harden minor Excel edge cases in `apps/api/events/services/registration_excel.py`: adjust `unrecognized_category_token` wording when `cat_match` overrides default fallback, preserve/join distinct notes on `withdrawn_in_commit`, emit `notes_truncated` when `_join_distinct_notes()` exceeds 500 chars, and apply the 125-year guard to Python `date`/`datetime` values per FR-007 / FR-010 / FR-015 / FR-019 (partial)
- [X] T087 Check cross-column EN/HI name collisions in `combine_categories()` (`apps/api/events/services/category_modules.py:187-197,232-238`) when Hindi text is placed in `name` with blank `name_hi` per T042 / `contracts/api-and-ui.md` §4.2 (partial)
- [X] T088 Align `_matching_waiting_request_modules()` in `apps/api/events/services/intake.py:314-315` from `and` to `or` for differing father/village namesakes (matching `member_import.py` T072) with regression test per FR-011 / FR-012 (partial)
- [X] T089 Add `key={activeModule.id}` / `key={activeCategory.id}` to `<CategoryCombiner>` and `<CategoryListPanel>`, call `setTab("lists")` when navigating via `#category-<id>` hash in `apps/web/src/components/domain/events/event-manager.tsx`, and persist `entry_kind` in `LocalModuleRecord` (removing hardcoded offline `"SOLO"`) per T042 / T061 / T064 (partial)
- [X] T090 Dedupe `importMemberChangeCount` by unique player and show updated-player count in `savedBanner` on members-only imports in `apps/web/src/components/domain/events/registration-excel-panel.tsx` per T061 / `contracts/api-and-ui.md` §4.3 (partial)
- [X] T091 Bump inline error/status alerts in `apps/web/src/components/domain/events/category-combiner.tsx:410,415` from `text-sm` to `text-base` per Constitution V / FR-023 (partial)


---

## Phase 10: Convergence

**Purpose**: Close the 9 verified gaps from Convergence Audit Pass 3 (`0 CRITICAL`, `2 HIGH`, `4 MEDIUM`, `3 LOW`).

- [X] T092 Enforce `can_manage_festival(profile, festival.id)` when `override_cap=True` in `FestivalRegistrationImportCommitView.post()` (`apps/api/events/views_ops.py:448-449,474-485`) returning `403 override_cap_forbidden` (matching every other registration endpoint), and add a global `MEMBER_MANAGER` regression test in `apps/api/events/tests/test_registration_excel.py` per T052 / T076 / T077 (contradicts)
- [X] T093 Clear `localDb.registrations` and `last_pull_cursor` safely on logout in `apps/web/src/components/domain/auth-provider.tsx:61-72` (preserving `sync_outbox` when pending), trigger full pull or clear stale `notes` on user/role downgrade in `apps/web/src/lib/offline/sync-client.ts`, and gate `existing.notes` preservation in `CategoryListPanel.load()` (`apps/web/src/components/domain/events/category-list-panel.tsx:157-168`) on `canManageNotes` (stripping when `!canManageNotes`) per Constitution II / FR-019 / T081 (partial)
- [X] T094 Prevent negative/dash tick tokens (`"no"`, `"n"`, `"0"`, `"false"`, `"नहीं"`, `"नही"`, `"—"`) under bare `"Team"`/`"टीम"`/`"Club / Team"` columns from routing into Pass 2 shared-label pairing in `apps/api/events/services/registration_excel.py` (treating all-`TICK_COLUMN_TOKENS` columns as tick columns or excluding negative tick tokens from shared-label auto-pairing), and add regression tests per T074 / FR-013 (contradicts)
- [X] T095 Skip `cap_exceeded` evaluation for non-reactivating `WITHDRAWN` exact pairs (`not is_reactivating and exact_pair_reg.status not in ACTIVE_STATUSES`) in `apps/api/events/services/registration_excel.py:2212-2216,2284,2576-2588`, and add a regression test per T075 / FR-017 (partial)
- [X] T096 Withdraw active solo `needs_partner=True` registrations for both partners when reactivating a `WITHDRAWN` exact pair `(A, B)` (`status_explicit=True`) in `apps/api/events/services/registration_excel.py:3161-3192` (matching the new-pair solo withdrawal loop, with consistent preview warning), and add a regression test per T075 / FR-022 (partial)
- [X] T097 Revert `skipRowKeys` to its previous value in `apps/web/src/components/domain/events/registration-excel-panel.tsx:399-409,437-446` when a `preservePreview` re-preview fails (ignoring revert if superseded by a newer `requestSeqRef`) and keep Commit disabled while the preview is stale/failed per FR-014 / T078 (partial)
- [X] T098 Emit `notes_truncated` warning via `_maybe_add_notes_truncated_warning()` when `_join_distinct_notes_checked([withdrawn_in_commit.notes, d.notes])` truncates over 500 chars in `apps/api/events/services/registration_excel.py:3339-3351` (plus preview parity), and add a regression test per T086 / FR-019 (partial)
- [X] T099 Use `preview.counts.members_new + preview.counts.members_update` (from server re-preview) for `importMemberChangeCount` in `apps/web/src/components/domain/events/registration-excel-panel.tsx:232-240,1162,1176-1180` so `confirmMembersOnlyButton` matches `summary` and `savedMembersBanner` per T090 / `contracts/api-and-ui.md` §4.3 (partial)
- [X] T100 Add `entry_kind: mod.entry_kind` to `toLocalModule()` in `apps/web/src/components/domain/events/schedule-live-tab.tsx:228-252` to preserve `DOUBLES`/`TEAM` fallback entry kind during offline live-status toggles per T089 (partial)


---

## Phase 11: Convergence

**Purpose**: Close the final 3 surgical edge cases from Convergence Audit Pass 4 (`0 CRITICAL`, `0 HIGH`, `2 MEDIUM`, `1 LOW`), all in `apps/api/events/services/registration_excel.py`.

- [X] T101 Extend non-reactivating `WITHDRAWN` `cap_exceeded` skip (`inactive_exact_pair_row_keys` / generalized `inactive_existing_row_keys`) to **solo** and **team** registrations when `status_explicit=False` and the existing registration is not active in `apps/api/events/services/registration_excel.py:2195,2318-2320,2474-2526,2610-2617`, plus regression tests in `apps/api/events/tests/test_registration_excel.py` per T095 / FR-017 (partial)
- [X] T102 Match commit's pair-first and team-first withdrawal ordering inside preview's `withdrawn_team_fallback_groups` simulation in `apps/api/events/services/registration_excel.py:2727-2769` (removing the exclusion of `pair_group_id in pair_handled_ids` and `is_team_entry` withdrawals) so `notes_truncated` matches commit when an earlier unpaired row merges notes into a later mutual-pair or team withdrawal, plus regression test in `apps/api/events/tests/test_registration_excel.py` per T098 / FR-019 (partial)
- [X] T103 Guard `is_team_entry` `team_name` extraction against `NEGATIVE_TICK_KEYS` (falling back to `cleaned_name`, matching Doubles `requested_partner_name`) in `apps/api/events/services/registration_excel.py:1652-1654`, plus regression test in `apps/api/events/tests/test_registration_excel.py` per T094 / FR-013 (partial)
