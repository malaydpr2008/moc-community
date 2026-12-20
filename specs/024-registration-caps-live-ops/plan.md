# Implementation Plan: Registration Caps, Excel Round-Trip, and Parallel Live Operations

**Branch**: `024-registration-caps-live-ops` | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/024-registration-caps-live-ops/spec.md`

## Summary

Upgrade `moc-community` from pre-registration intake into a cohesive, streamlined end-to-end tournament operations flow delivered in two clean vertical waves:
1. **Wave 1 (Immediate — Pre-Registration & Excel Lists):**
   - Make `/events/[slug]/register` compact with **collapsible accordion activity cards** (expand arrow, group count, selected badge, and *"No groups open yet"* state for empty activities).
   - Enforce configurable per-person participation caps defaulting to **2 distinct sports + 1 distinct cultural event** (Q1: A — multiple groups inside the same sport count as 1 sport), enforced in the public UI, single-form backend validation, repeat-submission anti-bypass routing (`WAITING` + `entry_limit_exceeded`, zero privacy leak), staff review override, and bulk Excel import preview.
   - Replace scattered registration toggles with a prominent **Event Lifecycle Bar** and single **Open Registration / Close Registration** button (`Festival.Status.REGISTRATION_CLOSED`), guiding directly into Bracket Creation.
   - Add **Excel Export for Registrations** (`.xlsx`, strictly separated `public` vs `staff` modes).
2. **Wave 2 (Post-Registration — Brackets Excel Round-Trip, Parallel Dynamic Schedule & Mark Live):**
   - Add **Excel Export, Template Download, and Validated Import for Brackets/Draws** (single category or whole-event multi-sheet `.xlsx`, validating participant/team names, BYEs, duplicates, and locked-bracket safety).
   - Build a **Parallel Duration-Based Dynamic Event-Day Scheduler** (`ScheduleTrack`, `ScheduleBlock`, `ScheduleBreak` — 1 track per activity by default plus optional extra courts/stations per Q2: A) with shared **Lunch Break**, live **Start Event / Start Track / Start Lunch / Resume / Shift** buttons, pure deterministic projection, and revived public `/events/[slug]/schedule` and `/events/[slug]/tv` displays.
   - Add a **Mark Live / End Live** operational switch on `ActivityModule` (`UPCOMING | LIVE | COMPLETED`) controlling public/TV spotlighting and active event-day editing (Q3: A — locks Scorers/Judges when non-live; allows Organizer/Admin explicit override).
   - Extend offline-first sync (`ActivityModule`, `Festival`, `ScheduleTrack`, `ScheduleBlock`, `ScheduleBreak` + Dexie `version(6)`) and consolidate overlapping workspace settings.

## Technical Context

**Language/Version**: Python 3.12 (`apps/api`, managed with `uv`), TypeScript 5 / Node 22 (`apps/web`, Next.js 15 App Router, Tailwind CSS, `next-intl`)

**Primary Dependencies**: Django + DRF + `drf-spectacular` + `openpyxl` (backend); Next.js + `Dexie.js` + `lucide-react` + `@moc-community/api-client` (frontend)

**Storage**: PostgreSQL 17 (`community_db` in dev/prod; SQLite in-memory in `test.py`), Redis (`CACHES["default"]`), IndexedDB via `Dexie.js` (`CommunityLocalDB` bumped from `version(5)` to `version(6)`)

**Testing**: `pytest` (`apps/api`), Node test runner (`pnpm --filter web test` covering `src/lib/*.test.ts` and `src/lib/events/*.test.ts`), `just api-schema`, `just ci`

**Target Platform**: Linux Docker stack (Caddy + Gunicorn + Next.js), Desktop Web (`≥ 1024 px`), Installable Mobile PWA (`< 768 px`, `375 px` baseline), Venue TV Display

**Performance Goals**: Instant client-side accordion/cap interaction and live schedule projection (`< 10 ms` recalculation); single-query/O(1) backend cap checks; Excel export/import completes in `< 3 s` for up to 2,000 rows or 20 category brackets

**Constraints**: Offline-first event-day operations (Constitution I); zero private field leaks in public-safe exports, brackets, schedule, TV, or cap errors (Constitution II); zero hardcoded sport/cultural/samaj names (Constitution III); ≥ 48 px touch targets, ≥ 16 px body text, full EN/HI parity (Constitution V); zero new containers or third-party services (Constitution VI)

**Scale/Scope**: 1–3 organizers + courtside scorers/judges managing 5–20 parallel activities, 20–60 groups, and 100–2,000 participants across 1–3 event days

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Pre-Design | Post-Design | Notes |
| --------- | ---------- | ----------- | ----- |
| I. Offline-First & Conflict-Audited Sync | **PASS** | **PASS** | `ScheduleTrack`, `ScheduleBlock`, `ScheduleBreak` use client-generatable UUIDv4 PKs, monotonic `version`, and `field_updated_at`. `ActivityModule` and `Festival` already carry `version` + `field_updated_at`. Toggling Registration Open/Closed, toggling **Mark Live**, and triggering dynamic schedule actions push via `sync_outbox` with conflict detection and Dexie `version(6)` caching. |
| II. Privacy by Default & Scoped RBAC | **PASS** | **PASS** | Public-safe registration exports, all bracket exports, public `/schedule`, and `/tv` strictly omit `phone`, `email`, `address`, `date_of_birth`, `approx_age`, `father_or_spouse_name`, and `district` (showing only display name, avatar, pair/team name, and approved `village_unit`). Staff registration export is gated to `can_manage_festival` / `member_is_member_staff`. Cross-submission cap anti-bypass silently routes to `WAITING` instead of leaking existing entries to anonymous users. |
| III. Template-Driven Extensibility | **PASS** | **PASS** | Sport vs. Cultural classification is computed strictly from `ActivityModule.kind` and `template_type` via `is_cultural_module()`; parallel tracks and breaks carry site-managed EN/HI titles. Zero hardcoded game, event, group, or samaj names (`scripts/check-fixed-names.sh` enforced). |
| IV. Dual-Experience Responsive Web + PWA | **PASS** | **PASS** | Collapsible cards & stacked track cards at `375 px`; parallel multi-column schedule, wide draw editor, and full TV board at `≥ 1024 px`. |
| V. Inclusive Participation & Bilingual Parity | **PASS** | **PASS** | Plain-language EN/HI strings across all new controls, modals, exports, and schedule views; ≥ 48 px touch targets; ≥ 16 px body text; explicit confirmation before closing registration, overriding caps, or overriding non-live locks. |
| VI. Isolated Coexistence & Typed API Contracts | **PASS** | **PASS** | All new JSON endpoints documented via `drf-spectacular` and generated into `packages/api-client`; binary `.xlsx` endpoints reuse existing `openpyxl` dependency; zero new services or auth changes. |

## Project Structure

### Documentation (this feature)

```text
specs/024-registration-caps-live-ops/
├── spec.md                     # Feature specification (clarified Q1: A, Q2: A, Q3: A)
├── plan.md                     # This file
├── research.md                 # Phase 0 architectural & product decisions (R1–R9)
├── data-model.md               # Phase 1 schema, transitions, privacy matrix, Dexie v6
├── quickstart.md               # Phase 1 end-to-end validation scenarios
├── contracts/
│   └── api-and-ui.md           # Phase 1 REST API, Excel workbook, Sync & UI contracts
├── checklists/
│   └── requirements.md         # Spec quality checklist (16/16 passed)
└── tasks.md                    # Generated next by /speckit-tasks
```

### Source Code (repository root)

```text
apps/api/
├── config/settings/base.py                           # Add OpenAPI enum overrides (ActivityLiveStatusEnum, ScheduleTrackStateEnum, ScheduleBlockStateEnum, ScheduleBreakStateEnum)
├── accounts/
│   └── services/member_import.py                     # Cap-aware registration import warning (entry_limit_exceeded)
├── events/
│   ├── models.py                                     # Festival (REGISTRATION_CLOSED, max_sports_per_person, max_cultural_per_person), ActivityModule (live_status/started/ended/updated_by), ScheduleTrack, ScheduleBlock, ScheduleBreak
│   ├── migrations/0023_caps_live_and_schedule.py     # Schema + safe data init for already-LIVE festivals
│   ├── admin.py                                      # Register ScheduleTrack, ScheduleBlock, ScheduleBreak
│   ├── services/
│   │   ├── caps.py                                   # NEW: is_cultural_module(), evaluate_entry_caps(), check_member_caps()
│   │   ├── excel_io.py                               # NEW: export_registrations_xlsx(), export_brackets_xlsx(), export_draw_template_xlsx(), preview_draw_import(), commit_draw_import()
│   │   ├── schedule.py                               # NEW: bootstrap_tracks(), project_schedule(), apply_schedule_action() (start/break/resume/shift)
│   │   ├── live_guard.py                             # NEW: check_activity_editable() (Q3: A) + set_module_live_status()
│   │   ├── intake.py                                 # Integrate caps.py in evaluate_intake(), approve/merge/apply_correction (override_cap)
│   │   └── sync_handlers.py                          # Add ActivityModule, Festival, ScheduleTrack, ScheduleBlock, ScheduleBreak sync handlers
│   ├── serializers.py                                # Expose caps on Festival serializers, live_status on ActivityModule serializers
│   ├── serializers_intake.py                         # Expose caps & is_cultural on IntakeOptions; override_cap on review actions
│   ├── serializers_ops.py                            # NEW: RegistrationState, LiveStatus, BracketImportPreview, Schedule response/mutation serializers
│   ├── views.py                                      # Enforce caps on self-join/manual/pair/bulk entry; apply live_guard on match/performance/judge/lineup mutations; expose schedule in FestivalSectionsView & live_modules in FestivalLiveFeedView
│   ├── views_ops.py                                  # NEW: RegistrationStateView, ExportRegistrationsView, ExportBracketsView, DrawTemplate/ImportViews, ModuleLiveStatusView, Schedule views
│   ├── urls.py                                       # Wire new endpoints
│   └── tests/
│       ├── test_caps_and_lifecycle.py                # NEW: Wave 1 tests (caps, anti-bypass, Q1:A, open/close lifecycle, reg Excel export privacy/RBAC)
│       ├── test_bracket_excel.py                     # NEW: Wave 2 tests (bracket export/template/preview/commit, Hindi/BYE, locked 409, zero PII)
│       └── test_schedule_and_live.py                 # NEW: Wave 2 tests (parallel tracks, Q2:A extra courts, dynamic start/lunch/resume/shift, Mark Live + Q3:A edit guard, offline sync)
└── sync_engine/
    ├── handlers.py                                   # Register new Spec 024 sync handlers
    ├── services.py                                   # Pull schedule_tracks, schedule_blocks, schedule_breaks (non-PII)
    └── serializers.py                                # Extend SyncPullResponseSerializer

apps/web/
├── messages/
│   ├── en.json                                       # Plain bilingual strings for collapsible picker, caps, lifecycle bar, Excel export/import, schedule & Mark Live
│   └── hi.json
└── src/
    ├── lib/
    │   ├── offline/db.ts                             # Bump Dexie to version(6) (+ schedule tables & new Festival/Module fields)
    │   ├── offline/sync-client.ts                    # Pull/push schedule, live_status, registration_state offline actions
    │   ├── events/intake.ts                          # Add isCulturalModule(), computeCapCounts() + unit tests in intake.test.ts
    │   ├── events/schedule.ts                        # NEW: Pure client-side parallel dynamic time projection (mirrors backend) + schedule.test.ts
    │   └── events/ops-api.ts                         # NEW: Typed API helpers for lifecycle, exports, bracket import, live toggle, schedule actions
    ├── components/domain/events/
    │   ├── event-lifecycle-bar.tsx                   # NEW: Draft → Reg Open → Reg Closed → Live → Finished bar + single Open/Close Registration button + close-confirm modal
    │   ├── bracket-excel-dialog.tsx                  # NEW: Export Bracket / Download Template / Upload & Preview Import modal
    │   ├── schedule-live-tab.tsx                     # NEW: Parallel tracks editor, extra court button, Lunch Break controls, dynamic Start/Pause/Resume/Shift, Mark Live switches
    │   ├── entry-settings.tsx                        # Add Max Sports / Max Cultural inputs + tuck legacy who_can_join & date windows into Advanced disclosure
    │   └── event-manager.tsx                         # Mount EventLifecycleBar, Registration Excel Export buttons, Bracket Excel actions, and Schedule & Live tab
    └── app/[locale]/
        ├── events/[slug]/
        │   ├── register/page.tsx                     # Collapsible accordion cards, "No groups open yet" note, live Sports/Cultural cap counter & disabling
        │   ├── schedule/page.tsx                     # REVIVED: Public parallel dynamic timetable + Lunch Break banner (zero PII)
        │   ├── tv/page.tsx                           # REVIVED: Clean venue display driven by LIVE activities + parallel Up Next + Lunch Break
        │   └── FestivalHubClient.tsx                 # Highlight LIVE activities + link to live Schedule when tracks exist
        └── work/
            ├── draw/[categoryId]/page.tsx            # Wire Export / Import Bracket Excel controls
            ├── score/[matchId]/page.tsx              # Handle 409 activity_not_live (lock for Scorers, confirm-override for Organizers)
            ├── scorecard/[matchId]/page.tsx          # Handle 409 activity_not_live
            ├── lineup/[matchId]/page.tsx             # Handle 409 activity_not_live (playing-XI match lineup; cultural lineup handled in EventManager)
            └── judge/[categoryId]/page.tsx           # Handle 409 activity_not_live
```

**Structure Decision**: Extends the existing `apps/api` + `apps/web` + `packages/api-client` monorepo cleanly while isolating new business logic into focused backend services (`caps.py`, `excel_io.py`, `schedule.py`, `live_guard.py`, `views_ops.py`, `serializers_ops.py`) and focused frontend components (`event-lifecycle-bar.tsx`, `bracket-excel-dialog.tsx`, `schedule-live-tab.tsx`) so existing large files (`intake.py`, `views.py`, `event-manager.tsx`) stay maintainable.

## Two-Wave Vertical Delivery Strategy

- **Wave 1 — Immediate Pre-Registration Improvements (Ship First While Registration Is Active):**
  1. Migration `0023_caps_live_and_schedule.py` (adds all schema fields cleanly in one migration so Wave 2 requires zero extra DB downtime).
  2. `caps.py` + intake cap validation & anti-bypass + `member_import.py` cap preview warnings.
  3. `POST /festivals/{slug}/registration-state/` + `EventLifecycleBar` (one-tap **Open / Close Registration** button + collapsed *Advanced settings*).
  4. Collapsible accordion activity cards + *"No groups open yet"* note + live `Sports / Cultural` cap counter on `/events/[slug]/register`.
  5. **Export Registrations (`.xlsx`)** in Public-Safe and Staff modes.
- **Wave 2 — Post-Registration Operations (Brackets Excel, Parallel Dynamic Schedule & Mark Live):**
  1. **Brackets Excel Export, Template Download & Validated Import** (`excel_io.py` + `bracket-excel-dialog.tsx` + `/work/draw/[categoryId]`).
  2. **Parallel Duration-Based Dynamic Scheduler** (`schedule.py` + `views_ops.py` + `schedule.ts` + `schedule-live-tab.tsx` + revived `/events/[slug]/schedule` & `/events/[slug]/tv`).
  3. **Mark Live Switch & Edit Lock Guard** (`live_guard.py` + Q3: A scorer/judge lock & organizer override across match/scorecard/lineup/judge views).
  4. Offline sync handlers + Dexie `version(6)` + Workspace streamlining + full `just ci` & `quickstart.md` verification.

## Complexity Tracking

> Zero Constitution violations — all 6 principles pass without exception.

| Design Choice | Why Needed | Simpler Alternative Rejected Because |
| ------------- | ---------- | ------------------------------------ |
| Pure cursor-based dynamic schedule projection (`ScheduleTrack` + `ScheduleBlock` + `ScheduleBreak`) | Starting an event late or shifting Lunch Break by 20 minutes must immediately update all parallel tracks with 1 write and zero offline sync conflict storms | Overwriting `Match.scheduled_at` across 50+ matches on every delay creates heavy write amplification and multi-device sync conflicts offline |
| Separate `views_ops.py`, `serializers_ops.py`, and focused services (`caps.py`, `excel_io.py`, `schedule.py`, `live_guard.py`) | Keeps Spec 024 modular and independently testable instead of appending 1,000+ lines to `views.py` and `intake.py` | Appending everything into `intake.py`/`views.py` degrades readability and slows future maintenance |
