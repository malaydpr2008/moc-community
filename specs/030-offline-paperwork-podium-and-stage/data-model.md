# Data Model: Offline-Ready Tournament Paperwork Kit, Mass-Start Direct Podium Scoring & Stage Calling Queue

**Feature**: `030-offline-paperwork-podium-and-stage`  
**Date**: 2026-12-21  
**Migration**: `apps/api/events/migrations/0031_offline_paperwork_podium_stage.py` (additive; depends on `0030_verified_payment_receipts`)

## 1. Modified Existing Models (`apps/api/events/models.py`)

### 1.1 `EventCategory`

Add `DIRECT_PODIUM` to `EventCategory.Format` and additive Stage Calling Queue configuration fields:

| Field / Choice | Type | Default / Constraints | Purpose |
| --- | --- | --- | --- |
| `Format.DIRECT_PODIUM` | TextChoices value `"DIRECT_PODIUM"` (`"Direct Podium / Heats"`) | Fits existing `format` `max_length=16` | Marks category as mass-start / multi-heat Direct Podium mode (FR-007) |
| `calling_queue_locked` | `BooleanField` | `default=False` | When `True`, freezes slot numbers and publishes confirmed calling order (FR-010, FR-011) |
| `calling_queue_locked_at` | `DateTimeField` | `null=True, blank=True` | Audit timestamp when calling queue was locked |
| `calling_session_starts_at` | `DateTimeField` | `null=True, blank=True` | Public session date & start time (Q3: A) |
| `calling_slot_duration_minutes` | `PositiveSmallIntegerField` | `null=True, blank=True` (`1..180`) | Staff-only planning estimate used in organizer planning and printed Anchor Cue Sheets only; never returned as auto-calculated public slot times (Q3: A) |
| `calling_stage_label` | `CharField(max_length=120)` | `blank=True, default=""` | Optional stage/hall name (English) for public banner & printed anchor sheet |
| `calling_stage_label_hi` | `CharField(max_length=120)` | `blank=True, default=""` | Optional stage/hall name (Hindi) |

**Validation Rules**:
- If `calling_slot_duration_minutes` is provided, it must be between `1` and `180`.
- When `calling_queue_locked=True`:
  - Non-organizer staff cannot modify `PerformanceEntry.order_number` (only live backstage `status` transitions with `assert_activity_editable` are permitted for scoped Scorers).
  - `populate_category_lineup` and individual `order_number` edits on `PATCH /performances/<id>/` return `409 calling_queue_locked` until unlocked; Organizers reorder atomically via `PUT /api/v1/categories/<id>/calling-queue/` or unlock first.
- `EventCategory.version` and `EventCategory.field_updated_at` already exist and are reused for atomic offline `CategoryPodium` sync (`field_updated_at["podium_places"]`, `field_updated_at["winners_published"]`).

### 1.2 `CategoryPodium` (Extended for Direct Podium & Offline Sync)

Reuses existing `CategoryPodium` (`events_categorypodium`) which already powers `category_podium()`, `festival_winners()`, `all_winners()`, `latest_winners()`, and `member_medals()`.

| New Field | Type | Default / Constraints | Purpose |
| --- | --- | --- | --- |
| `result_note` | `CharField(max_length=120)` | `blank=True, default=""` | Optional short result remark (e.g. finish time `"12.4s"`, `"Joint 3rd"`) |
| `recorded_by` | `ForeignKey("accounts.MemberProfile")` | `on_delete=SET_NULL, null=True, blank=True, related_name="recorded_podiums"` | Tracks scorer/organizer who recorded the placement |
| `version` | `PositiveIntegerField` | `default=1` | Monotonic version aligned with category podium update |
| `field_updated_at` | `JSONField` | `default=dict, blank=True` | Per-field ISO UTC timestamps for audit/sync |

**Existing Constraints Retained**:
- `CheckConstraint(condition=Q(rank__in=[1, 2, 3]), name="category_podium_rank_1_to_3")`
- `UniqueConstraint(fields=["category", "registration"], name="unique_podium_registration_per_category")`

**Updated Service Validation Rules (`save_quick_podium`)**:
- `rank` must be `1`, `2`, or `3`.
- Every `registration_id` must belong to the target `category` and have an active status (`REGISTERED` or `CHECKED_IN`).
- A single registration cannot occupy two ranks in the same category.
- **Ties & partial podiums (Q2: A)**:
  - Shared/tied places are allowed at ranks `1`, `2`, and `3` (up to `4` tied registrations per rank; max `12` total places per category).
  - 3rd place (and 2nd place if only 1 finishes) is optional; at least 1 winner (`min_length=1`) is required when saving via `PUT /podium/` (use `DELETE /podium/` to clear).
- Both `save_quick_podium` and `clear_quick_podium` increment `EventCategory.version`, stamp `EventCategory.field_updated_at["podium_places"]` and `EventCategory.field_updated_at["winners_published"]`, update `winners_published` / `winners_published_at`, and record a `core.history` audit entry (`event.podium.save` / `event.podium.clear`) with before/after diff. When `save_quick_podium` recreates `CategoryPodium` rows, each row is stamped with `version = category.version` and `field_updated_at` aligned to the save timestamp.

### 1.3 `PerformanceEntry` (Extended for Stage Calling Queue)

| Change | Details | Purpose |
| --- | --- | --- |
| `Status.UP_NEXT` | New TextChoices value `"UP_NEXT"`, label `"Up Next"` | Adds explicit backstage "Up Next / Standby" state between `SCHEDULED` and `PERFORMING` (FR-010, FR-012) |

**Backwards-Compatible Status Lifecycle**:
```text
SCHEDULED ──► UP_NEXT ──► PERFORMING (UI: "On Stage") ──► COMPLETED (UI: "Done")
    │            │                  │
    └────────────┴──────────────────┴────────────────────► ABSENT (UI: "Absent / Skipped")
```
- All transitions are reversible by authorized staff (`can_score_module`) in case of accidental tap or late arrival.
- Existing `SCHEDULED`, `PERFORMING`, `COMPLETED`, and `ABSENT` values are preserved intact so Slice 04 judge sheets and Spec 024 `mark_linked_blocks_completed` continue working seamlessly.
- `PerformanceEntry.version` and `PerformanceEntry.field_updated_at` already exist and continue to drive `PerformanceEntrySyncHandler`.

---

## 2. New Model (`apps/api/events/models.py`)

### 2.1 `DirectPodiumHeat`

Optional multi-heat / multi-round grouping within a `DIRECT_PODIUM` category (FR-008, FR-009, Q2: A).

| Field | Type | Default / Constraints | Purpose |
| --- | --- | --- | --- |
| `id` | `UUIDField` | `primary_key=True, default=uuid.uuid4, editable=False` | Client-generatable UUIDv4 for offline heat creation (Constitution I) |
| `category` | `ForeignKey(EventCategory)` | `on_delete=CASCADE, related_name="podium_heats"` | Parent category |
| `round_number` | `PositiveSmallIntegerField` | `default=1` (`1..20`) | 1 = Preliminary heats, 2 = Semifinal/Final, etc. |
| `heat_number` | `PositiveSmallIntegerField` | `default=1` (`1..100`) | Heat sequence number within the round |
| `label` | `CharField(max_length=80)` | `blank=True, default=""` | Optional display label (e.g., `"Heat 1"`, `"Final"`) |
| `is_final` | `BooleanField` | `default=False` | Distinguishes final heat from qualifying heats |
| `status` | `CharField(max_length=16)` | `choices=Status.choices, default=Status.PENDING` | `PENDING`, `IN_PROGRESS`, `COMPLETED` |
| `participant_registration_ids` | `JSONField` | `default=list, blank=True` | Ordered list of `EventRegistration` UUID strings assigned to this heat |
| `qualifier_registration_ids` | `JSONField` | `default=list, blank=True` | Subset of `participant_registration_ids` marked as qualified for next round/final |
| `notes` | `CharField(max_length=300)` | `blank=True, default=""` | Short scorer note for the heat |
| `recorded_by` | `ForeignKey("accounts.MemberProfile")` | `on_delete=SET_NULL, null=True, blank=True, related_name="recorded_podium_heats"` | Scorer/organizer who last modified the heat |
| `version` | `PositiveIntegerField` | `default=1` | Monotonic version for offline sync & conflict detection |
| `field_updated_at` | `JSONField` | `default=dict, blank=True` | Field-level ISO UTC timestamps for LWW merge & `SyncConflict` |
| `created_at` | `DateTimeField` | `auto_now_add=True` | Audit timestamp |
| `updated_at` | `DateTimeField` | `auto_now=True` | Sync pull delta cursor timestamp |

**Constraints & Indexes**:
- `UniqueConstraint(fields=["category", "round_number", "heat_number"], name="unique_podium_heat_per_cat_round")`
- `Index(fields=["category", "round_number", "heat_number"], name="idx_podium_heat_cat_round")`
- `Meta.ordering = ["round_number", "heat_number", "created_at"]`

**Validation Rules**:
- Every UUID in `participant_registration_ids` must belong to `self.category` (deduplicated preserving order).
- Every UUID in `qualifier_registration_ids` must be a member of `participant_registration_ids`.
- `round_number` in `1..20`, `heat_number` in `1..100`.

---

## 3. Offline Sync Engine & Dexie Schema Extensions

### 3.1 Backend `sync_engine` Entity Registration (`apps/api/sync_engine/handlers.py` & `apps/api/events/services/sync_handlers.py`)

| `entity_type` | Target Model | `entity_id` | Permission Check | Conflict-Audited Fields |
| --- | --- | --- | --- | --- |
| `DirectPodiumHeat` *(new)* | `DirectPodiumHeat` | `heat.id` (client UUIDv4 allowed on create; `(category, round_number, heat_number)` collisions resolved cleanly via `resolve_instance` or `InvalidSyncPayloadError` — never 500) | `can_score_module(actor, category.module)` + `assert_activity_editable` | `label`, `is_final`, `status`, `participant_registration_ids`, `qualifier_registration_ids`, `notes` |
| `CategoryPodium` *(new)* | `EventCategory` + `CategoryPodium` rows | `category.id` (`snapshot()` projects strictly `podium_places` & `winners_published` so unrelated `EventCategory` version bumps never false-conflict) | `can_score_module(actor, category.module)` + `assert_activity_editable` | `podium_places` (normalized sorted list of `{rank, registration_id, result_note}`), `winners_published` |
| `PerformanceEntry` *(extended)* | `PerformanceEntry` | `entry.id` | `can_score_module` + `assert_activity_editable` for `status`-only updates; `can_manage_festival` for `order_number`, `title_or_topic`, `award_label`, `remarks` or creation | Existing fields (`status` now accepts `UP_NEXT`) |

- **Privacy & Staff Gating on Pull / Offline Bundle**:
  - `sync_engine/services.py` `build_pull_delta` and `FestivalOfflineBundleView` (`AllowAny`) emit `podium_heats` (which include staff scorer `notes`) and unpublished `category_podiums` (`winners_published=False`) **strictly** for modules where the caller has `can_score_module` (public/plain-member callers receive `podium_heats: []` and only `winners_published=True` podiums, with zero PII).
  - Destructive heat deletion (`DELETE /podium-heats/<id>/`) and `replace_existing_round` bulk regeneration are online-only operations; the offline UI displays a clear notice when offline.
  - `EventCategorySerializer` exposes public calling-queue fields (`calling_queue_locked`, `calling_session_starts_at`, `calling_stage_label`, `calling_stage_label_hi`) so Dexie `LocalCategoryRecord` hydrates cleanly offline, while `calling_slot_duration_minutes` is serialized only when staff context (`can_score_module` / `can_manage_festival`) is passed (`null` otherwise).

### 3.2 Frontend Dexie Schema (`apps/web/src/lib/offline/db.ts` — `version(7)`)

- Extend `LocalCategoryRecord` with optional `calling_queue_locked`, `calling_session_starts_at`, `calling_slot_duration_minutes`, `calling_stage_label`, `calling_stage_label_hi`, `now_on_stage_slot`, `up_next_slot`.
- Add two new Dexie tables in `this.version(7).stores({...})`:
  - `podium_heats: "id, category_id, round_number, heat_number, status, updated_at"` (`LocalDirectPodiumHeatRecord`)
  - `category_podiums: "category_id, winners_published, updated_at"` (`LocalCategoryPodiumRecord`)

### 3.3 Guest Merge & Registration Integrity (`apps/api/accounts/services/guests.py`)

- `CategoryPodium`, `PerformanceEntry`, and `DirectPodiumHeat` reference `EventRegistration` (never `MemberProfile` directly for participants).
- When `merge_guest_into_profile()` repoints `EventRegistration.member` from a guest profile to the claimed account, all podium places, heats, and calling queue slots transfer automatically.
- If `merge_guest_into_profile()` deletes a duplicate guest `EventRegistration` in the same category as an existing target registration, it must rewrite any matching `old_reg_id` inside `DirectPodiumHeat.participant_registration_ids` and `qualifier_registration_ids` (and preserve `CategoryPodium` / `PerformanceEntry` on the surviving registration) inside the same transaction.
