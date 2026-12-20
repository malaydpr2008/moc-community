# Verification Report: Event Pre-Registration (`023-event-pre-registration`)

**Date**: 2026-12-20 (updated after Phase 12 Convergence `T111`–`T112`)

## Automated Checks Passed

- **No hardcoded names (`bash scripts/check-fixed-names.sh`)**: Exit 0 — `No fixed samaj names in the code.`
- **API format (`uv run ruff format --check .`)**: Exit 0 — `132 files already formatted`.
- **API lint (`uv run ruff check .`)**: Exit 0 — `All checks passed!`.
- **Migrations (`makemigrations --check --dry-run`)**: Exit 0 — `No changes detected`. Pending migrations for live DB:
  - `accounts/0006_identity_fields.py`
  - `accounts/0007_approx_age_validators.py`
  - `events/0021_pre_registration.py`
  - `events/0022_alter_registrationrequest_approx_age.py`
- **API test suite (`uv run pytest`)**: Exit 0 — **`202 passed in 27.07s`** (includes Phase 12 regression tests for `T111` `add_category_ids` container validation + malformed UUID `REJECTED_INVALID`, and `T112` `>200` same-first-token NFC/NFD matching, alongside all 9 `T094` test groups).
- **OpenAPI schema & TypeScript client (`bash scripts/api-schema.sh`)**: Exit 0 — `0 errors`, regenerated `packages/api-client/schema.yaml` and `packages/api-client/src/schema.d.ts` (2 pre-existing unrelated warnings: `kind` enum and `listCommunityDirectory` operationId).
- **Client types (`pnpm --filter @moc-community/api-client typecheck`)**: Exit 0 — `tsc --noEmit`.
- **Translation parity (`pnpm --filter web check:i18n`)**: Exit 0 — **`2,087 keys`** match identically between `en.json` and `hi.json`.
- **Web unit tests (`pnpm --filter web test`)**: Exit 0 — **`75/75` passed** (includes `src/lib/events/intake.test.ts` with `""`, `"OTHER"`, and `"PREFER_NOT_TO_SAY"` coverage).
- **Web typecheck (`pnpm --filter web typecheck`)**: Exit 0 — `tsc --noEmit`.
- **Web lint (`pnpm --filter web lint`)**: Exit 0 — `0 errors, 0 warnings`.
- **Production build (`pnpm --filter web build`)**: Exit 0 — Next.js 15.5.31 + Serwist `/sw.js` bundled cleanly.

## Minor Notes / Caveats

- `T094`: `undo_auto_added` raises `409 bracket_locked` via `draws.remove_registration()` (slot/match in a locked draw), not `is_category_locked()`.
- `T104`: `IntakeRequestItem` remains hand-typed because the OpenAPI field is an untyped JSON list, and pre-existing `event-manager.tsx:249` keeps `catDetail?.matches as unknown as LocalMatchRecord[]`.
- `T109`: Untouched legacy namespaces (`placeholders.*`, `workFestivals.*`, `scorer.*`, `site.draws.empty`, `bracketPage.*`, `brackets.*`, `teams.page.bracket`, `quickResult.*`, `workSimple.*`) still contain `"bracket"` / `"walkover"` / `"category"` / `"module"`.

## Live Walkthrough Verification (`T050` — Local Dev Stack)

- **Migrations applied on local PostgreSQL 17 (`docker-postgres-1`)**: `accounts/0006_identity_fields`, `accounts/0007_approx_age_validators`, `events/0021_pre_registration`, `events/0022_alter_registrationrequest_approx_age` all `[X]`. (Cleared stale `REDIS_PASSWORD` in local `.env` to match passwordless dev Redis container.)
- **`DJANGO_NUM_PROXIES=2` config check**: Confirmed in `infra/docker/prod.env.example:17` and validated `infra/docker/compose.prod.yml` (`compose.prod.yml VALID`). Must still be verified in `/etc/moc-community/prod.env` on the Linux home server during deploy.
- **Live bugs caught & fixed during walkthrough**:
  - `apps/web/next.config.ts`: Added `register` to `EVENT_SUB_PAGES` (previously `/events/:slug/register` `308`-redirected to `/events/:slug/activities/register`).
  - `apps/web/src/app/[locale]/work/events/[slug]/page.tsx`: Added `useAuth()` redirect/access-denied gate (previously rendered workspace shell and fired 403s when signed out).
  - `apps/web/src/components/domain/events/intake-requests-tab.tsx`: Explicitly handle HTTP `403` instead of silently showing empty list (with `tWork` dependency).
  - `apps/web/src/app/[locale]/events/[slug]/activities/[moduleSlug]/ModuleDetailClient.tsx`: Replaced unindexed Dexie `[festival_id+slug]` query to eliminate `SchemaError` console trace.
  - `apps/web/src/app/[locale]/events/[slug]/register/status/page.tsx`: Added `id`, `name`, and `aria-label` to `REG-XXXXXX` input.
- **Chrome live walkthrough (`http://localhost:8090`, event `demo-meet-2027`)**: **ALL CORE SIGNED-OUT FLOWS PASS** at `375×812` mobile (EN + `/hi`) and `1280×800` desktop with zero JS errors, zero 4xx/5xx errors, and zero `DexieError` traces:
  - `REG-25KCAH` (clean brand-new on-behalf child entry, `Open Doubles` Looking for a partner + `Solo Song`) → `Added to the event list`, zero PII on receipt/status/public list.
  - `REG-HRXYFZ` (duplicate submission forced new) → generic duplicate warning (zero PII) → `Waiting for organizer review`.
  - Impossible DOB (`31-09-2000`) blocked client-side (zero POST); age 12 disables `Senior 60+ Singles`; invalid code `REG-000000` shows polite `404` message; signed-out `/work/events/demo-meet-2027?tab=requests` redirects cleanly to `/auth/login` preserving `?tab=requests`.

## Remaining Owner Actions (`T050`)

- Run `just migrate-prod` on the Linux home server and confirm `DJANGO_NUM_PROXIES=2` is present in `/etc/moc-community/prod.env`.
- Run signed-in organizer Scenarios 3–6 (merge, stale double-approval `409`, `.xlsx` import, doubles combine, Verification Summary print/share, offline outbox sync) plus human timing checks for `SC-001` (< 2 min) and `SC-002` (< 5 min).
