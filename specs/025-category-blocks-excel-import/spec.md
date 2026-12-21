# Feature Specification: Modular Category Building Blocks & Forgiving Registration Excel Round-Trip

**Feature Branch**: `025-category-blocks-excel-import`

**Created**: 2026-12-21

**Status**: Draft

**Input**: User description: "Standardize modular category building blocks (Play Format: Singles, Doubles, Team; Group: Mix, Men, Women with smart Boys/Girls youth naming and Mixed Doubles pairing; Age Tier: Open, Under 18, 45+, 60+, 75+ where 18–44 enter Open only and 75+ enter all except Under 18) and upgrade registration Excel import/export to a forgiving, bilingual, 100% round-trip sheet format informed by real handwritten and unit player lists (optional personal fields, shared family mobile numbers, unpaired/combined doubles, tick-style format columns, informal age/DOB parsing, staff-only notes, and zero-PII public export)."

## Clarifications

### Session 2026-12-21

- Q: When this update goes live on an existing site, what should happen to superseded starter building blocks (`Mixed Doubles` format, `Boys`/`Girls` groups, `All Ages`/`Under 12`/`Under 16`/`Under 19` age tiers)? → A: Automatically hide (deactivate) all superseded starter blocks and activate the new set (`Mix`, `Open`, `Under 18`, `60+`, `75+`), leaving all existing event categories untouched and allowing admins to re-enable hidden blocks anytime in Library.
- Q: When an uploaded spreadsheet has a single combined Doubles row like `Jay + Deepak Dixit`, how should the importer create the pair? → A: Automatically split on `+` into two individual player profiles (reusing matching rows in the sheet/directory and carrying a shared surname forward when the first token has one word) and link them as one Doubles pair, shown clearly in preview.
- Q: During Excel registration import, what should happen if a row's recorded Age or Gender does not match the chosen category (for example, a 34-year-old listed under `45+`, or a female player listed under `Men`)? → A: Show a clear non-blocking eligibility warning in preview and allow the row to import if the organizer confirms.
- Q: When re-importing an edited Staff Export or uploading a partial unit list, how should the importer treat existing registrations absent from the uploaded file? → A: Never delete or withdraw registrations absent from the uploaded file; only rows present in the file are added or updated (set `Status` to `Withdrawn` on a row to withdraw that entry).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Clean Modular Category Building Blocks & Smart Auto-Naming (Priority: P1)

An event organizer opens the site library and event category builder to set up divisions for a new festival. Instead of seeing overlapping choices (`Mixed Doubles` mixed into play formats alongside `Mix` in groups, or `Boys`/`Girls` multiplying against `60+` and `75+`), the organizer works with three clean, non-overlapping dimensions:
- **Play Format** (entry size only): `Singles`, `Doubles`, `Team`
- **Group** (gender only): `Mix`, `Men`, `Women` — each carrying optional, library-editable display labels for youth tiers (`Boys` / `Girls`) and doubles pairings (`Mixed`)
- **Age Tier** (starter set): `Open`, `Under 18`, `45+`, `60+`, `75+`

When the organizer ticks combinations in the Category Builder, the preview automatically produces natural bilingual names (for example, `Boys Under 18 Singles`, `Girls Under 18 Doubles`, `Mixed Doubles`, `Men 45+ Singles`, `Women 60+ Singles`, `Mix 75+ Singles`) and never generates nonsensical labels like *"Men Mixed Doubles"*, *"Boys 60+"*, or *"Men Under 18"*. Every label remains editable in the library and in the preview before saving.

**Why this priority**: Clean categories are the foundation for both public registration and Excel import. Fixing overlapping building blocks eliminates manual cleanup on every activity and prevents mismatched category names across exports and imports.

**Independent Test**: Open the library and Category Builder on a test festival, select all three Play Formats, all three Groups, and all five Age Tiers, and verify that every generated bilingual preview name is natural, editable, free of clashes, and saves cleanly without duplicating existing categories.

**Acceptance Scenarios**:

1. **Given** a fresh or synced starter library, **When** an organizer opens the Category Building Blocks in the library, **Then** Play Format lists `Singles`, `Doubles`, and `Team` (without `Mixed Doubles`); Group lists `Mix`, `Men`, and `Women` (with editable youth labels `Boys`/`Girls` and doubles label `Mixed`); and Age Tier lists `Open` (default neutral), `Under 18`, `45+`, `60+`, and `75+`.
2. **Given** an organizer selects `Singles` + `Men` + `Under 18` in the Category Builder, **When** the live preview renders, **Then** the proposed English and Hindi names automatically read `Boys Under 18 Singles` / `बालक 18 वर्ष से कम एकल` (and `Girls Under 18 Doubles` for `Doubles` + `Women` + `Under 18`).
3. **Given** an organizer selects `Doubles` + `Mix` + `Open` in the Category Builder, **When** the live preview renders, **Then** the proposed name reads `Mixed Doubles` / `मिश्रित युगल` (omitting the neutral `Open` label), while `Singles` + `Mix` + `Open` reads `Mix Singles` / `मिश्रित एकल`.
4. **Given** an organizer edits a Group's youth or doubles display label in the library (or renames a row in the preview), **When** new categories are combined and saved, **Then** the organizer's custom wording is used without requiring any code change.
5. **Given** a festival already has categories created before this update, **When** the updated starter library is loaded, **Then** existing in-use categories and registrations remain untouched and functional.

---

### User Story 2 - Exact Age-Band & Mixed-Doubles Eligibility Rules (Priority: P1)

Community members of all ages register for activities through the public registration form, walk-in desk, or staff import. Age eligibility follows clear, inclusive community rules evaluated on the festival's start date:
- **0–17 years**: eligible for `Under 18` and `Open` (not `45+`, `60+`, or `75+`).
- **18–44 years**: eligible for `Open` only (too old for `Under 18`, too young for `45+`).
- **45–59 years**: eligible for `Open` and `45+`.
- **60–74 years**: eligible for `Open`, `45+`, and `60+`.
- **75+ years**: eligible for `Open`, `45+`, `60+`, and `75+` — every age tier except `Under 18`.

For `Mixed Doubles` (`Mix` + `Doubles`), when both partners' genders are known and identical, the system shows a clear, non-blocking bilingual warning so organizers and registrants can verify the pairing without blocking legitimate overrides or incomplete profiles.

**Why this priority**: Incorrect boundary ages (such as letting an 18-year-old into `Under 18` or blocking a 75-year-old from `45+` or `60+`) immediately cause registration disputes on event day.

**Independent Test**: Evaluate eligibility across representative participant ages (`12`, `17`, `18`, `34`, `44`, `45`, `59`, `60`, `74`, `75`, `82`) against all five age tiers, and test same-gender vs. opposite-gender vs. unknown-gender pairings in a `Mixed Doubles` category.

**Acceptance Scenarios**:

1. **Given** a participant aged `18` (or any age `18` through `44`) on the festival start date, **When** eligibility is checked across all five starter age tiers, **Then** only `Open` is eligible, and `Under 18`, `45+`, `60+`, and `75+` are marked ineligible for age.
2. **Given** a participant aged `17` on the festival start date, **When** eligibility is checked, **Then** `Under 18` and `Open` are eligible, while `45+`, `60+`, and `75+` are ineligible.
3. **Given** a participant aged `75` (or older) on the festival start date, **When** eligibility is checked, **Then** `Open`, `45+`, `60+`, and `75+` are all eligible, and only `Under 18` is ineligible.
4. **Given** a participant aged `62`, **When** eligibility is checked, **Then** `Open`, `45+`, and `60+` are eligible, while `Under 18` and `75+` are ineligible.
5. **Given** a participant whose age or gender is not recorded, **When** eligibility is checked, **Then** the system flags the missing detail as unknown rather than blocking staff registration or import.
6. **Given** a `Mixed Doubles` (`Mix` + `Doubles`) registration where both partners have known gender and both are the same gender, **When** the registration is reviewed or previewed, **Then** a clear bilingual warning notes that both partners have the same gender, while still allowing organizer confirmation.

---

### User Story 3 - Forgiving Registration Excel Import for Real-World Community Lists (Priority: P1)

An organizer receives player lists digitized from handwritten registers or community unit sheets where most personal fields (phone, father's name, age/DOB, gender, village, district, email, partner) are blank, multiple family members share the same mobile number, ages are written informally (`60+`, `12 वर्ष`, `DOB: 1-7-88`), and players tick both `Singles` and `Doubles` columns or leave doubles partners empty (`Prabhat+`, or a combined row `A + B`).

The organizer uploads the Excel or CSV sheet into the event's registration importer, reviews a clear row-by-row preview (showing new/updated players, resolved categories, warnings, and any missing categories with a one-click option to create them), and confirms the import in one action.

**Why this priority**: Community units gather entries on paper and in WhatsApp/Excel sheets. If the importer demands mandatory phone/email/DOB fields or rejects shared family mobile numbers, organizers fall back to manual re-typing of hundreds of players.

**Independent Test**: Upload a realistic messy spreadsheet containing minimal rows (name + game + format/group only), family members sharing one mobile number, two players with the same name, `Singles` + `Doubles` tick columns, an unpaired doubles row (`Name+`), a combined doubles row (`Name A + Name B`), informal ages (`60+`, `12 वर्ष`, `DOB: 1-7-88`), an Aadhaar column, and an optional organizer note; verify the preview accurately reports every row and committing saves all valid registrations cleanly.

**Acceptance Scenarios**:

1. **Given** a spreadsheet where rows contain only `Player Name`, `Game / Activity`, and either (`Play Format` + `Group` + optional `Age Tier`) or a `Category` column (with phone, email, DOB, age, gender, father's name, village, district, and partner all blank), **When** the organizer previews and commits the import, **Then** every row is accepted without error, `Age Tier` defaults to `Open`, and `Group` defaults to `Mix` when omitted.
2. **Given** a spreadsheet where a father and son (or multiple siblings) have different `Player Name` values but the exact same `Mobile No.`, **When** the organizer previews and commits the import, **Then** neither row is rejected for a duplicate phone number; each imports as its own distinct person and registration.
3. **Given** a spreadsheet where two rows have the exact same `Player Name` with missing or differing secondary details, **When** the organizer previews the import, **Then** the preview displays a non-blocking **Possible duplicate** warning and lets the organizer choose per row to keep as a separate person or skip, rather than silently merging or failing the upload.
4. **Given** a spreadsheet with separate `Singles` and `Doubles` tick columns (`✓`, `Yes`, `Y`, `1`), **When** a player row is ticked in both columns, **Then** the preview automatically expands that row into two registrations (one Singles and one Doubles) for the same player.
5. **Given** a Doubles row whose `Partner / Team` cell is blank, `TBD`, or whose player name ends with `+`, **When** the organizer imports it, **Then** the registration succeeds and is marked as `Looking for a partner` (unpaired) instead of failing validation.
6. **Given** a Doubles row containing a combined pair name (`Jay + Deepak Dixit`), **When** the organizer previews and commits the import, **Then** the importer automatically splits on `+` into two individual player profiles (`Jay Dixit` and `Deepak Dixit`, reusing matching rows in the sheet or directory and carrying a shared surname forward when the first name is a single word) and links them into one Doubles pair, clearly displayed in preview before saving.
7. **Given** two Doubles rows whose `Partner / Team` column references each other (or shares the same pair label within the same category), **When** the organizer commits the import, **Then** the two players are automatically linked into one Doubles pair registration.
8. **Given** a spreadsheet containing informal age/DOB entries (`60+`, `50+`, `12 वर्ष`, `DOB: 1-7-88`, `26 [7-7-01]`) or a combined `Age / DOB` column, **When** previewed, **Then** unambiguous dates/ages are parsed automatically and ambiguous entries are flagged as non-blocking warnings without failing the row.
9. **Given** a spreadsheet referencing a valid `(Game / Activity + Play Format + Group + Age Tier)` combination that does not yet exist on the festival, **When** previewed, **Then** the preview lists the missing categories and offers an opt-in **"Create missing categories on import"** choice so the organizer can import in one step.
10. **Given** a spreadsheet that includes sensitive government ID columns (`Aadhaar`, `PAN`, `Passport`, `आधार`), **When** previewed and committed, **Then** those columns are ignored and never stored, and a notice in the preview confirms they were skipped.
11. **Given** a player whose imported plus existing registrations would exceed the festival's **2 Games + 1 Event** cap, **When** previewed, **Then** the preview flags the cap warning and respects the organizer override setting before committing.

---

### User Story 4 - 100% Round-Trip Registration Export & Guided Excel Template (Priority: P2)

An organizer downloads a guided Excel registration template pre-filled with the festival's live activities, play formats, groups, age tiers, and dropdown lists to share with unit coordinators. Later, the organizer exports either a **Public** sheet (safe to share on WhatsApp or noticeboards with zero personal contact/identity details) or a **Staff** sheet (containing all 17 columns including staff-only organizer notes). If the organizer edits the Staff export in Excel — fixing spelling, adding doubles partners, updating statuses, or appending new players — and re-imports it, existing registrations update cleanly in place without creating duplicates.

**Why this priority**: Eliminating the mismatch between exported columns and importable columns enables seamless offline review and verification cycles across community units.

**Independent Test**: Export a festival's registrations in Public mode (verify zero private columns appear), export in Staff mode (verify all 17 canonical columns appear), edit two existing rows and add two new rows in Excel, re-import the edited Staff file, and confirm existing registrations update in place with zero duplicates.

**Acceptance Scenarios**:

1. **Given** a festival with configured activities and categories, **When** an organizer downloads the **Registration Import Template**, **Then** the workbook contains a styled `Registrations` sheet (clearly distinguishing required vs. optional columns, with spreadsheet dropdown lists and sample rows) plus a `Reference` sheet listing the festival's active activities, play formats, groups, age tiers, and categories.
2. **Given** a festival with registrations containing phone numbers, emails, DOBs, ages, father's names, districts, and staff notes, **When** an authorized organizer downloads the **Public Export**, **Then** the workbook contains only the 9 public columns (`Game / Activity`, `Play Format`, `Group`, `Age Tier`, `Category`, `Player Name`, `Partner / Team`, `Village / Unit`, `Status`) and strictly omits all private contact, demographic, and note fields.
3. **Given** an authorized organizer downloads the **Staff Export**, edits a player's spelling, partner, village, or notes, adds a new player row, and re-imports the file, **When** the import is previewed and committed, **Then** existing `(Member, Category)` registrations update cleanly in place without creating duplicates, and the newly added row is created.
4. **Given** an uploaded sheet contains bilingual headers (English, Hindi, or mixed) in any column order, **When** previewed, **Then** all recognized columns map automatically and unknown non-sensitive columns are listed as ignored without blocking import.

---

### Edge Cases

- **Import scoped to a single activity**: When an organizer starts an import from inside a specific activity's registration screen and the sheet omits the `Game / Activity` column, all rows default to that selected activity rather than failing.
- **Ambiguous or missing format on a multi-format activity**: When an activity has multiple formats (e.g., both Singles and Doubles) and a row specifies neither `Play Format`, `Category`, nor tick columns, the preview highlights that row with a clear actionable warning/default instead of silently guessing wrongly.
- **Conflicting `Category` and structured columns**: When a row supplies both `Category` and (`Play Format` / `Group` / `Age Tier`) and they disagree, the preview flags the mismatch clearly so the organizer can resolve it before committing.
- **Combined `A + B` row where one player is already registered**: Preview checks whether either player is already registered in that category and warns instead of creating a duplicate pair.
- **Same family phone with matching first name vs. distinct full names**: Two rows with the same phone AND the same normalized `Player Name` (e.g., entered twice for Singles and Doubles on two lines) resolve to the **same** person with two registrations; two rows with the same phone and **different** `Player Name` values resolve to **two distinct** people.
- **Duplicate registrations within the same uploaded file**: If the exact same person is listed twice for the exact same `(Game / Activity, Category)` in one file, the second occurrence is flagged as already included (`same` / duplicate entry) and is not created twice.
- **Youth label boundary on custom age tiers**: If an admin creates a custom age tier in the library with a maximum age of 18 or under (e.g., `Under 12`, `Under 16`), Group youth labels (`Boys` / `Girls`) apply automatically; if no maximum age is set or it is above 18, the standard Group label (`Men` / `Women`) applies.
- **Neutral `Open` age tier selected alone**: If an organizer combines `Open` with no Group and no Play Format, the name renders as `Open` / `सभी के लिए`; when combined with Group and/or Play Format, the neutral `Open` label is omitted so names stay concise (`Men Singles`, `Mixed Doubles`).
- **Existing festivals migrating from old starter blocks**: Existing event categories pointing to previously seeded `Mixed Doubles` (format), `Open`/`Boys`/`Girls` (group), or `All Ages`/`Under 12`/`Under 16`/`Under 19`/`Senior 45+` (age tier) continue working without data loss or broken links; updated starter blocks apply cleanly to library defaults and new combinations.
- **Registration closed vs. activity marked Live during Excel import**: Staff Excel import works when festival registration is `CLOSED` (supporting the pre-bracket organizer workflow), while activities already marked `LIVE` or `COMPLETED` enforce live-lock protection and flag attempts to create new categories or add new entries as `activity_live_locked` in preview/commit.
- **Formula injection protection**: Any cell value starting with `=`, `+`, `-`, `@`, tab, or carriage return (such as a player name ending with `+` or a note starting with `-`) is neutralized on export so spreadsheet apps never execute untrusted formulas.
- **Privacy enforcement on `Notes`**: Staff-only `Notes` imported from Excel or edited by organizers MUST never appear in any public page, public API response, public TV view, or Public Excel export.

## Requirements *(mandatory)*

### Functional Requirements

#### Category Building Blocks & Eligibility

- **FR-001**: The site-managed library MUST organize category building blocks into three non-overlapping dimensions: **Play Format** (entry style only), **Group** (gender only), and **Age Tier** (optional minimum/maximum age and neutral flag), with all items editable and deletable by administrators without code changes.
- **FR-002**: The starter library data MUST provide:
  - **Play Format**: `Singles` (solo), `Doubles` (pair), `Team` (team), without `Mixed Doubles` in Play Format.
  - **Group**: `Mix` (any/co-ed, with doubles display label `Mixed` / `मिश्रित`), `Men` (male, with youth display label `Boys` / `बालक`), and `Women` (female, with youth display label `Girls` / `बालिकाएँ`).
  - **Age Tier**: `Open` (default neutral, no age limits), `Under 18` (maximum age `17`), `45+` (minimum age `45`), `60+` (minimum age `60`), and `75+` (minimum age `75`).
- **FR-003**: Each Group building block MUST support optional bilingual display overrides for youth combinations (maximum age 18 or under) and for Doubles combinations, editable in the library interface.
- **FR-004**: When combining Play Format, Group, and Age Tier in the Category Builder, the system MUST assemble names in the order **`[Group] [Age tier] [Play format]`**, automatically substitute the Group's youth label whenever the chosen Age Tier has a maximum age of 18 or under, substitute the Group's doubles label whenever the chosen Play Format is `Doubles`, and omit a neutral Age Tier (`Open`) whenever another dimension is selected — while allowing the organizer to edit any generated bilingual name before saving.
- **FR-005**: Age eligibility evaluated on the festival's start date MUST enforce inclusive minimum and maximum age limits so that ages `0–17` fit `Under 18` and `Open`; ages `18–44` fit `Open` only; ages `45–59` fit `Open` and `45+`; ages `60–74` fit `Open`, `45+`, and `60+`; and ages `75+` fit `Open`, `45+`, `60+`, and `75+` (all except `Under 18`). During staff Excel registration import, any age or gender mismatch against the chosen category MUST be surfaced as a clear, non-blocking bilingual warning in the import preview so organizers can spot typos or intentionally confirm exceptions without blocking the upload.
- **FR-006**: For categories combining `Mix` (co-ed group) with `Doubles` (pair format), the system MUST check partner genders when both are known and display a clear, non-blocking bilingual warning if both partners have the same gender.
- **FR-007**: Updating or reloading starter library items MUST automatically deactivate (hide from the Category Builder) all 9 superseded starter blocks (`Mixed Doubles` play format; `Open`, `Boys`, and `Girls` groups; `All Ages`, `Under 12`, `Under 16`, `Under 19`, and `Senior 45+` age tiers) while activating the new 11-item starter set (`Singles`, `Doubles`, `Team`; `Mix`, `Men`, `Women` with youth/doubles labels; `Open`, `Under 18`, `45+`, `60+`, `75+`), preserving all existing event categories, registrations, and historical references untouched and allowing admins to re-enable any hidden block in the library anytime.

#### Registration Excel Import & Export

- **FR-008**: Registration export and import MUST share one canonical, bilingual-header (English and Hindi, column-order-independent) 17-column schema divided into 9 core public columns (`Game / Activity`, `Play Format`, `Group`, `Age Tier`, `Category`, `Player Name`, `Partner / Team`, `Village / Unit`, `Status`) and 8 optional staff-only columns (`Gender`, `Age`, `Date of Birth`, `Father's / Husband's Name`, `Mobile No.`, `District`, `Email`, `Notes`).
- **FR-009**: Only `Player Name`, `Game / Activity` (unless scoped to a single activity in the import UI), and target category information (either structured `Play Format`/`Group`/optional `Age Tier`, a `Category` column, or tick-style format columns) MUST be required to import a registration row; all other fields MUST be optional and MUST never cause a row to fail when blank.
- **FR-010**: When optional category dimensions are blank on import, `Age Tier` MUST default to `Open`, `Group` MUST default to `Mix`, and `Status` MUST default to `Registered`.
- **FR-011**: The importer MUST allow multiple distinct participants to share the same `Mobile No.` (family members) and MUST match existing participant profiles using `(Mobile No. + Player Name)` first, then `(Player Name + Father's / Husband's Name + Village / Unit)` rather than rejecting duplicate phone numbers across different names.
- **FR-012**: When two rows share the same `Player Name` without sufficient distinguishing details (or match an existing namesake in the directory), the import preview MUST surface a non-blocking **Possible duplicate** warning with a per-row choice to keep as a separate person or skip, rather than failing or silently merging.
- **FR-013**: The importer MUST support tick-style format columns (e.g., `Singles` and `Doubles` containing `✓`, `Yes`, `Y`, or `1`), expanding each ticked column on a row into its own registration entry during preview and commit.
- **FR-014**: For `Doubles` rows on import:
  - Blank `Partner / Team`, `TBD`, `Looking for partner`, or a trailing `+` on `Player Name` MUST import cleanly as an unpaired registration marked `Looking for a partner`.
  - A combined pair name (`Player A + Player B`) MUST be detected in preview, split on `+` into two individual player profiles (reusing matching rows in the uploaded sheet or existing directory, and carrying a shared surname forward when the first name has only one word), and linked into a single paired Doubles registration on commit.
  - Two separate rows referencing each other in `Partner / Team` (or sharing the same pair identifier within the same category) MUST be linked automatically into a single Doubles pair on commit.
- **FR-015**: The importer MUST accept both separate `Age` and `Date of Birth` columns and a combined `Age / DOB` column, parsing standard dates (`YYYY-MM-DD`, `DD-MM-YYYY`, `DD/MM/YYYY`, `DD-MM-YY`, `DOB: ...`) and informal approximate ages (`34`, `60+`, `50+`, `12 वर्ष`) while flagging ambiguous values as non-blocking warnings in preview.
- **FR-016**: During import preview, if a valid `(Game / Activity + Play Format + Group + Age Tier)` combination does not yet exist on the festival, the preview MUST list the missing categories and offer an opt-in **"Create missing categories on import"** option to create them atomically during commit.
- **FR-017**: The import preview MUST evaluate the festival's **2 Games + 1 Event** registration cap against existing plus incoming entries, clearly flag affected rows, and honor the organizer override toggle consistently with manual staff registration.
- **FR-018**: Sensitive government ID columns (`Aadhaar`, `PAN`, `Passport`, `UID`, and Hindi equivalents) MUST always be ignored during import, never stored, and surfaced in the preview summary as ignored.
- **FR-019**: Event registrations MUST support an optional staff-only `Notes` field imported from and exported to Staff Excel sheets; `Notes` MUST NEVER be exposed in Public exports, public pages, or public API responses.
- **FR-020**: Organizers MUST be able to download a guided `.xlsx` **Registration Import Template** containing a formatted `Registrations` sheet (marking required vs. optional columns, Excel dropdown validations, and example rows) and a `Reference` sheet listing the festival's live activities, play formats, groups, age tiers, and categories.
- **FR-021**: **Public Export** MUST include only the 9 public columns (plus optional row number) and strictly omit `Gender`, `Age`, `Date of Birth`, `Father's / Husband's Name`, `Mobile No.`, `District`, `Email`, `Notes`, and claim codes.
- **FR-022**: Re-importing a previously downloaded **Staff Export** (or uploading a partial unit list after offline edits or additions in Excel) MUST be strictly additive/update-only and idempotent: existing `(Member, Category)` registrations present in the file update in place (including setting `Status` to `Withdrawn` to withdraw a specific entry) without creating duplicate registrations or duplicate member profiles, and existing registrations absent from the uploaded file MUST NEVER be deleted or withdrawn.
- **FR-023**: All UI controls, preview statuses, warnings, error messages, sheet headers, and template instructions MUST provide full English and Hindi bilingual parity with plain, non-technical wording and touch-friendly controls (`≥ 48 px` targets, `≥ 16 px` body text).

### Key Entities *(include if feature involves data)*

- **Category Building Block**: A site-managed reusable block belonging to one of three dimensions (`Play Format`, `Group`, or `Age Tier`), carrying bilingual names, dimension-specific attributes (entry type, gender filter, min/max age, default-neutral flag), and optional bilingual display overrides for youth combinations and doubles combinations.
- **Event Category**: A concrete division within a festival activity (for example, *Boys Under 18 Singles* or *Mixed Doubles*), snapshotting its entry type, gender filter, age bounds, and links to its source building blocks so later library edits do not alter past events.
- **Event Registration**: A participant's or pair/team's entry in an Event Category, tracking status, pairing state (`Looking for a partner` or linked pair/team), and an optional staff-only `Notes` text field.
- **Registration Import Preview**: A transient, non-destructive validation summary produced from an uploaded `.xlsx`/`.csv` file showing mapped columns, ignored sensitive/unknown columns, resolved/missing categories, expanded tick rows, paired/unpaired doubles, shared-phone matches, possible namesake warnings, cap warnings, and per-row actions prior to atomic commit.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An organizer can configure all standard categories across a sports activity (e.g., `Boys Under 18`, `Girls Under 18`, `Men`, `Women`, `Mixed Doubles`, `45+`, `60+`, `75+`) using the Category Builder in under **60 seconds** with **0 nonsensical combinations** generated.
- **SC-002**: 100% of age-eligibility boundary test cases (`0–17`, `18–44`, `45–59`, `60–74`, `75+`) across all five starter age tiers produce the exact expected allow/deny outcome on the festival start date.
- **SC-003**: A real-world 30-row community player sheet with missing contact/demographic fields, shared family mobile numbers, unpaired doubles, combined pair rows, tick-style `Singles`/`Doubles` columns, and informal age entries (`60+`, `12 वर्ष`, `DOB: 1-7-88`) previews and imports with **0 false-positive blocking errors** on valid rows.
- **SC-004**: Exporting a festival's registrations in **Staff mode**, editing existing rows and adding new rows in a spreadsheet editor, and re-importing produces **0 duplicate registrations** and **0 duplicate member profiles** while preserving 100% of edited fields including staff notes.
- **SC-005**: Automated privacy verification confirms **0 private fields** (`Mobile No.`, `Email`, `Date of Birth`, `Age`, `Father's / Husband's Name`, `District`, `Notes`, `Aadhaar`) ever appear in Public Excel exports or public event responses.
- **SC-006**: 100% of new UI labels, preview warnings, sheet headers, and template reference content are available in both English and Hindi with zero missing translation keys.

## Assumptions

- **Under 18 upper bound**: Because ages `18–44` participate exclusively in `Open`, `Under 18` uses an upper age limit of `17` (strictly under 18 on the festival start date).
- **Youth participation in Open**: Participants aged `0–17` remain eligible to play up in `Open` (standard in community sports); organizers who ever want an `18+`-only division can add one in the site library without code changes.
- **Existing starter blocks on live sites**: Previously created categories referencing older starter blocks (`All Ages`, `Under 12`, `Under 16`, `Under 19`, `Senior 45+`, `Open` group, `Boys`, `Girls`, or `Mixed Doubles` as a format) remain intact; the migration automatically deactivates (hides) all 9 superseded starter blocks from the Category Builder while activating the new set, and admins can re-enable any hidden block in the library anytime.
- **Online bulk import with offline sync compatibility**: Bulk Excel preview and commit are performed by authorized staff while online; all created/updated categories, profiles, and registrations automatically increment versions and sync cleanly to offline scorer/organizer devices.
- **Scope boundary**: Bracket/draw Excel import and export (already delivered in Spec 024) are unchanged by this feature; this specification covers category building blocks, age/pair eligibility, and registration Excel import/export.
