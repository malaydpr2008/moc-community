# Implementation Plan: Offline-Ready Tournament Paperwork Kit, Mass-Start Direct Podium Scoring & Stage Calling Queue

**Branch**: `030-offline-paperwork-podium-and-stage` | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/030-offline-paperwork-podium-and-stage/spec.md`

## Summary

Spec 030 delivers event-day resilience against home-server power outages alongside dedicated scoring and stage management for non-bracket festival activities (`Q1: A + Site Admin unrestricted`, `Q2: A`, `Q3: A`):
1. **One-Stop Printable Offline Tournament Paperwork Kit (US1, Q1)** — A unified **Print Paperwork Pack** hub (`/work/events/[slug]/paperwork`) backed by a zero-PII, RBAC-scoped `GET /api/v1/festivals/<slug>/paperwork-pack/` endpoint (Global Site Admins unrestricted; Festival Organizers & Member Managers full festival; scoped Scorers & Judges assigned activities) rendering crisp browser-printable A4 sheets in `EN`, `HI`, or `EN + HI` across Knockout/Round-Robin Brackets, all template-driven Match Scorecards (pre-filled or blank packs), multi-judge (`Judge 1..N`) Rubric Sheets, Mass-Start Heat/Podium Sheets, and Stage Anchor Calling Sheets with zero server-side PDF dependencies.
2. **Mass-Start / Multi-Heat Direct Podium Scoring (US2, Q2: A)** — Adds `EventCategory.Format.DIRECT_PODIUM`, a new versioned `DirectPodiumHeat` model for optional balanced heats → Final progression, and extends existing `CategoryPodium` (with optional `result_note`, shared/tied ranks at 1st/2nd/3rd, and optional 3rd place) plus offline-first Dexie (`version(7)`) + `sync_engine` handlers (`DirectPodiumHeat`, `CategoryPodium`) that publish directly into existing Results, Winners, and Member Medals views.
3. **Locked Stage Calling Queue & Confirmed Performer Slots (US3, Q3: A)** — Extends `EventCategory` with calling-queue lock/session schedule metadata and `PerformanceEntry.Status` with `UP_NEXT` (preserving `SCHEDULED`, `PERFORMING`, `COMPLETED`, `ABSENT`), adds organizer queue lock/ordering (`PUT /api/v1/categories/<id>/calling-queue/`) and offline-capable one-tap backstage stepping (`POST /api/v1/performances/<id>/stage-status/` + scoped Scorer `PerformanceEntrySyncHandler`), and surfaces **Confirmed Slot # + Session Start Time + Live "Now On Stage"** publicly and in **My Entries & Status** while keeping optional per-slot duration estimates strictly for organizer planning and printed anchor cue sheets.

## Technical Context

**Language/Version**: Python 3.12 (Django 5.1+ / DRF 3.15+ / `uv`), TypeScript 5.x (Next.js App Router / React 19 / `pnpm`)  
**Primary Dependencies**: Django, DRF, `drf-spectacular`, Next.js, Tailwind CSS (`@media print` A4 layouts with self-hosted Noto Sans / Noto Sans Devanagari), `next-intl`, `Dexie.js`, `lucide-react`, `@moc-community/api-client`  
**Storage**: PostgreSQL (`community_db`, single additive migration `events/0031_offline_paperwork_podium_stage.py` depending on `0030_verified_payment_receipts`), Redis cache, browser IndexedDB (`CommunityLocalDB` `version(7)`)  
**Testing**: `pytest` + `pytest-django` (API & `sync_engine`), Node test runner (Web), `ruff`, `eslint`, `tsc`, `next build`, `check:i18n`, `scripts/check-fixed-names.sh`  
**Target Platform**: Responsive Web + Mobile PWA (360 px+) + browser Print/Save-as-PDF layouts behind Caddy on the 1.4 GiB home server  
**Project Type**: Monorepo web application (`apps/api`, `apps/web`, `packages/api-client`)  
**Performance Goals**: Batched zero-N+1 paperwork-pack queries (< 300 ms p95 for a 15-activity / 500-entry festival); instant local-first offline writes (< 50 ms) for heats, podiums, and stage queue stepping  
**Constraints**: Zero PII in paperwork-pack payloads and court/stage printouts (Constitution II); strict scoped RBAC (`is_global_admin`, `can_manage_festival`, `MEMBER_MANAGER`, `can_score_module`, `can_judge_module`); offline-first Dexie + `sync_engine` conflict auditing for Direct Podium & Stage Calling Queue writes (Constitution I); zero server-side PDF generator (Constitution VI); zero hardcoded community/game names (Constitution III); 100% EN/HI parity, ≥ 48 px touch targets, ≥ 16 px body text (Constitutions IV & V)  
**Scale/Scope**: Multi-day community festivals with 5–25 activities, 100–2,000 entries, 50+ participant mass-start races, and 3–10 judge panels

## Constitution Check

*GATE: Checked pre-design and re-checked post-Phase 1 design.*

| Principle | Status | Verification / Design Compliance |
| --- | --- | --- |
| **I. Offline-First & Conflict-Audited Sync** | PASS | `DirectPodiumHeat` (client UUIDv4 PK), `CategoryPodium` (atomic per-category sync on `EventCategory.version`), and `PerformanceEntry` (backstage `status` transitions including `UP_NEXT`) write to Dexie (`version(7)`) first, enqueue idempotent outbox mutations, and surface concurrent edits as `SyncConflict` records. Printable Paperwork Pack provides zero-power continuity during home-server outages. |
| **II. Privacy by Default & Scoped RBAC** | PASS | `PaperworkPack*Serializer` enforces a strict competition-safe allowlist (zero phone, email, address, DOB, age, father/spouse name, staff notes, or payment fields) and returns `Cache-Control: private, no-store`. Print Paperwork Pack strictly enforces `get_printable_module_ids` (Global Site Admin unrestricted; Organizer & Member Manager full festival; Scorer & Judge assigned activities only; 403 for others). `FestivalOfflineBundleView` (`AllowAny`) and `build_pull_delta` gate `podium_heats` (with `notes`), unpublished `category_podiums`, and `calling_slot_duration_minutes` strictly to authorized staff. Queue lock/order is `can_manage_festival`; scoring & backstage stepping is `can_score_module`. |
| **III. Template-Driven Extensibility** | PASS | All scorecards, rubric sheets, heat sheets, and stage calling sheets render dynamically from `ActivityModule.template_type`, `template_config`, and category data with zero hardcoded community or game names (`scripts/check-fixed-names.sh`). |
| **IV. Dual-Experience Responsive Web + Mobile PWA** | PASS | Mobile-first touch scorer (`/work/podium/[categoryId]`) and one-tap backstage runner (`/work/stage/[categoryId]`) with ≥ 48 px targets and zero overflow at 360 px; desktop Event Manager hub + crisp A4 `@media print` sheets with clean page breaks. |
| **V. Inclusive Participation & Bilingual Parity (`en`/`hi`)** | PASS | 100% EN/HI UI translation parity (`check:i18n`), `EN` / `HI` / `EN + HI` print language modes with self-hosted Devanagari fonts, plain-language copy, searchable bilingual participant pickers, and ≥ 16 px body text. |
| **VI. Isolated Coexistence & Typed API Contracts** | PASS | Zero new containers, zero server-side PDF binaries, zero third-party SaaS dependencies. All new/extended endpoints and non-colliding `ENUM_NAME_OVERRIDES` emit OpenAPI schemas regenerated into `packages/api-client`. |

**Gate Result**: ALL 6 PRINCIPLES PASS — zero violations, no Complexity Tracking exceptions required.

## Project Structure

### Documentation (this feature)

```text
specs/030-offline-paperwork-podium-and-stage/
├── spec.md                  # Finalized feature specification (Q1:A+Admin, Q2:A, Q3:A)
├── plan.md                  # This implementation plan
├── research.md              # Phase 0 architecture, sync, and RBAC decisions
├── data-model.md            # Phase 1 additive model changes, DirectPodiumHeat & Dexie v7
├── quickstart.md            # Phase 1 end-to-end validation scenarios
├── contracts/
│   └── api-and-ui.md        # Phase 1 REST, Sync, RBAC & Next.js UI contracts
└── checklists/
    └── requirements.md      # Spec quality checklist (16/16 passed)
```

### Source Code (repository root — verified paths)

```text
apps/api/
├── config/settings/base.py                         # Add CategoryFormatEnum, DirectPodiumHeatStatusEnum, PaperworkDocTypeEnum, PaperworkScopeEnum to ENUM_NAME_OVERRIDES
├── accounts/services/guests.py                     # Ensure merge_guest_into_profile rewrites DirectPodiumHeat registration UUID arrays when deduplicating registrations
├── sync_engine/
│   ├── handlers.py                                 # Register DirectPodiumHeatSyncHandler & CategoryPodiumSyncHandler
│   ├── serializers.py                              # Extend SyncPullResponseSerializer with podium_heats & category_podiums
│   └── services.py                                 # Include podium_heats & category_podiums in build_pull_delta
└── events/
    ├── models.py                                   # EventCategory (Format.DIRECT_PODIUM + calling_queue_*), CategoryPodium (result_note, recorded_by, version, field_updated_at), PerformanceEntry (Status.UP_NEXT), DirectPodiumHeat
    ├── migrations/0031_offline_paperwork_podium_stage.py
    ├── permissions.py                              # get_printable_module_ids, can_print_paperwork_module
    ├── services/
    │   ├── paperwork.py                            # Zero-PII batched build_festival_paperwork_pack (brackets, scorecards, rubrics, heats, stage_queue)
    │   ├── direct_podium.py                        # Auto-generate heats, update/delete heat, advance qualifiers to Final
    │   ├── winners.py                              # Extend save_quick_podium & _place for tied ranks, optional 3rd, and result_note
    │   ├── cultural.py                             # configure_calling_queue & update_performance_stage_status
    │   ├── identity_claims.py                      # Attach confirmed calling slot #, session start time, and live now_on_stage_slot to my-sheet-status
    │   └── sync_handlers.py                        # Add DirectPodiumHeatSyncHandler, CategoryPodiumSyncHandler; extend PerformanceEntrySyncHandler for scoped Scorer status updates
    ├── serializers.py                              # Extend CategoryDetailSerializer, OfflineBundleSerializer, PodiumPlaceSerializer, QuickPodium*, MyEntrySerializer; add DirectPodiumHeat & CallingQueue serializers
    ├── serializers_paperwork.py                    # Strict zero-PII PaperworkPack* serializers
    ├── views.py                                    # Extend CategoryPodiumView (can_score_module + ties + result_note), FestivalOfflineBundleView, MyEntriesView; add DirectPodiumHeat & CallingQueue views
    ├── views_paperwork.py                          # FestivalPaperworkPackView
    ├── urls.py                                     # Register Spec 030 routes
    └── tests/
        └── test_offline_paperwork_podium_stage.py  # RBAC, zero-PII paperwork assertions, multi-heat/ties/podium, calling queue, and offline sync conflict tests

apps/web/
├── messages/
│   ├── en.json                                     # Bilingual UI copy for Paperwork Pack, Direct Podium/Heats, Stage Calling Queue
│   └── hi.json                                     # 100% key parity Hindi translations
└── src/
    ├── lib/
    │   ├── offline/
    │   │   ├── db.ts                               # Dexie version(7): podium_heats, category_podiums, LocalCategoryRecord calling_queue fields
    │   │   └── sync-client.ts                      # Outbox enqueue/pull helpers for DirectPodiumHeat, CategoryPodium, and PerformanceEntry stage status
    │   └── events/
    │       ├── api.ts                              # Typed wrappers for paperwork-pack, podium heats, extended podium, calling-queue, stage-status
    │       ├── sheet-api.ts                        # Extend MySheetStatusEntry type with confirmed calling slot fields
    │       └── paperwork-podium.test.ts            # Pure-logic Node unit tests (bilingual search, tied podium validation, pagination, outbox payloads)
    ├── app/[locale]/
    │   ├── work/
    │   │   ├── page.tsx                            # Surface Paperwork Pack & Direct Podium / Stage Queue links for assigned Scorers/Judges
    │   │   ├── events/[slug]/paperwork/page.tsx    # Unified Print Paperwork Pack hub & A4 print view
    │   │   ├── podium/[categoryId]/page.tsx        # Mobile-first offline Direct Podium / Heats scorer route
    │   │   └── stage/[categoryId]/page.tsx         # Mobile-first offline Stage Calling Queue runner route
    │   └── events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx  # Direct Podium published winners + locked calling queue public banner
    └── components/domain/
        ├── CulturalLineupView.tsx                  # Session start time, live "Now On Stage: Slot #X" banner, UP_NEXT badge (no auto-calculated per-slot clock times)
        └── events/
            ├── event-manager.tsx                   # "Print Paperwork Pack" entry point, DIRECT_PODIUM category format, links to Direct Podium & Stage Queue
            ├── quick-podium-panel.tsx              # Upgrade with searchable bilingual picker, tied ranks, optional 3rd, result_note & offline sync
            ├── direct-podium-scorer.tsx            # Full Heats + Final + Direct Podium offline scorer UI
            ├── stage-calling-queue-panel.tsx       # Organizer lock/order/session-time config + one-tap backstage runner
            ├── my-sheet-status-strip.tsx           # Show confirmed Slot #, session start time, and live Now On Stage indicator
            └── paperwork/
                ├── paperwork-pack-hub.tsx          # Scope/doc-type/EN-HI/blank-count/judge-copies controls + print orchestration
                ├── bracket-fixture-sheet.tsx       # Knockout, Groups+Knockout, Round-Robin & Blank Bracket A4 print sheets
                ├── match-scorecard-sheet.tsx       # Template-driven A4 scorecards (SETS_POINTS, WIN_DRAW_LOSS, CRICKET_INNINGS, GENERIC_SCORE)
                ├── judge-rubric-sheet.tsx          # Pre-filled rubric criteria & multi-judge (Judge 1..N) A4 sheets
                ├── mass-start-heat-sheet.tsx       # Mass-start check-in, numbered heats, qualifier & 1st/2nd/3rd podium A4 sheet
                └── stage-calling-sheet.tsx         # Stage Anchor & Backstage Cue Sheet (Slot #, session time, planning duration, check boxes)

packages/api-client/
├── schema.yaml                                     # Regenerated OpenAPI schema
├── src/schema.d.ts                                 # Regenerated TypeScript types
└── src/index.ts                                    # Exported Spec 030 types
```

**Structure Decision**: Extends existing `events`, `sync_engine`, and `apps/web` modules cleanly—reusing `CategoryPodium`, `PerformanceEntry`, `CulturalLineupView`, `QuickPodiumPanel`, and `MySheetStatusStrip` rather than duplicating parallel subsystems—with zero new containers or server-side PDF libraries.

## Complexity Tracking

No Constitution violations — table intentionally omitted.
