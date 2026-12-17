# Implementation Plan: Cultural & Other Event Modules (Slice 04)

**Branch**: `005-cultural-event-modules` | **Date**: 2026-12-18 | **Spec**: [spec.md](file:///z:/moc-community/specs/005-cultural-event-modules/spec.md)

**Input**: Feature specification from `/specs/005-cultural-event-modules/spec.md`

## Summary

Deliver full end-to-end management for Cultural and Other community events (Singing, Poetry, Speech, Custom Cultural competitions, and non-scored Participation showcases) across the Django/DRF API, offline-first Sync Engine, typed OpenAPI client, and responsive bilingual Next.js Web + Mobile PWA. Extends `apps/api/events/` with `PerformanceEntry` and `JudgeScore` models, `JUDGE_RUBRIC` & `PARTICIPATION` templates/presets, strict server-enforced Judge isolation, multi-judge score aggregation and tie review, Organizer winner publication (with late offline sync lock/re-open), Dexie v3 offline persistence, the touch-first Royal Indigo `/work/judge/[categoryId]` rubric sheet, and the public cultural **Lineup & Order** / **Final Winners** showcase tabs.

## Technical Context

**Language/Version**: Python 3.12 (`apps/api`, managed with `uv`), TypeScript 5 / Node 22 (`apps/web`, `packages/api-client`)

**Primary Dependencies**:
- Backend: Django 5, Django REST Framework, `drf-spectacular`, `django-allauth`, `pytest-django`
- Frontend: Next.js (App Router), React, Tailwind CSS, `next-intl` (`en`/`hi`), `Dexie.js` v4, `Serwist` PWA, `openapi-fetch` (`packages/api-client`)

**Storage**: PostgreSQL (`community_db` on `shared_data_net`, migration `events.0002_cultural_modules`), Redis (DB `/2` cache, `/3` broker), Client IndexedDB (`moc_community_local`, Dexie `version(3)`)

**Testing**: `pytest` (Django API, RBAC/Judge isolation, privacy, sync conflict, and Guest merge tests), `ruff check` & `ruff format --check`, `drf-spectacular` 0-warning OpenAPI check, `check:i18n` parity script, `eslint`, `tsc --noEmit`, `next build`

**Target Platform**: Responsive Desktop Web (`≥ 1024px`) + Installable Offline-First Mobile PWA (`< 768px`, Android Chrome & iOS Safari) served via Caddy (`localhost:8090` dev / `community.malayonlineclasses.in` prod)

**Project Type**: Web + Mobile PWA monorepo (`apps/api` + `apps/web` + `packages/api-client`)

**Performance Goals**: Instant (`< 50ms`) local performer switching and rubric total calculation from IndexedDB; `< 20s` per-performer touch scoring on mobile; offline reload preserves 100% of unsynced scores.

**Constraints**: Strict Judge isolation (server-side filtering by `judge_member=actor` on all Judge endpoints, offline bundles, and `sync/pull`); zero PII and zero private judge remarks on public views; anonymous `"Judge 1"`/`"Judge 2"` labels only when `show_individual_judge_scores_publicly=true`; 100% `en`/`hi` i18n parity; 0 `drf-spectacular` schema warnings.

**Scale/Scope**: Community festivals with 5–50 cultural performers per category and 1–10 Judges per category scoring concurrently offline on separate phones.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Core Principle | Pre-Design Gate | Post-Design Verification |
|---|---|---|
| **I. Offline-First & Conflict-Audited Sync** | ✅ PASS | `PerformanceEntry` & `JudgeScore` use client-generatable UUIDv4 PKs, `version`, `field_updated_at`; Dexie v3 + `sync_outbox` + `PerformanceEntrySyncHandler` & `JudgeScoreSyncHandler` + `SyncConflict` logging; late sync on published category returns `REJECTED` while preserving outbox intact. |
| **II. Privacy by Default & Scoped RBAC** | ✅ PASS | `can_judge_module` & `can_manage_festival` driven exclusively by `RoleAssignment`. Judges strictly filtered to `judge_member=actor` across REST, offline bundle, and `sync/pull`. Public views omit phone/email/address/DOB/judge remarks and hide individual judge scores by default (`show_individual_judge_scores_publicly=false`); when enabled, only anonymous `"Judge 1"`/`"Judge 2"` labels appear. |
| **III. Template-Driven Extensibility** | ✅ PASS | `JUDGE_RUBRIC` (configurable criteria `{key, label, max_score, weight}` + Singing/Poetry/Speech/Custom presets) and `PARTICIPATION` stored in `ActivityModule.template_config` JSONB — zero code/migration changes needed for new cultural events. |
| **IV. Dual-Experience Responsive Web + PWA** | ✅ PASS | Mobile (`< 768px`): horizontal performer strip, quick-tap `0–max` / `0.5` step controls, sticky footer on `/work/judge/[categoryId]`. Desktop (`≥ 1024px`): side-by-side performer list + rubric card & wide Organizer multi-judge results/tie review table. Persistent `SyncStatusPill` & `SyncDrawer` across viewports. |
| **V. Inclusive Participation & Bilingual Parity** | ✅ PASS | Guest walk-in cultural performers supported seamlessly via `EventRegistration` & `merge_guest_into_profile()`; 100% `en.json` / `hi.json` key parity enforced by `check:i18n`, with user-entered names/titles/remarks rendered verbatim. |
| **VI. Isolated Coexistence & Typed API Contracts** | ✅ PASS | Uses existing `community_db` & `drf-spectacular` → `packages/api-client` typed schema with 0 warnings/errors; zero impact on `malay-online-classes`. |

**Gate Result**: **ALL 6 GATES PASS** (zero violations).

## Project Structure

### Documentation (this feature)

```text
specs/005-cultural-event-modules/
├── spec.md                    # Feature specification + Clarifications
├── checklists/
│   └── requirements.md        # 16/16 quality checklist
├── plan.md                    # This file (/speckit-plan output)
├── research.md                # Phase 0 design decisions
├── data-model.md              # Phase 1 PostgreSQL + Dexie v3 models
├── quickstart.md              # Phase 1 end-to-end validation guide
└── contracts/
    └── cultural-api.md        # Phase 1 REST, Sync & Offline Bundle contracts
```

### Source Code (repository root)

```text
apps/api/
├── accounts/
│   └── services/guests.py             # Extend merge_guest_into_profile() for JudgeScore transfer
├── config/
│   └── settings/base.py               # Add ENUM_NAME_OVERRIDES for PerformanceEntry.Status (0 warnings)
├── events/
│   ├── models.py                      # Add PerformanceEntry, JudgeScore; extend EventCategory & EventRegistration
│   ├── migrations/
│   │   └── 0002_cultural_modules.py   # Schema migration
│   ├── permissions.py                 # Add can_judge_module()
│   ├── services/
│   │   ├── templates.py               # Add JUDGE_RUBRIC & PARTICIPATION presets/validators + total calculator
│   │   ├── cultural.py                # Lineup populator, score recomputation, tie detection, publish/unpublish
│   │   └── sync_handlers.py           # Add PerformanceEntrySyncHandler & JudgeScoreSyncHandler
│   ├── serializers.py                 # Cultural serializers (strict Judge isolation & anonymous public breakdown)
│   ├── views.py                       # Cultural lineup, Judge sheet, Organizer tally/publish, extended offline bundle & assignments
│   ├── urls.py                        # Register cultural endpoints
│   └── tests/
│       └── test_cultural.py           # Comprehensive API, isolation, privacy, tie, lock, sync conflict & guest merge tests
└── sync_engine/
    ├── handlers.py                    # Register PerformanceEntrySyncHandler & JudgeScoreSyncHandler
    └── services.py                    # Extend sync/pull with performances & strictly-scoped judge_scores

packages/api-client/
└── src/schema.d.ts                    # Regenerated via `just api-schema`

apps/web/
├── messages/
│   ├── en.json                        # Cultural, Judge Rubric, Lineup, Results & Publication copy
│   └── hi.json                        # Matching Hindi translations (100% key parity)
└── src/
    ├── lib/
    │   ├── offline/
    │   │   ├── db.ts                  # Dexie v3 typed LocalPerformanceRecord & LocalJudgeScoreRecord
    │   │   └── sync-client.ts         # enqueuePerformanceMutation, enqueueJudgeScoreMutation, pull delta upsert
    │   └── events/
    │       ├── api.ts                 # Typed cultural API helpers
    │       ├── templates.ts           # Cultural rubric helpers & client-side weighted total calculation
    │       └── offline-bundle.ts      # Store/refresh performances & own judge_scores in Dexie
    ├── components/domain/
    │   ├── CulturalLineupView.tsx     # Public Lineup & Order + Final Winners tabs (Royal Indigo cultural styling)
    │   ├── JudgeRubricSheet.tsx       # Offline-capable responsive Judge Rubric Sheet (performer strip + 0.5-step controls)
    │   ├── CulturalLineupManager.tsx  # Organizer lineup builder, reorder, stage status, award labels
    │   └── CulturalResultsPanel.tsx   # Organizer multi-judge tally, tie indicators, rank editor & Publish/Re-open controls
    └── app/[locale]/
        ├── events/[slug]/[moduleSlug]/page.tsx   # Render CulturalLineupView for CULTURAL/OTHER modules + optional title on registration
        ├── work/page.tsx                         # Surface assigned cultural categories for Judges & Organizers
        ├── work/festivals/page.tsx               # Cultural presets, rubric criteria editor, lineup & winner publication workspace
        └── work/judge/[categoryId]/page.tsx      # Dedicated offline-capable Judge Rubric Sheet route
```

**Structure Decision**: Extends the existing monorepo layout (`apps/api/events`, `apps/api/sync_engine`, `packages/api-client`, `apps/web`) established in Slices 00–03 with zero new top-level packages or Django apps.

## Complexity Tracking

*No Constitution violations; no extra complexity justifications required.*
