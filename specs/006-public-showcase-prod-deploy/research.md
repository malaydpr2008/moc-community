# Research & Architectural Decisions: Slice 05 — Public Showcase, WhatsApp Sharing & Production Deployment

## 1. Server-Rendered Open Graph Metadata on Offline-First Next.js Pages
- **Decision**: Split each public route (`/`, `/events`, `/events/[slug]`, `/events/[slug]/[moduleSlug]`, `/casual`) into a lightweight Next.js App Router Server Component `page.tsx` exporting `generateMetadata()` and a `"use client"` interactive `*Client.tsx` component that preserves all existing Dexie.js offline caching and SWR behavior.
- **Rationale**: WhatsApp's link preview crawler does not execute client-side JavaScript. Exporting `generateMetadata()` from Server Components ensures `<meta property="og:*">` and `<meta name="twitter:*">` tags are present in the initial HTML response, while keeping client components untouched preserves 100% of offline-first Dexie.js reads/writes.
- **Alternatives considered**:
  - Keeping pages purely `"use client"` and injecting meta tags via `useEffect`: Rejected because WhatsApp/Telegram/iMessage crawlers ignore client-side DOM mutations.
  - Moving all page rendering to SSR without Dexie.js: Rejected because it would violate Constitution Principle I (Offline-First).

## 2. Static Branded 1200×630 OG Preview Image
- **Decision**: Serve a pre-generated 1200×630 PNG (`apps/web/public/og-default.png`) featuring the **Panch Bhattmewara Samaj** Marigold-to-Amber brand banner and `PB` monogram, paired with dynamic per-page `og:title`, `og:description`, `og:url`, and `og:locale` (`en_IN` / `hi_IN`). Set `metadataBase` in `apps/web/src/app/[locale]/layout.tsx` from `NEXT_PUBLIC_SITE_URL`.
- **Rationale**: Confirmed in `/speckit-clarify` (Q2). Static PNGs load in <50ms for WhatsApp's strict crawler timeout, avoid runtime Devanagari font-shaping glitches in headless SVG/Satori renderers, and work reliably behind proxies.
- **Alternatives considered**:
  - Dynamic `next/og` (`ImageResponse`) per festival/module: Rejected due to Devanagari complex-script shaping limitations in Satori and extra runtime CPU/memory overhead.

## 3. Isolated Production Ingress Behind Host Reverse Proxy / Cloudflare Tunnel
- **Decision**: Configure `infra/docker/compose.prod.yml` and `infra/docker/Caddyfile.prod` to bind Caddy on loopback `127.0.0.1:${CADDY_PROD_HTTP_PORT:-8091}:80` (never claiming host ports 80/443). Caddy applies hardened security headers (HSTS, CSP, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`), serves `/media/*` read-only from `moc_community_media`, and routes `/api/*`, `/admin/*`, `/accounts/*`, `/static/*` to `api:8000` and all other traffic to `web:3000`.
- **Rationale**: Confirmed in `/speckit-clarify` (Q1). Guarantees zero port conflicts or downtime for `malayonlineclasses.in` on the shared home server while still delivering full security-header enforcement and clean static/media routing.
- **Alternatives considered**:
  - Binding ports 80/443 directly in `moc-community`: Rejected because it would collide with the sibling `malay-online-classes` deployment or host proxy.

## 4. Production Django WSGI & Static File Serving
- **Decision**: Add `gunicorn` and `whitenoise` to `apps/api/pyproject.toml`, create `apps/api/config/settings/prod.py` with fail-fast secret/host validation (`ImproperlyConfigured`), `DEBUG = False`, `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")`, secure session/CSRF cookies, and `WhiteNoiseMiddleware`, and package `apps/api/Dockerfile.prod` running `collectstatic` + Gunicorn.
- **Rationale**: Django's `runserver` is unsuitable for production. Gunicorn + WhiteNoise provides a proven, lightweight, zero-extra-container production API server that serves Django Admin/DRF static assets cleanly behind Caddy.
- **Alternatives considered**:
  - Serving Django static files via a shared volume to Caddy: More moving parts than WhiteNoise for small admin/OpenAPI static assets, whereas media uploads (`moc_community_media`) are already cleanly mounted to Caddy.

## 5. Standalone Backup & Restore with Rolling Retention
- **Decision**: Provide paired Linux (`backup.sh` / `restore.sh`) and Windows PowerShell (`backup.ps1` / `restore.ps1`) scripts targeting only `community_db` (via `pg_dump --format=custom`) and `moc_community_media` (via `tar -czf`), with automatic archive integrity verification (`pg_restore --list` / `tar -tzf`), configurable rolling retention (`BACKUP_RETENTION_DAYS=14`), and explicit confirmation flags on restore.
- **Rationale**: Confirmed in `/speckit-clarify` (Q3). Keeps backups 100% isolated from `malay_online_classes`, prevents silent corruption, and works both on the Linux home server (cron) and locally on Windows for verification.
- **Alternatives considered**:
  - Single overwritten snapshot: Rejected because accidental corruption would overwrite the only backup.
