# Quickstart & Validation Guide: Cultural & Other Event Modules (Slice 04)

**Feature**: `005-cultural-event-modules`  
**References**: [spec.md](file:///z:/moc-community/specs/005-cultural-event-modules/spec.md) · [data-model.md](file:///z:/moc-community/specs/005-cultural-event-modules/data-model.md) · [cultural-api.md](file:///z:/moc-community/specs/005-cultural-event-modules/contracts/cultural-api.md)

---

## Prerequisites

- Local Docker stack running (`just dev-up`) on `http://localhost:8090` with `community_db` migrated (`events.0002_cultural_modules`).
- At least one Global Admin (`admin@community.local`) and two regular Member accounts assigned as `JUDGE` on a Cultural module (e.g., Singing).

---

## Validation Scenarios

### 1. Automated Quality Gate (`just ci`)
Run from repo root:
```powershell
just ci
```
**Expected**:
- `ruff check` & `ruff format --check` pass with 0 issues.
- `pytest` passes all existing tests plus new Slice 04 cultural, Judge isolation, privacy, aggregation, publication-lock, offline-sync, and Guest-merge tests.
- `drf-spectacular` generates OpenAPI schema with **0 warnings / 0 errors** and regenerates `packages/api-client`.
- `check:i18n` passes with 100% `en.json` / `hi.json` key parity.
- `eslint`, `tsc --noEmit`, and `next build` (with Serwist `/sw.js`) pass cleanly.

### 2. Cultural Module Setup & Stage Lineup (US1)
1. Sign in as Admin/Organizer and open `/work/festivals`.
2. Add a **Singing** module from the Singing starter preset (`JUDGE_RUBRIC`), verify default criteria (*Sur / Pitch*, *Taal / Rhythm*, *Expression & Confidence*) and `show_individual_judge_scores_publicly = false`.
3. Create an **Under-16 Solo** category, register 3 participants (including 1 Guest walk-in, and 1 member with an optional `performance_title`), and click **Populate Lineup**.
4. Reorder the stage sequence (`#1`, `#2`, `#3`) and edit a song title.
5. Assign Judge A and Judge B (`JUDGE` role scoped to the Singing module) via `/work/members`.

**Expected**: Lineup persists in sequence order; `/work` shows the Singing category under Judge A's and Judge B's assignments.

### 3. Offline-Capable Judge Rubric Scoring & Strict Judge Isolation (US2)
1. Sign in as **Judge A**, open `/events/<slug>`, click **Download for Offline**, and open `/work/judge/<categoryId>`.
2. Switch the browser to **Offline** (DevTools Network → Offline).
3. Tap through performers `#1`, `#2`, `#3` in the performer strip, enter half-point scores (e.g., `8.5`, `9.0`, `8.0`) and private remarks, and tap **Submit Score**.
4. Reload the page while still Offline.
5. Reconnect the network and click **Sync Now** (or wait for auto-sync).
6. Sign in as **Judge B** in a separate session and open `/work/judge/<categoryId>`.

**Expected**:
- Judge A's scores survive offline reload, show `Pending (N)` while offline, and sync cleanly (`Synced`) on reconnect with 0 duplicates.
- Judge B sees an empty rubric sheet and receives zero data from Judge A in both UI and network responses.

### 4. Score Aggregation, Tie Review, Winner Publication & Late Sync Guard (US3)
1. Have **Judge B** submit scores (creating a tie between `#2` and `#3`).
2. As **Organizer**, open the category's Cultural Results & Winner Publication panel: verify both Judges' individual breakdowns, the mean `computed_total_score`, and the tie badge.
3. Confirm final ranks (`1`, `2`, `2` or broken tie) + award labels (*1st Prize*, *Best Voice*) and click **Publish Winners**.
4. Attempt a late offline `JudgeScore` sync from a Judge device while published.

**Expected**:
- Public `/events/<slug>/<moduleSlug>` **Final Winners** tab displays published ranks and awards immediately.
- Late offline Judge sync is rejected with `"Winners already published — ask Organizer to re-open judging."` and remains safely visible in the Judge's Sync Drawer until Organizer clicks **Re-open Judging**.

### 5. Non-Scored `PARTICIPATION` Showcase & Privacy / Bilingual Checks (US4 & US5)
1. Create an **Open Mic & Felicitation** module using the `PARTICIPATION` preset, add entries with topics and a *Crowd Favorite* appreciation label.
2. Open the published Singing and Open Mic module pages while **signed out** in both English (`/events/...`) and Hindi (`/hi/events/...`) on `375px` mobile and `1280px` desktop viewports.
3. Toggle `show_individual_judge_scores_publicly = true` on Singing and reload the public **Final Winners** tab.

**Expected**:
- `PARTICIPATION` module shows Lineup & Highlights without numeric score columns.
- Signed-out public API & HTML expose zero phone numbers, emails, addresses, DOBs, or private judge remarks.
- When `show_individual_judge_scores_publicly = true`, public view shows only anonymous `"Judge 1"`, `"Judge 2"` labels + numeric scores (never real judge names or remarks).
