# Phase 0 Research & Technical Decisions: Slice 02 (Offline-First Engine & Sync Core)

**Feature**: `003-offline-sync-core`  
**Date**: 2026-12-18

---

## 1. Client-Side Offline Database (`Dexie.js` on IndexedDB)

- **Decision**: Install `dexie` (v4) in `apps/web` and define a typed `Dexie` schema (`moc_community_local`) with all 10 tables from `docs/04-offline-sync.md`: `festivals`, `modules`, `categories`, `members`, `registrations`, `matches`, `performances`, `judge_scores`, `sync_outbox`, and `sync_meta`.
- **Rationale**: Dexie provides reactive queries, atomic transactions, indexed lookups on `sync_outbox` (`++seq, mutation_id, entity_type, entity_id, status, created_at`), and clean TypeScript typing while pre-allocating tables for Slices 03–04 without future IndexedDB version thrashing.
- **Alternatives considered**:
  - Raw `IndexedDB` API — verbose, error-prone cursor/transaction boilerplate.
  - `localStorage` — 5 MB limit, synchronous blocking I/O, no structured indexing.

## 2. Backend Sync Engine (`apps/api/sync_engine`) & Extensible Entity Registry

- **Decision**: Create a dedicated `sync_engine` Django app containing `SyncMutationLog`, `SyncConflict`, a pluggable `EntitySyncHandler` registry (`handlers.py`), and `services.py` implementing batch push (≤ 50 mutations), idempotency, RBAC, field-level LWW merge, conflict logging, delta pull, and conflict resolution.
- **Rationale**: Keeping sync orchestration in a dedicated app with a handler registry means Slices 03–04 simply register `Match`, `EventRegistration`, `PerformanceEntry`, and `JudgeScore` handlers without modifying core sync logic.
- **Alternatives considered**:
  - Embedding sync logic inside `accounts` — tightly couples auth/profiles to tournament/cultural entities.

## 3. Field-Level LWW Merge & Overlapping-Field Conflict Detection

- **Decision**: On `base_version < server.version`, compare each incoming field `f` timestamp `field_timestamps[f]` (UTC ISO-8601) against `server.field_updated_at.get(f)`:
  - Apply incoming value when `incoming_ts >= server_ts`; otherwise preserve server value.
  - A field `f` is considered **conflicting** if `server.field_updated_at.get(f)` exists and differs from the incoming value while `base_version < server.version` (meaning another edit touched `f` on the server since the client's `base_version`).
  - If `len(conflicting_fields) > 0`, persist `SyncConflict(resolution_status="OPEN")` with `server_snapshot`, `incoming_payload`, `merged_snapshot`, and `conflicting_fields`, returning `MERGED_WITH_CONFLICT`. Non-overlapping concurrent edits merge cleanly and return `APPLIED`.
- **Rationale**: Matches Constitution Principle I and `docs/04-offline-sync.md` — never blocks courtside/backstage volunteers, never silently drops conflicting values, and keeps the Admin Conflict Review Log free of noise from non-overlapping edits.

## 4. Client-Generated Walk-In Guest `MOC-XXXX` Codes Offline

- **Decision**: Generate `MOC-XXXX` client-side using the same unambiguous Crockford-like alphabet (`23456789ABCDEFGHJKLMNPQRSTUVWXYZ`) when creating walk-in Guests offline (Clarification 2026-12-18). On `POST /api/v1/sync/push/`, the server preserves the client's `claim_code` unless a unique constraint collision occurs, in which case it regenerates a fresh unique code and returns the updated record on pull.
- **Rationale**: Organizers and Scorers can immediately share the Claim Code at the venue even with zero internet.

## 5. Inline Conflicting-Field Resolution on `/work/conflicts`

- **Decision**: `POST /api/v1/conflicts/{id}/resolve/` accepts `{action: "ACCEPTED" | "REVERTED" | "MANUALLY_EDITED", manual_overrides?: Record<string, unknown>}` (Clarification 2026-12-18).
  - `ACCEPTED`: marks conflict `ACCEPTED`, records `reviewed_by` + `reviewed_at`.
  - `REVERTED`: restores `server_snapshot` fields onto the entity, bumps `entity.version`, updates `field_updated_at`, and marks conflict `REVERTED`.
  - `MANUALLY_EDITED`: validates & applies `manual_overrides` for the conflicting fields onto the entity, bumps `entity.version`, updates `merged_snapshot`, and marks conflict `MANUALLY_EDITED`.
- **Rationale**: Gives Admins a complete, atomic, single-screen resolution workflow across desktop and mobile.
