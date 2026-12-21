# Quickstart Validation Guide: Spec 027 — Participant Sheet Workflows

**Feature**: `027-participant-sheet-workflows` | **Date**: 2026-12-21

## Prerequisites

- Local dev stack running (`docker compose -f infra/docker/compose.dev.yml up -d`) at `http://localhost:8090`, or local test environment (`DJANGO_SETTINGS_MODULE=config.settings.test`).
- Migrations applied: `accounts.0008_bilingual_participant_fields` and `events.0027_sheet_workflows`.
- OpenAPI schema & TypeScript client regenerated (`& "C:\Program Files\Git\bin\bash.exe" scripts/api-schema.sh`).

## Automated Quality Gates

Run from `z:\moc-community` (PowerShell 5.1):
```powershell
& "C:\Program Files\Git\bin\bash.exe" scripts/check-fixed-names.sh
Push-Location apps/api; uv run ruff check .; uv run ruff format --check .; $env:DJANGO_SETTINGS_MODULE="config.settings.test"; uv run python manage.py makemigrations --check --dry-run; uv run pytest -q; Pop-Location
pnpm --filter @moc-community/api-client typecheck
pnpm --filter web check:i18n; pnpm --filter web test; pnpm --filter web lint; pnpm --filter web typecheck; pnpm --filter web build
```

## End-to-End Validation Scenarios

### Scenario 1 — Bilingual EN/HI Display, Cross-Script Search & Translation Import (US1)
1. In Event Manager → **Lists & Entries** → **Import / Export Excel**, download the **Translation Sheet** (`?mode=translation`) or upload a combined bilingual workbook containing both `Player Name (EN)` / `Player Name (HI)` and `Village / Unit (EN)` / `Village / Unit (HI)` (plus one Hindi-only row and one English-only row).
2. Confirm preview shows matched enrichments with 0 duplicate creations; commit import.
3. Visit `/events/<slug>/participants` (English) and `/hi/events/<slug>/participants` (Hindi):
   - Bilingual rows display EN on `/events/...` and HI on `/hi/events/...`.
   - Hindi-only row displays Hindi on English view (never blank); English-only row displays English on Hindi view.
   - Typing a Hindi name on `/events/...` finds the row; typing an English name on `/hi/events/...` finds the row.

### Scenario 2 — Guided Doubles Partner Matching & Mutual Match Highlight (US2)
1. Create or open an unlocked Doubles category with 3 unpaired players (`needs_partner=True`): Player A, Player B, Player C.
2. Open **Suggest Edit** on Player A → verify the **Available Partners** picker lists Player B and Player C (name + village only, excluding Player A). Select Player B and submit.
3. Open **Suggest Edit** on Player B → select Player A and submit.
4. Open **Suggest Edit** on Player C → enter a custom partner name and submit.
5. In Event Manager → **Requests → Sheet Edit Suggestions**:
   - Verify Player A's and Player B's requests both show the **"Mutual Match"** badge.
   - Approve Player A's suggestion → verify Player A & Player B are atomically combined into one Doubles pair, Player B's reciprocal suggestion auto-resolves, and the Participant Sheet now displays the combined pair.
   - Approve Player C's suggestion → verify `requested_partner_name` is saved while `needs_partner` remains active.

### Scenario 3 — Authenticated Withdrawal Guard & Highlighted "Suggest Edit" Button (US3)
1. While **signed out**, visit `/events/<slug>/participants` on mobile (360 px) and desktop (1280 px):
   - Verify the **Suggest Edit** button stands out clearly with high-contrast primary accent color separation.
   - Open **Suggest Edit** → verify the withdrawal checkbox is gated with a sign-in prompt and return link.
   - Attempt direct unauthenticated `POST /api/v1/festivals/<slug>/edit-suggestions/` with `{"proposed_changes": {"withdraw": true}}` → verify **`401`** `login_required_for_withdraw`.
2. **Sign in** as a member, submit a withdrawal request → verify in Event Manager that staff see the verified requester's name and whether it is a self-request or on-behalf request.

### Scenario 4 — "It's Me" Identity Claim & Top "My Entries & Status" Strip (US4)
1. Sign in as a new community member not yet linked to an imported guest player.
2. Visit `/events/<slug>/participants`, find the unclaimed guest row, tap **"It's Me"**, enter a private verification note, and submit → verify confirmation code `CLM-XXXXXX` and **"Claim Pending"** state in the top **"My Entries & Status"** strip.
3. Verify another user's linked row does NOT show **"It's Me"**.
4. As staff, open Event Manager → **Requests → "It's Me" Claims**, inspect side-by-side profiles, and click **Approve** → verify guest registrations merge cleanly into the signed-in member, row now shows **"You"**, and top **"My Entries & Status"** strip displays their linked entries.

### Scenario 5 — Private Payment Receipt Upload (Guest & Family) & Verification (US5)
1. While **signed out**, click **Upload Receipt** on a participant row, choose a large phone screenshot, select 2 family participants in the same event, add optional amount/UTR note and submitter name, and submit → verify client-side compression runs, receipt code `PAY-XXXXXX` is returned, and NO image URL or payment status leaks publicly.
2. Verify direct `/media/private/...` returns **`404`**, and unauthenticated or unrelated-member `GET /api/v1/payment-receipts/<id>/image/` returns **`403`**.
3. Verify saved receipt image on disk has **zero EXIF/GPS metadata**.
4. In Event Manager → **Requests → Payment Receipts**, open the zoomable receipt image and click **Approve (Verify)** → verify both covered family members show `VERIFIED` in staff view and in the linked signed-in member's private **"My Entries & Status"** strip, while public sheet remains completely free of payment badges.
5. Test rejecting a second receipt with a reason → verify signed-in member sees the rejection reason and one-tap **Upload New Receipt** action in their top strip.

### Scenario 6 — Site Admin Instant Direct Edit Without Approval (US6)
1. Sign in as a **Festival Organizer** (non-Admin) → verify `can_direct_edit` is `false`, no direct **"Edit"** button appears, and calling `PATCH .../direct-edit/` returns **`403`**.
2. Sign in as a **Site Admin** → verify `can_direct_edit` is `true`, click direct **"Edit"** on a row, update EN/HI name, village, phone, notes, and payment status, and click **Save** → verify immediate update on the sheet with 0 new pending suggestions and a privacy-masked `HistoryEntry`.
3. On a draw-locked row, verify descriptive/bilingual/payment edits save directly, while attempting category move or withdrawal prompts an explicit confirmation warning (`confirm_locked_structural`) before applying.
