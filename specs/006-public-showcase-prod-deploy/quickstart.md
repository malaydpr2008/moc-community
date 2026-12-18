# Quickstart Validation Guide: Slice 05 — Public Showcase, WhatsApp Sharing & Production Deployment

## Prerequisites
- Local dev stack running via `just dev-up` (`http://localhost:8090`).
- At least one published festival with both a Sports module and a Cultural module (and optionally one unpublished draft festival for privacy verification).

## 1. Automated CI & Production Settings Verification
```powershell
just ci
```
Expected:
- `ruff check` & `ruff format --check` pass with 0 issues.
- `pytest` passes all unit/integration tests, including `core/tests/test_prod_settings.py` (fail-fast secret/host checks, `DEBUG=False`, secure cookies, zero-PII public endpoints).
- `drf-spectacular` generates schema with 0 warnings/errors and `packages/api-client` typechecks cleanly.
- `check:i18n` confirms 100% English/Hindi key parity.
- `eslint`, `tsc --noEmit`, and `next build` (with Serwist `/sw.js`) succeed.

## 2. WhatsApp / Open Graph Metadata & Privacy Verification
Inspect initial SSR HTML of public routes (no JS execution):
```powershell
curl.exe -s http://localhost:8090/ | Select-String "og:title|og:description|og:image"
curl.exe -s http://localhost:8090/hi | Select-String "og:title|og:description|og:locale"
curl.exe -s http://localhost:8090/events/<published-slug> | Select-String "og:title|og:description|og:image"
curl.exe -s http://localhost:8090/events/<draft-slug> | Select-String "og:title"
curl.exe -sI http://localhost:8090/og-default.png
```
Expected:
- Published routes return dynamic `og:title`, `og:description`, and absolute `/og-default.png` URL (`200 OK`, `image/png`).
- Hindi routes include `og:locale` = `hi_IN` and Hindi fallback text.
- Draft or missing slugs fall back to generic **Panch Bhattmewara Samaj** branding and never leak draft titles or member PII.

## 3. Share Control & Public Showcase Verification
1. Open `http://localhost:8090/` and `http://localhost:8090/hi` on desktop and mobile viewports:
   - Verify both sports/games and cultural/community activities are showcased.
2. Open a published festival (`/events/<slug>`) and module (`/events/<slug>/<moduleSlug>`):
   - Click **Share** → verify copy-link confirmation or native share sheet, and verify the WhatsApp share link opens with the localized title and canonical URL.
   - Toggle offline in DevTools → verify Share still copies the canonical URL cleanly.

## 4. Production Compose & Backup/Restore Verification
```powershell
just prod-config
.\infra\docker\scripts\backup.ps1 -BackupDir .\tmp-backups
```
Expected:
- `docker compose -f infra/docker/compose.prod.yml config` validates cleanly with zero errors.
- `backup.ps1` creates non-empty verified `community_db-*.dump` and `moc_community_media-*.tar.gz` archives and exits `0`.
- Follow [docs/runbooks/production-deployment.md](../../docs/runbooks/production-deployment.md) and [docs/runbooks/google-oauth-prod.md](../../docs/runbooks/google-oauth-prod.md) for live deployment to `https://community.malayonlineclasses.in`.
