# Tasks: Public Showcase, WhatsApp Sharing & Production Deployment (Slice 05)

**Input**: Design documents from `/specs/006-public-showcase-prod-deploy/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/public-metadata-and-ops.md`, `quickstart.md`

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (`US1`, `US2`, `US3`, `US4`)
- Exact file paths are included in every task description.

---

## Phase 1: Setup (Shared Dependencies & Assets)

**Purpose**: Add production Python WSGI/static dependencies and generate the static 1200×630 branded WhatsApp/OG preview graphic.

- [X] T001 Add `gunicorn>=23.0,<24.0` and `whitenoise>=6.8,<7.0` to `apps/api/pyproject.toml` and update `apps/api/uv.lock` via `uv lock`
- [X] T002 [P] Bump `API_VERSION` and `SPECTACULAR_SETTINGS["VERSION"]` to `"1.0.0"` and set `STATIC_ROOT = BASE_DIR / "staticfiles"` in `apps/api/config/settings/base.py`
- [X] T003 [P] Generate the static branded 1200×630 **Panch Bhattmewara Samaj** Open Graph preview PNG (Marigold `#EA580C` → Amber gradient, `PB` emblem, bilingual community branding) at `apps/web/public/og-default.png`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core bilingual i18n keys and root `metadataBase` + default Open Graph metadata shared across all public routes.

**⚠️ CRITICAL**: Complete before starting User Story phases.

- [X] T004 Add bilingual Share, Open Graph fallback, and unified Sports + Cultural showcase translation keys (100% key parity) to `apps/web/messages/en.json` and `apps/web/messages/hi.json`
- [X] T005 Configure `metadataBase` from `NEXT_PUBLIC_SITE_URL` (default `https://community.malayonlineclasses.in`), default Open Graph (`siteName`, `locale` `en_IN`/`hi_IN`, `/og-default.png` 1200×630), and `twitter` (`summary_large_image`) metadata in `apps/web/src/app/[locale]/layout.tsx`

**Checkpoint**: Shared dependencies, OG image, i18n keys, and root `metadataBase` are ready.

---

## Phase 3: User Story 1 - Share Public Events & Results on WhatsApp and Social Apps (Priority: P1) 🎯 MVP

**Goal**: Every public route (`/`, `/events`, `/events/[slug]`, `/events/[slug]/[moduleSlug]`, `/casual`) in English and Hindi emits accurate, zero-PII, draft-safe Open Graph metadata in SSR HTML and offers a one-tap offline-safe Share control (native share / copy link / WhatsApp).

**Independent Test**: Fetch raw SSR HTML of `/`, `/hi`, `/events`, `/events/<published-slug>`, `/events/<published-slug>/<module-slug>`, `/casual`, and a draft/missing slug; verify `og:title` (≤ 70 chars), `og:description` (≤ 160 chars), `og:image` (`/og-default.png`), `og:locale` (`en_IN`/`hi_IN`), zero PII/draft leakage, and functional `ShareButton`.

### Implementation for User Story 1

- [X] T006 [P] [US1] Implement server-side zero-PII Open Graph metadata builder (`truncateWordSafe` ≤ 70 chars title / ≤ 160 chars description, canonical URL builder, `en_IN`/`hi_IN` locale mapping, safe 3s-timeout `fetch` to public `GET /api/v1/festivals/{slug}/` and `GET /api/v1/festivals/{slug}/modules/{moduleSlug}/` via `INTERNAL_API_BASE_URL` defaulting to `http://api:8000` inside Docker with generic fallback on 404/draft/error) in `apps/web/src/lib/seo/metadata.ts`
- [X] T007 [P] [US1] Create offline-safe bilingual `ShareButton` component (native `navigator.share` when available, clipboard copy with 2.5s localized confirmation, and direct `https://wa.me/?text=...` WhatsApp share action) in `apps/web/src/components/domain/ShareButton.tsx`
- [X] T008 [US1] Split `apps/web/src/app/[locale]/page.tsx` into Server Component `page.tsx` (exporting `generateMetadata()` for `/` and `/hi`) and client component `apps/web/src/app/[locale]/HomePageClient.tsx`
- [X] T009 [P] [US1] Split `apps/web/src/app/[locale]/events/page.tsx` into Server Component `page.tsx` (exporting `generateMetadata()` for `/events` and `/hi/events`) and client component `apps/web/src/app/[locale]/events/EventsListClient.tsx`
- [X] T010 [P] [US1] Split `apps/web/src/app/[locale]/events/[slug]/page.tsx` into Server Component `page.tsx` (exporting dynamic `generateMetadata()` for published festivals with draft-safe fallback) and client component `apps/web/src/app/[locale]/events/[slug]/FestivalHubClient.tsx`
- [X] T011 [P] [US1] Split `apps/web/src/app/[locale]/events/[slug]/[moduleSlug]/page.tsx` into Server Component `page.tsx` (exporting dynamic `generateMetadata()` for published modules with draft-safe fallback) and client component `apps/web/src/app/[locale]/events/[slug]/[moduleSlug]/ModuleDetailClient.tsx`
- [X] T012 [P] [US1] Split `apps/web/src/app/[locale]/casual/page.tsx` into Server Component `page.tsx` (exporting `generateMetadata()` for `/casual` and `/hi/casual`) and client component `apps/web/src/app/[locale]/casual/CasualPageClient.tsx`
- [X] T013 [US1] Integrate `ShareButton` into the header/hero action bars of `apps/web/src/app/[locale]/HomePageClient.tsx`, `apps/web/src/app/[locale]/events/[slug]/FestivalHubClient.tsx`, `apps/web/src/app/[locale]/events/[slug]/[moduleSlug]/ModuleDetailClient.tsx`, and `apps/web/src/app/[locale]/casual/CasualPageClient.tsx`

**Checkpoint**: All 5 public routes emit WhatsApp-friendly SSR OG tags in `en` and `hi` and provide one-tap Share + WhatsApp controls.

---

## Phase 4: User Story 2 - Live Public Production Site & Isolated Coexistence (Priority: P1)

**Goal**: Deliver hardened, fail-fast production Django settings, production Docker images, isolated loopback Caddyfile + Compose stack (`127.0.0.1:8091` behind host proxy / Cloudflare Tunnel), `/etc/moc-community/prod.env` template, and production Google Sign-In runbook.

**Independent Test**: Run `pytest core/tests/test_prod_settings.py` (verifying fail-fast on missing/weak `DJANGO_SECRET_KEY`, `DEBUG=False`, `SECURE_PROXY_SSL_HEADER`, secure cookies, and zero-PII public API responses) and `docker compose -f infra/docker/compose.prod.yml config` (validating isolated network/port/volume config).

### Tests for User Story 2

- [X] T014 [P] [US2] Write automated tests verifying fail-fast `ImproperlyConfigured` on missing/weak/dev `DJANGO_SECRET_KEY` and empty/wildcard `DJANGO_ALLOWED_HOSTS`, `DEBUG=False`, `SECURE_PROXY_SSL_HEADER`, secure session/CSRF cookies, and zero-PII/zero-draft public festival & module API responses in `apps/api/core/tests/test_prod_settings.py`

### Implementation for User Story 2

- [X] T015 [US2] Create hardened production Django settings (`DEBUG=False`, fail-fast `DJANGO_SECRET_KEY` ≥ 32 chars & non-dev, strict `DJANGO_ALLOWED_HOSTS`, `SECURE_PROXY_SSL_HEADER`, `USE_X_FORWARDED_HOST=True`, `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`, `CSRF_TRUSTED_ORIGINS`, `CORS_ALLOWED_ORIGINS`, `ACCOUNT_DEFAULT_HTTP_PROTOCOL="https"`, `WhiteNoiseMiddleware` + compressed static storage, HSTS/nosniff/DENY) in `apps/api/config/settings/prod.py`
- [X] T016 [P] [US2] Create production multi-worker Gunicorn container image (`uv sync --no-dev`, `collectstatic --noinput`, non-root user, healthcheck) in `apps/api/Dockerfile.prod`
- [X] T017 [P] [US2] Create multi-stage Next.js production container image (copying `pnpm-workspace.yaml`, `pnpm-lock.yaml` if present, and workspace `package.json` files; running `pnpm install --frozen-lockfile` when lockfile is present, `NEXT_PUBLIC_SITE_URL`/`NEXT_PUBLIC_API_BASE_URL` build args, `pnpm build` with Serwist `/sw.js`, `pnpm start` on port 3000, healthcheck) in `apps/web/Dockerfile.prod`
- [X] T018 [P] [US2] Create hardened production reverse proxy config (listening on `:80` behind host proxy/Cloudflare Tunnel, HSTS, CSP compatible with Next.js + Serwist `/sw.js` + `/media/*` + Google OAuth, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, read-only `/srv/media` serving, `no-cache` for `/sw.js`) in `infra/docker/Caddyfile.prod`
- [X] T019 [US2] Create isolated production Compose stack (`env_file: ${MOC_COMMUNITY_ENV_FILE:-/etc/moc-community/prod.env}`, Caddy bound to `127.0.0.1:${CADDY_PROD_HTTP_PORT:-8091}:80`, `web` configured with `INTERNAL_API_BASE_URL=http://api:8000`, `api` on `shared_data_net` + `moc_community_prod_net`, `moc_community_media` volume shared read-only with Caddy, healthchecks, `restart: unless-stopped`) in `infra/docker/compose.prod.yml`
- [X] T020 [P] [US2] Create documented `/etc/moc-community/prod.env` secrets template (zero real credentials; covers domain, `DJANGO_SECRET_KEY`, `community_db`, Redis `/2`/`/3`, Brevo SMTP, Google OAuth, `CADDY_PROD_HTTP_PORT=8091`) in `infra/docker/prod.env.example`
- [X] T021 [P] [US2] Write production Google Sign-In configuration runbook (`https://community.malayonlineclasses.in` origin, `https://community.malayonlineclasses.in/accounts/google/login/callback/` redirect URI, minimal `openid`/`email`/`profile` scopes) in `docs/runbooks/google-oauth-prod.md`

**Checkpoint**: Production settings, Dockerfiles, Compose stack, hardened Caddyfile, secrets template, and Google OAuth runbook are complete and verified.

---

## Phase 5: User Story 3 - Polished Bilingual Public Community Showcase (Priority: P2)

**Goal**: Unify the public Home and Festival Hub views so both Sports/Games and Cultural/Community activities are showcased cleanly in English and Hindi across desktop (`≥ 1024px`) and mobile (`< 768px`).

**Independent Test**: Load `/` and `/hi` and `/events/<slug>` on desktop and mobile viewports; verify both sports presets (Marigold badges) and cultural presets (Royal Indigo badges) appear on Home, Festival Hub cleanly labels both Sports and Cultural modules, and 100% of labels switch between English and Hindi.

### Implementation for User Story 3

- [X] T022 [P] [US3] Polish `apps/web/src/app/[locale]/HomePageClient.tsx` to showcase both Sports/Games (`LOCAL_GAME_PRESETS`) and Cultural/Community (`LOCAL_CULTURAL_PRESETS` with Royal Indigo cultural styling) in the quick activities strip, alongside featured festival hero and live activity cards
- [X] T023 [P] [US3] Polish `apps/web/src/app/[locale]/events/[slug]/FestivalHubClient.tsx` to display inclusive Sports & Cultural section heading/counts and cleanly distinguish Sports vs. Cultural/Participation modules alongside `OfflineFestivalButton` and `ShareButton`

**Checkpoint**: Public showcase unifies Sports and Cultural modules seamlessly in `en` and `hi`.

---

## Phase 6: User Story 4 - Production Backup, Restore & Launch Verification (Priority: P2)

**Goal**: Provide standalone, integrity-verified backup & restore scripts (Linux Bash + Windows PowerShell) with 14-day default rolling retention for `community_db` and `moc_community_media`, plus a complete production deployment and post-launch smoke-test runbook.

**Independent Test**: Run `.\infra\docker\scripts\backup.ps1` locally against the running `community_db` and `moc_community_media` volume and verify timestamped `.dump` and `.tar.gz` archives are created, non-empty, and pass integrity checks without touching sibling databases.

### Implementation for User Story 4

- [X] T024 [P] [US4] Create standalone Linux backup script (`set -euo pipefail`, `pg_dump -Fc` for `community_db`, `tar -czf` for `moc_community_media`, automatic `pg_restore --list` & `tar -tzf` integrity verification, configurable `BACKUP_RETENTION_DAYS=14` pruning) in `infra/docker/scripts/backup.sh`
- [X] T025 [P] [US4] Create standalone Linux restore script (`set -euo pipefail`, requires explicit `--confirm` flag, restores only `community_db` and `moc_community_media` from a specified timestamped archive set without touching sibling DBs) in `infra/docker/scripts/restore.sh`
- [X] T026 [P] [US4] Create standalone Windows PowerShell backup script (matching `backup.sh` semantics for local verification with `$ErrorActionPreference = "Stop"`, archive verification, and rolling retention) in `infra/docker/scripts/backup.ps1`
- [X] T027 [P] [US4] Create standalone Windows PowerShell restore script (matching `restore.sh` semantics with mandatory `-ConfirmRestore` switch) in `infra/docker/scripts/restore.ps1`
- [X] T028 [P] [US4] Write complete production deployment, Cloudflare Tunnel / host reverse proxy mapping, nightly backup cron setup, and post-launch smoke-test checklist (HTTPS, security headers, WhatsApp OG preview, Android/iOS PWA install, Google & Email OTP login, offline-to-online sync) in `docs/runbooks/production-deployment.md`
- [X] T029 [US4] Add `prod-config` (validates `infra/docker/compose.prod.yml` using `infra/docker/prod.env.example`) and `backup-local` convenience recipes to `justfile`

**Checkpoint**: Backup/restore scripts and production launch runbooks are complete and locally verified.

---

## Phase 7: Polish & Cross-Cutting Verification

**Purpose**: Final schema regeneration, full CI gate, live Docker SSR OG/privacy verification, and Compose/backup smoke test.

- [X] T030 Regenerate OpenAPI schema (`v1.0.0`) and `packages/api-client/src/schema.d.ts` via `just api-schema` and verify 0 `drf-spectacular` warnings/errors
- [X] T031 Run full `just ci` (`ruff check`, `ruff format --check`, `pytest`, `drf-spectacular`, `api-client typecheck`, `check:i18n`, `eslint`, `tsc --noEmit`, `next build` with Serwist `/sw.js`) and fix any issues
- [X] T032 Run live verification per `specs/006-public-showcase-prod-deploy/quickstart.md`: validate `just prod-config`, run `backup.ps1` against local Docker `community_db` + `moc_community_media`, verify `restore.ps1` exits non-zero when `-ConfirmRestore` is omitted (non-destructive safety-guard check), and verify SSR Open Graph tags + `/og-default.png` (`200 OK`) on running dev stack (`http://localhost:8090` for `/` and `/hi`)

---

## Dependencies & Execution Order

### Phase Dependencies
- **Phase 1 (Setup)**: Starts immediately (`T001`–`T003` can run in parallel).
- **Phase 2 (Foundational)**: `T004`–`T005` depend on `T003` (`/og-default.png` exists) and block US1 & US3.
- **Phase 3 (US1 — P1 MVP)** & **Phase 4 (US2 — P1)** & **Phase 6 (US4 — P2)**: Can proceed in parallel after Phase 2.
- **Phase 5 (US3 — P2)**: Depends on `T008` and `T010` (extracted `HomePageClient.tsx` and `FestivalHubClient.tsx`).
- **Phase 7 (Polish)**: Runs after all user stories are complete (`T030` → `T031` → `T032`).

### Parallel Opportunities
- Setup: `T001`, `T002`, `T003` in parallel.
- US1: `T006` + `T007` in parallel, then `T008`–`T012` in parallel, then `T013`.
- US2: `T014`, `T016`, `T017`, `T018`, `T020`, `T021` in parallel; `T015` before `T019`.
- US3: `T022` + `T023` in parallel.
- US4: `T024`, `T025`, `T026`, `T027`, `T028` in parallel, then `T029`.

---

## Implementation Strategy

1. **MVP First (US1 + US2)**: Deliver WhatsApp SSR OG metadata + ShareButton (`US1`) and hardened production deployment (`US2`) first.
2. **Polish & Operations (US3 + US4)**: Unify Sports & Cultural public showcase (`US3`) and add verified backup/restore scripts & launch runbooks (`US4`).
3. **Final Verification (Phase 7)**: Run `just api-schema`, `just ci`, `just prod-config`, `backup.ps1`, and live SSR OG curl checks.

---

## Phase 8: Convergence

- [X] T033 Preserve active locale prefix (`/hi/...` when viewing in Hindi) inside `apps/web/src/components/domain/ShareButton.tsx` (using `useLocale()` from `next-intl`) whenever an explicit `path` prop is supplied so sharing a featured festival from `/hi` preserves the Hindi route per `US1/AC3` (`partial`)
