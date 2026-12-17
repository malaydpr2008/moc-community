# 01 — System Architecture

## Architectural Overview

`moc-community` is a standalone, self-hosted monorepo running on the same home server as `malay-online-classes`. It reuses the same proven technology stack, central database hub, Caddy reverse proxy pattern, and Google Cloud OAuth project, while maintaining its own database, containers, and release cycle.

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

    subgraph Server["Home Server (Docker Compose on shared_data_net)"]
        Caddy["Caddy Router\nhttps://community.malayonlineclasses.in"]
        Web["Next.js Web/PWA Server\n(apps/web)"]
        API["Django + DRF + django-allauth\n(apps/api)"]
        Worker["Celery Worker\n(Emails, Async Tasks)"]
        PG[("Central Postgres Hub\nDB: community_db")]
        Redis[("Central Redis Hub\nDedicated Redis DB index")]

        Caddy -->|"/* (Web & PWA)"| Web
        Caddy -->|"/api/*, /accounts/*, /admin/*"| API
        API --> PG
        API --> Redis
        Worker --> PG
        Worker --> Redis
    end

    Google["Google OAuth 2.0\n(Existing Google Cloud Project)"]
    Email["Brevo SMTP (Prod) / Mailpit (Dev)"]

    IDB <-->|"HTTPS Sync API\n(Push Outbox / Pull Delta)"| Caddy
    Desktop -->|"Google Sign-In"| Google
    Mobile -->|"Google Sign-In"| Google
    Google -->|"OAuth Callback"| Caddy
    Worker --> Email
```

## Technology Stack

| Layer | Technology | Rationale |
|---|---|---|
| **Web & Mobile PWA** | Next.js (App Router, TypeScript, Tailwind CSS) | Single codebase serves both full desktop web views and installable mobile PWA. Matches `malay-online-classes`. |
| **Offline Storage** | IndexedDB via `Dexie.js` + Service Worker (`Serwist` / Workbox) | Reliable structured client-side storage for matches, judge sheets, and sync outbox on both mobile and desktop browsers. |
| **Backend API** | Django + Django REST Framework (`uv` + Python) | Matches `malay-online-classes` backend patterns, strong relational integrity, built-in Django Admin fallback. |
| **Authentication** | `django-allauth` (Google OAuth + Email 6-digit OTP) | Exact same sign-in process as `malay-online-classes`, reusing the existing Google Cloud OAuth project. |
| **Typed API Client** | `drf-spectacular` OpenAPI schema → generated TS client (`packages/api-client`) | Eliminates frontend/backend schema drift. |
| **Database & Cache** | Shared Central PostgreSQL + Redis Hub (`shared_data_net`) | Zero extra database containers; isolated via dedicated `community_db` database, role, and Redis DB index. |
| **Reverse Proxy & TLS** | Caddy | Automatic HTTPS for `community.malayonlineclasses.in`, security headers, routing between Next.js and Django. |
| **Localization** | `next-intl` (`en` / `hi`) | Bilingual UI consistent with `malay-online-classes`. |

## Planned Repository Layout

```text
z:\moc-community\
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

1. **Network Isolation & Hub Sharing:** Containers attach to the existing external Docker network `shared_data_net` to reach Postgres and Redis, while keeping `community_db` completely separate from `malay_online_classes`.
2. **Subdomain Routing:** DNS `A`/`CNAME` record (or Cloudflare Tunnel ingress rule) routes `community.malayonlineclasses.in` to Caddy.
3. **Google Sign-In Reuse:** In the existing Google Cloud Console project (*Malay Online Classes*), add a Web OAuth client (or add authorized origin & redirect URI) for:
   - Dev: `http://localhost:8090/accounts/google/login/callback/`
   - Prod: `https://community.malayonlineclasses.in/accounts/google/login/callback/`
