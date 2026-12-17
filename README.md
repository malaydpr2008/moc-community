# Panch Bhattmewara Samaj (`moc-community`)

**Domain:** `community.malayonlineclasses.in`  
**Form Factor:** Responsive Web App + Installable Offline-First Mobile PWA (Android & iOS)  
**Languages:** English (`en`) and Hindi (`hi`)

A self-hosted community web & mobile platform to manage sports/games records (Carrom, Chess, Badminton, Table Tennis, Cricket, and extensible future games) and cultural/community events (Singing, Poetry, Speech, and more), built to run alongside [malay-online-classes](file:///z:/malay-online-classes) on the same home server.

> [!NOTE]
> **Status: Slice 02 Implemented (Offline-First Engine & Sync Core).**  
> Includes Slice 00 foundation, Slice 01 Auth/Profiles/Directory/Roles/Guests, and Slice 02 `Dexie.js` local-first IndexedDB storage (`moc_community_local`), `sync_outbox`, idempotent Push/Pull delta sync (`SyncMutationLog`), field-level LWW merge, and Admin Sync Conflict Review Log (`/work/conflicts`). Run `just db-bootstrap`, `just dev-up`, and `just ci`.

## Key Capabilities

- **Web + Mobile PWA:** Full responsive desktop web experience (wide brackets, admin dashboards, judge grids, public showcase) and installable mobile PWA (offline-first scoring, touch-friendly controls, home-screen icon, zero app store fees).
- **Offline-First with Sync:** Records (scores, judge sheets, walk-in registrations, profile updates) save locally in IndexedDB first and sync to PostgreSQL when back online, with an Admin Conflict Review Log.
- **Modular Games & Cultural Events:** Built-in scoring templates for Carrom, Chess, Badminton, Table Tennis, Cricket, Singing, Poetry, Speech, plus Admin-extensible generic templates for new games and events without code changes.
- **Festival & Casual Support:** Organize competitions under community festivals/seasons (e.g., *Annual Meet 2026*) with Knockout brackets and Round-Robin tables, or log standalone casual matches and one-off sessions anytime.
- **Member Accounts, Guest Profiles & Privacy:** Reuses the same Google Sign-In + Email 6-digit OTP pattern as `malay-online-classes`, supports Organizer-created Guest/Offline profiles for walk-ins (kids/elders), and keeps sensitive details (phone, address, work) private by default with an opt-in directory.

## Documentation Index

| Document | Description |
|---|---|
| [00-vision.md](docs/00-vision.md) | Product vision, goals, web + mobile experience, and non-goals |
| [01-architecture.md](docs/01-architecture.md) | System architecture, tech stack, and home-server integration |
| [02-domain-model.md](docs/02-domain-model.md) | Entity relationships, database schema, and data invariants |
| [03-games-and-events-modules.md](docs/03-games-and-events-modules.md) | Game scoring templates, brackets, and cultural event rubrics |
| [04-offline-sync.md](docs/04-offline-sync.md) | IndexedDB local store, outbox queue, sync API, and conflict review |
| [05-roles-permissions-privacy.md](docs/05-roles-permissions-privacy.md) | Role matrix, profile privacy defaults, and Guest profile claiming |
| [06-information-architecture-ui.md](docs/06-information-architecture-ui.md) | Sitemap, bilingual `en`/`hi` routing, Desktop Web vs Mobile PWA UX |
| [07-slice-roadmap.md](docs/07-slice-roadmap.md) | Phased delivery plan (Slices 00–05) and acceptance criteria |
| [08-ops-and-deployment.md](docs/08-ops-and-deployment.md) | Docker Compose, shared Postgres/Redis hub, Caddy, and Google OAuth |
| [09-ui-design-system.md](docs/09-ui-design-system.md) | Visual design tokens, `shadcn/ui` components, screen blueprints, and UI-to-API map |
