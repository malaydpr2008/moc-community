# Contracts: Public Metadata, Share Controls & Production Operations (Slice 05)

## 1. Public Route Open Graph Metadata Contract

All public routes MUST render valid Open Graph (`og:title`, `og:description`, `og:url`, `og:site_name`, `og:locale`, `og:type`, `og:image`, `og:image:width`, `og:image:height`) and Twitter (`twitter:card=summary_large_image`, `twitter:title`, `twitter:description`, `twitter:image`) tags in initial SSR HTML:

| Route (`en` / `hi`) | Dynamic Title Source | Dynamic Description Source | Fallback (404 / Offline / Draft) |
|---------------------|----------------------|----------------------------|----------------------------------|
| `/` & `/hi` | Brand name + Sports & Cultural Portal | Localized community welcome description | Static localized default |
| `/events` & `/hi/events` | Localized "Festivals & Events" + Brand | Localized festivals & tournaments overview | Static localized default |
| `/events/[slug]` & `/hi/events/[slug]` | `{festival.title} \| {Brand}` | `{festival.description}` or `{start_date} · {venue}` | Generic localized festival fallback (never leaks draft) |
| `/events/[slug]/[moduleSlug]` & `/hi/events/[slug]/[moduleSlug]` | `{module.name} — {festival.title}` | `{module.description}` or localized kind summary (`Sports` / `Cultural`) | Generic localized event fallback (never leaks draft) |
| `/casual` & `/hi/casual` | Localized "Casual Play" + Brand | Localized casual matches overview | Static localized default |

## 2. Share Control UX Contract (`ShareButton`)

- **Props**: `{ title: string; text?: string; path?: string; className?: string }`
- **Actions**:
  - Primary tap/click: invokes `navigator.share({ title, text, url })` when supported; otherwise copies `url` to clipboard and shows localized confirmation (`Link copied` / `लिंक कॉपी हो गया`) for 2.5 seconds.
  - Direct WhatsApp button/action: opens `https://wa.me/?text=${encodeURIComponent(`${title}\n${url}`)}` in a new tab with `rel="noopener noreferrer"`.
- **Offline safety**: Builds canonical URL from `window.location.href` (or `NEXT_PUBLIC_SITE_URL + path`) with zero network dependency.

## 3. Production Reverse Proxy & Security Header Contract (`Caddyfile.prod`)

- **Bind address**: `127.0.0.1:${CADDY_PROD_HTTP_PORT:-8091}` → container `:80` (behind existing host proxy / Cloudflare Tunnel).
- **Routing**:
  - `/api/*`, `/admin/*`, `/accounts/*`, `/static/*` → `api:8000` (forwarding `X-Forwarded-Proto` & `Host`).
  - `/media/*` → static file server from read-only `/srv/media` (`moc_community_media`), `Cache-Control: public, max-age=86400`.
  - `/sw.js` → `web:3000` with `Cache-Control: no-cache, no-store, must-revalidate`.
  - `/*` → `web:3000`.
- **Required Security Headers**:
  - `Strict-Transport-Security: max-age=31536000; includeSubDomains`
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `Referrer-Policy: strict-origin-when-cross-origin`
  - `Permissions-Policy: camera=(), microphone=(), geolocation=()`
  - `Content-Security-Policy`: allows `'self'`, inline Next.js styles/scripts (`'unsafe-inline'`), `img-src 'self' data: blob: https:`, `font-src 'self' data:`, `connect-src 'self'`, `worker-src 'self'`, `manifest-src 'self'`, `form-action 'self' https://accounts.google.com`, `frame-ancestors 'none'`.

## 4. Production Fail-Fast Settings Contract (`config.settings.prod`)

- `DEBUG` MUST be `False`.
- `DJANGO_SECRET_KEY` MUST be present, `>= 32` characters, and MUST NOT equal the dev default; otherwise raise `ImproperlyConfigured`.
- `DJANGO_ALLOWED_HOSTS` MUST be non-empty and MUST NOT contain `*`; otherwise raise `ImproperlyConfigured`.
- `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")`, `SESSION_COOKIE_SECURE = True`, `CSRF_COOKIE_SECURE = True`, `ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https"`.

## 5. Backup & Restore Script Contract

- **Backup (`backup.sh` / `backup.ps1`)**:
  - Inputs (env vars): `BACKUP_DIR` (default `/var/backups/moc-community`), `BACKUP_RETENTION_DAYS` (default `14`), `POSTGRES_CONTAINER` (default `postgres`), `POSTGRES_DB` (`community_db`), `POSTGRES_USER` (`moc_community`), `MEDIA_VOLUME` (`moc_community_media`).
  - Outputs: `community_db-<YYYYMMDD-HHMMSS>.dump` + `moc_community_media-<YYYYMMDD-HHMMSS>.tar.gz`.
  - Verification: Fails non-zero if either file is 0 bytes or fails `pg_restore --list` / `tar -tzf`.
  - Cleanup: Deletes archives older than `BACKUP_RETENTION_DAYS`.
- **Restore (`restore.sh` / `restore.ps1`)**:
  - Inputs: `<timestamp>` (or paths to `.dump` and `.tar.gz`) + mandatory `--confirm` / `-ConfirmRestore` flag.
  - Behavior: Restores only `community_db` and `moc_community_media`; never modifies sibling databases or volumes.
