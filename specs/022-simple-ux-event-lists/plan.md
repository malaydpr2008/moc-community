# Implementation Plan: Simple UX, Modular Event Lists, and Cricket-Only Live Scoreboard

**Branch**: `022-simple-ux-event-lists` | **Date**: 2026-12-20 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/022-simple-ux-event-lists/spec.md` and UI/UX Audit from `/docs/11-ui-ux-audit-and-simplification.md`.

## Summary

Simplify `moc-community` for first-time visitors and a 1–2 person organizing team by:
1. Replacing flat single-field category setup with three site-managed, combinable **Category Module** lists (`Play format`, `Group`, `Age tier`) that generate bilingual game categories in one step.
2. Making each game category's **Participant List** (Singles, effortless Doubles pairing, Teams) the single source of truth for brackets with locked-bracket protection.
3. Dropping live moment-by-moment tracking for parallel games in favor of an offline-capable inline **Win / Lose / Draw** quick-result sheet (plus direct 1st/2nd/3rd quick podium publishing), while keeping the **Live Scoreboard** and full scorecard exclusively for single-ground innings games (`CRICKET_INNINGS`).
4. Streamlining top-level navigation (4 items), the public event page (3 tabs, zero live-hub clutter), and Organizer Workspace (3 areas + unified 4-tab Event Manager retiring the 1,710-line `/work/festivals`).

Delivered in **four clean, independently shippable vertical parts**:

| Part | User Stories | What ships |
|---|---|---|
| **A** | US1, US2 | `CategoryModule` model + starter data + Library UI (`Play formats`, `Groups`, `Age tiers`); Event Category Combination Matrix; Unified List screen with effortless Doubles pairing + locked-bracket delete protection; `Festival.who_can_join` default `STAFF` |
| **B** | US3 | Inline Win / Lose / Draw quick-result sheet (offline-first via Dexie + `sync/push`) + match time/court info; `CategoryPodium` quick 1st/2nd/3rd publishing; `CRICKET_INNINGS`-only Live Scoreboard filter & `<LiveCricketBanner>` |
| **C** | US4 | Simplified top-level nav (`Home · Events · Winners · About` / 4-tab mobile bar); Simplified 3-tab public Event Page (`Games & Lists · Winners · Info`); Unified Public Game View; redirects for legacy `/schedule`, `/draws`, `/results`, `/tv` |
| **D** | US5 | Simplified 3-area Workspace (`/work`) with conditional Conflicts banner; Unified 4-tab Event Manager (`/work/events/[slug]`: `Details · Lists · Brackets & Results · Winners`); retire `/work/festivals` (redirect) |

## Technical Context

**Language/Version**: Python 3.12 (`apps/api`), TypeScript 5 / Node 20 (`apps/web`, `packages/api-client`)  
**Primary Dependencies**: Django 5 + Django REST Framework + `drf-spectacular` (API); Next.js App Router + Tailwind CSS + `next-intl` + `Dexie.js` + `Serwist` (Web PWA). **No new packages required.**  
**Storage**: PostgreSQL (`community_db`, Django migrations `0020+`), Redis cache, browser IndexedDB (`Dexie.js`)  
**Testing**: `pytest` (Django API unit/integration + privacy + `test_no_names_in_code.py`), Node/Vitest unit tests (`apps/web`), `just ci` full gate  
**Target Platform**: Linux Docker host (home server behind Caddy) + responsive Web / installable mobile PWA (`en` and `hi`)  
**Project Type**: Monorepo web application (`apps/api`, `apps/web`, `packages/api-client`)  
**Performance Goals**: Event page loads cleanly with zero background polling on non-innings events; live cricket banner polls lightly (every 20s only while tab visible and only on events with a `CRICKET_INNINGS` module)  
**Constraints**: Offline-first writes for match results and walk-in entries; zero private fields on public lists/pages; zero hardcoded game/category/event/samaj names in source or messages; ≥ 48 px touch targets and ≥ 16 px body text  
**Scale/Scope**: Single samaj community (~100–2,000 members, 1–5 active events/year, 1–3 staff operators)

## Constitution Check

*GATE: Evaluated before Phase 0 and re-checked after Phase 1 design.*

| Principle | Gate Status | Verification |
|---|---|---|
| **I. Offline-First & Conflict-Audited Sync** | **PASS** | Quick Win/Lose/Draw results and walk-in entries continue writing to Dexie IndexedDB + `sync_outbox` and syncing via idempotent `POST /api/v1/sync/push` (`MATCH` / `REGISTRATION`). No new endpoints bypass offline sync for scoring. |
| **II. Privacy by Default & Scoped RBAC** | **PASS** | Public Participants List exposes only display names, pair/team names, and photos (never phone, email, address, DOB). All organizer mutations enforce scoped `RoleAssignment` (`ADMIN`, `ORGANIZER`, `SCORER`, `MEMBER_MANAGER`). |
| **III. Template-Driven Extensibility** | **PASS** | `CategoryModule` (`FORMAT`, `GROUP`, `AGE_TIER`) is 100% site-managed data seeded from `events/starter/library.json`. Zero game/category/event/samaj names in code or messages (`test_no_names_in_code.py` extended to verify `category_modules` too). |
| **IV. Dual-Experience Responsive Web + PWA** | **PASS** | 4-tab mobile bottom bar + 4-item desktop header; unified Game View with desktop tree and mobile round cards; Sync indicator stays visible to staff and to others only when offline/pending; Conflicts banner shown only when conflicts exist. |
| **V. Inclusive Participation & Bilingual Parity** | **PASS** | Plain words (`Event`, `Game`, `List`, `Bracket`, `Winners`, `Info`), full `en`/`hi` translations for all new UI and starter modules, ≥ 48 px touch targets, ≥ 16 px body text, cards on phones, confirm before delete, WhatsApp share on brackets & winners. |
| **VI. Isolated Coexistence & Typed API Contracts** | **PASS** | All new/updated endpoints documented in `drf-spectacular` and regenerated into `packages/api-client`; no new Docker services or infrastructure changes. |

*Post-Phase-1 Re-check*: All data models (`CategoryModule`, `CategoryPodium`, `EventCategory` snapshots), API contracts, and UI routes pass all six gates with zero violations.

## Project Structure

### Documentation (this feature)

```text
specs/022-simple-ux-event-lists/
├── spec.md                  # Feature specification (clarified 2026-12-20)
├── plan.md                  # This file (/speckit-plan output)
├── research.md              # Phase 0 architectural decisions
├── data-model.md            # Phase 1 entities, fields, state transitions
├── quickstart.md            # Phase 1 end-to-end validation guide
├── contracts/
│   └── api-and-ui.md        # Phase 1 REST & UI route contracts
├── checklists/
│   └── requirements.md      # Spec quality checklist (16/16 passing)
└── tasks.md                 # Phase 2 output (/speckit-tasks — not created here)
```

### Source Code (repository root)

```text
apps/api/events/
├── models.py                          # CategoryModule, CategoryPodium, EventCategory snapshots, Festival default
├── migrations/
│   └── 0020_category_modules_podium.py  # Schema + idempotent starter CategoryModule seed
├── starter/
│   └── library.json                   # Add "category_modules" starter entries (en/hi)
├── services/
│   ├── category_modules.py            # NEW: pure combination naming, signature dedupe, bulk category creation
│   ├── library.py                     # Extend starter loader + in_use checks for CategoryModule
│   ├── eligibility.py                 # Support EventCategory snapshot age_min/age_max + gender_filter
│   ├── draws.py                       # Locked-bracket registration removal guard + draft slot pruning
│   ├── winners.py                     # Explicit CategoryPodium priority + quick podium save/clear
│   ├── live.py                        # Filter live matches strictly to CRICKET_INNINGS
│   ├── current.py                     # Additive sections_of() with games, info (incl. notices), has_innings
│   └── sync_handlers.py               # Offline Match ("Match") quick-result validation + auto-advance
├── serializers.py                     # CombineCategories, PairEntry, QuickPodium serializers
├── views.py / views_library.py        # CategoryModuleSerializer + endpoints + quick-result + DELETE registration
├── urls.py                            # Register new routes
└── tests/
    ├── test_category_modules.py       # NEW: modular library, combiner dedupe, snapshot isolation
    ├── test_event_lists_pairs.py      # NEW: Doubles pairing, locked-bracket 409 guard, privacy check
    ├── test_quick_results_podium.py   # NEW: Win/Lose/Draw offline sync, quick podium, innings-only live
    └── test_no_names_in_code.py       # Extend check to cover category_modules starter data

packages/api-client/                   # Regenerated TypeScript types via `just api-schema`

apps/web/src/
├── lib/
│   ├── nav.ts                         # Simplified 4-item desktop + 4-tab mobile navigation
│   ├── category-modules.ts            # NEW: pure client-side combination preview & bilingual naming
│   └── events/api.ts                  # Typed helpers for category modules, combiner, pairs, podium, delete reg
├── components/domain/
│   ├── event-site/
│   │   ├── event-menu.tsx             # 3-tab event menu (Games & Lists, Winners, Info)
│   │   └── live-cricket-banner.tsx    # NEW: lightweight CRICKET_INNINGS-only live scoreboard strip
│   ├── events/
│   │   ├── category-combiner.tsx      # NEW: 3-dimension matrix builder with live preview & untick
│   │   ├── pair-entry-sheet.tsx       # NEW: quick Doubles entry (pick 2 members OR quick pair name)
│   │   ├── quick-result-sheet.tsx     # NEW: inline Win A / Win B / Draw / Walkover + note + time/court
│   │   ├── quick-podium-panel.tsx     # NEW: direct 1st/2nd/3rd winner picker & publisher
│   │   └── event-manager.tsx          # NEW: unified 4-tab Event Manager (Details, Lists, Brackets & Results, Winners)
├── app/[locale]/
│   ├── page.tsx                       # Clean Home (no Stats nav clutter; cricket-only live count)
│   ├── events/[slug]/
│   │   ├── page.tsx & FestivalHubClient.tsx  # Replace LiveHub with LiveCricketBanner + immediate Game Cards
│   │   ├── activities/[moduleSlug]/ModuleDetailClient.tsx  # Unified Game View (Bracket, Public List, Results)
│   │   ├── schedule/page.tsx          # Redirect to simplified event/info page
│   │   ├── draws/page.tsx             # Redirect to simplified event page
│   │   ├── results/page.tsx           # Redirect to simplified event page
│   │   └── tv/page.tsx                # Disabled (redirect to simplified event page)
│   └── work/
│       ├── page.tsx                   # Simplified 3-area Workspace + conditional Conflicts banner
│       ├── library/page.tsx           # Add Play formats, Groups, Age tiers tabs
│       ├── events/new/page.tsx        # Fast 1-step Create Event form → opens Event Manager Lists tab
│       ├── events/[slug]/page.tsx     # Render unified 4-tab Event Manager
│       ├── events/[slug]/setup/page.tsx # Redirect cleanly to /work/events/[slug]?tab=details
│       └── festivals/page.tsx         # Retire legacy monolith → redirect to /work/events(/[slug])
└── messages/
    ├── en.json                        # Plain English labels for new UI
    └── hi.json                        # Complete Hindi parity for new UI
```

**Structure Decision**: Reuse the existing `apps/api` + `apps/web` + `packages/api-client` monorepo layout. All new logic slots cleanly into existing `events` services/views on the backend and `components/domain/events` on the frontend, with zero new infrastructure or third-party dependencies.

## Complexity Tracking

No Constitution violations — no complexity exceptions required.
