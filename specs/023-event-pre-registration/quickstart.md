# Quickstart Validation Guide: Event Pre-Registration (`023-event-pre-registration`)

**Feature**: `023-event-pre-registration` | **Date**: 2026-12-20

Use these end-to-end validation scenarios after implementation to prove all requirements and success criteria (`SC-001`–`SC-006`).

## Prerequisites

- Local stack running (`just dev` / Docker Compose on `http://localhost:8090`) or test suite runner (`apps/api` pytest + `apps/web` vitest).
- One published test event with:
  - At least 1 solo activity with an age-restricted list (e.g., 60+ or Under 12) and 1 open/cultural activity
  - At least 1 pairs/doubles activity
  - `public_intake_open = true` (enabled in Workspace → Events → Details)
- Signed-out mobile viewport (`375 px`) and signed-in Organizer/Admin session (plus a second helper or Scorer account for RBAC/conflict checks).

## Validation Commands

1. Regenerate OpenAPI client after backend changes:
   - `just api-schema`
2. Run automated verification gate:
   - `just ci` (lint, typechecks, Django tests including privacy, intake, offline sync, import, and `test_no_names_in_code.py`, plus web unit tests).

## Scenario 1: Public Clean Auto-Add vs. Warning / Duplicate Queue (`US1`, `SC-001`, `SC-006`)

1. Open `/events/<slug>/register` while signed out on a `375 px` viewport (test both English and `/hi/...`).
2. Try entering an impossible date (`31-09-2000`) → confirm submission is blocked with a clear bilingual error.
3. Fill a clean brand-new child entry (on-behalf toggle on, separate submitter name/phone, valid DOB, `village_unit`, `district`, `father_or_spouse_name`) and pick 2 eligible activities including 1 pairs activity marked **Looking for a partner**.
4. Confirm eligible lists highlight properly and submit → verify receipt shows a `REG-XXXXXX` code, status **Added to the event list**, a **Share** button, and zero private values.
5. Open the public event participant list → confirm the child appears with display name + `village_unit` (and **Looking for a partner** badge on the pairs list) and **zero** phone, DOB, `father_or_spouse_name`, or `district`.
6. Open Workspace → Event → **Requests → Auto-added** → verify the entry appears with **Undo** available.
7. Submit a second request with the same name + `village_unit` (or missing DOB for an age-restricted list) → verify pre-check shows a generic duplicate warning (zero personal details leaked), and after submitting it lands in **Waiting** without touching public lists.

## Scenario 2: Blind Correction & Reference-Code Status Check (`US3`, `SC-003`, `SC-005`)

1. While signed out on `/events/<slug>`, verify there is **no** phone-number or email lookup field anywhere.
2. Tap **Register / Add Event / Fix Details**, pick **Fix details / Add another event**, submit a phone update and an extra activity, and copy the `REG-XXXXXX` code.
3. Open `/events/<slug>/register/status` and enter the code → confirm only status (**Waiting**), non-private activity labels, and `village_unit` show (zero phone/email/DOB/parentage/district).
4. Verify the live participant list did not change until reviewed.

## Scenario 3: Staff Review, Side-by-Side Merge & Double-Approval Guard (`US2`, `SC-002`)

1. Open Workspace → Event → **Requests → Waiting** as Organizer.
2. Open the waiting duplicate/phone-conflict card → tap **Merge into existing** → verify both old and new values display side-by-side (`phone`, `village_unit`, `father_or_spouse_name`, `date_of_birth`, etc.) and require explicit choice before saving.
3. Complete the merge → verify no duplicate participant card was created, only new activities were added, and `HistoryEntry` recorded the action with private fields masked as `"changed"`.
4. Open a second browser tab logged in as a different helper holding the stale card and try approving → confirm `409 already_reviewed` message shows who already handled it.
5. Log in as a scoped `SCORER` or `JUDGE` → confirm the Requests tab / private request endpoints return forbidden (`403`) and zero private details appear in sync pull.

## Scenario 4: Upgraded Bulk Excel Import (`US4`, `SC-006`)

1. Open Workspace → People & Teams → **Import** → select the event → download the sample `.xlsx` sheet.
2. Confirm columns include **Father's/husband's name**, **Village/unit**, **District**, **Approx. age**, and **Partner**.
3. Upload a sheet containing: Hindi & English names, one impossible date (`31-09-2000`), one phone conflict matching an existing name + village, one *Looking for partner* doubles entry, and an extra `Aadhaar` column.
4. Confirm preview flags the bad date as `problem`, flags `phone_conflict` clearly (without silent overwrite), lists `Aadhaar` under ignored sensitive columns (never stored), and imports valid rows cleanly.

## Scenario 5: Doubles “Looking for a Partner” Pairing & Bracket Guard (`US5`, `SC-004`)

1. On a pairs category containing 2 unpaired **Looking for a partner** entries, tap **Build bracket from list** → verify warning shows `2 unpaired entries`.
2. In **Lists**, select both unpaired entries and tap **Pair these two** → confirm 1 combined pair entry is created, unpaired count drops to `0`, and both appear together as 1 slot in the draw.

## Scenario 6: Verification Summary Privacy & Offline Review (`US6`, `SC-005`)

1. Open Workspace → Event → **Verification Summary**, switch between **By activity** and **By village/unit**, verify pending/unpaired/missing-DOB counts, inspect print preview, and tap **Copy WhatsApp message**.
2. Confirm zero phone numbers, emails, addresses, DOBs, father's/husband's names, or districts appear in either print preview or copied text, while direct public list and registration links are included.
3. Disconnect network in DevTools while on **Requests**, reject or approve a waiting item, reload the page, confirm the pending action stays visible offline, reconnect, and verify it syncs cleanly once.

## Automated Acceptance Reference

- Backend privacy, throttle, auto-add vs waiting, merge conflict, locked-bracket guard, undo, doubles combine, and verification summary tests: `apps/api/events/tests/test_pre_registration.py`
- Import & identity fields tests: `apps/api/accounts/tests/test_identity_and_import.py`
- Zero hardcoded names check: `apps/api/events/tests/test_no_names_in_code.py`
- Web helper unit tests (form eligibility/date validation/WhatsApp share text): `apps/web/src/lib/events/intake.test.ts`
