# 04 — Offline-First Storage & Sync Protocol

> **Changed on 2026-12-24:** the site works online only ([ADR 0022](adr/0022-online-only.md)). Where this page says that something is saved
> on the phone first, works offline or is sent later, that is no longer so.
> Sections 1, 4 and 5 still describe the parts that stay until after the event. Sections 2 and 3 are history.

The app is designed so scorers, judges, organizers, and members can use it with **zero or intermittent internet** on both mobile PWA and desktop browsers. Every write succeeds locally first and syncs to PostgreSQL when online.

---

## 1. Local Client Store (IndexedDB via Dexie.js)

The client maintains a structured IndexedDB database (`moc_community_local`):

| Table | Purpose |
|---|---|
| `festivals` | Cached festival metadata & casual bucket |
| `modules` | Cached `ActivityModule` records + template configs |
| `categories` | Cached `EventCategory` records |
| `members` | Cached visible `MemberProfile` directory (plus locally created Guest profiles) |
| `registrations` | Cached `EventRegistration` & `Team` records |
| `matches` | Cached & locally edited `Match` records |
| `performances` | Cached & locally edited `PerformanceEntry` records |
| `judge_scores` | Judge's own offline rubric scores |
| `sync_outbox` | Ordered queue of pending local mutations waiting to push |
| `sync_meta` | `last_pull_cursor`, `last_synced_at`, `pending_count` |

### Pre-Event Offline Caching ("Download Event for Offline")
Before arriving at a venue with weak signal, a Scorer/Judge/Organizer can tap **"Make Available Offline"** on any Festival (or it caches automatically on visit). This pulls the full festival tree, participant lists, brackets, and cultural rubrics into IndexedDB.

---

## 2. Local Write Flow (Optimistic, Offline-First)

1. User enters a match score, submits a judge sheet, registers a walk-in guest, or edits their profile.
2. App generates a client-side UUID (for new records) and writes immediately to the local IndexedDB table.
3. App appends an entry to `sync_outbox`:
   ```json
   {
     "mutation_id": "a1b2c3d4-...",
     "entity_type": "Match",
     "entity_id": "m-9876-...",
     "operation": "UPSERT",
     "base_version": 3,
     "payload": {
       "score_payload": { "sets": [{ "a": 21, "b": 18 }, { "a": 21, "b": 14 }] },
       "winner_registration_id": "reg-111",
       "status": "COMPLETED"
     },
     "field_timestamps": {
       "score_payload": "2026-12-20T10:15:30.120Z",
       "winner_registration_id": "2026-12-20T10:15:30.120Z",
       "status": "2026-12-20T10:15:30.120Z"
     },
     "created_at": "2026-12-20T10:15:30.120Z",
     "retry_count": 0
   }
   ```
4. UI updates instantly and shows a subtle **"Saved locally • Pending sync (N)"** badge.

---

## 3. Sync Triggers

Sync runs automatically whenever:
- The browser fires the `online` event.
- The app opens or regains visibility (`visibilitychange`) while online.
- Every 30 seconds while online and `sync_outbox` is non-empty.
- The user taps the manual **"Sync Now"** button in the header/status bar.

---

## 4. Server Sync API Contracts

### `POST /api/v1/sync/push`
Accepts a batch of outbox mutations (up to 50 per request) in chronological order.
- **Idempotency:** Checks `SyncMutationLog` for `mutation_id`. Already-applied mutations return `status: "ALREADY_APPLIED"` without re-running.
- **Permission Check:** Verifies the authenticated user has permission to mutate `entity_type` / `entity_id` (e.g., the scorer of that match, or Member editing their own profile). Unauthorized mutations return `status: "REJECTED_FORBIDDEN"` so the client surfaces a clear notice rather than retrying forever.
- **Saves of the present app** carry `seen`, the values the person saw. The server compares them and answers `changed_meanwhile` with the current values
  when somebody else changed the same thing ([ADR 0022](adr/0022-online-only.md)). The rule below is only for changes of an older app, which have no `seen`.
- **Conflict Resolution (Field-Level Last-Write-Wins + Conflict Log):**
  - If `base_version == server.version` (normal case): apply all fields, increment `server.version`.
  - If `base_version < server.version` (concurrent offline edit by another user):
    1. Compare `field_timestamps[f]` against `server.field_updated_at[f]` for each field in `payload`.
    2. Apply fields whose incoming timestamp is newer; keep server value where server timestamp is newer.
    3. Increment `server.version`.
    4. **Write a `SyncConflict` record** storing `server_snapshot`, `incoming_payload`, `merged_snapshot`, and `conflicting_fields` with `resolution_status = "OPEN"`.
    5. Return `status: "MERGED_WITH_CONFLICT"` to the client.

### `GET /api/v1/sync/pull?since=<cursor>&festival_id=<optional>`
Returns all server-side changes (created/updated/deleted) since `<cursor>` that the user is authorized to view, along with the new `next_cursor`. Client upserts them into IndexedDB (skipping fields that still have unsynced local mutations in `sync_outbox`).

---

## 5. Admin Conflict Review Log

Admins and Festival Organizers have a dedicated **Sync Conflicts** dashboard (best viewed on Desktop Web, also accessible on Mobile):
- Lists all `OPEN` `SyncConflict` entries with who edited what, side-by-side diff of **Previous Server Value**, **Incoming Offline Value**, and **Merged Current Value**.
- One-click actions:
  - **Accept Merged Result** (marks `ACCEPTED`)
  - **Revert to Previous Server Value** (restores snapshot, increments version, marks `REVERTED`)
  - **Edit Manually** (opens match/entry editor, marks `MANUALLY_EDITED`)
