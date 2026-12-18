# 07 — Phased Implementation Roadmap (Slices)

Implementation follows vertical slices (matching the `malay-online-classes` workflow). Each slice ships a working, tested vertical cut across API, Web, and Mobile PWA before moving to the next.

---

## Slice 00 — Foundation, Infra & Bilingual Web/PWA Shell
**Goal:** Bootable local dev stack and responsive Web + installable PWA shell with its database and cache.
- Repo scaffold: `apps/api` (Django + DRF + `drf-spectacular`), `apps/web` (Next.js App Router + Tailwind + `next-intl`), `packages/api-client`, `infra/docker` (Compose + Caddy on `localhost:8090`), `justfile`.
- Local dev stack with its own PostgreSQL and Redis (since spec 008; originally a shared hub on `shared_data_net`).
- Health check API (`/api/v1/health/`) + OpenAPI docs (`/api/docs/`).
- Bilingual `en`/`hi` responsive layout (Desktop top nav + Mobile bottom nav), PWA `manifest.webmanifest`, icons, and Service Worker shell caching.
- **Done when:** `just dev-up` boots cleanly, app installs as a PWA on mobile/desktop, and `just ci` passes.

---

## Slice 01 — Auth, Member Profiles, Guest Profiles & Privacy
**Goal:** Members can sign up/sign in, complete their profile, and Organizers can manage roles and Guest walk-ins.
- `django-allauth` setup: Google Sign-In + Email 6-digit OTP (Mailpit in dev, Brevo in prod).
- `MemberProfile` model & `/me` editor (Full Name, Phone, Photo, DOB/Age Group, Gender, Address, Work/Occupation, Skills/Interests, `directory_opt_in`).
- Opt-in `/directory` page enforcing field-level privacy rules.
- `RoleAssignment` management (Admin, Organizer, Scorer, Judge, Member).
- Organizer Guest/Offline profile creation + Claim Code flow (`/me/claim-profile` and Admin merge).
- **Done when:** Google & Email OTP login work, privacy tests confirm private fields never leak publicly or in directory, and a Guest profile can be claimed by a new user.

---

## Slice 02 — Offline-First Engine & Sync Core
**Goal:** Local-first IndexedDB storage, outbox queue, delta sync API, and Admin Conflict Review Log.
- Dexie.js IndexedDB schema (`moc_community_local`) + `sync_outbox` + persistent Sync Status Pill (`Synced`, `Pending (N)`, `Offline`).
- `POST /api/v1/sync/push` (idempotent via `SyncMutationLog`, field-level timestamp LWW merge, `SyncConflict` creation) and `GET /api/v1/sync/pull`.
- "Download Event for Offline" pre-caching action.
- `/work/conflicts` Admin Conflict Review Log (desktop side-by-side diff + Accept / Revert / Manual Edit).
- **Done when:** Disconnecting network in DevTools/airplane mode allows saving profile edits and mock records, reloading the app offline preserves them, reconnecting syncs them cleanly, and concurrent offline edits generate a reviewable `SyncConflict`.

---

## Slice 03 — Festivals, Game Modules, Scoring & Brackets
**Goal:** Full end-to-end management for Carrom, Chess, Badminton, Table Tennis, Cricket, and Admin-added future games.
- `Festival` (including Casual bucket), `ActivityModule`, `EventCategory`, `Team`, `EventRegistration`, and `Match` models & APIs.
- Built-in Game Scoring Templates: `SETS_POINTS`, `WIN_DRAW_LOSS`, `CRICKET_INNINGS`, and `GENERIC_SCORE` (Admin UI to add new games without code).
- Offline-capable mobile & desktop Match Scorer (`/work/score/[matchId]`).
- Hybrid fixtures: Manual match logging + Auto-generated **Knockout Bracket** (with BYE handling and auto-advance) + **Round-Robin** schedule & points table.
- Desktop horizontal bracket tree + Mobile round-by-round swipe/tab view.
- Member casual match logging (`/casual/new`).
- **Done when:** An Organizer can run a full Carrom/Badminton/Chess/Cricket festival offline and online, generate brackets, and view auto-updated standings on both Desktop Web and Mobile PWA.

---

## Slice 04 — Cultural & Other Event Modules
**Goal:** Full end-to-end management for Singing, Poetry, Speech, and custom cultural/community events.
- `PerformanceEntry` and `JudgeScore` models & APIs.
- `JUDGE_RUBRIC` template with Admin-configurable criteria & starter presets (Singing, Poetry, Speech) + `PARTICIPATION` non-scored mode.
- Offline-capable Judge Rubric scoring interface (`/work/judge/[categoryId]`) with auto-calculated totals and Organizer winner publication.
- **Done when:** Multiple Judges can score Singing/Poetry/Speech performances offline on separate phones, sync their sheets, and the Organizer can publish final 1st/2nd/3rd rankings.

---

## Slice 05 — Public Showcase, Sharing & Production Deployment
**Goal:** Polished public community site at `community.malayonlineclasses.in` deployed on the home server.
- Public pages (`/`, `/events`, `/events/[slug]`, `/events/[slug]/[moduleSlug]`, `/casual`) with WhatsApp-friendly Open Graph metadata/share links.
- Production `compose.prod.yml`, hardened `Caddyfile.prod` (security headers, CSP, TLS for `community.malayonlineclasses.in`), `/etc/moc-community/prod.env` template, and backup/restore verification.
- Production Google OAuth client configuration for `https://community.malayonlineclasses.in/accounts/google/login/callback/`.
- **Done when:** Live site is reachable at `https://community.malayonlineclasses.in`, installs as a PWA on Android/iOS, renders cleanly on desktop browsers, and passes end-to-end offline sync smoke tests.
