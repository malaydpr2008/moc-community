# Quickstart & Validation Guide: Slice 03 — Festivals, Game Modules, Scoring & Brackets

## Prerequisites

- Local Docker dev stack running (`just dev-up` → `http://localhost:8090`, Mailpit `http://127.0.0.1:8026`).
- At least one Admin account promoted (`just promote-admin admin@community.local`).
- Migrations applied (`just migrate` or `docker compose -f infra/docker/compose.dev.yml exec api uv run python manage.py migrate`).

## 1. Automated Verification Gate

Run the full CI suite (linting, Django tests including privacy/bracket/standings/offline-sync/conflict tests, OpenAPI schema check, TypeScript API client generation, i18n key parity check, ESLint, `tsc`, and Next.js PWA build):

```powershell
just ci
```

## 2. End-to-End Validation Scenarios

### Scenario A: Festival, Preset & Custom Game Creation (US1)
1. Sign in as Admin at `http://localhost:8090/auth/login` (OTP visible in Mailpit).
2. Navigate to **Workspace → Festivals & Modules** (`/work/festivals`).
3. Create a festival (e.g., *Annual Sports Meet 2026*), set status `OPEN_FOR_REGISTRATION`, and leave **Published** off initially.
4. Open `/events` in an incognito window → confirm the unpublished draft festival does **not** appear.
5. Add **Badminton** (via starter preset → `SETS_POINTS`), **Chess** (`WIN_DRAW_LOSS`), **Cricket** (`CRICKET_INNINGS`), and a custom game **Tug of War** (`GENERIC_SCORE`, unit `Pulls`).
6. Create categories: Badminton `KNOCKOUT` (`SOLO`), Chess `ROUND_ROBIN` (`SOLO`), Cricket `MANUAL` (`TEAM`).
7. Toggle **Published = On** and refresh `/events` in incognito → confirm festival and all 4 modules appear with zero private member data.

### Scenario B: Registrations, Teams & Offline Walk-Ins (US2)
1. Sign in as a regular Member, open the Badminton category, and click **Register** (`SOLO`).
2. Open the Cricket `TEAM` category, enter a team name, and add teammates (from opted-in directory or typed roster labels) → confirm non-opted-in members are never listed.
3. As Organizer/Scorer, go offline in DevTools, register a walk-in Guest in Badminton, and mark them `CHECKED_IN` → confirm `Pending (N)` pill increments and syncs cleanly on reconnect.

### Scenario C: Knockout Bracket, BYEs & Round-Robin Standings (US3)
1. Register 5 participants in Badminton (`KNOCKOUT`), click **Generate Knockout Bracket** → confirm 8-slot tree (3 BYEs auto-advanced into Round 2).
2. Score and complete a Round 1 match → confirm winner automatically populates into the linked Round 2 match slot.
3. Register 4 participants in Chess (`ROUND_ROBIN`), click **Generate Round-Robin Schedule** → confirm 6 pairings created; complete 2 matches → confirm Standings table updates `P/W/D/L/Diff/Pts` accurately.
4. Resize viewport between `≥ 1024px` (desktop horizontal bracket tree) and `375px` (mobile round-by-round tabs + sticky standings column).

### Scenario D: Offline Scoring & Conflict Logging (US4 & US5)
1. Open the published festival and click **Make Available Offline** → confirm button shows `Available Offline ✓` and appears in the Sync Drawer.
2. Disconnect network (DevTools Offline), open `/work/score/[matchId]` for a Badminton match, tap `+` / `-` buttons across sets, click **Save Draft**, reload the page offline → confirm scores persist.
3. Click **Complete Match** while offline, then reconnect → confirm outbox drains, status returns to `Synced`, and Knockout winner advances.
4. Simulate concurrent offline edits to the same match from two sessions → confirm `▲ Conflicts` badge appears and `/work/conflicts` displays the diff with Accept / Revert / Edit Manually.

### Scenario E: Casual Matches & Bilingual Parity (US5 & US6)
1. As a regular Member, navigate to `/casual` → click **Log Casual Match** (`/casual/new`), pick Carrom, enter a quick opponent name, record score, and submit → confirm it appears on `/casual` (including when signed out) and does not appear in `/events`.
2. Switch language toggle to **हिं** (`/hi/...`) across `/`, `/events`, `/events/[slug]`, `/casual`, `/work/festivals`, and `/work/score/[matchId]` → confirm all UI labels render in Hindi while user-entered titles/names remain verbatim.
