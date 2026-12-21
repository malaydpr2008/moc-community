# Quickstart Validation Guide: Spec 028 — Pre-Event Fees, Printable Lists, Per-Activity Deadlines & Talent Nominations

**Feature**: `028-pre-event-fees-lists-nominations` | **Date**: 2026-12-21

## Prerequisites

- Local dev stack running (`docker compose -f infra/docker/compose.dev.yml up -d`) at `http://localhost:8090`, or local test environment (`DJANGO_SETTINGS_MODULE=config.settings.test`).
- Migration applied: `events.0028_pre_event_fees_nominations`.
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

### Scenario 1 — Per-Game Fee Tracking & Partial Payment Accuracy (US1, Q1: A)
1. In Event Manager, configure a festival with `fee_billing_basis = PER_ACTIVITY`, two paid sports activities (`entry_fee_amount = 100` each — Activity A with both Singles and Doubles categories, Activity B with Singles), and one free cultural activity (`entry_fee_amount = 0`).
2. Register Player 1 in Activity A Singles, Activity A Doubles, Activity B Singles, and Activity C (free).
3. Verify Player 1's `my-sheet-status` fee summary shows `total_payable: 200`, `balance_due: 200` (Activity A Singles + Doubles count as 1 game fee under `PER_ACTIVITY`, Activity C shows `FREE`).
4. Upload a payment receipt covering **only** Activity A for Player 1 and approve it as staff.
5. Verify Activity A entries show `VERIFIED`, Activity B still shows `UNVERIFIED` (`fee_due: 100`), `balance_due` updates to `100`, and public sheet responses contain zero payment statuses or balances.
6. Upload a single family receipt covering 2 different games for 2 family members (4 entries total) and verify all 4 entries mark `VERIFIED` on approval.

### Scenario 2 — Printable Public Verification List & Staff Clipboard Sheet (US2, Q2: A)
1. Open `/events/<slug>/participants/print` (both signed out and signed in), test `EN`, `HI`, and `EN + HI` modes and single-activity filter.
2. Confirm clean grouped headers (Activity → Category), serial numbers, bilingual names, village, partner/team, and **zero** phones, DOBs, ages, father/spouse names, notes, or payment statuses.
3. Click **Copy WhatsApp Share Notice** and verify plain-language bilingual summary + live sheet URL.
4. While signed out or as a regular Member, visit `/work/events/<slug]/print-checkin` → confirm access is blocked.
5. As an Organizer, open `/work/events/<slug>/print-checkin` → verify father/spouse name, mobile, per-entry fee due & payment status, plus blank `Cash Receipt No.`, `Present`, and `Signature` columns.

### Scenario 3 — Staggered Deadlines, Cap Exemption & Custom Intake Prompts (US3, Q4: A)
1. Set Activity A's `entries_close_at` to a past timestamp, Activity B's `entries_close_at` to a future timestamp with a required custom prompt (`kind: "choice"`, `is_public: false`), a public-safe prompt (`is_public: true`), and `rules_declaration_required: true`, and Activity C with `counts_toward_cap: false`.
2. Visit `/events/<slug>/register`:
   - Confirm Activity A shows **Registration Closed** and cannot be selected (direct POST returns `409 activity_registration_closed`).
   - Confirm Activity B blocks submit until required prompt and rules checkbox are completed (`400 intake_prompt_required` / `rules_declaration_required`).
   - Confirm a participant at their competitive cultural cap is blocked from a 2nd competitive cultural activity (`entry_limit_exceeded`), yet can still register for cap-exempt Activity C.
3. Check public Participant Sheet: confirm only the `is_public: true` prompt answer appears publicly while the `is_public: false` answer appears strictly in staff view and the owner's `my-sheet-status`.

### Scenario 4 — Talent Felicitation Nominations & Explicit Honors Publish (US4, Q3: A)
1. Enable Talent Nominations on the festival with 3 data-driven recognition categories.
2. While signed out, visit `/events/<slug>/nominations`, nominate a community member with a phone-compressed proof photo containing GPS EXIF metadata, and submit → confirm reference code `NOM-XXXXXX`.
3. Verify saved proof photo has zero EXIF/GPS metadata, direct `/media/private/nominations/...` returns `404`, and unauthorized `GET /api/v1/talent-nominations/<id>/proof/` returns `403`.
4. In Event Manager → **Requests → Talent Nominations**, inspect the nominee, zoom the proof photo, and click **Approve** → confirm `is_published_to_honors` stays `false` and the public Honors/Winners page does NOT show the nominee yet.
5. Open `/work/events/<slug>/print-honors` → confirm clean Ceremony Calling Sheet.
6. Click **Publish to Honors** → confirm ONLY public-safe display fields appear on the public Honors page (zero phone numbers, zero proof photos).

### Scenario 5 — Numbered Official Circulars & Activity Coordinators (US5)
1. Publish a bilingual official circular with `circular_number`, `title`/`title_hi`, and a 1,500-character body → confirm full text renders without truncation and one-tap Copy/Share works cleanly.
2. Configure two coordinators in Event Info linked to specific activities: Coordinator 1 with `show_phone: true`, Coordinator 2 with `show_phone: false`.
3. Visit each activity's page and registration screen → confirm Coordinator 1 shows Call + WhatsApp buttons while Coordinator 2 shows name/role/village ONLY (zero phone exposed in API or UI).
