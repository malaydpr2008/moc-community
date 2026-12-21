# Quickstart & End-to-End Validation Guide: Spec 025

**Feature**: `025-category-blocks-excel-import`  
**Date**: 2026-12-21  
**Spec**: [spec.md](./spec.md) | **Contracts**: [contracts/api-and-ui.md](./contracts/api-and-ui.md)

## Prerequisites

- Local dev stack running (`just dev-up` → API on `http://localhost:8090/api/v1`, Web on `http://localhost:8090`)
- Database migrations applied: `uv run python manage.py migrate` (in `apps/api`)
- Generated TypeScript client up to date: `just api-client`
- Signed in as a festival `ADMIN` or `ORGANIZER`

## Automated Verification Commands

```powershell
# 1. Static guard (Constitution Principle III: zero hardcoded game/group/samaj names in code)
bash scripts/check-fixed-names.sh

# 2. Backend lint, format, schema drift & targeted tests
cd apps/api
uv run ruff check .
uv run ruff format --check .
uv run python manage.py makemigrations --check --dry-run
uv run pytest events/tests/test_category_modules.py events/tests/test_eligibility.py events/tests/test_registration_excel.py accounts/tests/test_member_import.py -q

# 3. Frontend i18n parity, unit tests, lint, typecheck & production build
cd ../web
npm run check:i18n
npm test
npm run lint
npm run typecheck
npm run build
```

## End-to-End Manual Validation Scenarios

### Scenario 1: Clean 3×3×5 Category Builder & Smart Auto-Naming (US1)
1. Open `/work/library` → inspect **Play Formats**, **Groups**, and **Age Tiers**.
   - **Expected**: Active items are `Singles`, `Doubles`, `Team`; `Mix` (Doubles label `Mixed`), `Men` (Youth label `Boys`), `Women` (Youth label `Girls`); `Open` (neutral), `Under 18` (`≤ 17`), `45+`, `60+`, `75+`. Superseded blocks (`Mixed Doubles`, `Boys`, `Girls`, `All Ages`, `Under 12/16/19`, `Senior 45+`) appear hidden/inactive without breaking older categories.
2. Open a festival activity's **Category Builder** (`CategoryCombiner`), select `Singles` + `Doubles`, `Mix` + `Men` + `Women`, and `Open` + `Under 18` + `45+` + `60+` + `75+`.
   - **Expected**: Preview displays natural bilingual names (`Men Singles`, `Women Doubles`, `Mixed Doubles`, `Boys Under 18 Singles`, `Girls Under 18 Doubles`, `Men 45+ Singles`, `Women 60+ Singles`, `Mix 75+ Singles`) with zero nonsensical names (`Boys 60+`, `Men Mixed Doubles`).
3. Edit one preview label inline and click Create.
   - **Expected**: Categories save cleanly; re-opening Category Builder marks already-created combinations as added.

### Scenario 2: Exact Age Matrix & Mixed Doubles Warning (US2)
1. Check eligibility across ages `17`, `18`, `34`, `44`, `45`, `59`, `60`, `74`, `75`, `82` against all 5 age tiers.
   - **Expected**: `17` → `Under 18` + `Open`; `18–44` → `Open` only; `45–59` → `Open` + `45+`; `60–74` → `Open` + `45+` + `60+`; `75+` → `Open` + `45+` + `60+` + `75+` (all except `Under 18`).
2. Pair two `MALE` participants in `Mixed Doubles` (`Mix` + `Doubles`).
   - **Expected**: Non-blocking bilingual warning (`mixed_doubles_same_gender`) appears; organizer can still confirm.

### Scenario 3: Forgiving Real-World Excel Import (US3)
1. Upload a test `.xlsx` modeled on real community lists containing:
   - Minimal rows (`Player Name` + `Game / Activity` + `Play Format` + `Group` only; all other cells blank)
   - Father & son and 3 siblings sharing the exact same `Mobile No.`
   - Two rows with identical `Player Name` (`Possible duplicate`)
   - Tick-style `Singles` = `✓` and `Doubles` = `✓` columns on the same row
   - Unpaired Doubles (`Prabhat+` and blank `Partner / Team`)
   - Combined Doubles row (`Jay + Deepak Dixit`)
   - Informal `Age / DOB` entries (`60+`, `12 वर्ष`, `DOB: 1-7-88`, `26 [7-7-01]`)
   - An `Aadhaar` column (blank or populated)
   - An age mismatch row (age `34` in `45+`) and a player exceeding 2 Games + 1 Event
   - A valid combination not yet created on the festival (e.g., `Men 60+ Doubles`)
2. Click **Preview**:
   - **Expected**: Zero false-positive errors on minimal rows or shared phones; `Aadhaar` listed as ignored; tick row expanded to 2 entries; `Jay + Deepak Dixit` split into 2 linked players; `Prabhat+` marked `Looking for a partner`; missing category listed with opt-in create checkbox; namesake, eligibility, uncertain age, and cap warnings clearly shown.
3. Check **"Create missing categories on import"**, skip one duplicate warning row if desired, and click **Confirm Import**.
   - **Expected**: Atomic commit succeeds; all new categories, distinct family members, paired/unpaired doubles, and staff `Notes` are saved.

### Scenario 4: Guided Template, Zero-PII Public Export & 100% Staff Round-Trip (US4)
1. Download **Registration Import Template** (`/api/v1/festivals/<slug>/registrations/template.xlsx`) and open in Excel/LibreOffice.
   - **Expected**: `Registrations` sheet shows required/optional column styling, working dropdowns for Activity/Format/Group/Age Tier/Gender/Status, and sample rows; `Reference` sheet lists live festival data.
2. Download **Public Export** (`?mode=public`).
   - **Expected**: Exactly 9 public columns; strictly zero Phone, Email, DOB, Age, Father's Name, District, Notes, or Claim Code.
3. Download **Staff Export** (`?mode=staff`), edit one player's `Village / Unit` and `Notes`, set another player's `Status` to `Withdrawn`, add 1 new player row, and re-import the file.
   - **Expected**: Zero duplicate members or registrations; edited fields & `Withdrawn` status update in place; new player is added.
4. Upload a separate 3-player partial unit sheet (e.g., Baroda unit only) and commit.
   - **Expected**: The 3 unit players are added while all existing players from other units remain completely untouched.
