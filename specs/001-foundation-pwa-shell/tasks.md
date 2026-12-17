# Tasks: Foundation & Bilingual Installable App Shell (Slice 00)

**Input**: Design documents from `/specs/001-foundation-pwa-shell/`  
**Prerequisites**: `plan.md` (required), `spec.md` (required), `research.md`, `data-model.md`, `contracts/health-api.openapi.yaml`, `contracts/pwa-shell-routes.md`, `quickstart.md`

**Tests**: Backend health check tests (`pytest`) and CI verification checks (`just ci`, translation parity, OpenAPI drift) are included because they are explicitly required by `FR-012` and `quickstart.md`.

**Organization**: Tasks are grouped by user story (`US1`–`US5`) to enable independent implementation and testing of each slice increment.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`–`[US5]`) — applied only to user story phases
- Every task includes exact repository file paths

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Initialize monorepo layout, workspace tooling, and base project manifests

- [X] T001 Create root workspace config and git ignore rules in `pnpm-workspace.yaml`, `.gitignore`, and `.env.example` (ports `8090` Caddy, `8026` Mailpit, `community_db`, `moc_community`, Redis DB `/2`)
- [X] T002 [P] Initialize Django 5 + DRF + `drf-spectacular` + `django-redis` + `psycopg[binary]` + `ruff` + `pytest-django` project with `uv` in `apps/api/pyproject.toml` and `apps/api/manage.py`
- [X] T003 [P] Initialize Next.js 15 App Router + TypeScript + Tailwind CSS + `lucide-react` + `next-intl` + `next-themes` + `@serwist/next` project (including `"@moc-community/api-client": "workspace:*"`) in `apps/web/package.json` and `apps/web/tsconfig.json`
- [X] T004 [P] Initialize generated API client package with `openapi-typescript` and `openapi-fetch` in `packages/api-client/package.json` and `packages/api-client/tsconfig.json`
- [X] T005 [P] Configure Python linting and formatting (`ruff`) and `pytest` settings in `apps/api/pyproject.toml`
- [X] T006 [P] Configure ESLint, Prettier/Tailwind, and `shadcn/ui` config in `apps/web/components.json` and `apps/web/eslint.config.mjs`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core backend settings, UI design tokens, base `shadcn/ui` primitives, and local Docker/Caddy proxy that MUST be in place before user stories begin

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [X] T007 Create split Django settings (`base.py`, `dev.py`, `test.py`) connecting to `community_db` and Redis DB `/2` with `drf-spectacular` configuration in `apps/api/config/settings/base.py`, `apps/api/config/settings/dev.py`, and `apps/api/config/settings/test.py`
- [X] T008 [P] Configure base Django URL routing (`/api/schema/`, `/api/docs/`) and WSGI entrypoint in `apps/api/config/urls.py` and `apps/api/config/wsgi.py`
- [X] T009 [P] Define Vibrant Community & Sports CSS color tokens (Light Mode default: Marigold `#EA580C`, Emerald `#059669`, Indigo `#4F46E5`, Stone `#FAFAF9`; Dark Mode tokens + `tabular-nums` utility) in `apps/web/src/app/globals.css`
- [X] T010 [P] Add base `shadcn/ui` primitives (`button`, `card`, `badge`, `sheet`, `separator`) in `apps/web/src/components/ui/button.tsx`, `apps/web/src/components/ui/card.tsx`, `apps/web/src/components/ui/badge.tsx`, `apps/web/src/components/ui/sheet.tsx`, and `apps/web/src/components/ui/separator.tsx`
- [X] T011 [P] Create Dockerfiles and local Docker Compose + Caddy reverse proxy (`localhost:8090` → `web`/`api`, Mailpit `127.0.0.1:8026`, external `shared_data_net`) in `apps/api/Dockerfile`, `apps/web/Dockerfile`, `infra/docker/compose.dev.yml`, and `infra/docker/Caddyfile.dev`
- [X] T012 Configure `ThemeProvider` (`next-themes`, `attribute="class"`, `defaultTheme="light"`, `enableSystem={false}`, persisting `"light" | "dark"` in `localStorage["theme"]`) in `apps/web/src/components/domain/theme-provider.tsx` and scaffold minimal `apps/web/src/app/[locale]/layout.tsx` wrapping children with `ThemeProvider` and `globals.css` so US1 renders independently

**Checkpoint**: Foundation ready — user story implementation can now proceed

---

## Phase 3: User Story 1 - Responsive Community Hub Navigation Shell (Priority: P1) 🎯 MVP

**Goal**: Deliver the responsive Desktop Web (`≥ 1024px`) and Mobile PWA (`< 768px`) navigation chrome, Light/Dark theme toggle, Home page with welcome hero + `"Preview"` Sports/Cultural cards, and branded placeholder shells for all 5 standard routes (`Home`, `Events`, `Casual`, `Directory`, `Profile` — zero `Workspace` link in Slice 00).

**Independent Test**: Open `/` at `1280px` desktop and `390px` mobile viewports, toggle Light/Dark mode and reload, navigate all 5 primary routes verifying zero 404s, zero horizontal overflow, and `≥ 44×44px` mobile touch targets.

### Implementation for User Story 1

- [X] T013 [P] [US1] Implement Light/Dark `ThemeToggle` component (persisting `"light" | "dark"` with default `"light"`) in `apps/web/src/components/domain/theme-toggle.tsx`
- [X] T014 [US1] Implement responsive `AppShell` with sticky Desktop top bar (`≥ 1024px`, `h-16`) and Mobile compact top bar (`h-14`) + sticky 5-tab bottom bar (`< 768px`, `min-h-11` / `≥ 44×44px` hit targets) exposing strictly `Home`, `Events`, `Casual`, `Directory`, and `Profile` in `apps/web/src/components/domain/app-shell.tsx` and mount it in `apps/web/src/app/[locale]/layout.tsx`
- [X] T015 [US1] Implement Home page with vibrant welcome hero banner and sample Sports (Marigold/Emerald) and Cultural (Indigo) cards clearly tagged `"Preview"` in `apps/web/src/app/[locale]/page.tsx`
- [X] T016 [P] [US1] Create branded placeholder shell for Events section in `apps/web/src/app/[locale]/events/page.tsx`
- [X] T017 [P] [US1] Create branded placeholder shell for Casual Play section in `apps/web/src/app/[locale]/casual/page.tsx`
- [X] T018 [P] [US1] Create branded placeholder shell for Community Directory section in `apps/web/src/app/[locale]/directory/page.tsx`
- [X] T019 [P] [US1] Create branded placeholder shell for Profile (`/me`) section in `apps/web/src/app/[locale]/me/page.tsx`

**Checkpoint**: User Story 1 is independently runnable and testable (MVP shell complete)

---

## Phase 4: User Story 2 - Seamless English & Hindi Language Switching (Priority: P1)

**Goal**: Enable instant `en` (default `/...`) ↔ `hi` (`/hi/...`) switching on every screen while preserving the active route, persisting `NEXT_LOCALE`, rendering crisp Devanagari typography (`Noto Sans Devanagari`), and enforcing 100% translation key parity.

**Independent Test**: Toggle `EN` ↔ `हिं` on `/`, `/events`, and `/me` at both `1280px` and `360px` widths, verify URL updates and Devanagari rendering without clipping, and reload to confirm persistence.

### Implementation for User Story 2

- [X] T020 [US2] Configure `next-intl` routing (`locales: ["en", "hi"]`, `defaultLocale: "en"`, `localePrefix: "as-needed"`, unrecognized locale fallback to `"en"`) and middleware (`NEXT_LOCALE` cookie persistence) in `apps/web/src/i18n/routing.ts`, `apps/web/src/i18n/request.ts`, and `apps/web/src/middleware.ts`
- [X] T021 [P] [US2] Create complete English UI translation catalog covering nav, Home hero/preview cards, placeholder shells, offline banner, and Sync Drawer in `apps/web/messages/en.json`
- [X] T022 [P] [US2] Create complete Hindi UI translation catalog with identical key tree (`"प्रीव्यू"` preview tags, bilingual nav, status labels, placeholders) in `apps/web/messages/hi.json`
- [X] T023 [US2] Implement `LanguageToggle` (`EN / हिं`) component preserving the current logical route on switch in `apps/web/src/components/domain/language-toggle.tsx`
- [X] T024 [US2] Enhance `apps/web/src/app/[locale]/layout.tsx` with `Plus Jakarta Sans`, `Inter`, and `Noto Sans Devanagari` (`next/font/google`), `NextIntlClientProvider`, and Devanagari `leading-relaxed` support
- [X] T025 [P] [US2] Add automated `en.json` vs `hi.json` key-tree parity verification script in `apps/web/scripts/check-i18n-parity.mjs`

**Checkpoint**: User Stories 1 and 2 work together seamlessly in English and Hindi across desktop and mobile

---

## Phase 5: User Story 3 - Installable App Experience with Offline Shell (Priority: P1)

**Goal**: Make Community Hub installable as a standalone PWA on mobile & desktop with custom icons and Serwist Service Worker caching so offline reopens render the branded shell cleanly in `< 2s`.

**Independent Test**: Inspect `manifest.webmanifest` and active Service Worker in Chrome DevTools Application panel, trigger offline mode in Network panel, reload `/`, and verify the cached shell loads cleanly without a browser error page.

### Implementation for User Story 3

- [X] T026 [P] [US3] Generate Community Hub PWA app icons (`192×192` PNG, `512×512` PNG, `512×512` maskable PNG) in `apps/web/public/icons/icon-192.png`, `apps/web/public/icons/icon-512.png`, and `apps/web/public/icons/icon-512-maskable.png`
- [X] T027 [P] [US3] Implement Next.js PWA manifest (`name: "Community Hub — Malay Online Classes"`, `short_name: "Community Hub"`, `start_url: "/"`, `display: "standalone"`, `background_color: "#FAFAF9"`, `theme_color: "#EA580C"`) in `apps/web/src/app/manifest.ts`
- [X] T028 [US3] Configure `@serwist/next` plugin and Service Worker precaching the app shell + offline navigation fallback (`/offline`) in `apps/web/next.config.ts` and `apps/web/src/app/sw.ts`
- [X] T029 [P] [US3] Create bilingual offline fallback route for uncached pages in `apps/web/src/app/[locale]/offline/page.tsx`
- [X] T030 [P] [US3] Implement dismissible `InstallPwaBanner` supporting `beforeinstallprompt` and iOS Safari "Add to Home Screen" guidance, mounted on Home in `apps/web/src/components/domain/install-pwa-banner.tsx`

**Checkpoint**: App is installable as a standalone PWA and reopens cleanly offline

---

## Phase 6: User Story 4 - Persistent Connection & Sync Status Indicator (Priority: P2)

**Goal**: Provide a real-time `SyncStatusPill` in the top bar (Green `Synced` / Gray `Offline`), a deduplicated non-blocking offline banner, and an accessible `SyncDrawer` displaying connection state and local shell cache readiness.

**Independent Test**: Toggle DevTools between Online and Offline rapidly across pages; verify the pill updates instantaneously, at most one offline banner renders, and clicking the pill opens/closes the drawer without losing scroll position.

### Implementation for User Story 4

- [X] T031 [US4] Implement `useConnectionStatus` hook tracking `is_online` (`navigator.onLine` + `online`/`offline` events), `shell_cached` (`navigator.serviceWorker.controller`), `pending_count` (`0` in Slice 00), and `last_checked_at` (ISO-8601) with deduplicated flapping handling in `apps/web/src/hooks/use-connection-status.ts`
- [X] T032 [P] [US4] Implement `SyncStatusPill` button (Green Emerald `Synced` when online, Stone Gray `Offline` when offline, keyboard-accessible) in `apps/web/src/components/domain/sync-status-pill.tsx`
- [X] T033 [P] [US4] Implement `SyncDrawer` using `shadcn/ui` `Sheet` showing live connection status, local shell cache status, pending outbox count (`0`), and manual status refresh (importing `HealthStatusResponse` type from `@moc-community/api-client` to verify workspace linking) in `apps/web/src/components/domain/sync-drawer.tsx`
- [X] T034 [US4] Wire `SyncStatusPill`, `SyncDrawer`, and single non-blocking offline reassurance banner into `apps/web/src/components/domain/app-shell.tsx`

**Checkpoint**: Persistent connection & offline reassurance UX is live across all viewports

---

## Phase 7: User Story 5 - Isolated Service Health & Operator Readiness Verification (Priority: P2)

**Goal**: Expose `GET /api/v1/health/` checking `community_db` (`SELECT 1`) and Redis DB `/2` (`PING`), generate the typed `packages/api-client` from `drf-spectacular` OpenAPI schema, and provide `just` recipes (`db-bootstrap`, `dev-up`, `dev-down`, `api-schema`, `health`) for isolated local bootstrapping.

**Independent Test**: Run `just db-bootstrap` and `just dev-up` alongside sibling services, request `GET http://localhost:8090/api/v1/health/` (expect `200` healthy), open `/api/docs/`, and run `pytest` verifying `503` unhealthy behavior when DB or Redis fails.

### Tests for User Story 5 ⚠️

- [X] T035 [P] [US5] Write contract & unit tests for `GET /api/v1/health/` (`200` healthy, `503` database error, `503` cache error, zero credentials leaked) in `apps/api/core/tests/test_health.py`

### Implementation for User Story 5

- [X] T036 [US5] Implement `HealthStatusSerializer` (`status: "healthy" | "unhealthy"`, `service: "moc-community-api"`, `version`, `timestamp`, `checks.database: "ok" | "error"`, `checks.cache: "ok" | "error"`) in `apps/api/core/serializers.py`
- [X] T037 [US5] Implement `HealthCheckView` (`GET /api/v1/health/`, `SELECT 1` on `community_db`, `PING` on Redis DB `/2`, HTTP `200` when healthy / `503` when unhealthy, `@extend_schema` annotations) and wire route in `apps/api/core/views.py` and `apps/api/config/urls.py`
- [X] T038 [US5] Export OpenAPI schema (`apps/api/manage.py spectacular --file ../../packages/api-client/schema.yaml`) and generate typed `openapi-typescript` + `openapi-fetch` client in `packages/api-client/schema.yaml`, `packages/api-client/src/schema.d.ts`, and `packages/api-client/src/index.ts`
- [X] T039 [P] [US5] Create idempotent Postgres hub bootstrap script (creates role `moc_community` and database `community_db` on `shared_data_net`, runs Django migrations) in `infra/docker/scripts/bootstrap-db.ps1`
- [X] T040 [US5] Create operator `justfile` with `db-bootstrap`, `dev-up`, `dev-down`, `api-schema`, and `health` recipes in `justfile`

**Checkpoint**: Backend health check, OpenAPI docs, generated TypeScript client, and isolated local stack work end-to-end

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Unified CI quality gate, accessibility/responsive verification, and full `quickstart.md` validation

- [X] T041 Add unified `ci` recipe in `justfile` executing `ruff check`/`format --check`, `pytest`, OpenAPI schema & `packages/api-client` drift check, `en.json`/`hi.json` key parity check, `eslint`, `tsc --noEmit`, and `pnpm --filter web build`
- [X] T042 [P] Verify WCAG 2.1 AA contrast (`≥ 4.5:1`) in Light & Dark modes and `360px` Hindi mobile layout without clipping or horizontal overflow across `apps/web/src/components/domain/app-shell.tsx` and `apps/web/src/app/[locale]/page.tsx`
- [X] T043 [P] Update root `README.md` status note and quickstart commands to reflect Slice 00 readiness in `README.md`
- [X] T044 Run full `specs/001-foundation-pwa-shell/quickstart.md` validation checklist and confirm `just ci` exits with code `0`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 — **BLOCKS** all user stories (`US1`–`US5`).
- **Phase 3 (`US1` — P1 MVP)**, **Phase 4 (`US2` — P1)**, **Phase 5 (`US3` — P1)**, **Phase 6 (`US4` — P2)**, **Phase 7 (`US5` — P2)**: All depend on Phase 2.
  - `US5` (Backend Health + `packages/api-client` + `justfile`) is completely independent of `US1`–`US4` and can run in parallel with all frontend stories.
  - Within frontend stories, recommended sequence is `US1` → `US2` → `US3` → `US4` (as `US2`–`US4` plug into `AppShell` and `[locale]/layout.tsx`).
- **Phase 8 (Polish)**: Depends on Phases 3–7 completion.

### Parallel Opportunities

- **Setup**: `T002`, `T003`, `T004`, `T005`, `T006` can run in parallel after `T001`.
- **Foundational**: `T008`, `T009`, `T010`, `T011` can run in parallel once `T007` starts.
- **US1**: `T016`, `T017`, `T018`, `T019` (all 4 placeholder pages) + `T013` (`ThemeToggle`) can run in parallel.
- **US2**: `T021` (`en.json`), `T022` (`hi.json`), and `T025` (parity script) can run in parallel.
- **US3**: `T026` (icons), `T027` (`manifest.ts`), `T029` (`offline/page.tsx`), and `T030` (`InstallPwaBanner`) can run in parallel.
- **US4**: `T032` (`SyncStatusPill`) and `T033` (`SyncDrawer`) can run in parallel after `T031`.
- **US5**: `T035` (tests) and `T039` (`bootstrap-db.ps1`) can run in parallel with `US1`–`US4`.

---

## Parallel Example: User Story 1 & User Story 5 Together

```text
# Frontend Track (US1):
Task: "T013 [P] [US1] Implement Light/Dark ThemeToggle in apps/web/src/components/domain/theme-toggle.tsx"
Task: "T016 [P] [US1] Create Events placeholder shell in apps/web/src/app/[locale]/events/page.tsx"
Task: "T017 [P] [US1] Create Casual placeholder shell in apps/web/src/app/[locale]/casual/page.tsx"

# Backend/Infra Track (US5) in parallel:
Task: "T035 [P] [US5] Write health check tests in apps/api/core/tests/test_health.py"
Task: "T039 [P] [US5] Create Postgres hub bootstrap script in infra/docker/scripts/bootstrap-db.ps1"
```

---

## Implementation Strategy

### MVP First (User Story 1 + User Story 5)
1. Complete **Phase 1 (Setup)** and **Phase 2 (Foundational)**.
2. Deliver **Phase 3 (`US1`)** for the responsive Desktop/Mobile shell + `"Preview"` Home page and **Phase 7 (`US5`)** for the bootable isolated stack + `/api/v1/health/`.
3. Validate independently before layering `US2` (Bilingual), `US3` (Installable Offline PWA), and `US4` (Sync Pill & Drawer).

### Full Slice 00 Incremental Delivery
- Complete Phases 1 → 2 → 3 (`US1`) → 4 (`US2`) → 5 (`US3`) → 6 (`US4`) → 7 (`US5`) → 8 (Polish & `just ci`).
- Stop at each phase checkpoint to verify the story independently before advancing.

---

## Phase 9: Convergence

**Purpose**: Close remaining partial gaps identified by `/speckit-converge` against Slice 00 spec, plan, contracts, and tasks

- [X] T045 Update `infra/docker/scripts/bootstrap-db.ps1` (or `justfile` `db-bootstrap` recipe) to run Django baseline migrations on `community_db` after database creation per `T039` / `quickstart.md` (partial)
- [X] T046 Add a `/hi` pathname matcher in `apps/web/src/app/sw.ts` so Hindi offline document fallbacks serve `/hi/offline` before falling back to `/offline` per `FR-004` / `FR-007` / `contracts/pwa-shell-routes.md` (partial)
