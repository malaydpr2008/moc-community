# Implementation Plan: Public Showcase, WhatsApp Sharing & Production Deployment (Slice 05)

**Branch**: `006-public-showcase-prod-deploy` | **Date**: 2026-12-18 | **Spec**: [spec.md](file:///z:/moc-community/specs/006-public-showcase-prod-deploy/spec.md)
**Input**: Feature specification from `specs/006-public-showcase-prod-deploy/spec.md`

## Summary

Slice 05 delivers the production launch and public-sharing polish for **Panch Bhattmewara Samaj** (`https://community.malayonlineclasses.in`):
1. **WhatsApp-Friendly Open Graph Metadata & Share Controls**: Refactor public showcase routes (`/`, `/events`, `/events/[slug]`, `/events/[slug]/[moduleSlug]`, `/casual`) into Server Component `page.tsx` wrappers exporting `generateMetadata()` around existing offline-first `"use client"` components, add a static 1200×630 branded `public/og-default.png`, and add a bilingual offline-safe `ShareButton` (native share / copy link / direct WhatsApp share).
2. **Polished Bilingual Public Showcase**: Unify the Home and Festival Hub views to highlight both Sports/Games and Cultural/Participation activities with clear badges and 100% `en`/`hi` parity.
3. **Hardened Production Stack & Isolated Coexistence**: Add `config/settings/prod.py` (fail-fast secret/host checks, Gunicorn + WhiteNoise, secure cookies, `SECURE_PROXY_SSL_HEADER`), `apps/api/Dockerfile.prod`, `apps/web/Dockerfile.prod`, `infra/docker/compose.prod.yml`, `infra/docker/Caddyfile.prod` (bound to `127.0.0.1:8091` behind host proxy / Cloudflare Tunnel with strict CSP/HSTS/security headers), and `infra/docker/prod.env.example`.
4. **Standalone Backups & Production Runbooks**: Add Bash + PowerShell backup/restore scripts for `community_db` and `moc_community_media` (14-day default rolling retention + integrity checks), plus `docs/runbooks/google-oauth-prod.md` and `docs/runbooks/production-deployment.md`.

## Technical Context

**Language/Version**: Python 3.12 (`apps/api`), TypeScript 5 / Node 22 (`apps/web`, `packages/api-client`)
**Primary Dependencies**: Django 5.1+, DRF, `drf-spectacular`, `django-allauth`, `gunicorn`, `whitenoise`, `pillow`; Next.js 15 App Router, React 19, Tailwind CSS, `next-intl`, `Dexie.js` v4, `Serwist`
**Storage**: PostgreSQL (`community_db` on `shared_data_net`), Redis (DB `/2` cache, `/3` broker), Docker volume `moc_community_media`, IndexedDB (`moc_community_local`)
**Testing**: `pytest` + `pytest-django`, `ruff`, `drf-spectacular` schema check, `pnpm check:i18n`, `eslint`, `tsc --noEmit`, `next build`, `docker compose config`
**Target Platform**: Linux home server (Docker Compose behind existing host reverse proxy / Cloudflare Tunnel) + Windows local dev; Desktop Web (`≥ 1024px`) & Installable Mobile PWA (`< 768px`, Android & iOS Safari)
**Project Type**: Full-stack monorepo (`apps/api`, `apps/web`, `packages/api-client`, `infra/docker`, `docs`)
**Performance Goals**: Instant WhatsApp crawler OG responses (< 200ms with 60s SSR metadata cache & static 1200×630 PNG), zero client hydration regressions
**Constraints**: Zero port 80/443 or DB/Redis/media collision with `malay-online-classes`; zero PII or unpublished drafts in public pages/OG tags; zero real secrets committed to Git
**Scale/Scope**: Single-community festival portal (~100–2,000 members, 1–5 concurrent festivals)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Compliance | Verification |
|-----------|------------|--------------|
| **I. Offline-First & Conflict-Audited Sync** | ✅ Pass | Server `page.tsx` wrappers delegate rendering to existing Dexie.js `"use client"` components; `ShareButton` works offline; `/sw.js` served with `no-cache` in `Caddyfile.prod` and allowed by CSP `worker-src 'self'`. |
| **II. Privacy by Default & Scoped RBAC** | ✅ Pass | `generateMetadata()` calls only public unauthenticated endpoints (`is_published=True`, zero PII); unpublished drafts return 404 → generic fallback; automated tests assert zero PII/draft leakage. |
| **III. Template-Driven Extensibility** | ✅ Pass | Public Home & Festival Hub showcase both Sports (`SETS_POINTS`/`WIN_DRAW_LOSS`/`CRICKET_INNINGS`/`GENERIC_SCORE`) and Cultural (`JUDGE_RUBRIC`/`PARTICIPATION`) presets dynamically. |
| **IV. Dual-Experience Responsive Web + PWA** | ✅ Pass | Responsive Share actions and unified showcase work cleanly on Desktop (`≥ 1024px`) and Mobile PWA (`< 768px`); CSP permits PWA manifest, icons, and Service Worker. |
| **V. Inclusive Participation & Bilingual Parity** | ✅ Pass | 100% `en` / `hi` translation parity for all OG fallbacks, showcase labels, and share feedback (`check:i18n`); user-entered titles rendered verbatim. |
| **VI. Isolated Coexistence & Typed API Contracts** | ✅ Pass | Production stack binds loopback `127.0.0.1:8091` behind existing host proxy / Cloudflare Tunnel, uses `community_db`, Redis `/2`/`/3`, and `moc_community_media`; `/etc/moc-community/prod.env` stays out of Git; OpenAPI schema bumped to `1.0.0` with 0 warnings. |

*Post-Design Re-Check*: All 6 principles pass with zero violations or exceptions.

## Project Structure

### Documentation (this feature)

```text
specs/006-public-showcase-prod-deploy/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── public-metadata-and-ops.md
├── checklists/
│   └── requirements.md
└── tasks.md             # Created by /speckit-tasks
```

### Source Code (repository root)

```text
apps/api/
├── pyproject.toml                       # Add gunicorn, whitenoise
├── Dockerfile.prod                      # Production multi-worker Gunicorn image
├── config/settings/
│   ├── base.py                          # Bump API_VERSION to 1.0.0, STATIC_ROOT
│   └── prod.py                          # Hardened fail-fast production settings
└── core/tests/
    └── test_prod_settings.py            # Prod settings & public zero-PII tests

apps/web/
├── Dockerfile.prod                      # Multi-stage Next.js production image
├── public/
│   └── og-default.png                   # Branded 1200x630 WhatsApp/OG preview card
├── messages/
│   ├── en.json                          # Share, OG fallback, unified showcase keys
│   └── hi.json                          # 100% matching Hindi keys
└── src/
    ├── lib/seo/
    │   └── metadata.ts                  # Server-side OG metadata builder + safe fetch
    ├── components/domain/
    │   └── ShareButton.tsx              # Native share / Copy link / WhatsApp share
    └── app/[locale]/
        ├── layout.tsx                   # Add metadataBase + default OG/Twitter metadata
        ├── page.tsx                     # Server Component + generateMetadata
        ├── HomePageClient.tsx           # Polished sports + cultural home showcase
        ├── events/
        │   ├── page.tsx                 # Server Component + generateMetadata
        │   ├── EventsListClient.tsx
        │   └── [slug]/
        │       ├── page.tsx             # Server Component + generateMetadata
        │       ├── FestivalHubClient.tsx
        │       └── [moduleSlug]/
        │           ├── page.tsx         # Server Component + generateMetadata
        │           └── ModuleDetailClient.tsx
        └── casual/
            ├── page.tsx                 # Server Component + generateMetadata
            └── CasualPageClient.tsx

infra/docker/
├── compose.prod.yml                     # Isolated production Compose stack
├── Caddyfile.prod                       # Hardened CSP/HSTS/security headers & media routing
├── prod.env.example                     # /etc/moc-community/prod.env template
└── scripts/
    ├── backup.sh                        # Linux standalone DB + media backup (14d retention)
    ├── restore.sh                       # Linux standalone DB + media restore (--confirm)
    ├── backup.ps1                       # Windows PowerShell backup for local verification
    └── restore.ps1                      # Windows PowerShell restore (-ConfirmRestore)

docs/runbooks/
├── google-oauth-prod.md                 # Prod Google OAuth setup for community.malayonlineclasses.in
└── production-deployment.md             # Server deploy, tunnel/proxy, backup cron, smoke-test checklist

justfile                                 # Add prod-config & backup-local recipes
```

**Structure Decision**: Extends the existing monorepo layout (`apps/api`, `apps/web`, `infra/docker`, `docs/runbooks`) without adding new top-level packages or database migrations.
