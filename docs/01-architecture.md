# 01 — System Architecture

> **Changed on 2026-12-24:** the site works online only ([ADR 0022](adr/0022-online-only.md)). Where this page says that something is saved
> on the phone first, works offline or is sent later, that is no longer so.

## Architectural Overview

`moc-community` is a standalone, self-hosted monorepo running on the same home server as `malay-online-classes`. It reuses the same proven technology stack and Caddy reverse proxy pattern, and signs members in through the main site's shared account (spec 007), while maintaining its own database, containers, and release cycle.

```mermaid
flowchart TB
    subgraph Clients["Clients (Responsive Web + Installable Mobile PWA)"]
        Desktop["Desktop / Laptop Browser\n(Full Web Views, Admin, Brackets)"]
        Mobile["Mobile Browser / Installed PWA\n(Touch Scoring, Offline Support)"]
        SW["Service Worker\n(App Shell & Offline Assets)"]
        IDB[("IndexedDB (Dexie.js)\nLocal Cache + Sync Outbox")]
        Desktop --> SW
        Mobile --> SW
        Desktop <--> IDB
        Mobile <--> IDB
    end

    subgraph Server["Home Server: Docker Compose in the Incus VM apps, next to malayonlineclasses.in"]
        Tunnel["Cloudflare Tunnel (cloudflared)\nhttps://community.malayonlineclasses.in"]
        Caddy["Caddy Router"]
        Web["Next.js Web/PWA Server\n(apps/web)"]
        API["Django + DRF + django-allauth\n(apps/api)"]
        Redis[("Redis (own container)\ncache only")]
        PG[("Host PostgreSQL 17, over SSL\nDB: community_db")]

        Tunnel --> Caddy
        Caddy -->|"/* (Web & PWA)"| Web
        Caddy -->|"/api/*, /accounts/*, /admin/*"| API
        API --> PG
        API --> Redis
    end

    Google["malayonlineclasses.in\n(shared sign-in: Google or email code)"]
    Email["Brevo SMTP (Prod) / Mailpit (Dev)"]
    API --> Email

    IDB <-->|"HTTPS Sync API\n(Push Outbox / Pull Delta)"| Caddy
    Desktop -->|"Sign in"| Google
    Mobile -->|"Sign in"| Google
    Google -->|"OpenID Connect callback"| Caddy
    Worker --> Email
```

## Technology Stack

| Layer | Technology | Rationale |
|---|---|---|
| **Web & Mobile PWA** | Next.js (App Router, TypeScript, Tailwind CSS) | Single codebase serves both full desktop web views and installable mobile PWA. Matches `malay-online-classes`. |
| **Offline Storage** | IndexedDB via `Dexie.js` + Service Worker (`Serwist` / Workbox) | Reliable structured client-side storage for matches, judge sheets, and sync outbox on both mobile and desktop browsers. |
| **Backend API** | Django + Django REST Framework (`uv` + Python) | Matches `malay-online-classes` backend patterns, strong relational integrity, built-in Django Admin fallback. |
| **Authentication** | `django-allauth` as an OpenID Connect client of `malayonlineclasses.in` (spec 007) | One shared account for all of the owner's sites; Google and the email code live on the main site. |
| **Typed API Client** | `drf-spectacular` OpenAPI schema → generated TS client (`packages/api-client`) | Eliminates frontend/backend schema drift. |
| **Database & Cache** | The home server's PostgreSQL 17 (own database `community_db` and role, over SSL) + a small Redis container for the cache | No database container in production; the database is backed up with the server's others (home-cloud S23). |
| **Reverse Proxy & TLS** | Caddy | Automatic HTTPS for `community.malayonlineclasses.in`, security headers, routing between Next.js and Django. |
| **Localization** | `next-intl` (`en` / `hi`) | Bilingual UI consistent with `malay-online-classes`. |

## Planned Repository Layout

```text
moc-community/
├── apps/
│   ├── api/                 # Django + DRF + django-allauth + sync engine
│   └── web/                 # Next.js responsive Web App + Installable PWA
├── packages/
│   └── api-client/          # Generated TypeScript client from OpenAPI schema
├── infra/
│   └── docker/              # compose.dev.yml, compose.prod.yml, Caddyfile
├── docs/                    # Architecture, domain, sync, UI, and ops docs
├── specs/                   # Per-slice specifications and validation logs
├── justfile                 # Dev, test, lint, migrate, and deploy recipes
└── README.md
```

## Key Integration Points with Home Server

The server side is home-cloud slice S23 (`specs/023-host-community`) and its overall plan
`docs/10-community-and-shared-sign-in.md`.

1. **Runs in the website's VM:** the stack (`compose.prod.yml`, project `moc-community-prod`) runs in the Incus VM
   `apps` next to `malayonlineclasses.in`, with memory caps and its own network; deployed by
   `sudo hc-apps --stack community deploy` from a `main` commit whose GitHub CI passed.
2. **Database:** its own database `community_db` and role in the host's PostgreSQL 17, reached over SSL; it can't open
   any other database. Nightly dump, Google Drive copy and monthly restore drill by the server.
3. **Public entrance:** the website's Cloudflare Tunnel connector reaches this stack's Caddy over an internal Docker
   network; no port is published.
4. **Sign-in:** one shared account kept by `malayonlineclasses.in` (spec 007, built).
