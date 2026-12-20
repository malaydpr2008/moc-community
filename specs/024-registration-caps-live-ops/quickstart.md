# Quickstart & End-to-End Validation Guide: Spec 024

**Feature**: `024-registration-caps-live-ops`  
**Spec**: [spec.md](spec.md) | **Data Model**: [data-model.md](data-model.md) | **Contracts**: [contracts/api-and-ui.md](contracts/api-and-ui.md)

## Prerequisites

1. Local stack running (`just dev-up`) and migrations applied (`just migrate`).
2. Automated verification passes cleanly:
   - `just ci` (lint, format, migrations check, `pytest`, OpenAPI sync, i18n parity, web unit tests, typecheck, and production build).
   - `bash scripts/check-fixed-names.sh` exits `0`.
3. A test published event with at least 3 sports activities (one with 2+ groups like Singles & Doubles, one with 0 groups to verify empty-state copy) and 2 cultural activities.

---

## Scenario 1 — Collapsible Registration Picker & 2-Sport + 1-Cultural Cap (US1, `375 px` Mobile EN + `/hi`)

1. Open `/events/<slug>/register` while signed out on a `375 px` mobile viewport.
2. Verify all activity cards start **collapsed** with an expand arrow, activity type pill, group count, and `0` selected badge; verify the empty activity shows *"No groups open yet"* instead of an empty box.
3. Expand Sport 1 and tick **two** groups inside Sport 1 (e.g., Singles + Doubles). Confirm the live counter reads **`Sports: 1 / 2 · Cultural: 0 / 1`** (Q1: A).
4. Expand Sport 2 and tick 1 group. Confirm the counter reads **`Sports: 2 / 2`** and Sport 3 is disabled with a clear *"Limit reached"* note.
5. Expand Cultural Event 1 and tick 1 group (`Cultural: 1 / 1`); verify Cultural Event 2 is disabled.
6. Submit and confirm receipt `REG-XXXXXX` (`AUTO_ADDED`).
7. **Anti-bypass check:** Click *Register another*, enter the **exact same person's name + phone/village**, select Sport 3, and submit. Verify it does **not** auto-add, lands in **Waiting** in Workspace → Requests with the **`Entry limit exceeded`** warning badge, and never exposes existing entries on the public screen.
8. Repeat in Hindi (`/hi/events/<slug>/register`) and verify plain wording and ≥ 48 px touch targets.

---

## Scenario 2 — One-Tap Open / Close Registration Lifecycle (US2)

1. Sign in as Organizer and open `/work/events/<slug>`.
2. Confirm the top **Lifecycle Bar** clearly highlights the current stage and shows **Close Registration**.
3. Click **Close Registration** — verify the confirmation dialog displays any waiting request count and unpaired doubles count.
4. Confirm close: verify the stage moves to **Registration Closed**, a prominent **Next step: Create Brackets** prompt appears, and opening `/events/<slug>/register` in a signed-out tab shows *"Registrations are closed"* (while `/events/<slug>/register/status` still works).
5. Verify staff can still approve waiting requests and edit lists while public intake is closed.

---

## Scenario 3 — Excel Export & Import for Registrations and Brackets (US3)

1. In Workspace → **Lists**, download **Export Registrations (Public-Safe .xlsx)** and **Export Registrations (Staff .xlsx)**.
   - Open the Public-Safe file and confirm display name, `village_unit`, activity, group, and partner status are present with **zero** phone numbers, emails, DOBs, `approx_age`, father's/husband's names, or districts.
   - Verify a `SCORER` / signed-out user receives `403` / `401` on the staff export endpoint.
2. Upload a registration `.xlsx` where one participant is listed in 3 distinct sports; verify the preview flags `entry_limit_exceeded` before saving.
3. In **Draws & Results**, open a group with a draft draw, tap **Export Bracket (.xlsx)**, swap two Round 1 participants in Excel, and upload via **Import Bracket**.
   - Verify the preview shows the updated pairings with zero errors, commit succeeds, and the draw matches the Excel sheet.
4. Upload an edited bracket sheet containing one misspelled/unregistered name and confirm preview highlights the exact row error and blocks saving.
5. Lock the bracket, attempt a bracket import commit, and verify HTTP `409 draw_locked` protects the locked draw.

---

## Scenario 4 — Parallel Duration-Based Dynamic Schedule with Lunch Break (US4)

1. In Workspace → **Schedule & Live**, click **Generate Parallel Tracks** — verify 1 track per activity is created automatically plus an optional 60-minute **Lunch Break**.
2. Add a second named station (**Court 2**) under one sport (Q2: A) and set durations (e.g., 15 min / 20 min / 5 min).
3. Tap **Start Event** at the current clock time. Verify every parallel track immediately computes projected start/end times starting from the live click timestamp.
4. Open `/events/<slug>/schedule` on both `375 px` mobile and `1280 px` desktop: verify parallel tracks display cleanly with live projected times and zero private contact details.
5. Tap **Start Lunch** — confirm public `/schedule` and `/tv` display the **Lunch Break** banner and pause queued tracks.
6. Tap **Resume After Lunch** — confirm all afternoon blocks across every parallel track recalculate automatically from the actual resume timestamp.
7. Mark one match complete early (or tap **Shift +10 min** on Track 1) and verify only Track 1's remaining queued blocks shift while Track 2 stays untouched.

---

## Scenario 5 — "Mark Live" Operational Switch & Edit Lock (US5)

1. In Workspace → **Schedule & Live** (or event dashboard), leave Sport A as **Upcoming**, toggle Sport B and Cultural Event 1 to **LIVE** simultaneously, and mark Sport C as **Completed**.
2. Open `/events/<slug>` and `/events/<slug>/tv` while signed out: confirm **Live Now** spotlights Sport B and Cultural Event 1 only (zero PII).
3. Sign in as a **Scorer** or **Judge** and attempt to edit a match/score in Sport A (**Upcoming**) or Sport C (**Completed**): confirm editing is blocked with *"Waiting for organizer to mark this activity Live"* (`409 activity_not_live`). Confirm editing Sport B (**LIVE**) succeeds immediately.
4. Sign in as **Organizer/Admin**, edit a completed match in Sport C, confirm the explicit override prompt appears, and verify saving succeeds and writes an audit entry without returning Sport C to the public Live spotlight (Q3: A).

---

## Scenario 6 — Offline-First Operations & Workspace Cleanup (US6 + Constitution I)

1. While signed in as Organizer on `/work/events/<slug>`, disconnect network (DevTools Offline).
2. Toggle **Mark Live**, tap **Start Lunch** or **Shift Track**, and verify the UI updates immediately, the Sync badge shows pending changes, and reloading offline preserves local state.
3. Reconnect and confirm `sync_outbox` drains cleanly with zero errors and history entries appear on the server.
4. Confirm legacy overlapping registration settings are tucked under *Advanced settings* and visiting `/work/festivals` redirects cleanly to `/work/events`.
