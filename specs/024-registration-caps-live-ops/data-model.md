# Phase 1 Data Model: Registration Caps, Excel Round-Trip, and Parallel Live Operations

**Feature**: `024-registration-caps-live-ops`  
**Date**: 2026-12-21  
**Spec**: [spec.md](spec.md)

## 1. Existing Model Extensions (`apps/api/events/models.py`)

### 1.1 `Festival` Extensions

| Field | Type | Default / Constraint | Purpose |
| ----- | ---- | -------------------- | ------- |
| `status` | `CharField(max_length=32)` | Add choice `REGISTRATION_CLOSED = "REGISTRATION_CLOSED", "Registration Closed"` | Clean lifecycle stage between `OPEN_FOR_REGISTRATION` and `LIVE` |
| `max_sports_per_person` | `PositiveSmallIntegerField(null=True, blank=True)` | Default `2`; `MinValueValidator(1)`, `MaxValueValidator(50)` (`null` = unlimited) | Max distinct Sports/Games (`ActivityModule`) per participant in this event |
| `max_cultural_per_person` | `PositiveSmallIntegerField(null=True, blank=True)` | Default `1`; `MinValueValidator(1)`, `MaxValueValidator(50)` (`null` = unlimited) | Max distinct Cultural/Stage Events (`ActivityModule`) per participant in this event |

**Festival Lifecycle Transitions:**

```text
DRAFT ──(Open Registration)──▶ OPEN_FOR_REGISTRATION ──(Close Registration)──▶ REGISTRATION_CLOSED
  ▲                                   ▲     │                                        │
  │                                   └─────┴──(Reopen Registration)─────────────────┤
  │                                                                                  ▼
  └─────────────────────────────────────────────────────────────────────── LIVE ──▶ COMPLETED ──▶ ARCHIVED
```

- Opening registration sets `public_intake_open = True`, `is_published = True` (if organizer confirms), and `status = OPEN_FOR_REGISTRATION`.
- Closing registration sets `public_intake_open = False` and `status = REGISTRATION_CLOSED` (unless already `LIVE`/`COMPLETED`).
- Marking any activity `LIVE` automatically prompts/transitions `Festival.status` from `REGISTRATION_CLOSED` → `LIVE`.

### 1.2 `ActivityModule` Extensions

| Field | Type | Default / Constraint | Purpose |
| ----- | ---- | -------------------- | ------- |
| `live_status` | `CharField(max_length=16)` | `UPCOMING` (`UPCOMING`, `LIVE`, `COMPLETED`) | Operational "Mark Live" switch governing public spotlight & active editing |
| `live_started_at` | `DateTimeField(null=True, blank=True)` | `None` | Timestamp when marked `LIVE` |
| `live_ended_at` | `DateTimeField(null=True, blank=True)` | `None` | Timestamp when marked `COMPLETED` |
| `live_updated_by` | `ForeignKey(MemberProfile, SET_NULL, null=True, blank=True)` | `None` | Audit pointer to acting organizer |

**ActivityModule Live State Transitions:**

```text
UPCOMING ──(Mark Live)──▶ LIVE ──(End Live / Complete)──▶ COMPLETED
   ▲                        ▲                                 │
   └──(Reset to Upcoming)───┴────────(Reopen Live)────────────┘
```

- Migration note: Existing `ActivityModule` rows belonging to a `Festival` already in `LIVE` status are initialized to `LIVE` in the migration so live events are never disrupted; all other existing modules default to `UPCOMING`.

---

## 2. New Models (`apps/api/events/models.py`)

### 2.1 `ScheduleTrack` (Parallel Court / Table / Stage Lane)

| Field | Type | Constraints | Notes |
| ----- | ---- | ----------- | ----- |
| `id` | `UUIDField(primary_key=True, default=uuid4)` | Client-generatable UUIDv4 | Offline-first (Constitution I) |
| `festival` | `ForeignKey(Festival, CASCADE, related_name="schedule_tracks")` | Indexed | Parent event |
| `activity_module` | `ForeignKey(ActivityModule, SET_NULL, null=True, blank=True, related_name="schedule_tracks")` | Optional | Links track to a sport/cultural activity (supports multiple courts per activity per Q2: A) |
| `title` | `CharField(max_length=120)` | Required (EN or HI) | E.g., Activity name or `"Court 1"` / `"Stage"` |
| `title_hi` | `CharField(max_length=120, blank=True, default="")` | Optional | Hindi label |
| `day_number` | `PositiveSmallIntegerField(default=1)` | `>= 1` | Supports multi-day events (Day 1, Day 2) |
| `default_item_minutes` | `PositiveSmallIntegerField(default=15)` | `1..360` | Default duration for newly queued items on this track |
| `state` | `CharField(max_length=16, default="NOT_STARTED")` | `NOT_STARTED`, `RUNNING`, `PAUSED_BREAK`, `COMPLETED` | Live running state of this lane |
| `planned_start_time` | `TimeField(null=True, blank=True)` | Optional | Tentative target start before dynamic start is pressed |
| `anchor_started_at` | `DateTimeField(null=True, blank=True)` | Optional | Real clock time when **Start Event / Start Track** was tapped |
| `active_offset_minutes` | `IntegerField(default=0)` | `-360..360` | Manual shift adjustment (+/- minutes) |
| `display_order` | `PositiveIntegerField(default=0)` | Ordered | Visual ordering across parallel tracks |
| `version` | `PositiveIntegerField(default=1)` | Monotonic | Offline sync LWW |
| `field_updated_at` | `JSONField(default=dict, blank=True)` | Per-field ISO timestamps | Offline sync LWW |
| `created_at` / `updated_at` | `DateTimeField` | Auto | Audit |

**Index:** `(festival, day_number, display_order)`

### 2.2 `ScheduleBlock` (Ordered Timed Item Inside a Parallel Track)

| Field | Type | Constraints | Notes |
| ----- | ---- | ----------- | ----- |
| `id` | `UUIDField(primary_key=True, default=uuid4)` | Client-generatable UUIDv4 | Offline-first |
| `track` | `ForeignKey(ScheduleTrack, CASCADE, related_name="blocks")` | Indexed | Parent parallel track |
| `category` | `ForeignKey(EventCategory, SET_NULL, null=True, blank=True, related_name="schedule_blocks")` | Optional | Optional link to a category/group block |
| `match` | `ForeignKey(Match, SET_NULL, null=True, blank=True, related_name="schedule_blocks")` | Optional | Optional link to a specific match |
| `performance` | `ForeignKey(PerformanceEntry, SET_NULL, null=True, blank=True, related_name="schedule_blocks")` | Optional | Optional link to a stage performance |
| `title` | `CharField(max_length=160, blank=True, default="")` | Fallback from linked entity | Custom or derived block label |
| `title_hi` | `CharField(max_length=160, blank=True, default="")` | Optional | Hindi label |
| `order_index` | `PositiveIntegerField(default=0)` | Ordered within track | Queue sequence |
| `duration_minutes` | `PositiveSmallIntegerField(default=15)` | `1..360` | Estimated duration in minutes |
| `state` | `CharField(max_length=16, default="QUEUED")` | `QUEUED`, `IN_PROGRESS`, `COMPLETED`, `SKIPPED` | Live block progress |
| `actual_started_at` | `DateTimeField(null=True, blank=True)` | Optional | Real start clock time |
| `actual_ended_at` | `DateTimeField(null=True, blank=True)` | Optional | Real end clock time (triggers automatic downstream recalc) |
| `after_break` | `ForeignKey(ScheduleBreak, SET_NULL, null=True, blank=True, related_name="following_blocks")` | Optional | Marks this block (and subsequent blocks in track) as afternoon/post-break |
| `version` | `PositiveIntegerField(default=1)` | Monotonic | Offline sync |
| `field_updated_at` | `JSONField(default=dict, blank=True)` | Per-field ISO timestamps | Offline sync |
| `created_at` / `updated_at` | `DateTimeField` | Auto | Audit |

**Index:** `(track, order_index)`

### 2.3 `ScheduleBreak` (Shared Event-Wide Break, e.g., Lunch Break)

| Field | Type | Constraints | Notes |
| ----- | ---- | ----------- | ----- |
| `id` | `UUIDField(primary_key=True, default=uuid4)` | Client-generatable UUIDv4 | Offline-first |
| `festival` | `ForeignKey(Festival, CASCADE, related_name="schedule_breaks")` | Indexed | Parent event |
| `day_number` | `PositiveSmallIntegerField(default=1)` | `>= 1` | Event day |
| `title` | `CharField(max_length=120, default="Lunch Break")` | Bilingual | Display title |
| `title_hi` | `CharField(max_length=120, blank=True, default="भोजन अवकाश")` | Bilingual | Hindi title |
| `planned_duration_minutes` | `PositiveSmallIntegerField(default=60)` | `5..240` | Planned break length |
| `state` | `CharField(max_length=16, default="PLANNED")` | `PLANNED`, `ACTIVE`, `RESUMED` | Controls live pause/resume across all tracks |
| `actual_started_at` | `DateTimeField(null=True, blank=True)` | Optional | Set when **Start Lunch** is tapped |
| `actual_resumed_at` | `DateTimeField(null=True, blank=True)` | Optional | Set when **Resume After Lunch** is tapped |
| `display_order` | `PositiveIntegerField(default=0)` | Ordered | Supports multiple breaks per day if needed |
| `version` | `PositiveIntegerField(default=1)` | Monotonic | Offline sync |
| `field_updated_at` | `JSONField(default=dict, blank=True)` | Per-field ISO timestamps | Offline sync |
| `created_at` / `updated_at` | `DateTimeField` | Auto | Audit |

---

## 3. Canonical Privacy Matrix (Spec 024 Additions)

| Surface / Export | Public Fields Allowed | Strictly Prohibited Fields |
| ---------------- | --------------------- | -------------------------- |
| **Registrations Excel Export (`mode=public`)** | Activity, Group, Display Name, `village_unit`, Entry Type, Pair/Team Name, `Looking for a partner` | `phone`, `phone_raw`, `email`, `address`, `date_of_birth`, `approx_age`, `father_or_spouse_name`, `district`, `submitted_by_*`, `partner_phone`, `claim_code` |
| **Registrations Excel Export (`mode=staff`)** | All staff fields (gated strictly to `can_manage_festival` or `member_is_member_staff`) | Never accessible to public, `MEMBER`, `SCORER`, `JUDGE`, `EDITOR`, `TEAM_MANAGER` |
| **Brackets Excel Export** | Round, Match #, Stage, Group, Side A/B Display Names (or `BYE`), Team/Pair Names, Status, Winner, Score Summary | All personal contact & identity fields (`phone`, `email`, `address`, `date_of_birth`, `approx_age`, `father_or_spouse_name`, `district`) |
| **Public `/schedule` & `/tv` Live Feed** | Track titles, Activity `live_status`, Block titles, Match/Performer Display Names, `village_unit`, durations, projected/actual times, Break banner | All personal contact & identity fields |
| **Public `/register` Cap Check Response** | Bucket counts for the submitted form only (`entry_limit_exceeded` on single-form violation; silent route to `WAITING` on cross-submission duplicate match) | Never returns another person's existing activities, phone, DOB, father's name, or district |

---

## 4. Client IndexedDB Schema (`apps/web/src/lib/offline/db.ts` → `version(6)`)

Upgrade `CommunityLocalDB` to `version(6)` preserving all v5 tables and adding:
- `LocalFestivalRecord`: add `max_sports_per_person?: number | null`, `max_cultural_per_person?: number | null`.
- `LocalModuleRecord`: add `live_status?: "UPCOMING" | "LIVE" | "COMPLETED"`, `live_started_at?: string | null`, `live_ended_at?: string | null`.
- New tables:
  - `schedule_tracks: "id, festival_id, activity_module_id, day_number, state, updated_at"`
  - `schedule_blocks: "id, track_id, category_id, match_id, order_index, state, updated_at"`
  - `schedule_breaks: "id, festival_id, day_number, state, updated_at"`
