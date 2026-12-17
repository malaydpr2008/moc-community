# Phase 1 Data Model: Slice 00 (Foundation & Bilingual PWA Shell)

**Feature**: `001-foundation-pwa-shell`  
**Date**: 2026-12-18

> [!NOTE]
> **Database Scope for Slice 00:** No custom domain tables (`MemberProfile`, `Festival`, `Match`, etc.) are migrated in Slice 00—those begin in Slices 01–04 per `docs/07-slice-roadmap.md`. Slice 00 bootstraps the isolated `community_db` database and `moc_community` role on `shared_data_net` and applies Django's baseline system migrations so connectivity and migration tooling are proven end-to-end.

---

## 1. Client-Side Entities (Browser / PWA Local State)

### `InterfaceLocalePreference`
Persists the user's language and display theme on-device across sessions.

| Field | Type | Constraints / Default | Storage |
|---|---|---|---|
| `locale` | `"en" \| "hi"` | Required; default `"en"` | `NEXT_LOCALE` cookie (read by `next-intl` middleware) |
| `theme` | `"light" \| "dark"` | Required; default `"light"` | `localStorage["theme"]` (managed by `next-themes`) |

**Validation & Transitions:**
- Any unrecognized locale value falls back to `"en"`.
- Toggling `locale` preserves the current logical path (e.g., `/events` ↔ `/hi/events`) and updates the `NEXT_LOCALE` cookie.
- Toggling `theme` flips `<html class="dark">` immediately without a page reload.

### `ConnectionStatusState`
Represents real-time client connectivity and PWA shell cache readiness surfaced in `SyncStatusPill` and `SyncDrawer`.

| Field | Type | Constraints / Default | Source |
|---|---|---|---|
| `is_online` | `boolean` | Initialized from `navigator.onLine`; updated on `online`/`offline` events | Browser Window API |
| `shell_cached` | `boolean` | `true` once active Service Worker controls the page | `navigator.serviceWorker.controller` |
| `pending_count` | `number` | `0` in Slice 00 (wired to `Dexie.js` `sync_outbox` in Slice 02) | Client state |
| `last_checked_at` | `string \| null` | ISO-8601 timestamp of last status refresh | Client state |

**State Transitions:**
- `ONLINE` (`is_online = true`, `pending_count = 0`) → Green pill (`Synced` / `सिंक है`).
- `OFFLINE` (`is_online = false`) → Neutral gray pill (`Offline` / `ऑफ़लाइन`) + non-blocking top offline banner.
- Rapid flapping deduplicates banner state so at most one offline banner renders at any time.

---

## 2. Server-Side Response Model (Ephemeral)

### `ServiceHealthStatus`
Returned by `GET /api/v1/health/` to report backend and isolated dependency readiness.

| Field | Type | Constraints | Description |
|---|---|---|---|
| `status` | `"healthy" \| "unhealthy"` | Required | `"healthy"` iff all required dependencies are `"ok"` |
| `service` | `string` | Constant `"moc-community-api"` | Identifies the responding service |
| `version` | `string` | Semver / git tag | Current API release identifier |
| `timestamp` | `string` | ISO-8601 UTC | Server response timestamp |
| `checks.database` | `"ok" \| "error"` | Required | Result of `SELECT 1` on `community_db` |
| `checks.cache` | `"ok" \| "error"` | Required | Result of `PING` on Redis DB `/2` |

**Validation Rules:**
- Returns HTTP `200` when `status == "healthy"`.
- Returns HTTP `503` when any check returns `"error"`.
- Must never expose connection strings, credentials, hostnames, or stack traces in the response body.
