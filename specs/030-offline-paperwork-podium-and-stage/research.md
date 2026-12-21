# Phase 0 Research: Offline-Ready Tournament Paperwork Kit, Mass-Start Direct Podium Scoring & Stage Calling Queue

**Feature**: `030-offline-paperwork-podium-and-stage`  
**Date**: 2026-12-21  
**Spec**: [spec.md](spec.md)

## R1. Unified Offline-Ready Print Paperwork Pack & Scoped RBAC (US1, Q1: A + Site Admin Unrestricted)

- **Decision**: Deliver a single **Print Paperwork Pack** hub at `/work/events/[slug]/paperwork` backed by a batched, zero-PII endpoint `GET /api/v1/festivals/<slug>/paperwork-pack/` and browser `@media print` / Save-as-PDF A4 layouts rendered with self-hosted Noto Sans / Noto Sans Devanagari fonts. Govern access via a dedicated helper `get_printable_module_ids(member, festival)`:
  - **Global Site Admin** (`is_global_admin`): unrestricted access across every festival and every module.
  - **Festival Organizer** (`can_manage_festival`) & **Global Member Manager** (`RoleAssignment.Role.MEMBER_MANAGER`): full festival paperwork pack (all modules and categories).
  - **Scoped Scorer** (`can_score_module`) & **Scoped Judge** (`can_judge_module`): permitted to print paperwork strictly for their assigned activities/modules.
  - **Anonymous / plain member**: `403 Forbidden` (fail-closed).
- **Rationale**:
  - Zero server-side PDF generator (WeasyPrint / Chromium / Playwright) respects the 1.4 GiB home server RAM ceiling (Constitution VI) while giving native Devanagari typography and instant A4 page breaks (`break-after: page`, `break-inside: avoid`) across all 6 templates (`SETS_POINTS`, `WIN_DRAW_LOSS`, `CRICKET_INNINGS`, `GENERIC_SCORE`, `JUDGE_RUBRIC`, and `DIRECT_PODIUM`).
  - Dedicated `PaperworkPack*Serializer` projections strictly select competition-safe fields (`display_name`, `display_name_hi`, `village_unit`, `village_unit_hi`, `seed_number`, `performance_title`, match/heat/slot metadata, rubric criteria) and never touch `phone`, `email`, `address`, `date_of_birth`, `approx_age`, `father_or_spouse_name`, staff notes, or payment records (Constitution II, FR-006).
  - Supporting `blank_count` (0–50) and `judge_copies` (1–10) solves both pre-draw court printing and multi-judge panels (`Judge 1..N` with automatic page breaks).
- **Alternatives Considered**:
  - *Server-side PDF generation via WeasyPrint / ReportLab*: Rejected because it bloats the Django container image, consumes high RAM on the 1.4 GiB home server, and struggles with complex Devanagari conjunct shaping compared to Chrome/Edge/Safari browser printing.
  - *Restricting Print Paperwork Pack strictly to Organizers*: Rejected per **Q1** clarification; scoped Scorers and Judges frequently need to print their own court scorecards or judge rubric sheets, while global Site Admins must have unrestricted access everywhere.

## R2. Mass-Start / Multi-Heat Direct Podium Scoring & Offline Sync (US2, Q2: A)

- **Decision**:
  1. Add `EventCategory.Format.DIRECT_PODIUM = "DIRECT_PODIUM"` (fits existing `max_length=16` on `EventCategory.format`) so organizers can configure any category for mass-start/floor-elimination games without requiring 1v1 brackets or judge rubrics.
  2. Reuse and extend the existing `CategoryPodium` model (introduced in Spec 022 FR-006, already integrated with `category_podium()`, `festival_winners()`, `all_winners()`, `latest_winners()`, and `member_medals()`) by adding `result_note` (optional finish time/remark), `recorded_by`, `version`, and `field_updated_at`, and relaxing rank-count validation to support **shared/tied ranks** at 1st, 2nd, or 3rd place and **optional 3rd place** when fewer than 3 finish (`Q2: A`).
  3. Add a new `DirectPodiumHeat` model storing optional numbered heats (`round_number`, `heat_number`, `label`, `is_final`, `status`, `participant_registration_ids`, `qualifier_registration_ids`, `notes`, `recorded_by`, `version`, `field_updated_at`) so scorers can optionally create balanced heats and advance qualifiers to a Final, OR jump straight to final podium assignment (`Q2: A`).
  4. Register two new `sync_engine` handlers (`DirectPodiumHeatSyncHandler` keyed by client-generated heat UUID, and `CategoryPodiumSyncHandler` keyed by `category_id` to update podium placements atomically under `EventCategory.version` + `field_updated_at["podium_places"]`), bump Dexie `CommunityLocalDB` to `version(7)` (`podium_heats`, `category_podiums`), and expand `CategoryPodiumView` / heat permissions from `can_manage_festival` to `can_score_module` (so scoped Scorers, Organizers, and Site Admins can all run mass-start events offline and online).
- **Rationale**:
  - Extending `CategoryPodium` instead of creating a parallel `DirectPodiumPlacement` table guarantees immediate, zero-duplication publication into `FestivalWinnersView`, `WinnersListView`, `MemberMedalsView`, and `StatsRankingsView`.
  - Keying `CategoryPodiumSyncHandler` by `category_id` ensures atomic validation (no duplicate registration holding two ranks) and produces a single human-readable `SyncConflict` if two scorers edit the same podium concurrently offline (Constitution I).
  - Storing `participant_registration_ids` and `qualifier_registration_ids` as ordered validated UUID arrays on `DirectPodiumHeat` mirrors `MatchLineup.players` (Spec 017) for clean LWW conflict auditing.
- **Alternatives Considered**:
  - *Modeling heats as synthetic `Match` rows with 10+ players*: Rejected because `Match` is strictly two-sided (`side_a_registration`, `side_b_registration`) and tightly coupled to knockout/standings logic.
  - *Creating a brand-new `DirectPodiumPlacement` table parallel to `CategoryPodium`*: Rejected because it would split winner calculation logic and risk divergence between Quick Podium and Direct Podium in medal tables.
  - *Requiring at least 1 heat before picking podium winners*: Rejected per **Q2: A**; single-floor games like Musical Chairs jump straight to 1st/2nd/3rd.

## R3. Locked Stage Calling Queue, Backstage Runner & Confirmed Performer Slots (US3, Q3: A)

- **Decision**:
  1. Reuse `PerformanceEntry` (already synced offline via `PerformanceEntrySyncHandler` and displayed by `CulturalLineupView`) and add `UP_NEXT = "UP_NEXT", "Up Next"` to `PerformanceEntry.Status` (preserving existing `SCHEDULED`, `PERFORMING`, `COMPLETED`, `ABSENT` values for 100% backwards compatibility with Slice 04 cultural judging and `mark_linked_blocks_completed`, while rendering plain-language EN/HI labels: Scheduled / Up Next / On Stage / Done / Absent).
  2. Add calling-queue schedule metadata directly to `EventCategory`: `calling_queue_locked`, `calling_queue_locked_at`, `calling_session_starts_at`, `calling_slot_duration_minutes`, `calling_stage_label`, and `calling_stage_label_hi`.
  3. Per **Q3: A**, publicly expose **Confirmed Slot # (`order_number`)**, **Session Start Time (`calling_session_starts_at`)**, stage label, and live **"Now On Stage" (`now_on_stage_slot`)** on public activity views, `MyEntriesView`, and `FestivalMySheetStatusView` (`MySheetStatusStrip`), while keeping `calling_slot_duration_minutes` strictly staff-only (used in organizer planning and printed **Stage Anchor & Backstage Calling Sheets** only — never rendered as auto-calculated per-slot public clock times).
  4. Extend `PerformanceEntrySyncHandler` and add a lightweight backstage status action (`POST /api/v1/performances/<entry_id>/stage-status/`) allowing **scoped Scorers (`can_score_module`)** in addition to Organizers/Site Admins to advance `status` (`SCHEDULED` / `UP_NEXT` / `PERFORMING` / `COMPLETED` / `ABSENT`) offline or online, while keeping structural queue ordering, locking, and session time configuration restricted to `can_manage_festival`.
- **Rationale**:
  - Reusing `PerformanceEntry` avoids duplicate performer tables across cultural judging, evening showcases, and literary events, and leverages existing `PerformanceEntrySyncHandler`, `FestivalOfflineBundleView`, and `localDb.performances` with minimal incremental change.
  - Separating structural lock/order RBAC (`can_manage_festival`) from live backstage stepping (`can_score_module`) lets backstage volunteers step the queue on mobile phones without risking accidental slot renumbering.
- **Alternatives Considered**:
  - *Creating a separate `StageCallingSlot` table decoupled from `PerformanceEntry`*: Rejected because cultural/literary events already populate `PerformanceEntry` for lineups and judge rubrics; splitting them would create dual ordering lists that drift out of sync.
  - *Renaming `PERFORMING`/`COMPLETED` DB enum values to `ON_STAGE`/`DONE`*: Rejected because existing judge sheets, `CulturalLineupView`, `ScheduleBlock` auto-completion, and OpenAPI clients depend on `PERFORMING` and `COMPLETED`; adding `UP_NEXT` is strictly additive and backwards-compatible.
  - *Auto-computing per-slot clock times (e.g., "7:24 PM") on public pages*: Rejected per **Q3: A** because stage overrun immediately invalidates minute-by-minute estimates and creates performer disputes.

## R4. Template-Driven Rendering & Bilingual Typography (Constitution III, IV, V)

- **Decision**: Every printable sheet, scorer UI, and calling queue view reads activity/category names, scoring template configs, rubric criteria, and participant labels dynamically from API/IndexedDB data with zero hardcoded community, game, or division strings (`scripts/check-fixed-names.sh`). Print sheets support `EN`, `HI`, and `EN + HI` display modes using existing self-hosted Noto Sans / Noto Sans Devanagari fonts, and all interactive mobile controls enforce `min-h-12` (≥ 48 px), ≥ 16 px body text, and zero horizontal overflow at 360 px.
- **Rationale**: Directly enforces Constitutions III, IV, and V and matches the proven print architecture established in Specs 028 and 029.
