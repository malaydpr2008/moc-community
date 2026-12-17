# Implementation Plan: Offline-First Engine & Sync Core (Slice 02)

**Branch**: `003-offline-sync-core` | **Date**: 2026-12-18 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/003-offline-sync-core/spec.md`

## Summary

Build the offline-first storage and delta synchronization core for **Panch Bhattmewara Samaj (`moc-community`)**:
- **Backend (`apps/api/sync_engine`)**: `SyncMutationLog` (append-only idempotency), `SyncConflict` (audit & resolution), extensible `EntitySyncHandler` registry (wiring `MemberProfile` + walk-in Guest creation with client-generated `MOC-XXXX` + collision fallback in Slice 02, ready for Slices 03–04), `POST /api/v1/sync/push/` (≤ 50 batch, RBAC, field-level LWW merge, overlapping-field conflict creation), `GET /api/v1/sync/pull/` (privacy-enforced delta pull + `open_conflicts_count`), and Admin/Organizer conflict review endpoints (`GET /api/v1/conflicts/`, `POST /api/v1/conflicts/{id}/resolve/` supporting `ACCEPTED`, `REVERTED`, and atomic `MANUALLY_EDITED`).
- **Frontend (`apps/web`)**: `Dexie.js` IndexedDB database (`moc_community_local`) with all 10 tables pre-allocated, single-flight `SyncProvider` (auto-sync on `online`, `visibilitychange`, 30s interval, and manual **"Sync Now"**; auth-expiry outbox protection), offline-first writes wired into `/me` and `/work/members` (walk-in Guests), upgraded `SyncStatusPill` (Amber `Pending (N)` + Rose Admin Conflict badge) & `SyncDrawer` (outbox list, dismiss rejected, Refresh Offline Cache, safe Clear Cache), and bilingual responsive `/work/conflicts` (3-column desktop / stacked mobile diff + inline conflicting-field editor).

## Technical Context

**Language/Version**: Python 3.12+ (`uv`) for `apps/api`; TypeScript 5.x + Node.js 20+ (`pnpm`) for `apps/web` and `packages/api-client`.

**Primary Dependencies**:
- Backend (`apps/api`): Django 5.2, DRF, `drf-spectacular`, `psycopg[binary]`, `pytest-django`, `ruff`.
- Frontend (`apps/web`): `dexie` (v4, IndexedDB), Next.js 15 App Router, React 19, Tailwind CSS, `shadcn/ui`, `lucide-react`, `next-intl`, `@moc-community/api-client`.

**Storage**: PostgreSQL `community_db` (`sync_engine_syncmutationlog`, `sync_engine_syncconflict`) + Client IndexedDB (`moc_community_local` via `Dexie.js`).

**Testing**: `pytest` (`apps/api/sync_engine/tests/` covering push/pull, idempotent replay, field-level LWW merge, overlapping vs. non-overlapping conflict creation, RBAC `REJECTED_FORBIDDEN`, privacy-safe delta pull, and `ACCEPTED`/`REVERTED`/`MANUALLY_EDITED` resolution), `ruff`, OpenAPI client generation, `check:i18n`, `eslint`, `tsc --noEmit`, and `next build` under `just ci`.

**Target Platform**: Responsive Desktop Web (`≥ 1024px`) & Installable Mobile PWA (`< 768px`).

**Project Type**: Full-stack monorepo (`apps/api`, `apps/web`, `packages/api-client`).

**Performance Goals**: Local offline write feedback `< 300ms`; push batch ≤ 50 mutations; single-flight sync lock preventing overlapping runs; delta pull `< 200ms` p95.

**Constraints**: Zero data loss on offline reload or auth session expiry; 0 duplicate writes on idempotent replay; 0% PII leakage on delta pulls; 100% `en`/`hi` key parity; `≥ 44×44px` mobile touch targets.

**Scale/Scope**: Slice 02 — `sync_engine` Django app (2 models, handler registry, 4 REST endpoints), `Dexie.js` local DB + `SyncProvider`, offline-first upgrades to `/me`, `/directory`, `/work/members`, `SyncStatusPill`, `SyncDrawer`, and new `/work/conflicts` dashboard.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Pre-Design Status | Post-Design Status | Verification Notes |
|---|---|---|---|
| **I. Offline-First & Conflict-Audited Sync** | PASS | PASS | Dexie.js local-first writes, UUIDv4 PKs, `sync_outbox`, `SyncMutationLog` idempotency, field-level LWW + `SyncConflict` review log, auth-expiry outbox preservation. |
| **II. Privacy by Default & Scoped RBAC** | PASS | PASS | Push checks RBAC (`REJECTED_FORBIDDEN`), Pull reuses Slice 01 per-audience serializers (0% PII leak), `/work/conflicts` restricted to `ADMIN`/`ORGANIZER`. |
| **III. Template-Driven Extensibility** | PASS | PASS | `EntitySyncHandler` registry and all 10 Dexie tables pre-allocated for Slice 03–04 modules without rewriting sync plumbing. |
| **IV. Dual-Experience Responsive Web + Mobile PWA** | PASS | PASS | 3-column desktop conflict diff (`≥ 1024px`), stacked mobile conflict cards (`< 768px`), persistent Sync Pill + Rose Admin conflict badge. |
| **V. Inclusive Participation & Bilingual Parity (`en`/`hi`)** | PASS | PASS | Offline walk-in Guest creation with immediate `MOC-XXXX` claim code + 100% `en.json`/`hi.json` key parity. |
| **VI. Isolated Coexistence & Typed API Contracts** | PASS | PASS | `drf-spectacular` exports all Slice 02 sync/conflict endpoints to `packages/api-client`. |

**Gate Result:** ALL PASS (zero violations).

## Project Structure

### Documentation (this feature)

```text
specs/003-offline-sync-core/
├── plan.md                              # This file
├── research.md                          # Phase 0 decisions
├── data-model.md                        # Phase 1 server & IndexedDB schemas
├── quickstart.md                        # Phase 1 end-to-end validation guide
├── contracts/
│   └── sync-api.openapi.yaml            # OpenAPI 3.1 contract for Slice 02 endpoints
├── checklists/
│   └── requirements.md                  # Spec quality checklist (16/16 pass)
└── tasks.md                             # Phase 2 output (/speckit-tasks)
```

### Source Code (additions & updates)

```text
apps/api/
├── config/
│   ├── settings/base.py                 # + "sync_engine" in INSTALLED_APPS
│   └── urls.py                          # + /api/v1/sync/* and /api/v1/conflicts/*
└── sync_engine/                         # New Django app for Slice 02
    ├── models.py                        # SyncMutationLog, SyncConflict
    ├── admin.py
    ├── handlers.py                      # EntitySyncHandler registry + MemberProfile/Guest handler
    ├── services.py                      # push_mutations, pull_delta, resolve_conflict
    ├── serializers.py
    ├── views.py                         # SyncPushView, SyncPullView, ConflictListView, ConflictResolveView
    ├── urls.py
    ├── migrations/0001_initial.py
    └── tests/
        ├── test_sync_push_pull.py
        └── test_sync_conflicts.py

apps/web/src/
├── lib/offline/
│   ├── db.ts                            # Dexie.js moc_community_local (10 tables)
│   ├── claim-code.ts                    # Client-side MOC-XXXX generator
│   └── sync-client.ts                   # enqueueMutation, runSyncNow (single-flight), pullDelta, safe clearCache
├── components/domain/
│   ├── sync-provider.tsx                # Live outbox/meta context + online/visibility/30s auto-sync + authExpired
│   ├── sync-status-pill.tsx             # Upgraded: Green Synced, Amber Pending (N), Gray Offline + Rose Conflicts badge
│   ├── sync-drawer.tsx                  # Upgraded: outbox list, Sync Now, Refresh Cache, Clear Cache, re-login banner
│   └── app-shell.tsx                    # Wired to SyncProvider + AuthExpired banner
└── app/[locale]/
    ├── layout.tsx                       # Wraps AppShell with SyncProvider
    ├── me/page.tsx                      # Upgraded: offline-first local write + outbox enqueue + offline read fallback
    ├── directory/page.tsx               # Upgraded: offline IndexedDB read fallback when disconnected
    ├── work/page.tsx                    # + Sync Conflicts card (Admin/Organizer)
    ├── work/members/page.tsx            # Upgraded: offline-first walk-in Guest creation with local MOC-XXXX
    └── work/conflicts/page.tsx          # New: Admin/Organizer Sync Conflict Review Log + inline Edit Manually
```

**Structure Decision**: Isolates sync models, handler registry, and conflict resolution in `apps/api/sync_engine` and client offline persistence in `apps/web/src/lib/offline/`, keeping Slices 03–04 cleanly extensible.

## Complexity Tracking

No Constitution violations — table intentionally omitted.
