# Phase 1 Data Model: Slice 02 (Offline-First Engine & Sync Core)

**Feature**: `003-offline-sync-core`  
**Date**: 2026-12-18

---

## 1. Server-Side Entities (`apps/api/sync_engine`)

### `sync_engine.SyncMutationLog`
Append-only idempotency log preventing duplicate application of retried client mutations.

| Field | Type | Constraints | Notes |
|---|---|---|---|
| `mutation_id` | `UUIDField` | PK (client-generated UUIDv4) | Idempotency key |
| `actor_member` | `ForeignKey(MemberProfile)` | `on_delete=CASCADE` | Authenticated actor |
| `entity_type` | `CharField(64)` | Indexed | e.g., `"MemberProfile"` |
| `entity_id` | `UUIDField` | Indexed | Target entity UUID |
| `status` | `CharField(32)` | `APPLIED \| MERGED_WITH_CONFLICT` | Recorded outcome |
| `applied_at` | `DateTimeField` | `auto_now_add=True` | UTC |

### `sync_engine.SyncConflict`
Audit and resolution record created whenever a stale-version offline edit collides on overlapping fields.

| Field | Type | Constraints / Default | Notes |
|---|---|---|---|
| `id` | `UUIDField` | PK, `uuid4` | Conflict ID |
| `entity_type` | `CharField(64)` | Indexed | e.g., `"MemberProfile"` |
| `entity_id` | `UUIDField` | Indexed | Target entity UUID |
| `incoming_actor` | `ForeignKey(MemberProfile)` | `on_delete=CASCADE`, `related_name="sync_conflicts_raised"` | Who sent the offline edit |
| `server_snapshot` | `JSONField` | Required | Entity field values before merge |
| `incoming_payload` | `JSONField` | Required | Client's incoming payload |
| `merged_snapshot` | `JSONField` | Required | Resulting LWW (or manual) state |
| `conflicting_fields` | `JSONField` | Required (list of strings) | Overlapping field names |
| `resolution_status` | `CharField(24)` | Choices `OPEN`, `ACCEPTED`, `REVERTED`, `MANUALLY_EDITED`; default `"OPEN"` | Lifecycle state |
| `reviewed_by` | `ForeignKey(MemberProfile)` | Nullable, `on_delete=SET_NULL`, `related_name="sync_conflicts_reviewed"` | Reviewing Admin/Organizer |
| `reviewed_at` | `DateTimeField` | Nullable | UTC |
| `created_at` | `DateTimeField` | `auto_now_add=True` | UTC |

---

## 2. Client-Side IndexedDB Schema (`moc_community_local` via Dexie.js)

| Table | Primary Key & Indexes | Purpose |
|---|---|---|
| `members` | `id, is_guest_profile, directory_opt_in, updated_at` | Cached own profile, opt-in directory, and local/remote walk-in guests |
| `festivals` | `id, slug, status` | Pre-allocated for Slice 03 |
| `modules` | `id, festival_id, slug` | Pre-allocated for Slice 03 |
| `categories` | `id, module_id` | Pre-allocated for Slice 03 |
| `registrations` | `id, category_id, member_id` | Pre-allocated for Slice 03 |
| `matches` | `id, category_id, status` | Pre-allocated for Slice 03 |
| `performances` | `id, category_id, order_number` | Pre-allocated for Slice 04 |
| `judge_scores` | `id, entry_id, judge_member_id` | Pre-allocated for Slice 04 |
| `sync_outbox` | `mutation_id, status, entity_type, entity_id, created_at` | Chronological queue of pending local mutations |
| `sync_meta` | `key` | Stores `last_pull_cursor`, `last_synced_at`, `open_conflicts_count` |
