# Phase 0 Research & Technical Decisions: Slice 00 (Foundation & Bilingual PWA Shell)

**Feature**: `001-foundation-pwa-shell`  
**Date**: 2026-12-18

---

## 1. Frontend Workspace & Package Manager

- **Decision**: Use `pnpm` workspaces (`pnpm-workspace.yaml`) managing `apps/web` and `packages/api-client`.
- **Rationale**: `pnpm` is already installed in the local toolchain, handles monorepo workspace linking (`@moc-community/api-client`) deterministically, and avoids duplicate `node_modules` installs across apps and packages.
- **Alternatives considered**:
  - `npm` workspaces — slower installs and less strict dependency isolation.
  - `yarn` — not installed locally and unnecessary overhead.

## 2. Bilingual Routing & Locale Persistence (`en` / `hi`)

- **Decision**: Use `next-intl` with Next.js App Router dynamic `[locale]` segment and `localePrefix: "as-needed"` (`defaultLocale: "en"`, `locales: ["en", "hi"]`), backed by `NEXT_LOCALE` cookie persistence.
- **Rationale**: Serves clean default English URLs (`/`, `/events`, `/casual`, `/directory`, `/me`) and Hindi URLs (`/hi`, `/hi/events`, `/hi/casual`, `/hi/directory`, `/hi/me`) matching Constitution Principle V and `docs/06-information-architecture-ui.md`. Preserves the active route when toggling `EN / हिं` and remembers the user's choice across reloads.
- **Alternatives considered**:
  - Client-only `i18next` without URL locale prefixes — breaks shareable Hindi links and SSR metadata.
  - `localePrefix: "always"` (`/en/...`) — deviates from the established `malay-online-classes` URL convention.

## 3. UI Design System, Components & Light/Dark Theme

- **Decision**: Use Tailwind CSS + `shadcn/ui` (Radix UI primitives) + `lucide-react` icons + `next-themes` (`defaultTheme="light"`, `enableSystem={false}`, `attribute="class"`) + `next/font/google` (`Plus Jakarta Sans`, `Inter`, `Noto Sans Devanagari`).
- **Rationale**: Directly implements `docs/09-ui-design-system.md` and the Slice 00 clarification requiring Light Mode default with a persisted on-device Dark Mode toggle. `Noto Sans Devanagari` guarantees crisp Hindi rendering without matra clipping, and `shadcn/ui` provides accessible WCAG AA components with zero vendor lock-in.
- **Alternatives considered**:
  - MUI / Chakra UI — heavier runtime footprint and harder to keep consistent with Tailwind utility tokens.
  - Plain Tailwind without Radix primitives — requires manually re-implementing focus traps and ARIA semantics for the Sync Drawer (`Sheet`) and dropdowns.

## 4. Installable PWA & Offline App Shell Caching

- **Decision**: Use Next.js App Router `app/manifest.ts` for `manifest.webmanifest` (Marigold `#EA580C` theme color, `#FAFAF9` background, standalone display mode, `192x192` and `512x512` PNG + maskable icons) paired with `@serwist/next` (`serwist`) Service Worker precaching the app shell and static assets with network-first + cache-fallback navigation for core shell routes.
- **Rationale**: `Serwist` is the actively maintained successor to `next-pwa` for Next.js App Router, integrates cleanly with Webpack/Next builds, and satisfies Constitution Principle IV and SC-003/SC-004 (reliable offline reopen < 2s after first online load).
- **Alternatives considered**:
  - Legacy `next-pwa` — unmaintained and incompatible with modern Next.js App Router builds.
  - Hand-written vanilla `sw.js` — error-prone cache invalidation when Next.js hashed chunk filenames change on rebuild.

## 5. Backend API, Health Endpoint & Typed Client Generation

- **Decision**: Use Python 3.12+ managed by `uv` in `apps/api` with Django 5.x, Django REST Framework, `django-redis`, `psycopg[binary]`, and `drf-spectacular`. Export OpenAPI 3.1 schema via `manage.py spectacular --file schema.yaml` and generate typed TypeScript definitions + fetch client in `packages/api-client` using `openapi-typescript` + `openapi-fetch`.
- **Rationale**: Matches Constitution Principle VI and `malay-online-classes`. `openapi-typescript` + `openapi-fetch` is ultra-lightweight, zero-runtime-bloat, and catches frontend/backend contract drift during `just ci`.
- **Alternatives considered**:
  - `openapi-generator-cli` (Java) — requires JVM in dev/CI and produces verbose boilerplate.
  - Hand-written TypeScript interfaces — violates Constitution Principle VI (typed generated client required).

## 6. Local Infrastructure, Hub Sharing & Isolation

- **Decision**: Configure `infra/docker/compose.dev.yml` + `infra/docker/Caddyfile.dev` routing `http://localhost:8090`:
  - `/api/*`, `/admin/*`, `/accounts/*` → `api` container (`Django` on internal port `8000`)
  - `/*` → `web` container (`Next.js` on internal port `3000`)
  - Attach `api` to external Docker network `shared_data_net` connecting to central PostgreSQL (`community_db` / role `moc_community`) and central Redis (DB `/2` for cache, `/3` reserved for Celery broker).
  - Run Mailpit in dev on `127.0.0.1:8026` (UI) so it never collides with `malay-online-classes` (`8080` Caddy, `8025` Mailpit).
  - Provide a `justfile` with `db-bootstrap`, `dev-up`, `dev-down`, `api-schema`, `ci`, and `health` recipes.
- **Rationale**: Zero extra database containers on the home server/dev PC, full data and port isolation from `malay-online-classes`, and single-command operator workflow (SC-006).
- **Alternatives considered**:
  - Bundling dedicated Postgres/Redis containers inside `moc-community` — violates Constitution Principle VI and duplicates memory usage on the home server.

## 7. Verification & CI Gates (`just ci`)

- **Decision**: Implement `just ci` to run:
  1. Backend lint & format check (`ruff check`, `ruff format --check`) + unit/integration tests (`pytest` covering `/api/v1/health/` healthy + degraded DB/Redis failure modes).
  2. OpenAPI schema & `packages/api-client` drift check.
  3. Frontend lint (`eslint`), TypeScript typecheck (`tsc --noEmit`), and production build (`pnpm --filter web build`, verifying Serwist SW generation and `next-intl` message keys parity between `en.json` and `hi.json`).
- **Rationale**: Guarantees fast, deterministic verification of FR-001 through FR-012 on every slice before merging.
- **Alternatives considered**:
  - Manual ad-hoc checks — misses locale key mismatches and schema drift.
