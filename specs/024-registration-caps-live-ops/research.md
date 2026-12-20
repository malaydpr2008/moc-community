# Phase 0 Research: Registration Caps, Excel Round-Trip, and Parallel Live Operations

**Feature**: `024-registration-caps-live-ops`  
**Date**: 2026-12-21  
**Spec**: [spec.md](spec.md)

## R1. Sport vs. Cultural Classification & Per-Person Cap Semantics (Q1: A)

- **Decision:** Centralize activity classification in one pure domain helper `is_cultural_module(module)` (backend `apps/api/events/services/caps.py` and mirrored frontend `isCulturalModule(mod)` in `apps/web/src/lib/events/intake.ts`):
  - **Cultural / Stage Event:** `module.kind in ("CULTURAL", "OTHER")` OR `module.template_type in ("JUDGE_RUBRIC", "PARTICIPATION")`.
  - **Sport / Game:** all remaining modules (`kind == "GAME"` and sports score templates).
  - Cap counts **distinct `ActivityModule` IDs** per bucket (per **Q1: A**): selecting both Men's Singles and Men's Doubles under the same sport counts as **1** distinct sport (`max_sports_per_person`, default `2`), and selecting any group under a cultural module counts as **1** distinct cultural event (`max_cultural_per_person`, default `1`). Setting either field to `null` removes that cap for the event.
- **Rationale:** Matches the existing grouping logic already used in `FestivalHubClient.tsx`, requires zero hardcoded game/event names (Constitution III), and directly implements owner choice Q1: A.
- **Alternatives considered:** Counting raw `EventCategory` registrations instead of distinct `ActivityModule`s (rejected per Q1: A because Singles + Doubles in the same sport is standard in community events); adding a separate `cap_bucket` column on `ActivityModule` (unnecessary duplication since `kind` + `template_type` already encode the split).

## R2. Anti-Bypass Cap Enforcement Without Privacy Leaks

- **Decision:** Enforce participation caps in three layers:
  1. **Public form UI (instant feedback):** Live counter (`Sports: X / 2 · Cultural: Y / 1`) disables unselected modules whose bucket is full while keeping already-selected modules (and sibling categories inside an already-selected sport) selectable.
  2. **Public submission backend (`evaluate_intake()`):**
     - **Single-form violation** (bypassed UI or API call sending >2 distinct sports or >1 distinct cultural event in one request): reject immediately with `400 entry_limit_exceeded` (safe — leaks nothing about other users).
     - **Cross-submission violation** (matched existing `MemberProfile` or pending `WAITING` `RegistrationRequest` for the same festival already occupies sports/cultural modules so combined distinct modules exceed the cap): **never** auto-add (`AUTO_ADDED`), **never** reveal existing entries to the anonymous caller, and route to `WAITING` with structured warning `{"code": "entry_limit_exceeded", "bucket": "sports"|"cultural", "current": ..., "limit": ...}`.
  3. **Staff review (`approve_request`, `merge_request`, `apply_correction`), manual entry, and bulk Excel import:** Compute combined active distinct modules for the target member; return `409 entry_limit_exceeded` unless the organizer passes `override_cap: true` (recorded in `HistoryEntry`). Bulk import preview surfaces a non-blocking `entry_limit_exceeded` row warning.
- **Rationale:** Guarantees a person cannot bypass the 2-sport + 1-cultural cap by submitting twice, while strictly preventing anonymous phone/name probing oracles (Constitution II / Spec 023 Q2: A).
- **Alternatives considered:** Hard-blocking repeat public submissions with HTTP 400 and listing their existing sports (rejected — would leak whether a person is already registered and which sports they entered).

## R3. Unified "Registration Open / Close Registration" Lifecycle Control

- **Decision:** Add `REGISTRATION_CLOSED` to `Festival.Status` (`DRAFT`, `OPEN_FOR_REGISTRATION`, `REGISTRATION_CLOSED`, `LIVE`, `COMPLETED`, `ARCHIVED`) and introduce a dedicated atomic endpoint `POST /api/v1/festivals/{slug}/registration-state/` (`action: "open" | "close"`) plus offline sync support via `FestivalSyncHandler`:
  - **`open`**: Sets `public_intake_open = True`, `is_published = True` (if still draft and confirmed, or warns if unpublished), and transitions `status` from `DRAFT` / `REGISTRATION_CLOSED` → `OPEN_FOR_REGISTRATION`.
  - **`close`**: Sets `public_intake_open = False` and transitions `status` → `REGISTRATION_CLOSED` (returning counts of pending `WAITING` requests and `unpaired_doubles` for confirmation UX).
  - Keep legacy `who_can_join` and `entries_open_at` / `entries_close_at` inside a collapsed **Advanced entry settings** disclosure in `EntrySettings` so organizers see one unmistakable primary control without breaking existing member-self-join events.
- **Rationale:** Eliminates confusion across 4 separate switches while keeping full backwards compatibility with Specs 011, 022, and 023.
- **Alternatives considered:** Removing `who_can_join` and `entries_open_at` columns from the DB (rejected — breaks existing events/tests and removes useful optional scheduling windows).

## R4. Excel Export & Import Design (Registrations + Brackets)

- **Decision:** Reuse the existing `openpyxl` dependency (`apps/api/accounts/services/member_import.py`) and add a dedicated `apps/api/events/services/excel_io.py` service:
  - **Registrations Export (`GET /api/v1/festivals/{slug}/exports/registrations.xlsx?mode=public|staff&category_id=...`):**
    - `mode=public`: columns `Activity`, `Group`, `Display Name`, `Village / Unit`, `Entry Type`, `Partner / Team`, `Status` (`Looking for a partner` when `needs_partner=True`). Zero PII (`phone`, `email`, `address`, `date_of_birth`, `approx_age`, `father_or_spouse_name`, `district` strictly absent).
    - `mode=staff` (requires `can_manage_festival` or `member_is_member_staff`): includes `Father's/Husband's Name`, `District`, `Gender`, `DOB`, `Approx Age`, `Phone`, `Email`, `Requested Partner`.
  - **Brackets Export (`GET /api/v1/categories/{category_id}/draw/export.xlsx` and `GET /api/v1/festivals/{slug}/exports/brackets.xlsx`):**
    - Multi-sheet workbook (one sheet per category, sanitized Excel sheet title ≤ 31 chars) or single-category sheet with columns: `Round`, `Round #`, `Match #`, `Stage`, `Group`, `Side A`, `Side B`, `Status`, `Winner`, `Score Summary`. Zero private member contact fields.
  - **Brackets Import (`POST /api/v1/categories/{category_id}/draw/import/preview/` & `.../commit/`):**
    - Parses Round 1 (for `KNOCKOUT`) or group/fixture rows (for `LEAGUE` / `GROUPS_KNOCKOUT` / `MANUAL`), matching `Side A` / `Side B` names against active `EventRegistration.display_name` (via shared NFC/lowercase/whitespace `_key()` normalizer) and `"BYE"`.
    - Validates: every named entry exists in the category's active registrations (not `needs_partner=True`), no duplicate placement in Round 1, valid power-of-2 slot count for Knockout (or auto-pads BYEs with preview notice), and blocks commit (`409 draw_locked`) if `draw.state == LOCKED` or any match has started/completed.
- **Rationale:** `openpyxl` is already installed, battle-tested in Spec 021/023, handles Devanagari/UTF-8 cleanly, and works with Excel, LibreOffice, and Google Sheets with zero new dependencies (Constitution VI).
- **Alternatives considered:** CSV-only bracket import/export (rejected — user explicitly requested Excel `.xlsx` and multi-sheet event bracket workbooks require `.xlsx`).

## R5. Parallel Duration-Based Dynamic Event-Day Scheduler (Q2: A)

- **Decision:** Model the dynamic event-day timetable with three small, versioned, offline-syncable models in `apps/api/events/models.py`:
  1. **`ScheduleTrack`**: One parallel court/table/stage lane for a festival (auto-created 1-to-1 per `ActivityModule` on demand via a **"Generate Parallel Tracks"** action, plus organizer ability to add extra named stations like `Court 2` under the same `ActivityModule` per **Q2: A**). Holds `title`/`title_hi`, `activity_module` FK (nullable for custom tracks), `day_number` (default `1`, supports multi-day events), `default_item_minutes` (default `15`), `state` (`NOT_STARTED`, `RUNNING`, `PAUSED_BREAK`, `COMPLETED`), `anchor_started_at`, `active_offset_minutes` (manual shift), `display_order`, `version`, `field_updated_at`.
  2. **`ScheduleBlock`**: Ordered item inside a `ScheduleTrack` referencing either a `Match`, a `EventCategory` (e.g., an entire round or cultural block), a `PerformanceEntry`, or a custom label (`title`/`title_hi`). Holds `order_index`, `duration_minutes`, `state` (`QUEUED`, `IN_PROGRESS`, `COMPLETED`, `SKIPPED`), `actual_started_at`, `actual_ended_at`, `version`, `field_updated_at`.
  3. **`ScheduleBreak`**: Shared event-wide break (e.g., **Lunch Break**) on a `festival` + `day_number` with `title`/`title_hi`, `planned_duration_minutes` (default `60`), `insert_after_minutes` (optional planned offset) or `state` (`PLANNED`, `ACTIVE`, `RESUMED`), `actual_started_at`, `actual_resumed_at`, `version`, `field_updated_at`.
- **Dynamic Projection Algorithm (Pure deterministic function — runs identically on backend & client/offline!):**
  - Given a `ScheduleTrack`, its ordered `ScheduleBlock`s, and the festival's `ScheduleBreak`s for that `day_number`:
    - Determine cursor `t`:
      - If track is `RUNNING` or `PAUSED_BREAK`: walk completed blocks (using `actual_ended_at` if recorded, else `t + duration`), then for the current/next unstarted block anchor `t = max(cursor, actual_started_at or anchor_started_at + active_offset_minutes)`.
      - If an active `ScheduleBreak` (Lunch) is `ACTIVE`: mark track status as paused for break; project post-lunch unstarted blocks starting from `max(now, break.actual_started_at + planned_duration_minutes)`.
      - Once `ScheduleBreak` is `RESUMED` at `actual_resumed_at`: anchor all remaining unstarted blocks from `max(cursor, break.actual_resumed_at)`.
      - When a block finishes early or late (`actual_ended_at` recorded), the cursor advances to `actual_ended_at`, automatically pulling forward or pushing back all remaining queued items on that track without touching other independent parallel tracks!
    - Before `Start Event` is tapped (`NOT_STARTED`), project relative offsets (`+0m`, `+15m`, `+30m`) or tentative times if a target start time is entered.
- **Rationale:** Pure cursor-based projection means **zero** batch DB writes to 100 matches when lunch shifts by 17 minutes — updating one timestamp (`actual_resumed_at` or `anchor_started_at` or `active_offset_minutes`) instantaneously updates every projected time across backend, web, and offline Dexie cache!
- **Alternatives considered:** Rewriting `Match.scheduled_at` on every shift/pause (rejected — creates huge sync conflict storms offline and breaks when tracks diverge).

## R6. "Mark Live" Operational Switch & Edit Guards (Q3: A)

- **Decision:** Add `live_status` (`UPCOMING` | `LIVE` | `COMPLETED`, default `UPCOMING`), `live_started_at`, `live_ended_at`, and `live_updated_by` directly onto `ActivityModule` (which already carries `version` and `field_updated_at` for offline sync!).
  - **Public exposure:** Update `FestivalLiveFeedView`, `FestivalHubClient`, revived `/events/[slug]/schedule`, and revived `/events/[slug]/tv` so **Live Now** showcases activities with `live_status == "LIVE"` (alongside any active cricket scorecard or live schedule blocks).
  - **Active editing guard (Q3: A):**
    - Add a clean reusable guard `check_activity_editable(profile, module, *, override_not_live: bool = False)` checked in match creation/scoring (`CategoryMatchCreateView`, `MatchDetailUpdateView`, `MatchScoringView`, `MatchScorecardView`, `MatchSyncHandler`), cultural lineup/performance creation & updates (`CategoryPerformanceListCreateView`, `PerformanceDetailUpdateDeleteView`, `CategoryPopulateLineupView`, `PerformanceJudgeScoreUpsertView`, `PerformanceEntrySyncHandler`, `JudgeScoreSyncHandler`):
      - If `module.live_status == "LIVE"`: allowed for authorized Scorers, Judges, Organizers, and Admins.
      - If `module.live_status != "LIVE"` (`UPCOMING` or `COMPLETED`):
        - **Scorer / Judge / Team Manager:** HTTP `409 activity_not_live` (with plain message: *"Waiting for organizer to mark this activity Live"* or *"This activity has ended"*).
        - **Organizer (scoped) / Admin:** Allowed when `override_not_live=True` is sent (UI shows a one-tap confirm dialog: *"This activity is not Live. Save correction anyway?"*), logged in `HistoryEntry`.
    - **Winner publication / quick podium exemption (T072):** `CategoryPublishWinnersView` and `CategoryPodiumView` remain open to Organizers/Admins without requiring `override_not_live`, because winners are routinely published after an activity is marked `COMPLETED`. The unused `override_not_live` field on `PublishWinnerRankItemSerializer` was removed.
  - **Casual-match exemption & test-fixture compatibility:** Casual bucket festivals (`festival.is_casual_bucket == True`) ALWAYS bypass `assert_activity_editable()` so standalone casual scoring is never blocked. Existing non-casual scoring test fixtures in `apps/api/events/tests/` will be updated to mark their test activity `LIVE` (or pass `override_not_live=True`) so `just ci` stays 100% green.
  - **Backwards-compatible migration default:** Existing festivals whose `status == "LIVE"` have their modules initialized to `LIVE` in migration `0023` so no active live event gets locked on deploy; draft/open modules default to `UPCOMING`.
- **Rationale:** Gives a single, crystal-clear operational switch per activity without adding unnecessary extra tables, directly honors Q3: A, and protects volunteer scorers/judges from premature or post-completion edits.
- **Alternatives considered:** Per-category live status only (too tedious when an organizer wants to mark "Badminton" LIVE across its groups in one tap; per-module matches the user's exact words "mark games or events live").

## R7. Reviving `/schedule` and `/tv` + Workspace Consolidation

- **Decision:**
  - Replace the Spec 022 dead redirects at `apps/web/src/app/[locale]/events/[slug]/schedule/page.tsx` and `apps/web/src/app/[locale]/events/[slug]/tv/page.tsx` with clean, lightweight live views powered by `GET /api/v1/festivals/{slug}/schedule/` (parallel dynamic timetable + Lunch Break banner + LIVE activity spotlight, zero PII).
  - Audit existing `/work/*` pages (confirmed from codebase inspection):
    - `/work/festivals` is already a redirect to `/work/events`.
    - `/work/people` is Staff Roles management (keep, label clearly as **Staff Roles** under Settings/People).
    - `/work/brackets` is the reusable **Bracket Templates** library (keep under Library/Settings).
    - `/work/events/[slug]` (`EventManager`) gains a clean top **Lifecycle Bar** (**Draft → Registration Open → Registration Closed → Live Event → Finished**) with the primary **Open / Close Registration** button, plus a dedicated **Schedule & Live** tab (5–6 clean tabs: `Details`, `Lists`, `Requests`, `Draws & Results`, `Schedule & Live`, `Winners`) and **Excel Export/Import** actions right inside `Lists` and `Draws & Results`.
    - Keep non-tournament extras (`/stats`, `/work/teams`) out of the primary Event Workspace flow.
- **Rationale:** Avoids breaking working features (`Roles`, `Bracket Templates`) while delivering the exact streamlined tournament organizer experience.

## R8. Offline-First Sync Extension (Dexie `version(6)`)

- **Decision:**
  - Bump `CommunityLocalDB` in `apps/web/src/lib/offline/db.ts` from `version(5)` to `version(6)`, adding tables `schedule_tracks`, `schedule_blocks`, `schedule_breaks`, plus new fields (`max_sports_per_person`, `max_cultural_per_person` on `LocalFestivalRecord`; `live_status`, `live_started_at`, `live_ended_at` on `LocalModuleRecord`).
  - Register sync handlers in `apps/api/events/services/sync_handlers.py` and `apps/api/sync_engine/handlers.py` for:
    - `ActivityModule` (`live_status` toggle)
    - `Festival` (`registration_state` open/close + cap settings)
    - `ScheduleTrack`, `ScheduleBlock`, `ScheduleBreak` (start, lunch, resume, shift, reorder, duration edits)
  - Pull `schedule_tracks`, `schedule_blocks`, `schedule_breaks` in `build_pull_delta()` (public/non-PII timetable data — zero private fields!).
- **Rationale:** Honors Constitution I so organizers on courts/grounds with flaky Wi-Fi can tap **Start Event**, **Start Lunch**, **Resume**, **Mark Live**, or **Close Registration** with zero data loss and full conflict auditing.

## R9. Code Modularization Note

- **Decision:** Keep new backend services split cleanly into focused modules (`apps/api/events/services/caps.py`, `apps/api/events/services/excel_io.py`, `apps/api/events/services/schedule.py`) and new frontend views into focused components (`event-lifecycle-bar.tsx`, `schedule-live-tab.tsx`, `bracket-excel-dialog.tsx`) rather than growing `intake.py` or `event-manager.tsx` further.
- **Rationale:** Prevents monolithic bloat while keeping every slice independently testable.
