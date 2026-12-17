# Implementation Plan: Foundation & Bilingual Installable App Shell (Slice 00)

**Branch**: `001-foundation-pwa-shell` | **Date**: 2026-12-18 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-foundation-pwa-shell/spec.md`

## Summary

Scaffold the `moc-community` monorepo (`apps/api`, `apps/web`, `packages/api-client`, `infra/docker`, `justfile`) so it boots cleanly on `http://localhost:8090` connected to the shared central PostgreSQL (`community_db`) and Redis (DB `/2`) hub on `shared_data_net` without conflicting with `malay-online-classes`. Deliver the responsive Desktop Web + installable Mobile PWA shell implementing the Vibrant Community & Sports design system (`docs/09-ui-design-system.md`) with `shadcn/ui`, `next-intl` English/Hindi bilingual routing, Light/Dark theme persistence, Serwist offline shell caching, persistent `SyncStatusPill` + `SyncDrawer`, OpenAPI-generated `packages/api-client`, and `/api/v1/health/` dependency verification.

## Technical Context

**Language/Version**: Python 3.12+ (managed by `uv`) for backend; TypeScript 5.x + Node.js 20+ (managed by `pnpm` workspaces) for frontend & API client.

**Primary Dependencies**:
- Backend (`apps/api`): Django 5.x, Django REST Framework, `drf-spectacular`, `psycopg[binary]`, `django-redis`, `django-cors-headers`, `ruff`, `pytest-django`.
- Frontend (`apps/web`): Next.js 15 (App Router), React 19, Tailwind CSS, `shadcn/ui` (Radix UI), `lucide-react`, `next-intl`, `next-themes`, `@serwist/next` (`serwist`).
- Typed Client (`packages/api-client`): `openapi-typescript`, `openapi-fetch`.
- Infra (`infra/docker`): Docker Compose, Caddy 2, Mailpit (dev).

**Storage**: Shared central PostgreSQL hub on `shared_data_net` (`community_db` / role `moc_community`, baseline Django system tables only in Slice 00) + dedicated Redis DB `/2` (cache) and `/3` (reserved Celery broker). Client-side local persistence via `NEXT_LOCALE` cookie, `localStorage["theme"]`, and Serwist Service Worker cache.

**Testing**: `pytest` + `pytest-django` (API health healthy/degraded tests), `ruff` (Python lint/format), `eslint` + `tsc --noEmit` + Next.js production build (frontend), automated OpenAPI schema/client drift check, and `en.json`/`hi.json` translation key parity check — all unified under `just ci`.

**Target Platform**: Responsive Desktop/Laptop Web (`≥ 1024px`) and Mobile Web / Installable PWA (`< 768px`, Android & iOS) backed by Linux/Docker containers (local Windows Docker Desktop dev + home server prod).

**Project Type**: Full-stack web & installable mobile PWA monorepo (`apps/api` + `apps/web` + `packages/api-client` + `infra/docker`).

**Performance Goals**: Locale switch `< 1s`; cached offline app shell reopen `< 2s`; zero layout shift / horizontal overflow across `360px`–`1440px` viewports; health check `< 200ms` p95.

**Constraints**: Zero port or database collisions with `malay-online-classes` (Caddy on `8090`, Mailpit on `8026`); WCAG 2.1 AA contrast (`≥ 4.5:1`) in both Light (default) and Dark modes; minimum `44×44px` mobile touch targets; zero PII or secrets in public endpoints or Git.

**Scale/Scope**: Slice 00 foundation — 5 bilingual primary shell routes (`/`, `/events`, `/casual`, `/directory`, `/me` + `/offline`) × 2 locales (`en`, `/hi`), 1 backend endpoint (`GET /api/v1/health/`) + OpenAPI docs (`/api/docs/`), and full `just ci` automation.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Pre-Design Status | Post-Design Status | Verification Notes |
|---|---|---|---|
| **I. Offline-First & Conflict-Audited Sync** | PASS | PASS | Slice 00 establishes Serwist offline shell caching + `SyncStatusPill`/`SyncDrawer` UI; Dexie.js outbox & sync APIs arrive in Slice 02 per roadmap. |
| **II. Privacy by Default & Scoped RBAC** | PASS | PASS | No PII or user data in Slice 00; `/api/v1/health/` exposes only `ok`/`error` status with zero credentials; `Workspace` nav stays hidden until Slice 01 introduces roles. |
| **III. Template-Driven Extensibility** | PASS | PASS | Preview cards on `/` visually establish Sports (Marigold/Emerald) vs. Cultural (Indigo) distinction without hardcoding game schemas. |
| **IV. Dual-Experience Responsive Web + Mobile PWA** | PASS | PASS | Single Next.js App Router codebase delivers desktop top bar (`≥ 1024px`), mobile 5-tab bottom bar (`< 768px`), `manifest.webmanifest`, and Serwist Service Worker. |
| **V. Inclusive Participation & Bilingual Parity (`en`/`hi`)** | PASS | PASS | `next-intl` (`localePrefix: "as-needed"`) + `Noto Sans Devanagari` + automated `en.json`/`hi.json` key parity check in `just ci`. |
| **VI. Isolated Coexistence & Typed API Contracts** | PASS | PASS | Dedicated `community_db` + Redis DB `/2` on `shared_data_net`, ports `8090`/`8026`, `drf-spectacular` → `packages/api-client` (`openapi-typescript`). |

**Gate Result:** ALL PASS (zero violations; no Complexity Tracking exceptions required).

## Project Structure

### Documentation (this feature)

```text
specs/001-foundation-pwa-shell/
├── plan.md                              # This file (/speckit-plan output)
├── research.md                          # Phase 0 technical decisions
├── data-model.md                        # Phase 1 client & health models
├── quickstart.md                        # Phase 1 end-to-end validation guide
├── contracts/
│   ├── health-api.openapi.yaml          # OpenAPI 3.1 health endpoint contract
│   └── pwa-shell-routes.md              # Bilingual routes, chrome & PWA manifest contract
├── checklists/
│   └── requirements.md                  # Spec quality validation checklist (16/16 pass)
└── tasks.md                             # Phase 2 output (/speckit-tasks - not created here)
```

### Source Code (repository root)

```text
z:\moc-community\
├── apps/
│   ├── api/                             # Django 5 + DRF + drf-spectacular (uv)
│   │   ├── pyproject.toml
│   │   ├── manage.py
│   │   ├── config/
│   │   │   ├── settings/
│   │   │   │   ├── base.py
│   │   │   │   ├── dev.py
│   │   │   │   └── test.py
│   │   │   ├── urls.py                  # /api/v1/health/, /api/schema/, /api/docs/
│   │   │   └── wsgi.py
│   │   ├── core/
│   │   │   ├── views.py                 # HealthCheckView (DB + Redis checks)
│   │   │   ├── serializers.py           # HealthStatusSerializer
│   │   │   └── tests/
│   │   │       └── test_health.py
│   │   └── Dockerfile
│   └── web/                             # Next.js App Router + Tailwind + shadcn/ui + PWA
│       ├── package.json
│       ├── next.config.ts               # next-intl + @serwist/next plugin
│       ├── messages/
│       │   ├── en.json
│       │   └── hi.json
│       ├── public/
│       │   └── icons/                   # icon-192.png, icon-512.png, icon-512-maskable.png
│       └── src/
│           ├── i18n/                    # next-intl routing & request config
│           ├── middleware.ts            # locale routing & NEXT_LOCALE persistence
│           ├── app/
│           │   ├── manifest.ts          # manifest.webmanifest
│           │   ├── sw.ts                # Serwist Service Worker
│           │   ├── globals.css          # Vibrant Community & Sports CSS tokens (light/dark)
│           │   └── [locale]/
│           │       ├── layout.tsx       # Fonts, ThemeProvider, NextIntlClientProvider, AppShell
│           │       ├── page.tsx         # Home (Welcome Hero + Preview Sports/Cultural cards)
│           │       ├── events/page.tsx  # Placeholder shell
│           │       ├── casual/page.tsx  # Placeholder shell
│           │       ├── directory/page.tsx
│           │       ├── me/page.tsx
│           │       └── offline/page.tsx # Offline fallback
│           └── components/
│               ├── ui/                  # shadcn/ui primitives (button, card, badge, sheet, etc.)
│               └── domain/
│                   ├── app-shell.tsx    # Desktop top bar + Mobile top/bottom bars
│                   ├── sync-status-pill.tsx
│                   ├── sync-drawer.tsx
│                   ├── language-toggle.tsx
│                   ├── theme-toggle.tsx
│                   └── install-pwa-banner.tsx
├── packages/
│   └── api-client/                      # Generated TypeScript OpenAPI client
│       ├── package.json
│       ├── schema.yaml                  # Exported from apps/api
│       └── src/
│           ├── schema.d.ts              # Generated by openapi-typescript
│           └── index.ts                 # Typed openapi-fetch wrapper
├── infra/
│   └── docker/
│       ├── compose.dev.yml              # Caddy (8090), api, web, mailpit (8026) on shared_data_net
│       ├── Caddyfile.dev
│       └── scripts/
│           └── bootstrap-db.ps1         # Idempotent community_db + moc_community role setup
├── pnpm-workspace.yaml
├── .env.example
├── .gitignore
└── justfile                             # db-bootstrap, dev-up, dev-down, api-schema, ci
```

**Structure Decision**: Adopted the monorepo structure defined in `docs/01-architecture.md` and `constitution.md` (`apps/api`, `apps/web`, `packages/api-client`, `infra/docker`, `justfile`) to cleanly separate Django/Python (`uv`) and Next.js/TypeScript (`pnpm` workspaces) while keeping generated API contracts and Docker orchestration co-located in one repository.

## Complexity Tracking

No Constitution violations — table intentionally omitted.
