# Feature Specification: Offline-First Engine & Sync Core (Slice 02)

**Feature Branch**: `003-offline-sync-core`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "slice 02" (Local-first offline storage, sync outbox queue, delta push/pull sync engine, idempotent mutation log, field-level Last-Write-Wins merge, and Admin Sync Conflict Review Log)

## Clarifications

### Session 2026-12-18

- Q: When an Organizer or Scorer creates a walk-in Guest profile while offline, should the app generate a shareable `MOC-XXXX` Claim Code immediately on the device or wait until the device syncs online? → A: Generate `MOC-XXXX` locally offline so it is immediately shareable; server preserves it on sync (regenerating only on rare collision).
- Q: On the Admin Sync Conflict Review screen (`/work/conflicts`), what should clicking "Edit Manually" do? → A: Open an inline editor for the conflicting fields directly on `/work/conflicts`, atomically saving the chosen values, bumping entity version, and marking the conflict `MANUALLY_EDITED`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Local-First Offline Editing & Persistence Across Reloads (Priority: P1)

A signed-in community member (or an Organizer/Scorer adding a walk-in Guest participant) makes edits even when their phone or laptop has zero internet connectivity. Their changes save immediately to local device storage, appear instantly on screen, survive full page refreshes while still offline, and queue automatically for server synchronization.

**Why this priority**: Offline-first writes are the core architectural pillar of Panch Bhattmewara Samaj; scorers, judges, and members at venues with patchy connectivity must never lose work.

**Independent Test**: Sign in online, switch the browser to Offline mode, edit Member Profile details (and/or create a walk-in Guest as an Organizer/Scorer), reload the page while still offline, and verify the updated values and queued sync count remain intact.

**Acceptance Scenarios**:

1. **Given** a signed-in member is offline, **When** they edit and save their Profile fields (e.g., Work/Occupation, Skills, Phone, or Directory Opt-In), **Then** the edit succeeds immediately locally, updates the displayed profile, and displays a non-blocking "Saved locally • Pending sync" confirmation.
2. **Given** an Organizer or Scorer is offline, **When** they add a new walk-in Guest participant, **Then** the Guest record is created locally with a unique client-generated identifier and a locally generated shareable `MOC-XXXX` Claim Code (preserved by the server on sync unless a rare collision requires regeneration) and appears immediately in their local guest list.
3. **Given** local offline edits have been saved, **When** the user reloads or reopens the app while still offline, **Then** all locally saved profile edits and newly created walk-in Guests remain visible and queued in the pending sync list.

---

### User Story 2 - Persistent Sync Status Indicator & Interactive Outbox Drawer (Priority: P1)

A user always sees an accurate, compact sync status indicator in the top bar (Synced, Pending `N`, Offline, plus an Admin-only Conflict count badge) and can open the Sync Drawer to inspect queued edits, trigger manual synchronization, and view last-synced timestamps.

**Why this priority**: Clear visibility into what is saved locally versus synced to the server builds trust during live community events and prevents accidental duplicate entries.

**Independent Test**: Queue two edits while offline, confirm the top-bar status pill updates to show pending count `2`, open the Sync Drawer to verify both queued items display with timestamps and status, reconnect online, tap "Sync Now", and confirm the queue empties and the pill returns to green "Synced".

**Acceptance Scenarios**:

1. **Given** the user has `N` unsynced local edits (online or offline), **When** they view any screen, **Then** the top-bar status pill displays an Amber `Pending (N)` state (or Offline state with pending count) and tapping it opens the Sync Drawer listing all `N` queued items.
2. **Given** the user is online with pending items in the Sync Drawer, **When** they tap "Sync Now", **Then** the app pushes all queued items in chronological order, clears successfully synced items from the queue, updates the "Last synced" timestamp, and transitions the pill to Green `Synced`.
3. **Given** a signed-in Admin or Organizer has unresolved sync conflicts on the server, **When** they view any screen while online, **Then** a prominent Rose conflict badge displaying the unresolved count appears next to the Sync Pill and navigates directly to the Conflict Review Log when tapped.

---

### User Story 3 - Automatic Idempotent Push/Pull Sync & Auth-Expiry Protection (Priority: P1)

Whenever connectivity returns, the app automatically pushes queued local edits in chronological order and pulls remote server changes without duplicating already-applied edits, without overwriting unsynced local fields, and without discarding queued edits if the user's login session expired while offline.

**Why this priority**: Automatic, idempotent background sync with session-expiry safety ensures zero data loss across flaky mobile networks and multi-hour outdoor events.

**Independent Test**: Queue edits offline, reconnect the network without clicking any button, verify edits sync automatically, replay the same mutation identifier a second time to verify idempotency (no duplicate write), and simulate an expired session (`401`/`403`) during sync to confirm all queued edits remain preserved until re-login.

**Acceptance Scenarios**:

1. **Given** a device has queued offline edits and regains internet connectivity (or regains tab visibility while online), **When** automatic sync triggers, **Then** queued mutations are pushed chronologically and remote changes since the last sync cursor are pulled into local storage.
2. **Given** a network interruption causes the same mutation identifier to be submitted more than once, **When** the server receives the duplicate mutation, **Then** it recognizes the mutation as already applied and returns success without re-executing or corrupting the record.
3. **Given** a user's authentication session expired while they were working offline, **When** sync attempts to push queued edits, **Then** the app displays a clear re-login prompt, retains 100% of queued edits intact, and automatically resumes syncing once the user signs back in.
4. **Given** a user's permission to edit a record was revoked while offline, **When** sync pushes that mutation, **Then** the server rejects it as forbidden and the Sync Drawer marks that specific item as Rejected with a clear explanation (allowing the user to dismiss it) without blocking other valid queued items or retrying infinitely.

---

### User Story 4 - Concurrent Offline Edit Detection & Admin Conflict Review Log (Priority: P2)

When two users modify overlapping fields on the same record while offline, the system automatically merges changes using per-field latest timestamps so neither user is blocked, records a full audit entry capturing the before/incoming/merged states, and provides Admins and Organizers with a Conflict Review dashboard (`/work/conflicts`) to inspect diffs and Accept, Revert, or Manually Edit the result.

**Why this priority**: Courtside and backstage volunteers occasionally edit the same record on separate devices; silent overwrites cause disputes, while blocking sync stalls live events.

**Independent Test**: Simulate two concurrent edits to the same Member Profile from an older base version (with overlapping field edits), verify the server applies per-field latest-timestamp merging and creates an `OPEN` conflict record, open `/work/conflicts` as an Admin, inspect the 3-column comparison (Previous Server, Incoming Offline, Merged Current), and test both "Accept Merged" and "Revert to Previous Server Value".

**Acceptance Scenarios**:

1. **Given** Device A and Device B both edit the same record offline from the same base version and modify overlapping fields, **When** Device B syncs after Device A, **Then** the server compares per-field timestamps, keeps the newer value for each field, increments the record version, and creates an `OPEN` Sync Conflict record storing the previous server snapshot, incoming offline payload, merged snapshot, and list of conflicting fields.
2. **Given** an Admin or Organizer opens `/work/conflicts`, **When** they view an `OPEN` conflict on desktop (or mobile), **Then** they see who made the edit, which fields conflicted, and a side-by-side (desktop) or stacked (mobile) comparison of Previous Server Value, Incoming Offline Value, and Merged Current Value.
3. **Given** an Admin clicks **Accept Merged** on an open conflict, **When** the action completes, **Then** the conflict status changes to `ACCEPTED` and the open conflict badge count decreases by 1.
4. **Given** an Admin clicks **Revert to Previous Server Value** on an open conflict, **When** the action completes, **Then** the record is restored to the previous server snapshot with an incremented version, the conflict status changes to `REVERTED`, and subsequent sync pulls deliver the reverted state to connected devices.

---

### User Story 5 - Offline Data Pre-Caching & Local Cache Management (Priority: P2)

A user can proactively download available community data for offline readiness ("Make Available Offline" / Refresh Offline Cache) and view or safely clear their local offline cache from the Sync Drawer without risking loss of unsynced edits.

**Why this priority**: Pre-caching before entering a low-signal venue guarantees instant offline reads, and establishes the reusable offline download/cache-management pattern that Festivals and Brackets plug into in Slice 03.

**Independent Test**: Tap "Refresh Offline Cache" in the Sync Drawer while online, disconnect internet, confirm cached directory/profile/guest records remain readable offline, and verify that attempting to clear local cache while unsynced edits exist is blocked or warns the user to sync first.

**Acceptance Scenarios**:

1. **Given** a signed-in user taps "Refresh Offline Cache" in the Sync Drawer while online, **When** the delta pull completes, **Then** their authorized records (own profile, opt-in directory, and walk-in guests if Scorer/Organizer/Admin) are stored locally and remain readable offline.
2. **Given** a user attempts to clear local offline storage while pending unsynced mutations exist in the queue, **When** they initiate clear cache, **Then** the app prevents accidental data loss by warning that unsynced edits exist and requiring sync (or explicit confirmation) first.

---

### Edge Cases

- **Non-overlapping concurrent offline edits**: If Device A updates `phone` and Device B updates `work_occupation` from the same base version, both values merge cleanly onto the record with incremented version without requiring manual intervention.
- **Batch size limits**: If more than 50 mutations accumulate offline, sync pushes them in ordered batches of up to 50 mutations per request until the queue is empty.
- **Clock skew on client devices**: Per-field timestamps are recorded in UTC ISO-8601 format; if a device clock is slightly skewed, Admin Conflict Review still preserves the full previous server snapshot so an Admin can revert with one click.
- **Rapid reconnect / visibility switching**: Concurrent automatic sync triggers are coalesced (single in-flight sync lock) so overlapping sync requests do not race each other.
- **Regular Member accessing `/work/conflicts`**: Non-Admin/non-Organizer users are denied access (`403` / Access Restricted UI) and never see the Admin conflict badge.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The client application MUST maintain a structured local offline store caching authorized records (member profile, opt-in directory, walk-in guests, and extensible tables ready for festivals, modules, categories, registrations, matches, performances, and judge scores in Slices 03–04), a persistent chronological `sync_outbox`, and sync metadata (`last_pull_cursor`, `last_synced_at`, `pending_count`).
- **FR-002**: Supported user writes in Slice 02 (updating own `Member Profile` and creating walk-in `Guest Profile`s, including locally generated shareable `MOC-XXXX` claim codes preserved by the server unless a rare collision occurs) MUST write immediately to local storage first using client-generated unique identifiers, append a mutation entry (containing `mutation_id`, `entity_type`, `entity_id`, `operation`, `base_version`, `payload`, `field_timestamps`, `created_at`, `retry_count`) to `sync_outbox`, and update the UI optimistically without waiting for network confirmation.
- **FR-003**: Locally saved writes and queued mutations MUST persist across full browser reloads and app restarts while offline.
- **FR-004**: Automatic synchronization MUST trigger when the device fires an online event, when the app opens or regains visibility while online, periodically every 30 seconds while online with a non-empty queue, and on manual "Sync Now" activation — with a single-flight lock preventing overlapping sync runs.
- **FR-005**: The server MUST expose an authenticated batch push contract accepting up to 50 ordered mutations per request, enforcing per-mutation idempotency via an append-only `Applied Mutation Log` (`ALREADY_APPLIED` for duplicates) and server-side RBAC checks (`REJECTED_FORBIDDEN` for unauthorized edits).
- **FR-006**: When an incoming mutation has `base_version == server.version`, the server MUST apply all incoming fields, update `field_updated_at`, and increment `server.version`.
- **FR-007**: When an incoming mutation has `base_version < server.version`, the server MUST perform per-field timestamp Last-Write-Wins merging (applying fields whose incoming timestamp is newer, keeping server values where server timestamp is newer), increment `server.version`, and — whenever overlapping fields were modified — create an `OPEN` `Sync Conflict` record containing `server_snapshot`, `incoming_payload`, `merged_snapshot`, `conflicting_fields`, and `incoming_actor`, returning `MERGED_WITH_CONFLICT`.
- **FR-008**: The server MUST expose an authenticated delta pull contract returning authorized records created or updated since a client's `last_pull_cursor` alongside a `next_cursor`, enforcing the same field-level privacy rules as Slice 01 (never leaking `email`, `address`, or `date_of_birth` to non-Admin/non-Organizer members).
- **FR-009**: When applying pulled server deltas to local storage, the client MUST skip overwriting any field on an entity that currently has unsynced local mutations in `sync_outbox`.
- **FR-010**: If sync encounters an expired authentication session, the client MUST preserve 100% of `sync_outbox` intact, surface a clear bilingual re-login banner, and resume syncing after sign-in.
- **FR-011**: The persistent `SyncStatusPill` MUST accurately reflect `Synced` (Green), `Pending (N)` (Amber), `Offline` (Gray), and — for Admins/Organizers only — a Rose unresolved conflict count badge linking to `/work/conflicts`.
- **FR-012**: The `SyncDrawer` MUST display live connection state, last synced timestamp, every queued outbox item (with status `Queued`, `Retrying`, or `Rejected` + dismiss action for rejected items), a manual **"Sync Now"** button, and a **"Refresh Offline Cache"** action.
- **FR-013**: The server MUST expose Admin/Organizer-only endpoints to list `Sync Conflict` entries (filterable by `OPEN` / resolved status and `entity_type`) and resolve any `OPEN` conflict via **Accept Merged** (`ACCEPTED`), **Revert to Previous Server Value** (`REVERTED`, restoring snapshot and incrementing entity version), or **Edit Manually** (`MANUALLY_EDITED`, atomically applying Admin-supplied field overrides for the conflicting fields, incrementing entity version, and recording the final state).
- **FR-014**: The application MUST provide a responsive `/work/conflicts` screen (3-column side-by-side diff on desktop `≥ 1024px`, stacked comparison cards on mobile `< 768px`, plus an inline conflicting-field editor for "Edit Manually") restricted strictly to Admins and Organizers, linked from `/work` and the Admin conflict badge.
- **FR-015**: All Slice 02 UI copy (Sync Pill states, Outbox statuses, Re-login banner, Offline Cache controls, and Conflict Review Diff actions) MUST support both English and Hindi with 100% translation key parity, Light/Dark themes, and `≥ 44×44px` mobile touch targets.

### Key Entities *(include if feature involves data)*

- **Applied Mutation Log (`SyncMutationLog`)**: Append-only idempotency audit record (`mutation_id`, `actor_member`, `entity_type`, `entity_id`, `applied_at`).
- **Sync Conflict Record (`SyncConflict`)**: Conflict audit & resolution record (`id`, `entity_type`, `entity_id`, `incoming_actor`, `server_snapshot`, `incoming_payload`, `merged_snapshot`, `conflicting_fields`, `resolution_status` in `OPEN | ACCEPTED | REVERTED | MANUALLY_EDITED`, `reviewed_by`, `reviewed_at`, `created_at`).
- **Local Outbox Entry (`sync_outbox`)**: Client-persisted pending mutation (`mutation_id`, `entity_type`, `entity_id`, `operation`, `base_version`, `payload`, `field_timestamps`, `created_at`, `retry_count`, `status`, `error_message`).
- **Sync Metadata (`sync_meta`)**: Client-persisted cursor and health metadata (`last_pull_cursor`, `last_synced_at`, `pending_count`, `open_conflicts_count`).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Disconnecting network connectivity allows a signed-in user to save profile edits and (for Organizers/Scorers) create walk-in Guest profiles with immediate UI feedback (`< 300ms`), and 100% of saved changes survive page reload while still offline.
- **SC-002**: Reconnecting to the network automatically syncs 100% of queued mutations cleanly without manual intervention, and replaying an identical `mutation_id` results in 0 duplicate writes.
- **SC-003**: Simulating concurrent offline edits on overlapping fields produces an `OPEN` `Sync Conflict` record 100% of the time, and Admin **Revert** restores the previous server snapshot with an incremented version verified across subsequent pulls.
- **SC-004**: Unauthorized offline mutations return `REJECTED_FORBIDDEN` 100% of the time without corrupting server data or blocking other valid mutations in the same batch, and delta pulls maintain 0% PII leakage.
- **SC-005**: 100% of Slice 02 UI strings are translated in English and Hindi with zero missing keys, and `/work/conflicts` renders cleanly without horizontal overflow on both desktop (1280px) and mobile (390px).
- **SC-006**: All automated verification gates (linting, typechecks, sync push/pull/idempotency/LWW/conflict/privacy tests, OpenAPI client generation, and production PWA build) pass with zero failures.

## Assumptions

- **Entities synced in Slice 02**: Slice 02 wires the full offline-first sync engine for `MemberProfile` (including walk-in Guest profiles) and pre-allocates the local storage tables and extensible sync handler registry for `Festival`, `ActivityModule`, `EventCategory`, `EventRegistration`, `Match`, `PerformanceEntry`, and `JudgeScore` so Slices 03–04 simply register their entity handlers without rewriting sync plumbing.
- **Avatar uploads remain online-only in Slice 02**: Binary image uploads (`POST /api/v1/me/avatar/`) continue to require connectivity in Slice 02; all structured profile fields and walk-in Guest records work fully offline.
- **Cursor format**: Delta pull cursors use server-monotonic timestamps/watermarks so clients reliably receive all server-side mutations (including Admin conflict reverts) since their last pull.
