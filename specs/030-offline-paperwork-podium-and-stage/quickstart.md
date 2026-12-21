# Quickstart Validation Guide: Spec 030

**Feature**: `030-offline-paperwork-podium-and-stage`  
**References**: [spec.md](spec.md) · [data-model.md](data-model.md) · [contracts/api-and-ui.md](contracts/api-and-ui.md)

## 1. Prerequisites & Automated Quality Gates

Run all repository quality gates from the repo root (`z:\moc-community`) before concluding implementation:

```powershell
# 1. Fixed community/game name guardrail (Constitution III)
bash scripts/check-fixed-names.sh

# 2. Backend lint, format, migrations check, and full pytest suite
cd apps/api
uv run ruff check .
uv run ruff format --check .
uv run python manage.py makemigrations --check --dry-run
uv run pytest -q events/tests/test_offline_paperwork_podium_stage.py
uv run pytest -q

# 3. Regenerate & typecheck typed OpenAPI client (Constitution VI)
uv run python manage.py spectacular --file ../../packages/api-client/schema.yaml
cd ../../packages/api-client
pnpm generate
pnpm typecheck

# 4. Frontend i18n parity, tests, lint, typecheck, and production build
cd ../../apps/web
pnpm check:i18n
pnpm test
pnpm lint
pnpm typecheck
pnpm build
```

---

## 2. End-to-End Validation Scenarios

### Scenario A — One-Stop Print Paperwork Pack, All Templates, Multi-Judge & Zero-PII Guardrail (US1)
1. Prepare a published festival containing:
   - A `KNOCKOUT` category (`SETS_POINTS` template) with a locked draw,
   - A `ROUND_ROBIN` category (`WIN_DRAW_LOSS` template),
   - A `CRICKET_INNINGS` category,
   - A `JUDGE_RUBRIC` cultural category with configured criteria/max marks and 5 participants,
   - A `DIRECT_PODIUM` mass-start race category with 12 participants,
   - A locked Stage Calling Queue showcase category with 6 performers and a session start time.
2. **RBAC checks**:
   - Sign in as a plain community member → `GET /api/v1/festivals/<slug>/paperwork-pack/` returns `403`.
   - Sign in as a scoped Scorer assigned only to the `SETS_POINTS` module → `/work/events/[slug]/paperwork` loads only that module (`scope: "ASSIGNED_ACTIVITIES"`); requesting an unassigned `module_id` returns `403`.
   - Sign in as a scoped Judge assigned only to the `JUDGE_RUBRIC` module → loads only the cultural module.
   - Sign in as a Festival Organizer, Member Manager, or Global Site Admin → loads the full festival pack (`scope: "FULL_FESTIVAL"`).
3. **Print & Privacy checks**:
   - Switch display language between `EN`, `HI`, and `EN + HI`; set `judge_copies=3` and `blank_count=4`.
   - Trigger browser Print Preview (`window.print()`) and verify:
     - Clean A4 page breaks between categories, blank scorecards, and `Judge 1` / `Judge 2` / `Judge 3` copies.
     - Template-specific score grids render accurately for every scoring template.
     - **Zero PII**: inspect JSON payload and rendered DOM to verify zero phone numbers, emails, addresses, DOBs, ages, father/spouse names, staff notes, or payment details appear anywhere.

### Scenario B — Mass-Start / Multi-Heat Direct Podium Scoring & Offline Sync (US2)
1. Configure a category with `format="DIRECT_PODIUM"` and 12 active participants.
2. **Path 1 — Direct Podium (No Heats)**:
   - Open `/work/podium/[categoryId]` as a scoped Scorer, search a participant by Hindi or English name or village, assign 1st and 2nd place only (omitting 3rd place per Q2: A), add a short result note (`"14.2s"`), and click **Save & Publish Podium**.
   - Verify Winners appear immediately on the public Activity page, Category Results, and Festival Winners page without any 1v1 matches.
3. **Path 2 — Multi-Heat → Final with Joint 3rd Place While Offline**:
   - Toggle browser DevTools to **Offline** on `/work/podium/[categoryId]`.
   - Tap **Create Heats** (2 balanced heats of 6), mark 3 qualifiers per heat, tap **Advance to Final**, reload the page offline and verify local Dexie state persists intact.
   - Assign 1st, 2nd, and two tied 3rd-place winners (`rank: 3` × 2) and tap **Save & Publish Podium**.
   - Reconnect online, verify `POST /api/v1/sync/push` drains cleanly (`APPLIED`), and verify both tied 3rd-place winners display on `/events/[slug]/winners` and in each winner's profile medals.
4. **Conflict Handling**:
   - Simulate two concurrent offline edits to the same category's podium (`base_version < server.version`) and verify `SyncConflict` is created as `OPEN` in `/work/conflicts` rather than silently discarding edits.

### Scenario C — Locked Stage Calling Queue, Confirmed Slot Strip & Offline Backstage Runner (US3)
1. As an Organizer, open a cultural/literary showcase category, arrange 6 performers in slots `#1..#6`, set a session start time (e.g., Day 1, 7:00 PM), optional stage label, and optional planning slot duration (`5` min), and click **Lock & Publish Calling List**.
2. Print the **Stage Anchor & Backstage Calling Sheet** from the Paperwork Pack and confirm Slot #, session start time, planning duration, EN/HI performer names, village/unit, performance title, and Reported / On Stage / Done checkboxes appear cleanly.
3. Sign in as performer #5:
   - Open the public Activity page and **My Entries & Status** strip.
   - Confirm Slot `#5`, Session Start Time, and live **"Now On Stage"** indicator appear — and confirm **no fragile auto-calculated per-slot clock times** (like "7:20 PM") appear publicly (`Q3: A`).
4. Sign in as a scoped backstage Scorer on mobile (360 px viewport), go **Offline**, tap **Up Next** on Slot `#2` and **On Stage** on Slot `#1`, verify ≥ 48 px buttons and zero horizontal overflow, reload offline, then reconnect and verify `PerformanceEntry` syncs cleanly and updates the public **"Now On Stage: Slot #1"** indicator.
