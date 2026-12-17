# Quickstart & Validation Guide: Slice 00 (Foundation & Bilingual PWA Shell)

**Feature**: `001-foundation-pwa-shell`  
**Reference Contracts**: [health-api.openapi.yaml](contracts/health-api.openapi.yaml) | [pwa-shell-routes.md](contracts/pwa-shell-routes.md) | [data-model.md](data-model.md)

---

## 1. Prerequisites

- Docker Desktop running with the shared central hub network `shared_data_net` (PostgreSQL + Redis) active.
- Local tools installed: `just`, `uv`, `node` (v20+), `pnpm`.
- Copy `.env.example` to `.env` with local dev values for `community_db`, `moc_community`, Redis DB `/2`, and ports `8090` (Caddy) / `8026` (Mailpit).

---

## 2. Bootstrap & Start Local Stack (SC-006)

1. **Bootstrap isolated database & role on central Postgres hub**:
   ```powershell
   just db-bootstrap
   ```
   *Expected*: Creates role `moc_community` and database `community_db` (idempotent if already present) and runs Django's initial migrations without touching `malay_online_classes`.

2. **Start all services**:
   ```powershell
   just dev-up
   ```
   *Expected*: Caddy (`http://localhost:8090`), Django API, Next.js Web/PWA, and Mailpit (`http://127.0.0.1:8026`) start cleanly alongside any running `malay-online-classes` containers (`8080`/`8025`).

---

## 3. End-to-End Validation Scenarios

### A. Service Health & OpenAPI Docs (User Story 5)
1. Request `GET http://localhost:8090/api/v1/health/`.
   - *Expected*: HTTP `200` with `{"status": "healthy", "checks": {"database": "ok", "cache": "ok"}, ...}`.
2. Open `http://localhost:8090/api/docs/`.
   - *Expected*: Interactive OpenAPI documentation loads showing `getHealthStatus`.
3. (Failure check) Run backend health unit tests simulating DB/Redis outage.
   - *Expected*: Returns HTTP `503` with `"status": "unhealthy"` and the failing check marked `"error"`.

### B. Responsive Shell & Preview Home (User Story 1, SC-001)
1. Open `http://localhost:8090/` at `1280px` desktop width.
   - *Expected*: Sticky top bar with 5 links (`Home`, `Events`, `Casual`, `Directory`, `Profile`), Sync Pill, `EN/हिं` toggle, Light/Dark toggle, welcome hero, and Sports/Cultural cards tagged `"Preview"`.
2. Switch browser DevTools to `390px` mobile width.
   - *Expected*: Compact top bar + 5-item sticky bottom tab bar, zero horizontal scroll, all 5 routes open branded shells with zero 404s.

### C. Bilingual Switching & Light/Dark Mode (User Story 2, SC-002, SC-005)
1. Click `हिं` on `/events`.
   - *Expected*: Navigates immediately (`< 1s`) to `/hi/events`, all visible UI labels switch to Hindi with crisp Devanagari rendering; reloading preserves `/hi/events`.
2. Click the Light/Dark theme toggle and reload.
   - *Expected*: Switches smoothly between Light (default) and Dark themes with readable contrast (`≥ 4.5:1`) and persists across reloads.

### D. Installable PWA & Offline Shell (User Stories 3 & 4, SC-003, SC-004)
1. Open Chrome DevTools → **Application → Manifest** and **Service Workers**.
   - *Expected*: Valid `manifest.webmanifest` (`Community Hub`, `#EA580C`, `standalone`, `192`/`512` icons) and active Serwist Service Worker.
2. Click the Sync Pill in the top bar.
   - *Expected*: Sync Drawer opens showing `Online / Synced` and local shell cache status.
3. Toggle **Offline** in DevTools Network panel and reload `http://localhost:8090/`.
   - *Expected*: App shell loads from cache in `< 2s`, Sync Pill switches to neutral gray `Offline`, and a single non-blocking offline banner appears.

---

## 4. Automated CI Gate (FR-012)

Run the full verification suite:
```powershell
just ci
```
*Expected*: Backend `ruff` + `pytest`, OpenAPI schema & `packages/api-client` drift check, bilingual key parity check (`en.json` vs `hi.json`), frontend `eslint` + `tsc --noEmit` + production Next.js/Serwist build all pass with exit code `0`.
