# Quickstart Validation Guide: Spec 022

**Feature**: Simple UX, Modular Event Lists, and Cricket-Only Live Scoreboard  
**Data Model**: [data-model.md](data-model.md) · **Contracts**: [contracts/api-and-ui.md](contracts/api-and-ui.md)

Use this guide after implementation to verify every user story and success criterion (`SC-001`–`SC-006`) end-to-end.

---

## 1. Prerequisites & Automated Quality Gate

1. Apply database migrations (loads starter `CategoryModule` rows idempotently):
   ```powershell
   uv --directory apps/api run python manage.py migrate
   ```
2. Regenerate the typed API client after any OpenAPI schema change:
   ```powershell
   just api-schema
   ```
3. Run the full CI gate (lint, typechecks, Django tests including `test_no_names_in_code.py`, web unit tests):
   ```powershell
   just ci
   ```
   **Expected**: All checks pass with zero hardcoded game/category/event/samaj names in code (`SC-006`).

---

## 2. End-to-End Validation Scenarios

### Scenario A — Modular Category Builder (`US1`, `SC-001`)
1. Sign in as **Admin** and open **Workspace → Setup & Library**.
2. Verify the **Play formats**, **Groups**, and **Age tiers** tabs show editable starter modules in English and Hindi; add a custom module (e.g., *Mixed 30+*) and confirm it saves.
3. Open **Workspace → Events → New event**, fill the 1-step form (confirm `who_can_join` defaults to **Only staff enter people**), and land directly in its **Lists** tab.
4. Add a game (e.g., Badminton) → tap **Build game lists** → tick `Singles`, `Doubles` × `Open`, `Men`, `Women` (6 combinations) → untick 1 unwanted combination → save.
5. **Verify**:
   - Exactly 5 categories appear on that game in English and Hindi.
   - Singles categories have `SOLO` entry style; Doubles categories have `DOUBLES` entry style.
   - Re-running the combiner with the same selections creates `0` duplicates (`skipped: 5`).
   - Total time on a phone < 2 minutes (`SC-001`).

### Scenario B — Event Lists as Single Source of Truth for Brackets (`US2`, `SC-002`)
1. On a **Singles** category in **Lists**: use bulk tick to add 8 members + 1 walk-in guest → tap **Build bracket from list**.
2. On a **Doubles** category in **Lists**: add 2 pairs by picking 2 members each, plus 2 pairs by typing quick pair names → tap **Build bracket from list**.
3. Before locking the bracket, add 1 more entry to the list and confirm it appears in the draw automatically.
4. Lock the bracket; then try deleting a placed entry from the **Lists** tab.
5. **Verify**:
   - System blocks silent deletion (`409 bracket_locked`) and offers **Unlock draw** or **Mark walkover**.
   - Total time to populate 16 Singles (or 8 Doubles pairs) and lock the bracket < 3 minutes (`SC-002`).

### Scenario C — Direct Win / Lose / Draw & Quick Podium (`US3`, `SC-003`)
1. Inside **Event Manager → Brackets & Results**, open the locked 8-entry knockout bracket for a non-innings game.
2. Tap a Round 1 match → verify the **inline quick-result sheet** opens (no separate set-by-set scoring page).
3. Record **Side A Won** with optional short note *"21–18, 21–15"* and set court *"Court 2"*.
4. Switch browser to **Offline** mode, record the next match as **Side B Won**, reload offline, and reconnect.
5. On a league/group match, verify **Draw** is enabled and updates the points table; on a knockout match, verify **Draw** is disabled.
6. On another category with no match scores entered, open **Winners** tab → pick 1st, 2nd, 3rd from its list → **Publish winners**.
7. **Verify**:
   - Knockout winners advance automatically; offline write syncs cleanly on reconnect (`SC-006`).
   - All 7 matches of an 8-player bracket can be completed in < 2 minutes (`SC-003`).
   - Published quick-podium winners appear on the public event **Winners** tab and global `/winners`.

### Scenario D — Cricket-Only Live Scoreboard (`US3`, `SC-005`)
1. With no innings-style (`CRICKET_INNINGS`) match in progress, open `/events/<slug>` in an incognito window.
   - **Verify**: Zero live banners, zero "Nothing live" empty boxes, zero 15-second live polling requests in Network tab.
2. Start a `CRICKET_INNINGS` match (`IN_PROGRESS`) and update its innings score.
   - **Verify**: A **Live Scoreboard** card appears at the top of `/events/<slug>` showing the current score and linking straight to the full scorecard.
3. Mark the `CRICKET_INNINGS` match `COMPLETED`.
   - **Verify**: The Live Scoreboard card disappears cleanly on refresh.

### Scenario E — Simple Public Event Page, Privacy & Navigation (`US4`, `US5`, `SC-004`, `SC-006`)
1. Open `/` on a mobile viewport (375 px) while **logged out**.
   - **Verify**: Bottom bar has exactly 4 tabs (**Home**, **Events**, **Winners**, **Sign in**) with ≥ 48 px height; no `Stats` link in main nav.
2. Tap **Events** → open the published event.
   - **Verify**: Only the 3 tabs (**Games & Lists**, **Winners**, **Info** if filled) appear; no duplicate quick-link row, no "Notify me" push card, no follow stars, no TV Mode box.
3. Tap a game card → switch category pills → check **Bracket & Matches**, **Participants List**, and **Results**.
   - **Verify**: Public Participants List shows display names, pair/team names, and photos only — zero phone numbers, emails, addresses, or dates of birth (`SC-006`). No "Join" button appears when `who_can_join` is staff-only.
4. Visit legacy URLs `/events/<slug>/draws`, `/events/<slug>/results`, `/events/<slug>/schedule`, `/events/<slug>/tv`, and `/work/festivals`.
   - **Verify**: Clean redirects to the simplified pages; direct `/events/<slug>/bracket/<categoryId>` share link still renders and prints properly.
5. Toggle language to **हिन्दी (Hindi)** and verify all new tabs, module combinations, list controls, and Win/Lose/Draw buttons render in Hindi.
