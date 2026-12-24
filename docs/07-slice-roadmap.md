# 07 — Phased Implementation Roadmap (Slices)

> **Changed on 2026-12-24:** the site works online only ([ADR 0022](adr/0022-online-only.md)). Where this page says that something is saved
> on the phone first, works offline or is sent later, that is no longer so.

Implementation follows vertical slices (matching the `malay-online-classes` workflow). Each slice ships a working, tested vertical cut across API, Web, and Mobile PWA before moving to the next.

---

**Status (2026-12-19)**: slices 00–05 are done (specs 001–006); then 007 (sign in through the main site), 008
(ready for the home server) and 009 (fonts in the repo) are done. Slices 06–15 below are the plan for the complete
community site ([10-community-solution-plan.md](10-community-solution-plan.md)), drafts waiting for the owner's yes. **Order (owner, 2026-12-19): slice 11 (spec 015, the site layout) first, then slice 15 (spec 019, the live event page)**, then 06, 07, 13, 08, 14, 12, 09, 10.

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

---

## Slice 06 — Member register and helpers (spec 010, draft)
**Goal:** Staff feed member data by hand or from Excel; helpers get plain roles.
- Full member form with "Save and add next", duplicate warning; Admin-defined member details with visibility.
- Excel / CSV import with a sample sheet and a preview; Admin-only export.
- Roles `MEMBER_MANAGER` and `EDITOR` (constitution 2.1.0); People and roles screen; history of changes.
- "Is this you?" linking on sign-in by verified email; families (P3).
- **Done when:** a helper with the Member manager role imports a 200-row sheet and adds members on a phone without help.

## Slice 07 — Activity library and events (spec 011, draft)
**Goal:** No game, group or event name in code; easy events for organizers and members.
- Activity library, groups (age, gender), event types; starter list as data.
- New event helper (5 steps) and event dashboard replacing `/work/festivals`; events with no activities.
- `/events` Now / Upcoming / Past, event tabs, `/winners`, medals on profiles; members join groups themselves.
- **Done when:** the CI grep finds no game names and an organizer publishes an event on a phone in under 5 minutes.

## Slice 08 — Bracket templates (spec 012, draft)
**Goal:** Choose a bracket shape and place players.
- Templates as data (knockout, 3rd place, league, groups then knockout; round names en/hi), copyable.
- Place by tapping slots, fill by seeding or by drawing lots, lock; group stage to knockout; share and print views.
- **Done when:** every starter template is correct for 2–64 entries and a 16-player draw takes under 3 minutes.

## Slice 09 — News feed and sharing (spec 013, draft)
**Goal:** The home page becomes a news feed; everything shares well on WhatsApp.
- Posts with photos, pin, schedule, members-only; automatic draft posts from events and winners.
- Share links with preview images (Next.js `ImageResponse`, local fonts).
- **Done when:** an Editor publishes a post with photos from a phone and its WhatsApp preview shows photo, title and logo.

## Slice 10 — Gallery (spec 014, draft)
**Goal:** One safe place for the samaj's photos.
- Albums (members-only by default), many-photo upload with retry, resize, location data removed; YouTube links.
- **Done when:** 50 phone photos upload on 4G in under 5 minutes and no members-only photo is reachable signed out.

## Slice 11 — The community site's layout (spec 015, clarified; built first)
**Goal:** The parent site: the current event in front, a mini-site per event, every other event in its place.
- Event-first menu with the current event's name; current event chosen by an Organizer (fallback: live, then next).
- Event mini-site `/events/<name>` with Overview, Schedule, Draws, Results, Winners, Photos, News sub-pages.
- Events index (current, upcoming, past by year); Find samaj people (`/members`); Stats & rankings (`/stats`); About.
- Site settings; no fixed texts; sync badge only for staff or when pending.
- **Done when:** Lighthouse phone ≥ 90 / 95 / 95 and the owner approves the layout in both languages.

## Slice 12 — Stats, rankings and player records (spec 016, draft)
**Goal:** Every player's record per game, rankings with the samaj's own points rules, game leaders and records.
- Player pages (played, won, drawn, lost, medals, ranking; game numbers from each result style; cricket from 018).
- Ranking rules per activity (points, event weight, minimum games, season reset); friendly games confirmed by both players.
- Game stats pages with filters; "Fill by ranking" in the draw.
- **Done when:** records match a hand count over a test event and ranking tests pass for every rule combination.

## Slice 13 — Teams and team managers (spec 017, draft)
**Goal:** Lasting teams for cricket and every team game.
- Teams with squads and team roles; `TEAM_MANAGER` role per team; entry squads copied at entry; playing lineups per match (offline).
- Team pages.
- **Done when:** a team manager builds a squad, enters an event and picks a playing XI offline, and can't touch other teams.

## Slice 14 — Cricket scorecards and stats (spec 018, draft)
**Goal:** A proper cricket record.
- Full batting, bowling, extras and fall-of-wickets cards (offline), checked totals; results from the card; net run rate tables.
- Player and team cricket figures, tournament leaders, awards.
- **Done when:** tables, net run rates and player figures equal hand calculations over a sample tournament.

## Slice 15 — The event page as the live hub (spec 019, clarified; right after slice 11)
**Goal:** During an event everyone gets everything from the event page.
- Live now (live scores), Up next, Just finished, highlights; refresh every 15 s with small replies.
- Organizer and Editor notices (important = red band); a pro schedule by day, time and place, movable by Organizers.
- Follow a player or team; opt-in web push alerts (VAPID key in the server's secrets); TV mode for the venue; Info desk.
- Events page: Live now (with live counts), Upcoming, Finished, search and filters.
- **Done when:** scores reach other phones within 20 s, TV mode runs 8 hours, and the owner calls it "pro" at the first event.
