# Implementation Plan: Festivals, Game Modules, Scoring & Brackets (Slice 03)

**Branch**: `004-festivals-games-brackets` | **Date**: 2026-12-18 | **Spec**: [spec.md](file:///z:/moc-community/specs/004-festivals-games-brackets/spec.md)
**Input**: Feature specification from `specs/004-festivals-games-brackets/spec.md`

## Summary

Slice 03 delivers end-to-end sports festival management, template-driven game modules (`SETS_POINTS`, `WIN_DRAW_LOSS`, `CRICKET_INNINGS`, `GENERIC_SCORE` + starter presets for Carrom, Badminton, Table Tennis, Chess, Cricket), participant/team registration (including offline walk-ins), hybrid fixture generation (`MANUAL`, `KNOCKOUT` with BYE placement & auto-advance, `ROUND_ROBIN` with live standings), offline-capable touch match scoring, one-tap festival offline pre-caching, and standalone Casual match logging—fully integrated with Slice 01 scoped RBAC/privacy and Slice 02 offline sync/conflict review, with bilingual (`en`/`hi`) and dual-experience Desktop Web + Mobile PWA parity.

## Technical Context

**Language/Version**: Python 3.12+ (Django 5.2 + DRF + `drf-spectacular`), TypeScript 5.x (Next.js 15 App Router + React 19 + Tailwind CSS v4)  
**Primary Dependencies**: `django`, `djangorestframework`, `drf-spectacular`, `next-intl`, `dexie` v4, `@serwist/next`, `lucide-react`, `openapi-typescript`, `openapi-fetch`  
**Storage**: PostgreSQL (`community_db` on `shared_data_net`), Redis (DB `/2` cache), Client IndexedDB (`moc_community_local` via `Dexie.js`)  
**Testing**: `pytest` + `pytest-django` (API unit, RBAC, privacy, bracket/standings, offline sync & conflict tests), `ruff`, `eslint`, `tsc --noEmit`, `check:i18n`, `next build` via `just ci`  
**Target Platform**: Responsive Desktop Web (`≥ 1024px`) & Installable Mobile PWA (`< 768px`, Android & iOS Safari)  
**Project Type**: Monorepo web application (`apps/api`, `apps/web`, `packages/api-client`)  
**Performance Goals**: Bracket generation for up to 64 participants in `< 2s`; offline courtside score taps persist locally in `< 100ms`  
**Constraints**: Zero PII in public endpoints; strict `RoleAssignment` scoped RBAC; all offline writes through Dexie + `sync_outbox` + `SyncMutationLog`/`SyncConflict`; `en`/`hi` 100% key parity  
**Scale/Scope**: Community festivals (tens to hundreds of participants per category, up to 64-slot brackets, dozens of concurrent courtside scorers)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Compliance | Verification Plan |
|---|---|---|
| **I. Offline-First & Conflict-Audited Sync** | PASS | UUIDv4 PKs on all new models; `version` + `field_updated_at` on `Festival`, `ActivityModule`, `EventCategory`, `EventRegistration`, `Match`; `MatchSyncHandler` & `EventRegistrationSyncHandler` registered in `sync_engine`; Dexie local tables + `sync_outbox` + `SyncConflict` tests. |
| **II. Privacy by Default & Scoped RBAC** | PASS | Public serializers expose only display names, avatars, and age-group context; casual opponent picker & member team self-registration never expose non-opted-in members; all mutations authorized exclusively via `RoleAssignment` (global, festival, or module scope). |
| **III. Template-Driven Extensibility** | PASS | 4 game scoring templates (`SETS_POINTS`, `WIN_DRAW_LOSS`, `CRICKET_INNINGS`, `GENERIC_SCORE`) with JSONB `template_config` + `score_payload`, 5 starter presets, Admin UI for custom games without code changes, hybrid `MANUAL`/`KNOCKOUT`/`ROUND_ROBIN` formats, and system `is_casual_bucket` festival. |
| **IV. Dual-Experience Responsive Web + Mobile PWA** | PASS | Desktop horizontal Knockout tree + multi-column tables (`≥ 1024px`); Mobile round-by-round bracket tabs, sticky-column standings, and `56×56px` touch score buttons (`< 768px`); persistent `SyncStatusPill` + offline festival download in `SyncDrawer`. |
| **V. Inclusive Participation & Bilingual Parity** | PASS | Walk-in Guest registration/check-in works offline; `merge_guest_into_profile` updated to transfer registrations, teams, and match references seamlessly; 100% `en`/`hi` parity enforced by `check:i18n`. |
| **VI. Isolated Coexistence & Typed API Contracts** | PASS | All new endpoints live in `community_db`, publish OpenAPI schemas via `drf-spectacular` (0 warnings/errors), and regenerate `packages/api-client`. |

*Post-Design Re-Check*: All Phase 1 artifacts (`data-model.md`, `contracts/api-contracts.md`, `quickstart.md`) satisfy all 6 Core Principles with zero violations or exceptions.

## Project Structure

### Documentation (this feature)

```text
specs/004-festivals-games-brackets/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── api-contracts.md
└── checklists/
    └── requirements.md
```

### Source Code (repository root)

```text
apps/api/
├── accounts/
│   └── services/
│       └── guests.py                  # Update merge_guest_into_profile to re-point registrations/teams/matches
├── config/
│   ├── settings/base.py               # Register 'events' in INSTALLED_APPS
│   └── urls.py                        # Include events.urls under /api/v1/
├── events/                            # NEW Django app
│   ├── __init__.py
│   ├── apps.py
│   ├── admin.py
│   ├── models.py                      # Festival, ActivityModule, EventCategory, Team, TeamMember, EventRegistration, Match
│   ├── permissions.py                 # Scoped festival/module Organizer & Scorer permission helpers
│   ├── serializers.py                 # Public (zero-PII) + Organizer/Scorer + Casual serializers
│   ├── views.py                       # REST API views for festivals, modules, categories, registrations, fixtures, matches, casual
│   ├── urls.py
│   ├── migrations/
│   │   └── 0001_initial.py
│   ├── services/
│   │   ├── templates.py               # 4 game templates, 5 starter presets, config & score_payload validators
│   │   ├── brackets.py                # Knockout generator (BYE + auto-advance) & Round-Robin circle schedule generator
│   │   ├── standings.py               # Live Round-Robin standings calculator
│   │   ├── casual.py                  # System casual bucket provisioning & casual match helper
│   │   └── sync_handlers.py           # MatchSyncHandler & EventRegistrationSyncHandler
│   └── tests/
│       ├── test_templates_and_fixtures.py
│       ├── test_rbac_and_privacy.py
│       ├── test_offline_sync_matches.py
│       └── test_casual_and_guest_merge.py
└── sync_engine/
    ├── handlers.py                    # Register MatchSyncHandler & EventRegistrationSyncHandler
    └── services.py                    # Extend build_pull_delta for festivals/modules/categories/registrations/matches

apps/web/
├── messages/
│   ├── en.json                        # Slice 03 English strings
│   └── hi.json                        # Slice 03 Hindi strings (100% key parity)
└── src/
    ├── lib/
    │   ├── events/
    │   │   ├── api.ts                 # Typed API wrappers over packages/api-client
    │   │   ├── templates.ts           # Client-side game template validation, summaries & presets
    │   │   ├── standings.ts           # Client-side Round-Robin standings calculator (offline parity)
    │   │   └── offline-bundle.ts      # "Make Available Offline" festival downloader & SyncDrawer helpers
    │   └── offline/
    │       ├── db.ts                  # Typed LocalFestival/Module/Category/Registration/Match tables (Dexie v2)
    │       └── sync-client.ts         # Pull & upsert festivals/modules/categories/registrations/matches
    ├── components/
    │   ├── domain/
    │   │   ├── ModuleCard.tsx
    │   │   ├── BracketTreeDesktop.tsx
    │   │   ├── BracketTabsMobile.tsx
    │   │   ├── StandingsTable.tsx
    │   │   ├── TouchScoreStepper.tsx
    │   │   ├── MatchScorerPanel.tsx   # Adaptive scorer for SETS_POINTS, WIN_DRAW_LOSS, CRICKET_INNINGS, GENERIC_SCORE
    │   │   └── OfflineFestivalButton.tsx
    │   └── sync/
    │       └── SyncDrawer.tsx         # Wire Offline Festivals list (Refresh / Remove Cache)
    └── app/[locale]/
        ├── page.tsx                   # Replace preview cards with live published festival & recent matches
        ├── events/
        │   ├── page.tsx               # Published festivals listing
        │   └── [slug]/
        │       ├── page.tsx           # Festival Hub + "Make Available Offline" + Module Grid
        │       └── [moduleSlug]/
        │           └── page.tsx       # Module View: Category tabs, Register, Bracket/Standings/Matches
        ├── casual/
        │   ├── page.tsx               # Public Casual match board + "Log Casual Match" CTA
        │   └── new/
        │       └── page.tsx           # Member Casual Match logger (offline-capable)
        └── work/
            ├── page.tsx               # Live Workspace dashboard (assigned festivals & upcoming matches)
            ├── festivals/
            │   └── page.tsx           # Admin/Organizer Festival, Module, Category, Registration & Bracket Builder
            └── score/
                └── [matchId]/
                    └── page.tsx       # Offline-capable Touch Match Scorer

packages/api-client/
└── src/schema.d.ts                    # Regenerated OpenAPI TypeScript types
```

## Complexity Tracking

No Constitution violations or exceptions required.
