# Quickstart & End-to-End Validation Guide: Spec 026

**Feature**: `026-public-participant-sheet-feedback`  
**Date**: 2026-12-21  
**Spec**: [spec.md](./spec.md) | **Contracts**: [contracts/api-and-ui.md](./contracts/api-and-ui.md)

## Prerequisites

- Local dev stack running (`just dev-up` → `http://localhost:8090`)
- Migration `0026_registration_edit_suggestions_and_feedback` applied (`just migrate`)
- OpenAPI TypeScript client regenerated (`just api-schema`)
- A published test festival with at least 1 game (e.g., Badminton) and imported participants

## Automated Verification Commands

```powershell
# 1. Static guard (Constitution Principle III)
bash scripts/check-fixed-names.sh

# 2. Backend lint, format, migration drift & Spec 026 tests
cd apps/api
uv run ruff check .
uv run ruff format --check .
uv run python manage.py makemigrations --check --dry-run
uv run pytest events/tests/test_participant_sheet_and_feedback.py events/tests/test_rbac_and_privacy.py -q

# 3. Frontend client types, i18n parity, unit tests, lint, typecheck & build
cd ../..
pnpm --filter @moc-community/api-client typecheck
pnpm --filter web check:i18n
pnpm --filter web test
pnpm --filter web lint
pnpm --filter web typecheck
pnpm --filter web build
```

## End-to-End Manual Validation Scenarios

### Scenario 1: Participants-First Activity Page & Info Helpers (US1)
1. Open `/events/<slug>/activities/badminton` (before any draw is locked or matches started) on a 390 px mobile viewport and on desktop.
   - **Expected**: **Participants** is the first tab and active by default; source-of-truth status banner clearly explains the list will generate the official draw once locked; tapping any **Info (`i`)** icon opens a readable EN/HI explanation popover.
2. Check the event mini-site top menu (`EventMenu`).
   - **Expected**: **Participants** appears first in the event menu and navigates to `/events/<slug>/participants`.

### Scenario 2: Mobile Card View, Sticky Sheet View & Privacy Isolation (US2, US4)
1. Open `/events/<slug>/participants` while **signed out** on mobile (`390 px`).
   - **Expected**: Defaults to **Card View** (zero horizontal overflow); tapping a card expands all 9 public-safe fields; switching to **Sheet View** shows a clean spreadsheet with a frozen left **Player Name** column and horizontal swipe cue.
2. Inspect the network payload of `GET /api/v1/festivals/<slug>/participant-sheet/` while signed out and while signed in as a regular `MEMBER`.
   - **Expected**: `is_staff_view: false` and **zero** private fields (`phone`, `email`, `date_of_birth`, `age`, `gender`, `father_or_spouse_name`, `district`, `notes`).
3. Reload the same page while signed in as a Festival `ORGANIZER` or `ADMIN`.
   - **Expected**: `is_staff_view: true` and all 17 canonical fields appear in Staff Sheet view.

### Scenario 3: Suggest Edit → Staff Approval → Source-of-Truth Update & Draw Lock (US2)
1. While signed out, search for a participant on the sheet and tap **Suggest Edit**.
2. Change the player's spelling, update `Village / Unit`, fill a blind private `Mobile No.` correction, enter a reason, and submit.
   - **Expected**: Confirmation shows reference code (`EDT-...`); the live public list does **not** change yet; private mobile number does not appear publicly.
3. Sign in as Organizer → open **Workspace → Events → `<event>` → Requests → Sheet Edit Suggestions**.
   - **Expected**: Card shows clear **Current → Suggested** diff (including the submitted private phone strictly for staff) and 1-tap **Approve** / **Reject**.
4. Click **Approve** and reload the public Participant Sheet.
   - **Expected**: Updated spelling & village appear immediately on the official participant list; audit log records `event.edit_suggestion.approved`.
5. Lock the category's draw (or mark the activity `LIVE`) and return to the public sheet.
   - **Expected**: Banner shows **Locked for draw**, **Suggest Edit** is disabled on locked rows, and direct `POST` attempts return `409 category_locked_for_draw`.

### Scenario 4: Signed-In Member Comments, Critiques & Improvement Notes (US3)
1. View the **Comments & Improvement Notes** section while signed out.
   - **Expected**: Existing visible notes and badged **Organizer** replies are readable (zero private contact data); composer is replaced by **"Sign in to post a note or suggestion"**.
2. Sign in as a `MEMBER`, pick topic **Improvement / Idea**, post a Hindi or English note, edit it, and verify it renders verbatim.
3. Sign in as Organizer → post an official reply (verify **Organizer** badge appears publicly), then test **Hide** moderation (verify the note disappears from public view while audit entry `event.feedback.moderated` is logged).
4. As the original member, delete a second test note via the confirmation dialog.
   - **Expected**: Note is deleted cleanly.
