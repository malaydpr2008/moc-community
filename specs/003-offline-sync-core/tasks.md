# Tasks: Offline-First Engine & Sync Core (Slice 02)

**Input**: Design documents from `/specs/003-offline-sync-core/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/sync-api.openapi.yaml`, `quickstart.md`

**Tests**: Automated sync push/pull, idempotency, LWW merge, overlapping vs. non-overlapping conflict creation, RBAC/privacy, and conflict resolution tests (`pytest`) are explicitly required by `SC-002`, `SC-003`, `SC-004`, and `SC-006`.

**Organization**: Tasks are grouped by user story (`US1`–`US5`) so each increment is independently implementable and testable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`–`[US5]`) — applied only to user story phases
- Every task includes exact repository file paths

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Install `dexie` and register the new `sync_engine` Django app

- [X] T001 Add `dexie` (`^4.0.11`) dependency in `apps/web/package.json` and run `pnpm install`
- [X] T002 [P] Register `"sync_engine"` in `INSTALLED_APPS` in `apps/api/config/settings/base.py` and include `sync_engine.urls` under `/api/v1/` in `apps/api/config/urls.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core `SyncMutationLog` & `SyncConflict` models, migrations, pluggable `EntitySyncHandler` registry, and `Dexie.js` `moc_community_local` database (10 tables)

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [X] T003 Create `sync_engine` Django app with `SyncMutationLog` (`mutation_id` UUID PK, `actor_member`, `entity_type`, `entity_id`, `status`, `applied_at`) and `SyncConflict` (`id` UUID PK, `entity_type`, `entity_id`, `incoming_actor`, `server_snapshot`, `incoming_payload`, `merged_snapshot`, `conflicting_fields`, `resolution_status` in `OPEN|ACCEPTED|REVERTED|MANUALLY_EDITED`, `reviewed_by`, `reviewed_at`, `created_at`) in `apps/api/sync_engine/__init__.py`, `apps/api/sync_engine/apps.py`, `apps/api/sync_engine/models.py`, and `apps/api/sync_engine/admin.py`
- [X] T004 Generate initial migrations for `sync_engine` in `apps/api/sync_engine/migrations/0001_initial.py`
- [X] T005 Implement pluggable `EntitySyncHandler` registry and `MemberProfileSyncHandler` (handling own profile updates + Scorer/Organizer/Admin walk-in Guest creation preserving client-generated `MOC-XXXX` with collision fallback, plus server-side RBAC) in `apps/api/sync_engine/handlers.py`
- [X] T006 [P] Create `Dexie.js` IndexedDB database `moc_community_local` with all 10 tables (`members`, `festivals`, `modules`, `categories`, `registrations`, `matches`, `performances`, `judge_scores`, `sync_outbox`, `sync_meta`) in `apps/web/src/lib/offline/db.ts`
- [X] T007 [P] Implement client-side unambiguous `MOC-XXXX` claim code generator in `apps/web/src/lib/offline/claim-code.ts`

**Checkpoint**: Foundation ready — user stories `US1`–`US5` can now be implemented

---

## Phase 3: User Story 1 - Local-First Offline Editing & Persistence Across Reloads (Priority: P1) 🎯 MVP

**Goal**: Wire local-first IndexedDB writes + `sync_outbox` enqueueing into `/me` (Profile edits) and `/work/members` (Walk-In Guest creation with local `MOC-XXXX` code) so edits succeed in `< 300ms` offline and survive reloads.

**Independent Test**: Switch DevTools to Offline, edit Profile on `/me` and create a walk-in Guest on `/work/members`, reload both pages while offline, and confirm the edits and local `MOC-XXXX` guest persist from IndexedDB.

### Implementation for User Story 1

- [X] T008 [US1] Implement `enqueueMutation`, local optimistic record upsert, and local cached reads in `apps/web/src/lib/offline/sync-client.ts`
- [X] T009 [US1] Upgrade `/me` Profile Editor to write edits locally to `moc_community_local.members` + `sync_outbox` first (showing *"Saved locally • Pending sync"*), load from local IndexedDB when offline, and trigger sync when online in `apps/web/src/app/[locale]/me/page.tsx`
- [X] T010 [US1] Upgrade `/work/members` Walk-In Guest creation to generate `MOC-XXXX` locally, save to `moc_community_local.members` + `sync_outbox` first, and render locally queued guests while offline in `apps/web/src/app/[locale]/work/members/page.tsx`

**Checkpoint**: User Story 1 works offline and survives full reloads

---

## Phase 4: User Story 2 - Persistent Sync Status Indicator & Interactive Outbox Drawer (Priority: P1)

**Goal**: Upgrade `SyncStatusPill` (Green `Synced`, Amber `Pending (N)`, Gray `Offline`, Rose Admin `▲ Conflicts` badge) and `SyncDrawer` (outbox list with status & dismiss rejected, last synced time, manual **"Sync Now"**) backed by live `SyncProvider` state.

**Independent Test**: Queue 2 offline edits, confirm top-bar pill shows `Pending (2)` / `Offline (2)`, open Sync Drawer to inspect both items, reconnect, tap **"Sync Now"**, and confirm queue clears to Green `Synced`.

### Implementation for User Story 2

- [X] T011 [US2] Implement `SyncProvider` context managing live `outboxItems`, `pendingCount`, `openConflictsCount`, `lastSyncedAt`, `isSyncing`, `authExpired`, `syncNow()`, `refreshOfflineCache()`, `clearLocalCache()`, and `dismissRejected(mutationId)`, update `apps/web/src/components/domain/auth-provider.tsx` to cache the last known `AuthSession` in `moc_community_local.sync_meta` for offline reloads (falling back on network failure while clearing on explicit `logout()`), and wrap `AppShell` in `apps/web/src/components/domain/sync-provider.tsx` and `apps/web/src/app/[locale]/layout.tsx`
- [X] T012 [P] [US2] Upgrade `SyncStatusPill` to display Green `Synced`, Amber `Pending (N)`, Gray `Offline (N)`, and Rose Admin/Organizer conflict badge linking to `/work/conflicts` in `apps/web/src/components/domain/sync-status-pill.tsx`
- [X] T013 [P] [US2] Upgrade `SyncDrawer` to display queued outbox items (`Queued`/`Retrying`/`Rejected` + dismiss action), last synced timestamp, auth-expired re-login prompt, **"Sync Now"**, **"Refresh Offline Cache"**, and safe **"Clear Local Cache"** in `apps/web/src/components/domain/sync-drawer.tsx`
- [X] T014 [US2] Wire `SyncProvider` state and non-blocking auth-expired re-login banner into `apps/web/src/components/domain/app-shell.tsx`

**Checkpoint**: Persistent sync status UX and interactive outbox drawer are live across all viewports

---

## Phase 5: User Story 3 - Automatic Idempotent Push/Pull Sync & Auth-Expiry Protection (Priority: P1)

**Goal**: Implement `POST /api/v1/sync/push/` (batch ≤ 50, idempotent via `SyncMutationLog`, RBAC `REJECTED_FORBIDDEN`, field-level LWW merge), `GET /api/v1/sync/pull/` (privacy-safe delta pull + `open_conflicts_count`), single-flight client auto-sync (`online`, `visibilitychange`, 30s interval), field-level pull protection for unsynced local fields, and auth-expiry outbox preservation.

**Independent Test**: Run `pytest` verifying idempotent replay (`ALREADY_APPLIED`), `REJECTED_FORBIDDEN` isolation, privacy-safe delta pull, and browser reconnect auto-sync without clicking any button.

### Tests for User Story 3 ⚠️

- [X] T015 [P] [US3] Write automated tests for `POST /api/v1/sync/push/` (batch apply, `ALREADY_APPLIED` idempotency, `REJECTED_FORBIDDEN` RBAC isolation, offline Guest `MOC-XXXX` preservation & collision fallback) and `GET /api/v1/sync/pull/` (privacy-safe delta pull, `next_cursor`, `open_conflicts_count`) in `apps/api/sync_engine/tests/test_sync_push_pull.py`

### Implementation for User Story 3

- [X] T016 [US3] Implement `process_push_batch` and `build_pull_delta` in `apps/api/sync_engine/services.py`
- [X] T017 [US3] Implement sync serializers and `SyncPushView` (`POST /api/v1/sync/push/`) + `SyncPullView` (`GET /api/v1/sync/pull/`) in `apps/api/sync_engine/serializers.py`, `apps/api/sync_engine/views.py`, and `apps/api/sync_engine/urls.py`
- [X] T018 [US3] Complete `runSyncNow` (single-flight lock, ≤ 50 batching, `401`/`403` auth-expiry preservation, `REJECTED_FORBIDDEN` marking) and `pullDelta` (skipping fields with unsynced local outbox mutations) in `apps/web/src/lib/offline/sync-client.ts`
- [X] T019 [US3] Wire automatic sync triggers (`online`, `visibilitychange`, 30s interval when online with pending items, and post-login resume) in `apps/web/src/components/domain/sync-provider.tsx`

**Checkpoint**: Automatic, idempotent, auth-safe push/pull sync works end-to-end

---

## Phase 6: User Story 4 - Concurrent Offline Edit Detection & Admin Conflict Review Log (Priority: P2)

**Goal**: Detect overlapping-field concurrent offline edits (`base_version < server.version`), record `OPEN` `SyncConflict` entries, expose Admin/Organizer list & resolve APIs (`ACCEPTED`, `REVERTED`, atomic `MANUALLY_EDITED`), and build the responsive `/work/conflicts` 3-column diff dashboard with inline conflicting-field editing.

**Independent Test**: Submit a stale-version overlapping edit via `/api/v1/sync/push/`, verify `MERGED_WITH_CONFLICT` + `OPEN` conflict record, verify non-overlapping edits do NOT create conflicts, and verify `ACCEPTED`, `REVERTED` (version bumped + snapshot restored), and `MANUALLY_EDITED` (custom values applied) on `/work/conflicts`.

### Tests for User Story 4 ⚠️

- [X] T020 [P] [US4] Write automated tests for field-level LWW merge, overlapping-field `SyncConflict` creation, non-overlapping clean merge (no conflict), Admin/Organizer-only `/api/v1/conflicts/` RBAC (`403` for regular Members), and `ACCEPTED` / `REVERTED` / `MANUALLY_EDITED` resolution in `apps/api/sync_engine/tests/test_sync_conflicts.py`

### Implementation for User Story 4

- [X] T021 [US4] Implement `resolve_conflict` (`ACCEPTED`, `REVERTED` restoring `server_snapshot` + version bump, `MANUALLY_EDITED` applying `manual_overrides` + version bump) in `apps/api/sync_engine/services.py`
- [X] T022 [US4] Implement `ConflictListView` (`GET /api/v1/conflicts/?status=&entity_type=`) and `ConflictResolveView` (`POST /api/v1/conflicts/{conflict_id}/resolve/`) restricted to `IsAdminOrOrganizer` in `apps/api/sync_engine/serializers.py`, `apps/api/sync_engine/views.py`, and `apps/api/sync_engine/urls.py`
- [X] T023 [US4] Build responsive `/work/conflicts` Admin Conflict Review Log (status & entity filters, 3-column desktop / stacked mobile diff of Previous Server vs. Incoming Offline vs. Merged Current, plus inline conflicting-field editor for "Edit Manually") and add link card to `/work` in `apps/web/src/app/[locale]/work/conflicts/page.tsx` and `apps/web/src/app/[locale]/work/page.tsx`

**Checkpoint**: Concurrent edits are audited and resolvable on desktop & mobile

---

## Phase 7: User Story 5 - Offline Data Pre-Caching & Local Cache Management (Priority: P2)

**Goal**: Enable "Refresh Offline Cache" in `SyncDrawer`, offline IndexedDB read fallback on `/directory`, and safe "Clear Local Cache" protection when unsynced edits exist.

**Independent Test**: Tap "Refresh Offline Cache" online, switch to Offline, open `/directory` and confirm opted-in members load from IndexedDB, queue an offline edit, and verify "Clear Local Cache" blocks/warns until synced.

### Implementation for User Story 5

- [X] T024 [US5] Upgrade `/directory` to read cached opt-in directory entries from `moc_community_local.members` when offline (and refresh cache on online pulls) in `apps/web/src/app/[locale]/directory/page.tsx`
- [X] T025 [US5] Implement `refreshOfflineCache()` (full delta pull + cached count display) and safe `clearLocalCache()` (blocking when `pendingCount > 0` with clear bilingual warning) in `apps/web/src/lib/offline/sync-client.ts` and `apps/web/src/components/domain/sync-drawer.tsx`

**Checkpoint**: Offline pre-caching and safe local cache management work cleanly

---

## Phase 8: Polish, Translations, OpenAPI Client & Verification

**Purpose**: Complete bilingual translations, regenerate `packages/api-client`, pass `just ci`, and verify live Docker stack

- [X] T026 [P] Add complete English & Hindi translations for Slice 02 (Sync Pill pending/conflict states, Outbox drawer statuses, auth-expired banner, Refresh/Clear Cache, and `/work/conflicts` diff & inline editor) in `apps/web/messages/en.json` and `apps/web/messages/hi.json`
- [X] T027 Export updated `packages/api-client/schema.yaml`, regenerate `packages/api-client/src/schema.d.ts`, and export `SyncPushResponse`, `SyncPullResponse`, `SyncConflict` types in `packages/api-client/src/index.ts`
- [X] T028 Run full `just ci` (`ruff`, `pytest` including all Slice 00–02 suites, `api-client typecheck`, `check:i18n`, `eslint`, `tsc --noEmit`, `next build`) and confirm exit code `0`
- [X] T029 Rebuild/restart Docker stack (`just dev-up`), run `just db-bootstrap` (applying `sync_engine` migrations on `community_db`), and verify live `/api/v1/sync/pull/`, `/api/v1/conflicts/`, and `/work/conflicts` per `specs/003-offline-sync-core/quickstart.md`
- [X] T030 [P] Update root `README.md` status note to reflect Slice 02 completion in `README.md`

---

## Dependencies & Execution Order

- **Phase 1 (Setup)** → **Phase 2 (Foundational)** → **Phases 3–7 (`US1`–`US5`)** → **Phase 8 (Polish & Verification)**.
- Backend sync tests & endpoints (`T015`–`T017`, `T020`–`T022`) can run in parallel with Dexie client setup (`T006`–`T008`).
- **MVP Scope**: Phases 1–5 (`US1`–`US3` — Local-first offline writes, Sync Pill/Drawer, and automatic idempotent Push/Pull).
