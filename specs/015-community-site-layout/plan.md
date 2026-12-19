# Implementation Plan: The community site's layout (the parent site)

**Branch**: `015-community-site-layout` | **Date**: 2026-12-19 | **Spec**: [spec.md](spec.md)

## Summary

Reshape the site from an events tool into the samaj's own site: an event-first menu with the current event's name,
a home page led by the current event, an events index (current, upcoming, past by year), and a mini-site per event
with its own sub-pages. "Directory" becomes "Find samaj people" (`/members`), "Casual" becomes "Stats & rankings"
(`/stats`). Site settings replace every fixed text. Visitors no longer see Workspace or the sync badge. Built first;
specs 010–014 then fill the sections the layout already has room for.

## Technical Context

**Language/Version**: Python 3.12 (`uv`) for `apps/api`; TypeScript + Node 22 (`pnpm`) for `apps/web`.

**Primary Dependencies**: Django 5.2, DRF, drf-spectacular, Pillow; Next.js 15 App Router, next-intl, Tailwind,
shadcn/ui, Lucide, `@moc-community/api-client`. No new dependency.

**Storage**: `community_db`: new `core_sitesettings` (one row); `events_festival` gains `is_current`, `cover`,
`short_name`. Media (logo, cover, event covers) in the media folder on the server's HDD.

**Testing**: pytest (API, permissions, current-event resolution, redirects data), Vitest for the navigation logic,
i18n parity, eslint, tsc, `next build`; Lighthouse CI on `/` and one event page; a CI grep for fixed names.

**Target Platform**: `https://community.malayonlineclasses.in` (VM `apps`), phones first, computers second.

**Constraints**: offline scoring and judging unchanged (constitution I); privacy rules unchanged (II); ease rules
(plan 10 § 5); English and Hindi (V).

## Constitution Check

| Principle | Result |
|---|---|
| I Offline-first | ✅ unchanged; the sync badge still shows whenever something is pending or the device is offline |
| II Privacy | ✅ `/members` shows only opted-in members and only allowed details; visitors are asked to sign in |
| III Templates | ✅ unchanged; the fixed game list on the home page goes |
| IV Dual experience | ⚠ **amendment needed** (2.1.0): the sync badge shows to staff always and to others only when pending or offline, instead of "persistent across viewports" for everyone |
| V Bilingual and inclusive | ✅ all new texts in both languages; names as typed |
| VI Isolation and typed API | ✅ new endpoints in the OpenAPI schema and the generated client |

The 2.1.0 amendment (plan 10 § 9, with this IV change added) is made in its own commit at the start of the
implementation, after the owner's yes.

## Design

### Routes (web)

| Address | Page | Notes |
|---|---|---|
| `/` | Home | sections per spec US8 |
| `/events` | Events index | current, upcoming, past by year |
| `/events/[slug]` | Event Overview | layout `events/[slug]/layout.tsx` holds the event header and the event menu |
| `/events/[slug]/schedule`, `/draws`, `/results`, `/winners`, `/photos`, `/news` | Event sub-pages | each hidden from the event menu when empty; a direct visit to an empty one shows a friendly empty state |
| `/events/[slug]/activities/[activity]` | An activity's draws and results | replaces `/events/[slug]/[moduleSlug]` |
| `/members` | Find samaj people | signed in only |
| `/stats`, `/stats/[activity]` | Stats & rankings | `/stats/log` for "Log a friendly game"; player pages `/stats/players/[id]` come in spec 016 |
| `/about` | About the samaj | |
| `/news`, `/gallery` | Placeholders | staff-only "coming soon" until specs 013 and 014; hidden from visitors' menus |
| `/work/settings/site` | Site settings | Admins |

Permanent redirects in `next.config` (`redirects()`): `/directory` → `/members`, `/casual` → `/stats`,
`/casual/new` → `/stats/log`, `/events/:slug/:activity` → `/events/:slug/activities/:activity` (with the reserved
words `schedule|draws|results|winners|photos|news|activities` excluded), and the same under `/hi`.

### API

| Endpoint | Who | Purpose |
|---|---|---|
| `GET /api/v1/site/` | everyone | site settings (public fields) |
| `PATCH /api/v1/site/` (+ logo, cover uploads) | Admins | change settings |
| `GET /api/v1/home/` | everyone | one call for the home page: current event (+ section counts), latest winners, upcoming 3, past 3, rankings top 3 per game |
| `GET /api/v1/festivals/current/` | everyone | the resolved current event (FR-001) |
| `POST /api/v1/festivals/{slug}/make-current/` | Organizers, Admins | flag one event current (unflags the rest in one transaction) |
| `GET /api/v1/festivals/{slug}/sections/` | everyone | which event sub-pages have content |
| `GET /api/v1/stats/rankings/` , `/stats/rankings/{activity}/?year=` | everyone | friendly leaderboard per game and year (from casual matches, `compute_category_standings` with a year filter) |
| `GET /api/v1/members/?q=` | signed-in members | replaces `directory/` (kept as an alias for one release) |

Current-event resolution lives in one service function (`events/services/current.py`) used by the home and the
current endpoints; cached for 60 s and cleared when an event is saved.

### Navigation

One navigation config (`lib/nav.ts`) builds the computer menu, the phone bottom bar, the ☰ menu and the profile menu
from: the current event (from the home/current API), the signed-in member and their roles, and feature availability
(news and gallery hidden from visitors until their specs). `app-shell.tsx` is rewritten around it; the sync pill
renders only when `isStaff || pending > 0 || offline`. Theme toggle moves to the footer and the profile menu.

### Site settings

`core.SiteSettings` (one row, created on first read with neutral defaults). `generateMetadata` and the manifest
(`app/manifest.ts`, made dynamic with a short revalidate) read `/api/v1/site/`. Share previews use the cover and the
logo. The `PB` badge stays as the fallback when no logo is set (first letters of the short name).

### Removed fixed texts

`HomePageClient.tsx` (hero texts, the preset chips), `lib/seo/metadata.ts` (`siteName`, "Sports & Cultural Portal"),
`app/manifest.ts` (name, description), the brand strings in `messages/*.json`. A CI script greps `apps/` for the
samaj's name and the starter game names (allow-list: the neutral defaults and test fixtures).

## Risks

- **Old links** shared on WhatsApp: covered by permanent redirects (tested).
- **Installed apps** keep the old name until reinstalled (said on the settings screen).
- **Hidden empty sub-pages** can confuse organizers: in the event dashboard (staff) all sub-pages are listed with
  "empty" marks.
