# Phase 1 Contracts: API, Excel Workbooks, Offline Sync & UI

**Feature**: `024-registration-caps-live-ops`  
**Date**: 2026-12-21  
**Spec**: [spec.md](spec.md)

## 1. Registration Caps & Public Intake Contracts

### 1.1 Extended `GET /api/v1/festivals/{slug}/intake/options/`
Adds participation cap settings to `festival` and explicit bucket flag to `modules`:
```json
{
  "festival": {
    "id": "...",
    "slug": "...",
    "status": "OPEN_FOR_REGISTRATION",
    "public_intake_open": true,
    "max_sports_per_person": 2,
    "max_cultural_per_person": 1
  },
  "modules": [
    {
      "id": "...",
      "name": "...",
      "name_hi": "...",
      "kind": "GAME",
      "template_type": "SETS_POINTS",
      "is_cultural": false,
      "live_status": "UPCOMING",
      "categories": [ ... ]
    }
  ],
  "age_on": "2027-01-02"
}
```

### 1.2 Extended `POST /api/v1/festivals/{slug}/intake/`
- **Single-form cap check:** Counts distinct `ActivityModule` IDs in `items` split by `is_cultural_module(mod)`. If `distinct_sports > max_sports_per_person` or `distinct_cultural > max_cultural_per_person`: returns HTTP `400`:
  ```json
  {
    "code": "entry_limit_exceeded",
    "detail": "entry_limit_exceeded",
    "bucket": "sports",
    "selected": 3,
    "limit": 2
  }
  ```
- **Repeat-submission anti-bypass check:** If `find_member_matches()` finds a probable existing participant (or existing pending `WAITING` `RegistrationRequest` for the same festival with matching normalized identity), computes the union of their existing active distinct modules + incoming modules. If that union exceeds either cap, **never** auto-adds; routes to `WAITING` with warning:
  ```json
  {"code": "entry_limit_exceeded", "bucket": "sports", "current": 2, "combined": 3, "limit": 2}
  ```

### 1.3 Staff Review Override (`POST /api/v1/requests/{id}/approve|merge|apply-correction/`)
- Accepts optional `override_cap: boolean` (default `false`).
- If applying the selected categories would push the target participant over `max_sports_per_person` or `max_cultural_per_person` and `override_cap` is `false`, returns HTTP `409`:
  ```json
  {"code": "entry_limit_exceeded", "bucket": "sports", "current": 2, "combined": 3, "limit": 2}
  ```
- When `override_cap: true` is confirmed by an Organizer/Admin, proceeds and records `{"override_cap": true}` in `HistoryEntry`.

### 1.4 Self-Join & Manual Entry Cap Enforcement
- `GET /api/v1/categories/{id}/join-check/` adds `"entry_limit_exceeded"` to `problems` (and sets `state = "not_fit"`) when the signed-in member already occupies the maximum distinct sports or cultural events and this category belongs to a new module.
- `POST /api/v1/categories/{id}/registrations/`, `POST /api/v1/categories/{id}/pairs/`, `POST /api/v1/categories/{id}/bulk-entries/`, and `EventRegistrationSyncHandler` enforce `caps.py`:
  - Member self-join: returns HTTP `400 entry_limit_exceeded` (no override allowed).
  - Staff manual/pair/bulk entry: returns HTTP `409 entry_limit_exceeded` unless `override_cap: true` is passed (logged in `HistoryEntry`).

---

## 2. Unified Registration Lifecycle Contract

### 2.1 `POST /api/v1/festivals/{slug}/registration-state/`
- **Auth:** `IsAuthenticatedMember` + `can_manage_festival(profile, festival.id)`
- **Request:**
  ```json
  {"action": "open" | "close", "publish_if_draft": true}
  ```
- **Response (`200 OK`):**
  ```json
  {
    "festival_id": "...",
    "slug": "...",
    "status": "REGISTRATION_CLOSED",
    "is_published": true,
    "public_intake_open": false,
    "waiting_requests_count": 2,
    "unpaired_doubles_count": 1,
    "version": 4
  }
  ```
- Also supports updating `max_sports_per_person` and `max_cultural_per_person` via existing `PATCH /api/v1/festivals/{slug}/`.

---

## 3. Excel Export & Import Contracts (`.xlsx`)

### 3.1 Export Registrations
- **Endpoint:** `GET /api/v1/festivals/{slug}/exports/registrations.xlsx`
- **Query Params:**
  - `mode`: `"public"` (default) | `"staff"`
  - `category_id`: optional UUID to filter to one group
- **Auth:** `IsAuthenticatedMember` + (`can_manage_festival` or `member_is_member_staff`)
- **Response:** `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` with `Content-Disposition: attachment; filename="<slug>-registrations-<mode>.xlsx"`.
- **Columns:**
  - `mode=public`: `Activity`, `Group`, `Display Name`, `Village / Unit`, `Entry Type`, `Partner / Team`, `Status`
  - `mode=staff`: adds `Father's / Husband's Name`, `District`, `Gender`, `Date of Birth`, `Approx Age`, `Phone`, `Email`, `Requested Partner`

### 3.2 Export Brackets / Draws
- **Single Category:** `GET /api/v1/categories/{category_id}/draw/export.xlsx`
- **Whole Event (multi-sheet):** `GET /api/v1/festivals/{slug}/exports/brackets.xlsx`
- **Auth:** `IsAuthenticatedMember` + `can_manage_festival` (or `can_enter_people`)
- **Sheet Columns (strictly zero PII):**
  `Round`, `Round #`, `Match #`, `Stage`, `Group`, `Side A`, `Side B`, `Status`, `Winner`, `Score Summary`
- If a category has a `DRAFT` draw (not locked into `Match` rows yet), exports Round 1 pairings directly from `Draw.slots` (showing `"BYE"` and empty slots clearly).

### 3.3 Import Bracket / Draw (Preview & Commit)
- **Download Template:** `GET /api/v1/categories/{category_id}/draw/template.xlsx` (pre-populates a second reference sheet `Registered Entries` listing all active non-unpaired `display_name`s in the category so organizers avoid typos!).
- **Per-Kind Sheet-to-Slot Mapping Rules:**
  - `KNOCKOUT`: Reads Round 1 rows (`Round # == 1` or blank) in `Match #` order; each row maps `(Side A, Side B)` to consecutive slot pairs `[2*i, 2*i+1]` in `Draw.slots` (`"BYE"` → `"BYE"`), auto-padding to the next power of 2 (`places`) if needed with a preview warning.
  - `LEAGUE`: Reads unique ordered participant names from `Side A` / `Side B` (or a single `Entry` column) into `Draw.slots` (`places = len(entries)`).
  - `GROUPS_KNOCKOUT`: Groups rows by `Group` column (`A`, `B`, …), deduplicating participant names per group and laying them into consecutive `group_size` slices of `Draw.slots` matching `draws.group_members()`.
- **Preview:** `POST /api/v1/categories/{category_id}/draw/import/preview/` (`multipart/form-data`, `file: <.xlsx>`)
  - **Response (`200 OK`):**
    ```json
    {
      "category_id": "...",
      "kind": "KNOCKOUT",
      "is_locked": false,
      "has_started_matches": false,
      "places": 8,
      "pairings": [
        {"match_number": 1, "group": "", "side_a": "Aarav", "side_a_registration_id": "...", "side_b": "BYE", "side_b_registration_id": null}
      ],
      "errors": [{"row": 4, "code": "unknown_entry", "value": "Typo Name"}],
      "warnings": [{"row": 0, "code": "unplaced_registered_entries", "names": ["Extra Player"]}],
      "can_commit": false
    }
    ```
- **Commit:** `POST /api/v1/categories/{category_id}/draw/import/commit/` (`multipart/form-data`, `file: <.xlsx>`, optional `lock_draw: bool = false`)
  - Re-validates atomically inside `@transaction.atomic`.
  - Rejects with `409 draw_locked` if `Draw.state == LOCKED` or any match has `status in (IN_PROGRESS, COMPLETED, WALKOVER)`.
  - Rejects with `400 invalid_bracket_sheet` if any blocking validation error exists.
  - Writes `Draw.slots` (and `fills` log entry `{"how": "excel_import", ...}`), optionally locks draw if `lock_draw=true`, records `HistoryEntry("draw.imported")`, and returns the updated Draw payload.

---

## 4. Parallel Dynamic Schedule Contracts

### 4.1 Read Live Dynamic Schedule (Public & Staff)
- **Endpoint:** `GET /api/v1/festivals/{slug}/schedule/` (`AllowAny` for published festivals; zero PII)
- **Query Params:** `day` (optional int, default all days)
- **Response (`200 OK`):**
  ```json
  {
    "festival": {"id": "...", "slug": "...", "title": "...", "title_hi": "...", "status": "LIVE"},
    "server_now": "2027-01-02T04:15:00Z",
    "active_break": null,
    "breaks": [
      {
        "id": "...",
        "day_number": 1,
        "title": "Lunch Break",
        "title_hi": "भोजन अवकाश",
        "planned_duration_minutes": 60,
        "state": "PLANNED",
        "actual_started_at": null,
        "actual_resumed_at": null,
        "version": 1
      }
    ],
    "tracks": [
      {
        "id": "...",
        "activity_module_id": "...",
        "activity_live_status": "LIVE",
        "title": "Track 1",
        "title_hi": "...",
        "day_number": 1,
        "default_item_minutes": 15,
        "state": "RUNNING",
        "anchor_started_at": "2027-01-02T04:10:00Z",
        "active_offset_minutes": 0,
        "version": 2,
        "blocks": [
          {
            "id": "...",
            "order_index": 0,
            "title": "Match 1: Player A vs Player B",
            "title_hi": "...",
            "duration_minutes": 15,
            "state": "IN_PROGRESS",
            "projected_start_at": "2027-01-02T04:10:00Z",
            "projected_end_at": "2027-01-02T04:25:00Z",
            "after_break_id": null,
            "version": 1
          }
        ]
      }
    ]
  }
  ```

### 4.2 Staff Schedule Management & Live Controls
All gated to `can_manage_festival(profile, festival.id)`:
- `POST /api/v1/festivals/{slug}/schedule/bootstrap/` — Auto-creates 1 parallel `ScheduleTrack` per `ActivityModule` (that doesn't have one yet for `day_number`) and populates queued `ScheduleBlock`s from its matches/categories + optional default `Lunch Break` (60 min). Idempotent.
- `POST /api/v1/festivals/{slug}/schedule/tracks/` — Create extra named court/station track under an activity (Q2: A) or custom track.
- `PATCH / DELETE /api/v1/schedule/tracks/{track_id}/` — Edit title, `default_item_minutes`, `day_number`, `display_order`, or delete.
- `POST /api/v1/schedule/tracks/{track_id}/blocks/` & `PATCH / DELETE /api/v1/schedule/blocks/{block_id}/` — Add/edit/reorder/complete blocks (completing sets `actual_ended_at`, auto-recalculating downstream blocks).
- `POST /api/v1/festivals/{slug}/schedule/breaks/` & `PATCH / DELETE /api/v1/schedule/breaks/{break_id}/` — Create/edit shared breaks (Lunch, Tea, etc.).
- **Dynamic Live Triggers:**
  - `POST /api/v1/festivals/{slug}/schedule/action/`
    - `{"action": "start_event", "day_number": 1, "at": "<optional iso>"}` — Anchors all `NOT_STARTED` tracks on `day_number` to live clock `at` (default `now`), sets `state = RUNNING`.
    - `{"action": "start_track", "track_id": "...", "at": "<optional iso>"}` — Starts one track dynamically.
    - `{"action": "start_break", "break_id": "...", "at": "<optional iso>"}` — Sets break `ACTIVE`, pauses running tracks on that day (`PAUSED_BREAK`).
    - `{"action": "resume_break", "break_id": "...", "at": "<optional iso>"}` — Sets break `RESUMED` with `actual_resumed_at`, resumes paused tracks so all post-break queued blocks recalculate from `actual_resumed_at`.
    - `{"action": "shift_track", "track_id": "...", "delta_minutes": 10}` — Shifts remaining queued blocks on one track.

---

## 5. "Mark Live" Operational Switch Contract (Q3: A)

### 5.1 `POST /api/v1/modules/{module_id}/live-status/`
- **Auth:** `IsAuthenticatedMember` + `can_manage_festival(profile, module.festival_id)`
- **Request:**
  ```json
  {"live_status": "UPCOMING" | "LIVE" | "COMPLETED", "base_version": 2}
  ```
- **Response (`200 OK`):** Updated module payload (`id`, `live_status`, `live_started_at`, `live_ended_at`, `version`) + records `HistoryEntry("module.live_status_changed")`.
- If `live_status == "LIVE"` and `festival.status == "REGISTRATION_CLOSED"`, automatically promotes `festival.status = "LIVE"`.

### 5.2 Non-Live Edit Guard (Q3: A)
- Existing score/lineup/judging mutation endpoints (`PATCH /matches/{id}/`, `POST /matches/{id}/scoring/`, `PATCH /matches/{id}/lineup/`, `PATCH /performances/{id}/`, `PUT /performances/{id}/scores/`, `POST /categories/{id}/lineup/populate/`) check `module.live_status`:
  - **Casual exemption:** If `module.festival.is_casual_bucket` is `True`, the guard ALWAYS allows the edit.
  - If `live_status != "LIVE"`:
    - For `SCORER` / `JUDGE` / `TEAM_MANAGER`: return HTTP `409` `{"code": "activity_not_live", "live_status": module.live_status}`.
    - For `ADMIN` / scoped `ORGANIZER`: require `"override_not_live": true` in payload (else return HTTP `409` `{"code": "activity_not_live_confirm_override", "live_status": module.live_status}` so the UI shows a confirmation dialog before saving).

---

## 6. Offline Sync Contracts (`POST /api/v1/sync/push` & `GET /api/v1/sync/pull`)

- New `EntitySyncHandler` registrations in `apps/api/sync_engine/handlers.py`:
  - `ActivityModule` (`live_status`, `live_started_at`, `live_ended_at`)
  - `Festival` (`status`, `public_intake_open`, `max_sports_per_person`, `max_cultural_per_person`)
  - `ScheduleTrack`, `ScheduleBlock`, `ScheduleBreak`
- Existing scoring handlers (`MatchSyncHandler`, `PerformanceEntrySyncHandler`, `JudgeScoreSyncHandler`, plus `MatchLineup` sync if applicable) enforce `assert_activity_editable()` on non-casual festivals:
  - Scorer/Judge push while `live_status != "LIVE"` → `SyncMutationLog.Status.REJECTED_FORBIDDEN` with `error_code = "activity_not_live"`.
  - Organizer/Admin push honors optional `override_not_live: true` in payload (else `REJECTED_FORBIDDEN` with `error_code = "activity_not_live_confirm_override"`).
- `build_pull_delta()` includes `schedule_tracks`, `schedule_blocks`, and `schedule_breaks` scoped strictly to `festival__is_published=True` OR festivals where `can_manage_festival(actor, festival_id)` is true (zero PII, zero draft schedule leaks).

---

## 7. Next.js UI Route & Component Contracts

| Route / Component | Purpose |
| ----------------- | ------- |
| `/events/[slug]/register` | Collapsible activity accordion cards with arrow + selected badge + *"No groups open yet"* note + live cap counter (`Sports: X/2 · Cultural: Y/1`) disabling excess buckets |
| `/events/[slug]/schedule` | Revived public parallel dynamic timetable (stacked cards on `375 px`, parallel columns on `≥ 1024 px`), live **Lunch Break** banner, **Live Now** badges, projected start/end times |
| `/events/[slug]/tv` | Revived clean venue display showing `LIVE` activities, active scores/lineups, parallel "Up Next" queue, and Lunch Break banner (auto-refreshing, zero PII) |
| `/work/events/[slug]` (`EventManager`) | Top **Lifecycle Bar** (Draft → Registration Open → Registration Closed → Live → Finished) with single **Open / Close Registration** button; **Mark Live / End Live** toggle per game; **Export Registrations (Excel)** in Lists; **Export / Import Bracket (Excel)** in Draws & Results; new **Schedule & Live** tab |
| `/work/events/[slug]` (`EntrySettings`) | Event cap inputs (`Max sports per person`, `Max cultural events per person`) + collapsible **Advanced entry settings** hiding legacy `who_can_join` / date windows |
| Score / Lineup / Judge pages | Respect `activity_not_live`: show clear *"Waiting for organizer to mark Live"* lock screen for Scorers/Judges, and confirm-override prompt for Organizers/Admins |
