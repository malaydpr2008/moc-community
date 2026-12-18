# Data Model: Slice 05 — Public Showcase, WhatsApp Sharing & Production Deployment

Slice 05 introduces **no new database models or migrations**. It consumes existing published entities from Slices 03 and 04 strictly through public, zero-PII read-only endpoints.

## 1. Public Preview Metadata (Derived Read-Only View Model)

Computed server-side in Next.js `generateMetadata()` from published API responses:

| Field | Type | Source & Validation Rules |
|-------|------|---------------------------|
| `title` | `string` (≤ 70 chars) | Page-specific title (e.g., `"{Festival.title} \| Panch Bhattmewara Samaj"` or `"{Module.name} — {Festival.title}"`), truncated cleanly at word boundaries. User-entered names rendered verbatim. |
| `description` | `string` (≤ 160 chars) | Concise summary from `Festival.description` / `start_date` / `venue`, or `ActivityModule.description` / `kind`, falling back to localized (`en`/`hi`) community tagline. Truncated cleanly at word boundaries. |
| `url` | `string` (absolute URL) | Canonical URL built from `NEXT_PUBLIC_SITE_URL` + locale-aware path (`/...` for `en`, `/hi/...` for `hi`). |
| `locale` | `"en_IN" \| "hi_IN"` | Matches active route locale (`en` → `en_IN`, `hi` → `hi_IN`). |
| `siteName` | `string` | `"Panch Bhattmewara Samaj"` (`en`) / `"पंच भट्टमेवाड़ा समाज"` (`hi`). |
| `images` | `Array<{ url, width, height, alt }>` | Static `[{ url: "/og-default.png", width: 1200, height: 630, alt: siteName }]` resolved against `metadataBase`. |

### Privacy & Draft Safety Rules
- Only `Festival.is_published = True` records are returned by public endpoints; unpublished drafts return HTTP `404` and fall back to generic community metadata (never exposing draft title or description).
- Zero PII (`phone`, `email`, `address`, `date_of_birth`, `remarks`, `JudgeScore.comment`) is ever queried or serialized into metadata.

## 2. Production Configuration & Backup Artifacts

| Artifact | Scope & Constraints |
|----------|---------------------|
| `/etc/moc-community/prod.env` (template: `infra/docker/prod.env.example`) | Holds `DJANGO_SECRET_KEY` (≥ 32 chars, non-dev), `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `POSTGRES_*` (`community_db` / `moc_community`), `REDIS_*` (DB `/2`, `/3`), Brevo SMTP credentials, `GOOGLE_CLIENT_ID`/`SECRET`, `NEXT_PUBLIC_SITE_URL=https://community.malayonlineclasses.in`, `CADDY_PROD_HTTP_PORT=8091`. Never committed to Git. |
| Backup Archive Set (`YYYYMMDD-HHMMSS`) | `community_db-<ts>.dump` (`pg_dump -Fc`) + `moc_community_media-<ts>.tar.gz` (`tar -czf`), stored in `BACKUP_DIR` (default `/var/backups/moc-community`) with `BACKUP_RETENTION_DAYS` (default `14`). |
